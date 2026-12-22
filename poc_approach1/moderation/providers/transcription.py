"""Provider: OpenAI Whisper transcription.

Turns speech into text so the same text-moderation path can run on audio/video.
Demo mode reads `<stem>.transcript.txt` sidecars when audio files are missing.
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
        """
        Return {"text": "...", "source": "..."}.

        Demo path resolution:
          voice_note.wav.demo.wav  →  voice_note.transcript.txt
          listing_clip.mp4.demo.wav → listing_clip.transcript.txt
        """
        audio_exists = bool(audio_path) and Path(audio_path).exists()
        if self.settings.is_demo or not self.settings.openai_api_key:
            # Strip the demo suffix FFmpeg helper adds, then look for sidecar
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

        # Live Whisper call
        client = self._get_client()
        with open(audio_path, "rb") as f:
            resp = client.audio.transcriptions.create(model="whisper-1", file=f)
        return {"text": resp.text, "source": "openai_whisper"}