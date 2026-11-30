"""Verify both cuts against the shared picture plan and the actual selected WAVs."""
import argparse
import json
import os
from pathlib import Path

from audio import ROOT, digest, duration, read_json, run, write_json


def layout(timeline):
    projected = []
    for scene in timeline["scenes"]:
        beats = [{key: value for key, value in beat.items() if key != "line"} for beat in scene["beats"]]
        projected.append({**scene, "beats": beats})
    return {**timeline, "scenes": projected}


def verify(work):
    cuts, timelines = {}, []
    for variant in ("baseline", "improved"):
        timeline = read_json(work / variant / "timeline.json")
        report = read_json(work / variant / "review.json")
        manifest = read_json(work / f"{variant}-voices.json")["lines"]
        video = ROOT / "output" / f"vietnamese-dialogue-{variant}.mp4"
        metadata = json.loads(run(os.environ.get("FFPROBE", "ffprobe"), "-v", "error", "-show_streams",
                                  "-show_format", "-of", "json", video, capture_output=True, text=True).stdout)
        streams = {stream["codec_type"]: stream for stream in metadata["streams"]}
        picture, sound = streams["video"], streams["audio"]
        seconds = float(metadata["format"]["duration"])
        media = {"width": picture["width"], "height": picture["height"], "fps": 30,
                 "frames": int(picture["nb_frames"]), "seconds": seconds,
                 "audio": sound["codec_name"], "codec": picture["codec_name"]}
        if picture["avg_frame_rate"] != "30/1" or media != report["media"]:
            raise ValueError(f"FFprobe disagrees with the render report for {variant}.")
        if (seconds != timeline["duration"] or media["frames"] != timeline["frames"] or
                (media["width"], media["height"], media["codec"], media["audio"]) != (1920, 1080, "h264", "aac")):
            raise ValueError(f"Unexpected video format or length: {variant}")
        lips = {}
        for scene in timeline["scenes"]:
            for beat in scene["beats"]:
                if "line" not in beat:
                    continue
                line = beat["line"]
                take = manifest[beat["id"]]
                waveform = ROOT / "public" / line["audioFile"]
                if digest(waveform) != take["sha256"] or line["audioFile"] != take["file"]:
                    raise ValueError(f"Unexpected waveform on {variant}/{beat['id']}")
                start, end = line["start"], line["end"]
                if not 0 <= (end - start) / 30 - duration(waveform) <= .035:
                    raise ValueError(f"Timeline doesn't match WAV duration on {variant}/{beat['id']}")
                if not all(start <= cue["start"] < cue["end"] <= end for cue in line["mouthCues"]):
                    raise ValueError(f"Mouth animation exceeds WAV on {variant}/{beat['id']}")
                lips[beat["id"]] = {"startFrame": start, "endFrame": end, "mouthCues": len(line["mouthCues"])}
        cuts[variant] = {"media": media, "loudness": report["loud"], "decodedBlackFrames": report["black"], "dialogue": lips}
        timelines.append(layout(timeline))
    if timelines[0] != timelines[1]:
        raise ValueError("A/B picture, camera, gesture, or beat timing differs.")
    result = {"sharedPicturePlan": True, "pictureDifference": "Mouth shapes driven by each cut's own WAV.",
              "rendered": cuts}
    write_json(work / "verification.json", result)
    print(f"Verified both {timelines[0]['duration']}s cuts and all {len(cuts['improved']['dialogue'])} dialogue alignments.")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    verify(parser.parse_args().work)
