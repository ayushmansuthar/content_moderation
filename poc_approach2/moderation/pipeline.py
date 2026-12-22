"""Approach 2 pipeline — hybrid plan (~$80/mo research estimate).

Design (from Melpot research):
  Layer 1 — ALWAYS run free OpenAI Moderation + local Melpot rules.
  Layer 2 — Claude Haiku on:
      • ~10% of text items (sampling), OR any text that hit local rules
      • ~20% of images (sampling), OR images that hit rules / were flagged
  Video   — ALL videos go through FFmpeg frame extraction; selected frames
            are sent to Haiku.
  Audio   — transcribe, then reuse the hybrid text path.

Read ARCHITECTURE.md in this POC folder for a full walkthrough.
"""

from __future__ import annotations

import math

from moderation.base import BasePipeline, merge_decision
from moderation.local_rules import apply_local_rules, decision_from_hits
from moderation.models import ContentItem, ContentType, Decision, ModerationResult
from moderation.providers.haiku import HaikuModerationProvider
from moderation.routing import route_percent

WHOLE_VIDEO_REVIEW = (
    "A single-frame check, which saw each frame alone, flagged these frames:\n{evidence}\n\n"
    "Judge the video as a whole, using every frame as context. Add two fields to your JSON:\n"
    '"verdict": one of\n'
    '  "misread"    - in context the flagged frames are incidental or misread '
    "(a transition shot, sport, a film or action scene)\n"
    '  "commercial" - a legitimate product, fashion, lingerie, swimwear or fitness ad, haul, '
    "try-on or runway video presenting the clothing in a normal commercial way\n"
    '  "suggestive" - not commercial; the clip is deliberately sexualised but not adult content\n'
    '  "adult"      - adult / erotic content made to arouse (sexualised posing throughout, '
    "intimate bed scenes, adult-site branding)\n"
    '"verdict_confidence": "high" | "medium" | "low" (high only when the whole clip makes it clear)\n'
    "Still list categories for any non-sexual issue (scam, off-platform payment, violence, ...). "
    "In the description, summarise the whole video and say why you chose the verdict."
)


class Approach2Pipeline(BasePipeline):
    """Hybrid screening: cheap Layer 1, selective Haiku Layer 2."""

    name = "approach2_hybrid"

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
        TEXT FLOW (hybrid)
          Layer 1 (always):
            a) OpenAI Moderation
            b) Local Melpot rules  ← first-class vote (not just a hint)
          Layer 2 (sometimes):
            Haiku if local rules hit  OR  item is in the ~10% sample
          Then merge all votes → final decision
        """
        layers = ["openai_moderation", "local_rules"]
        text = item.text or ""

        # ----- Layer 1a: free moderation -----
        mod = self.openai_mod.moderate_text(text)

        # ----- Layer 1b: Melpot-specific regex rules (always) -----
        hits = apply_local_rules(text)

        categories = list(mod["categories"])
        decisions = [mod["decision"]]
        reasons: list[str] = []
        policy_ids = [h.rule_id for h in hits]

        # Local rules cast their own vote (block/flag)
        if hits:
            decisions.append(decision_from_hits(hits))
            reasons.append(f"Local rules: {[h.label for h in hits]}")

        # ----- Layer 2: Haiku -----
        # Send when: (1) rules already found a Melpot gap, OR
        #            (2) this item falls in the ~10% sampling bucket
        routed = bool(hits) or route_percent(item.id, self.settings.haiku_text_route_pct)
        if routed:
            layers.append("haiku_routed")
            h = self.haiku.moderate_text(text)
            categories.extend(h["categories"])
            decisions.append(h["decision"])
            reasons.extend(h.get("reasons") or [])
            policy_ids.extend(h.get("policy_rule_ids") or [])

        if mod["flagged"] and not reasons:
            reasons.append("OpenAI Moderation flagged")

        # Strictest vote wins; dict.fromkeys keeps rule ids unique + ordered
        decision = merge_decision(*decisions)
        return ModerationResult(
            item_id=item.id,
            content_type=item.content_type,
            approach=self.name,
            decision=decision,
            flagged=decision != Decision.ALLOW,
            categories=categories,
            policy_rule_ids=list(dict.fromkeys(policy_ids)),
            layers=layers,
            reasons=reasons or ["Layer-1 clean"],
            routed_to_haiku=routed,
            raw={"openai": mod, "local_hits": [h.__dict__ for h in hits]},
        )

    # ================================================================= IMAGE
    def _image(self, item: ContentItem) -> ModerationResult:
        """
        IMAGE FLOW (hybrid)
          1. OCR extract text from image
          2. Layer 1: OpenAI Moderation + local rules on caption/OCR
          3. Layer 2: Haiku if rules hit OR OpenAI flagged OR ~20% sample
             (Haiku receives the image + caption + OCR for context)
        """
        layers = ["openai_moderation", "tesseract_ocr", "local_rules"]
        path = item.file_path or ""

        # OCR first — scam text is often baked into promo banners
        ocr_text = self.ocr.extract_text(path) if path else ""
        mod = self.openai_mod.moderate_image(path, caption=item.caption)

        # Local rules look at human caption + machine OCR together
        combined = " ".join(filter(None, [item.caption, ocr_text]))
        hits = apply_local_rules(combined)

        categories = list(mod["categories"])
        decisions = [mod["decision"]]
        reasons: list[str] = []
        policy_ids = [h.rule_id for h in hits]
        if hits:
            decisions.append(decision_from_hits(hits))
            reasons.append(f"Local rules on caption/OCR: {[h.label for h in hits]}")

        # Layer 2 routing for images (~20% sample, or any dirty Layer 1)
        routed = False
        if hits or mod["flagged"] or route_percent(item.id, self.settings.haiku_image_route_pct):
            layers.append("haiku_routed")
            routed = True
            h = self.haiku.moderate_image(path, caption=item.caption, ocr_text=ocr_text)
            categories.extend(h["categories"])
            decisions.append(h["decision"])
            reasons.extend(h.get("reasons") or [])
            policy_ids.extend(h.get("policy_rule_ids") or [])

        decision = merge_decision(*decisions)
        return ModerationResult(
            item_id=item.id,
            content_type=item.content_type,
            approach=self.name,
            decision=decision,
            flagged=decision != Decision.ALLOW,
            categories=categories,
            policy_rule_ids=list(dict.fromkeys(policy_ids)),
            layers=layers,
            reasons=reasons or ["Image layer-1 clean"],
            extracted_text=ocr_text or None,
            routed_to_haiku=routed,
            raw={"openai": mod, "ocr": ocr_text, "local_hits": [h.__dict__ for h in hits]},
        )

    # ================================================================= AUDIO
    def _audio(self, item: ContentItem) -> ModerationResult:
        """
        AUDIO FLOW
          1. FFmpeg extract WAV
          2. Whisper → transcript
          3. Reuse _text() so audio gets the SAME hybrid Layer 1 + Layer 2 logic
        """
        layers = ["ffmpeg_audio", "openai_transcription"]
        path = item.file_path or ""

        audio = self.media.extract_audio(path) if path else path
        tr = self.transcription.transcribe(audio)
        transcript = tr["text"]

        # Wrap transcript as a fake text item and run the full hybrid text path
        text_item = ContentItem(
            id=f"{item.id}:transcript",
            content_type=ContentType.TEXT,
            text=transcript,
            metadata=item.metadata,
        )
        text_result = self._text(text_item)

        # Put the original audio identity back on the result
        text_result.item_id = item.id
        text_result.content_type = ContentType.AUDIO
        text_result.approach = self.name
        text_result.transcript = transcript
        text_result.layers = layers + text_result.layers
        text_result.raw = {"transcription": tr, **text_result.raw}
        return text_result

    # ================================================================= VIDEO
    def _video(self, item: ContentItem) -> ModerationResult:
        """
        VIDEO FLOW (frames go to Haiku)
          1. FFmpeg: sample frames + extract audio
          2. Whisper transcript → hybrid _text() path
          3. Each sampled frame → Haiku (policy-aware visual check)
          4. If zero frames → needs_review (never auto-approve blind)
        """
        layers = ["ffmpeg_frames", "ffmpeg_audio", "openai_transcription"]
        path = item.file_path or ""

        # Step 1 — pull media pieces
        frames = self.media.extract_frames(path)
        audio = self.media.extract_audio(path)
        try:
            tr = self.transcription.transcribe(audio)
        except Exception as exc:
            tr = {"text": "", "source": "transcription_error", "error": str(exc)}
        transcript = tr["text"]

        # Step 2 — moderate what was said (same hybrid text logic)
        text_item = ContentItem(
            id=f"{item.id}:transcript",
            content_type=ContentType.TEXT,
            text=transcript,
        )
        text_result = self._text(text_item)

        # Start accumulating votes from the transcript result
        categories = list(text_result.categories)
        decisions = [text_result.decision.value]
        reasons = list(text_result.reasons)
        policy_ids = list(text_result.policy_rule_ids)
        layers = layers + text_result.layers
        routed = text_result.routed_to_haiku

        # Step 3 — send every frame to Haiku on its own; collect one vote per frame
        # Research idea: frame sampling is cheaper than per-minute video APIs.
        frame_votes: list[dict] = []
        for i, frame in enumerate(frames):
            layers.append(f"frame_analysis_{i}")

            if "#frame_" in frame:
                # Demo placeholder (no real .mp4 on disk) → describe frame as text
                h = self.haiku.moderate_text(
                    f"Video frame sample {i} of {path}. Caption: {item.caption or ''}. "
                    f"Nearby audio transcript: {transcript[:300]}"
                )
            else:
                # Live / real file → send the actual frame image
                h = self.haiku.moderate_image(
                    frame,
                    caption=item.caption,
                    ocr_text=transcript[:500],
                )

            if h.get("source") == "haiku_error":
                # Keep a visual vote even when Anthropic billing/API is unavailable
                img_mod = self.openai_mod.moderate_image(frame, caption=item.caption)
                fallback_reasons = ["Haiku unavailable; OpenAI Moderation used on frame"]
                if img_mod["flagged"]:
                    fallback_reasons.append("OpenAI Moderation flagged video frame")
                h = {
                    "decision": img_mod["decision"],
                    "categories": img_mod["categories"],
                    "policy_rule_ids": [],
                    "reasons": fallback_reasons,
                    "source": "openai_fallback",
                }
                layers.append(f"openai_moderation_frame_{i}")
            else:
                routed = True
            frame_votes.append(h)

        # Step 3b — single frames are judged without context, so any "flag" vote is
        # re-judged once with every frame of the video in one request. The review's
        # verdict replaces those flag votes; block / escalate frames stand as they are.
        flagged_idx = [i for i, v in enumerate(frame_votes) if v["decision"] == "flag"]
        already_blocked = any(v["decision"] == "block" for v in frame_votes)
        if flagged_idx and not already_blocked and not self.settings.is_demo:
            sexual_idx = [
                i for i, v in enumerate(frame_votes)
                if any(c.category == "sexual" and c.flagged for c in v["categories"])
            ]
            sustained = len(sexual_idx) >= max(3, math.ceil(len(frame_votes) / 2))
            review = self._whole_video_review(frames, frame_votes, flagged_idx, sustained)
            if review:
                layers.append("haiku_whole_video_review")
                if sustained:
                    layers.append("sustained_sexual_content")
                for i in flagged_idx:
                    frame_votes[i] = {
                        **frame_votes[i],
                        "decision": "allow",
                        "categories": [c.model_copy(update={"flagged": False}) for c in frame_votes[i]["categories"]],
                        "policy_rule_ids": [],
                    }
                frame_votes.append(review)

        for v in frame_votes:
            categories.extend(v["categories"])
            decisions.append(v["decision"])
            reasons.extend(v.get("reasons") or [])
            policy_ids.extend(v.get("policy_rule_ids") or [])

        # Step 4 — safety net
        if not frame_votes:
            decisions.append("needs_review")
            reasons.append("No frames extracted; do not auto-approve video")
        if tr.get("source") == "transcription_error":
            layers.append("speech_not_checked")
            reasons.append("Speech not checked (Whisper unavailable); decision based on frames only")

        decision = merge_decision(*decisions)
        return ModerationResult(
            item_id=item.id,
            content_type=item.content_type,
            approach=self.name,
            decision=decision,
            flagged=decision != Decision.ALLOW,
            categories=categories,
            policy_rule_ids=list(dict.fromkeys(policy_ids)),
            layers=layers,
            reasons=reasons or ["Video hybrid complete"],
            transcript=transcript,
            routed_to_haiku=routed,
            raw={"frames": frames, "transcription": tr, "text_result": text_result.model_dump()},
        )

    def _whole_video_review(
        self, frames: list[str], frame_votes: list[dict], flagged_idx: list[int], sustained: bool
    ) -> dict | None:
        """
        One Haiku request with every frame; returns a vote that replaces the flag votes,
        or None when the review could not run (frame votes then stand).

          adult       high → block, otherwise escalate
          commercial  high → allow, otherwise flag
          misread     high/medium → allow, otherwise flag
          suggestive  → flag
        Sustained sexual content (half or more frames) never ends below escalate
        unless the review confidently clears it as commercial or misread.
        """
        if any("#frame_" in f for f in frames):
            return None
        evidence = "\n".join(
            f"- frame {i}: "
            + "; ".join(r for r in frame_votes[i].get("reasons") or [] if not r.startswith("Seen:"))[:300]
            for i in flagged_idx
        )
        ctx = self.haiku.moderate_frame_set(frames, WHOLE_VIDEO_REVIEW.format(evidence=evidence))
        if ctx.get("source") != "haiku":
            return None

        verdict = str(ctx.get("verdict") or "suggestive").lower()
        conf = str(ctx.get("verdict_confidence") or "low").lower()
        if verdict == "adult":
            decision = "block" if conf == "high" else "escalate"
        elif verdict == "commercial":
            decision = "allow" if conf == "high" else "flag"
        elif verdict == "misread":
            decision = "allow" if conf in ("high", "medium") else "flag"
        else:
            decision = "flag"
        if sustained and decision == "flag":
            decision = "escalate"
        # Non-sexual issues the review spotted (scam, payment, ...) still count
        other = [
            HaikuModerationProvider._decide(r["category"], r["severity"], r["confidence"])
            for r in ctx.get("ratings", [])
            if r["category"] != "sexual"
        ]
        decision = merge_decision(decision, *other).value

        flagged_str = ", ".join(map(str, flagged_idx))
        return {
            "decision": decision,
            "categories": [c for c in ctx["categories"] if c.category != "sexual" or decision != "allow"],
            "policy_rule_ids": ctx["policy_rule_ids"] if decision != "allow" else [],
            "reasons": [
                f"Frames {flagged_str} flagged alone ({len(flagged_idx)} of {len(frames)}"
                f"{', sustained' if sustained else ''}); whole-video review verdict: "
                f"{verdict} ({conf} confidence) -> {decision}"
            ]
            + [f"Whole-video: {r}" for r in ctx.get("reasons") or []],
            "source": "haiku_whole_video",
        }