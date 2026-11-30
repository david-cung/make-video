"""Index local footage, event-led highlights and validated clip ranges."""
import argparse
import json
from pathlib import Path
import re
import subprocess

from shared import OUT, probe, write


def cuts(path,threshold=.32,max_seconds=None):
    cmd=["ffmpeg","-hide_banner","-v","info","-i",str(path)]
    if max_seconds:
        cmd.extend(["-t",str(max_seconds)])
    p=subprocess.run([*cmd,"-vf",f"scale=320:-2,select='gt(scene,{threshold})',showinfo",
                      "-an","-f","null","-"],stderr=subprocess.PIPE,text=True,check=True)
    return sorted(float(x) for x in re.findall(r"pts_time:([0-9.]+)",p.stderr))


def ingest(footage,events,output,license_text,index_frames=True):
    if not license_text.strip():
        raise ValueError("Supply the footage rights and source information.")
    if not footage.is_file():
        raise FileNotFoundError(footage)
    data=probe(footage)
    sec=float(data["format"]["duration"])
    flags=[]
    if events:
        for event in json.loads(events.read_text()):
            t=float(event["seconds"])
            if not 0<=t<sec:
                raise ValueError(f"Event lies outside source: {event}")
            flags.append({**event,"start":max(0,t-2),"end":min(sec,t+3)})
    model={"path":str(footage.resolve()),"seconds":sec,
           "markType":"User-annotated events; cut proposals are visual and have no semantic classification.",
           "rights":license_text,"events":sorted(flags,key=lambda e:e["seconds"]),
           "cutCandidatesSeconds":cuts(footage) if index_frames else [],
           "video":next(s for s in data["streams"] if s["codec_type"]=="video")}
    write(output,model)
    return model


def validate_clip(clip,seconds):
    if not clip.get("rights") or not clip.get("provenance"):
        raise ValueError("Each source clip needs rights and provenance.")
    path=Path(clip["path"])
    if not path.is_file():
        raise FileNotFoundError(path)
    data=probe(path)
    start,rate=float(clip.get("start",0)),float(clip.get("rate",1))
    if start<0 or not .25<=rate<=4 or start+seconds*rate>float(data["format"]["duration"])+.025:
        raise ValueError(f"Clip exceeds source duration: {path}")
    crop=clip.get("crop")
    if crop:
        stream=next(s for s in data["streams"] if s["codec_type"]=="video")
        x,y,w,h=(crop[k] for k in ("x","y","w","h"))
        if min(x,y)<0 or min(w,h)<2 or x+w>stream["width"] or y+h>stream["height"]:
            raise ValueError(f"Crop is outside the decoded source bounds: {path}")
    if clip.get("keepAudio") and not any(s["codec_type"]=="audio" for s in data["streams"]):
        raise ValueError(f"Source audio was requested but is missing: {path}")
    if clip.get("layout","full") not in {"full","picture-in-picture"}:
        raise ValueError("Clip layout must be full or picture-in-picture.")


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("footage",type=Path)
    p.add_argument("--events",type=Path)
    p.add_argument("--rights",required=True)
    p.add_argument("--output",type=Path,default=OUT/"gameplay/source-index.json")
    args=p.parse_args()
    model=ingest(args.footage,args.events,args.output,args.rights)
    print(f"{model['seconds']} seconds, {len(model['events'])} highlights, {len(model['cutCandidatesSeconds'])} cut proposals")
