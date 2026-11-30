"""Decode rendered files, measure loudness and compare narration and subtitles."""
import argparse
from pathlib import Path
import re
import subprocess

import numpy as np
from scipy.signal import butter, correlate, sosfilt

from render import validate
from shared import FPS, OUT, WORK, digest, read, write


def run(*args):
    return subprocess.check_output(list(map(str,args)))


def verify_file(path,frames):
    v,a=validate(path,frames)
    if not a:
        raise ValueError(f"Expected stereo audio in {path}")
    subprocess.run(["ffmpeg","-nostdin","-v","error","-xerror","-i",str(path),"-map","0:v:0",
                    "-map","0:a:0","-f","null","-"],check=True)
    p=subprocess.run(["ffmpeg","-nostdin","-hide_banner","-nostats","-i",str(path),"-vn",
                      "-af","ebur128=peak=true","-f","null","-"],stderr=subprocess.PIPE,text=True,check=True)
    raw=p.stderr.rsplit("Summary:",1)[1]
    get=lambda pattern:float(re.search(pattern,raw).group(1))
    lufs=get(r"I:\s*(-?[0-9.]+) LUFS")
    tp=get(r"Peak:\s*(-?[0-9.]+) dBFS")
    spread=get(r"LRA:\s*([0-9.]+) LU")
    if tp>-1:
        raise ValueError(f"Encoded true peak exceeds -1 dBTP in {path}")
    return {"frames":frames,"duration":frames/FPS,"loudnessLUFS":lufs,"truePeakDBTP":tp,
            "loudnessRangeLU":spread,"decoded":True,"width":v["width"],"height":v["height"]}


def voicefile(path,start=None,dur=None):
    inargs=[] if start is None else ["-ss",f"{start:.6f}"]
    outargs=[] if dur is None else ["-t",f"{dur:.6f}"]
    raw=run("ffmpeg","-v","error",*inargs,"-i",path,*outargs,"-map","0:a:0","-ac",1,
            "-ar",16000,"-f","f32le","-")
    return np.frombuffer(raw,dtype="<f4").copy()


def alignment(a,b):
    sr=16000
    margin=sr//10
    lead=sr//8
    bands=butter(3,(300,4100),fs=sr,btype="bandpass",output="sos")
    x=sosfilt(bands,a)[margin:-margin]
    y=sosfilt(bands,b)
    length=len(x)
    accum=np.concatenate(([0.0],np.cumsum(y*y)))
    corr=correlate(y,x,mode="valid",method="fft")/np.sqrt(
        np.maximum((accum[length:]-accum[:-length])*np.dot(x,x),1e-14))
    pos=int(np.argmax(corr))
    return round((pos-margin-lead)*1000/sr,2),round(float(corr[pos]),3)


def recognize():
    import sherpa_onnx
    base=WORK.parent/"asr-model/sherpa-onnx-whisper-tiny.en/tiny.en-"
    return sherpa_onnx.OfflineRecognizer.from_whisper(str(base)+"encoder.int8.onnx",
            str(base)+"decoder.int8.onnx",str(base)+"tokens.txt",language="en",num_threads=2)


def asr(model,data):
    stream=model.create_stream()
    stream.accept_waveform(16000,data)
    model.decode_stream(stream)
    return stream.result.text.strip()


def timecode(s):
    h,m,s,ms=map(int,re.split(r"[:,]",s))
    return 3600*h+60*m+s+ms/1000


def captions(s):
    return [(timecode(parts[0]),timecode(parts[1])," ".join(lines[2:]))
            for block in s.replace("\r","").strip().split("\n\n")
            if (lines:=block.splitlines()) and (parts:=lines[1].split(" --> "))]


def verify(out,path,do_asr,*,report_name=None):
    plan=read(out/"narration/narration-timeline.json")
    report=verify_file(path,plan["frames"])
    if not -16.10<=report["loudnessLUFS"]<=-14.0:
        raise ValueError(f"Master is outside the target loudness: {report['loudnessLUFS']}")
    expected=captions((out/"narration/pilot.srt").read_text())
    encoded=captions(run("ffmpeg","-v","error","-i",path,"-map","0:s:0","-f","srt","-").decode())
    if len(expected)!=len(encoded) or any(a[2]!=b[2] or max(abs(a[0]-b[0]),abs(a[1]-b[1]))>.004
                                         for a,b in zip(expected,encoded)):
        raise ValueError("English caption timing or text changed in MP4.")
    if any(a[1]>b[0] for a,b in zip(expected,expected[1:])) or expected[-1][1]>plan["duration"]:
        raise ValueError("Caption windows overlap or exceed picture.")
    words=" ".join(line[2] for line in expected)
    if words!=" ".join(b["narration"] for b in plan["beats"]):
        raise ValueError("Caption script is incomplete or reordered.")
    model=recognize() if do_asr and plan["language"]=="en" else None
    sync=[]
    for b in plan["beats"]:
        begin=(b["startFrame"]+b["leadFrames"])/FPS
        dur=b["selected"]["samples"]/48000
        source=voicefile(b["selected"]["path"])
        target=voicefile(path,begin-.125,dur+.25)
        lag,strength=alignment(source,target)
        if abs(lag)>42 or strength<.72:
            raise ValueError(f"Narration differs at {b['id']}: {lag} ms, correlation {strength}.")
        row={"beat":b["id"],"lagMs":lag,"speechBandCorrelation":strength}
        if model:
            row["asr"]=asr(model,voicefile(path,begin,dur))
        sync.append(row)
        print(b["id"],lag,strength,flush=True)
    report.update({"media":str(path),"mediaSha256":digest(path),"narrationAlignment":sync,
                   "narrationSha256":digest(out/"narration/narration.wav"),"embeddedCaptionCount":len(encoded)})
    default="technical-review.json" if path.name=="full-production-review.mp4" else "final-verification.json"
    write(out/"reports"/(report_name or default),report)
    return report


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--output",type=Path,default=OUT)
    p.add_argument("--media",type=Path)
    p.add_argument("--asr",action="store_true")
    args=p.parse_args()
    out=args.output.resolve()
    report=verify(out,args.media or out/"previews/full-production-review.mp4",args.asr)
    print(f"{report['duration']:.3f}s, {report['loudnessLUFS']} LUFS, {report['truePeakDBTP']} dBTP.",flush=True)


if __name__=="__main__":
    main()
