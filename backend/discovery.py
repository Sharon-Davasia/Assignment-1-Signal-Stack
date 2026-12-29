"""Phase 4 - source discovery.

The LLM proposes candidate URLs; nothing is stored until safe_fetch has actually
fetched it. Unreachable, blocked or robots-disallowed candidates are dropped and
reported as dropped, never silently kept. Competitor sites come from the verified
research profile, not from the model's imagination.
"""

from __future__ import annotations

import json
import logging
import time
from urllib.parse import urljoin, urlparse

import feedparser
from bs4 import BeautifulSoup
from sqlalchemy import select

import llm
import safe_fetch
from db import DiscoveryCandidate, Source
from research import canonical_url_key, normalise_url
from schemas import DiscoveryBatch, DiscoveredSource

logger = logging.getLogger("signalstack.discovery")

DISCOVERY_CATEGORIES = ("customers", "competitors", "market")
MAX_CANDIDATES = 40
FEED_TYPES = ("application/rss+xml", "application/atom+xml", "application/xml", "text/xml")


class DiscoveryError(RuntimeError):
    pass


def find_feed_url(html: str, base_url: str) -> str | None:
    """Read declared RSS/Atom autodiscovery links from a page."""
    if not html:
        return None
    soup = BeautifulSoup(html, "html.parser")
    for link in soup.find_all("link", href=True):
        rel = " ".join(link.get("rel", []) or []).lower()
        link_type = (link.get("type") or "").lower()
        if "alternate" in rel and any(feed_type in link_type for feed_type in FEED_TYPES):
            return urljoin(base_url, str(link["href"]).strip())
    return None


def _usable_feed(content: bytes) -> bool:
    """Require a parseable feed with at least one HTTP-linked entry, not just XML."""
    parsed = feedparser.parse(content)
    if getattr(parsed, "bozo", False) or not getattr(parsed, "version", ""):
        return False
    return any(
        urlparse(str(entry.get("link", ""))).scheme in ("http", "https")
        and bool(urlparse(str(entry.get("link", ""))).hostname)
        for entry in getattr(parsed, "entries", [])
    )


def verify_candidate(url: str) -> tuple[bool, str, str, str | None]:
    """Fetch a candidate for real. Returns (ok, detail, final_url, feed_url)."""
    try:
        result = safe_fetch.fetch(url)
    except safe_fetch.FetchError as exc:
        return False, exc.as_detail(), url, None
    if not result.ok or not result.text:
        return False, f"http {result.status} or empty body", result.url, None

    feed_url = None
    path = urlparse(result.url).path.lower()
    content_type = (result.content_type or "").lower()
    is_feed = path.endswith((".xml", ".rss", ".atom")) or "rss+xml" in content_type or "atom+xml" in content_type
    if is_feed:
        if not _usable_feed(result.content):
            return False, "invalid or empty feed", result.url, None
        feed_url = result.url
    else:
        soup = BeautifulSoup(result.text, "html.parser")
        for tag in soup(["script", "style", "nav", "footer", "noscript"]):
            tag.decompose()
        visible = " ".join(soup.get_text(" ", strip=True).split())
        title = soup.title.get_text(" ", strip=True).lower() if soup.title else ""
        soft_errors = ("404 not found", "page not found", "domain for sale", "domain is for sale", "this domain is parked")
        if any(marker in (title + " " + visible[:400]).lower() for marker in soft_errors):
            return False, "soft-404 or parked domain", result.url, None
        for form in soup.find_all("form"):
            form.decompose()
        public_text = " ".join(soup.get_text(" ", strip=True).split())
        if len(public_text) < 100:
            return False, "insufficient readable content or login wall", result.url, None
        candidate_feed = find_feed_url(result.text, result.url)
        if candidate_feed and urlparse(candidate_feed).hostname == urlparse(result.url).hostname:
            try:
                feed_response = safe_fetch.fetch(candidate_feed)
                if (feed_response.ok and urlparse(feed_response.url).hostname == urlparse(result.url).hostname
                        and _usable_feed(feed_response.content)):
                    feed_url = feed_response.url
            except safe_fetch.FetchError as exc:
                logger.info("feed %s failed verification: %s", candidate_feed, exc.kind)
    return True, f"http {result.status}; accessible content, relevance not yet independently verified", result.url, feed_url


def _clamp_reliability(value: float) -> float:
    return max(0.2, min(0.95, float(value)))


def _propose(company, profile: dict, intelligence: dict, *, timeout_seconds: float | None = None) -> list[DiscoveredSource]:
    summary = profile.get("summary", "")
    industry = profile.get("industry", "")
    competitors = ", ".join(
        f"{hint.get('name')} ({hint.get('website')})" for hint in profile.get("likely_competitors", [])
    ) or "(none identified)"
    answers = intelligence.get("founder_answers", [])
    founder_block = "\n".join(
        f"Q: {item.get('question', '')}\nA: {item.get('answer', '')}" for item in answers
        if item.get("answer") and not item.get("skipped")
    ) or "(no interview yet)"

    research_facts = {
        key: [fact for fact in (profile.get(key) or []) if isinstance(fact, dict) and fact.get("verified") is True]
        for key in ("products", "customers", "geography", "differentiators", "growth_opportunities", "challenges")
    }
    prompt = (
        f"Company: {company.name} ({company.website})\n"
        f"Industry: {industry or 'unclear'}\n"
        f"Profile summary: {summary}\n"
        f"Founder context: {company.context or '(none)'}\n"
        f"Likely competitors already identified: {competitors}\n\n"
        + llm.wrap_untrusted("research_facts", json.dumps(research_facts, ensure_ascii=False), limit=2000) + "\n\n"
        + llm.wrap_untrusted("founder_interview", founder_block, limit=2000) + "\n\n"
        "Propose monitoring sources in exactly these three categories:\n"
        "- customers: pages where this company's customers or their industries publish news, "
        "reviews, procurement notices, trade bodies or community discussions.\n"
        "- competitors: real competitor company sites, plus credible trade press covering them.\n"
        "- market: regulators, industry associations, market/statistics bodies, funding news, "
        "technology shifts relevant to this sector.\n\n"
        "Rules:\n"
        "- Give root-level public URLs that exist today (no search-result pages, no login walls, "
        "no guessed article slugs).\n"
        f"- At most {MAX_CANDIDATES} candidates in total, at most 12 per category.\n"
        "- Prefer sources that publish regularly (news, blog, feed, filings).\n"
        "- reliability: 0.9 official regulator/statistics, 0.7 established trade press, "
        "0.6 company site, 0.4 blog/community.\n"
        "- reason: why this source matters for this company. expected: what signals to look for.\n"
        "- If you are not confident a URL exists, leave it out rather than guessing."
    )
    kwargs = {'timeout_seconds': timeout_seconds} if timeout_seconds is not None else {}
    batch = llm.ask(prompt, DiscoveryBatch, max_tokens=1600, temperature=0.3, max_attempts=3, **kwargs)
    cleaned: list[DiscoveredSource] = []
    for candidate in batch.sources:
        if candidate.category not in DISCOVERY_CATEGORIES:
            continue
        # Non-http URLs are kept here and rejected by safe_fetch, so the drop is
        # reported with a reason instead of silently disappearing.
        cleaned.append(candidate)
    return cleaned[:MAX_CANDIDATES]


def _competitor_candidates(profile: dict) -> list[DiscoveredSource]:
    candidates = []
    researched = [
        {"name": item.get("name"), "website": item.get("website"), "reason": item.get("overlap_explanation")}
        for item in (profile.get("competitors_researched") or [])
        if item.get("evidence_url") and item.get("evidence_excerpt") and item.get("overlap_explanation")
    ]
    for hint in (researched + (profile.get("likely_competitors") or []))[:20]:
        website = (hint.get("website") or hint.get("url") or "").strip()
        if not website.startswith(("http://", "https://")):
            continue
        candidates.append(
            DiscoveredSource(
                name=hint.get("name") or urlparse(website).netloc,
                url=website,
                category="competitors",
                reason=hint.get("reason", "") or "Named as a likely competitor during research.",
                expected="Product launches, pricing changes, funding, hiring and partnerships.",
                reliability=0.6,
            )
        )
    return candidates


def discover(db, company) -> dict:
    """Discover from public links and AI suggestions; qualify before pending review."""
    from datetime import datetime, timezone
    import discovery_pipeline as pipeline

    profile = company.profile or {}
    if not profile.get("summary"):
        raise DiscoveryError("Run company research before discovering sources.")
    topics = pipeline.plan(company)
    budget = pipeline.Budget()
    limitations = ["Public RSS search is opt-in; model assessments and external search results require review.",
                   "Topical term matches are heuristics, not proof of relevance or facts."]
    # Resume only previously fetched/queued candidates; completed outcomes are not repeated.
    prior = db.scalars(select(DiscoveryCandidate).where(
        DiscoveryCandidate.company_id == company.id,
        DiscoveryCandidate.result.in_(['queued', 'review_required'])
    ).order_by(DiscoveryCandidate.id.desc()).limit(budget.max_candidates)).all()
    resumed = []
    prior_keys = set()
    for row in prior:
        key = canonical_url_key(row.original_url)
        if key in prior_keys:
            continue
        prior_keys.add(key)
        meta = row.metadata_json or {}
        resumed.append({'url': row.original_url, 'name': meta.get('name', ''), 'category': row.category,
                        'channel': row.channel, 'topic': row.topic, 'origin': meta.get('origin', ''),
                        '_cached_page': meta.get('cached_page'), '_event_id': row.id})
    if resumed:
        links, errors, proposed = [], [], []
    else:
        links, errors = pipeline.public_links(company, budget)
        try:
            proposed = budget.ask(lambda timeout: _propose(company, profile, profile.get("intelligence") or {}, timeout_seconds=timeout))
        except (llm.LLMError, RuntimeError) as exc:
            proposed = []
            errors.append("LLM candidate channel unavailable: " + type(exc).__name__)
    suggestions = _competitor_candidates(profile) + proposed if not resumed else []
    candidates = resumed + links + [
        {"url": item.url, "name": item.name, "category": item.category,
         "channel": "competitor_hint" if item in suggestions[:len(suggestions)-len(proposed)] else "llm",
         "topic": f"{item.category} monitoring", "origin": ""}
        for item in suggestions if item.category in pipeline.CATEGORIES
    ]
    unique = {}
    for candidate in candidates:
        unique.setdefault(canonical_url_key(candidate['url']), candidate)
    candidates = list(unique.values())[:budget.max_candidates]
    # Queue before starting work so a process interruption does not lose candidates.
    for candidate in candidates:
        if candidate.get('_event_id'):
            continue
        event = DiscoveryCandidate(company_id=company.id, original_url=candidate['url'][:1000],
            canonical_url=canonical_url_key(candidate['url']), channel=candidate['channel'], topic=candidate['topic'],
            category=candidate['category'], result='queued', reason='Awaiting assessment',
            metadata_json={'origin': candidate.get('origin', ''), 'name': candidate.get('name', '')})
        db.add(event)
        db.flush()
        candidate['_event_id'] = event.id
    db.commit()
    existing = {canonical_url_key(url) for url in db.scalars(select(Source.url).where(Source.company_id == company.id)).all()}
    seen = set(existing)
    created, dropped = [], []
    index = 0
    supplemented = bool(resumed)
    while True:
        if budget.exhausted or budget.remaining() <= 0:
            budget.exhausted = True
            break
        if index >= len(candidates):
            if supplemented or not created or len(candidates) >= budget.max_candidates or budget.exhausted:
                break
            supplemented = True
            categories_present = {item['category'] for item in created}
            if set(DISCOVERY_CATEGORIES).issubset(categories_present):
                break
            extra, extra_errors = pipeline.public_links(company, budget, [item['url'] for item in created[:2]])
            errors.extend(extra_errors)
            unseen_extra = [item for item in extra if canonical_url_key(item['url']) not in seen]
            candidates.extend(unseen_extra[:budget.max_candidates - len(candidates)])
            if index >= len(candidates):
                break
        candidate = candidates[index]
        index += 1
        raw = candidate['url'][:1000]
        key = canonical_url_key(raw)
        if not candidate.get('_event_id'):
            event = DiscoveryCandidate(company_id=company.id, original_url=raw, canonical_url=key,
                channel=candidate['channel'], topic=candidate['topic'], category=candidate['category'],
                result='queued', reason='Awaiting assessment', metadata_json={'origin': candidate.get('origin', ''), 'name': candidate.get('name', '')})
            db.add(event); db.commit()
        else:
            event = db.get(DiscoveryCandidate, candidate['_event_id'])
        def save_fetched(page):
            event.metadata_json = {**(event.metadata_json or {}), 'cached_page': page}
            db.commit()
        candidate['_on_fetched'] = save_fetched
        if key in seen:
            outcome = {'result': 'rejected', 'reason': 'duplicate of existing or evaluated source'}
        else:
            seen.add(key)
            outcome = pipeline.qualify(candidate, topics, budget)
            final_key = canonical_url_key(outcome.get('final_url', raw))
            if outcome['result'] == 'qualified' and final_key != key and final_key in seen:
                outcome = {'result': 'rejected', 'reason': 'redirects to existing or evaluated source'}
            else:
                seen.add(final_key)
                event.canonical_url = final_key
        event.qualified_at = datetime.now(timezone.utc)
        event.result = outcome['result']
        event.reason = outcome['reason']
        event.evidence_url = outcome.get('evidence_url', '')[:1000]
        event.evidence_excerpt = outcome.get('excerpt', '')[:1000]
        event.metadata_json = {**(event.metadata_json or {}), 'origin': candidate.get('origin', ''), 'access': outcome.get('access', 'not_checked'),
                               'reliability_rationale': outcome.get('reliability_reason', ''),
                               'source_identity': outcome.get('source_identity', ''),
                               'source_type': outcome.get('source_type', 'unknown'), 'activity': outcome.get('activity', 'unknown')}
        if outcome['result'] != 'qualified':
            dropped.append({'url': raw, 'reason': outcome['reason'], 'channel': candidate['channel'], 'result': outcome['result']})
            if outcome['result'] == 'review_required':
                errors.append('One or more candidates could not be assessed; manual review required')
            db.commit()
            continue
        final_url = outcome['final_url']
        source = Source(company_id=company.id, name=(candidate['name'] or urlparse(final_url).netloc)[:300],
            url=final_url, feed_url=outcome.get('feed_url'), category=candidate['category'],
            source_type='rss' if outcome.get('feed_url') else 'webpage', description=outcome['reason'],
            reason=outcome['reason'], expected=outcome['expected'], reliability=outcome['reliability'],
            relevance_reason=outcome['reason'], update_frequency='unknown', status='pending', health='ok')
        db.add(source)
        db.flush()
        event.source_id = source.id
        created.append({'id': source.id, 'name': source.name, 'url': source.url, 'feed_url': source.feed_url,
                        'category': source.category, 'reliability': source.reliability, 'channel': candidate['channel'],
                        'evidence_excerpt': event.evidence_excerpt, 'evidence_url': event.evidence_url})
        db.commit()
    db.commit()
    sources = list(db.scalars(select(Source).where(Source.company_id == company.id)).all())
    coverage = {category: {'pending': sum(s.category == category and s.status == 'pending' for s in sources),
                           'approved': sum(s.category == category and s.status == 'approved' for s in sources)}
                for category in (*DISCOVERY_CATEGORIES, 'internal')}
    counts = {category: sum(item['category'] == category for item in created) for category in DISCOVERY_CATEGORIES}
    if budget.exhausted:
        errors.append('Request or elapsed-time budget exhausted')
    gaps = [c for c in DISCOVERY_CATEGORIES if not (coverage[c]['pending'] or coverage[c]['approved'])]
    qualified_ids = set(db.scalars(select(DiscoveryCandidate.source_id).where(
        DiscoveryCandidate.company_id == company.id, DiscoveryCandidate.result == 'qualified',
        DiscoveryCandidate.source_id.is_not(None))).all())
    qualified_available = sum(s.id in qualified_ids and s.status in ('pending', 'approved') and s.category in DISCOVERY_CATEGORIES for s in sources)
    approved_total = sum(s.id in qualified_ids and s.status == 'approved' and s.category in DISCOVERY_CATEGORIES for s in sources)
    return {'company_id': company.id, 'status': 'partial' if errors or gaps or qualified_available < 20 else 'ok',
            'source_target': 20, 'qualified_available': qualified_available, 'approved_total': approved_total,
            'approved_shortfall': max(0, 20 - approved_total),
            'limitations': limitations, 'errors': errors, 'coverage': coverage, 'coverage_gaps': gaps,
            'created': created, 'created_count': len(created), 'dropped': dropped, 'dropped_count': len(dropped),
            'counts_by_category': counts, 'candidates_evaluated': index,
            'candidates_queued': max(0, len(candidates) - index),
            'channel_counts': {channel: sum(c['channel'] == channel for c in candidates)
                               for channel in ('public_link', 'public_rss_search', 'competitor_hint', 'llm')},
            'budget': {'requests': budget.used, 'max_requests': budget.max_requests,
                       'llm_calls': budget.llm_used, 'max_llm_calls': budget.max_llm_calls,
                       'elapsed_seconds': round(time.monotonic() - budget.started, 2), 'max_seconds': budget.seconds}}
