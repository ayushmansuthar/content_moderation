"""Environment / tunables for Approach 1.

Load order: process env → optional .env file (via python-dotenv).

Key knobs:
  POC_MODE=demo|live     demo = mocks (no API spend); live = real providers
  video_frame_*          FFmpeg sampling density
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# POC root (folder that contains run.py) — used to resolve relative sample paths
ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    # demo = mocks (no API spend); live = call real OpenAI / Anthropic
    mode: str
    openai_api_key: str | None       # Moderation API + Whisper
    anthropic_api_key: str | None    # limited Haiku custom checks
    tesseract_cmd: str | None        # optional Windows path to tesseract.exe
    ffmpeg_path: str | None          # optional path to ffmpeg.exe
    # FFmpeg: frames spread evenly over the clip, one per N seconds of length
    # clamped to [min, max], plus up to max_scene_frames at scene changes
    video_frame_interval_sec: float = 10.0
    min_video_frames: int = 5
    max_frames_to_analyze: int = 20
    max_scene_frames: int = 5
    scene_change_threshold: float = 0.3
    video_skip_start_sec: float = 1.0    # openings are often black frames / title cards
    frame_max_edge: int = 1024           # px; smaller frames cut upload time and Haiku cost
    # Violence tiers: on-screen fighting is allowed unless gory or extreme
    violence_graphic_block: float = 0.3  # violence/graphic score at or above → block
    violence_flag: float = 0.9           # violence score at or above (non-graphic) → flag

    @property
    def is_demo(self) -> bool:
        """True unless POC_MODE is explicitly 'live'."""
        return self.mode.lower() != "live"


def get_settings() -> Settings:
    """Build Settings from environment variables."""
    return Settings(
        mode=os.getenv("POC_MODE", "demo"),
        openai_api_key=os.getenv("OPENAI_API_KEY") or None,
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY") or None,
        tesseract_cmd=os.getenv("TESSERACT_CMD") or None,
        ffmpeg_path=os.getenv("FFMPEG_PATH") or None,
    )