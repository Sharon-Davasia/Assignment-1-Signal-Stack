"""Unit tests for llm.healthcheck and Groq error handling."""

from __future__ import annotations

import llm


def test_healthcheck_uses_reasoning_safe_max_tokens(monkeypatch) -> None:
    captured: dict = {}

    class _FakeChoice:
        class message:
            content = '{"status": "ok", "echo": "signal-stack"}'

    class _FakeResp:
        choices = [_FakeChoice()]

    class _FakeCompletions:
        def create(self, **kwargs):
            captured.update(kwargs)
            return _FakeResp()

    class _FakeChat:
        completions = _FakeCompletions()

    class _FakeClient:
        chat = _FakeChat()

    monkeypatch.setattr(llm, "_get_client", lambda: _FakeClient())

    out = llm.healthcheck()
    assert out["status"] == "ok"
    assert out["echo"] == "signal-stack"
    assert captured["max_tokens"] >= 400


def test_8000_tpm_budget_waits_for_rolling_window(monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(llm.time, 'monotonic', lambda: clock[0])
    monkeypatch.setattr(llm.time, 'sleep', lambda seconds: clock.__setitem__(0, clock[0] + seconds))
    budget = llm.TokenBudget(8000, 30)
    budget.acquire(5000, 200)
    budget.acquire(3500, 200)
    assert clock[0] == 160.0
    assert sum(n for _, n in budget.events) == 3500


def test_429_retry_after_and_provider_headers(monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(llm.time, 'monotonic', lambda: clock[0])
    monkeypatch.setattr(llm.time, 'sleep', lambda seconds: clock.__setitem__(0, clock[0] + seconds))
    monkeypatch.setattr(llm, '_budget', llm.TokenBudget(8000, 30))
    class Error(Exception):
        status_code = 429
        response = type('Response', (), {'headers': {'retry-after': '3', 'x-ratelimit-reset-tokens': '4s'}})()
    class Completions:
        n = 0
        def create(self, **kwargs):
            self.n += 1
            if self.n == 1:
                raise Error('rate limited')
            return type('Response', (), {'choices': [type('Choice', (), {'message': type('Message', (), {'content': '{"status":"ok","echo":"x"}'})()})()]})()
    completions = Completions()
    client = type('Client', (), {'chat': type('Chat', (), {'completions': completions})()})()
    monkeypatch.setattr(llm, '_get_client', lambda: client)
    class Ping(llm.BaseModel):
        status: str
        echo: str
    assert llm.ask('ping', Ping, max_tokens=400).status == 'ok'
    assert clock[0] == 104.0 and completions.n == 2


def test_budget_is_shared_between_threads():
    from concurrent.futures import ThreadPoolExecutor
    budget = llm.TokenBudget(8000, 30)
    with ThreadPoolExecutor(max_workers=10) as pool:
        list(pool.map(lambda _: budget.acquire(700, None), range(10)))
    assert len(budget.events) == 10
    assert sum(amount for _, amount in budget.events) == 7000
