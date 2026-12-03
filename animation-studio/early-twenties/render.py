"""Composite onto the supplied picture and assemble the frame-locked Spanish master."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from pathlib import Path
import json
import re
import subprocess

import cv2
import numpy as np

from twenties_picture import cuts, edit, guides, W, H, FPS
from twenties_voice import FRAMES, NAME, OUT, WORK, RATE, SPF
from shared import ff, probe, write

HERE=Path(__file__).resolve().parent
PAD=10


def source_command(source,start,length):
    return [
        "ffmpeg","-nostdin","-v","error","-ss",f"{start/FPS:.9f}","-threads","2","-i",str(source),
        "-map","0:v:0","-frames:v",str(length),"-an","-pix_fmt","bgr24",
        "-f","rawvideo","-threads","1","-"]


def encoded_segment(args):
    part, source, sections, mouths, key = args
    cv2.setNumThreads(1)
    begin,stop=sections[0][1],sections[-1][2]
    n=stop-begin
    output=WORK/f"part-{part:02d}-{key}.mp4"
    stats_file=output.with_suffix(".json")
    if output.exists() and stats_file.exists():
        return output,json.loads(stats_file.read_text())
    candidate=output.with_suffix(".partial.mp4")
    decoding=source_command(source,begin,n)
    encoding=[
        "ffmpeg","-nostdin","-v","error","-y","-f","rawvideo","-pixel_format","bgr24",
        "-video_size",f"{W}x{H}","-framerate",str(FPS),"-i","-","-an",
        "-vf","scale=in_range=pc:out_range=tv:out_color_matrix=bt709",
        "-c:v","libx264","-crf","14","-preset","veryfast","-threads","2","-pix_fmt","yuv420p",
        "-color_primaries","bt709","-color_trc","bt709","-colorspace","bt709",
        "-video_track_timescale","24000","-frames:v",str(n),str(candidate)]
    plan=guides()
    stats=[]
    stride=W*H*3
    with subprocess.Popen(decoding,stdout=subprocess.PIPE) as decoder, subprocess.Popen(encoding,stdin=subprocess.PIPE) as writer:
        for index,first,last in sections:
            hints=plan.get(index,[])
            centers=[None]*len(hints)
            frames_changed=0
            for t in range(first,last):
                raw=decoder.stdout.read(stride)
                if len(raw)!=stride:
                    raise RuntimeError(f"Source ended at frame {t}")
                if hints:
                    frame=np.frombuffer(raw,dtype=np.uint8).reshape(H,W,3).copy()
                    changed=False
                    for k,hint in enumerate(hints):
                        if t>first and (t-first)%96==0:
                            centers[k]=None
                        centers[k],changed_now=edit(frame,hint,mouths[t],centers[k])
                        changed|=changed_now
                    if changed:
                        frames_changed+=1
                        raw=frame.tobytes()
                writer.stdin.write(raw)
            stats.append({"id":index,"start":first,"end":last,"guided":bool(hints),"adjusted":frames_changed})
        writer.stdin.close()
        if writer.wait() or decoder.wait():
            raise RuntimeError(f"FFmpeg failed at source frame {begin}")
    v=probe(candidate)["streams"][0]
    assert int(v["nb_frames"])==n
    candidate.replace(output)
    write(stats_file,stats)
    print(f"Cuts {sections[0][0]}–{sections[-1][0]} · {n} frames",flush=True)
    return output,stats


def verify(movie,subs,frames):
    streams={s["codec_type"]:s for s in probe(movie)["streams"]}
    v,a,s=(streams[k] for k in ("video","audio","subtitle"))
    assert (v["width"],v["height"],v["avg_frame_rate"],v["codec_name"],int(v["nb_frames"]))==(W,H,"24/1","h264",frames)
    assert (a["codec_name"],a["sample_rate"],a["channels"],a["tags"]["language"])==("aac","48000",2,"spa")
    assert s["tags"]["language"]=="spa"
    assert abs(float(a["duration"])-frames/FPS)<1/FPS
    extracted=ff("-i",movie,"-map","0:s:0","-f","srt","-",stdout=subprocess.PIPE,text=True).stdout
    assert extracted.strip()==subs.read_text(encoding="utf-8").strip()
    proc=subprocess.run(["ffmpeg","-nostdin","-hide_banner","-nostats","-xerror","-i",str(movie),
        "-map","0:v:0","-map","0:a:0","-vf","scale=256:144","-af","ebur128=peak=true",
        "-f","null","-"],check=True,stderr=subprocess.PIPE,text=True)
    peak=float(re.search(r"Peak:\s+(-?[\d.]+) dBFS",proc.stderr.rsplit("Summary:",1)[1]).group(1))
    level=float(re.search(r"I:\s+(-?[\d.]+) LUFS",proc.stderr.rsplit("Summary:",1)[1]).group(1))
    assert -17<=level<=-13 and peak<=-.9,(level,peak)
    return {"width":W,"height":H,"fps":FPS,"frames":frames,"duration":frames/FPS,
            "integratedLUFS":level,"truePeakDBTP":peak,"decoded":True,"captionsMatch":True,
            "language":"es-ES"}


def picture(source):
    transcript=(WORK/"mouth.bin").read_bytes()
    assert len(transcript)==FRAMES
    rows=cuts()
    assert rows[0][1]==0 and rows[-1][2]==FRAMES
    assert all(a[2]==b[1] for a,b in zip(rows,rows[1:]))
    chunk=[rows[i:i+PAD] for i in range(0,len(rows),PAD)]
    version=sha256(transcript)
    version.update(str(source.stat().st_mtime_ns).encode())
    for filename in ("twenties_picture.py","face-guides.tsv","source-cuts.csv"):
        version.update((HERE/filename).read_bytes())
    key=version.hexdigest()[:10]
    with ProcessPoolExecutor(max_workers=5) as pool:
        res=list(pool.map(encoded_segment,((i,source,section,transcript,key) for i,section in enumerate(chunk))))
    manifest=WORK/"concat.txt"
    manifest.write_text("ffconcat version 1.0\n"+"".join(f"file '{p.name}'\n" for p,_ in res),encoding="utf-8")
    stats=[cut for _,group in res for cut in group]
    write(WORK/"composite-coverage.json",stats)


def mux():
    timing=json.loads((OUT/"dialogue-timing.json").read_text())
    for a,b in zip(timing["dialogue"],timing["dialogue"][1:]):
        assert a["endSample"]<=b["startSample"] and a["startSample"]<a["endSample"]
    subtitle=OUT/(NAME+".srt")
    target=WORK/"master-candidate.mp4"
    ff("-f","concat","-safe",0,"-i",WORK/"concat.txt","-i",WORK/"es-mix.wav","-i",subtitle,
       "-map","0:v:0","-map","1:a:0","-map","2:s:0","-c:v","copy","-c:a","aac","-b:a","192k",
       "-bsf:v","setts=pts=round(PTS/1000)*1000:dts=round(DTS/1000)*1000:duration=1000",
       "-video_track_timescale","24000",
       "-c:s","mov_text","-disposition:s:0","0","-metadata:s:a:0","language=spa","-metadata:s:s:0","language=spa",
       "-metadata","title=Así empieza la veintena","-movflags","+faststart",target)
    qc=verify(target,subtitle,FRAMES)
    stats=json.loads((WORK/"composite-coverage.json").read_text())
    write(OUT/"verification.json",{**qc,"dialogueCues":len(timing["dialogue"]),"sourceCuts":len(stats),
        "guidedFrames":sum(s["end"]-s["start"] for s in stats if s["guided"]),
        "compositedFrames":sum(s["adjusted"] for s in stats)})
    final=OUT/(NAME+".mp4")
    target.replace(final)
    print(final,flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("stage",choices=("picture","mux"))
    parser.add_argument("--source",type=Path,default=Path.home()/"Downloads/What Your Early Twenties Will Be Like.mp4")
    args=parser.parse_args()
    if args.stage=="picture":
        picture(args.source)
    else:
        mux()
