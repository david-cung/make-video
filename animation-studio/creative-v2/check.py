"""Verify approved comparison outputs and compare encoded speech to the selected sources."""
import hashlib
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "episode-001"))
from verify import sync_check
from audio import ROOT, digest, read_json, run, samples, write_json

OUT=ROOT/"output/creative-v2"


def media(item):
    import json
    streams=json.loads(run("ffprobe","-v","error","-show_streams","-show_format","-of","json",item,
                           capture_output=True,text=True).stdout)
    video=next(s for s in streams["streams"] if s["codec_type"]=="video")
    audio=next(s for s in streams["streams"] if s["codec_type"]=="audio")
    if (video["width"],video["height"],video["avg_frame_rate"],video["codec_name"],audio["codec_name"],audio["sample_rate"]) != (
        1280,720,"24/1","h264","aac","48000"):
        raise ValueError(f"Bad video/audio format for {item}.")
    return {"seconds":float(streams["format"]["duration"]),"frames":int(video["nb_frames"]),"channels":audio["channels"]}


def check():
    review=read_json(OUT/"review-bundle.json")
    approval=read_json(OUT/"approval.json")
    hashes=[digest(OUT/name) for name in ("improved-script.md","radio-play.wav","pilot-plan.json")]
    identity=hashlib.sha256(" ".join(hashes).encode()).hexdigest()
    if approval["decision"]!="approved-for-pilot" or {approval["identity"],review["identity"]}!={identity}:
        raise ValueError("The output must match the exact review that was approved.")
    plan=read_json(OUT/"pilot-plan.json")
    results={}
    for version in "abcd":
        path=OUT/f"version-{version}.mp4"
        result=media(path)
        if not 30<=result["seconds"]<=60:
            raise ValueError(f"Pilot length outside approved range: {path}.")
        if version!="a":
            verification=read_json(path.with_name(path.stem+"-verification.json"))
            if verification["reviewIdentity"]!=identity or result["frames"]!=plan["frames"]:
                raise ValueError(f"Old or incomplete rendering of {path}.")
            selected=[]
            for beat in plan["beats"]:
                if "text" not in beat:
                    continue
                take=beat["takesByVersion"]["baseline" if version=="b" else "directed"]
                if take["sha256"]!=digest(ROOT/take["audio"]):
                    raise ValueError("The talk track changed after selection.")
                selected.append({"id":beat["id"],"start":beat["start"],"end":beat["start"]+take["frames"],"audio":take["audio"]})
            synced=sync_check(samples(path,16000),{"fps":24,"scenes":[{"startFrame":0,"lines":selected}]})
            if any(item["flag"] for item in synced):
                raise ValueError(f"AAC timing does not match selected audio: {path}.")
            result.update(lufs=verification["lufs"],truePeak=verification["truePeak"],matchedLines=len(synced),
                          maxOffsetMs=max(abs(s["offsetMs"]) for s in synced))
        results[version]=result
    write_json(OUT/"comparison-verification.json",{"approvedIdentity":identity,"versions":results})
    print(results)


if __name__=="__main__":
    check()
