"""Registry and evidence-backed compatibility metadata for Nigerian alert senders.

A registered sender domain is not evidence that transaction parsing is supported.
Only providers with end-to-end debit/credit/amount/date regression samples are
listed as supported. Unvalidated providers deliberately fall back to the generic
parser and any uncertain message remains rejected/manual-review.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Provider:
    id: str
    name: str
    kind: str
    domains: tuple[str, ...]
    compatibility: str
    sample_count: int
    capabilities: tuple[str, ...]
    evidence: str


# "supported" means end-to-end amount, currency, direction and transaction-date
# coverage exists in test_gmail_real_eml_templates.py. "partial" means only
# limited intent/direction handling exists. "unsupported" means registered for
# identification only; no provider-specific parser claim is made.
_PROVIDERS: tuple[Provider, ...] = (
    Provider("opay", "OPay", "fintech", ("opay-nigeria.com",), "supported", 1,
             ("debit", "amount", "currency", "date", "balance_exclusion"),
             "Anonymised transfer-success MIME template regression."),
    Provider("uba", "United Bank for Africa", "bank", ("ubagroup.com",), "supported", 2,
             ("debit", "credit", "amount", "currency", "date", "balance_exclusion"),
             "Anonymised debit and credit MIME template regressions."),
    Provider("gtbank", "Guaranty Trust Bank", "bank", ("gtbank.com",), "supported", 2,
             ("debit", "credit", "amount", "date", "balance_exclusion"),
             "Anonymised GeNS debit and credit MIME template regressions."),
    Provider("piggyvest", "PiggyVest", "fintech", ("piggyvest.com",), "partial", 0,
             ("limited_direction",), "Limited Flex Wallet direction rule; no full alert fixture."),
    Provider("zenith", "Zenith Bank", "bank", ("zenithbank.com",), "unsupported", 0,
             (), "Sender identification only; real MIME fixtures required."),
    Provider("access_bank", "Access Bank", "bank", ("accessbankplc.com",), "unsupported", 0,
             (), "Sender identification only; real MIME fixtures required."),
    Provider("first_bank", "FirstBank", "bank", ("firstbanknigeria.com",), "unsupported", 0,
             (), "Sender identification only; real MIME fixtures required."),
    Provider("fidelity_bank", "Fidelity Bank", "bank", ("fidelitybank.ng",), "unsupported", 0,
             (), "Sender identification only; real MIME fixtures required."),
    Provider("fcmb", "FCMB", "bank", ("fcmb.com",), "unsupported", 0,
             (), "Sender identification only; real MIME fixtures required."),
    Provider("stanbic_ibtc", "Stanbic IBTC", "bank", ("stanbicibtc.com",), "unsupported", 0,
             (), "Sender identification only; real MIME fixtures required."),
    Provider("sterling", "Sterling Bank", "bank", ("sterling.ng",), "unsupported", 0,
             (), "Sender identification only; real MIME fixtures required."),
    Provider("wema", "Wema Bank", "bank", ("wemabank.com",), "unsupported", 0,
             (), "Sender identification only; real MIME fixtures required."),
    Provider("union_bank", "Union Bank", "bank", ("unionbankng.com",), "unsupported", 0,
             (), "Sender identification only; real MIME fixtures required."),
    Provider("moniepoint", "Moniepoint", "fintech", ("moniepoint.com",), "unsupported", 0,
             (), "Sender identification only; real MIME fixtures required."),
    Provider("kuda", "Kuda", "fintech", ("kuda.com",), "unsupported", 0,
             (), "Sender identification only; real MIME fixtures required."),
)


def _sender_domain(sender: str) -> str:
    value = sender.strip().lower()
    if "<" in value and ">" in value:
        value = value.rsplit("<", 1)[-1].split(">", 1)[0]
    return value.rsplit("@", 1)[-1].strip().rstrip(">")


def identify_provider(sender: str) -> str:
    domain = _sender_domain(sender)
    for provider in _PROVIDERS:
        for trusted_domain in provider.domains:
            if domain == trusted_domain or domain.endswith("." + trusted_domain):
                return provider.id
    return "other"


def compatibility_dashboard() -> dict:
    """Return public-safe provider coverage metadata; never exposes email data."""
    providers = [
        {
            "id": provider.id,
            "name": provider.name,
            "kind": provider.kind,
            "compatibility": provider.compatibility,
            "sample_count": provider.sample_count,
            "capabilities": list(provider.capabilities),
            "evidence": provider.evidence,
        }
        for provider in _PROVIDERS
    ]
    return {
        "programme": "IPÌLẸ̀ Multi-Bank Gmail Compatibility",
        "version": 1,
        "summary": {
            "supported": sum(p["compatibility"] == "supported" for p in providers),
            "partial": sum(p["compatibility"] == "partial" for p in providers),
            "unsupported": sum(p["compatibility"] == "unsupported" for p in providers),
            "total_registered": len(providers),
        },
        "providers": providers,
        "safety": {
            "unknown_or_ambiguous_fields": "manual_review",
            "automatic_posting": "subject_to_existing_household_rules",
            "sender_domain_is_not_transaction_evidence": True,
        },
    }
