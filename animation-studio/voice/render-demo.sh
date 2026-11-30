#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
voice_python="${ANIMATION_VI_PYTHON:-.cache/animation-vi/bin/python}"
export HF_HOME="${HF_HOME:-$PWD/.cache/huggingface-vieneu}"
export HF_HUB_OFFLINE=1
export PYTHONPATH="${VOICE_ASR_PYTHONPATH:-$PWD/.cache/asr}${PYTHONPATH:+:$PYTHONPATH}"
work=output/voice-demo
if [[ "${1:-}" != "--prepared" ]]; then
  "$voice_python" animation-studio/voice/produce.py --evaluate "$@"
fi
for variant in baseline improved; do
  npm run animation:create -- --episode "$work/locked-episode.json" \
    --voice-plan "$work/$variant-voices.json" --artifact-dir "$work/$variant" \
    --output "output/vietnamese-dialogue-$variant.mp4"
done
"$voice_python" animation-studio/voice/verify_demo.py "$work"
