from app.services.ai_providers import (
    AICompletion,
    AIProviderError,
    AIProviderRouter,
)


class FakeProvider:
    def __init__(self, name: str, result: str = "ok", fail: bool = False):
        self.name = name
        self.model = "test-model"
        self.result = result
        self.fail = fail
        self.calls = 0

    def complete(self, system: str, user: str) -> AICompletion:
        self.calls += 1
        if self.fail:
            raise AIProviderError("provider unavailable")
        return AICompletion(self.result, self.name, self.model)


def test_router_uses_primary_provider():
    primary = FakeProvider("openai", "primary response")
    fallback = FakeProvider("gemini", "fallback response")
    result = AIProviderRouter(primary, fallback).complete("system", "user")
    assert result is not None
    assert result.text == "primary response"
    assert result.provider == "openai"
    assert primary.calls == 1
    assert fallback.calls == 0


def test_router_falls_back_when_primary_fails():
    primary = FakeProvider("openai", fail=True)
    fallback = FakeProvider("gemini", "fallback response")
    result = AIProviderRouter(primary, fallback).complete("system", "user")
    assert result is not None
    assert result.text == "fallback response"
    assert result.provider == "gemini"
    assert primary.calls == 1
    assert fallback.calls == 1


def test_router_propagates_when_all_configured_providers_fail():
    primary = FakeProvider("openai", fail=True)
    fallback = FakeProvider("gemini", fail=True)
    try:
        AIProviderRouter(primary, fallback).complete("system", "user")
    except AIProviderError:
        pass
    else:
        raise AssertionError("Expected provider error")


def test_router_without_primary_is_disabled():
    assert AIProviderRouter(None).complete("system", "user") is None
