"""External-service adapters for Approach 2.

Each module returns a simple dict; the pipeline merges Layer 1 + Layer 2 votes.
"""

from moderation.providers.openai_moderation import OpenAIModerationProvider
from moderation.providers.haiku import HaikuModerationProvider
from moderation.providers.ocr import OCRProvider
from moderation.providers.media import MediaProvider
from moderation.providers.transcription import TranscriptionProvider

__all__ = [
    "OpenAIModerationProvider",
    "HaikuModerationProvider",
    "OCRProvider",
    "MediaProvider",
    "TranscriptionProvider",
]