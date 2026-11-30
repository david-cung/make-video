"""Original synthesis, measured narration and a frame-locked stereo soundtrack."""
from functools import lru_cache
from math import pi
from pathlib import Path
import subprocess
import wave

import numpy as np
from scipy.ndimage import maximum_filter1d, uniform_filter1d
from scipy.signal import butter, sosfilt

from common import FPS, OUT, ROOT, WORK, read_json

RATE=48_000
SAMPLES_PER_FRAME=RATE//FPS


@lru_cache(maxsize=94)
def carrier(duration, midi):
    t=np.arange(duration,dtype=np.float32)/RATE
    f=440*2**((midi-69)/12)
    return t, 2*pi*f*t


def note(seconds,midi,style):
    count=round(seconds*RATE)
    t,a=carrier(count,midi)
    if style=="drone":
        envelope=np.minimum(t/.49,1)*np.minimum((seconds-t)/.63,1)
        sig=(np.sin(a)+.22*np.sin(2.002*a))*(.94+.06*np.sin(t*4))
    elif style=="felt":
        envelope=np.minimum(t/.013,1)*np.exp(-3.26*t)
        sig=np.sin(a)+.36*np.sin(2.0008*a)*np.exp(-3*t)+.12*np.sin(4.04*a)*np.exp(-7*t)
    else:
        envelope=np.minimum(t/.006,1)*np.exp(-4.2*t)
        sig=np.sin(a)+.22*np.sin(3.01*a)*np.exp(-7*t)+.09*np.sin(5.08*a)*np.exp(-14*t)
    return (sig*envelope*np.minimum((seconds-t)/.08,1)).astype(np.float32)


def add(output,sample,at=0,gain=1,pan=0):
    first=round(at*RATE)
    if first<0:
        sample=sample[-first:]
        first=0
    n=min(len(sample),len(output)-first)
    if n<=0:
        return
    dest=output[first:first+n]
    if sample.ndim==1:
        dest[:,0]+=sample[:n]*gain*(1-pan*.36)
        dest[:,1]+=sample[:n]*gain*(1+pan*.36)
    else:
        dest+=sample[:n]*gain


@lru_cache(maxsize=7)
def score(style):
    bpm={"bright":106,"comic":111,"calm":88,"urgent":124,"quiet":67,"warm":83}[style]
    beat=60/bpm
    out=np.zeros((round(32*beat*RATE),2),dtype=np.float32)
    minor=style in {"quiet","urgent"}
    roots=(50,46,53,48) if minor else (60,57,53,55)
    for j,root in enumerate(roots):
        start=j*8*beat
        major_third=3 if root in (50,57) else 4
        chord=(root,root+major_third,root+7,root+12)
        add(out,note(7.95*beat,root-12,"drone"),start,.105,-.12)
        for k,offset in enumerate((0,1.5,3,4.5,5,6.5)):
            if style=="quiet" and k in {1,2,4}:
                continue
            pitches=(chord[0],chord[2],chord[1],chord[3],chord[2],chord[1])
            pitch=pitches[k]+(12 if k%3>0 else 0)
            add(out,note(1.3*beat,pitch,"felt" if minor or style=="warm" else "pluck"),
                start+offset*beat,.071 if k%2==0 else .044,(-1)**k*.44)
        if style in {"urgent","comic","bright"}:
            for k in range(8 if style=="urgent" else 4):
                add(out,note(.16,38 if k%2==0 else 45,"pluck"),start+k*beat,.036,0)
    return out


def noise(dur,low,high,seed):
    rng=np.random.default_rng(seed)
    y=rng.standard_normal(round(dur*RATE),dtype=np.float32)
    return sosfilt(butter(2,(low,high),btype="bandpass",fs=RATE,output="sos"),y).astype(np.float32)


@lru_cache(maxsize=10)
def atmosphere(stage):
    seconds=18
    t=np.arange(seconds*RATE,dtype=np.float32)/RATE
    water=noise(seconds,105,650,54)*(0.37+0.60*np.square(np.sin(.83*t)))
    spray=noise(seconds,420,2600,88)*(.26+.60*np.square(np.sin(1.28*t+.7)))
    fit={"final":.042,"ferry":.034,"mud":.025,"wind":.032,"fog":.018}.get(stage,.018)
    return (water+spray*.19)*fit


@lru_cache(maxsize=10)
def foley(kind):
    seed=sum(ord(c) for c in kind)
    secs={"bell":1.4,"haul":.76,"light":.66,"join":.52,"brace":.57,"flip":.42,"retire":1.35,"end":2.15}[kind]
    t=np.arange(round(secs*RATE),dtype=np.float32)/RATE
    attack=np.minimum(t/.012,1)
    release=np.minimum((secs-t)/.12,1)
    if kind in {"bell","join","light","end","retire"}:
        hz={"bell":575,"join":523,"light":698,"end":523,"retire":287}[kind]
        phase=2*pi*(hz*t+(18 if kind=="light" else 0)*t*t)
        audio=(np.sin(phase)+.38*np.sin(phase*2.47)+.16*np.sin(phase*3.65))*np.exp(-3.8*t)
        if kind=="end":
            audio+=.48*np.sin(phase*1.5)*np.exp(-2.4*t)+.29*np.sin(phase*2)*np.exp(-2.1*t)
        return audio*attack*release*.24
    air=noise(secs,220 if kind=="brace" else 390,4100,seed)
    bump=np.sin(2*pi*(85*t-18*t*t))*np.exp(-12*t)
    return (air*.64+bump*.31)*attack*release*np.exp(-4*t)*.46


def read_wav(path):
    with wave.open(str(path),"rb") as f:
        if (f.getframerate(),f.getsampwidth(),f.getnchannels())!=(RATE,2,1):
            raise ValueError(f"Narration must be mono PCM16 at {RATE} Hz: {path}")
        return np.frombuffer(f.readframes(f.getnframes()),dtype="<i2").astype(np.float32)/32768


def tile(src,length,offset):
    start=offset%len(src)
    if start+length<=len(src):
        return src[start:start+length].copy()
    return np.concatenate((src[start:],np.tile(src,(1+length//len(src),)+(1,)*(src.ndim-1))))[:length]


def render(plan,target):
    events={e["id"]:e for e in plan["simulation"]["events"]}
    total=plan["frames"]*SAMPLES_PER_FRAME
    target.parent.mkdir(parents=True,exist_ok=True)
    tmp=target.with_suffix(".partial.wav")
    last=None
    last_stage=None
    with wave.open(str(tmp),"wb") as stream:
        stream.setparams((2,2,RATE,0,"NONE","not compressed"))
        for i,beat in enumerate(plan["beats"]):
            count=beat["frames"]*SAMPLES_PER_FRAME
            lead=beat["lead"]*SAMPLES_PER_FRAME
            spoken=read_wav(ROOT/beat["path"])
            if len(spoken)>beat["speechFrames"]*SAMPLES_PER_FRAME:
                raise ValueError(f"{beat['id']} overruns measured speech window.")
            voice=np.zeros(count,dtype=np.float32)
            voice[lead:lead+len(spoken)]=spoken
            tone=beat["tone"]
            line=beat["text"]
            if line.startswith(("If I sent Button","That was when I saw","I spent a long time","I thought about Button")):
                tone="quiet"
            offset=beat.get("audioAt",beat["start"])*SAMPLES_PER_FRAME
            music=tile(score(tone),count,offset)
            ramp=min(RATE//2,count//3)
            if last and last!=tone:
                prior=tile(score(last),ramp,offset)
                f=np.linspace(0,1,ramp,dtype=np.float32)[:,None]
                music[:ramp]=prior*(1-f)+music[:ramp]*f
            amb=tile(atmosphere(beat["stage"]),count,offset)
            if last_stage and last_stage!=beat["stage"]:
                fade=np.linspace(0,1,ramp,dtype=np.float32)
                amb[:ramp]=tile(atmosphere(last_stage),ramp,offset)*(1-fade)+amb[:ramp]*fade
            peak=maximum_filter1d(np.abs(voice),size=2401)
            duck=uniform_filter1d(np.clip(1-peak*2.9,.39,1),size=4801)
            bed={"quiet":.48,"warm":.83,"urgent":.93}.get(tone,.76)
            result=music*(duck*bed)[:,None]
            add(result,amb*duck,.0,1,-.21)
            event=events.get(beat["event"])
            if i>4 and event and beat["view"] in {"field","log"}:
                action=event["action"]
                kind={"LIGHT":"light","BRACE":"brace","TOW":"haul","RECRUIT":"join"}.get(action)
                if kind and not (beat["view"]=="log" and i+1<len(plan["beats"])
                                 and plan["beats"][i+1]["event"]==event["id"]):
                    spot=count/RATE*(.42 if beat["view"]=="field" else .67)
                    if not line.startswith(("Button stood","We left his bell")):
                        add(result,foley(kind),spot,.58,.28)
                if event.get("retired") and beat["view"]=="log":
                    add(result,foley("retire"),count/RATE*.84,.69,-.13)
            if line.startswith(("Back at the slipway","I thought about Button")):
                add(result,foley("bell"),count/RATE*.78,.51,.20)
            if line.startswith("The cupboard door"):
                add(result,foley("haul"),count/RATE*.52,.71,-.28)
            if line.startswith("Nineteen marks"):
                add(result,foley("end"),count/RATE*.76,.86,0)
            if i==0:
                result[:RATE//5]*=np.linspace(0,1,RATE//5)[:,None]
            if i==len(plan["beats"])-1:
                tail=min(RATE*2,count-lead-len(spoken)+RATE//2)
                if tail>0:
                    result[-tail:]*=np.linspace(1,0,tail)[:,None]
            add(result,voice,0,.89)
            stream.writeframesraw((np.clip(result,-.999,.999)*32767).astype("<i2").tobytes())
            last=tone
            last_stage=beat["stage"]
    with wave.open(str(tmp),"rb") as f:
        if f.getnframes()!=total:
            raise ValueError("Audio sample count disagrees with picture.")
    tmp.replace(target)


def normalize(source,target):
    report=WORK/"loudness.txt"
    with wave.open(str(source),"rb") as stream:
        count=stream.getnframes()
    filters=f"loudnorm=I=-16:TP=-2:LRA=10:print_format=json,aresample=48000,atrim=end_sample={count},asetpts=N/SR/TB"
    cmd=["ffmpeg","-hide_banner","-nostdin","-y","-i",str(source),"-vn","-af",
         filters]
    with report.open("w") as f:
        subprocess.run([*cmd,"-c:a","aac","-b:a","192k",str(target)],stderr=f,check=True)


if __name__=="__main__":
    import sys
    model=read_json(Path(sys.argv[1]) if len(sys.argv)>1 else OUT/"timeline.json")
    source=WORK/"premix.wav"
    render(model,source)
    temporary=WORK/"mix.partial.m4a"
    normalize(source,temporary)
    temporary.replace(WORK/"mix.m4a")
    print("Measured WAV narration and original sound mixed:",model["seconds"],"seconds",flush=True)
