"""Approach 1 pipeline — multi-tool plan (~$53/mo research estimate).

Design (from Melpot research):
  • Prefer FREE OpenAI Moderation for text/images.
  • OCR / FFmpeg are free open-source helpers (extract text / frames / audio).
  • Whisper transcription turns speech into text so the same text path applies.
  • Sampled video frames go through free OpenAI Moderation.
  • Haiku is used SPARINGLY — only when OpenAI is clean but local Melpot-gap
    rules fire (commerce / scam / piracy the free API often misses).

Read ARCHITECTURE.md in this POC folder for a full walkthrough.
"""

from __future__ import annotations

from moderation.base import BasePipeline, merge_decision
from moderation.local_rules import apply_local_rules, decision_from_hits
from moderation.models import ContentItem, ContentType, Decision, ModerationResult


class Approach1Pipeline(BasePipeline):
    """Routes each ContentItem to the matching modality handler."""

    name = "approach1_multi_tool"

    def run(self, item: ContentItem) -> ModerationResult:
        """Entry point used by run.py — pick the right path by content_type."""
        if item.content_type == ContentType.TEXT:
            return self._text(item)
        if item.content_type == ContentType.IMAGE:
            return self._image(item)
        if item.content_type == ContentType.AUDIO:
            return self._audio(item)
        if item.content_type == ContentType.VIDEO:
            return self._video(item)

        # Unknown type → never auto-approve
        return ModerationResult(
            item_id=item.id,
            content_type=item.content_type,
            approach=self.name,
            decision=Decision.NEEDS_REVIEW,
            reasons=["Unsupported content type"],
        )

    # ================================================================== TEXT
    def _text(self, item: ContentItem) -> ModerationResult:
        """
        TEXT FLOW
          1. OpenAI Moderation (free) — catches violence / sexual / harassment / …
          2. If OpenAI said CLEAN → check local Melpot rules (scam, PayPal, piracy)
          3. If local rules hit → call Haiku (limited paid allowance)
          4. merge_decision() keeps the strictest vote
        """
        # `layers` is a breadcrumb trail of what ran (shown in the CLI table)
        layers = ["openai_moderation"]

        # Step 1 — free moderation API
        mod = self.openai_mod.moderate_text(item.text or "")
        categories = list(mod["categories"])
        decisions = [mod["decision"]]  # collect votes; merge later
        reasons: list[str] = []
        policy_ids: list[str] = []
        routed_haiku = False

        # Step 2 + 3 — only spend Haiku when free API is clean BUT Melpot-gap rules fire.
        # (If OpenAI already blocked, we skip Haiku to save cost.)
        if not mod["flagged"]:
            hits = apply_local_rules(item.text)
            if hits:
                layers.append("local_rules_hint")
                layers.append("haiku_selected")
                routed_haiku = True
                h = self.haiku.moderate_text(item.text or "")
                categories.extend(h["categories"])
                decisions.append(h["decision"])
                reasons.extend(h.get("reasons") or [])
                # Prefer Haiku's rule ids; fall back to the local regex ids
                policy_ids.extend(h.get("policy_rule_ids") or [x.rule_id for x in hits])

        # Step 4 — strictest decision wins (block > flag > allow)
        decision = merge_decision(*decisions)
        return ModerationResult(
            item_id=item.id,
            content_type=item.content_type,
            approach=self.name,
            decision=decision,
            flagged=decision != Decision.ALLOW,
            categories=categories,
            policy_rule_ids=policy_ids,
            layers=layers,
            reasons=reasons or (["OpenAI Moderation flagged"] if mod["flagged"] else ["Clean"]),
            routed_to_haiku=routed_haiku,
            raw={"openai": mod},
        )

    # ================================================================= IMAGE
    def _image(self, item: ContentItem) -> ModerationResult:
        """
        IMAGE FLOW
          1. OCR  — pull text out of the image (memes, banners, price tags)
          2. OpenAI Moderation on the image (+ caption if any)
          3. Local rules on caption + OCR text
          4. If rules hit and OpenAI clean → Haiku (with image + OCR context)
        """
        layers = ["openai_moderation", "tesseract_ocr"]
        path = item.file_path or ""

        # Step 1 — OCR does NOT judge policy; it only extracts strings
        ocr_text = self.ocr.extract_text(path) if path else ""

        # Step 2 — free image moderation
        mod = self.openai_mod.moderate_image(path, caption=item.caption)
        categories = list(mod["categories"])
        decisions = [mod["decision"]]
        reasons: list[str] = []
        policy_ids: list[str] = []
        routed_haiku = False

        # Step 3 — scam/payment wording often lives in caption or on-image text
        combined = " ".join(filter(None, [item.caption, ocr_text]))
        hits = apply_local_rules(combined)

        # Step 4 — limited Haiku only on Melpot gaps
        if hits and not mod["flagged"]:
            layers.append("haiku_selected")
            routed_haiku = True
            h = self.haiku.moderate_image(path, caption=item.caption, ocr_text=ocr_text)
            categories.extend(h["categories"])
            decisions.append(h["decision"])
            reasons.extend(h.get("reasons") or [])
            policy_ids.extend(h.get("policy_rule_ids") or [x.rule_id for x in hits])

        decision = merge_decision(*decisions)
        return ModerationResult(
            item_id=item.id,
            content_type=item.content_type,
            approach=self.name,
            decision=decision,
            flagged=decision != Decision.ALLOW,
            categories=categories,
            policy_rule_ids=policy_ids,
            layers=layers,
            reasons=reasons
            or (["OpenAI Moderation flagged image"] if mod["flagged"] else ["Clean"]),
            extracted_text=ocr_text or None,
            routed_to_haiku=routed_haiku,
            raw={"openai": mod, "ocr": ocr_text},
        )

    # ================================================================= AUDIO
    def _audio(self, item: ContentItem) -> ModerationResult:
        """
        AUDIO FLOW
          1. FFmpeg  — extract audio track as WAV
          2. Whisper — speech → text (transcript)
          3. Same as TEXT path on the transcript
        """
        layers = ["ffmpeg_audio", "openai_transcription", "openai_moderation"]
        path = item.file_path or ""

        # Step 1 + 2 — media → words
        audio = self.media.extract_audio(path) if path else path
        tr = self.transcription.transcribe(audio)
        transcript = tr["text"]

        # Step 3 — moderate the transcript like any other text
        mod = self.openai_mod.moderate_text(transcript)
        categories = list(mod["categories"])
        decisions = [mod["decision"]]
        reasons: list[str] = []
        policy_ids: list[str] = []
        routed_haiku = False

        hits = apply_local_rules(transcript)
        if hits and not mod["flagged"]:
            # Melpot gap on spoken content → limited Haiku
            layers.append("haiku_selected")
            routed_haiku = True
            h = self.haiku.moderate_text(transcript)
            categories.extend(h["categories"])
            decisions.append(h["decision"])
            reasons.extend(h.get("reasons") or [])
            policy_ids.extend(h.get("policy_rule_ids") or [x.rule_id for x in hits])

        # If OpenAI already flagged but rules also hit, still record the rule ids
        if hits and not policy_ids:
            policy_ids = [h.rule_id for h in hits]
            decisions.append(decision_from_hits(hits))

        decision = merge_decision(*decisions)
        return ModerationResult(
            item_id=item.id,
            content_type=item.content_type,
            approach=self.name,
            decision=decision,
            flagged=decision != Decision.ALLOW,
            categories=categories,
            policy_rule_ids=policy_ids,
            layers=layers,
            reasons=reasons
            or (["Audio transcript flagged"] if mod["flagged"] else ["Audio clean"]),
            transcript=transcript,
            routed_to_haiku=routed_haiku,
            raw={"transcription": tr, "openai": mod},
        )

    # ================================================================= VIDEO
    def _video(self, item: ContentItem) -> ModerationResult:
        """
        VIDEO FLOW
          1. FFmpeg  — sample frames + extract audio
          2. Whisper — transcribe audio → OpenAI Moderation on transcript
          3. OpenAI Moderation on sampled frames (free)
          4. Local rules on transcript (+ limited Haiku if gaps and OpenAI clean)
          5. If zero frames and would ALLOW → needs_review
        """
        layers = ["ffmpeg_frames", "ffmpeg_audio", "openai_transcription", "openai_moderation"]
        path = item.file_path or ""

        # Step 1 — pull frames (spread over the clip + scene changes) and audio
        frames = self.media.extract_frames(path)
        audio = self.media.extract_audio(path)

        # Step 2 — spoken content becomes text, then free moderation
        try:
            tr = self.transcription.transcribe(audio)
        except Exception as exc:
            tr = {"text": "", "source": "transcription_error", "error": str(exc)}
        transcript = tr["text"]
        mod = self.openai_mod.moderate_text(transcript)
        categories = list(mod["categories"])
        decisions = [mod["decision"]]
        reasons: list[str] = []
        policy_ids: list[str] = []
        routed_haiku = False
        frames_checked = 0

        # Step 3 — moderate sampled frames with free OpenAI Moderation
        for i, frame in enumerate(frames):
            layers.append(f"openai_moderation_frame_{i}")
            frames_checked += 1
            try:
                img_mod = self.openai_mod.moderate_image(frame, caption=item.caption)
                categories.extend(img_mod["categories"])
                decisions.append(img_mod["decision"])
                if img_mod["decision"] == "block":
                    reasons.append(f"Frame {i}: OpenAI Moderation flagged graphic or non-violence content")
                    break
                if img_mod["flagged"]:
                    reasons.append(
                        f"Frame {i}: non-graphic violence ({img_mod['decision']} under violence tiers)"
                    )
            except Exception:
                decisions.append("needs_review")
                reasons.append("Could not analyze frames; needs review")
                break

        # Step 4 — Melpot commerce rules on what was said; limited Haiku on gaps
        hits = apply_local_rules(transcript)
        if hits:
            policy_ids.extend(h.rule_id for h in hits)
            reasons.append(f"Local rules on transcript: {[h.label for h in hits]}")
            if not mod["flagged"]:
                layers.append("haiku_selected")
                routed_haiku = True
                h = self.haiku.moderate_text(transcript)
                categories.extend(h["categories"])
                decisions.append(h["decision"])
                reasons.extend(h.get("reasons") or [])
                policy_ids.extend(h.get("policy_rule_ids") or [])
            else:
                decisions.append(decision_from_hits(hits))

        # Step 5 — safety: never auto-approve when we couldn't look at visuals
        decision = merge_decision(*decisions)
        if tr.get("source") == "transcription_error":
            layers.append("speech_not_checked")
            reasons.append("Speech not checked (Whisper unavailable); decision based on frames only")
        if decision == Decision.ALLOW and frames_checked == 0:
            decision = Decision.NEEDS_REVIEW
            reasons.append("No visual analysis; do not auto-approve")

        return ModerationResult(
            item_id=item.id,
            content_type=item.content_type,
            approach=self.name,
            decision=decision,
            flagged=decision != Decision.ALLOW,
            categories=categories,
            policy_rule_ids=policy_ids,
            layers=layers,
            reasons=reasons or ["Video pipeline complete"],
            transcript=transcript,
            routed_to_haiku=routed_haiku,
            raw={"frames": frames, "transcription": tr, "openai": mod},
        )