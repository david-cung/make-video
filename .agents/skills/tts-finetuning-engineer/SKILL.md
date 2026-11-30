---
name: tts-finetuning-engineer
description: Prepare, resume, export and evaluate authorized Vietnamese VieNeu Turbo LoRA or Vietnamese F5 checkpoints with local upstream GPU tooling.
---

# TTS fine-tuning engineer

Start from a train-ready manifest produced by `dataset.py`. Record the official checkout revision, model provenance, vocab where applicable, run ID and small experiment budget using `docs/voice-training-guide.md`. Use `train.py prepare MANIFEST --upstream REPO --config RUN.json` to inspect the plan, and add `--execute` only for the approved local run. Check native feature counts against the reviewed export.

VieNeu Turbo training uses one character per LoRA. The adapter adds a separate validation parquet and local resume state to the verified upstream trainer. Use `train.py resume ... --checkpoint CHECKPOINT_DIRECTORY --execute` with the original dataset and run settings. Export the merge and its enrolled preset with `train.py export ... --execute`. Test the merged model with the PyTorch runtime.

F5 uses the Vietnamese fork and an existing compatible Vietnamese checkpoint with matching vocab. The native trainer resumes from its local checkpoint directory. Export the trained weights with the same vocab and recorded license. Run `train.py held-out MANIFEST --profile PROFILE.json` and inspect both the metrics and actual audio before recommending a checkpoint.
