"""Phase 8c - source audit and the scheduled jobs.

The audit re-fetches every active source and records its health. It never deletes
anything: sources that fail are marked `error` and reported, so a human decides.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

import safe_fetch
from db import Company, JobLog, Record, Source
from research import canonical_url_key


def audit_sources(db, company) -> dict:
    sources = list(db.scalars(select(Source).where(Source.company_id == company.id)).all())
    healthy, failing, skipped = [], [], []
    for source in sources:
        if not source.url.startswith(("http://", "https://")):
            skipped.append({"source_id": source.id, "reason": "local upload, nothing to fetch"})
            continue
        try:
            result = safe_fetch.fetch(source.url)
        except safe_fetch.FetchError as exc:
            source.health = "error"
            source.last_error = exc.as_detail()
            source.last_checked = datetime.now(timezone.utc)
            failing.append({"source_id": source.id, "url": source.url, "error": source.last_error})
            continue

        source.last_checked = datetime.now(timezone.utc)
        if result.ok:
            source.health = "ok"
            source.last_ok = datetime.now(timezone.utc)
            source.last_error = None
            healthy.append({"source_id": source.id, "url": source.url, "status": result.status})
        else:
            source.health = "error"
            source.last_error = f"http {result.status}"
            failing.append({"source_id": source.id, "url": source.url, "error": source.last_error})

    now = datetime.now(timezone.utc)
    previous = db.scalar(select(JobLog).where(JobLog.company_id == company.id, JobLog.job == "source_audit").order_by(JobLog.id.desc()))
    try:
        prior_scores = json.loads(previous.detail).get("relevance_snapshot", {}) if previous else {}
    except (TypeError, ValueError):
        prior_scores = {}
    recommendations, duplicates, inactive, declining = [], [], [], []
    seen = {}
    records = list(db.scalars(select(Record).where(Record.company_id == company.id)).all())
    for source in sources:
        key = canonical_url_key(source.url)
        if key in seen:
            duplicates.append({"source_id": source.id, "duplicate_of": seen[key]})
            recommendations.append({"action": "review_removal", "source_id": source.id, "reason": "duplicate URL"})
        else:
            seen[key] = source.id
        dates = [r.published or r.discovered for r in records if r.source_id == source.id]
        dates = [d if d.tzinfo else d.replace(tzinfo=timezone.utc) for d in dates if d]
        if source.status == "approved" and dates and max(dates) < now - timedelta(days=90):
            inactive.append({"source_id": source.id, "last_evidence": max(dates).isoformat()})
            recommendations.append({"action": "review_removal", "source_id": source.id, "reason": "no observed evidence in 90 days"})
        old = prior_scores.get(str(source.id))
        if old is not None and source.relevance is not None and source.relevance < old - 0.1:
            declining.append({"source_id": source.id, "previous": old, "current": source.relevance})
            recommendations.append({"action": "review_removal", "source_id": source.id, "reason": "relevance score declined"})
    for item in failing:
        recommendations.append({"action": "review_removal", "source_id": item["source_id"], "reason": "fetch failed; may be temporary or blocked"})
    # Persist health observations even if the independent discovery channel fails.
    db.commit()
    discovery_result = None
    discovery_error = None
    try:
        import discovery
        discovery_result = discovery.discover(db, company)
        for item in discovery_result.get("created", []):
            recommendations.append({"action": "review_addition", "source_id": item["id"], "reason": "new qualified candidate; approval required"})
    except Exception as exc:
        db.rollback()
        discovery_error = f"{type(exc).__name__}: {str(exc)[:300]}"
    db.commit()
    partial = bool(failing or discovery_error or (discovery_result and discovery_result.get("status") != "ok"))
    summary = {
        "status": "partial" if partial else "ok",
        "duplicates": duplicates, "inactive": inactive, "declining_relevance": declining,
        "relevance_snapshot": {str(s.id): s.relevance for s in sources if s.relevance is not None},
        "recommendations": recommendations, "discovery": discovery_result, "discovery_error": discovery_error,
        "limitations": ["No record history means activity is unknown; fetch failures do not prove a source is dead.", "All additions and removals require human review."],
        "company_id": company.id,
        "checked": len(healthy) + len(failing),
        "healthy": len(healthy),
        "failing": len(failing),
        "skipped": len(skipped),
        "failures": failing,
    }
    db.add(
        JobLog(
            company_id=company.id,
            job="source_audit",
            status=summary["status"],
            detail=json.dumps(summary),
        )
    )
    db.commit()
    return summary


def run_weekly(db, company) -> dict:
    """Crawl -> analyse -> brief, the same order the API uses."""
    import analysis
    import brief
    import crawler
    import ranking

    crawl_summary = crawler.crawl_company(db, company)
    analysis_summary = analysis.analyse_pending(db, company)
    ranked = ranking.rescore(db, company.id)
    report_id = None
    brief_error = None
    try:
        report = brief.generate(db, company)
        report_id = report.id
    except brief.BriefError as exc:
        brief_error = str(exc)

    complete = bool(report_id and crawl_summary.get("sources_checked", 0) > 0
                    and not crawl_summary.get("errors") and not analysis_summary.get("failed"))
    summary = {
        "company_id": company.id,
        "status": "ok" if complete else "partial",
        "crawl": {k: crawl_summary.get(k) for k in ("sources_checked", "new_records", "updated_records", "errors")},
        "analysis": {k: analysis_summary.get(k) for k in ("analysed", "failed", "evidence_flagged")},
        "ranked": ranked,
        "report_id": report_id,
        "brief_error": brief_error,
    }
    db.add(
        JobLog(
            company_id=company.id,
            job="weekly",
            status=summary["status"],
            detail=json.dumps(summary),
        )
    )
    db.commit()
    return summary


def run_weekly_all(db) -> list[dict]:
    results = []
    for company in db.scalars(select(Company)).all():
        results.append(run_weekly(db, company))
    if not results:
        db.add(JobLog(company_id=None, job="weekly", status="skipped", detail="no companies to process"))
        db.commit()
    return results


def run_audit_all(db) -> list[dict]:
    results = []
    for company in db.scalars(select(Company)).all():
        results.append(audit_sources(db, company))
    if not results:
        db.add(JobLog(company_id=None, job="source_audit", status="skipped", detail="no companies to audit"))
        db.commit()
    return results
