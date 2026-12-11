"""Provider-neutral AI adapters for IPÌLẸ̀.

Financial calculations remain in IPÌLẸ̀ engines. Providers receive only the
verified prompt assembled by the analyst service; they never receive a DB
session or direct access to household records.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

from app.services.privacy_gateway import provider_context_allowed

MAX_TOOL_CALLS = 4
MAX_TOOL_ARGUMENT_BYTES = 16_384


class AIProviderError(RuntimeError):
    """Raised when an external AI provider cannot complete a request."""


@dataclass(frozen=True)
class AICompletion:
    text: str
    provider: str
    model: str


@dataclass(frozen=True)
class AIModelToolCall:
    """Untrusted model-proposed call; the application must validate it."""

    name: str
    arguments: dict[str, Any]
    call_id: str | None = None


@dataclass(frozen=True)
class AIToolCompletion:
    """Provider-neutral response containing text and/or proposed tool calls."""

    text: str | None
    tool_calls: tuple[AIModelToolCall, ...]
    provider: str
    model: str


class AITextProvider(Protocol):
    name: str
    model: str

    def complete(self, system: str, user: str) -> AICompletion: ...


class AIToolProvider(Protocol):
    name: str
    model: str

    def complete_with_tools(
        self, system: str, user: str, tools: list[dict[str, Any]]
    ) -> AIToolCompletion: ...

    def complete_with_tool_messages(
        self, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> AIToolCompletion: ...


def _validate_tool_definitions(tools: list[dict[str, Any]]) -> None:
    if not isinstance(tools, list) or not tools or len(tools) > 32:
        raise AIProviderError("Invalid tool definition set.")
    for tool in tools:
        if not isinstance(tool, dict) or not isinstance(tool.get("name"), str):
            raise AIProviderError("Invalid tool definition.")
        if not isinstance(tool.get("parameters"), dict):
            raise AIProviderError("Invalid tool parameter schema.")


def _parse_openai_tool_calls(raw_calls: Any) -> tuple[AIModelToolCall, ...]:
    if not isinstance(raw_calls, list) or len(raw_calls) > MAX_TOOL_CALLS:
        raise AIProviderError("Provider returned an invalid number of tool calls.")
    calls: list[AIModelToolCall] = []
    for raw in raw_calls:
        try:
            function = raw["function"]
            name = function["name"]
            raw_arguments = function.get("arguments", "{}")
            if (
                not isinstance(name, str)
                or not name
                or len(name) > 80
                or not isinstance(raw_arguments, str)
            ):
                raise ValueError
            if len(raw_arguments.encode("utf-8")) > MAX_TOOL_ARGUMENT_BYTES:
                raise ValueError
            arguments = json.loads(raw_arguments)
            if not isinstance(arguments, dict):
                raise ValueError
            call_id = raw.get("id")
            if call_id is not None and not isinstance(call_id, str):
                raise ValueError
            calls.append(AIModelToolCall(name, arguments, call_id))
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            raise AIProviderError("Provider returned malformed tool arguments.") from exc
    return tuple(calls)


def _to_gemini_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Translate the registry's JSON Schema subset to Gemini's schema dialect."""
    if not isinstance(schema, dict):
        raise AIProviderError("Invalid Gemini tool schema.")
    converted: dict[str, Any] = {}
    raw_type = schema.get("type")
    if isinstance(raw_type, list):
        non_null_types = [value for value in raw_type if value != "null"]
        if len(non_null_types) != 1:
            raise AIProviderError("Unsupported nullable Gemini tool schema.")
        raw_type = non_null_types[0]
        converted["nullable"] = "null" in schema["type"]
    if isinstance(raw_type, str):
        converted["type"] = raw_type.upper()
    elif raw_type is not None:
        raise AIProviderError("Invalid Gemini tool schema type.")
    for key in ("description", "enum", "format", "nullable", "required"):
        if key in schema and key not in converted:
            converted[key] = schema[key]
    properties = schema.get("properties")
    if properties is not None:
        if not isinstance(properties, dict):
            raise AIProviderError("Invalid Gemini tool schema properties.")
        converted["properties"] = {
            name: _to_gemini_schema(value) for name, value in properties.items()
        }
    if "items" in schema:
        converted["items"] = _to_gemini_schema(schema["items"])
    return converted


def _parse_gemini_tool_calls(parts: Any) -> tuple[AIModelToolCall, ...]:
    if not isinstance(parts, list):
        raise AIProviderError("Gemini returned an invalid response.")
    calls: list[AIModelToolCall] = []
    for part in parts:
        if not isinstance(part, dict) or "functionCall" not in part:
            continue
        function = part["functionCall"]
        if not isinstance(function, dict):
            raise AIProviderError("Gemini returned malformed tool arguments.")
        name = function.get("name")
        arguments = function.get("args", {})
        if (
            not isinstance(name, str)
            or not name
            or len(name) > 80
            or not isinstance(arguments, dict)
        ):
            raise AIProviderError("Gemini returned malformed tool arguments.")
        try:
            encoded = json.dumps(arguments, separators=(",", ":")).encode("utf-8")
        except (TypeError, ValueError) as exc:
            raise AIProviderError("Gemini returned malformed tool arguments.") from exc
        if len(encoded) > MAX_TOOL_ARGUMENT_BYTES:
            raise AIProviderError("Provider tool arguments are too large.")
        calls.append(AIModelToolCall(name=name, arguments=arguments))
        if len(calls) > MAX_TOOL_CALLS:
            raise AIProviderError("Provider returned too many tool calls.")
    return tuple(calls)



def _validate_conversation_messages(messages: list[dict[str, Any]]) -> None:
    if not isinstance(messages, list) or not messages or len(messages) > 24:
        raise AIProviderError("Invalid assistant conversation.")
    allowed_roles = {"user", "assistant", "tool"}
    for message in messages:
        if not isinstance(message, dict) or message.get("role") not in allowed_roles:
            raise AIProviderError("Invalid assistant conversation message.")
        content = message.get("content")
        if content is not None and (
            not isinstance(content, str) or len(content) > 16_384
        ):
            raise AIProviderError("Assistant conversation message is too large.")
        if message["role"] == "tool" and not (
            isinstance(message.get("name"), str)
            and isinstance(message.get("tool_call_id"), str)
        ):
            raise AIProviderError("Invalid assistant tool result.")
        if message["role"] == "assistant" and "tool_calls" in message:
            calls = message["tool_calls"]
            if not isinstance(calls, list) or len(calls) > MAX_TOOL_CALLS:
                raise AIProviderError("Invalid assistant tool call history.")
    try:
        total_bytes = len(json.dumps(messages, separators=(",", ":")).encode("utf-8"))
    except (TypeError, ValueError) as exc:
        raise AIProviderError("Invalid assistant conversation.") from exc
    if total_bytes > 128_000:
        raise AIProviderError("Assistant conversation is too large.")


class OpenAIProvider:
    name = "openai"
    endpoint = "https://api.openai.com/v1/chat/completions"

    def __init__(self, api_key: str, model: str, timeout: float = 25.0) -> None:
        self.api_key = api_key.strip()
        self.model = model.strip()
        self.timeout = timeout

    def _post(self, payload: dict[str, Any]) -> dict[str, Any]:
        if not self.api_key:
            raise AIProviderError("OpenAI is not configured.")
        try:
            response = httpx.post(
                self.endpoint,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
                timeout=self.timeout,
            )
            response.raise_for_status()
            body = response.json()
            if not isinstance(body, dict):
                raise AIProviderError("OpenAI returned an invalid response.")
            return body
        except AIProviderError:
            raise
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
            raise AIProviderError("OpenAI request failed.") from exc

    def complete(self, system: str, user: str) -> AICompletion:
        body = self._post({
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0.2,
        })
        try:
            text = body["choices"][0]["message"]["content"]
            if not isinstance(text, str) or not text.strip():
                raise AIProviderError("OpenAI returned an empty response.")
            return AICompletion(text=text.strip(), provider=self.name, model=self.model)
        except (KeyError, IndexError, TypeError) as exc:
            raise AIProviderError("OpenAI returned an invalid response.") from exc

    def complete_with_tools(
        self, system: str, user: str, tools: list[dict[str, Any]]
    ) -> AIToolCompletion:
        _validate_tool_definitions(tools)
        body = self._post({
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "tools": [
                {
                    "type": "function",
                    "function": {
                        "name": tool["name"],
                        "description": tool.get("description", ""),
                        "parameters": tool["parameters"],
                    },
                }
                for tool in tools
            ],
            "tool_choice": "auto",
            "parallel_tool_calls": False,
            "temperature": 0.1,
        })
        try:
            message = body["choices"][0]["message"]
            text = message.get("content")
            if text is not None and not isinstance(text, str):
                raise ValueError
            calls = _parse_openai_tool_calls(message.get("tool_calls", []))
            if not (text and text.strip()) and not calls:
                raise ValueError
            return AIToolCompletion(
                text=text.strip() if isinstance(text, str) and text.strip() else None,
                tool_calls=calls,
                provider=self.name,
                model=self.model,
            )
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise AIProviderError("OpenAI returned an invalid tool response.") from exc

    def complete_with_tool_messages(
        self,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> AIToolCompletion:
        _validate_tool_definitions(tools)
        _validate_conversation_messages(messages)
        body = self._post({
            "model": self.model,
            "messages": [{"role": "system", "content": system}, *messages],
            "tools": [
                {
                    "type": "function",
                    "function": {
                        "name": tool["name"],
                        "description": tool.get("description", ""),
                        "parameters": tool["parameters"],
                    },
                }
                for tool in tools
            ],
            "tool_choice": "auto",
            "parallel_tool_calls": False,
            "temperature": 0.1,
        })
        try:
            message = body["choices"][0]["message"]
            text = message.get("content")
            if text is not None and not isinstance(text, str):
                raise ValueError
            calls = _parse_openai_tool_calls(message.get("tool_calls", []))
            if not (text and text.strip()) and not calls:
                raise ValueError
            return AIToolCompletion(
                text=text.strip() if isinstance(text, str) and text.strip() else None,
                tool_calls=calls,
                provider=self.name,
                model=self.model,
            )
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise AIProviderError("OpenAI returned an invalid tool response.") from exc



class GeminiProvider:
    name = "gemini"
    endpoint = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        "{model}:generateContent"
    )

    def __init__(self, api_key: str, model: str, timeout: float = 25.0) -> None:
        self.api_key = api_key.strip()
        self.model = model.strip()
        self.timeout = timeout

    def _post(self, payload: dict[str, Any]) -> dict[str, Any]:
        if not self.api_key:
            raise AIProviderError("Gemini is not configured.")
        url = self.endpoint.format(model=self.model)
        try:
            response = httpx.post(
                url,
                headers={
                    "x-goog-api-key": self.api_key,
                    "Content-Type": "application/json",
                },
                json=payload,
                timeout=self.timeout,
            )
            response.raise_for_status()
            body = response.json()
            if not isinstance(body, dict):
                raise AIProviderError("Gemini returned an invalid response.")
            return body
        except AIProviderError:
            raise
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
            raise AIProviderError("Gemini request failed.") from exc

    def complete(self, system: str, user: str) -> AICompletion:
        body = self._post({
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"temperature": 0.2},
        })
        try:
            parts = body["candidates"][0]["content"]["parts"]
            text = "".join(part.get("text", "") for part in parts if isinstance(part, dict))
            if not text.strip():
                raise AIProviderError("Gemini returned an empty response.")
            return AICompletion(text=text.strip(), provider=self.name, model=self.model)
        except (KeyError, IndexError, TypeError) as exc:
            raise AIProviderError("Gemini returned an invalid response.") from exc

    def complete_with_tools(
        self, system: str, user: str, tools: list[dict[str, Any]]
    ) -> AIToolCompletion:
        _validate_tool_definitions(tools)
        declarations = [
            {
                "name": tool["name"],
                "description": tool.get("description", ""),
                "parameters": _to_gemini_schema(tool["parameters"]),
            }
            for tool in tools
        ]
        body = self._post({
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "tools": [{"functionDeclarations": declarations}],
            "toolConfig": {"functionCallingConfig": {"mode": "AUTO"}},
            "generationConfig": {"temperature": 0.1},
        })
        try:
            parts = body["candidates"][0]["content"]["parts"]
            text = "".join(
                part.get("text", "") for part in parts
                if isinstance(part, dict) and isinstance(part.get("text"), str)
            ).strip()
            calls = _parse_gemini_tool_calls(parts)
            if not text and not calls:
                raise ValueError
            return AIToolCompletion(
                text=text or None,
                tool_calls=calls,
                provider=self.name,
                model=self.model,
            )
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise AIProviderError("Gemini returned an invalid tool response.") from exc

    def complete_with_tool_messages(
        self,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> AIToolCompletion:
        _validate_tool_definitions(tools)
        _validate_conversation_messages(messages)
        declarations = [
            {
                "name": tool["name"],
                "description": tool.get("description", ""),
                "parameters": _to_gemini_schema(tool["parameters"]),
            }
            for tool in tools
        ]
        contents: list[dict[str, Any]] = []
        for message in messages:
            role = message["role"]
            if role == "tool":
                contents.append({
                    "role": "user",
                    "parts": [{
                        "functionResponse": {
                            "name": message["name"],
                            "response": {"result": message.get("content") or ""},
                        }
                    }],
                })
                continue
            parts: list[dict[str, Any]] = []
            if message.get("content"):
                parts.append({"text": message["content"]})
            if role == "assistant":
                for call in message.get("tool_calls", []):
                    function = call.get("function", {})
                    try:
                        arguments = json.loads(function.get("arguments", "{}"))
                    except (TypeError, ValueError, json.JSONDecodeError) as exc:
                        raise AIProviderError(
                            "Invalid assistant tool call history."
                        ) from exc
                    if not isinstance(arguments, dict):
                        raise AIProviderError("Invalid assistant tool call history.")
                    parts.append({
                        "functionCall": {
                            "name": function.get("name"),
                            "args": arguments,
                        }
                    })
            if not parts:
                raise AIProviderError("Invalid assistant conversation message.")
            contents.append({"role": "model" if role == "assistant" else "user", "parts": parts})
        body = self._post({
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": contents,
            "tools": [{"functionDeclarations": declarations}],
            "toolConfig": {"functionCallingConfig": {"mode": "AUTO"}},
            "generationConfig": {"temperature": 0.1},
        })
        try:
            parts = body["candidates"][0]["content"]["parts"]
            text = "".join(
                part.get("text", "") for part in parts
                if isinstance(part, dict) and isinstance(part.get("text"), str)
            ).strip()
            calls = _parse_gemini_tool_calls(parts)
            if not text and not calls:
                raise ValueError
            return AIToolCompletion(
                text=text or None,
                tool_calls=calls,
                provider=self.name,
                model=self.model,
            )
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise AIProviderError("Gemini returned an invalid tool response.") from exc



class AIProviderRouter:
    """Primary/fallback routing with no provider-specific logic in callers."""

    def __init__(
        self,
        primary: AITextProvider | None,
        fallback: AITextProvider | None = None,
    ) -> None:
        self.primary = primary
        self.fallback = fallback

    def complete(self, system: str, user: str) -> AICompletion | None:
        if self.primary is None:
            return None
        try:
            return self.primary.complete(system, user)
        except AIProviderError:
            if self.fallback is None:
                raise
            return self.fallback.complete(system, user)

    def complete_with_tools(
        self, system: str, user: str, tools: list[dict[str, Any]]
    ) -> AIToolCompletion | None:
        if self.primary is None:
            return None
        try:
            return self.primary.complete_with_tools(system, user, tools)
        except AIProviderError:
            if self.fallback is None:
                raise
            return self.fallback.complete_with_tools(system, user, tools)


    def complete_with_tool_messages(
        self,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> AIToolCompletion | None:
        if self.primary is None:
            return None
        try:
            method = getattr(self.primary, "complete_with_tool_messages", None)
            if method is not None:
                return method(system, messages, tools)
            if len(messages) == 1 and messages[0].get("role") == "user":
                return self.primary.complete_with_tools(
                    system, messages[0].get("content", ""), tools
                )
            raise AIProviderError("Configured provider does not support tool conversations.")
        except AIProviderError:
            if self.fallback is None:
                raise
            method = getattr(self.fallback, "complete_with_tool_messages", None)
            if method is not None:
                return method(system, messages, tools)
            if len(messages) == 1 and messages[0].get("role") == "user":
                return self.fallback.complete_with_tools(
                    system, messages[0].get("content", ""), tools
                )
            raise AIProviderError("Fallback provider does not support tool conversations.")


def build_provider_router(settings) -> AIProviderRouter:
    """Construct configured providers without exposing credentials to callers."""
    timeout = float(settings.ai_provider_timeout_seconds)
    openai = (
        OpenAIProvider(settings.openai_api_key, settings.openai_model, timeout)
        if settings.openai_api_key.strip()
        else None
    )
    gemini = (
        GeminiProvider(settings.gemini_api_key, settings.gemini_model, timeout)
        if settings.gemini_api_key.strip()
        else None
    )
    providers = {"openai": openai, "gemini": gemini}
    primary_name = settings.ai_primary_provider.strip().lower()
    fallback_name = settings.ai_fallback_provider.strip().lower()
    primary = providers.get(primary_name)
    fallback = providers.get(fallback_name) if fallback_name != primary_name else None
    if primary is None:
        primary = gemini if primary_name == "openai" else openai
    if fallback is primary:
        fallback = None
    return AIProviderRouter(primary=primary, fallback=fallback)


def configured_ai_model(settings):
    """Return a ModelClient-compatible adapter or None for local template mode."""
    if not provider_context_allowed(settings):
        return None
    router = build_provider_router(settings)
    if router.primary is None:
        return None

    class RoutedModel:
        def complete(self, system: str, user: str) -> str:
            result = router.complete(system, user)
            if result is None:
                raise AIProviderError("No AI provider is configured.")
            return result.text

    return RoutedModel()
