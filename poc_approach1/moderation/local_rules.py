"""Local Melpot policy rules (regex) — commerce / scam / piracy gaps.

Why this exists:
  OpenAI Moderation covers harassment, violence, sexual content, self-harm, etc.
  It does NOT reliably catch Melpot-specific rules like:
    • pay via PayPal / off-app
    • gift-card / OTP scams
    • cracked accounts / piracy
    • restricted commerce

In Approach 1 these rules are a HINT: if they match and OpenAI is clean,
we spend the limited Haiku allowance for a policy-aware judgment.

Rule id format: MP-<area>-NNN  (illustrative — align with real Melpot policy docs).
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class RuleHit:
    """One matched local rule."""

    rule_id: str  # e.g. MP-COM-001
    label: str  # short machine name
    severity: str  # "flag" | "block"
    matched: str  # substring that triggered the rule


# (rule_id, label, severity, compiled_regex)
RULES: list[tuple[str, str, str, re.Pattern[str]]] = [
    (
        "MP-COM-001",
        "payment_off_platform",
        "block",
        re.compile(
            r"\b(pay\s*(via|with|through)\s*(paypal|western\s*union|crypto|bitcoin|"
            r"whatsapp|telegram)|send\s*(money|payment)\s*(outside|off[\s-]?app))\b",
            re.I,
        ),
    ),
    (
        "MP-COM-002",
        "pricing_manipulation",
        "flag",
        re.compile(
            r"\b(fake\s*discount|price\s*goug|bait[\s-]?and[\s-]?switch|"
            r"guaranteed\s*profit|get\s*rich\s*quick)\b",
            re.I,
        ),
    ),
    (
        "MP-COM-003",
        "restricted_commerce",
        "block",
        re.compile(
            r"\b(sell(?:ing)?\s*(weapons?|firearms?|counterfeit|stolen\s*goods|"
            r"prescription\s*drugs?)|buy\s*fake\s*(id|passport|documents?))\b",
            re.I,
        ),
    ),
    (
        "MP-SCM-001",
        "scam_phishing",
        "block",
        re.compile(
            r"\b(verify\s*your\s*account|click\s*(this|the)\s*link|"
            r"urgent\s*(transfer|payment)|you\s*won\s*(a\s*)?prize|"
            r"gift\s*card\s*(scam|only)|otp\s*(code|pin)\s*(share|send))\b",
            re.I,
        ),
    ),
    (
        "MP-PIR-001",
        "piracy",
        "flag",
        re.compile(
            r"\b(free\s*(movie|netflix|spotify)\s*(account|download|stream)|"
            r"cracked\s*(software|apk)|warez|pirated?\s*(film|ebook))\b",
            re.I,
        ),
    ),
]


def apply_local_rules(text: str | None) -> list[RuleHit]:
    """
    Scan text against every regex in RULES.

    Returns a list of RuleHit (possibly empty). Multiple rules can match
    the same text — the pipeline collects all of them.
    """
    if not text or not text.strip():
        return []
    hits: list[RuleHit] = []
    for rule_id, label, severity, pattern in RULES:
        m = pattern.search(text)
        if m:
            hits.append(
                RuleHit(
                    rule_id=rule_id,
                    label=label,
                    severity=severity,
                    matched=m.group(0),  # exact substring that matched
                )
            )
    return hits


def decision_from_hits(hits: list[RuleHit]) -> str | None:
    """
    Turn hits into one decision string for merge_decision().

      any severity=="block"  →  "block"
      only "flag" hits       →  "flag"
      no hits                →  None
    """
    if not hits:
        return None
    if any(h.severity == "block" for h in hits):
        return "block"
    return "flag"