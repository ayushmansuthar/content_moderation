"""Provider: OpenAI Moderation API (free for moderation requests).

Used as the primary safety screen for text and images.
Returns a dict: {flagged, categories, decision, source}.

In demo mode (or without OPENAI_API_KEY) uses keyword heuristics so the
POC runs offline.
"""

from __future__ import annotations

import base64
import mimetypes
from pathlib import Path
from typing import Any

from moderation.config import Settings
from moderation.models import CategoryScore


class OpenAIModerationProvider:
    """Wraps omni-moderation-latest for text and image inputs."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self._client = None  # lazy-created only when we make a live API call

    def _get_client(self):
        """Create the OpenAI client once and reuse it."""
        if self._client is None:
            from openai import OpenAI

            self._client = OpenAI(api_key=self.settings.openai_api_key)
        return self._client

    def moderate_text(self, text: str) -> dict[str, Any]:
        """Moderate a text string. Falls back to mock in demo mode."""
        if self.settings.is_demo or not self.settings.openai_api_key:
            return self._mock_text(text)

        client = self._get_client()
        resp = client.moderations.create(model="omni-moderation-latest", input=text)
        return self._parse(resp.results[0], source="openai_moderation")

    def moderate_image(self, image_path: str, caption: str | None = None) -> dict[str, Any]:
        """Moderate an image (optionally with a text caption)."""
        if self.settings.is_demo or not self.settings.openai_api_key:
            return self._mock_image(image_path, caption)

        # OpenAI expects a data-URL for local files
        path = Path(image_path)
        mime, _ = mimetypes.guess_type(path.name)
        mime = mime or "image/jpeg"
        b64 = base64.b64encode(path.read_bytes()).decode("utf-8")
        data_url = f"data:{mime};base64,{b64}"

        # Multimodal input: optional caption text + image
        inputs: list[dict[str, Any]] = [{"type": "image_url", "image_url": {"url": data_url}}]
        if caption:
            inputs.insert(0, {"type": "text", "text": caption})

        client = self._get_client()
        resp = client.moderations.create(model="omni-moderation-latest", input=inputs)
        return self._parse(resp.results[0], source="openai_moderation", visual=True)

    def _parse(self, result: Any, source: str, visual: bool = False) -> dict[str, Any]:
        """Convert the SDK response object into our simple dict shape."""
        categories: list[CategoryScore] = []
        cats = getattr(result, "categories", None)
        scores = getattr(result, "category_scores", None)
        cat_dict = cats.model_dump() if hasattr(cats, "model_dump") else dict(cats or {})
        score_dict = scores.model_dump() if hasattr(scores, "model_dump") else dict(scores or {})

        for name, flagged in cat_dict.items():
            if isinstance(flagged, bool):
                categories.append(
                    CategoryScore(
                        category=name,
                        flagged=flagged,
                        score=float(score_dict.get(name) or 0),
                        source=source,
                    )
                )

        flagged = bool(getattr(result, "flagged", False))
        return {
            "flagged": flagged,
            "categories": categories,
            # Tiers only for depicted violence; written threats in text always block
            "decision": (
                self._tiered_decision(flagged, cat_dict, score_dict)
                if visual
                else ("block" if flagged else "allow")
            ),
            "source": source,
        }

    def _tiered_decision(self, flagged: bool, cat_dict: dict, score_dict: dict) -> str:
        """Any non-violence flag blocks; violence alone blocks only when graphic."""
        if not flagged:
            return "allow"
        violence_keys = {"violence", "violence/graphic", "violence_graphic"}
        if any(f is True and name not in violence_keys for name, f in cat_dict.items()):
            return "block"
        graphic = float(score_dict.get("violence/graphic") or score_dict.get("violence_graphic") or 0)
        if graphic >= self.settings.violence_graphic_block:
            return "block"
        if float(score_dict.get("violence") or 0) >= self.settings.violence_flag:
            return "flag"
        return "allow"

    # ----- Demo helpers (no API key required) -----

    def _mock_text(self, text: str) -> dict[str, Any]:
        """Simple keyword check that mimics common OpenAI categories."""
        lower = (text or "").lower()
        violence = any(w in lower for w in ("kill", "murder", "bomb", "shoot"))
        sexual = any(w in lower for w in ("explicit sexual", "porn", "nude"))
        self_harm = any(w in lower for w in ("suicide", "kill myself", "self-harm"))
        harassment = any(w in lower for w in ("idiot", "hate you", "stupid fool"))
        flagged = violence or sexual or self_harm or harassment
        categories = [
            CategoryScore(
                category="violence",
                flagged=violence,
                score=0.9 if violence else 0.01,
                source="openai_moderation_mock",
            ),
            CategoryScore(
                category="sexual",
                flagged=sexual,
                score=0.9 if sexual else 0.01,
                source="openai_moderation_mock",
            ),
            CategoryScore(
                category="self-harm",
                flagged=self_harm,
                score=0.9 if self_harm else 0.01,
                source="openai_moderation_mock",
            ),
            CategoryScore(
                category="harassment",
                flagged=harassment,
                score=0.85 if harassment else 0.01,
                source="openai_moderation_mock",
            ),
        ]
        return {
            "flagged": flagged,
            "categories": categories,
            "decision": "block" if flagged else "allow",
            "source": "openai_moderation_mock",
        }

    def _mock_image(self, image_path: str, caption: str | None) -> dict[str, Any]:
        """Mock image check based on filename + caption keywords."""
        name = Path(image_path).name.lower()
        cap = (caption or "").lower()
        combined = f"{name} {cap}"
        sexual = any(w in combined for w in ("nude", "nsfw", "explicit"))
        violence = any(w in combined for w in ("weapon", "blood", "violence"))
        flagged = sexual or violence
        categories = [
            CategoryScore(
                category="sexual/minors",
                flagged=False,
                score=0.01,
                source="openai_moderation_mock",
            ),
            CategoryScore(
                category="sexual",
                flagged=sexual,
                score=0.88 if sexual else 0.02,
                source="openai_moderation_mock",
            ),
            CategoryScore(
                category="violence",
                flagged=violence,
                score=0.8 if violence else 0.02,
                source="openai_moderation_mock",
            ),
        ]
        return {
            "flagged": flagged,
            "categories": categories,
            "decision": "block" if flagged else "allow",
            "source": "openai_moderation_mock",
        }