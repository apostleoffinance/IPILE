import json
from datetime import date
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.api.deps import HouseholdContext
from app.models.account import Account
from app.models.fund import SinkingFund
from app.models.goal import Goal
from app.models.household import Household
from app.models.member import HouseholdMember
from app.models.obligation import Obligation
from app.models.user import User
from app.services.financial_context import build_financial_context, build_provider_context
from app.services.privacy_gateway import (
    PrivacyPolicyError,
    authorize_context,
    provider_context_allowed,
    sanitize_provider_context,
)
from app.services.seed import SEED_OWNER_EMAIL, seed_household
from tests.conftest import TestingSessionLocal


def test_privacy_policy_limits_roles_and_intents():
    owner = authorize_context(role="owner", intent="financial_question")
    member = authorize_context(
        role="member", intent="transaction_draft", requested_sections={"summary", "accounts"}
    )
    viewer = authorize_context(role="viewer", intent="financial_question")

    assert owner.scope == "household"
    assert owner.read_only is True
    assert member.scope == "member_visible"
    assert member.read_only is True
    assert viewer.scope == "shared_only"
    assert viewer.read_only is True

    with pytest.raises(PrivacyPolicyError):
        authorize_context(role="unknown", intent="financial_question")
    with pytest.raises(PrivacyPolicyError):
        authorize_context(role="owner", intent="execute_arbitrary_tool")
    with pytest.raises(PrivacyPolicyError):
        authorize_context(role="owner", intent="financial_question", requested_sections={"sql"})
    with pytest.raises(PrivacyPolicyError):
        authorize_context(
            role="owner",
            intent="transaction_draft",
            requested_sections={"allocations"},
        )


def test_provider_context_redacts_identifiers_secrets_and_pii():
    identifier = str(uuid4())
    context = {
        "email": "owner@example.com",
        "safe": "Verified balance 1500000.00 NGN",
        "account_id": identifier,
        "notes": (
            f"Contact owner@example.com or call 08012345678 or +234 801 234 5678; "
            f"reference {identifier}; authorization Bearer abc.def.ghi"
        ),
        "credential": "Bearer abc.def.ghi",
        "openai_api_key": "provider-secret-value",
        "nested": {"api_secret": "do-not-send", "currency": "NGN"},
    }
    cleaned = sanitize_provider_context(context)

    assert "email" not in cleaned
    assert "account_id" not in cleaned
    assert "openai_api_key" not in cleaned
    assert "api_secret" not in cleaned["nested"]
    assert "owner@example.com" not in str(cleaned)
    assert identifier not in str(cleaned)
    assert "08012345678" not in str(cleaned)
    assert "+234 801 234 5678" not in str(cleaned)
    assert "abc.def.ghi" not in str(cleaned)
    assert cleaned["safe"] == "Verified balance 1500000.00 NGN"
    assert cleaned["nested"]["currency"] == "NGN"


def test_external_provider_requires_all_privacy_switches():
    assert not provider_context_allowed(
        SimpleNamespace(
            ai_external_provider_enabled=True,
            ai_privacy_gateway_enabled=False,
            ai_financial_context_enabled=True,
        )
    )
    assert not provider_context_allowed(
        SimpleNamespace(
            ai_external_provider_enabled=True,
            ai_privacy_gateway_enabled=True,
            ai_financial_context_enabled=False,
        )
    )
    assert provider_context_allowed(
        SimpleNamespace(
            ai_external_provider_enabled=True,
            ai_privacy_gateway_enabled=True,
            ai_financial_context_enabled=True,
        )
    )


def test_configured_ai_model_stays_disabled_until_all_gates_are_enabled():
    from app.services.ai_providers import configured_ai_model

    settings = SimpleNamespace(
        ai_external_provider_enabled=True,
        ai_privacy_gateway_enabled=True,
        ai_financial_context_enabled=False,
    )
    assert configured_ai_model(settings) is None


def _seed_owner_context():
    db = TestingSessionLocal()
    household = seed_household(db)
    db.commit()
    owner = db.query(User).filter(User.email == SEED_OWNER_EMAIL).first()
    member = (
        db.query(HouseholdMember)
        .filter(
            HouseholdMember.household_id == household.id,
            HouseholdMember.user_id == owner.id,
        )
        .first()
    )
    return db, HouseholdContext(user=owner, household=household, member=member, role="owner")


def test_financial_context_is_provenanced_minimised_and_read_only(client):
    db, ctx = _seed_owner_context()
    try:
        personal = Account(
            household_id=ctx.household.id,
            name="Private personal account",
            type="bank",
            currency="NGN",
            owner_member_id=ctx.member.id,
            access_scope="personal",
            current_balance=12345,
            available_balance=12345,
            status="active",
        )
        db.add(personal)
        db.commit()
        before_accounts = db.query(Account).filter(
            Account.household_id == ctx.household.id
        ).count()

        context = build_financial_context(
            db,
            ctx,
            intent="financial_question",
            sections={
                "summary",
                "budgets",
                "obligations",
                "savings_goals",
                "allocations",
                "accounts",
                "categories",
            },
            today=date(2026, 12, 10),
        )
        safe = build_provider_context(context)

        assert safe["schema_version"] == "1"
        assert safe["scope"] == "household"
        assert safe["currency"] == ctx.household.base_currency
        assert safe["provenance"]["context_engine"] == "financial_context_v1"
        assert safe["facts"]["allocations"]["source"] == "allocation_rules_and_latest_run"
        assert safe["policy"]["writes_allowed"] is False
        assert (
            safe["facts"]["summary"]["cash_total"]["source"] == "visible_account_balances"
        )
        assert safe["facts"]["summary"]["cash_total"]["as_of"] == "2026-12-10"
        assert "Private personal account" in [
            row["name"] for row in safe["facts"]["accounts"]
        ]
        assert "categories" in safe["facts"]
        assert str(ctx.household.id) not in str(safe)
        assert str(ctx.member.id) not in str(safe)
        assert not db.new
        assert not db.dirty
        assert not db.deleted
        assert db.query(Account).filter(
            Account.household_id == ctx.household.id
        ).count() == before_accounts
    finally:
        db.close()


def test_viewer_context_excludes_personal_accounts(client):
    db, owner_ctx = _seed_owner_context()
    try:
        db.add(Account(
            household_id=owner_ctx.household.id,
            name="Private account must not appear",
            type="bank",
            currency="NGN",
            owner_member_id=owner_ctx.member.id,
            access_scope="personal",
            current_balance=1000,
            available_balance=1000,
            status="active",
        ))
        db.commit()
        db.add_all([
            SinkingFund(
                household_id=owner_ctx.household.id,
                name="Viewer unlinked fund",
                target_amount=8000,
                current_amount=500,
                status="active",
            ),
            Goal(
                household_id=owner_ctx.household.id,
                name="Viewer unlinked goal",
                type="savings",
                target_amount=12000,
                status="active",
            ),
        ])
        db.commit()
        viewer_user = User(
            email="privacy-viewer@example.com",
            password_hash="test-hash",
            display_name="Privacy Viewer",
            status="active",
        )
        db.add(viewer_user)
        db.flush()
        viewer_member = HouseholdMember(
            household_id=owner_ctx.household.id,
            user_id=viewer_user.id,
            display_name="Privacy Viewer",
            role="viewer",
            relationship="other",
            member_type="adult",
        )
        db.add(viewer_member)
        db.commit()
        viewer_ctx = HouseholdContext(
            user=viewer_user,
            household=owner_ctx.household,
            member=viewer_member,
            role="viewer",
        )
        context = build_financial_context(
            db, viewer_ctx, sections={"summary", "accounts", "savings_goals"},
            today=date(2026, 12, 10),
        )
        safe = build_provider_context(context)
        names = [row["name"] for row in safe["facts"]["accounts"]]

        assert "Private account must not appear" not in names
        savings = safe["facts"]["savings_goals"]
        assert "Viewer unlinked fund" not in [row["name"] for row in savings["funds"]]
        assert "Viewer unlinked goal" not in [row["name"] for row in savings["goals"]]
        assert safe["scope"] == "shared_only"
        assert safe["policy"]["read_only"] is True
        minimal = build_financial_context(
            db, viewer_ctx, sections={"accounts"}, today=date(2026, 12, 10)
        )
        assert set(minimal["facts"]) == {"accounts"}
    finally:
        db.close()


def test_member_context_includes_only_own_and_shared_accounts(client):
    db, owner_ctx = _seed_owner_context()
    try:
        partner = (
            db.query(HouseholdMember)
            .filter(
                HouseholdMember.household_id == owner_ctx.household.id,
                HouseholdMember.role == "partner",
            )
            .first()
        )
        own_account = Account(
            household_id=owner_ctx.household.id,
            name="Member visible personal account",
            type="bank",
            currency="NGN",
            owner_member_id=owner_ctx.member.id,
            access_scope="personal",
            current_balance=2500,
            available_balance=2500,
            status="active",
        )
        other_account = Account(
            household_id=owner_ctx.household.id,
            name="Partner private account",
            type="bank",
            currency="NGN",
            owner_member_id=partner.id,
            access_scope="personal",
            current_balance=7500,
            available_balance=7500,
            status="active",
        )
        db.add_all([own_account, other_account])
        db.commit()
        member_user = User(
            email="privacy-member@example.com",
            password_hash="test-hash",
            display_name="Privacy Member",
            status="active",
        )
        db.add(member_user)
        db.flush()
        member_record = HouseholdMember(
            household_id=owner_ctx.household.id,
            user_id=member_user.id,
            display_name="Privacy Member",
            role="member",
            relationship="other",
            member_type="adult",
        )
        db.add(member_record)
        db.commit()
        own_account.owner_member_id = member_record.id
        other_account.owner_member_id = partner.id
        db.add(own_account)
        private_obligation = Obligation(
            household_id=owner_ctx.household.id,
            name="Partner private obligation",
            amount=10000,
            currency="NGN",
            next_due_date=date(2026, 12, 20),
            beneficiary_member_id=partner.id,
            status="active",
        )
        db.add(private_obligation)
        db.flush()
        db.add(SinkingFund(
            household_id=owner_ctx.household.id,
            name="Partner private fund",
            target_amount=20000,
            current_amount=5000,
            obligation_id=private_obligation.id,
            status="active",
        ))
        shared_account = Account(
            household_id=owner_ctx.household.id,
            name="Shared household savings account",
            type="savings",
            currency="NGN",
            access_scope="shared",
            current_balance=0,
            available_balance=0,
            status="active",
        )
        db.add(shared_account)
        db.flush()
        db.add_all([
            Goal(
                household_id=owner_ctx.household.id,
                name="Partner private goal",
                type="savings",
                target_amount=30000,
                funding_source_account_id=other_account.id,
                status="active",
            ),
            Goal(
                household_id=owner_ctx.household.id,
                name="Shared household goal",
                type="savings",
                target_amount=50000,
                funding_source_account_id=shared_account.id,
                status="active",
            ),
            Goal(
                household_id=owner_ctx.household.id,
                name="Unlinked unclassified goal",
                type="savings",
                target_amount=15000,
                status="active",
            ),
        ])
        db.add(SinkingFund(
            household_id=owner_ctx.household.id,
            name="Unlinked unclassified fund",
            target_amount=10000,
            current_amount=1000,
            status="active",
        ))
        db.commit()
        member_ctx = HouseholdContext(
            user=member_user,
            household=owner_ctx.household,
            member=member_record,
            role="member",
        )
        context = build_financial_context(
            db, member_ctx, sections={"summary", "accounts"}, today=date(2026, 12, 10)
        )
        safe = build_provider_context(context)
        names = [row["name"] for row in safe["facts"]["accounts"]]

        assert "Member visible personal account" in names
        assert "Partner private account" not in names
        assert safe["scope"] == "member_visible"
        assert safe["policy"]["read_only"] is True
        goals_context = build_financial_context(
            db, member_ctx, sections={"savings_goals"}, today=date(2026, 12, 10)
        )
        savings = build_provider_context(goals_context)["facts"]["savings_goals"]
        fund_names = [row["name"] for row in savings["funds"]]
        goal_names = [row["name"] for row in savings["goals"]]
        assert "Partner private fund" not in fund_names
        assert "Unlinked unclassified fund" not in fund_names
        assert "Partner private goal" not in goal_names
        assert "Unlinked unclassified goal" not in goal_names
        assert "Shared household goal" in goal_names
    finally:
        db.close()


def test_financial_context_rejects_cross_household_membership(client):
    db, owner_ctx = _seed_owner_context()
    try:
        other_household = Household(name="Unrelated household", slug="privacy-other-household")
        db.add(other_household)
        db.commit()
        mismatched = HouseholdContext(
            user=owner_ctx.user,
            household=other_household,
            member=owner_ctx.member,
            role=owner_ctx.member.role,
        )
        with pytest.raises(PrivacyPolicyError, match="membership"):
            build_financial_context(db, mismatched, today=date(2026, 12, 10))
    finally:
        db.close()



def test_provider_context_redacts_sensitive_keys_with_format_variants():
    context = {
        "API-KEY": "api-key-value",
        "APIKey": "acronym-api-key-value",
        "clientSecret": "client-secret-value",
        "sessionToken": "camel-session-token-value",
        "session-token": "session-token-value",
        "transactionDescription": "private transaction narration",
        "nested": {
            "privateKey": "private-key-value",
            "authorizationHeader": "Bearer hidden-token",
        },
        "currency": "NGN",
        "valid": True,
    }

    cleaned = sanitize_provider_context(context)

    assert "API-KEY" not in cleaned
    assert "APIKey" not in cleaned
    assert "clientSecret" not in cleaned
    assert "sessionToken" not in cleaned
    assert "session-token" not in cleaned
    assert "transactionDescription" not in cleaned
    assert "privateKey" not in cleaned["nested"]
    assert "authorizationHeader" not in cleaned["nested"]
    assert cleaned["currency"] == "NGN"
    assert cleaned["valid"] is True


def test_provider_gate_is_fail_closed_for_every_partial_combination():
    from itertools import product

    for external, gateway, context in product((False, True), repeat=3):
        settings = SimpleNamespace(
            ai_external_provider_enabled=external,
            ai_privacy_gateway_enabled=gateway,
            ai_financial_context_enabled=context,
        )
        assert provider_context_allowed(settings) is (
            external and gateway and context
        )


def test_provider_bound_context_can_be_manually_inspected(client):
    """Print a synthetic, sanitized payload without invoking an external provider."""
    db, ctx = _seed_owner_context()
    try:
        context = build_financial_context(
            db,
            ctx,
            intent="financial_question",
            sections={
                "summary",
                "budgets",
                "obligations",
                "savings_goals",
                "allocations",
                "accounts",
                "categories",
            },
            today=date(2026, 12, 11),
        )
        safe = build_provider_context(context)
        serialized = json.dumps(safe, indent=2, ensure_ascii=False)

        assert safe["policy"]["read_only"] is True
        assert safe["policy"]["writes_allowed"] is False
        assert str(ctx.household.id) not in serialized
        assert str(ctx.member.id) not in serialized
        assert str(ctx.user.id) not in serialized
        assert ctx.user.email not in serialized
        assert not db.new
        assert not db.dirty
        assert not db.deleted

        print("\n========== SYNTHETIC PROVIDER-BOUND CONTEXT ==========")
        print(serialized)
        print("\n========== PRIVACY ASSERTIONS PASSED ==========")
        print("Household, member and user identifiers excluded.")
        print("Owner email excluded.")
        print("Context is read-only; no database writes were staged.")
        print("No external AI provider was called.")
    finally:
        db.close()
