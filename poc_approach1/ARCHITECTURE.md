# Approach 1 — How the code works

Research goal: **lowest-cost multi-tool plan**. Prefer free/open-source and managed APIs; use paid custom LLM only for Melpot-specific gaps. Video frames use free OpenAI Moderation.

---

## Big picture

```
samples/sample_items.json
         │
         ▼
      run.py                  ← CLI entry: load items, run pipeline, print table
         │
         ▼
  pipeline.py                 ← one path per content type (text / image / audio / video)
         │
         ├── providers/       ← OpenAI, Haiku, OCR, FFmpeg, Whisper
         ├── local_rules.py   ← Melpot commerce/scam regex hints (triggers limited Haiku)
         ├── models.py        ← ContentItem in, ModerationResult out
         └── config.py        ← .env / demo vs live
```

**Mental model:** free OpenAI Moderation does most work (including sampled video frames). Local rules only *detect* Melpot policy gaps. If a gap appears and OpenAI did not already block, we spend a **small Haiku allowance**.

---

## File map

| File | Role |
|------|------|
| `run.py` | CLI. Loads JSON samples → `Approach1Pipeline.run()` → console table + `output/results.json` |
| `moderation/pipeline.py` | **Core logic.** `_text`, `_image`, `_audio`, `_video` |
| `moderation/base.py` | Wires providers once; `merge_decision()` picks the strictest outcome |
| `moderation/models.py` | Data shapes: input item + result |
| `moderation/config.py` | `POC_MODE`, API keys, frame sampling |
| `moderation/local_rules.py` | Regex rules for scams, off-app payments, piracy, etc. |
| `moderation/providers/*` | One file per external tool (mockable in demo mode) |
| `samples/` | Demo content; media can use `.txt` / `.transcript.txt` sidecars |

---

## Decisions (what the pipeline returns)

| Decision | Meaning |
|----------|---------|
| `allow` | No signal to block |
| `flag` | Suspicious; review or soft action |
| `block` | Clear violation |
| `escalate` / `needs_review` | Uncertain or parse failure — **do not auto-approve** |

`merge_decision()` always keeps the **strictest** vote when several layers run.

---

## Flow by content type

### Text
1. OpenAI Moderation  
2. If **not** flagged → run local rules  
3. If local rules hit → **Haiku** (limited custom check)  
4. Merge decisions  

### Image
1. Tesseract OCR (extract text; does not judge policy)  
2. OpenAI Moderation (image ± caption)  
3. Local rules on caption + OCR; if hit and OpenAI clean → Haiku  

### Audio
1. FFmpeg extract audio  
2. Whisper / transcription → text  
3. Same as text path on the transcript  

### Video
1. FFmpeg: frames + audio  
2. Transcribe audio → OpenAI Moderation on transcript  
3. OpenAI Moderation on sampled frames  
4. Local rules on transcript (+ limited Haiku on gaps)  

---

## Demo vs live

| `POC_MODE` | Behaviour |
|------------|-----------|
| `demo` (default) | No real API calls. Mocks use keywords / filenames / sidecars |
| `live` | Calls OpenAI / Anthropic when keys are set |

---

## How to read a result

- **`layers`** — which steps ran (e.g. `openai_moderation`, `openai_moderation_frame_0`)  
- **`routed_to_haiku`** — paid custom check used  
- **`reasons` / `policy_rule_ids`** — why it was blocked/flagged  
- **`raw`** — provider payloads for debugging  

---

## Cost intent

| Piece | Role |
|-------|------|
| OpenAI Moderation (text, images, frames) | Free |
| OCR / FFmpeg | Free software (compute only) |
| Whisper transcription | Paid (main audio cost) |
| Limited custom Haiku checks | Small allowance |