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
    _validate_absence_claims,
    _route_financial_intent,
    _parse_spoken_money_amount,
    _safe_to_spend_fallback,
    _financial_health_fallback,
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
    from datetime import date
    assert _route_financial_intent(
        "What happens to my Safe-to-Spend if I spend ₦500,000 today?", "owner",
        today=date(2026, 12, 25),
    ) == [("simulate_safe_to_spend", {
        "scenario_type": "expense", "amount": "500000",
        "effective_date": "2026-12-25", "recurrence": "once", "recurrence_count": 1,
    })]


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



@pytest.mark.parametrize(
    ("spoken", "expected"),
    [
        ("What if I receive another 1 millionaire next week", "1000000"),
        ("What if I receive another 1 million naira next week", "1000000"),
        ("What if I receive another one million next week", "1000000"),
        ("What happens if I have unexpected 2 million naira expenses", "2000000"),
        ("Simulate spending 500,000", "500000"),
        ("Simulate spending 1.5 million", "1500000.0"),
    ],
)
def test_voice_money_amount_parser_preserves_scale_words(spoken, expected):
    assert _parse_spoken_money_amount(spoken) == expected


@pytest.mark.parametrize(
    ("spoken", "expected"),
    [
        ("What if I receive another 1 million naira next week?", "1000000"),
        ("What if I receive another one million naira next week?", "1000000"),
        ("What if I receive another 1 millionaire next week?", "1000000"),
        ("What if I receive a million naira next week?", "1000000"),
        ("What if I receive an additional 1 million naira next week?", "1000000"),
        ("What if I receive an extra 1.5 million naira next week?", "1500000.0"),
    ],
)
def test_spoken_amount_parser_does_not_confuse_articles_with_another(spoken, expected):
    assert _parse_spoken_money_amount(spoken) == expected


def test_spoken_amount_parser_does_not_treat_an_in_additional_as_one():
    assert _parse_spoken_money_amount(
        "What if I receive an additional 1 million naira next week?"
    ) == "1000000"


def test_voice_money_amount_parser_does_not_apply_scale_without_scale_word():
    assert _parse_spoken_money_amount("Simulate spending 1 naira") == "1"


def test_simulation_answer_uses_deterministic_result_not_model_amount(client):
    db, ctx = _owner_context()
    try:
        from app.services.assistant_runtime import _simulation_fallback
        facts = [{
            "source": "IPILE_safe_to_spend_engine",
            "scenario_type": "income",
            "hypothetical_amount": "1000000.00",
            "current_safe_to_spend": "18206907.03",
            "projected_safe_to_spend": "19206907.03",
            "currency": "NGN",
        }]
        answer = _simulation_fallback(facts)
        assert answer is not None
        assert "NGN 1000000.00" in answer
        assert "NGN 19206907.03" in answer
        assert "NGN 1 " not in answer
    finally:
        db.close()


def test_voice_income_simulation_prefetches_full_amount_and_overrides_model_answer(client):
    db, ctx = _owner_context()
    try:
        router = FakeRouter([_answer(
            "Your Safe-to-Spend increases by NGN 1 to NGN 18206908.03."
        )])
        result = orchestrate_assistant_message(
            db,
            ctx,
            message="What if I receive another 1 million naira next week?",
            router=router,
            settings=_enabled_settings(),
        )
        assert result["tool_calls"][0] == {
            "tool_name": "simulate_safe_to_spend", "status": "success"
        }
        tool_messages = [
            item for item in router.requests[0]["messages"]
            if item.get("role") == "tool" and item.get("name") == "simulate_safe_to_spend"
        ]
        assert len(tool_messages) == 1
        import json
        data = json.loads(tool_messages[0]["content"])["data"]
        assert data["hypothetical_amount"] == "1000000.00"
        assert "NGN 1000000.00" in result["answer"]
        assert "NGN 1 " not in result["answer"]
    finally:
        db.close()


def test_pending_outbound_question_uses_verified_safe_to_spend_component():
    facts = [{
        "safe_to_spend_breakdown": {
            "currency": "NGN",
            "components": {"pending_outbound_transactions": "12500.00"},
        }
    }]
    answer = _safe_to_spend_fallback(
        "How much is pending in outbound transactions?", facts
    )
    assert answer is not None
    assert "NGN 12500.00" in answer
    assert "already included" in answer


def test_complete_safe_to_spend_breakdown_includes_every_component_and_zero():
    components = {
        "liquid_cash": "100.00",
        "expected_income": "0.00",
        "expected_contributions": "0.00",
        "committed_obligations_due_or_overdue": "0.00",
        "upcoming_bills": "0.00",
        "sinking_fund_requirements": "0.00",
        "protected_savings": "0.00",
        "protected_cash_held_and_deducted": "0.00",
        "remaining_mandatory_allocations": "0.00",
        "future_unfunded_obligations_in_period": "0.00",
        "unfunded_obligations_in_90_day_horizon": "0.00",
        "sinking_fund_requirements_in_90_day_horizon": "0.00",
        "upcoming_bills_in_90_day_horizon": "0.00",
        "pending_outbound_transactions": "0.00",
    }
    answer = _safe_to_spend_fallback(
        "Show all the Safe-to-Spend calculation components",
        [{"safe_to_spend_breakdown": {"currency": "NGN", "components": components}}],
    )
    assert answer is not None
    assert answer.count("NGN 0.00") == 13
    assert "Pending outbound transactions" in answer
    assert "14" not in answer


def test_provisional_health_fallback_qualifies_health_label():
    health = {
        "score": "100.00",
        "label": "Healthy",
        "period_start": "2026-12-01",
        "period_end": "2026-12-31",
        "components": [],
        "assessment": {
            "score_status": "provisional",
            "assessment_coverage_pct": "70.00",
        },
    }
    answer = _financial_health_fallback([{"financial_health": health}])
    assert answer is not None
    assert "provisional; currently labelled Healthy" in answer



def test_voice_simulation_routes_millionaire_as_one_million():
    from datetime import date
    assert _route_financial_intent(
        "What if I receive another 1 millionaire next week?", "owner",
        today=date(2026, 12, 25),
    ) == [("simulate_safe_to_spend", {
        "scenario_type": "income", "amount": "1000000",
        "effective_date": "2027-01-01", "recurrence": "once", "recurrence_count": 1,
    })]


def test_voice_simulation_routes_million_naira_and_two_million_expense():
    from datetime import date
    assert _route_financial_intent(
        "What if I receive another 1 million naira next week?", "owner",
        today=date(2026, 12, 25),
    ) == [("simulate_safe_to_spend", {
        "scenario_type": "income", "amount": "1000000",
        "effective_date": "2027-01-01", "recurrence": "once", "recurrence_count": 1,
    })]
    assert _route_financial_intent(
        "What happens if I have an unexpected 2 million naira expenses?", "owner",
        today=date(2026, 12, 25),
    ) == [("simulate_safe_to_spend", {
        "scenario_type": "expense", "amount": "2000000",
        "effective_date": "2026-12-25", "recurrence": "once", "recurrence_count": 1,
    })]


def test_pending_outbound_question_routes_to_safe_to_spend():
    assert _route_financial_intent(
        "How much is pending in outbound transactions?", "owner"
    ) == [("get_safe_to_spend", {})]


def test_pending_outbound_answer_uses_tool_result_not_model_guess(client):
    db, ctx = _owner_context()
    try:
        router = FakeRouter([_answer(
            "The returned data does not include any pending outbound amount."
        )])
        result = orchestrate_assistant_message(
            db, ctx, message="How much is pending in outbound transactions?",
            router=router, settings=_enabled_settings(),
        )
        assert "Pending outbound transactions total" in result["answer"]
        assert "already included in the current Safe-to-Spend calculation" in result["answer"]
        assert result["tool_calls"][0]["tool_name"] == "get_safe_to_spend"
    finally:
        db.close()


def test_complete_safe_to_spend_breakdown_is_not_truncated_by_model(client):
    db, ctx = _owner_context()
    try:
        router = FakeRouter([_answer("There are eight components.")])
        result = orchestrate_assistant_message(
            db, ctx, message="Show all the Safe-to-Spend calculation components",
            router=router, settings=_enabled_settings(),
        )
        assert "Remaining mandatory allocations" in result["answer"]
        assert "Pending outbound transactions" in result["answer"]
        assert "90-day horizon" in result["answer"]
    finally:
        db.close()


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("What if I receive 1 million naira tomorrow?", {
            "effective_date": "2026-12-26", "recurrence": "once", "recurrence_count": 1,
        }),
        ("What if I receive 1 million naira in 2 weeks?", {
            "effective_date": "2027-01-08", "recurrence": "once", "recurrence_count": 1,
        }),
        ("What if I receive 1 million naira next Friday?", {
            "effective_date": "2027-01-01", "recurrence": "once", "recurrence_count": 1,
        }),
        ("What if I receive 1 million naira every month for 6 months?", {
            "effective_date": "2026-12-25", "recurrence": "monthly", "recurrence_count": 6,
        }),
        ("What if I spend 50 thousand naira weekly for 4 weeks?", {
            "effective_date": "2026-12-25", "recurrence": "weekly", "recurrence_count": 4,
        }),
        ("What if I receive 1 million naira annually for 2 years?", {
            "effective_date": "2026-12-25", "recurrence": "yearly", "recurrence_count": 2,
        }),
    ],
)
def test_time_aware_scenario_intent_parses_dates_and_recurrence(message, expected):
    from datetime import date
    from app.services.assistant_runtime import _parse_scenario_schedule
    assert _parse_scenario_schedule(message, today=date(2026, 12, 25)) == expected


def test_invalid_explicit_scenario_date_is_not_routed_as_immediate():
    assert _route_financial_intent(
        "What if I receive 1 million naira on 2026-99-99?", "owner"
    ) == []


def test_time_aware_simulation_fallback_uses_timeline_and_shortfall_evidence():
    from app.services.assistant_runtime import _simulation_fallback

    answer = _simulation_fallback([{
        "source": "IPILE_time_aware_scenario_engine",
        "scenario_type": "income",
        "scenario_amount_per_occurrence": "1000000.00",
        "currency": "NGN",
        "effective_date": "2027-01-01",
        "recurrence": "once",
        "recurrence_count": 1,
        "safe_to_spend_before_first_scenario_event": "-50000.00",
        "safe_to_spend_after_first_scenario_event": "950000.00",
        "projected_safe_to_spend_at_horizon_end": "900000.00",
        "lowest_projected_safe_to_spend": "-50000.00",
        "known_commitments_before_first_scenario": "50000.00",
        "horizon_end": "2027-03-25",
    }])
    assert answer is not None
    assert "NGN 50000.00" in answer
    assert "NGN 950000.00" in answer
    assert "funding shortfall" in answer


def test_scenario_month_end_rollover_is_calendar_correct():
    from datetime import date
    from app.services.assistant_runtime import _add_scenario_months
    assert _add_scenario_months(date(2027, 1, 31), 1) == date(2027, 2, 28)
    assert _add_scenario_months(date(2028, 1, 31), 1) == date(2028, 2, 29)



@pytest.mark.parametrize(
    ("message", "horizon"),
    [
        ("Show my cash-flow forecast for the next 7 days", 7),
        ("Forecast my income and expenses for the next 30 days", 30),
        ("Show my 60-day cash flow forecast", 60),
        ("Show my 90-day cash flow forecast", 90),
        ("Project my cash position for the next year", 365),
    ],
)
def test_cash_flow_forecast_intent_routes_to_forecast_tool(message, horizon):
    assert _route_financial_intent(message, "owner") == [
        ("get_cash_flow_forecast", {"horizon_days": horizon})
    ]


def test_cash_flow_forecast_fallback_distinguishes_cash_and_safe_to_spend():
    from app.services.assistant_runtime import _cash_flow_forecast_fallback

    answer = _cash_flow_forecast_fallback([{
        "source": "IPILE_cash_flow_forecast_engine",
        "currency": "NGN",
        "as_of": "2026-12-28",
        "horizon_days": 30,
        "horizon_end": "2027-01-27",
        "opening_cash": "2000000.00",
        "projected_closing_cash": "2400000.00",
        "opening_safe_to_spend": "1500000.00",
        "projected_closing_safe_to_spend": "1900000.00",
        "projected_closing_after_minimum_buffer": "1800000.00",
        "lowest_projected_safe_to_spend": "1450000.00",
        "lowest_projected_after_minimum_buffer": "1350000.00",
        "event_count": 2,
        "event_totals": {
            "scheduled_income": "500000.00",
            "scheduled_expense": "100000.00",
            "scheduled_giving": "0.00",
            "obligation": "0.00",
            "expected_contribution": "0.00",
        },
        "safe_to_spend_context": {"undated_expected_income_run_rate": "300000.00"},
        "coverage": {"coverage_note": "Undated income is not assigned invented dates."},
        "warnings": [],
        "funding_shortfall": False,
    }])
    assert answer is not None
    assert "Opening projected cash: NGN 2000000.00" in answer
    assert "Opening Safe-to-Spend: NGN 1500000.00" in answer
    assert "Undated expected-income run-rate excluded" in answer



@pytest.mark.parametrize(
    ("message", "horizon"),
    [
        ("Explain my forecast intelligence and risks for the next 7 days", 7),
        ("What funding gaps should I watch in my next 30 days forecast?", 30),
        ("Explain my forecast risks for the next 60 days", 60),
        ("Give me cash-flow recommendations for the next 90 days", 90),
    ],
)
def test_forecast_intelligence_questions_route_to_evidence_tool(message, horizon):
    assert _route_financial_intent(message, "owner") == [
        ("get_forecast_intelligence", {
            "horizon_days": horizon,
            "include_trends": True,
            "include_recommendations": True,
        })
    ]


def test_forecast_intelligence_is_not_routed_to_non_owner_roles():
    assert _route_financial_intent(
        "Explain my forecast intelligence and risks for the next 30 days", "member"
    ) == []


def test_forecast_intelligence_fallback_uses_only_linked_returned_evidence():
    from app.services.assistant_runtime import _forecast_intelligence_fallback

    answer = _forecast_intelligence_fallback([{
        "schema_version": "forecast_intelligence.v1",
        "source_engine": "IPILE_cash_flow_forecast_engine",
        "as_of": "2026-12-29",
        "horizon_days": 30,
        "horizon_end": "2027-01-28",
        "currency": "NGN",
        "summary": {"summary_text": "1 cash-flow risk finding identified."},
        "coverage": {"status": "partial", "limitations": ["possible_duplicate_modelling"], "overlap_warnings": []},
        "risks": [{
            "risk_ref": "risk_123",
            "severity": "critical",
            "title": "Projected Safe-to-Spend falls below zero",
            "explanation_text": "The forecast indicates a negative projection.",
            "start_date": "2026-12-29",
            "affected_amount": "250.00",
            "currency": "NGN",
            "evidence_refs": ["ev_123"],
        }],
        "recommendations": [{
            "recommendation_text": "Consider reviewing discretionary outflows.",
            "triggered_by_risk_ref": "risk_123",
            "evidence_refs": ["ev_123"],
        }],
        "evidence": [{
            "evidence_ref": "ev_123",
            "measure": "lowest_projected_safe_to_spend",
            "value": "-250.00",
            "currency": "NGN",
            "effective_date": None,
        }],
        "read_only": True,
        "persisted": False,
    }])
    assert answer is not None
    assert "NGN 250.00" in answer
    assert "ev_123" in answer
    assert "requires your decision" in answer
