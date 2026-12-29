"""Regression tests for context changes; all company/source data is synthetic."""

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

import context
import discovery
from db import Base, Company, Source


@pytest.fixture
def db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'context-test.db'}")
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine, expire_on_commit=False)() as session:
        yield session
    engine.dispose()


@pytest.fixture
def setup_company(db):
    company = Company(name="TEST company", website="https://public.test", context="Old priorities")
    db.add(company)
    db.flush()
    sources = [
        Source(company_id=company.id, name="TEST approved", url="https://public.test/a", category="market", status="approved", relevance=0.8),
        Source(company_id=company.id, name="TEST pending", url="https://public.test/b", category="customers", status="pending", relevance=0.7),
        Source(company_id=company.id, name="TEST paused", url="https://public.test/c", category="market", status="paused", relevance=0.6),
    ]
    db.add_all(sources)
    db.commit()
    return company, sources


def test_prompt_receives_previous_and_new_context_and_preserves_sources(db, setup_company, monkeypatch):
    company, sources = setup_company
    seen = {}

    def ask(prompt, model, **kwargs):
        seen['prompt'] = prompt
        return context.RelevanceBatch(items=[
            context.RelevanceItem(source_id=sources[0].id, relevance=0.1, reason="No longer relevant"),
            context.RelevanceItem(source_id=999999, relevance=0.1, reason="Invalid id"),
        ])

    monkeypatch.setattr(context.llm, "ask", ask)
    result = context.reassess(db, company, "New priorities", run_discovery=False)
    assert "Previous context: Old priorities\n" in seen['prompt']
    assert "New context: New priorities\n" in seen['prompt']
    assert result['previous_context'] == "Old priorities"
    assert result['new_context'] == "New priorities"
    assert [item['source_id'] for item in result['recommended_removal']] == [sources[0].id]
    db.expire_all()
    assert db.get(Company, company.id).context == "New priorities"
    persisted = list(db.scalars(select(Source).where(Source.company_id == company.id)).all())
    assert len(persisted) == 3
    assert [s.status for s in persisted] == ["approved", "pending", "paused"]
    assert persisted[1].relevance == 0.7  # omitted by model, not silently changed
    assert persisted[2].relevance == 0.6  # paused source not rescored or deleted


def test_scoring_failure_does_not_persist_context_or_alter_sources(db, setup_company, monkeypatch):
    company, sources = setup_company
    company_id, source_id = company.id, sources[0].id

    def fail(*args, **kwargs):
        raise RuntimeError("TEST model unavailable")

    monkeypatch.setattr(context.llm, "ask", fail)
    with pytest.raises(RuntimeError, match="model unavailable"):
        context.reassess(db, company, "New priorities")
    # Check the live identity map before rollback as well as persisted state.
    assert company.context == "Old priorities"
    assert sources[0].relevance == 0.8
    assert [source.status for source in sources] == ["approved", "pending", "paused"]
    db.rollback()
    assert db.get(Company, company_id).context == "Old priorities"
    assert db.get(Source, source_id).relevance == 0.8
    assert len(db.scalars(select(Source).where(Source.company_id == company_id)).all()) == 3


def test_discovery_failure_reports_partial_result_and_keeps_scoring(db, setup_company, monkeypatch):
    company, sources = setup_company
    source_id = sources[0].id
    monkeypatch.setattr(context.llm, "ask", lambda *a, **k: context.RelevanceBatch(items=[
        context.RelevanceItem(source_id=source_id, relevance=0.2, reason="Changed focus")
    ]))

    def fail(*args, **kwargs):
        raise discovery.DiscoveryError("TEST discovery unavailable")

    monkeypatch.setattr(discovery, "discover", fail)
    result = context.reassess(db, company, "New priorities")
    assert result['discovery']['error'] == "TEST discovery unavailable"
    assert result['status'] == 'partial'
    assert result['scored'] == 1
    db.expire_all()
    assert db.get(Company, company.id).context == "New priorities"
    assert db.get(Source, source_id).relevance == 0.2
    assert len(db.scalars(select(Source).where(Source.company_id == company.id)).all()) == 3


def test_no_sources_persists_context_without_calling_model(db, monkeypatch):
    company = Company(name="TEST empty", website="https://public.test", context="Old priorities")
    db.add(company)
    db.commit()
    monkeypatch.setattr(context.llm, "ask", lambda *a, **k: pytest.fail("model must not be called"))
    result = context.reassess(db, company, "New priorities", run_discovery=False)
    db.expire_all()
    assert result['previous_context'] == "Old priorities"
    assert result['scored'] == 0
    assert db.get(Company, company.id).context == "New priorities"


def test_no_sources_still_runs_requested_discovery(db, monkeypatch):
    company = Company(name="TEST empty", website="https://public.test", context="Old")
    db.add(company)
    db.commit()
    seen = []
    monkeypatch.setattr(context.llm, "ask", lambda *a, **k: pytest.fail("no scoring needed"))
    def discover(session, target):
        seen.append(target.context)
        return {"created_count": 0, "dropped_count": 0, "counts_by_category": {}}
    monkeypatch.setattr(discovery, "discover", discover)
    result = context.reassess(db, company, "New")
    assert seen == ["New"]
    assert result['status'] == 'ok'
    assert result['discovery']['created_count'] == 0


def test_response_reports_omitted_duplicate_and_invalid_ids(db, setup_company, monkeypatch):
    company, sources = setup_company
    sid = sources[0].id
    monkeypatch.setattr(context.llm, "ask", lambda *a, **k: context.RelevanceBatch(items=[
        context.RelevanceItem(source_id=sid, relevance=0.2, reason="first"),
        context.RelevanceItem(source_id=sid, relevance=0.9, reason="duplicate"),
        context.RelevanceItem(source_id=999999, relevance=0.5, reason="invalid"),
    ]))
    result = context.reassess(db, company, "New", run_discovery=False)
    assert result['status'] == 'partial'
    assert result['duplicate_source_ids'] == [sid]
    assert result['invalid_source_ids'] == [999999]
    assert result['omitted_source_ids'] == [sources[1].id]
    assert result['scored'] == 1 and sources[0].relevance == 0.2
    assert len(result['recommended_removal']) == 1
    assert len(db.scalars(select(Source).where(Source.company_id == company.id)).all()) == 3
