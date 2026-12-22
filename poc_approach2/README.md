# POC Approach 2 — Hybrid plan

Standalone POC for the **second** Melpot research approach (~$80/mo estimate).

## Understand the code (read in this order)

1. **[ARCHITECTURE.md](ARCHITECTURE.md)** — Layer 1 vs Layer 2, file map, vs Approach 1  
2. **`run.py`** — CLI entry  
3. **`moderation/pipeline.py`** — hybrid routing (~10% text / ~20% images → Haiku)  
4. **`moderation/local_rules.py`** — always-on Melpot policy layer  
5. **`moderation/providers/`** — OpenAI, Haiku, OCR, FFmpeg, Whisper  

## What it does

| Layer | What runs |
|-------|-----------|
| **1** | OpenAI Moderation (free) + local Melpot rules |
| **2** | Claude Haiku on ~10% text, ~20% images (and whenever rules fire) |
| **Video** | All videos → FFmpeg frames → Haiku on selected frames |
| **Audio** | Whisper transcript → same hybrid text path |

## Run (demo / mock)

```powershell
cd "C:\Users\ayush\Melpot repos\POC\poc_approach2"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
python run.py
```

```powershell
python run.py --item-id txt-payment-001
```

Results: console table + `output/results.json`

## Run in Docker

From this folder, with Docker Desktop running:

```powershell
docker build -t melpot-poc-approach2 .
docker run --rm -t --env-file .env -v "${PWD}/output:/app/output" melpot-poc-approach2
```

Run on your own videos (the folder is scanned recursively):

```powershell
docker run --rm -t --env-file .env -v "${PWD}/output:/app/output" `
  -v "C:/path/to/videos:/videos:ro" melpot-poc-approach2 `
  python run.py --media-dir /videos --out output/my_run.json
```

The image includes FFmpeg and Tesseract. Keys come from `.env` at run time and are never baked into the image.

## Live mode

Set keys in `.env`, then `POC_MODE=live`:

- `OPENAI_API_KEY` — moderation + transcription  
- `ANTHROPIC_API_KEY` — Haiku routing  
- Optional: `TESSERACT_CMD`, `FFMPEG_PATH`