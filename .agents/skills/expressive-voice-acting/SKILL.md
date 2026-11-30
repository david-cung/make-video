---
name: expressive-voice-acting
description: Generate, compare, select and animate expressive Vietnamese dialogue WAVs. Use for line reads, pause and pacing adjustments, and mouth animation from finalized takes.
---

# Expressive voice acting

From the repository root run `animation-studio/voice/produce.py` using the local voice Python and environment in `docs/voice-training-guide.md`. Use `--episode FILE --directing FILE --variant improved --evaluate --work DIR`. The output contains per-line take metrics, a selected WAV manifest, and an episode with measured timing. One ordinary, three important, and five punchline takes are the defaults.

Label selection provisional until someone hears the takes. Use `--picks` with a mapping of beat IDs to reviewed 1-based take numbers. Turbo's rate and insertion of a timed pause can alter a read. Emotion is the actor's intent. Use an authorized emotion reference or Foley for cues that need separate treatment. Keep pronunciation edits on the speech side.

Render with `npm run animation:create -- --episode DIR/locked-episode.json --voice-plan DIR/improved-voices.json --artifact-dir DIR/render --output NEW.mp4`. The compiler verifies each selected WAV hash and runs Rhubarb on that WAV. Inspect the reaction timing and encoded mix. Vietnamese Rhubarb uses its generic phonetic model.
