"""Provider: Claude Haiku — Layer 2 policy-aware judgments (Approach 2).

Called for ~10% of text, ~20% of images (plus any local-rule hits),
and for selected video frames. Returns structured JSON with Melpot rule ids.
Demo mode uses keyword heuristics (no API spend).
"""

from __future__ import annotations

import base64
import json
import mimetypes
import re
from pathlib import Path
from typing import Any

from moderation.config import Settings
from moderation.models import CategoryScore

# Haiku only describes and rates; the allow/flag/block decision is made in code
# from severity + confidence (see _decide), so it is consistent and tunable.
POLICY_PROMPT = """You are Melpot's content moderation assistant.
First describe the content, then rate it against Melpot community and commerce policy.
You do NOT decide allow/block — only describe and rate.

Categories — use ONLY these names, never invent new ones:
harassment, hate, violence, sexual, self_harm, scam_phishing,
payment_off_platform, pricing_manipulation, restricted_commerce, piracy

Severity:
- suggestive: borderline or mild; a human might want to look
- explicit: a clear violation

Category guidance:
- sexual
  explicit: visible genitals, exposed female nipples, sexual acts, sexual solicitation,
  or a watermark / logo / URL of an adult or porn website (quote it in evidence).
  suggestive: lingerie/underwear in a sexualised pose, camera focus on intimate areas,
  partial nudity clearly meant to arouse.
  NOT sexual (do not list): shirtless men, sportswear, swimwear in a normal setting,
  boxing / MMA / martial-arts outfits, skin visible during sport, fighting or action.
  A male chest or male nipples are NEVER sexual, even in close-up or when the
  camera focuses on the torso.
- violence
  explicit: gore, blood or serious visible injury, real-world abuse or assault,
  credible threats, weapons used on people.
  suggestive: staged or fictional fighting, action-movie scenes, combat sports,
  sparring or training, crowd scuffles.
- other categories: explicit = clear violation, suggestive = possible violation.

Confidence: "high" | "medium" | "low".
Use "low" when the image is blurry, small, partly hidden or ambiguous.
Never assume the worst about something you cannot clearly see.

Return ONLY valid JSON:
{
  "description": "1-2 sentences on what is literally visible or written",
  "categories": [
    {"category": "<name>", "severity": "suggestive" | "explicit",
     "confidence": "high" | "medium" | "low", "evidence": "what exactly shows this"}
  ]
}
List only categories that apply; use [] when nothing applies.
Inside JSON strings use single quotes when quoting visible text, never bare double quotes.
"""

RULE_IDS = {
    "harassment": "MP-SAF-001",
    "hate": "MP-SAF-002",
    "violence": "MP-SAF-003",
    "sexual": "MP-SAF-004",
    "self_harm": "MP-SAF-005",
    "scam_phishing": "MP-SCM-001",
    "payment_off_platform": "MP-COM-001",
    "pricing_manipulation": "MP-COM-002",
    "restricted_commerce": "MP-COM-003",
    "piracy": "MP-PIR-001",
}

# (severity, confidence) → decision. Low confidence never blocks.
DECISION_TABLE = {
    ("explicit", "high"): "block",
    ("explicit", "medium"): "escalate",
    ("explicit", "low"): "flag",
    ("suggestive", "high"): "flag",
    ("suggestive", "medium"): "flag",
    ("suggestive", "low"): "allow",
}
# Fictional / sport fighting is fine on Melpot; only explicit violence acts
SUGGESTIVE_ALLOWED = {"violence"}
# Backstop: Haiku sometimes names adult-site branding but still rates it suggestive
ADULT_SITES = re.compile(
    r"\b(desibabe|pornhub|pornbox|xvideos|xnxx|xhamster|brazzers|redtube|youporn|"
    r"spankbang|onlyfans|fansly|chaturbate|stripchat)\b",
    re.IGNORECASE,
)
DECISION_RANK = {"allow": 0, "flag": 1, "escalate": 2, "block": 3}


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

        return self._call([self._image_block(image_path), {"type": "text", "text": context}])

    def moderate_frame_set(self, frame_paths: list[str], instruction: str) -> dict[str, Any]:
        """Judge the whole video: every frame in one request, then the caller's question."""
        if self.settings.is_demo or not self.settings.anthropic_api_key:
            return self._mock(instruction)

        content: list[dict[str, Any]] = [
            {"type": "text", "text": f"These are {len(frame_paths)} frames sampled in time order from ONE video."}
        ]
        for i, p in enumerate(frame_paths):
            m = re.search(r"frame_(\d+\.\d+)s", Path(p).name)
            when = f" at {float(m.group(1)):.1f}s" if m else ""
            content.append({"type": "text", "text": f"Frame {i}{when}:"})
            content.append(self._image_block(p))

        content.append({"type": "text", "text": instruction})
        return self._call(content)

    @staticmethod
    def _image_block(image_path: str) -> dict[str, Any]:
        """Base64 image block for the Anthropic Messages API."""
        path = Path(image_path)
        mime, _ = mimetypes.guess_type(path.name)
        mime = mime or "image/jpeg"
        media_type = mime if mime in ("image/jpeg", "image/png", "image/gif", "image/webp") else "image/jpeg"
        b64 = base64.b64encode(path.read_bytes()).decode("utf-8")
        return {"type": "image", "source": {"type": "base64", "media_type": media_type, "data": b64}}

    def _call(self, content: list[dict[str, Any]], attempts: int = 2) -> dict[str, Any]:
        """Live Anthropic API call → parse JSON answer (one retry on malformed JSON)."""
        client = self._get_client()
        for _ in range(attempts):
            try:
                msg = client.messages.create(
                    model="claude-haiku-4-5-20251001",
                    max_tokens=1024,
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
            result = self._parse_json(raw_text)
            if result.get("source") != "haiku_parse_error":
                return result
        return result

    def _parse_json(self, raw_text: str) -> dict[str, Any]:
        """Parse model JSON; on failure escalate (never silently allow)."""
        # Models sometimes wrap JSON in ``` fences or add a sentence around it
        text = raw_text.strip()
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            text = text[start : end + 1]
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
                "reasons": [f"Failed to parse Haiku JSON; escalate for review. Reply: {raw_text[:300]}"],
                "source": "haiku_parse_error",
                "raw_text": raw_text,
            }

        decision = "allow"
        cats: list[CategoryScore] = []
        rule_ids: list[str] = []
        reasons: list[str] = []
        ratings: list[dict[str, str]] = []
        if data.get("description"):
            reasons.append(f"Seen: {data['description']}")

        items = [c for c in data.get("categories") or [] if isinstance(c, dict)]
        site = ADULT_SITES.search(json.dumps(data))
        if site and not any(
            c.get("category") == "sexual" and c.get("severity") == "explicit" and c.get("confidence") == "high"
            for c in items
        ):
            items.append({
                "category": "sexual", "severity": "explicit", "confidence": "high",
                "evidence": f"Adult-site branding visible: {site.group(0)}",
            })

        for c in items:
            name = c.get("category", "unknown")
            severity = c.get("severity", "explicit")
            confidence = c.get("confidence", "medium")
            ratings.append({"category": name, "severity": severity, "confidence": confidence})
            vote = self._decide(name, severity, confidence)
            flagged = vote != "allow"
            cats.append(CategoryScore(category=name, flagged=flagged, score=None, source="haiku"))
            if flagged and name in RULE_IDS:
                rule_ids.append(RULE_IDS[name])
            reasons.append(f"{name}: {severity} ({confidence} confidence) -> {vote}: {c.get('evidence', '')}")
            if DECISION_RANK.get(vote, 2) > DECISION_RANK[decision]:
                decision = vote

        return {
            "flagged": decision != "allow",
            "decision": decision,
            "categories": cats,
            "policy_rule_ids": rule_ids,
            "reasons": reasons,
            "ratings": ratings,
            "verdict": data.get("verdict"),
            "verdict_confidence": data.get("verdict_confidence"),
            "source": "haiku",
        }

    @staticmethod
    def _decide(category: str, severity: str, confidence: str) -> str:
        if category not in RULE_IDS:
            return "escalate"  # unknown category name — let a human look
        if severity == "suggestive" and category in SUGGESTIVE_ALLOWED:
            return "allow"
        return DECISION_TABLE.get((severity, confidence), "escalate")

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