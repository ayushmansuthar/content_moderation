"""Shared data shapes for this POC.

Think of the pipeline as:

    ContentItem  →  Approach2Pipeline.run()  →  ModerationResult

Everything the CLI prints or writes to JSON comes from ModerationResult.
"""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class ContentType(str, Enum):
    """Supported modalities (livestream / DMs are out of research scope)."""

    TEXT = "text"
    IMAGE = "image"
    AUDIO = "audio"
    VIDEO = "video"


class Decision(str, Enum):
    """Final moderation action after merging Layer 1 + Layer 2."""

    ALLOW = "allow"
    FLAG = "flag"
    BLOCK = "block"
    ESCALATE = "escalate"
    NEEDS_REVIEW = "needs_review"  # incomplete analysis — do not auto-approve


class ContentItem(BaseModel):
    """One piece of user content to moderate.

    Attributes:
        id: Stable id (used for Haiku % routing: ~10% text, ~20% images).
        content_type: text | image | audio | video.
        text: Body for text items.
        file_path: Path to image/audio/video file.
        caption: Optional text attached to an image/video.
        metadata: Free-form extras.
    """

    id: str
    content_type: ContentType
    text: str | None = None
    file_path: str | None = None
    caption: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class CategoryScore(BaseModel):
    """A single category label from a provider (OpenAI, Haiku, …)."""

    category: str
    flagged: bool = False
    score: float | None = None
    source: str = ""


class ModerationResult(BaseModel):
    """Pipeline output for one ContentItem.

    Attributes:
        layers: Steps that ran, e.g. openai_moderation → local_rules → haiku_routed.
        routed_to_haiku: True when Layer 2 (Haiku) ran for this item.
        policy_rule_ids: Melpot ids such as MP-COM-001 from local rules / Haiku.
    """

    item_id: str
    content_type: ContentType
    approach: str
    decision: Decision
    flagged: bool = False
    categories: list[CategoryScore] = Field(default_factory=list)
    policy_rule_ids: list[str] = Field(default_factory=list)
    layers: list[str] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)
    extracted_text: str | None = None
    transcript: str | None = None
    routed_to_haiku: bool = False
    raw: dict[str, Any] = Field(default_factory=dict)