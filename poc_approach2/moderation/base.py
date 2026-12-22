"""Shared pipeline helpers for Approach 2.

BasePipeline — constructs providers once (OpenAI, Haiku, OCR, FFmpeg,
               transcription).

merge_decision — keep the strictest Layer 1 / Layer 2 vote.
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
    Combine votes from Layer 1 + Layer 2.

    Example:
      merge_decision("allow", "block")  →  Decision.BLOCK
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
    """Creates provider clients once; Approach2Pipeline adds the hybrid logic."""

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()

        self.openai_mod = OpenAIModerationProvider(self.settings)  # Layer 1 free screen
        self.haiku = HaikuModerationProvider(self.settings)        # Layer 2 selective
        self.ocr = OCRProvider(self.settings)                      # image → text
        self.media = MediaProvider(self.settings)                  # FFmpeg frames/audio
        self.transcription = TranscriptionProvider(self.settings)  # speech → text

    def run(self, item) -> ModerationResult:  # pragma: no cover - interface
        raise NotImplementedError