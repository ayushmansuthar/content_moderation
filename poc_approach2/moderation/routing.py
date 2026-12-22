"""Deterministic percentage routing for Haiku sampling.

Approach 2 research shares:
  • ~10% of text  → haiku_text_route_pct
  • ~20% of images → haiku_image_route_pct

Same item id always gets the same True/False so demos are reproducible.
Items that already hit local rules are sent to Haiku regardless of this %.
"""

from __future__ import annotations

import hashlib


def route_percent(item_id: str, percent: float) -> bool:
    """
    Return True if `item_id` is in the sampling share.

    Used for:
      • ~10% of text  → Haiku
      • ~20% of images → Haiku

    Same id always gets the same answer (hash buckets, not random()).
    """
    if percent <= 0:
        return False
    if percent >= 1:
        return True
    digest = hashlib.sha256(item_id.encode("utf-8")).hexdigest()
    bucket = int(digest[:8], 16) % 10000  # 0 … 9999
    return bucket < int(percent * 10000)