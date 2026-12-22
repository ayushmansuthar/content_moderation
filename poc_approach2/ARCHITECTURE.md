# Approach 2 — How the code works

Research goal: **hybrid plan**. Screen cheaply first, then send only a **share** of content to Claude Haiku for Melpot policy-aware judgment.

---

## Big picture

```
samples/sample_items.json
         │
         ▼
      run.py                  ← CLI entry: load items, run pipeline, print table
         │
         ▼
  pipeline.py                 ← Layer 1 (free + local rules) → Layer 2 (Haiku routing)
         │
         ├── providers/       ← OpenAI, Haiku, OCR, FFmpeg, Whisper
         ├── local_rules.py   ← first-class Melpot policy layer (not just a hint)
         ├── routing.py       ← ~10% text / ~20% images → Haiku
         ├── models.py        ← ContentItem in, ModerationResult out
         └── config.py        ← .env / routing percentages
```

**Mental model:**

1. **Layer 1** — OpenAI Moderation + local Melpot rules (always for text/image).  
2. **Layer 2** — Haiku when local rules fire **or** item is in the routing sample (~10% text, ~20% images).  
3. **Video** — every video gets FFmpeg frames; selected frames go to Haiku.  
4. **Audio** — transcribe, then reuse the hybrid text path.

---

## File map

| File | Role |
|------|------|
| `run.py` | CLI. Loads JSON → `Approach2Pipeline.run()` → table + `output/results.json` |
| `moderation/pipeline.py` | **Core logic.** Hybrid routing lives here |
| `moderation/base.py` | Wires providers; `merge_decision()` |
| `moderation/models.py` | Input / output schemas |
| `moderation/config.py` | `haiku_text_route_pct=0.10`, `haiku_image_route_pct=0.20` |
| `moderation/local_rules.py` | Melpot commerce / scam / piracy rules |
| `moderation/routing.py` | Deterministic % sampling by `item.id` |
| `moderation/providers/*` | External tools (mockable) |
| `samples/` | Demo items + OCR / transcript sidecars |

---

## Decisions

Same as Approach 1: `allow` < `flag` < `escalate`/`needs_review` < `block`.  
`merge_decision()` keeps the strictest layer outcome.

---

## Flow by content type

### Text (hybrid)
1. OpenAI Moderation  
2. Local rules (always)  
3. If rules hit **OR** id in ~10% → Haiku  
4. Merge  

### Image (hybrid)
1. OCR  
2. OpenAI Moderation  
3. Local rules on caption + OCR  
4. If rules hit **OR** OpenAI flagged **OR** id in ~20% → Haiku (with caption/OCR context)  

### Audio
1. FFmpeg → Whisper transcript  
2. Call `_text()` on the transcript (full hybrid)  

### Video
1. FFmpeg frames + audio  
2. Hybrid-moderate the transcript  
3. Send each sampled frame to Haiku  
4. If no frames → `needs_review` (never auto-approve)  

---

## Approach 1 vs Approach 2

| | Approach 1 | Approach 2 (this folder) |
|--|------------|---------------------------|
| Local rules | Hint to trigger limited Haiku | Always-on Layer 1 |
| Haiku | Only on policy gaps (small allowance) | ~10% text, ~20% images + gaps |
| Video visuals | OpenAI Moderation on sampled frames | Frames → Haiku for all videos |

---

## Demo vs live

| `POC_MODE` | Behaviour |
|------------|-----------|
| `demo` | Mocks; no API spend |
| `live` | Real OpenAI + Anthropic when keys are set |

---

## How to read a result

- **`layers`** — e.g. `openai_moderation`, `local_rules`, `haiku_routed`, `frame_analysis_0`  
- **`routed_to_haiku`** — Layer 2 ran  
- **`policy_rule_ids`** — Melpot rule ids like `MP-COM-001`  
- **`reasons`** — human-readable why  
- **`raw.local_hits`** — which regex matched  

---

## Cost intent

| Piece | Role |
|-------|------|
| Text (incl. selective Haiku) | Main text spend |
| Images (incl. ~20% Haiku) | Selective image spend |
| Video frames → Haiku | Frame sampling (cheaper than per-minute video APIs) |
| Audio transcription | Whisper |