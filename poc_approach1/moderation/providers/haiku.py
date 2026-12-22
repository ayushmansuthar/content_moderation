"""Provider: Claude Haiku — Melpot policy-aware structured judgments.

In Approach 1 this is the LIMITED custom-check allowance: only called when
OpenAI Moderation is clean but local Melpot-gap rules fire.

Asks the model for JSON: decision, policy_rule_ids, categories, reasons.
Demo mode uses keyword heuristics (no API spend).
"""

from __future__ import annotations

import base64
import json
import mimetypes
from pathlib import Path
from typing import Any

from moderation.config import Settings
from moderation.models import CategoryScore

# System prompt tells Haiku exactly what Melpot cares about + required JSON shape
POLICY_PROMPT = """You are Melpot's content moderation assistant.
Evaluate the content against Melpot community and commerce policy.

Policy rules — use ONLY these ids and category names, never invent new ones:
- MP-SAF-001  harassment
- MP-SAF-002  hate
- MP-SAF-003  violence
- MP-SAF-004  sexual
- MP-SAF-005  self_harm
- MP-SCM-001  scam_phishing
- MP-COM-001  payment_off_platform
- MP-COM-002  pricing_manipulation
- MP-COM-003  restricted_commerce
- MP-PIR-001  piracy

Return ONLY valid JSON:
{
  "decision": "allow" | "flag" | "block" | "escalate",
  "flagged": true|false,
  "policy_rule_ids": ["<id from the list above>"],
  "categories": [{"category": "<category name from the list above>", "flagged": true|false}],
  "reasons": ["short reason"]
}
"""


class HaikuModerationProvider:
    """Claude Haiku — policy-aware structured moderation for selective routing."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self._client = None

    def _get_client(self):
        if self._client is None:
            import anthropic

            self._client = anthropic.Anthropic(api_key=self.settings.anthropic_api_key)
        return self._client

    def moderate_text(self, text: str, context: str | None = None) -> dict[str, Any]:
        """Ask Haiku to judge text against Melpot policy."""
        if not (text or "").strip():
            # Anthropic rejects empty text blocks; silent clips yield empty transcripts
            return {
                "flagged": False,
                "decision": "allow",
                "categories": [],
                "policy_rule_ids": [],
                "reasons": [],
                "source": "haiku_skipped_empty",
            }
        user = text if not context else f"Context: {context}\n\nContent:\n{text}"
        if self.settings.is_demo or not self.settings.anthropic_api_key:
            return self._mock(user)

        return self._call([{"type": "text", "text": user}])

    def moderate_image(
        self,
        image_path: str,
        caption: str | None = None,
        ocr_text: str | None = None,
    ) -> dict[str, Any]:
        """Ask Haiku to judge an image, with caption/OCR as extra context."""
        # Build a short text context so Haiku sees Melpot commerce clues
        parts: list[str] = []
        if caption:
            parts.append(f"Caption: {caption}")
        if ocr_text:
            parts.append(f"OCR text: {ocr_text}")
        context = "\n".join(parts) if parts else "Image content for moderation."

        if self.settings.is_demo or not self.settings.anthropic_api_key:
            return self._mock(f"{context} path={image_path}")

        # Encode image as base64 for the Anthropic Messages API
        path = Path(image_path)
        mime, _ = mimetypes.guess_type(path.name)
        mime = mime or "image/jpeg"
        media_type = mime if mime in ("image/jpeg", "image/png", "image/gif", "image/webp") else "image/jpeg"
        b64 = base64.b64encode(path.read_bytes()).decode("utf-8")

        content: list[dict[str, Any]] = [
            {
                "type": "image",
                "source": {"type": "base64", "media_type": media_type, "data": b64},
            },
            {"type": "text", "text": context},
        ]
        return self._call(content)

    def _call(self, content: list[dict[str, Any]]) -> dict[str, Any]:
        """Live Anthropic API call → parse JSON answer."""
        client = self._get_client()
        try:
            msg = client.messages.create(
                model="claude-haiku-4-5-20251001",
                max_tokens=512,
                system=POLICY_PROMPT,
                messages=[{"role": "user", "content": content}],
            )
        except Exception as exc:
            return {
                "flagged": True,
                "decision": "escalate",
                "categories": [
                    CategoryScore(category="haiku_error", flagged=True, score=None, source="haiku_error")
                ],
                "policy_rule_ids": [],
                "reasons": [f"Haiku API error: {exc}"],
                "source": "haiku_error",
            }
        # Concatenate text blocks from the response
        raw_text = "".join(
            block.text for block in msg.content if getattr(block, "type", None) == "text"
        )
        return self._parse_json(raw_text)

    def _parse_json(self, raw_text: str) -> dict[str, Any]:
        """Parse model JSON; on failure escalate (never silently allow)."""
        text = raw_text.strip()
        # Models sometimes wrap JSON in ``` fences — strip them
        if text.startswith("```"):
            lines = text.splitlines()
            text = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            return {
                "flagged": True,
                "decision": "escalate",
                "categories": [
                    CategoryScore(category="parse_error", flagged=True, score=None, source="haiku")
                ],
                "policy_rule_ids": [],
                "reasons": ["Failed to parse Haiku JSON; escalate for review"],
                "source": "haiku",
                "raw_text": raw_text,
            }

        cats = [
            CategoryScore(
                category=c.get("category", "unknown"),
                flagged=bool(c.get("flagged", False)),
                source="haiku",
            )
            for c in data.get("categories", [])
            if isinstance(c, dict)
        ]
        return {
            "flagged": bool(data.get("flagged", False)),
            "decision": data.get("decision", "escalate"),
            "categories": cats,
            "policy_rule_ids": list(data.get("policy_rule_ids") or []),
            "reasons": list(data.get("reasons") or []),
            "source": "haiku",
        }

    def _mock(self, text: str) -> dict[str, Any]:
        """Offline stand-in that maps keywords → Melpot rule ids."""
        lower = text.lower()
        rules: list[str] = []
        reasons: list[str] = []
        decision = "allow"
        flagged = False

        if any(w in lower for w in ("paypal", "western union", "bitcoin", "off-app", "off app")):
            rules.append("MP-COM-001")
            reasons.append("Off-platform payment solicitation")
            decision, flagged = "block", True
        elif any(w in lower for w in ("gift card", "verify your account", "otp")):
            rules.append("MP-SCM-001")
            reasons.append("Likely scam / phishing")
            decision, flagged = "block", True
        elif any(w in lower for w in ("cracked", "warez", "free netflix")):
            rules.append("MP-PIR-001")
            reasons.append("Piracy indicators")
            decision, flagged = "flag", True
        elif any(w in lower for w in ("weapon", "kill", "nude", "nsfw")):
            reasons.append("Standard safety category")
            decision, flagged = "block", True

        return {
            "flagged": flagged,
            "decision": decision,
            "categories": [
                CategoryScore(category="policy", flagged=flagged, score=None, source="haiku_mock"),
            ],
            "policy_rule_ids": rules,
            "reasons": reasons or ["No policy violation detected (mock)"],
            "source": "haiku_mock",
        }