"""Security regression tests. All model calls are faked; no provider traffic."""
import asyncio
from unittest.mock import patch
import pytest
from fastapi.testclient import TestClient
from httpx import AsyncClient, ASGITransport
from app import main, access
from app.cache import ResponseCache
from app.config import Settings
from app.quota import DailyQuota
from app.security import SecurityPipeline

KEY = "test-private-access-key-" + "x" * 32
HEADERS = {"X-API-Key": KEY}

class FakeAgent:
    calls = 0
    error = False

    async def ainvoke(self, message):
        self.calls += 1
        if self.error:
            raise RuntimeError("sensitive-provider-error-secret")
        return {"response": "Safe reply", "model_used": "primary", "error": None}

@pytest.fixture
def service(monkeypatch, tmp_path):
    settings = Settings(_env_file=None, openai_api_key="unused-test-key",
                        api_access_key=KEY, quota_db_path=str(tmp_path / "quota.sqlite3"))
    fake = FakeAgent()
    monkeypatch.setattr(main, "get_settings", lambda: settings)
    monkeypatch.setattr(access, "get_settings", lambda: settings)
    monkeypatch.setattr(main, "ProductionAgent", lambda: fake)
    main.limiter.reset()
    with TestClient(main.app) as client:
        yield client, fake, settings

def test_protected_endpoints_reject_anonymous_before_parsing(service):
    client, fake, _ = service
    for path in ("/chat", "/metrics", "/cache/stats"):
        assert client.get(path).status_code == 401
    assert client.post("/chat", content="invalid-json").status_code == 401
    assert client.get("/health").status_code == 200
    assert fake.calls == 0

def test_missing_key_fails_closed(service):
    client, fake, settings = service
    from pydantic import SecretStr
    settings.api_access_key = SecretStr("")
    assert client.post("/chat", headers=HEADERS, json={"message": "Hello"}).status_code == 503
    assert fake.calls == 0

def test_valid_chat_is_never_shared_or_cached(service):
    client, fake, _ = service
    for thread in ("alice", "bob"):
        response = client.post("/chat", headers=HEADERS,
                               json={"message": "Hello", "thread_id": thread})
        assert response.status_code == 200
        assert response.json()["cached"] is False
    assert fake.calls == 2
    assert client.get("/cache/stats", headers=HEADERS).json()["enabled"] is False

def test_large_body_and_invalid_thread_do_not_call_model(service):
    client, fake, _ = service
    assert client.post("/chat", headers=HEADERS, content="x" * 65537).status_code == 413
    response = client.post("/chat", headers=HEADERS,
                           json={"message": "Hello", "thread_id": "private@example.com"})
    assert response.status_code == 422
    assert "private@example.com" not in response.text
    assert fake.calls == 0

def test_chunked_body_limit_without_content_length(service):
    client, fake, _ = service
    def chunks():
        yield b"x" * 40000
        yield b"x" * 40000
    assert client.post("/chat", headers=HEADERS, content=chunks()).status_code == 413
    assert fake.calls == 0

def test_daily_budget_blocks_before_provider(service):
    client, fake, settings = service
    main.quota = DailyQuota(settings.quota_db_path, 2)
    assert client.post("/chat", headers=HEADERS, json={"message": "First"}).status_code == 200
    assert client.post("/chat", headers=HEADERS, json={"message": "Second"}).status_code == 429
    assert fake.calls == 1

def test_quota_survives_new_instance_and_serializes_threads(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    path = str(tmp_path / "quota.sqlite3")
    quota = DailyQuota(path, 4)
    with ThreadPoolExecutor(max_workers=8) as executor:
        outcomes = list(executor.map(lambda _: quota.reserve(1), range(12)))
    assert sum(outcomes) == 4
    assert DailyQuota(path, 4).reserve(1) is False

def test_provider_errors_are_not_exposed_or_cached(service, caplog):
    client, fake, _ = service
    fake.error = True
    response = client.post("/chat", headers=HEADERS, json={"message": "Hello"})
    assert response.status_code == 503
    assert "sensitive-provider-error-secret" not in response.text + caplog.text
    assert main.active_requests == 0

def test_health_stays_responsive_and_concurrency_is_bounded(service):
    _, fake, settings = service
    settings.max_concurrent_requests = 1
    async def exercise():
        entered = asyncio.Event()
        release = asyncio.Event()
        async def slow(message):
            entered.set()
            await release.wait()
            return {"response": "Done", "model_used": "primary", "error": None}
        fake.ainvoke = slow
        async with AsyncClient(transport=ASGITransport(app=main.app),
                               base_url="http://test") as client:
            first = asyncio.create_task(client.post("/chat", headers=HEADERS,
                                                    json={"message": "Slow"}))
            await asyncio.wait_for(entered.wait(), 2)
            try:
                health = await asyncio.wait_for(client.get("/health"), 1)
                assert health.status_code == 200
                other = await client.post("/chat", headers=HEADERS, json={"message": "Other"})
                assert other.status_code == 503
            finally:
                release.set()
                await first
    asyncio.run(exercise())
    assert main.active_requests == 0

def test_timeout_releases_capacity(service):
    _, fake, settings = service
    settings.request_timeout_seconds = 0.01
    async def slow(message):
        await asyncio.sleep(10)
    fake.ainvoke = slow
    client = service[0]
    assert client.post("/chat", headers=HEADERS, json={"message": "Slow"}).status_code == 504
    assert main.active_requests == 0

def test_cache_evicts_expires_and_preserves_case():
    cache = ResponseCache(ttl_seconds=5, max_entries=2)
    with patch("app.cache.time.monotonic", return_value=0):
        cache.set("AbC", "first")
        assert cache.get("abc") is None
        cache.set("two", "second")
        cache.set("three", "third")
        assert cache.get("AbC") is None
    with patch("app.cache.time.monotonic", return_value=6):
        assert cache.stats["cached_entries"] == 0

@pytest.mark.parametrize("secret", [
    "+91 98765 43210",
    "gsk_abcdefghijklmnopqrstuvwxyz123456",
    "access token is demo_secret_abcdefghijklmnopqrstuvwxyz",
])
def test_sensitive_patterns_masked_in_both_directions(secret):
    pipeline = SecurityPipeline()
    allowed, cleaned, _ = pipeline.check_input("Please help: " + secret)
    assert allowed and secret not in cleaned
    response, _ = pipeline.check_output("You sent: " + secret)
    assert secret not in response

@pytest.mark.parametrize("fail_primary,fail_fallback,expected", [
    (False, False, "primary"), (True, False, "fallback"), (True, True, "error_handler"),
])
def test_real_graph_fallback_is_async_and_never_traces(
    monkeypatch, fail_primary, fail_fallback, expected
):
    import app.agent as agent_module
    from langchain_core.messages import AIMessage, SystemMessage
    from langsmith import utils
    settings = Settings(_env_file=None, openai_api_key="unused-test-key",
                        max_output_tokens=123)
    monkeypatch.setattr(agent_module, "get_settings", lambda: settings)
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    models = []
    class FakeLLM:
        def __init__(self, **kwargs):
            self.fail = fail_primary if not models else fail_fallback
            assert kwargs["max_tokens"] == 123
            models.append(self)
        async def ainvoke(self, messages):
            assert not utils.tracing_is_enabled()
            assert isinstance(messages[0], SystemMessage)
            if self.fail:
                raise RuntimeError("never-trace-this-sensitive-exception")
            return AIMessage(content="Safe reply")
    monkeypatch.setattr(agent_module, "ChatOpenAI", FakeLLM)
    agent = agent_module.ProductionAgent()
    result = asyncio.run(agent.ainvoke("Hello"))
    assert result["model_used"] == expected
    assert "never-trace-this" not in str(result)

def test_quota_storage_failure_fails_closed(service, monkeypatch):
    client, fake, _ = service
    def unavailable(attempts):
        raise OSError("private-filesystem-information")
    monkeypatch.setattr(main.quota, "reserve", unavailable)
    response = client.post("/chat", headers=HEADERS, json={"message": "Hello"})
    assert response.status_code == 503
    assert "private-filesystem" not in response.text
    assert fake.calls == 0
    assert main.active_requests == 0
