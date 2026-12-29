"""Synthetic tests of competitor identity and citation binding."""
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

import competitors
from db import Base, Company
from safe_fetch import FetchFailed, FetchResult
from schemas import CompetitorCandidate, CompetitorCandidateList, CompetitorProfile, CompetitorProfileBatch


def test_cross_company_evidence_rejected_and_prior_profile_retained(monkeypatch):
    engine = create_engine('sqlite://')
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as db:
        company = Company(name='TEST target', website='https://target.test', profile={
            'summary': 'TEST enterprise planning',
            'likely_competitors': [{'name': 'Rival A', 'website': 'https://a.test'}],
            'competitors_researched': [{'name': 'Prior', 'website': 'https://prior.test', 'evidence_url': 'https://prior.test'}],
        })
        db.add(company)
        db.commit()
        calls = []
        def fetch(url, **kwargs):
            calls.append(url)
            text = ('Rival A enterprise planning tools. ' if 'a.test' in url else 'Rival B inventory tracking tools. ') * 4
            return FetchResult(url=url, status=200, text=f'<html><body>{text}</body></html>', content=b'')
        def ask(prompt, model, **kwargs):
            if model is CompetitorCandidateList:
                return CompetitorCandidateList(competitors=[CompetitorCandidate(name='Rival B', website='https://b.test')])
            return CompetitorProfileBatch(profiles=[
                CompetitorProfile(name='Rival A', website='https://a.test', evidence_url='https://b.test',
                    evidence_excerpt='Rival B inventory tracking tools.', overlap_explanation='TEST overlap', competitor_type='direct'),
                CompetitorProfile(name='Rival B', website='https://b.test', evidence_url='https://b.test',
                    evidence_excerpt='Rival B inventory tracking tools.', overlap_explanation='TEST substitute', competitor_type='substitute'),
            ])
        monkeypatch.setattr(competitors.safe_fetch, 'fetch', fetch)
        monkeypatch.setattr(competitors.llm, 'ask', ask)
        result = competitors.discover_competitors(db, company)
        assert 'https://a.test' in calls  # research hints use website, not only url
        assert [x['name'] for x in result['competitors']] == ['Rival B']
        assert result['competitors'][0]['evidence_excerpt'] == 'Rival B inventory tracking tools.'
        assert any('evidence' in x['reason'] for x in result['failed'])
        assert company.profile['competitors_history'][-1]['name'] == 'Prior'
        assert company.profile['competitors_history'][-1]['qualification_status'] == 'legacy_unqualified'
    engine.dispose()


def test_failed_refresh_does_not_erase_prior_profiles(monkeypatch):
    engine = create_engine('sqlite://')
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as db:
        prior = {'name': 'Prior', 'website': 'https://prior.test', 'evidence_url': 'https://prior.test'}
        company = Company(name='TEST target', website='https://target.test', profile={'competitors_researched': [prior]})
        db.add(company)
        db.commit()
        monkeypatch.setattr(competitors.llm, 'ask', lambda *a, **k: CompetitorCandidateList(
            competitors=[CompetitorCandidate(name='TEST unavailable', website='https://unavailable.test')]))
        def fail(url, **kwargs):
            raise FetchFailed('offline', url=url)
        monkeypatch.setattr(competitors.safe_fetch, 'fetch', fail)
        result = competitors.discover_competitors(db, company)
        assert result['competitors'] == []
        assert result['historical_competitors'][0]['name'] == prior['name']
        assert result['historical_competitors'][0]['qualification_status'] == 'legacy_unqualified'
        assert len(result['failed']) == 1
    engine.dispose()


def test_brand_normalization_and_redirect_to_target_rejected(monkeypatch):
    assert competitors._identity('Rival-A, Inc.') == competitors._identity('RIVAL A')
    engine = create_engine('sqlite://')
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as db:
        company = Company(name='TEST target', website='https://target.test', profile={'summary': 'TEST'})
        db.add(company); db.commit()
        monkeypatch.setattr(competitors.llm, 'ask', lambda *a, **k: CompetitorCandidateList(
            competitors=[CompetitorCandidate(name='Rival', website='https://rival.test')]))
        monkeypatch.setattr(competitors.safe_fetch, 'fetch', lambda url, **kwargs: FetchResult(
            url='https://target.test', status=200, text='Rival ' * 40, content=b''))
        result = competitors.discover_competitors(db, company)
        assert result['qualified_this_run'] == 0
        assert 'redirected' in result['failed'][0]['reason']
    engine.dispose()
