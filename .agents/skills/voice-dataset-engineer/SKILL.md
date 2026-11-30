---
name: voice-dataset-engineer
description: Prepare consent-verified Vietnamese voice datasets with Silero VAD, Whisper drafts, quality review, and recording-session-separated splits.
---

# Voice dataset engineer

Use the ledger and correction schemas in `docs/voice-training-guide.md`. Map each source recording to a SHA-256 authorization record and recording-session ID. Keep a separate explicitly approved speaker anchor. Choose the target rate with `--target vieneu` (48 kHz) or `--target f5` (24 kHz).

Run `dataset.py CHARACTER --target MODEL --sources SOURCES.json`. Review every proposed segment. Correct Whisper text, label the actual emotion, verify the speaker, and check clipping, noise, and edits that might change the performance. Supply the review map with `--corrections CORRECTIONS.json`. Retain unaltered masters and edit sources with excessively long or split speech segments before retrying.

Inspect `data/voices/CHARACTER/metadata/MODEL-dataset.json`. The gate requires each split, approved reviews, current audio hashes, and no shared source, session, or transcript across splits. Recheck suspicious acoustically similar segments before training.
