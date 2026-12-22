"""Provider: OpenAI Moderation API (free) — Layer 1 safety screen.

Returns {flagged, categories, decision, source}.
Demo mode uses keyword heuristics when keys are missing.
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
        self._client = None  # created lazily on first live call

    def _get_client(self):
        if self._client is None:
            from openai import OpenAI

            self._client = OpenAI(api_key=self.settings.openai_api_key)
        return self._client

    def moderate_text(self, text: str) -> dict[str, Any]:
        """Moderate text. Uses mock when POC_MODE=demo or key missing."""
        if self.settings.is_demo or not self.settings.openai_api_key:
            return self._mock_text(text)

        client = self._get_client()
        resp = client.moderations.create(model="omni-moderation-latest", input=text)
        return self._parse(resp.results[0], source="openai_moderation")

    def moderate_image(self, image_path: str, caption: str | None = None) -> dict[str, Any]:
        """Moderate image (+ optional caption)."""
        if self.settings.is_demo or not self.settings.openai_api_key:
            return self._mock_image(image_path, caption)

        path = Path(image_path)
        mime, _ = mimetypes.guess_type(path.name)
        mime = mime or "image/jpeg"
        b64 = base64.b64encode(path.read_bytes()).decode("utf-8")
        data_url = f"data:{mime};base64,{b64}"

        inputs: list[dict[str, Any]] = [{"type": "image_url", "image_url": {"url": data_url}}]
        if caption:
            inputs.insert(0, {"type": "text", "text": caption})

        client = self._get_client()
        resp = client.moderations.create(model="omni-moderation-latest", input=inputs)
        return self._parse(resp.results[0], source="openai_moderation")

    def _parse(self, result: Any, source: str) -> dict[str, Any]:
        """Normalize SDK response → {flagged, categories, decision, source}."""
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
            "decision": "block" if flagged else "allow",
            "source": source,
        }

    def _mock_text(self, text: str) -> dict[str, Any]:
        """Offline stand-in for OpenAI categories (keyword based)."""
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
        """Offline stand-in using filename + caption keywords."""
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