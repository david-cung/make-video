"""Render the Spanish dub onto the original 60 FPS picture timeline."""
import argparse
from bisect import bisect_right
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from pathlib import Path
import json
import re
import subprocess

import cv2
import numpy as np

from anime_voice import HERE, OUT, WORK, FPS, FRAMES, NAME
from anime_picture import W, H, cuts, erase_english, guides, original_captions, put_caption, replace_milo
from shared import ff, probe, read, write

RATE=48000
SOURCE=Path.home()/"Downloads/What IF Your Bro Started Speaking in Anime-.mp4"
TITLE="¿Y si tu colega hablara como en un anime?"
MALL_T=(420.40,420.66,421.14,421.62,421.86,422.34,423.78)
MALL_X=(36.0,42.8,56.9,72.6,75.6,73.5,74.1)


def encode(task):
    number,parts,source,key=task
    cv2.setNumThreads(1)
    target=WORK/f"part-{number:02d}-{key}.mp4"
    report=target.with_suffix(".json")
    if target.exists() and report.exists():
        return target,read(report)
    start,stop=parts[0][1],parts[-1][2]
    count=stop-start
    candidate=target.with_suffix(".partial.mp4")
    plan=guides()
    english=original_captions()
    captions=read(OUT/"dialogue-timing.json")["dialogue"]
    starts=[r["startSample"] for r in captions]
    mouths=(WORK/"mouth.bin").read_bytes()
    frame_samples=RATE//FPS
    decoder_args=["ffmpeg","-nostdin","-v","error","-ss",f"{start/FPS:.9f}",
                  "-threads","2","-i",str(source),"-map","0:v:0","-an",
                  "-frames:v",str(count),"-pix_fmt","bgr24","-threads","1","-f","rawvideo","-"]
    encoder_args=["ffmpeg","-nostdin","-v","error","-y","-f","rawvideo","-pixel_format","bgr24",
                  "-video_size",f"{W}x{H}","-framerate",str(FPS),"-i","-","-an",
                  "-vf","scale=in_range=pc:out_range=tv:out_color_matrix=bt709",
                  "-filter_threads","1","-threads","2","-c:v","libx264","-crf","15","-preset","ultrafast",
                  "-pix_fmt","yuv420p","-color_primaries","bt709","-color_trc","bt709","-colorspace","bt709",
                  "-video_track_timescale","60000","-frames:v",str(count),str(candidate)]
    results=[]
    raw_size=W*H*3
    with subprocess.Popen(decoder_args,stdout=subprocess.PIPE) as decoder, subprocess.Popen(encoder_args,stdin=subprocess.PIPE) as encoder:
        for i,a,b in parts:
            guide=plan.get(i)
            latest=None
            hit=erased=0
            for t in range(a,b):
                src=decoder.stdout.read(raw_size)
                if len(src)!=raw_size:
                    raise ValueError(f"Short source frame at {t}")
                frame=np.frombuffer(src,dtype=np.uint8).reshape(H,W,3).copy()
                if guide:
                    active_guide=guide
                    if i==103:
                        # Camera tracking swaps the relative spacing of the two actors.
                        x=float(np.interp(t/FPS,MALL_T,MALL_X))
                        active_guide=(x*W/192,36*W/192,7*W/192,"flat")
                    previous=latest if i not in {103,120} else None
                    latest,done=replace_milo(frame,active_guide,previous,mouths[t])
                    if i==120 and not done:
                        two_shot=(29*W/192,61*W/192,17*W/192,"sad")
                        latest,done=replace_milo(frame,two_shot,None,mouths[t])
                    hit+=done
                at=t*frame_samples
                ix=bisect_right(starts,at)-1
                line=captions[ix] if ix>=0 and at<captions[ix]["endSample"] else None
                pos=round(t/(FPS/3))
                boxes=english.get(pos) or english.get(pos-1) or english.get(pos+1) or ()
                erased+=erase_english(frame,boxes,bool(line))
                if line:
                    put_caption(frame,line["text"],backing=i==103)
                encoder.stdin.write(frame.tobytes())
            results.append({"cut":i,"startFrame":a,"endFrame":b,
                            "heroGuided":guide is not None,"heroRemappedFrames":hit,
                            "englishCaptionRemovedFrames":erased})
        encoder.stdin.close()
        if encoder.wait() or decoder.wait():
            raise RuntimeError(f"FFmpeg segment {number} failed")
    if int(probe(candidate)["streams"][0]["nb_frames"])!=count:
        raise RuntimeError(f"Frame count mismatch in segment {number}")
    candidate.replace(target)
    write(report,results)
    print(f"Cuts {parts[0][0]}–{parts[-1][0]} · {count} frames",flush=True)
    return target,results


def render(source, repairs=()):
    segments=cuts()
    if segments[0][1]!=0 or segments[-1][2]!=FRAMES:
        raise ValueError("Cut file does not span source picture")
    if any(a[2]!=b[1] for a,b in zip(segments,segments[1:])):
        raise ValueError("Cut file skips or repeats a frame")
    chunks=[segments[i:i+6] for i in range(0,len(segments),6)]
    check=sha256(str(source.stat().st_mtime_ns).encode())
    for path in (Path(__file__),HERE/"anime_picture.py",HERE/"milo.tsv",HERE/"source-cuts.csv",
                 OUT/"dialogue-timing.json",WORK/"original-caption-boxes.tsv",WORK/"mouth.bin"):
        check.update(path.read_bytes())
    key=check.hexdigest()[:12]
    records=[None]*len(chunks)
    manifest=WORK/"concat.txt"
    if repairs:
        names=re.findall(r"^file '([^']+)'$",manifest.read_text(),re.MULTILINE)
        if len(names)!=len(chunks):
            raise ValueError("The base picture must be rendered before repairing selected segments")
        for i,(chunk,name) in enumerate(zip(chunks,names,strict=True)):
            first,last=chunk[0][1]/FPS,chunk[-1][2]/FPS
            if not any(start<last and first<stop for start,stop in repairs):
                path=WORK/name
                records[i]=(path,read(path.with_suffix(".json")))
    todo=[i for i,record in enumerate(records) if record is None]
    with ProcessPoolExecutor(max_workers=5) as pool:
        changed=pool.map(encode,((i,chunks[i],source,key) for i in todo))
        for i,record in zip(todo,changed,strict=True):
            records[i]=record
    manifest.write_text("ffconcat version 1.0\n"+''.join(f"file '{f.name}'\n" for f,_ in records))
    write(WORK/"coverage.json",[item for _,segment in records for item in segment])


def mux():
    subtitle=OUT/(NAME+".srt")
    candidate=WORK/"master-candidate.mp4"
    frames=FRAMES
    ff("-f","concat","-safe",0,"-i",WORK/"concat.txt","-i",WORK/"es-mix.wav","-i",subtitle,
       "-map","0:v:0","-map","1:a:0","-map","2:s:0","-c:v","copy","-c:a","aac","-b:a","192k",
       "-bsf:v","setts=pts=round(PTS/1000)*1000:dts=round(DTS/1000)*1000:duration=1000",
       "-video_track_timescale","60000","-c:s","mov_text","-disposition:s:0","0",
       "-metadata:s:a:0","language=spa","-metadata:s:s:0","language=spa",
       "-metadata",f"title={TITLE}","-movflags","+faststart",candidate)
    streams={s["codec_type"]:s for s in probe(candidate)["streams"]}
    v,a,s=(streams[k] for k in ("video","audio","subtitle"))
    assert (v["width"],v["height"],v["avg_frame_rate"],v["codec_name"],int(v["nb_frames"]))==(W,H,"60/1","h264",frames)
    assert a["codec_name"]=="aac" and a["channels"]==2 and a["tags"]["language"]=="spa"
    assert s["tags"]["language"]=="spa" and abs(float(a["duration"])-frames/FPS)<1/FPS
    extract=ff("-i",candidate,"-map","0:s:0","-f","srt","-",stdout=subprocess.PIPE,text=True).stdout
    assert extract.strip()==subtitle.read_text(encoding="utf-8").strip()
    log=subprocess.run(["ffmpeg","-nostdin","-hide_banner","-nostats","-xerror","-i",str(candidate),
                        "-map","0:v:0","-map","0:a:0","-vf","scale=256:144",
                        "-af","ebur128=peak=true","-f","null","-"],stderr=subprocess.PIPE,check=True,text=True).stderr
    summary=log.rsplit("Summary:",1)[-1]
    lufs=float(re.search(r"I:\s+(-?[\d.]+) LUFS",summary).group(1))
    peak=float(re.search(r"Peak:\s+(-?[\d.]+) dBFS",summary).group(1))
    assert -17<=lufs<=-13 and peak<=-.9
    coverage=read(WORK/"coverage.json")
    dialogue=read(OUT/"dialogue-timing.json")["dialogue"]
    assert all(a["startSample"]<a["endSample"]<=b["startSample"] for a,b in zip(dialogue,dialogue[1:]))
    write(OUT/"verification.json",{"name":TITLE,"language":"es-ES","width":W,"height":H,
        "fps":FPS,"frames":frames,"duration":frames/FPS,"dialogueCues":len(dialogue),"loudnessLUFS":lufs,
        "truePeakDBTP":peak,"sourceCuts":len(coverage),"fullDecode":True,"captionsMatch":True,
        "heroRemappedFrames":sum(c["heroRemappedFrames"] for c in coverage),
        "heroGuidedFrames":sum(c["endFrame"]-c["startFrame"] for c in coverage if c["heroGuided"])})
    target=OUT/(NAME+".mp4")
    candidate.replace(target)
    print(target,flush=True)


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("stage",choices=("picture","mux"))
    cli.add_argument("--source",type=Path,default=SOURCE)
    cli.add_argument("--repair",type=float,nargs=2,action="append",default=[])
    args=cli.parse_args()
    if args.stage=="picture":
        render(args.source,args.repair)
    else:
        mux()
