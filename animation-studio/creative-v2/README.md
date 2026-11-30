# Creative V2 · Local pilot workflow

The source episode, paired scripts and screen evidence are in `output/creative-v2`. Work through concept selection, script edit, matched voice trials, role audition, radio review and a still animatic. The reviewed script and radio are the inputs for motion rendering.

Use the existing local VieNeu environment, cached checkpoints and FFmpeg. Install the optional model dependencies described in `docs/voice-training-guide.md` if building on another machine. Rhubarb is required for measured mouth cues.

```bash
export HF_HOME="$PWD/.cache/huggingface-vieneu"
export HF_HUB_OFFLINE=1
export PYTHONPATH="$PWD/.cache/asr"
export VOICE_WHISPER_DIR="$PWD/.cache/voice/models/sherpa-onnx-whisper-small"
voice_python=.cache/animation-vi/bin/python
"$voice_python" animation-studio/creative-v2/benchmark.py
"$voice_python" animation-studio/creative-v2/radio.py
node animation-studio/creative-v2/mix.mjs
node animation-studio/creative-v2/render.mjs --animatic
```

`story.json` records the revised dialogue, each actor's intention, pace, cue, reaction and transition. Update the script export when editing the story. The radio compiler stores both takes and shared frame boundaries in `pilot-plan.json`. B and C use the same base visual staging and soundtrack design. C and D use identical selected dialogue WAVs and frame positions. D changes coverage and sound cues. Review copy and audio together. Record a human listener's casting, pacing and naturalness feedback separately from objective measurements.

After authorization of the current script and radio play, use the reviewed identity from `review-bundle.json` with `node animation-studio/creative-v2/render.mjs --approved IDENTITY`. Run `--version b`, `c` or `d` to render one approved comparison arm. The renderer verifies script and radio identity before opening Chrome, validates the encoded H.264/AAC and retains existing published comparison files. The full episode is independent of this workflow.
