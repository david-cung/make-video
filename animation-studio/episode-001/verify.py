"""Verify the rendered film against its script, picture timeline and production audio."""
import argparse
import hashlib
from io import BytesIO
from pathlib import Path
import re
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "voice"))
from audio import ROOT, ffmpeg, read_json, samples, write_json

EPISODE = ROOT / "episodes/episode-001"
OUT = ROOT / "output/episode-001"


def load_plan(metadata):
    source = (EPISODE / "script.md").read_bytes()
    if source != (EPISODE / "script.txt").read_bytes():
        raise ValueError("Preserved script differs from supplied script.")
    expected = re.findall(r"^- (.+)$", source.decode(), re.M)
    plans = {name: read_json(metadata / (name + ".json")) for name in
             ("storyboard", "dialogue-timeline", "shot-list", "animation-timeline", "audio-cue-sheet")}
    for name, plan in plans.items():
        if plan["sourceSha256"] != hashlib.sha256(source).hexdigest() or len(plan["scenes"]) != 18:
            raise ValueError(f"{name} does not match all source scenes.")
    dialogue = plans["dialogue-timeline"]
    recorded = [turn["sourceLine"][2:] for scene in dialogue["scenes"] for turn in scene["turns"]]
    if recorded != expected:
        raise ValueError("Structured dialogue does not match the supplied words.")
    for scene in dialogue["scenes"]:
        for turn in scene["turns"]:
            for actor in turn["actors"]:
                heard = [line["text"] for line in scene["lines"]
                         if line["actor"] == actor and line["turn"] == turn["id"]]
                if " ".join(heard) != turn["spoken"]:
                    raise ValueError(f"Missing dialogue in {turn['id']} for {actor}")
        for line in scene["lines"]:
            span = line["end"] - line["start"]
            if not all(0 <= c["start"] < c["end"] <= span for c in line["mouth"]):
                raise ValueError(f"Out-of-bounds mouth timing for {line['id']}.")
    return plans, len(expected)


def stamp(frame, fps):
    time = frame / fps
    return f"{int(time // 60):02}:{time % 60:06.3f}"


def still(video, seconds):
    result = ffmpeg("-ss", f"{seconds:.6f}", "-i", video, "-vf", "scale=360:202", "-frames:v", "1",
                    "-c:v", "mjpeg", "-f", "image2pipe", "-", capture_output=True)
    return Image.open(BytesIO(result.stdout)).convert("RGB")


def picture_samples(video, scenes, fps, destination):
    destination.mkdir(parents=True, exist_ok=True)
    cards = []
    frame_count = 0
    for scene in scenes:
        count = len(scene["shots"])
        sheet = Image.new("RGB", (360 * 3, 231 * ((count + 2) // 3)), "#263347")
        for idx, shot in enumerate(scene["shots"]):
            at = scene["startFrame"] + (shot["start"] + shot["end"] - 1) // 2
            image = still(video, at / fps)
            frame_count += 1
            x, y = idx % 3 * 360, idx // 3 * 231
            sheet.paste(image, (x, y))
            t = f"{scene['id']}  {stamp(at, fps)}  {shot['camera']}  {shot['action']}"
            ImageDraw.Draw(sheet).text((x + 8, y + 209), t, fill="#ffeecc")
            if idx == min(1, count - 1):
                cards.append((scene["id"], stamp(at, fps), image.copy()))
        sheet.save(destination / (scene["id"] + ".jpg"), quality=89)
    mosaic = Image.new("RGB", (360 * 3, 231 * 6), "#263347")
    for i, (scene, time, image) in enumerate(cards):
        x, y = i % 3 * 360, i // 3 * 231
        mosaic.paste(image, (x, y))
        ImageDraw.Draw(mosaic).text((x + 8, y + 209), f"{scene}  {time}", fill="#ffeecc")
    mosaic.save(destination / "all-18-scenes.jpg", quality=90)
    return frame_count


def sync_check(audio, timeline):
    rate = 16000
    fps = timeline["fps"]
    tolerance = rate // 10
    matches = []
    for scene in timeline["scenes"]:
        for line in scene["lines"]:
            raw = samples(ROOT / line["audio"], rate)
            length = min(rate // 2, len(raw) - 2)
            offsets = range(0, len(raw) - length, rate // 10)
            at = max(offsets, key=lambda offset: float(np.mean(raw[offset:offset + length]**2)))
            reference = raw[at:at + length].astype(np.float64)
            needle = reference - reference.mean()
            target = round((scene["startFrame"]+line["start"])*rate/fps) + at
            start = max(0, target-tolerance)
            search = audio[start:target+tolerance+length].astype(np.float64)
            count = len(search)-length+1
            nfft = 1 << (len(search)+length-1).bit_length()
            corr = np.fft.irfft(np.fft.rfft(search,nfft)*np.fft.rfft(needle[::-1],nfft),nfft)[length-1:length-1+count]
            sums = np.r_[0., search.cumsum()]
            powers = np.r_[0., (search*search).cumsum()]
            energy = powers[length:]-powers[:-length]-(sums[length:]-sums[:-length])**2/length
            scores = corr/(np.linalg.norm(needle)*np.sqrt(np.maximum(energy,1e-9)))
            i = int(np.argmax(scores))
            ms = (start+i-target)*1000/rate
            matches.append({"id": line["id"], "time": stamp(scene["startFrame"]+line["start"],fps),
                            "offsetMs": round(ms, 3), "correlation": round(float(scores[i]), 3),
                            "flag": bool(abs(ms) > 1000 / fps or scores[i] < .52)})
    return matches


def metrics(video, timeline):
    fps, scenes = timeline["fps"], timeline["scenes"]
    reduced = ffmpeg("-i", video, "-an", "-vf", "fps=3,scale=80:44,format=gray", "-c:v", "rawvideo",
                     "-threads:v", "1", "-f", "rawvideo", "-", capture_output=True).stdout
    luminance = np.frombuffer(reduced, dtype=np.uint8).reshape(-1, 44, 80)
    near_black = np.where((luminance > 19).mean(axis=(1, 2)) < .025)[0]
    audio = samples(video, 16_000)
    stats = []
    for scene in scenes:
        start = scene["startFrame"] / fps
        end = (scene["startFrame"] + scene["frames"]) / fps
        pcm = audio[round(start * 16_000):round(end * 16_000)]
        peak = round(float(20 * np.log10(max(1e-9, np.max(np.abs(pcm))))), 2)
        windows = []
        for line in sorted(scene["lines"], key=lambda x: x["start"]):
            if windows and line["start"] <= windows[-1][1]:
                windows[-1][1] = max(windows[-1][1], line["end"])
            else:
                windows.append([line["start"], line["end"]])
        gaps = [(0,windows[0][0]), *[(a[1],b[0]) for a,b in zip(windows,windows[1:])],
                (windows[-1][1],scene["frames"])]
        gaps.sort(key=lambda g: g[1]-g[0], reverse=True)
        shots = []
        for shot in scene["shots"]:
            begin = start + (shot["start"] + 3) / fps
            finish = start + (shot["end"] - 3) / fps
            start_i, end_i = int(np.ceil(begin * 3)), int(np.floor(finish * 3))
            x = luminance[start_i:end_i].astype(np.float32)
            change = round(float(np.abs(np.diff(x, axis=0)).mean()), 2) if len(x) >= 2 else None
            shots.append({"id": shot["id"], "meanDifference": change, "sampleHz": 3,
                          "start": stamp(scene["startFrame"]+shot["start"],fps)})
        stats.append({"id": scene["id"], "start": start, "end": end, "decodedMonoPeakDbfs": peak,
                      "talkSeconds": round(sum(b - a for a,b in windows) / fps, 2),
                      "longestGap": {"seconds": round((gaps[0][1] - gaps[0][0])/fps, 2),
                                     "start": stamp(scene["startFrame"]+gaps[0][0],fps),
                                     "end": stamp(scene["startFrame"]+gaps[0][1],fps)},
                      "pictures": shots})
    return {"decodedPictureSamplesHz": 3, "nearBlackSeconds": [float(x / 3) for x in near_black], "scenes": stats,
            "audioSyncFromAac": sync_check(audio,timeline)}


def spot_check_speech(video, timeline):
    from evaluation import Evaluator, edits, words

    evaluator = Evaluator()
    audio = samples(video, 16_000)
    fps = timeline["fps"]
    checks = []
    for scene in timeline["scenes"]:
        first = scene["lines"][0]
        last = scene["lines"][-1]
        # Compare decoded audio at dialogue entries across the whole episode.
        for line in (first,) if first["id"] == last["id"] else (first, last):
            if any(alternative["actor"] != line["actor"] and
                   max(alternative["start"], line["start"]) < min(alternative["end"], line["end"])
                   for alternative in scene["lines"]):
                continue
            a = scene["startFrame"] + line["start"]
            b = scene["startFrame"] + line["end"]
            clip = audio[round(a * 16000 / fps):round(b * 16000 / fps)]
            recognized = evaluator.transcribe(clip)
            expected = words(line["text"], "southern")
            observed = words(recognized, "southern")
            chars = "".join(expected)
            checks.append({"id": line["id"], "start": stamp(a, fps), "text": line["text"],
                           "transcript": recognized, "wer": round(edits(expected, observed) / max(1, len(expected)), 4),
                           "cer": round(edits(chars, "".join(observed)) / max(1, len(chars)), 4)})
    return {"model": evaluator.name, "scope": "ASR from the encoded AAC, overlapping lines excluded",
            "speechClips": checks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", type=Path, default=OUT / "final/episode-001.mp4")
    parser.add_argument("--metadata", type=Path, default=EPISODE)
    parser.add_argument("--reports", type=Path, default=OUT / "reports")
    parser.add_argument("--transcribe", action="store_true")
    args = parser.parse_args()
    plans, turns = load_plan(args.metadata)
    timeline = plans["animation-timeline"]
    stats = metrics(args.video,timeline)
    stats["representativeFrames"] = picture_samples(args.video, timeline["scenes"], timeline["fps"], args.reports / "decoded")
    if args.transcribe:
        stats["speechSpotCheck"] = spot_check_speech(args.video,timeline)
    stats["verifiedScriptTurns"] = turns
    write_json(args.reports / "qa-metrics.json", stats)
    print(f"Verified {turns} source dialogue turns and extracted {stats['representativeFrames']} representative frames from rendered media.")


if __name__ == "__main__":
    main()
