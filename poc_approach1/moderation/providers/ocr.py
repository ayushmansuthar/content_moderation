"""Provider: Tesseract OCR.

Extracts text from images (eng+ara when installed). Does NOT decide policy —
downstream OpenAI / local rules / Haiku interpret the extracted string.

Demo mode: reads a sidecar `<image_stem>.txt` if present.
"""

from __future__ import annotations

from pathlib import Path

from moderation.config import Settings


class OCRProvider:
    """Tesseract wrapper — text extraction only."""

    def __init__(self, settings: Settings):
        self.settings = settings
        # Allow overriding the tesseract.exe path on Windows via .env
        if settings.tesseract_cmd:
            try:
                import pytesseract

                pytesseract.pytesseract.tesseract_cmd = settings.tesseract_cmd
            except Exception:
                pass

    def extract_text(self, image_path: str) -> str:
        """Return text found in the image (or a demo stand-in)."""
        if self.settings.is_demo:
            # Prefer a hand-written sidecar so demos can show scam OCR text
            # e.g. product_listing.jpg → product_listing.txt
            sidecar = Path(image_path).with_suffix(".txt")
            if sidecar.exists():
                return sidecar.read_text(encoding="utf-8").strip()
            # Otherwise invent something from the filename
            name = Path(image_path).stem.replace("_", " ").replace("-", " ")
            return f"[demo OCR] {name}"

        try:
            import pytesseract
            from PIL import Image

            img = Image.open(image_path)
            # Prefer English + Arabic language packs when installed
            try:
                return pytesseract.image_to_string(img, lang="eng+ara").strip()
            except Exception:
                return pytesseract.image_to_string(img, lang="eng").strip()
        except Exception as exc:
            # Don't crash the whole pipeline if OCR is broken
            return f"[ocr unavailable: {exc}]"