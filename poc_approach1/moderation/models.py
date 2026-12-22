"""Shared data shapes for this POC.

Think of the pipeline as:

    ContentItem  →  Approach1Pipeline.run()  →  ModerationResult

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
    """Final moderation action after merging all layers."""

    ALLOW = "allow"  # safe to publish (for POC purposes)
    FLAG = "flag"  # soft action / queue for review
    BLOCK = "block"  # hard reject
    ESCALATE = "escalate"  # human / secondary system
    NEEDS_REVIEW = "needs_review"  # incomplete analysis — do not auto-approve


class ContentItem(BaseModel):
    """One piece of user content to moderate.

    Attributes:
        id: Stable id for the content item.
        content_type: text | image | audio | video.
        text: Body for text items (or unused for media).
        file_path: Path to image/audio/video file.
        caption: Optional text attached to an image/video.
        metadata: Free-form extras (unused by core pipeline).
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
    score: float | None = None  # 0–1 when the provider returns a score
    source: str = ""  # which provider produced this label


class ModerationResult(BaseModel):
    """Pipeline output for one ContentItem — what you see in the CLI / results.json.

    Attributes:
        layers: Ordered list of steps that ran (debugging / cost tracing).
        reasons: Short human explanations.
        policy_rule_ids: Melpot rule ids when local rules / Haiku map to policy.
        routed_to_haiku: True if the limited custom-LLM allowance was used.
        raw: Provider payloads for deep debugging (not needed for the table view).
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
    extracted_text: str | None = None  # OCR output for images
    transcript: str | None = None  # speech-to-text for audio/video
    routed_to_haiku: bool = False
    raw: dict[str, Any] = Field(default_factory=dict)