"""Environment / tunables for Approach 2.

Key knobs (research assumptions — not measured production rates):
  haiku_text_route_pct   ~10% of text also sent to Haiku
  haiku_image_route_pct  ~20% of images also sent to Haiku
  POC_MODE=demo|live     demo = mocks; live = real OpenAI + Anthropic
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    # demo = mocks; live = real OpenAI + Anthropic
    mode: str
    openai_api_key: str | None       # Layer 1 moderation + Whisper
    anthropic_api_key: str | None    # Layer 2 Haiku
    tesseract_cmd: str | None
    ffmpeg_path: str | None
    # Research sampling shares (not measured production rates)
    haiku_text_route_pct: float = 0.10   # ~10% of text → Haiku
    haiku_image_route_pct: float = 0.20  # ~20% of images → Haiku
    # FFmpeg: frames spread evenly over the clip, one per N seconds of length
    # clamped to [min, max], plus up to max_scene_frames at scene changes
    video_frame_interval_sec: float = 10.0
    min_video_frames: int = 5
    max_frames_to_analyze: int = 20
    max_scene_frames: int = 5
    scene_change_threshold: float = 0.3
    video_skip_start_sec: float = 1.0    # openings are often black frames / title cards
    frame_max_edge: int = 1024           # px; smaller frames cut upload time and Haiku cost

    @property
    def is_demo(self) -> bool:
        return self.mode.lower() != "live"


def get_settings() -> Settings:
    return Settings(
        mode=os.getenv("POC_MODE", "demo"),
        openai_api_key=os.getenv("OPENAI_API_KEY") or None,
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY") or None,
        tesseract_cmd=os.getenv("TESSERACT_CMD") or None,
        ffmpeg_path=os.getenv("FFMPEG_PATH") or None,
    )