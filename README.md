# Melpot Content Moderation POCs

Two **separate** Python POCs from the Melpot research doc (Dec 2026).

| Folder | Approach | Docs to start with |
|--------|----------|--------------------|
| [`poc_approach1/`](poc_approach1/) | Multi-tool (free moderation + OCR + FFmpeg + Whisper + limited Haiku) | [ARCHITECTURE.md](poc_approach1/ARCHITECTURE.md) |
| [`poc_approach2/`](poc_approach2/) | Hybrid (free moderation + local rules + selective Haiku) | [ARCHITECTURE.md](poc_approach2/ARCHITECTURE.md) |

Each POC has its own `run.py`, providers, samples, and README.  
They do **not** share a combined runner.

## Run in Docker

Docker Desktop must be running. From this repo root:

```powershell
docker compose run --rm approach1
docker compose run --rm approach2
```

Each container includes Python, FFmpeg, and Tesseract (English + Arabic).  
API keys and `POC_MODE` are read from `poc_approach1/.env` and `poc_approach2/.env`.  
Results are written to each POC's `output/results.json`.

Single sample:

```powershell
docker compose run --rm approach1 python run.py --item-id txt-scam-001
```

### Suggested reading path (per POC)

1. `ARCHITECTURE.md` — how data flows  
2. `README.md` — how to run  
3. `run.py` → `moderation/pipeline.py` → `providers/`