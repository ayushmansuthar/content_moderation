# Sample content for Approach 1

`sample_items.json` lists items the CLI feeds into the pipeline.

| Field | Used for |
|-------|----------|
| `id` | Stable id for the content item |
| `content_type` | `text` / `image` / `audio` / `video` |
| `text` | Body of text posts |
| `file_path` | Media path (relative to this POC root) |
| `caption` | Optional text on images/videos |

### Demo sidecars (no real media binaries required)

| File | Purpose |
|------|---------|
| `media/<name>.txt` | Fake OCR text for `media/<name>.jpg` |
| `media/<name>.transcript.txt` | Fake Whisper output for audio/video |

Examples in the JSON cover clean, scam, off-app payment, violence, piracy, and risky video.