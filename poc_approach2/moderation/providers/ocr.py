"""Provider: Tesseract OCR — extract text; does not judge policy.

Demo mode uses a sidecar `<image_stem>.txt` when the image binary is missing.
"""

from __future__ import annotations

from pathlib import Path

from moderation.config import Settings


class OCRProvider:
    """Tesseract wrapper — text extraction only."""

    def __init__(self, settings: Settings):
        self.settings = settings
        if settings.tesseract_cmd:
            try:
                import pytesseract

                pytesseract.pytesseract.tesseract_cmd = settings.tesseract_cmd
            except Exception:
                pass

    def extract_text(self, image_path: str) -> str:
        """Return OCR text (or demo sidecar / filename stand-in)."""
        if self.settings.is_demo:
            # product_listing.jpg → look for product_listing.txt
            sidecar = Path(image_path).with_suffix(".txt")
            if sidecar.exists():
                return sidecar.read_text(encoding="utf-8").strip()
            name = Path(image_path).stem.replace("_", " ").replace("-", " ")
            return f"[demo OCR] {name}"

        try:
            import pytesseract
            from PIL import Image

            img = Image.open(image_path)
            try:
                return pytesseract.image_to_string(img, lang="eng+ara").strip()
            except Exception:
                return pytesseract.image_to_string(img, lang="eng").strip()
        except Exception as exc:
            return f"[ocr unavailable: {exc}]"