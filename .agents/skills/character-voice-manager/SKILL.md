---
name: character-voice-manager
description: Maintain reusable language-specific character voice profiles and consent-verified emotion references for Viet­namese and English animation dialogue.
---

# Character voice manager

Use `animation-studio/configs/voice-registry.json` as the source of truth. Each pair `(characterId, language)` has a fixed provider, preset or checkpoint, dialect, pace, personality, and pronunciation dictionary. Continue existing character identities across episodes and try stock choices on the same dialogue before recasting.

Use Kokoro for English. Cast a suitable VieNeu preset for Vietnamese unless an authorized local reference profile is available. Each reference entry needs the audio path, a verified consent ledger path, and its transcript where the provider requires one. The ledger's speaker ID must match the profile. Fill each emotion reference only when such a recording exists. Set `loraCheckpoint` to a genuine merged model and use its enrolled voice ID.

Run `produce.py --registry FILE --variant improved` with the target episode and review its exported voice registry and take manifest. Listen for character drift over turns. Speaker cosine is a diagnostic.
