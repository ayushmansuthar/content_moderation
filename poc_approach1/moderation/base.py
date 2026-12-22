"""Shared pipeline helpers for Approach 1.

BasePipeline — constructs every provider once (OpenAI, Haiku, OCR, FFmpeg,
               transcription) so modality handlers stay thin.

merge_decision — when several layers vote, keep the strictest outcome
                 (block > escalate/needs_review > flag > allow).
"""

from __future__ import annotations

from moderation.config import Settings, get_settings
from moderation.models import Decision, ModerationResult
from moderation.providers import (
    HaikuModerationProvider,
    MediaProvider,
    OCRProvider,
    OpenAIModerationProvider,
    TranscriptionProvider,
)


def merge_decision(*decisions: str | None) -> Decision:
    """
    Combine votes from OpenAI / local rules / Haiku / …

    Example:
      merge_decision("allow", "flag", "block")  →  Decision.BLOCK
    """
    order = {
        "block": 4,
        "escalate": 3,
        "needs_review": 3,
        "flag": 2,
        "allow": 1,
        None: 0,
    }
    best = max(decisions, key=lambda d: order.get(d or "allow", 0))
    try:
        return Decision(best or "allow")
    except ValueError:
        return Decision.ESCALATE


class BasePipeline:
    """
    Creates provider clients once per pipeline instance.

    Subclass (Approach1Pipeline) implements run() / _text / _image / …
    and uses self.openai_mod, self.haiku, self.ocr, etc.
    """

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()

        self.openai_mod = OpenAIModerationProvider(self.settings)  # free safety API
        self.haiku = HaikuModerationProvider(self.settings)        # limited custom LLM
        self.ocr = OCRProvider(self.settings)                      # image → text
        self.media = MediaProvider(self.settings)                  # FFmpeg frames/audio
        self.transcription = TranscriptionProvider(self.settings)  # speech → text

    def run(self, item) -> ModerationResult:  # pragma: no cover - interface
        raise NotImplementedError