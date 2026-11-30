# Animated storytelling studio

The new npm entrypoint targets short original story-driven animation. Existing documentary and sitcom commands still use their respective Remotion entrypoints.

## Produce an episode

```sh
npm run animated-storytelling -- intake fiction 'A building with a bad attitude' --category gaming-adventure --output .cache/storytelling/brief.json
npm run animated-storytelling -- validate animation-studio/storytelling/pilot.json
npm run animated-storytelling -- narration
npm run animated-storytelling -- assets
npm run animated-storytelling -- mix
npm run animated-storytelling -- benchmarks
npm run animated-storytelling -- review
npm run animated-storytelling -- verify
npm run animated-storytelling -- final --approval PATH
```

Intake packages a topic, script, gameplay video, event log, research, personal story, footage or fictional scenario into a Codex writers' room brief. Codex authors the alternatives, critique and selected project. The standalone CLI consumes that project. Pass `--project PATH` to narration and `--output DIR` to narration, assets, mix, benchmarks, review, verify and final to keep distinct projects or revisions separate. Narration defaults to English when preparing a brief. A Vietnamese project needs an explicitly configured `providerConfig` and the local voice environment configured with `STORYTELLING_VOICE_PYTHON`. The language and provider can never switch silently.

The final command expects a JSON record identifying the human listening reviewer, `approved: true` and `narrationSha256` of the reviewed `narration/narration.wav`. Existing successful masters have a separate version directory. Use the audio-only WAV and preview MP4s for listening review.

The pilot project is the schema example. Each beat names its act, purpose, evidence, stakes, local asset IDs, narrator emotion, effect positions and edit. For real stories evidence points to records and media, and any reconstruction is disclosed. `footage PATH --rights RIGHTS --events EVENTS.json` probes media, finds visual cut candidates and indexes supplied semantic events. Event rows carry an ID or label and `seconds`. Reference a licensed local clip through `sourceFootage` with `path`, `start`, `rights`, `provenance`, `layout` and optional `crop` and `rate`. The editor supports a full frame or a picture-in-picture insert. Crops use source-pixel geometry. KeepAudio is opt-in.

Changes to a beat, selected WAV or source asset invalidate the shot cache. Changes to the reusable drawing and staging functions invalidate dependent frames. Build a new version in a separate output directory and compare the decoded repaired beat to the prior one. Escalate after three unsuccessful repairs to the same beat.

### Current coverage

Ten categories and eight source types share the intake and beat contracts. The renderer contains eighteen visual format labels, reusable staging for the generic formats and custom prop/action choreography for this pilot. The latter requires authored scene logic for a new complicated event. The motion system supports holds, purpose-built poses, source inserts, scene cuts and sound cues. It doesn't implement an arbitrary editorial graph or automatic J/L cross-scene audio edits. The existing completed edit shapes are hard, match, reaction and insert cuts. Word bounds are estimates inside individually measured sentences. The English illustrated mouth uses WAV-based Rhubarb cues. The Vietnamese alternate produces timed speech and captions, with animated mouth alignment still pending.

The Python pipeline expects FFmpeg/FFprobe, Python 3.11+, Pillow, NumPy and SciPy. It uses the cached Kokoro ONNX weights and existing Rhubarb 1.14.0 macOS binaries. Set `STORYTELLING_PYTHON` and `STORYTELLING_VOICE_PYTHON` if these environments live at other paths. Picture geometry is composed on a 1280×720 source canvas on twos and exported as 1920×1080 H.264 at 24 fps. Eight 48 kHz audio stems are separated by role. Authored beats without dialogue or gameplay have silent corresponding buses.

### Skill consolidation

- `animated-storytelling-showrunner` covers the showrunner, narrative story engine and script doctor.
- `narrator-performance-director` covers voice direction and storytelling audio.
- `visual-storytelling-director` covers character art, pose library, visual direction, reenactment, comedy, action and emotional staging.
- `gameplay-story-editor` covers source footage and intelligent edit decisions.
- `creative-quality-reviewer` covers decoded production gates and targeted repairs.

Use `import-layer SOURCE TARGET --identity NAME --rights RIGHTS` to clean up and checksum a local transparent pose, prop or background. An optional same-size grayscale mask supplies alpha, and `--graph` and `--condition` pin an external generation graph and visual reference by digest. Review identity against the model sheet. Add the resulting metadata to a beat's `layers` with `depth`, `x`, `y`, `height` and optional travel coordinates. The clip renderer validates and composites it. A beat's optional `challenge` config provides a local roster, timestamped gauge changes, inventory, milestones and victory counters. These values must come from the source or the clearly labeled fictional scenario.

`prepare --project PATH --output DIR` runs validation, narration, assets, mixing and the four benchmarks in sequence. It stops at the benchmark handoff, where the actual videos are reviewed before `review`.

### Awkward Fan Encounters local demo

The demo scripts take a licensed local source. They reconstruct the supplied frames with FFmpeg xBR, preserve the original frame timing, and copy the AAC track. The source footage, render and generated comparisons stay local.

Run from the repo root with FFmpeg, FFprobe and Python 3.11 or newer. Set `source` to the local MP4 path.

```sh
source='/path/to/Awkward Fan Encounters.mp4'
demo='output/awkward-fan-encounters-demo'
mkdir -p "$demo"
sh animation-studio/awkward-fan-encounters/render.sh "$source" "$demo/demo.mp4" "$demo/render.progress"
python3 animation-studio/awkward-fan-encounters/verify.py "$source" "$demo/demo.mp4" "$demo/frame-ssim.log" "$demo/verification.json"
```

With Pillow installed, run `python3 animation-studio/awkward-fan-encounters/compare.py "$source" "$demo/demo.mp4" "$demo/frame-comparison.jpg" 5.5 77 216 339 486` to compare decoded frames.
