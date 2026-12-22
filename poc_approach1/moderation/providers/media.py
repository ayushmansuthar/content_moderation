"""Provider: FFmpeg media helpers.

Does not classify content. Only extracts:
  • video frames spread over the whole clip + scene changes (for OpenAI frame moderation)
  • audio track as WAV (for Whisper transcription)

Demo mode returns synthetic paths when the media file is missing.
"""

from __future__ import annotations

import math
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from moderation.config import Settings


class MediaProvider:
    """Thin FFmpeg CLI wrapper."""

    def __init__(self, settings: Settings):
        self.settings = settings
        # Prefer explicit path from .env, else whatever is on PATH
        self.ffmpeg = settings.ffmpeg_path or shutil.which("ffmpeg") or "ffmpeg"
        if settings.ffmpeg_path:
            p = Path(settings.ffmpeg_path)
            self.ffprobe = str(p.with_name(p.name.replace("ffmpeg", "ffprobe")))
        else:
            self.ffprobe = shutil.which("ffprobe") or "ffprobe"

    def extract_frames(self, video_path: str, out_dir: str | None = None) -> list[str]:
        """
        Sample frames evenly across the whole video, plus scene-change frames.

        Returns image paths sorted by time; file names carry the timestamp
        (e.g. `frame_000012.35s.jpg`).
        In demo mode without a real file, returns fake paths like
        `video.mp4#frame_0` that later providers recognize as placeholders.
        """
        if self.settings.is_demo and not Path(video_path).exists():
            return [f"{video_path}#frame_{i}" for i in range(3)]

        # Write JPEGs into a temp folder (or caller-provided out_dir)
        work = Path(out_dir) if out_dir else Path(tempfile.mkdtemp(prefix="melpot_frames_"))
        work.mkdir(parents=True, exist_ok=True)
        try:
            times = self._even_times(self._duration(video_path))
            times += self._scene_times(video_path, times)
            frames = [self._grab_frame(video_path, t, work) for t in sorted(times)]
        except (subprocess.CalledProcessError, FileNotFoundError, ValueError) as exc:
            if self.settings.is_demo:
                return [f"{video_path}#frame_{i}" for i in range(3)]
            raise RuntimeError(f"FFmpeg frame extraction failed: {exc}") from exc
        return [f for f in frames if f]

    def _duration(self, video_path: str) -> float:
        out = subprocess.run(
            [self.ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video_path],
            check=True, capture_output=True, text=True,
        ).stdout
        return float(out.strip())

    def _even_times(self, duration: float) -> list[float]:
        """One frame per N seconds of length (clamped), centred in equal slices after the opening."""
        s = self.settings
        count = min(s.max_frames_to_analyze, max(s.min_video_frames, math.ceil(duration / s.video_frame_interval_sec)))
        start = s.video_skip_start_sec if duration > 2 * s.video_skip_start_sec else 0.0
        step = (duration - start) / count
        return [start + step * (i + 0.5) for i in range(count)]

    def _scene_times(self, video_path: str, taken: list[float]) -> list[float]:
        """Timestamps of sharp picture changes not already covered, thinned evenly to the cap."""
        s = self.settings
        if s.max_scene_frames <= 0:
            return []
        proc = subprocess.run(
            [
                self.ffmpeg, "-hide_banner", "-i", video_path, "-an",
                # Downscale first: scene scores don't need full resolution and decoding is much faster
                "-vf", f"scale=320:-2,select='gt(scene,{s.scene_change_threshold})',showinfo",
                "-f", "null", "-",
            ],
            check=True, capture_output=True, text=True,
        )
        # +0.1 s so the grab lands inside the new shot rather than on the cut
        cuts = [float(t) + 0.1 for t in re.findall(r"pts_time:([\d.]+)", proc.stderr)]
        fresh = [
            t for t in cuts
            if t >= s.video_skip_start_sec and all(abs(t - x) >= 1.0 for x in taken)
        ]
        if len(fresh) > s.max_scene_frames:
            step = len(fresh) / s.max_scene_frames
            fresh = [fresh[int(i * step)] for i in range(s.max_scene_frames)]
        return fresh

    def _grab_frame(self, video_path: str, t: float, work: Path) -> str:
        """Single JPEG at time t, shrunk so the long edge is at most frame_max_edge (never upscaled)."""
        edge = self.settings.frame_max_edge
        dest = work / f"frame_{t:09.2f}s.jpg"
        subprocess.run(
            [
                self.ffmpeg, "-y", "-ss", f"{t:.2f}", "-i", video_path, "-frames:v", "1",
                "-vf", f"scale='min({edge},iw)':'min({edge},ih)':force_original_aspect_ratio=decrease",
                "-q:v", "2", str(dest),
            ],
            check=True, capture_output=True, text=True,
        )
        return str(dest) if dest.exists() else ""

    def extract_audio(self, media_path: str, out_path: str | None = None) -> str:
        """
        Extract a mono 16 kHz WAV suitable for Whisper.

        Returns the path to the WAV file (or a demo placeholder path).
        """
        if self.settings.is_demo and not Path(media_path).exists():
            return f"{media_path}.demo.wav"

        dest = Path(out_path) if out_path else Path(tempfile.mktemp(suffix=".wav"))
        cmd = [
            self.ffmpeg,
            "-y",
            "-i",
            media_path,
            "-vn",              # drop video
            "-acodec",
            "pcm_s16le",       # uncompressed PCM
            "-ar",
            "16000",           # 16 kHz sample rate
            "-ac",
            "1",               # mono
            str(dest),
        ]
        try:
            subprocess.run(cmd, check=True, capture_output=True, text=True)
        except (subprocess.CalledProcessError, FileNotFoundError) as exc:
            if self.settings.is_demo:
                return f"{media_path}.demo.wav"
            # Silent / video-only clips have no audio stream — continue with frames
            err = ""
            if isinstance(exc, subprocess.CalledProcessError):
                err = f"{exc.stderr or ''}{exc.stdout or ''}"
            if "does not contain any stream" in err or "Output file is empty" in err:
                return ""
            raise RuntimeError(f"FFmpeg audio extraction failed: {exc}") from exc
        return str(dest)