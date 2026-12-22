"""External-service adapters for Approach 1.

Each module talks to one tool and returns a simple dict the pipeline merges.
All providers support demo/mock mode via Settings.is_demo.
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