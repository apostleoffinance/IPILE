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


def test_openai_adapter_normalizes_chat_completion(monkeypatch):
    from app.services.ai_providers import OpenAIProvider

    captured = {}

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": "  Verified answer  "}}]}

    def fake_post(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return Response()

    monkeypatch.setattr("app.services.ai_providers.httpx.post", fake_post)
    result = OpenAIProvider("secret", "test-model").complete("system", "user")
    assert result.text == "Verified answer"
    assert result.provider == "openai"
    assert captured["headers"]["Authorization"] == "Bearer secret"
    assert captured["json"]["messages"][0]["role"] == "system"


def test_gemini_adapter_uses_header_for_api_key(monkeypatch):
    from app.services.ai_providers import GeminiProvider

    captured = {}

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "candidates": [
                    {"content": {"parts": [{"text": "Gemini "}, {"text": "answer"}]}}
                ]
            }

    def fake_post(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return Response()

    monkeypatch.setattr("app.services.ai_providers.httpx.post", fake_post)
    result = GeminiProvider("secret", "test-model").complete("system", "user")
    assert result.text == "Gemini answer"
    assert result.provider == "gemini"
    assert captured["headers"]["x-goog-api-key"] == "secret"
    assert "secret" not in captured["url"]


def test_provider_adapter_rejects_missing_credentials():
    from app.services.ai_providers import GeminiProvider, OpenAIProvider

    for provider in (OpenAIProvider("", "test"), GeminiProvider("", "test")):
        try:
            provider.complete("system", "user")
        except AIProviderError:
            pass
        else:
            raise AssertionError("Expected missing credential error")


def test_configured_router_uses_only_available_provider():
    from types import SimpleNamespace

    from app.services.ai_providers import build_provider_router

    settings = SimpleNamespace(
        ai_provider_timeout_seconds=10,
        openai_api_key="",
        openai_model="openai-test",
        gemini_api_key="gemini-secret",
        gemini_model="gemini-test",
        ai_primary_provider="openai",
        ai_fallback_provider="gemini",
    )
    router = build_provider_router(settings)
    assert router.primary is not None
    assert router.primary.name == "gemini"
    assert router.fallback is None


def test_external_provider_is_disabled_until_privacy_gateway():
    from types import SimpleNamespace

    from app.services.ai_providers import configured_ai_model

    settings = SimpleNamespace(ai_external_provider_enabled=False)
    assert configured_ai_model(settings) is None


def test_openai_structured_tool_call_adapter(monkeypatch):
    from app.services.ai_providers import OpenAIProvider

    captured = {}

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "choices": [{
                    "message": {
                        "content": None,
                        "tool_calls": [{
                            "id": "call_123",
                            "type": "function",
                            "function": {
                                "name": "preview_allocation",
                                "arguments": (
                                    '{"income_mode":"hypothetical",'
                                    '"hypothetical_income":"250000"}'
                                ),
                            },
                        }],
                    },
                }],
            }

    def fake_post(url, **kwargs):
        captured.update(kwargs)
        return Response()

    monkeypatch.setattr("app.services.ai_providers.httpx.post", fake_post)
    result = OpenAIProvider("secret", "test-model").complete_with_tools(
        "system", "allocate 250000", [{
            "name": "preview_allocation",
            "description": "Preview only",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        }],
    )
    assert result.provider == "openai"
    assert result.text is None
    assert result.tool_calls[0].name == "preview_allocation"
    assert result.tool_calls[0].arguments["hypothetical_income"] == "250000"
    assert result.tool_calls[0].call_id == "call_123"
    assert captured["json"]["parallel_tool_calls"] is False


def test_gemini_structured_tool_call_adapter(monkeypatch):
    from app.services.ai_providers import GeminiProvider

    captured = {}

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "candidates": [{
                    "content": {
                        "parts": [
                            {"text": "I will preview that."},
                            {"functionCall": {
                                "name": "get_budgets",
                                "args": {},
                            }},
                        ],
                    },
                }],
            }

    def fake_post(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return Response()

    monkeypatch.setattr("app.services.ai_providers.httpx.post", fake_post)
    result = GeminiProvider("secret", "test-model").complete_with_tools(
        "system", "show budgets", [{
            "name": "get_budgets",
            "description": "Read budgets",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        }],
    )
    assert result.provider == "gemini"
    assert result.text == "I will preview that."
    assert result.tool_calls[0].name == "get_budgets"
    assert result.tool_calls[0].arguments == {}
    assert captured["headers"]["x-goog-api-key"] == "secret"
    assert "secret" not in captured["url"]
    declaration = captured["json"]["tools"][0]["functionDeclarations"][0]
    assert declaration["name"] == "get_budgets"
    assert declaration["parameters"]["type"] == "OBJECT"
    assert "additionalProperties" not in declaration["parameters"]


def test_openai_structured_tool_call_rejects_malformed_arguments(monkeypatch):
    from app.services.ai_providers import OpenAIProvider

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "choices": [{
                    "message": {
                        "content": None,
                        "tool_calls": [{
                            "id": "call_bad",
                            "function": {"name": "preview_allocation", "arguments": "[]"},
                        }],
                    },
                }],
            }

    monkeypatch.setattr(
        "app.services.ai_providers.httpx.post",
        lambda *args, **kwargs: Response(),
    )
    try:
        OpenAIProvider("secret", "test-model").complete_with_tools(
            "system", "user", [{
                "name": "preview_allocation",
                "parameters": {"type": "object"},
            }],
        )
    except AIProviderError as exc:
        assert "malformed tool arguments" in str(exc).lower()
    else:
        raise AssertionError("Expected malformed tool response to be rejected")


def test_tool_call_router_falls_back_to_secondary_provider():
    from app.services.ai_providers import (
        AIProviderError,
        AIProviderRouter,
        AIToolCompletion,
    )

    class ToolProvider:
        def __init__(self, name, fail=False):
            self.name = name
            self.model = "test-model"
            self.fail = fail
            self.calls = 0

        def complete(self, system, user):
            raise NotImplementedError

        def complete_with_tools(self, system, user, tools):
            self.calls += 1
            if self.fail:
                raise AIProviderError("unavailable")
            return AIToolCompletion(
                text="fallback answer",
                tool_calls=(),
                provider=self.name,
                model=self.model,
            )

    primary = ToolProvider("openai", fail=True)
    fallback = ToolProvider("gemini")
    result = AIProviderRouter(primary, fallback).complete_with_tools(
        "system", "user", [{"name": "get_budgets", "parameters": {"type": "object"}}]
    )
    assert result is not None
    assert result.provider == "gemini"
    assert primary.calls == 1
    assert fallback.calls == 1


def test_gemini_schema_translates_nullable_json_schema_types():
    from app.services.ai_providers import _to_gemini_schema

    converted = _to_gemini_schema({
        "type": "object",
        "properties": {
            "optional_amount": {"type": ["string", "null"]},
        },
        "additionalProperties": False,
    })
    assert converted["type"] == "OBJECT"
    assert converted["properties"]["optional_amount"] == {
        "type": "STRING",
        "nullable": True,
    }
    assert "additionalProperties" not in converted
}
