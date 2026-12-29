"""Synthetic regression tests; these do not establish live source quality."""
from datetime import datetime, timedelta, timezone
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

import audit
import crawler
import discovery
from db import Base, Company, JobLog, Record, RecordChange, Source
from safe_fetch import FetchResult


def test_change_history_and_near_duplicate_preserved():
    engine = create_engine('sqlite://', poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as db:
        c = Company(name='Synthetic', website='https://example.test', context='')
        db.add(c); db.flush()
        s = Source(company_id=c.id, name='S', url='https://example.test', category='market', status='approved')
        db.add(s); db.flush()
        text = ' '.join('word' + str(i) for i in range(80))
        assert crawler.store_item(db, c, s, {'url': 'https://example.test/a', 'text': text}) == 'new'
        assert crawler.store_item(db, c, s, {'url': 'https://example.test/a', 'text': text + ' additional'}) == 'updated'
        assert crawler.store_item(db, c, s, {'url': 'https://example.test/b', 'text': text + ' extra'}) == 'new'
        changes = db.scalars(select(RecordChange).order_by(RecordChange.id)).all()
        assert [c.kind for c in changes] == ['minor_update', 'near_duplicate']
        assert len(db.scalars(select(Record)).all()) == 3
        assert changes[0].previous_record_id != changes[0].record_id


def test_audit_recommendations_persist_and_never_remove(monkeypatch):
    engine = create_engine('sqlite://', poolclass=StaticPool)
    Base.metadata.create_all(engine)
    monkeypatch.setattr(audit.safe_fetch, 'fetch', lambda url: FetchResult(url=url, status=200, text='ok', content=b'ok'))
    monkeypatch.setattr(discovery, 'discover', lambda db, company: {'status': 'ok', 'created': [{'id': 999}]})
    with Session(engine, expire_on_commit=False) as db:
        c = Company(name='Synthetic', website='https://example.test', context='')
        db.add(c); db.flush()
        a = Source(company_id=c.id, name='A', url='https://example.test/a', category='market', status='approved', relevance=0.8)
        b = Source(company_id=c.id, name='B', url='https://example.test/a', category='market', status='approved')
        db.add_all([a, b]); db.flush()
        db.add(Record(company_id=c.id, source_id=a.id, url=a.url, text='old', title='old', content_hash='a'*64, discovered=datetime.now(timezone.utc)-timedelta(days=100)))
        db.commit()
        audit.audit_sources(db, c)
        a.relevance = 0.3; db.commit()
        result = audit.audit_sources(db, c)
        assert result['duplicates'] and result['inactive'] and result['declining_relevance']
        assert {r['action'] for r in result['recommendations']} == {'review_removal', 'review_addition'}
        assert db.get(Source, a.id).status == 'approved'
        assert len(db.scalars(select(JobLog).where(JobLog.job == 'source_audit')).all()) == 2


def test_evidence_normalization_and_safe_redirect_identity():
    from evidence import matches_evidence
    from competitors import _normalise_site, _same_site
    assert matches_evidence('Café & freight services', '<p>Cafe\u0301&nbsp;&amp; freight services</p>')
    assert not matches_evidence('Café & fabricated services', '<p>Cafe\u0301&nbsp;&amp; freight services</p>')
    assert _normalise_site('EXAMPLE.com:443/about?tracking=1') == 'https://example.com/about'
    assert _same_site('https://example.com', 'https://www.example.com')
    assert _same_site('https://example.com', 'https://news.example.com')
    assert not _same_site('https://example.com', 'https://example.com.evil.test')
    assert not _same_site('https://co.uk', 'https://evil.co.uk')
