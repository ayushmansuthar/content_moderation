# MELPOT
## AI-Powered Content Moderation
### Research & Implementation Options

**Research overview | December 2026**

**Purpose:** summarise available third-party tools, possible moderation approaches, indicative costs, advantages, limitations and implementation effort for Melpot. This document focuses on integrating existing services and software into the backend. It does not propose building, training or fine-tuning an AI model.

---

## 1. Scope and working assumptions

The research considers moderation for public text, comments, images, audio and uploaded video. Livestream moderation and direct-message moderation are not included in the initial scope.

Cost estimates use the following illustrative monthly workload:

- 1,000,000 text items
- 100,000 images
- 11,000 minutes of audio
- 1,000 minutes of video

The estimates are preliminary modelling figures, not a vendor quote or a confirmed production budget. They depend on actual content sizes, token usage, routing percentages, caching, cloud region, storage, data transfer and the architecture already available in Melpot.

---

## 2. Tools being evaluated

### 2.1 OpenAI Moderation API

**Indicative cost:** Free to use for moderation requests.

**Potential advantages**

- Ready-to-use API for text and image moderation.
- Covers common categories such as harassment, violence, sexual content and self-harm.
- Straightforward backend API integration.

**Limitations / considerations**

- Uses predefined categories and may not cover every Melpot-specific rule, including scams, pricing/payment manipulation, piracy and restricted commerce.
- Custom policy interpretation and rule-ID mapping may need an additional layer.
- It should not be treated as a complete replacement for Melpot's policy checks.

### 2.2 Claude Haiku API

**Indicative cost:** Research estimate: standard token-based pricing; the cost depends on input/output tokens, model version, prompt size and image processing. The scenario estimates later in this document use the research's assumed usage.

**Potential advantages**

- Can evaluate content against instructions supplied in a moderation prompt.
- Can return structured JSON when requested, including a policy category or rule identifier.
- Can consider text with associated context, and can analyse image content.
- Can be integrated as a hosted API; no model training or AI infrastructure is required from Melpot.

**Limitations / considerations**

- Every request consumes tokens and incurs usage charges.
- Prompt design, response validation and testing are required.
- Latency and rate limits need to be handled by the backend.
- Model output is not a calibrated probability; decision thresholds and escalation rules must be tested.
- The model may make mistakes and must not be treated as infallible.

### 2.3 Tesseract OCR

**Indicative cost:** Free and open-source software; compute and hosting are additional.

**Potential advantages**

- Can extract text from images locally.
- Supports Arabic and English language data.
- No per-image API fee.

**Limitations / considerations**

- Accuracy can fall with stylised fonts, low resolution, complex backgrounds and meme-style text.
- OCR extracts text but does not interpret policy meaning.
- Requires testing on representative Arabic, English and Arabizi examples.

### 2.4 FFmpeg

**Indicative cost:** Free and open-source software; CPU, storage and processing costs are additional.

**Potential advantages**

- Can extract video frames and audio tracks.
- Allows frame sampling and scene-based extraction.
- Can run as part of backend media-processing workers.

**Limitations / considerations**

- Does not classify or moderate content by itself.
- Sampling can miss short-lived visual events.
- Requires resource limits, queueing and error handling for large or malformed media.

### 2.5 OpenAI speech transcription

**Indicative cost:** Research estimate used in the cost model: approximately $0.003 per minute; confirm the current model and rate before budgeting.

**Potential advantages**

- Converts speech into text for downstream moderation.
- Can be integrated through a hosted API.
- Allows the same text-policy checks to be applied to transcribed speech.

**Limitations / considerations**

- Transcription mistakes can affect moderation outcomes.
- Audio moderation becomes a multi-step workflow: extract audio, transcribe, then moderate text.
- Non-speech sounds and visual context are not captured by transcription alone.

---

## 3. Moderation approaches and cost estimates

All four scenarios below use the same illustrative monthly workload stated in Section 1.

| Approach | Monthly USD | SAR (3.75/USD) |
| --- | --- | --- |
| First approach | ~$43 | ~161 |
| Second approach: free moderation + local rules; Haiku on ~10% of text and ~20% of images; all video via frames; same transcription | ~$80 | ~300 |
| Haiku on everything, Batch mode | ~$235 | ~880 |
| Haiku on everything, real-time | ~$435 | ~1,630 |

### 3.1 First approach: multi-tool plan

The estimate is approximately **$43/month (SAR 161)**. The cost model includes approximately $33 for transcription and a $10 allowance for selected custom moderation checks. Video visuals rely on free moderation and open-source processing (for example FFmpeg frame extraction plus free image moderation) rather than a paid visual-analysis service. The plan uses free moderation and other processing tools for the remaining steps.

**Potential advantages**

- Lowest estimated monthly API/service cost among the listed scenarios.
- Uses free/open-source tools and managed services for specific tasks.
- Can reuse existing infrastructure if the required components and capacity are already available.

**Limitations / considerations**

- The standard moderation categories may not cover the full Melpot policy, particularly commerce-related rules.
- The small allowance for custom LLM checks may cover only a limited share of the assumed content volume.
- Text and image context may need additional handling to meet policy requirements.
- Frame-based video checks need coverage testing; brief harmful scenes can be missed.
- The estimate assumes infrastructure such as queues, cache, database, storage and admin tooling is available and has sufficient capacity.

### 3.2 Second approach: hybrid plan

The estimate is approximately **$80/month (SAR 300)**. The first layer uses the free moderation API and local rules. Haiku is routed approximately 10% of text and 20% of images. All video is processed through FFmpeg frame extraction, with selected frames sent for analysis. Audio uses the same transcription approach as the first approach.

Indicative cost breakdown from the research model:

- Text: approximately $35.
- Images: approximately $10.
- Video frames: less than $1.
- Audio transcription: approximately $33.

**Potential advantages**

- Uses free moderation and local rules as the first screening layer.
- Uses Haiku for a selected share of content that needs policy-aware analysis.
- Can assess images with captions or associated text for additional context.
- Avoids sending every text and image item to the paid model.
- Frame sampling can reduce dependence on per-minute video moderation, subject to coverage testing.

**Limitations / considerations**

- The 10% and 20% routing shares are assumptions, not measured production rates.
- The paid portion could cost roughly five times more if expected caching does not work as assumed.
- Routing, caching, escalation and failure handling add backend complexity.
- Frame sampling may miss brief harmful scenes; coverage needs testing and uncertain/unprocessable videos should not be auto-approved.

### 3.3 Haiku on everything – Batch

Estimated at approximately **$235/month (SAR 880)**. The research estimate assumes all relevant text and images are sent to Haiku, with batch processing used where asynchronous decisions are acceptable. Video still requires frame extraction and audio still requires transcription.

**Potential advantages**

- A consistent custom policy prompt can be applied to a larger share of content.
- Structured responses can include Melpot policy categories and rule identifiers.
- Batch processing can reduce model token charges where the provider's batch discount applies.

**Limitations / considerations**

- Higher estimated cost than the first two scenarios.
- Batch processing is asynchronous and may not suit content that needs an immediate decision.
- High request volume still requires queue management, response validation, retries and monitoring.
- A model API does not remove the need for policy testing, manual review and safe failure handling.

### 3.4 Haiku on everything – Real-time

Estimated at approximately **$435/month (SAR 1,630)**. This scenario sends content for immediate Haiku analysis rather than relying on batch processing.

**Potential advantages**

- Supports moderation decisions closer to content submission time.
- Can apply the same policy prompt and structured response format across supported content types.

**Limitations / considerations**

- Highest estimated API cost among the scenarios.
- Real-time operation needs careful handling of latency, concurrency, rate limits, timeouts and retries.
- Temporary provider/API failures must not result in unmoderated content being automatically approved.
