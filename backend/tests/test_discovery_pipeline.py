"""Offline synthetic integration tests for discovery and persistence."""
import json
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

import discovery
import discovery_pipeline as pipeline
import llm
from db import Base, Company, DiscoveryCandidate, Source
from safe_fetch import FetchResult


def fixture_page(url, body):
    return FetchResult(url=url, status=200, text=body, content=body.encode(), content_type='text/html')


def test_non_llm_link_discovery_fallback_and_history(tmp_path, monkeypatch):
    engine = create_engine(f'sqlite:///{tmp_path / "test.db"}')
    Base.metadata.create_all(engine)
    calls = []
    def fetch(url, **kwargs):
        calls.append(url)
        if url == 'https://public.test':
            return fixture_page(url, '<a href="https://other.test/news">Regulatory resources</a><a href="https://other.test/private?token=secret">private</a>')
        return fixture_page(url, '<html><body>' + 'Freight logistics regulation and ports update. ' * 8 + '</body></html>')
    monkeypatch.setattr(pipeline.safe_fetch, 'fetch', fetch)
    def no_model(prompt, model, **kwargs):
        if model is pipeline.SourceRelevance:
            return pipeline.SourceRelevance(relevant=True, reason='Freight regulation matches the company',
                evidence_excerpt='Freight logistics regulation and ports update.')
        raise llm.LLMError('TEST candidate provider unavailable')
    monkeypatch.setattr(discovery.llm, 'ask', no_model)
    with Session(engine, expire_on_commit=False) as db:
        company = Company(name='TEST logistics', website='https://public.test', context='Freight logistics', profile={'summary': 'Freight logistics'})
        db.add(company); db.commit()
        cid = company.id
        result = discovery.discover(db, company)
        assert result['status'] == 'partial'
        assert result['channel_counts']['public_link'] == 1
        assert result['created_count'] == 1
        assert not any('secret' in u for u in calls)
        source = db.scalar(select(Source).where(Source.company_id == cid))
        assert source.status == 'pending'
        assert source.url == 'https://other.test/news'
    with Session(engine) as db:
        event = db.scalar(select(DiscoveryCandidate).where(DiscoveryCandidate.company_id == cid))
        assert event.channel == 'public_link' and event.result == 'qualified'
        assert 'Freight logistics' in event.evidence_excerpt
        assert event.metadata_json['origin'] == 'https://public.test'
        assert db.get(Source, event.source_id).status == 'pending'
    engine.dispose()


def test_reject_irrelevant_page_and_budget(monkeypatch):
    company = Company(name='TEST Freight', website='https://public.test', context='freight logistics', profile={'summary': 'freight logistics'})
    budget = pipeline.Budget(max_requests=1, seconds=30, max_candidates=5)
    monkeypatch.setattr(pipeline.safe_fetch, 'fetch', lambda url, **kwargs: fixture_page(url, '<body>' + 'Garden flowers bloom in spring. ' * 10 + '</body>'))
    candidate = {'url': 'https://other.test', 'category': 'market'}
    result = pipeline.qualify(candidate, pipeline.plan(company), budget)
    assert result['result'] == 'rejected' and 'topical' in result['reason']
    second = pipeline.qualify(candidate, pipeline.plan(company), budget)
    assert second['result'] == 'rejected' and budget.used == 1 and budget.exhausted


def test_distinct_industries_and_context_affect_topics():
    a = Company(name='TEST A', website='https://a.test', context='ocean freight', profile={'summary': 'logistics'})
    b = Company(name='TEST B', website='https://b.test', context='clinical therapies', profile={'summary': 'healthcare'})
    assert 'freight' in pipeline.plan(a)['market']['terms']
    assert 'clinical' in pipeline.plan(b)['market']['terms']
    a.context = 'warehouse robotics'
    assert 'robotics' in pipeline.plan(a)['market']['terms']


def test_new_table_is_created_without_modifying_existing_source_data(tmp_path):
    engine = create_engine(f'sqlite:///{tmp_path / "old.db"}')
    # A database created before candidate history existed.
    with engine.begin() as connection:
        connection.execute(text('CREATE TABLE sources (id INTEGER PRIMARY KEY, name TEXT)'))
        connection.execute(text("INSERT INTO sources VALUES (42, 'TEST preserved')"))
    Base.metadata.create_all(engine)
    Base.metadata.create_all(engine)
    with engine.connect() as connection:
        assert connection.execute(text('SELECT name FROM sources WHERE id=42')).scalar() == 'TEST preserved'
        assert connection.execute(text("SELECT name FROM sqlite_master WHERE name='discovery_candidates'")).scalar() == 'discovery_candidates'
    engine.dispose()


def test_optional_login_is_not_a_wall(monkeypatch):
    page = '<body><p>' + 'Freight logistics news and regulation. ' * 6 + '</p><form><input type="password"></form></body>'
    monkeypatch.setattr(pipeline.safe_fetch, 'fetch', lambda url, **kwargs: fixture_page(url, page))
    monkeypatch.setattr(pipeline.llm, 'ask', lambda *a, **k: pipeline.SourceRelevance(
        relevant=True, reason='Freight news', evidence_excerpt='Freight logistics news and regulation.'))
    company = Company(name='TEST', website='https://public.test', context='freight logistics', profile={'summary':'freight'})
    assert pipeline.qualify({'url':'https://other.test', 'category':'market'}, pipeline.plan(company), pipeline.Budget())['result'] == 'qualified'


def test_irrelevant_keyword_overlap_is_not_sufficient(monkeypatch):
    page = '<body>' + 'A freight train passes a gardening festival. Roses and flowers are celebrated. ' * 4 + '</body>'
    monkeypatch.setattr(pipeline.safe_fetch, 'fetch', lambda url, **kwargs: fixture_page(url, page))
    monkeypatch.setattr(pipeline.llm, 'ask', lambda *a, **k: pipeline.SourceRelevance(
        relevant=False, reason='Incidental transport reference', evidence_excerpt='A freight train passes a gardening festival.'))
    company = Company(name='TEST', website='https://public.test', context='freight logistics', profile={'summary':'freight logistics'})
    result = pipeline.qualify({'url':'https://other.test', 'category':'market'}, pipeline.plan(company), pipeline.Budget())
    assert result['result'] == 'rejected'


def test_evidence_must_match_and_failed_qualifier_is_not_approved(monkeypatch):
    page = '<body>' + 'Freight logistics news and regulation. ' * 6 + '</body>'
    monkeypatch.setattr(pipeline.safe_fetch, 'fetch', lambda url, **kwargs: fixture_page(url, page))
    company = Company(name='TEST', website='https://public.test', context='freight logistics', profile={'summary':'freight'})
    candidate = {'url':'https://other.test', 'category':'market'}
    monkeypatch.setattr(pipeline.llm, 'ask', lambda *a, **k: pipeline.SourceRelevance(
        relevant=True, reason='TEST', evidence_excerpt='A fabricated freight logistics quote.'))
    assert pipeline.qualify(candidate, pipeline.plan(company), pipeline.Budget())['result'] == 'rejected'
    def unavailable(*a, **k):
        raise llm.LLMError('TEST unavailable')
    monkeypatch.setattr(pipeline.llm, 'ask', unavailable)
    assert pipeline.qualify(candidate, pipeline.plan(company), pipeline.Budget())['result'] == 'review_required'


def test_shared_deadline_returns_without_waiting_for_stuck_call():
    import time
    budget = pipeline.Budget(seconds=1, max_requests=3)
    start = time.monotonic()
    try:
        budget.ask(lambda timeout: time.sleep(2))
        assert False, 'expected deadline failure'
    except RuntimeError:
        pass
    assert time.monotonic() - start < 1.8
    assert budget.llm_used == 1 and budget.exhausted


def test_unavailable_qualification_is_persisted_as_partial_not_source(tmp_path, monkeypatch):
    engine = create_engine(f'sqlite:///{tmp_path / "qualification.db"}')
    Base.metadata.create_all(engine)
    def fetch(url, **kwargs):
        if url == 'https://public.test':
            return fixture_page(url, '<a href="https://other.test/news">Market</a>')
        return fixture_page(url, '<body>' + 'Freight logistics regulation and ports update. ' * 8 + '</body>')
    monkeypatch.setattr(pipeline.safe_fetch, 'fetch', fetch)
    def ask(prompt, model, **kwargs):
        if model is pipeline.SourceRelevance:
            raise llm.LLMError('TEST unavailable')
        return discovery.DiscoveryBatch(sources=[])
    monkeypatch.setattr(discovery.llm, 'ask', ask)
    with Session(engine, expire_on_commit=False) as db:
        company = Company(name='TEST', website='https://public.test', context='freight logistics', profile={'summary': 'freight logistics'})
        db.add(company); db.commit()
        result = discovery.discover(db, company)
        assert result['status'] == 'partial' and result['created_count'] == 0
        assert result['errors']
        event = db.scalar(select(DiscoveryCandidate).where(DiscoveryCandidate.company_id == company.id))
        assert event.result == 'review_required' and event.metadata_json['access'] == 'accessible'
        assert event.source_id is None and db.scalars(select(Source)).all() == []
    engine.dispose()


def test_timed_out_calls_have_global_worker_limit(monkeypatch):
    import threading
    import pytest
    release = threading.Event()
    slots = threading.BoundedSemaphore(1)
    monkeypatch.setattr(pipeline, '_NETWORK_SLOTS', slots)
    budget = pipeline.Budget(seconds=5)
    try:
        with pytest.raises(RuntimeError, match='timed out'):
            budget.call(lambda: release.wait(2), timeout=0.01)
        with pytest.raises(RuntimeError, match='capacity exhausted'):
            budget.call(lambda: None, timeout=0.01)
    finally:
        release.set()


def test_resume_fetched_candidate_after_provider_failure(tmp_path, monkeypatch):
    engine = create_engine(f'sqlite:///{tmp_path / "resume.db"}')
    Base.metadata.create_all(engine)
    calls = []
    def fetch(url, **kwargs):
        calls.append(url)
        if url == 'https://public.test':
            return fixture_page(url, '<a href="https://other.test/news">Market</a>')
        return fixture_page(url, '<body>' + 'Freight logistics regulation and ports update. ' * 8 + '</body>')
    monkeypatch.setattr(pipeline.safe_fetch, 'fetch', fetch)
    def unavailable(prompt, model, **kwargs):
        if model is pipeline.SourceRelevance:
            raise llm.LLMError('429')
        return discovery.DiscoveryBatch(sources=[])
    monkeypatch.setattr(discovery.llm, 'ask', unavailable)
    with Session(engine, expire_on_commit=False) as db:
        company = Company(name='TEST', website='https://public.test', context='freight logistics', profile={'summary': 'freight logistics'})
        db.add(company); db.commit()
        assert discovery.discover(db, company)['created_count'] == 0
        event = db.scalar(select(DiscoveryCandidate).where(DiscoveryCandidate.result == 'review_required'))
        assert event.metadata_json['cached_page']['text']
        calls.clear()
        monkeypatch.setattr(discovery.llm, 'ask', lambda prompt, model, **kwargs: pipeline.SourceRelevance(
            relevant=True, reason='Relevant', evidence_excerpt='Freight logistics regulation and ports update.'))
        assert discovery.discover(db, company)['created_count'] == 1
        assert 'https://other.test/news' not in calls
        assert db.get(Source, event.source_id).status == 'pending'


def test_interrupted_run_keeps_queue_and_fetched_page(tmp_path, monkeypatch):
    import pytest
    engine = create_engine(f'sqlite:///{tmp_path / "interrupted.db"}')
    Base.metadata.create_all(engine)
    monkeypatch.setattr(pipeline, 'public_links', lambda *a, **k: ([{'url': 'https://other.test/news', 'name': 'News', 'category': 'market', 'channel': 'public_link', 'topic': 'market', 'origin': 'https://public.test'}], []))
    monkeypatch.setattr(discovery, '_propose', lambda *a, **k: [])
    def interrupt(candidate, topics, budget):
        candidate['_on_fetched']({'url': candidate['url'], 'status': 200, 'text': 'Preserved public text for later assessment', 'content_type': 'text/plain'})
        raise RuntimeError('simulated interruption')
    monkeypatch.setattr(pipeline, 'qualify', interrupt)
    with Session(engine, expire_on_commit=False) as db:
        company = Company(name='TEST', website='https://public.test', context='freight', profile={'summary': 'freight'})
        db.add(company); db.commit(); company_id = company.id
        with pytest.raises(RuntimeError, match='simulated interruption'):
            discovery.discover(db, company)
    with Session(engine) as db:
        event = db.scalar(select(DiscoveryCandidate).where(DiscoveryCandidate.company_id == company_id))
        assert event.result == 'queued' and event.metadata_json['cached_page']['text'].startswith('Preserved')


def test_optional_public_rss_sends_only_public_company_name(monkeypatch):
    urls = []
    monkeypatch.setenv('DISCOVERY_PUBLIC_RSS_SEARCH', '1')
    def fetch(url, **kwargs):
        urls.append(url)
        if 'news.google.com' in url:
            return fixture_page(url, '<rss version="2.0"><channel><title>News</title><item><title>Article</title><link>https://publisher.test/story</link></item></channel></rss>')
        return fixture_page(url, '<html><body>no links</body></html>')
    monkeypatch.setattr(pipeline.safe_fetch, 'fetch', fetch)
    company = Company(name='PublicCo', website='https://public.test', context='SECRET FOUNDER PRIORITY', profile={'summary':'freight'})
    results, _ = pipeline.public_links(company, pipeline.Budget())
    search = next(url for url in urls if 'news.google.com' in url)
    assert 'PublicCo' in search and 'SECRET' not in search and 'PRIORITY' not in search
    assert any(item['url'] == 'https://publisher.test/story' for item in results)
