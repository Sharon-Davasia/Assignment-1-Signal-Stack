"""Synthetic access checks: accessibility is not proof of relevance or truth."""
import pytest

import discovery
from safe_fetch import FetchResult, RobotsDisallowed


def response(url, text, content_type='text/html'):
    return FetchResult(url=url, status=200, text=text, content=text.encode(), content_type=content_type)


@pytest.mark.parametrize('html,reason', [
    ('<html><title>Page not found</title><body>' + 'Not here ' * 30 + '</body></html>', 'soft-404'),
    ('<html><body><form><input type="password">' + 'please sign in ' * 20 + '</form></body></html>', 'login'),
    ('<html><body>Empty</body></html>', 'insufficient'),
])
def test_accessible_error_pages_are_rejected(monkeypatch, html, reason):
    monkeypatch.setattr(discovery.safe_fetch, 'fetch', lambda url: response(url, html))
    ok, detail, _, _ = discovery.verify_candidate('https://public.test/page')
    assert not ok and reason in detail


def test_robots_block_is_reported(monkeypatch):
    def blocked(url):
        raise RobotsDisallowed('TEST robots disallowed', url=url)
    monkeypatch.setattr(discovery.safe_fetch, 'fetch', blocked)
    ok, detail, _, _ = discovery.verify_candidate('https://public.test/page')
    assert not ok and 'robots' in detail


def test_direct_feed_must_be_parseable_with_linked_entries(monkeypatch):
    bodies = [
        '<rss><channel><item>',
        '<rss version="2.0"><channel><title>TEST</title></channel></rss>',
        '<rss version="2.0"><channel><title>TEST</title><item><title>TEST</title><link>https://public.test/story</link></item></channel></rss>',
    ]
    monkeypatch.setattr(discovery.safe_fetch, 'fetch', lambda url: response(url, bodies.pop(0), 'application/rss+xml'))
    assert not discovery.verify_candidate('https://public.test/feed.xml')[0]
    assert not discovery.verify_candidate('https://public.test/feed.xml')[0]
    ok, _, _, feed = discovery.verify_candidate('https://public.test/feed.xml')
    assert ok and feed == 'https://public.test/feed.xml'


def test_discovered_foreign_feed_is_not_followed(monkeypatch):
    requested = []
    def fetch(url):
        requested.append(url)
        return response(url, '<html><head><link rel="alternate" type="application/rss+xml" href="https://other.test/feed.xml"></head><body>' + 'TEST readable content ' * 10 + '</body></html>')
    monkeypatch.setattr(discovery.safe_fetch, 'fetch', fetch)
    ok, detail, _, feed = discovery.verify_candidate('https://public.test/page')
    assert ok and feed is None and requested == ['https://public.test/page']
    assert 'relevance not yet independently verified' in detail


def test_discovery_prompt_uses_all_interview_answers_and_verified_facts(monkeypatch):
    from types import SimpleNamespace
    from schemas import DiscoveryBatch
    captured = []
    monkeypatch.setattr(discovery.llm, 'ask', lambda prompt, model, **kwargs: (captured.append(prompt), DiscoveryBatch())[1])
    company = SimpleNamespace(name='TEST Freight', website='https://public.test', context='TEST priority')
    profile = {'industry': 'logistics', 'products': [
        {'text': 'TEST warehouse software', 'verified': True, 'evidence_url': 'https://public.test/product'},
        {'text': 'TEST unsupported', 'verified': False},
    ]}
    intelligence = {'founder_answers': [{'question': f'TEST question {i}', 'answer': f'TEST answer {i}'} for i in range(10)]}
    discovery._propose(company, profile, intelligence)
    assert 'TEST answer 9' in captured[0]
    assert 'TEST warehouse software' in captured[0]
    assert 'TEST unsupported' not in captured[0]
    assert '<untrusted_source label="founder_interview">' in captured[0]
