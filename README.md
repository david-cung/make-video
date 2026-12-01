# Cinema

Build English documentary videos from a topic or a storyboard. Codex CLI can create a storyboard from a topic using ChatGPT sign-in. Kokoro 82M generates narration locally on CPU. Remotion renders the film, and FFprobe and FFmpeg check the MP4.

## Set up on macOS

Use Node.js 22.12 or later, Python 3.11 or 3.12, and FFmpeg with FFprobe (`brew install ffmpeg`). The first setup downloads dependencies, the Kokoro model and voice weights, and Remotion's headless browser. After setup, a local storyboard can be narrated and rendered offline without a Codex login or TTS service.

```bash
npm ci
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements-tts.txt

mkdir -p .cache/kokoro
curl -fL https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/kokoro-v1.0.onnx \
  -o .cache/kokoro/kokoro-v1.0.onnx
curl -fL https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/voices-v1.0.bin \
  -o .cache/kokoro/voices-v1.0.bin
```

See the [Kokoro 82M model card](https://huggingface.co/hexgrad/Kokoro-82M) and [Kokoro ONNX release](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.1) for model details and licensing.

## Render

```bash
# 20-second English Titanic sample with the default British voice
./scripts/create-video.sh --storyboard storyboards/titanic-sample.json \
  --duration 20 --require-voice --output output/titanic-sample.mp4

# Prepare the same sample with the American voice, without rendering
./scripts/create-video.sh --storyboard storyboards/titanic-sample.json \
  --duration 20 --voice am_michael --require-voice --prepare-only

# Generate and render a storyboard for a new topic (requires Codex CLI with ChatGPT sign-in)
./scripts/create-video.sh "Why do tides happen?" --require-voice --output output/tides.mp4

# Open the sample in Remotion Studio
npm run studio
```

- `--voice bm_george` selects the British English male voice (the default). `--voice am_michael` selects the American English male voice. Set `KOKORO_VOICE` to change the default for a shell session. The command-line flag takes precedence.
- `KOKORO_PYTHON` overrides the Python executable. The project uses its `.venv` when present. `KOKORO_MODEL_DIR` overrides `.cache/kokoro` and must contain both model files.
- `--require-voice` stops if narration or timing fails. Without it, a narration failure produces a visual cut with estimated captions and any configured background music. `--silent` skips audio explicitly. Legacy Vietnamese storyboards can still be rendered with `--silent`; this Kokoro adapter narrates English.
- `--duration` accepts a whole number of seconds from 20 to 600. The storyboard must plan the same duration, and the measured narration must fit. `--prepare-only` stops after audio, script, and captions. `--previews-only` also renders selected frames.
- `--brief FILE` passes editorial notes and local asset references when generating a new storyboard. `CODEX_BIN` and `CODEX_MODEL` configure that optional step. `FFMPEG` and `FFPROBE` override media tools, and `--concurrency` sets Remotion workers.
- `--output` selects the MP4 path (default `output/documentary.mp4`). `--force` replaces an existing MP4 after its replacement passes verification.

If Chrome Headless Shell crashes on macOS, point `REMOTION_BROWSER_EXECUTABLE` to an installed Chrome binary, such as `/Applications/Google Chrome.app/Contents/MacOS/Google Chrome`.

The pipeline synthesizes sentences locally and measures each WAV with FFprobe. It uses those measurements for the English subtitle cues, then assembles and verifies one PCM WAV per scene in `public/runs/<audio-id>/`. Sentence audio is cached by model files, voice, and text. The render log prints the working directory under `output/work/<id>/`. It contains `storyboard.json`, `script.en.md`, `subtitles.en.srt`, `props.json`, preview frames, and the verification report.

## Storyboards and assets

Storyboards use [the shared schema](storyboards/storyboard.schema.json) and reference images and music relative to `public/`. Provide a credit and licence for each asset. The [Titanic sample](storyboards/titanic-sample.json) links to its historical sources and uses original illustrations. The renderer burns the same sentence cues into the picture that it exports in the SRT file.

## Full Titanic documentary

The English film uses [the Titanic storyboard](storyboards/titanic-en.json), [research and archive credits](storyboards/titanic-en.credits.md), and original Remotion reconstructions. Render its 580-second master with:

```bash
./scripts/create-video.sh --storyboard storyboards/titanic-en.json \
  --duration 580 --voice bm_george --require-voice \
  --output output/titanic-documentary-en.mp4
```

The narration, shot timing and English SRT are written together in the working directory printed by the render command.

## Prompt UI

`npm run ui` starts a local web app at <http://localhost:4318> (`--port` or `CINEMA_UI_PORT` changes the port). Type a request, choose an agent CLI found on this machine, and press **Chạy**. The UI detects Codex CLI (`codex`), Cursor CLI (`cursor-agent` or `agent`) and GitHub Copilot CLI (`copilot`) on `PATH`; `CODEX_BIN`, `CURSOR_AGENT_BIN` and `COPILOT_BIN` override the paths. Each CLI must already be signed in.

- The server writes the request to `.cache/ui-jobs/<id>/request.md` and starts the agent non-interactively in the repository root: `codex exec`, `cursor-agent -p` or `copilot -p`. The request asks the agent to follow `AGENTS.md`, save the video under `output/` and print `FINAL_VIDEO: <path>`.
- The agent log streams live. When the run ends, the UI loads the reported video, or otherwise the newest MP4 created in `output/`, into the player. Earlier runs and every video in `output/` stay available for preview and download.
- **Toàn quyền chạy lệnh** (on by default) disables the Codex sandbox and passes `--yolo` to Copilot and `--force` to Cursor so the agent can run the render pipeline unattended. Turn it off to use the Codex `workspace-write` sandbox and Copilot `--allow-all-tools`; Cursor then rejects shell commands that need approval.
- To have the agent analyze and follow reference media, drag images or videos onto the form, paste an image into the prompt, or choose **chọn tệp**. The UI accepts PNG, JPEG, WebP and GIF images up to 50 MB, and MP4, MOV, WebM, MKV, M4V and AVI videos up to 4 GB, with at most 10 files per run. Uploads are stored in `.cache/ui-uploads/<id>/`. For each video, the server uses Remotion's bundled FFprobe and FFmpeg to read its duration, resolution and audio, and to extract 6 evenly spaced keyframes. The request lists every file path. Codex receives the images and keyframes through `-i`, and Copilot receives them through `--attachment`. Cursor opens the files from their paths. The agent copies any file it uses in the render into `public/uploads/` and credits it as user-provided.
- **Tự duyệt preview** lets the agent approve its own preview and render the final film. Turn it off to stop after a short preview MP4.
- Only one run executes at a time, and **Dừng** stops the agent and its child processes. The server listens on `127.0.0.1` only and rejects requests from other hosts or origins. The full log and run metadata stay in `.cache/ui-jobs/<id>/`.

### Upload an export to YouTube

1. Enable YouTube Data API v3 in your [Google Cloud project](https://console.cloud.google.com/apis/library/youtube.googleapis.com). Set up the OAuth consent screen and create an OAuth client of type **Desktop app**. If the consent screen is in testing, add the Google account used by your channel as a test user. [Google desktop OAuth guide](https://developers.google.com/identity/protocols/oauth2/native-app)
2. Save the downloaded client JSON to `.cache/youtube/client.json` or start the UI with `YOUTUBE_OAUTH_CLIENT_FILE` set to the file path. OAuth tokens live in memory for the local browser session. Connect again after restarting the server.
3. In **Thư viện video**, open an export and choose **Đăng lên YouTube**. Connect the destination channel, enter the title and description, and select the visibility and audience. The form defaults to **Riêng tư**. It suggests a matching SRT beside the video and a matching JPEG or PNG beside the video or in its `thumbnails/` folder.
4. Select **Xem lại trước khi tải lên**, then certify the reviewed upload and select **Duyệt và tải lên**. The upload starts only after that confirmation. YouTube processes the private upload before Cinema Studio attaches a thumbnail. If you approved a different visibility or a schedule, Cinema Studio applies it after the selected attachments succeed. A failed attachment leaves the uploaded video private and provides its Studio link.

Uploading sends the selected export, metadata and optional files to YouTube under the [YouTube Terms of Service](https://www.youtube.com/t/terms) and [Google Privacy Policy](https://policies.google.com/privacy). **Ngắt kết nối** clears the local session. You can revoke access in [Google Account connections](https://myaccount.google.com/connections).

## Side Street Specials animation studio

The studio has a separate entrypoint under [animation-studio](animation-studio/docs/stack-and-reference.md). It uses reusable SVG actors, frame-based motion, local TTS and Rhubarb dialogue cues. The tabletop release gate measures the hand trajectory before any pilot render. The model-independent authored episode remains the reproducible pilot source.

Install [Rhubarb Lip Sync](https://github.com/DanielSWolf/rhubarb-lip-sync/releases/tag/v1.14.0) and put it on PATH or set `RHUBARB_BIN`. On this Mac, the release binary was tested at `.cache/animation-tools/Rhubarb-Lip-Sync-1.14.0-macOS/rhubarb`. English uses the existing Kokoro setup. Vietnamese is optional and isolated in `.cache/animation-vi`: create the venv with Python 3.11, install `vieneu==3.8.4`, and set `ANIMATION_VI_PYTHON` if using another path. The first Vietnamese run downloads public model weights. Use `HF_HUB_OFFLINE=1` after caching them. Voices, rates and pronunciation overrides are in `animation-studio/configs/cast.json`; delivery notes guide editing and do not enable model emotion controls.

```bash
npm run animation:studio
npm run animation:create -- --gates
npm run animation:create -- --pilot
npm run animation:create -- --episode animation-studio/episodes/pilot.json --validate
npm run animation:create -- --review output/animated-pilot-episode.mp4
```

To generate a new episode, start a local Ollama instance with an installed model, then run:

```bash
npm run animation:create -- --topic "A chaotic neighborhood restaurant" --duration 75 --language en
```

Use `--model` to select another installed local model. The authoring step fails on invalid model output and never calls a hosted API. Use `--validate` for script-only review, or `--prepare-only` to generate the per-line WAVs, mouth cues and mix before rendering. The generated storyboard is cached under `.cache/animation/stories`. Use `--episode FILE` to render a reviewed script. Dialogue, lip sync and per-scene H.264 pictures are reused by their content hashes. Mixing and verification run again when packaging the final MP4.

Reference observations, tool choices and deployment boundaries are in [the stack audit](animation-studio/docs/stack-and-reference.md). The [series bible](animation-studio/docs/series-bible.md) and `npm run animation:create -- --assets` define the recurring cast and reusable layer pack.
