"""Dub the source timeline using local Kokoro and the isolated soundtrack."""
from hashlib import sha256
from pathlib import Path
import json
import subprocess
import sys
import textwrap
import wave

import numpy as np

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
OUT=ROOT/"output/early-twenties-es"
WORK=OUT/"work"
FPS,RATE,FRAMES=24,48000,11499
SPF=RATE//FPS
sys.path.insert(0,str(HERE.parent/"storytelling"))
from mix import master, save
from shared import ff, write

VOICES={"n":"em_alex","p":"em_santa","f":"ef_dora"}
PACE={"n":1.10,"p":1.02,"f":1.08}
NAME="asi-son-tus-primeros-anos-de-los-20-es-ES"


def read_lines(path=HERE/"dialogue.tsv"):
    for line in path.read_text(encoding="utf-8").splitlines():
        start,who,text=line.split("\t")
        yield (float(start),who,text)


def stamp(at):
    n=round(at*1000/RATE)
    return f"{n//3600000:02}:{n//60000%60:02}:{n//1000%60:02},{n%1000:03}"


def fix_words(text):
    return (text.replace("YouTube","Yutub").replace("James","Yeims").replace("Bagel","Béiguel")
            .replace("bagel","béiguel").replace("Rush","Rash").replace("Zillow","Zílow"))


def collect(*, dialogue=HERE/"dialogue.tsv", output=OUT, name=NAME, frames=FRAMES, fps=FPS,
            voices=VOICES, pace=PACE, pronounce=fix_words):
    from kokoro_onnx import Kokoro
    weights=ROOT/".cache/kokoro"
    engine=Kokoro(str(weights/"kokoro-v1.0.onnx"),str(weights/"voices-v1.0.bin"))
    work=output/"work"
    takes=work/"takes"
    takes.mkdir(exist_ok=True,parents=True)
    cached={path.stem.rsplit("-",1)[-1]:path for path in takes.glob("*.wav")}
    rows=list(read_lines(dialogue))
    samples_per_frame=RATE//fps
    master_voice=np.zeros(frames*samples_per_frame,dtype=np.float32)
    mouth=np.zeros(frames,dtype=np.uint8)
    timing=[]
    for i,(start,who,text) in enumerate(rows):
        end=rows[i+1][0] if i+1<len(rows) else frames/fps
        span=end-start
        a=round(start*RATE)
        # In the original there is a deliberate pause before the answer and the coda.
        gap=.11 if span>=1.6 else .055
        available=span-gap
        voice=voices[who]
        rate=pace[who]
        spoken=pronounce(text)
        digest=sha256(f"{voice}|{rate}|{spoken}".encode()).hexdigest()[:10]
        wav=cached.get(digest,takes/f"{i:03}-{digest}.wav")
        if not wav.exists():
            data,sr=engine.create(spoken,voice=voice,lang="es",speed=rate,
                                  sentence_pause=.115,clause_pause=.078)
            ix=np.flatnonzero(np.abs(data)>.005)
            if not len(ix):
                raise ValueError(f"Silent take {i}")
            data=data[max(0,int(ix[0])-round(.037*sr)):int(ix[-1])+round(.08*sr)]
            with wave.open(str(wav),"wb") as f:
                f.setparams((1,2,sr,0,"NONE","not compressed"))
                f.writeframes((np.clip(data,-.999,.999)*32767).astype("<i2").tobytes())
        with wave.open(str(wav),"rb") as f:
            seconds=f.getnframes()/f.getframerate()
        speed=max(1,seconds/(available-.035))
        if speed>1.50:
            print(f"Review: cue {i} takes {speed:.2f}× · {start:.2f}s · {text}",flush=True)
        command=["ffmpeg","-nostdin","-v","error","-i",str(wav),"-af",
                 f"atempo={speed:.6f},highpass=f=76","-ac","1","-ar",str(RATE),"-f","f32le","-"]
        data=np.frombuffer(subprocess.check_output(command),dtype=np.float32).copy()
        room=round(available*RATE)
        if len(data)>room:
            if len(data)-room>.10*RATE:
                raise ValueError(f"Cue {i} cannot fit its dialogue window")
            data=data[:room]
        gain=min(.81/max(.01,float(np.max(np.abs(data)))),.123/max(.03,float(np.sqrt(np.mean(data**2)))))
        data*=gain
        fade=min(270,len(data)//5)
        data[:fade]*=np.linspace(0,1,fade)
        data[-fade:]*=np.linspace(1,0,fade)
        master_voice[a:a+len(data)]=data
        b=a+len(data)
        if who=="n":
            for n in range(a//samples_per_frame,min(frames,(b+samples_per_frame-1)//samples_per_frame)):
                window=master_voice[n*samples_per_frame:(n+1)*samples_per_frame]
                rms=np.sqrt(np.mean(window**2))
                mouth[n]=2 if rms>.06 else 1 if rms>.021 else 0
        timing.append({"id":i+1,"startSample":a,"endSample":b,"startSeconds":start,"text":text,
                       "speaker":who,"voice":voice,"tempo":round(speed,3)})
        if i%10==0:
            print(f"Cue {i+1} · {start:.1f}s · {len(data)/RATE:.2f}s",flush=True)
    save(work/"dub.wav",master_voice)
    (work/"mouth.bin").write_bytes(mouth.tobytes())
    write(output/"dialogue-timing.json",{"language":"es-ES","fps":fps,"frames":frames,"dialogue":timing})
    (output/(name+".srt")).write_text("\n\n".join(
        f"{row['id']}\n{stamp(row['startSample'])} --> {stamp(row['endSample'])}\n"+
        textwrap.fill(row["text"],43,break_long_words=False) for row in timing)+"\n",encoding="utf-8")


def mix(output=OUT):
    work=output/"work"
    stems=work/"stems/htdemucs/source"
    music_candidates=list(stems.glob("no_vocals.*"))
    if len(music_candidates)!=1:
        raise FileNotFoundError(f"Expected one no-vocals stem under {stems}")
    def decode(path,channels):
        raw=ff("-i",path,"-ac",channels,"-ar",RATE,"-f","f32le","-",stdout=subprocess.PIPE).stdout
        return np.frombuffer(raw,dtype=np.float32).reshape(-1,channels)
    voice=decode(work/"dub.wav",1)[:,0]
    soundtrack=decode(music_candidates[0],2)
    if len(soundtrack)<len(voice):
        soundtrack=np.pad(soundtrack,((0,len(voice)-len(soundtrack)),(0,0)))
    result=soundtrack[:len(voice)].copy()
    # The Dub remains front and center. A small duck avoids losing sound on the source cuts.
    from scipy.ndimage import maximum_filter1d, uniform_filter1d
    energy=uniform_filter1d(maximum_filter1d(np.abs(voice[::24]),170),170)
    for a in range(0,len(voice),8*RATE):
        b=min(a+8*RATE,len(voice))
        result[a:b]*=np.clip(.99-4*energy[np.arange(a,b)//24],.52,.99)[:,None]
    result+=voice[:,None]
    save(work/"premaster.wav",result)
    master(work/"premaster.wav",work/"es-mix.wav",work/"loudness.json",target=-15.5)


if __name__=="__main__":
    if sys.argv[1:]==["mix"]:
        mix()
    else:
        collect()
