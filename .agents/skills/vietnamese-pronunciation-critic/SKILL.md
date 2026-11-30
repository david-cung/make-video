---
name: vietnamese-pronunciation-critic
description: Measure Vietnamese TTS accuracy and organize blind listening across regional pronunciation, conversational expressiveness, and character consistency.
---

# Vietnamese pronunciation critic

Run `benchmark.py` with the Sherpa-ONNX Whisper environment in `docs/voice-training-guide.md`. Use identical evaluation prompts across conditions. The benchmark matches the case sets for aggregate WER/CER and saves normalized expected text, ASR hypotheses, durations, signal flags and available speaker cosine scores.

Use `output/voice-listening/listener-form.csv` and the numbered WAV clips for listening. Give listeners the form and WAVs, and retain the reviewer key until scoring. Rate pronunciation, naturalness, emotional fit and perceived speaker consistency. Pay special attention to Southern colloquial words, tones, numbers, signs of literal tag speech, and the comic pause. Use accent and artifact notes to guide profile dictionary edits. Record a blocked condition with a reason and empty metrics when an authorized reference, weight or runtime is unavailable.
