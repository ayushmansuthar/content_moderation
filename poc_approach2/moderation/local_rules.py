"""Local Melpot policy rules (regex) — Layer 1 in Approach 2.

Unlike Approach 1 (where rules only *hint* to spend Haiku), here local rules
are a first-class screening layer: they always run and can vote block/flag
before Haiku.

OpenAI Moderation still handles harassment / violence / sexual / self-harm.
These rules cover Melpot commerce gaps the free API often misses.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class RuleHit:
    """One matched local rule."""

    rule_id: str
    label: str
    severity: str  # "flag" | "block"
    matched: str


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
    Always-on Layer 1 check in Approach 2.

    Walk every regex; collect all matches (a post can hit scam + payment).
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
                    matched=m.group(0),
                )
            )
    return hits


def decision_from_hits(hits: list[RuleHit]) -> str | None:
    """
    Local-rules vote for merge_decision():
      block if any block-severity hit, else flag, else None.
    """
    if not hits:
        return None
    if any(h.severity == "block" for h in hits):
        return "block"
    return "flag"