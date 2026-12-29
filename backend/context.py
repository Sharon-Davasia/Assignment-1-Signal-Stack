"""Phase 8a - context reassessment.

When the founder's context changes, every source is re-scored against the new
context in one LLM call. Sources below 0.4 are *recommended* for removal with a
reason and left in place: only a human approves deletion.
"""

from __future__ import annotations

import json
import logging

from pydantic import BaseModel, Field
from sqlalchemy import select

import discovery
import llm
from db import JobLog, Source

logger = logging.getLogger("signalstack.context")

REMOVAL_THRESHOLD = 0.4


class RelevanceItem(BaseModel):
    source_id: int
    relevance: float = Field(ge=0.0, le=1.0)
    reason: str = ""


class RelevanceBatch(BaseModel):
    items: list[RelevanceItem] = Field(default_factory=list)


def _prompt(company, new_context: str, sources: list[Source]) -> str:
    rows = [
        {
            "source_id": source.id,
            "name": source.name,
            "url": source.url,
            "category": source.category,
            "why_it_was_added": source.reason,
        }
        for source in sources
    ]
    return (
        f"Company: {company.name} ({company.website})\n"
        f"Previous context: {company.context or '(none)'}\n"
        f"New context: {new_context}\n\n"
        "Re-score how relevant each monitoring source is to the NEW context. 0 means irrelevant, "
        "1 means essential. Give one short reason each, and be strict: sources that only mattered "
        "for the old context should score low.\n\n"
        + llm.wrap_untrusted("sources", json.dumps(rows, ensure_ascii=False, indent=1))
    )


def reassess(db, company, new_context: str, *, run_discovery: bool = True) -> dict:
    new_context = (new_context or "").strip()
    if not new_context:
        raise ValueError("new_context must not be empty")

    previous_context = company.context

    sources = list(
        db.scalars(
            select(Source).where(
                Source.company_id == company.id, Source.status.in_(("pending", "approved"))
            )
        ).all()
    )
    # Never mutate company or sources before scoring completes successfully.
    result = (
        llm.ask(_prompt(company, new_context, sources), RelevanceBatch, max_tokens=2500)
        if sources else RelevanceBatch()
    )
    company.context = new_context
    valid_ids = {source.id for source in sources}
    by_id = {source.id: source for source in sources}

    updated: list[dict] = []
    recommended: list[dict] = []
    seen_ids: set[int] = set()
    invalid_ids: list[int] = []
    duplicate_ids: list[int] = []
    for item in result.items:
        if item.source_id not in valid_ids:
            invalid_ids.append(item.source_id)
            continue
        if item.source_id in seen_ids:
            duplicate_ids.append(item.source_id)
            continue  # first response wins, do not update or recommend twice
        seen_ids.add(item.source_id)
        source = by_id[item.source_id]
        previous = source.relevance
        source.relevance = round(float(item.relevance), 3)
        source.relevance_reason = item.reason.strip()[:900]
        entry = {
            "source_id": source.id,
            "name": source.name,
            "category": source.category,
            "previous_relevance": previous,
            "relevance": source.relevance,
            "reason": source.relevance_reason,
            "changed": previous is None or abs((previous or 0) - source.relevance) >= 0.05,
        }
        updated.append(entry)
        if source.relevance < REMOVAL_THRESHOLD:
            recommended.append({**entry, "action": "recommend removal - needs user approval"})

    db.commit()

    discovery_result = None
    if run_discovery:
        try:
            discovery_result = discovery.discover(db, company)
            discovery_result = {
                "status": discovery_result.get("status", "ok"),
                "created_count": discovery_result["created_count"],
                "dropped_count": discovery_result["dropped_count"],
                "counts_by_category": discovery_result["counts_by_category"],
            }
        except discovery.DiscoveryError as exc:
            db.rollback()
            discovery_result = {"error": str(exc)}
        except Exception as exc:  # a failed discovery must not lose the rescoring
            db.rollback()
            logger.warning("discovery after reassessment failed: %s", exc.__class__.__name__)
            discovery_result = {"error": exc.__class__.__name__}

    new_candidates = (
        discovery_result.get("created_count", 0)
        if isinstance(discovery_result, dict) and "created_count" in discovery_result
        else 0
    )
    omitted_ids = sorted(valid_ids - seen_ids)
    is_partial = bool(omitted_ids or duplicate_ids or invalid_ids or
                      (discovery_result is not None and
                       ("error" in discovery_result or discovery_result.get("status") == "partial")))
    summary = {
        "status": "partial" if is_partial else "ok",
        "omitted_source_ids": omitted_ids,
        "duplicate_source_ids": duplicate_ids,
        "invalid_source_ids": invalid_ids,
        "company_id": company.id,
        "previous_context": previous_context,
        "new_context": new_context,
        "scored": len(updated),
        "changed_count": sum(1 for item in updated if item["changed"]),
        "updated": updated,
        "recommended_removal": recommended,
        "discovery": discovery_result,
        "profile_comparison": {
            "previous_context": previous_context or "(none)",
            "new_context": new_context,
            "explanation": (
                f"Context shifted from '{previous_context or '(none)'}' to '{new_context}'. "
                f"{len(updated)} sources re-scored, {len(recommended)} recommended for removal "
                f"(< {REMOVAL_THRESHOLD}), {new_candidates} new candidate source(s) discovered."
            ),
            "sources_scored": len(updated),
            "recommended_removal_count": len(recommended),
            "new_candidates_count": new_candidates,
        },
        "threshold": REMOVAL_THRESHOLD,
    }
    db.add(
        JobLog(
            company_id=company.id,
            job="context_reassess",
            status=summary["status"],
            detail=json.dumps(
                {
                    "scored": summary["scored"],
                    "omitted_source_ids": omitted_ids,
                    "duplicate_source_ids": duplicate_ids,
                    "invalid_source_ids": invalid_ids,
                    "discovery_error": discovery_result.get("error") if discovery_result else None,
                    "changed": summary["changed_count"],
                    "recommended_removal": len(recommended),
                }
            ),
        )
    )
    db.commit()
    return summary
