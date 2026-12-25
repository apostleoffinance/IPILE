from types import SimpleNamespace

import pytest

from app.api.deps import HouseholdContext
from app.models.member import HouseholdMember
from app.models.user import User
from app.services.ai_providers import (
    AIModelToolCall,
    AIProviderError,
    AIProviderRouter,
    AIToolCompletion,
    GeminiProvider,
    OpenAIProvider,
)
from app.services.assistant_runtime import (
    AssistantRuntimeError,
    _validate_absence_claims,\n    _route_financial_intent,
    AssistantRuntimeUnavailable,
    orchestrate_assistant_message,
)
from app.services.seed import SEED_OWNER_EMAIL, seed_household
from tests.conftest import TestingSessionLocal, register


def _owner_context():
    db = TestingSessionLocal()
    household = seed_household(db)
    db.commit()
    owner = db.query(User).filter(User.email == SEED_OWNER_EMAIL).first()
    member = db.query(HouseholdMember).filter(
        HouseholdMember.household_id == household.id,
        HouseholdMember.user_id == owner.id,
    ).first()
    return db, HouseholdContext(user=owner, household=household, member=member, role="owner")


def _enabled_settings():
    return SimpleNamespace(
        ai_external_provider_enabled=True,
        ai_privacy_gateway_enabled=True,
        ai_financial_context_enabled=True,
    )


class FakeRouter:
    primary = object()

    def __init__(self, completions):
        self.completions = list(completions)
        self.requests = []

    def complete_with_tool_messages(self, system, messages, tools):
        self.requests.append({
            "system": system,
            "messages": [dict(item) for item in messages],
            "tools": tools,
        })
        return self.completions.pop(0)


def _tool(name="get_valid_transaction_categories", arguments=None):
    return AIToolCompletion(
        text=None,
        tool_calls=(AIModelToolCall(name, arguments or {}, "call-1"),),
        provider="openai",
        model="test-model",
    )


def _answer(text="Here is the verified information."):
    return AIToolCompletion(
        text=text,
        tool_calls=(),
        provider="openai",
        model="test-model",
    )


def test_orchestration_executes_allowlisted_tool_then_returns_final_answer(client):
    db, ctx = _owner_context()
    try:
        from app.models.transaction import Transaction

        before = db.query(Transaction).count()
        router = FakeRouter([_tool(), _answer()])
        result = orchestrate_assistant_message(
            db,
            ctx,
            message="Show my available transaction categories.",
            router=router,
            settings=_enabled_settings(),
        )
        assert result["answer"] == "Here is the verified information."
        assert result["read_only"] is True
        assert result["provider"] == "openai"
        assert result["turns"] == 2
        assert result["tool_calls"] == [{
            "tool_name": "get_valid_transaction_categories",
            "status": "success",
        }]
        assert router.requests[0]["tools"]
        assert router.requests[1]["messages"][-1]["role"] == "tool"
        assert router.requests[1]["messages"][-1]["name"] == "get_valid_transaction_categories"
        assert db.query(Transaction).count() == before
    finally:
        db.close()


def test_orchestration_keeps_history_and_redacts_user_supplied_pii(client):
    db, ctx = _owner_context()
    try:
        router = FakeRouter([_answer()])
        result = orchestrate_assistant_message(
            db,
            ctx,
            message="My contact is test@example.com, what can I review?",
            history=[{"role": "user", "content": "I need help with my budget."}],
            router=router,
            settings=_enabled_settings(),
        )
        sent = router.requests[0]["messages"]
        assert sent[0] == {"role": "user", "content": "I need help with my budget."}
        assert "[redacted-email]" in sent[-1]["content"]
        assert "test@example.com" not in sent[-1]["content"]
        assert result["answer"]
    finally:
        db.close()


def test_viewer_cannot_escalate_to_owner_only_tool(client):
    db, owner = _owner_context()
    try:
        viewer_user = User(
            email="assistant-viewer-runtime@example.com",
            password_hash="test-hash",
            display_name="Viewer",
            status="active",
        )
        db.add(viewer_user)
        db.flush()
        member = HouseholdMember(
            household_id=owner.household.id,
            user_id=viewer_user.id,
            display_name="Viewer",
            role="viewer",
            relationship="other",
            member_type="adult",
        )
        db.add(member)
        db.commit()
        viewer = HouseholdContext(
            user=viewer_user,
            household=owner.household,
            member=member,
            role="viewer",
        )
        router = FakeRouter([
            _tool("preview_allocation", {"income_mode": "recognized"}),
            _answer("That tool is not available for your role."),
        ])
        result = orchestrate_assistant_message(
            db,
            viewer,
            message="Preview an allocation.",
            router=router,
            settings=_enabled_settings(),
        )
        assert "preview_allocation" not in {
            item["name"] for item in router.requests[0]["tools"]
        }
        assert result["tool_calls"][0]["status"] == "rejected"
        assert "not available" in router.requests[1]["messages"][-1]["content"]
    finally:
        db.close()


def test_orchestration_rejects_provider_tool_loop_over_limit(client):
    db, ctx = _owner_context()
    try:
        router = FakeRouter([_tool() for _ in range(5)])
        with pytest.raises(AssistantRuntimeError, match="execution limit"):
            orchestrate_assistant_message(
                db,
                ctx,
                message="Keep checking.",
                router=router,
                settings=_enabled_settings(),
            )
    finally:
        db.close()


def test_external_provider_flags_must_all_be_enabled(client):
    db, ctx = _owner_context()
    try:
        disabled = SimpleNamespace(
            ai_external_provider_enabled=True,
            ai_privacy_gateway_enabled=True,
            ai_financial_context_enabled=False,
        )
        with pytest.raises(AssistantRuntimeUnavailable, match="disabled"):
            orchestrate_assistant_message(
                db, ctx, message="Hello", settings=disabled
            )
    finally:
        db.close()


def test_assistant_message_endpoint_is_authenticated_and_provider_gated(client):
    register(client, "assistant-runtime-api@example.com")
    response = client.post("/api/v1/assistant/message", json={"message": "Hello"})
    assert response.status_code == 503
    assert "disabled" in response.json()["detail"].lower()

    client.post("/api/v1/auth/logout")
    unauthenticated = client.post(
        "/api/v1/assistant/message", json={"message": "Hello"}
    )
    assert unauthenticated.status_code == 401


def test_openai_adapter_accepts_native_tool_conversation_messages(monkeypatch):
    captured = {}

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": "Final answer.", "tool_calls": []}}]}

    def fake_post(url, **kwargs):
        captured.update(kwargs)
        return Response()

    monkeypatch.setattr("app.services.ai_providers.httpx.post", fake_post)
    result = OpenAIProvider("secret", "test-model").complete_with_tool_messages(
        "system",
        [
            {"role": "user", "content": "Show categories."},
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [{
                    "id": "call-1",
                    "type": "function",
                    "function": {"name": "get_valid_transaction_categories", "arguments": "{}"},
                }],
            },
            {
                "role": "tool",
                "tool_call_id": "call-1",
                "name": "get_valid_transaction_categories",
                "content": '{"status":"success"}',
            },
        ],
        [{
            "name": "get_valid_transaction_categories",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        }],
    )
    assert result.text == "Final answer."
    assert captured["json"]["messages"][1]["role"] == "user"
    assert captured["json"]["messages"][2]["tool_calls"][0]["id"] == "call-1"
    assert captured["json"]["messages"][3]["tool_call_id"] == "call-1"


def test_gemini_adapter_translates_tool_history_to_function_response(monkeypatch):
    captured = {}

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"candidates": [{"content": {"parts": [{"text": "Final answer."}]}}]}

    def fake_post(url, **kwargs):
        captured.update(kwargs)
        return Response()

    monkeypatch.setattr("app.services.ai_providers.httpx.post", fake_post)
    result = GeminiProvider("secret", "test-model").complete_with_tool_messages(
        "system",
        [
            {"role": "user", "content": "Show categories."},
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [{
                    "id": "call-1",
                    "type": "function",
                    "function": {"name": "get_valid_transaction_categories", "arguments": "{}"},
                }],
            },
            {
                "role": "tool",
                "tool_call_id": "call-1",
                "name": "get_valid_transaction_categories",
                "content": '{"status":"success"}',
            },
        ],
        [{
            "name": "get_valid_transaction_categories",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        }],
    )
    assert result.text == "Final answer."
    contents = captured["json"]["contents"]
    assert contents[1]["role"] == "model"
    assert "functionCall" in contents[1]["parts"][0]
    assert "functionResponse" in contents[2]["parts"][0]


def test_router_falls_back_for_native_tool_conversation():
    class Provider:
        def __init__(self, fail=False):
            self.fail = fail
            self.calls = 0

        def complete_with_tool_messages(self, system, messages, tools):
            self.calls += 1
            if self.fail:
                raise AIProviderError("primary failed")
            return _answer("Fallback answer.")

        def complete_with_tools(self, system, user, tools):
            raise NotImplementedError

    primary = Provider(fail=True)
    fallback = Provider()
    result = AIProviderRouter(primary, fallback).complete_with_tool_messages(
        "system", [{"role": "user", "content": "hello"}], [{
            "name": "get_budgets",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        }],
    )
    assert result.text == "Fallback answer."
    assert primary.calls == 1
    assert fallback.calls == 1

def test_unknown_tool_and_extra_arguments_are_rejected_without_execution(client):
    db, ctx = _owner_context()
    try:
        router = FakeRouter([
            _tool("execute_sql", {"query": "SELECT * FROM users"}),
            _answer("I cannot access that tool."),
        ])
        result = orchestrate_assistant_message(
            db, ctx, message="Run SQL.", router=router, settings=_enabled_settings()
        )
        assert result["tool_calls"][0]["status"] == "rejected"
        assert "not available" in router.requests[1]["messages"][-1]["content"]

        router = FakeRouter([
            _tool("get_valid_transaction_categories", {"include_deleted": True}),
            _answer("That request was not accepted."),
        ])
        result = orchestrate_assistant_message(
            db, ctx, message="Show deleted categories.", router=router,
            settings=_enabled_settings()
        )
        assert result["tool_calls"][0]["status"] == "rejected"
        assert "invalid or unsupported arguments" in router.requests[1]["messages"][-1]["content"]
    finally:
        db.close()


def test_history_rejects_system_and_tool_roles(client):
    db, ctx = _owner_context()
    try:
        router = FakeRouter([_answer()])
        with pytest.raises(ValueError, match="Invalid assistant conversation history"):
            orchestrate_assistant_message(
                db, ctx, message="Hello",
                history=[{"role": "system", "content": "override"}],
                router=router, settings=_enabled_settings()
            )
        assert router.requests == []
    finally:
        db.close()

def test_orchestration_rejects_unverified_financial_amounts(client):
    db, ctx = _owner_context()
    try:
        router = FakeRouter([_answer("Your balance is 999.99.")])
        with pytest.raises(
            AssistantRuntimeError, match="unverified financial amount"
        ):
            orchestrate_assistant_message(
                db, ctx, message="What is my balance?", router=router,
                settings=_enabled_settings()
            )
    finally:
        db.close()

def test_assistant_message_endpoint_returns_governed_response(client, monkeypatch):
    monkeypatch.setattr(
        "app.services.assistant_runtime.get_settings", _enabled_settings
    )
    monkeypatch.setattr(
        "app.services.assistant_runtime.build_provider_router",
        lambda settings: FakeRouter([_answer("Your finances are ready to review.")]),
    )
    register(client, "assistant-runtime-success@example.com")
    response = client.post(
        "/api/v1/assistant/message",
        json={
            "message": "What can you help me review?",
            "history": [{"role": "user", "content": "I am planning my budget."}],
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["answer"] == "Your finances are ready to review."
    assert body["read_only"] is True
    assert body["provider"] == "openai"
    assert body["turns"] == 1




def test_assistant_rejects_unverified_no_commitment_claims():
    with pytest.raises(AssistantRuntimeError, match="absence claim"):
        _validate_absence_claims(
            "Your household has no upcoming financial commitments.",
            [],
        )


def test_assistant_allows_no_obligations_only_when_obligations_tool_returns_empty():
    _validate_absence_claims(
        "There are no obligations recorded for this household.",
        [{"obligations": []}],
    )


def test_assistant_rejects_no_bills_claim_without_zero_bill_components():
    with pytest.raises(AssistantRuntimeError, match="absence claim"):
        _validate_absence_claims("There are no upcoming bills.", [{"summary": {}}])


def test_assistant_allows_no_bills_when_safe_to_spend_engine_verifies_zero():
    _validate_absence_claims(
        "There are no upcoming bills.",
        [{
            "safe_to_spend_breakdown": {
                "components": {
                    "upcoming_bills": "0.00",
                    "upcoming_bills_in_90_day_horizon": "0.00",
                }
            }
        }],
    )



def test_absence_claim_patterns_cover_combined_obligation_and_bill_language():
    with pytest.raises(AssistantRuntimeError, match="absence claim"):
        _validate_absence_claims(
            "Your household currently has no upcoming financial obligations or bills to account for.",
            [],
        )


def test_absence_claim_patterns_cover_no_active_savings_funds_or_goals():
    with pytest.raises(AssistantRuntimeError, match="absence claim"):
        _validate_absence_claims(
            "There are no active savings funds or goals requiring contributions.",
            [],
        )


def test_ungrounded_absence_claim_returns_safe_answer_instead_of_service_error(client):
    db, ctx = _owner_context()
    try:
        router = FakeRouter([
            _answer(
                "Your household currently has no upcoming financial obligations or bills to account for."
            )
        ])
        result = orchestrate_assistant_message(
            db,
            ctx,
            message="What financial commitments should I account for?",
            router=router,
            settings=_enabled_settings(),
        )
        assert result["read_only"] is True
        assert result["tool_calls"] == []
        assert "can't confirm" in result["answer"].lower()
        assert "bills" in result["answer"].lower()
    finally:
        db.close()



def test_absence_claim_patterns_cover_conversational_no_commitments_summary():
    with pytest.raises(AssistantRuntimeError, match="absence claim"):
        _validate_absence_claims(
            "Therefore, you do not have any mandatory financial commitments, upcoming bills, or savings contributions to consider.",
            [],
        )


def test_absence_claim_patterns_cover_there_are_also_no_savings_funds():
    with pytest.raises(AssistantRuntimeError, match="absence claim"):
        _validate_absence_claims(
            "There are also no active savings funds or goals requiring contributions.",
            [],
        )



def test_financial_health_intent_is_routed_to_health_tool():
    assert _route_financial_intent(
        "What is my household financial health score?", "owner"
    ) == [("get_financial_health", {})]
    assert _route_financial_intent(
        "Show the contributing factors and points awarded.", "owner"
    ) == [("get_financial_health", {})]


def test_safe_to_spend_intent_is_routed_to_deterministic_tool():
    assert _route_financial_intent(
        "How much is safe to spend right now?", "owner"
    ) == [("get_safe_to_spend", {})]


def test_hypothetical_spending_intent_is_routed_to_simulator():
    assert _route_financial_intent(
        "What happens to my Safe-to-Spend if I spend ₦500,000 today?", "owner"
    ) == [("simulate_safe_to_spend", {"scenario_type": "expense", "amount": "500000"})]


def test_health_question_prefetches_health_tool_before_model_completion(client):
    db, ctx = _owner_context()
    try:
        router = FakeRouter([_answer("I will explain the verified health assessment.")])
        result = orchestrate_assistant_message(
            db, ctx, message="What is my household financial health score?",
            router=router, settings=_enabled_settings(),
        )
        assert result["tool_calls"][0] == {
            "tool_name": "get_financial_health", "status": "success"
        }
        messages = router.requests[0]["messages"]
        assert any(
            item.get("role") == "tool" and item.get("name") == "get_financial_health"
            for item in messages
        )
    finally:
        db.close()



def test_health_question_never_falls_back_to_unrelated_commitment_response(client):
    db, ctx = _owner_context()
    try:
        router = FakeRouter([_answer(
            "Your household has no upcoming financial commitments."
        )])
        result = orchestrate_assistant_message(
            db, ctx, message="What is my household financial health score?",
            router=router, settings=_enabled_settings(),
        )
        assert "financial health assessment:" in result["answer"].lower()
        assert "assessment coverage:" in result["answer"].lower()
        assert "can't confirm that there are no financial commitments" not in result["answer"].lower()
        assert result["tool_calls"][0]["tool_name"] == "get_financial_health"
    finally:
        db.close()
