# Sample content for Approach 2

`sample_items.json` lists items the CLI feeds into the hybrid pipeline.

| Field | Used for |
|-------|----------|
| `id` | Stable id (also drives Haiku ~10% / ~20% routing) |
| `content_type` | `text` / `image` / `audio` / `video` |
| `text` | Body of text posts |
| `file_path` | Media path (relative to this POC root) |
| `caption` | Optional text on images/videos |

### Demo sidecars

| File | Purpose |
|------|---------|
| `media/<name>.txt` | Fake OCR for images |
| `media/<name>.transcript.txt` | Fake Whisper transcript |

Watch `routed_to_haiku` in results: Layer 2 runs on rule hits or the sampling %.