---
name: vietnamese-dialogue-director
description: Write and stage regional Vietnamese dialogue for an original animation episode. Use when shaping comic exchanges, interruptions, reaction holds, or sentence-level delivery before synthesis.
---

# Vietnamese dialogue director

Use the episode schema in `animation-studio/src/contracts.mjs`. Keep each turn in a separate dialogue beat and write the spoken register into the original line. Preserve forms such as “tui”, “hông”, and “nghen” in the subtitle and spoken text when they fit the character. A profile's dialect governs number expansion and casting. Treat vocabulary as part of the written performance.

Follow `animation-studio/configs/vietnamese-performance.json`. Key directions by beat ID and give each character an intention, emotion, transition, reaction, pace, and optional emphasis phrase. A pause marker must match the normalized line and precede further speech. For a cut-off, use a trailing ellipsis and set `interrupts` to the following dialogue ID. Give the reply a short lead and hold on the face after the payoff.

Validate the episode with `npm run animation:create -- --episode FILE --validate`. Hand off the episode and directions to `expressive-voice-acting`. Judge the interruption from the measured WAV ends and the reply onset in the compiled timeline.
