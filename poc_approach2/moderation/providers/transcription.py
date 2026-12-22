"""Provider: OpenAI Whisper — speech → text for the hybrid text path.

Demo mode uses `<stem>.transcript.txt` sidecars.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from moderation.config import Settings


class TranscriptionProvider:
    """Speech → text for downstream moderation."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self._client = None

    def _get_client(self):
        if self._client is None:
            from openai import OpenAI

            self._client = OpenAI(api_key=self.settings.openai_api_key)
        return self._client

    def transcribe(self, audio_path: str) -> dict[str, Any]:
        """Return transcript text. Demo uses sidecar files when WAV is missing."""
        audio_exists = bool(audio_path) and Path(audio_path).exists()
        if self.settings.is_demo or not self.settings.openai_api_key:
            # FFmpeg demo helper returns paths ending in .demo.wav — strip that first
            sidecar = Path(str(audio_path).replace(".demo.wav", "")).with_suffix(".transcript.txt")
            if not sidecar.exists():
                sidecar = Path(audio_path).with_suffix(".transcript.txt")
            if sidecar.exists():
                text = sidecar.read_text(encoding="utf-8").strip()
            else:
                stem = Path(str(audio_path).split("#")[0]).stem
                text = f"[demo transcript] spoken content from {stem}"
            return {"text": text, "source": "transcription_mock"}

        if not audio_exists:
            return {"text": "", "source": "no_audio"}

        client = self._get_client()
        with open(audio_path, "rb") as f:
            resp = client.audio.transcriptions.create(model="whisper-1", file=f)
        return {"text": resp.text, "source": "openai_whisper"}