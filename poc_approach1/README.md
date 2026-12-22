# POC Approach 1 — Multi-tool plan

Standalone POC for the **first** Melpot research approach (multi-tool / lowest cost). Video frames use free OpenAI Moderation.

## Understand the code (read in this order)

1. **[ARCHITECTURE.md](ARCHITECTURE.md)** — flow diagrams, file map, demo vs live  
2. **`run.py`** — CLI entry  
3. **`moderation/pipeline.py`** — text / image / audio / video logic  
4. **`moderation/providers/`** — one file per external tool  
5. **`moderation/local_rules.py`** — Melpot commerce/scam regex gaps  

## What it does

| Step | Tool | Role |
|------|------|------|
| 1 | OpenAI Moderation (free) | Primary screen for text, images, and video frames |
| 2 | Tesseract OCR | Pull text out of images (no judgment) |
| 3 | FFmpeg | Extract video frames + audio |
| 4 | Whisper | Speech → text |
| 5 | Haiku (limited) | Only when Melpot-gap rules fire and OpenAI is clean |

## Run (demo / mock)

```powershell
cd "C:\Users\ayush\Melpot repos\POC\poc_approach1"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
python run.py
```

```powershell
python run.py --item-id txt-scam-001
```

Results: console table + `output/results.json`

## Run in Docker

From this folder, with Docker Desktop running:

```powershell
docker build -t melpot-poc-approach1 .
docker run --rm -t --env-file .env -v "${PWD}/output:/app/output" melpot-poc-approach1
```

Run on your own videos (the folder is scanned recursively):

```powershell
docker run --rm -t --env-file .env -v "${PWD}/output:/app/output" `
  -v "C:/path/to/videos:/videos:ro" melpot-poc-approach1 `
  python run.py --media-dir /videos --out output/my_run.json
```

The image includes FFmpeg and Tesseract. Keys come from `.env` at run time and are never baked into the image.

## Live mode

Set keys in `.env`, then `POC_MODE=live`:

- `OPENAI_API_KEY` — moderation + transcription  
- `ANTHROPIC_API_KEY` — selected custom checks  
- Optional: `TESSERACT_CMD`, `FFMPEG_PATH`