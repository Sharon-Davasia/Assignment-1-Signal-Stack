"""Competitor intelligence discovery & researched profiles.

Every competitor profile must come from a real HTTP fetch via safe_fetch.
Any profile whose evidence_url was not actually fetched is dropped rather than fabricated.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from urllib.parse import urlparse

from bs4 import BeautifulSoup
from sqlalchemy import select
from sqlalchemy.orm.attributes import flag_modified

import llm
import safe_fetch
from evidence import matches_evidence, normalize_evidence
from db import DiscoveryCandidate, JobLog, Source
from schemas import CompetitorCandidateList, CompetitorProfileBatch

logger = logging.getLogger("signalstack.competitors")

MAX_CANDIDATES = 20
MAX_PROFILES = 10
MAX_PAGE_CHARS = 3000


def _normalise_site(url: str) -> str:
    raw = (url or "").strip()
    if raw and "://" not in raw:
        raw = "https://" + raw
    parsed = urlparse(raw)
    if not parsed.netloc:
        return ""
    if parsed.scheme.lower() not in ("http", "https") or parsed.username or parsed.password:
        return ""
    host = (parsed.hostname or "").lower().rstrip(".")
    try:
        port = parsed.port
    except ValueError:
        return ""
    if not host:
        return ""
    authority = host + (f":{port}" if port and port not in (80, 443) else "")
    return f"{parsed.scheme.lower()}://{authority}{parsed.path or ''}".rstrip("/")


def _identity(value: str) -> str:
    """Case/punctuation and common legal suffixes are not distinct brands."""
    words = re.findall(r"[a-z0-9]+", (value or "").casefold())
    while words and words[-1] in {"inc", "ltd", "limited", "llc", "corp", "corporation"}:
        words.pop()
    return " ".join(words)


def _host(url: str) -> str:
    return (urlparse(url).hostname or "").lower().removeprefix("www.")


def _same_site(a: str, b: str) -> bool:
    """Allow apex/www and subdomains, never unrelated domains or suffix lookalikes."""
    first, second = _host(a), _host(b)
    if not first or not second:
        return False
    if first == second:
        return True
    parent, child = (first, second) if len(first) < len(second) else (second, first)
    labels = parent.split('.')
    # Avoid treating common public suffixes such as co.uk as an organisation.
    if len(labels) == 2 and len(labels[-1]) == 2 and labels[0] in {'co', 'com', 'org', 'net', 'ac', 'gov', 'edu'}:
        return False
    return len(labels) >= 2 and child.endswith('.' + parent)


def _extract_visible_text(html: str) -> str:
    soup = BeautifulSoup(html or "", "lxml")
    for tag in soup(["script", "style", "noscript", "svg"]):
        tag.decompose()
    return " ".join(soup.get_text(" ", strip=True).split())[:MAX_PAGE_CHARS]


def _candidate_prompt(company) -> str:
    profile = company.profile or {}
    hints = profile.get("likely_competitors") or []
    answers = ((profile.get("intelligence") or {}).get("founder_answers") or [])[:6]
    return (
        f"Company: {company.name} ({company.website})\n"
        f"Summary: {profile.get('summary', '')}\n"
        f"Industry: {profile.get('industry', '')}\n"
        f"Founder context: {company.context or '(none)'}\n"
        f"Initial competitor hints: {json.dumps(hints, ensure_ascii=False)}\n"
        f"Founder answers: {json.dumps(answers, ensure_ascii=False)}\n\n"
        "Suggest up to 20 real, active direct competitors or substitutes with their official homepage "
        "URLs (https://...). Do not invent fake domains or include the target company itself."
    )


def _profile_prompt(company, fetched_pages: list[dict]) -> str:
    blocks = "\n\n".join(llm.wrap_untrusted(page["url"], page["text"]) for page in fetched_pages)
    return (
        f"Target company: {company.name} ({company.website})\n"
        f"Target positioning: {(company.profile or {}).get('positioning', '')}\n"
        f"Target summary: {(company.profile or {}).get('summary', '')}\n\n"
        "From ONLY the fetched competitor pages below, identify companies with meaningful competitive overlap. "
        "For each return its own website and evidence_url, an exact evidence_excerpt copied from its own page, "
        "an overlap_explanation distinguishing interpretation from the excerpt, and competitor_type "
        "(direct, indirect, substitute, or uncertain). Omit unrelated companies and do not invent pricing, "
        "strengths, weaknesses or other facts.\n\n"
        + blocks
    )


def discover_competitors(db, company) -> dict:
    """Identify 5-10 competitors, fetch their public homepages, and persist verified profiles."""
    provider_error = None
    try:
        candidate_batch = llm.ask(_candidate_prompt(company), CompetitorCandidateList, max_tokens=1500)
    except llm.LLMError as exc:
        candidate_batch = CompetitorCandidateList(competitors=[])
        provider_error = type(exc).__name__

    seen_hosts: set[str] = set()
    candidates: list[dict] = []

    # Independently discovered links remain unverified candidates until re-qualified here.
    discovered = db.scalars(select(DiscoveryCandidate).where(
        DiscoveryCandidate.company_id == company.id, DiscoveryCandidate.category == "competitors",
        DiscoveryCandidate.channel == "public_link", DiscoveryCandidate.result == "qualified"
    ).order_by(DiscoveryCandidate.id.desc()).limit(MAX_CANDIDATES)).all()
    link_hints = [{"name": (db.get(Source, row.source_id).name if row.source_id and db.get(Source, row.source_id) else ''),
                   "website": row.evidence_url} for row in discovered]
    # Seed from research hints and public links, then LLM candidates.
    for hint in ((company.profile or {}).get("likely_competitors") or []) + link_hints:
        url = _normalise_site(hint.get("website") or hint.get("url") or "")
        if url:
            host = urlparse(url).netloc.lower().removeprefix("www.")
            if host and not _same_site(url, company.website) and host not in seen_hosts:
                seen_hosts.add(host)
                candidates.append({"name": hint.get("name") or host, "url": url})

    for cand in candidate_batch.competitors:
        url = _normalise_site(cand.website)
        if not url:
            continue
        host = urlparse(url).netloc.lower().removeprefix("www.")
        if not host or _same_site(url, company.website) or host in seen_hosts:
            continue
        seen_hosts.add(host)
        candidates.append({"name": cand.name.strip(), "url": url})
        if len(candidates) >= MAX_CANDIDATES:
            break

    fetched_pages: list[dict] = []
    failed: list[dict] = ([{"name": "candidate provider", "url": "", "reason": provider_error}] if provider_error else [])
    for cand in candidates[:MAX_CANDIDATES]:
        try:
            res = safe_fetch.fetch(cand["url"])
        except safe_fetch.FetchError as exc:
            failed.append({"name": cand["name"], "url": cand["url"], "reason": exc.as_detail()})
            continue
        if not res.ok:
            failed.append({"name": cand["name"], "url": cand["url"], "reason": f"http {res.status}"})
            continue
        final_host = _host(res.url)
        if not final_host or _same_site(res.url, company.website) or not _same_site(res.url, cand['url']):
            failed.append({"name": cand['name'], "url": res.url, "reason": "redirected to target or different identity; manual review required"})
            continue
        text = _extract_visible_text(res.text)
        if len(text) < 40:
            failed.append({"name": cand["name"], "url": res.url, "reason": "page had too little readable text"})
            continue
        # Public evidence is persisted before model assessment so interruptions do not discard it.
        candidate_event = DiscoveryCandidate(company_id=company.id, original_url=cand["url"], canonical_url=cand["url"],
            channel="competitor_review", category="competitors", topic="competitor monitoring", result="review_required",
            reason="Fetched competitor page awaiting assessment", evidence_url=res.url,
            metadata_json={"name": cand["name"], "access": "accessible", "cached_page":
                           {"url": res.url, "status": res.status, "text": text, "content_type": "text/plain"}})
        db.add(candidate_event)
        db.commit()
        fetched_pages.append({"name": cand["name"], "url": res.url, "requested_url": cand["url"], "text": text, "event_id": candidate_event.id})

    profiles: list[dict] = []
    if fetched_pages:
        # Bind each profile to its own fetched candidate, not any URL in the batch.
        # A cross-company citation cannot validate another company's profile.
        pages_by_requested = {
            key: p for p in fetched_pages
            for key in (_normalise_site(p["requested_url"]), _normalise_site(p["url"]))
        }
        assessed_profiles = []
        for offset in range(0, len(fetched_pages), 2):
            group = fetched_pages[offset:offset + 2]
            try:
                batch = llm.ask(_profile_prompt(company, group), CompetitorProfileBatch, max_tokens=1500)
                assessed_profiles.extend(batch.profiles)
            except llm.LLMError as exc:
                failed.extend({"name": p["name"], "url": p["url"], "reason": f"assessment unavailable: {type(exc).__name__}"} for p in group)
        accepted_sites: set[str] = set()
        for item in assessed_profiles:
            if len(profiles) >= MAX_PROFILES:
                break
            site = _normalise_site(item.website)
            page = pages_by_requested.get(site)
            ev = _normalise_site(item.evidence_url or "")
            allowed = {_normalise_site(page["url"]), _normalise_site(page["requested_url"])} if page else set()
            if not page or not ev or ev not in allowed or site in accepted_sites:
                failed.append({"name": item.name, "url": item.website, "reason": "profile evidence does not match its fetched candidate"})
                continue
            excerpt = normalize_evidence(item.evidence_excerpt)
            page_text = " ".join(page["text"].split())
            identity = " ".join(item.name.split())
            if (not _identity(identity) or _identity(identity) not in _identity(page_text)
                    or _identity(identity) != _identity(page["name"])
                    or not matches_evidence(excerpt, page_text, minimum=20, casefold=True)
                    or not item.overlap_explanation.strip() or item.competitor_type == "uncertain"):
                failed.append({"name": item.name, "url": item.website, "reason": "missing or mismatched overlap evidence"})
                continue
            accepted_sites.add(site)
            candidate_event = db.get(DiscoveryCandidate, page['event_id'])
            candidate_event.result = 'competitor_qualified'
            candidate_event.reason = 'Competitor overlap assessed; human review required'
            candidate_event.evidence_url = ev
            candidate_event.evidence_excerpt = excerpt[:1000]
            db.commit()
            profiles.append(
                {
                    "name": item.name.strip(),
                    "website": _normalise_site(item.website) or ev,
                    "positioning": "",
                    "pricing_or_offer": "Not verified",
                    "strengths": [],
                    "weaknesses": [],
                    "differentiation": item.overlap_explanation.strip(),
                    "overlap_explanation": item.overlap_explanation.strip(),
                    "competitor_type": item.competitor_type,
                    "evidence_excerpt": excerpt,
                    "evidence_url": ev,
                }
            )

    profile_data = dict(company.profile or {})
    # An incomplete refresh must not erase previously researched profiles.
    previous = (profile_data.get("competitors_researched") or []) + (profile_data.get("competitors_history") or [])
    current_sites = {_host(p.get("website", "")) for p in profiles}
    retained_by_host = {}
    for old in previous:
        host = _host(old.get("website", ""))
        if host and host not in current_sites:
            retained_by_host[host] = {**old, "qualification_status": "stale" if old.get("evidence_excerpt") else "legacy_unqualified"}
    retained = list(retained_by_host.values())
    qualified_count = len(profiles)
    profile_data["competitors_researched"] = profiles
    profile_data["competitors_history"] = retained
    profile_data["competitors_meta"] = {
        "qualified_this_run": qualified_count,
        "retained_from_previous": len(retained),
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "fetched_count": len(fetched_pages),
        "failed": failed,
    }
    company.profile = profile_data
    flag_modified(company, "profile")
    db.add(
        JobLog(
            company_id=company.id,
            job="competitors",
            status="partial" if failed or qualified_count < 5 else "ok",
            detail=json.dumps({"researched": qualified_count, "retained": len(retained), "failed": len(failed)}),
        )
    )
    db.commit()
    return {
        "company_id": company.id,
        "competitors": profiles,
        "qualified_this_run": qualified_count,
        "retained_from_previous": len(retained),
        "historical_competitors": retained,
        "status": "partial" if failed or qualified_count < 5 else "ok",
        "fetched_count": len(fetched_pages),
        "failed": failed,
    }


def list_competitors(db, company) -> dict:
    profile = company.profile or {}
    monitored_sources = list(
        db.scalars(
            select(Source).where(Source.company_id == company.id, Source.category == "competitors")
        ).all()
    )
    stored = profile.get("competitors_researched") or []
    current = [p for p in stored if p.get("evidence_excerpt") and p.get("overlap_explanation") and p.get("competitor_type") in ("direct", "indirect", "substitute")]
    legacy = [{**p, "qualification_status": "legacy_unqualified"} for p in stored if p not in current]
    return {
        "company_id": company.id,
        "competitors": current,
        "historical_competitors": (profile.get("competitors_history") or []) + legacy,
        "hints": profile.get("likely_competitors") or [],
        "meta": profile.get("competitors_meta") or {},
        "monitored_sources": [
            {
                "id": s.id,
                "name": s.name,
                "url": s.url,
                "status": s.status,
                "health": s.health,
            }
            for s in monitored_sources
        ],
    }
