# Speaking in Anime Spanish edit

This macOS workflow edits the supplied source picture, reads the original subtitle positions with Apple Vision, and assembles a local Kokoro Spanish dub. The shot and dialogue files are timed to the 35,015-frame, 60 fps source.

Use the project's Kokoro environment and weights in `.cache/kokoro`. The picture runtime needs NumPy, OpenCV, Pillow, and SciPy. The commands below also use FFmpeg, FFprobe, the Xcode command-line tools, and a local Demucs environment.

Run from the repository root with your local copy of the original MP4.

```sh
anime_source="$HOME/Downloads/What IF Your Bro Started Speaking in Anime-.mp4"
anime_dir=animation-studio/speaking-in-anime
anime_work=output/speaking-in-anime-es/work
anime_python=.cache/animation-vi/bin/python
anime_voice_python=.venv/bin/python
anime_demucs_python=.cache/twenties-audio/bin/python

mkdir -p "$anime_work"
swiftc -O "$anime_dir/ocr.swift" -o "$anime_work/ocr"
ffmpeg -nostdin -v error -i "$anime_source" -an \
  -vf 'fps=3,crop=1280:98:0:558,scale=960:73' -f rawvideo -pix_fmt rgb0 -threads 1 - |
  "$anime_work/ocr" > "$anime_work/original-caption-boxes.tsv"

ffmpeg -nostdin -v error -i "$anime_source" -vn -c:a pcm_s16le "$anime_work/source.wav"
"$anime_demucs_python" -m demucs --two-stems vocals --shifts 0 -j 1 --device cpu \
  -o "$anime_work/stems" "$anime_work/source.wav"
"$anime_voice_python" "$anime_dir/anime_voice.py"
"$anime_python" "$anime_dir/anime_voice.py" mix
"$anime_python" "$anime_dir/render_anime.py" picture --source "$anime_source"
"$anime_python" "$anime_dir/render_anime.py" mux
```

The export and matching SRT are in `output/speaking-in-anime-es/`. To produce the 1440p delivery from the reviewed master, pass the master path to `bash animation-studio/speaking-in-anime/upscale.sh`. The 1440p version uses Lanczos scaling and copies the audio and subtitle tracks.
