#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
voice_python="${ANIMATION_VI_PYTHON:-.cache/animation-vi/bin/python}"
export HF_HOME="${HF_HOME:-$PWD/.cache/huggingface-vieneu}"
export HF_HUB_OFFLINE=1
export PYTHONPATH="${VOICE_ASR_PYTHONPATH:-$PWD/.cache/asr}${PYTHONPATH:+:$PYTHONPATH}"
if [[ -z "${VOICE_WHISPER_DIR:-}" && -f .cache/voice/models/sherpa-onnx-whisper-small/small-tokens.txt ]]; then
  export VOICE_WHISPER_DIR="$PWD/.cache/voice/models/sherpa-onnx-whisper-small"
fi
"$voice_python" -u animation-studio/episode-001/prepare.py
"$voice_python" animation-studio/episode-001/foley.py
node animation-studio/episode-001/render.mjs "$@"
if (( $# == 0 )); then
  "$voice_python" animation-studio/episode-001/verify.py
fi
