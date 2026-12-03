"""Frame-locked original music, Foley and eight independently mastered mix buses."""
from functools import lru_cache
from math import pi
from pathlib import Path
import json
import re
import subprocess
import sys
import wave

import numpy as np
from scipy.ndimage import maximum_filter1d, uniform_filter1d
from scipy.signal import butter, sosfilt

from shared import FPS, RATE, SAMPLES, ROOT, HERE, WORK, write, ff

sys.path.insert(0,str(HERE.parent/"last-light-relay"))
from sound import add, note, noise, tile

BUS_NAMES=("narration","character-dialogue","gameplay","music","ambience","foley","cartoon","cinematic")
THEMES={
"battle":(128,(45,48,50,43),"pluck"),"curiosity":(94,(55,60,57,53),"felt"),
"comedy":(110,(53,55,60,55),"pluck"),"exploration":(97,(55,52,57,60),"felt"),
"reflection":(68,(52,48,55,57),"felt"),"suspense":(75,(45,46,48,46),"drone"),
"resolution":(84,(55,60,57,48),"felt"),"celebration":(119,(60,55,57,53),"pluck"),
"failure":(75,(48,46,50,45),"felt"),"adventure":(107,(48,55,57,53),"felt"),
}
FX={"rush":"cinematic","thud":"cartoon","clack":"foley","cloth":"foley","chime":"music","tick":"cartoon","crack":"cinematic"}


@lru_cache(maxsize=12)
def theme(name):
    bpm,chords,style=THEMES[name]
    pulse=60/bpm
    out=np.zeros((round(pulse*32*RATE),2),np.float32)
    for i,base in enumerate(chords):
        at=i*pulse*8
        add(out,note(7.8*pulse,base-12,"drone"),at,.081,-.15)
        for j,(when,interval) in enumerate([(0,0),(1.5,7),(2.5,12),(4,3 if name in {"suspense","reflection"} else 4),
                                            (5.5,7),(6.5,0)]):
            if style=="drone" and j in {1,2,4}:
                continue
            add(out,note(max(.22,1.1*pulse),base+interval+12,style),at+pulse*when,
                .057 if j in {0,2,3} else .038, .28 if j%2 else -.28)
        if name in {"battle","comedy","celebration"}:
            for j in (0,2,3,5,6):
                add(out,note(.19,36 if j%2==0 else 42,"pluck"),at+pulse*j,.038)
    return out


@lru_cache(maxsize=10)
def effect(name):
    lengths={"rush":1.15,"thud":.49,"clack":.25,"cloth":.48,"chime":1.44,"tick":.21,"crack":.62}
    seconds=lengths[name]
    t=np.arange(round(seconds*RATE),dtype=np.float32)/RATE
    if name in {"chime","tick"}:
        return (note(seconds,74 if name=="chime" else 82,"felt")+.35*note(seconds,79,"pluck"))*.27
    window=np.minimum(t/.025,1)*np.maximum(0,1-t/seconds)**1.7
    n=noise(seconds,110 if name in {"rush","thud"} else 480,450 if name=="thud" else 4400,len(name)*136)
    bass=np.sin(2*pi*(116*t-27*t*t))*np.exp(-10*t)
    scale=.28 if name=="clack" else .30
    return (n*(.83 if name in {"rush","crack","cloth"} else .47)+bass*.45)*window*scale


def samples(path):
    with wave.open(str(path),"rb") as f:
        if f.getnchannels()!=1 or f.getframerate()!=RATE or f.getsampwidth()!=2:
            raise ValueError(f"Expected 48 kHz mono PCM16: {path}")
        return np.frombuffer(f.readframes(f.getnframes()),dtype="<i2").astype(np.float32)/32768


def save(path,x):
    path.parent.mkdir(exist_ok=True,parents=True)
    with wave.open(str(path),"wb") as f:
        f.setparams((2 if x.ndim==2 else 1,2,RATE,0,"NONE","not compressed"))
        f.writeframes((np.clip(x,-.999,.999)*32767).astype("<i2").tobytes())


def master(source,output,stats,*,target=-15.5,peak=-1.7):
    with wave.open(str(source),"rb") as f:
        n=f.getnframes()
    p=subprocess.run(["ffmpeg","-hide_banner","-nostats","-i",str(source),"-af",
                      f"loudnorm=I={target}:TP={peak}:LRA=10:print_format=json","-f","null","-"],
                     check=True,stderr=subprocess.PIPE,text=True)
    raw=json.loads(re.search(r"\{\s*\"input_i\"[\s\S]+?\}",p.stderr).group())
    opt=f"loudnorm=I={target}:TP={peak}:LRA=10:measured_I={raw['input_i']}:measured_TP={raw['input_tp']}:measured_LRA={raw['input_lra']}:measured_thresh={raw['input_thresh']}:offset={raw['target_offset']}:linear=true"
    ff("-i",source,"-af",f"{opt},aresample={RATE},atrim=end_sample={n},asetpts=N/SR/TB","-c:a","pcm_s16le",output)
    write(stats,raw)


def make_mix(timeline,out,*,theme_audio=theme,fx_bus=FX,effect_audio=effect,ambience_audio=None):
    n=timeline["frames"]*SAMPLES
    # Store empty buses explicitly without keeping full zero arrays resident.
    active={"narration","music","ambience","foley","cartoon","cinematic"}
    if any(b.get("sourceFootage",{}).get("keepAudio") for b in timeline["beats"] if b.get("sourceFootage")):
        active.add("gameplay")
    buses={name:np.zeros((n,2),np.float32) for name in active}
    voice=samples(out/"narration/narration.wav")
    if len(voice)!=n:
        raise ValueError("Narration/picture sample count mismatch")
    add(buses["narration"],voice,0,.86)
    cues=[]
    wind=noise(12,160,1080,196)
    prior=None
    for beat in timeline["beats"]:
        start=beat["startFrame"]*SAMPLES; length=beat["frames"]*SAMPLES
        seconds=length/RATE
        spot=beat["music"]
        score=tile(theme_audio(spot),length,start)
        fade=min(RATE//3,length//3)
        ramp=np.linspace(0,1,fade,dtype=np.float32)[:,None]
        if prior:
            score[:fade]=tile(theme_audio(prior),fade,start)*(1-ramp)+score[:fade]*ramp
        else:
            score[:fade]*=ramp
        if beat["id"]=="under" or beat.get("quietHold"):
            low=int(length*.33)
            high=min(length,low+RATE)
            score[low:high]*=.12
            score[low:low+2400]*=np.linspace(1,.12,2400)[:,None]
        rest=beat.get("musicRestFrames")
        if rest:
            begin,end=[max(0,min(length,int(k)*SAMPLES)) for k in rest]
            if end>begin:
                score[begin:end]=0
                edge=min(RATE//16,begin,length-end)
                if edge:
                    score[begin-edge:begin]*=np.linspace(1,0,edge)[:,None]
                    score[end:end+edge]*=np.linspace(0,1,edge)[:,None]
        if beat["id"]==timeline["beats"][-1]["id"]:
            score[-fade:]*=1-ramp
        local=voice[start:start+length]
        duck=uniform_filter1d(np.clip(1-maximum_filter1d(np.abs(local),1601)*2.9,.26,1),4001)
        buses["music"][start:start+length]=score*duck[:,None]*.70
        weather=(ambience_audio(beat,length,start) if ambience_audio
                 else tile(wind,length,start)*(.022 if beat["environment"]=="storm" else .008))
        add(buses["ambience"],weather,start/RATE,1,-.18)
        for name,fraction in beat["effects"]:
            on=start/RATE+seconds*fraction
            bus=fx_bus[name]
            add(buses[bus],effect_audio(name),on,.67,.23 if name!="thud" else -.16)
            cues.append({"beat":beat["id"],"effect":name,"bus":bus,"seconds":round(on,4)})
        src=beat.get("sourceFootage")
        if src and src.get("keepAudio"):
            clip=out/"gameplay"/(beat["id"]+"-audio.wav")
            clip.parent.mkdir(exist_ok=True,parents=True)
            rate=float(src.get("rate",1))
            atempo=f"atempo={rate}" if rate>=.5 else f"atempo=.5,atempo={2*rate}"
            ff("-ss",src.get("start",0),"-i",src["path"],"-af",atempo,"-t",seconds,
               "-ac",1,"-ar",RATE,"-c:a","pcm_s16le",clip)
            add(buses["gameplay"],samples(clip),start/RATE,.16,-.12)
        prior=spot
    for bus in buses.values():
        tail=min(RATE//2,n)
        bus[-tail:]*=np.linspace(1,0,tail)[:,None]
    voice_sos=butter(2,82,btype="highpass",fs=RATE,output="sos")
    narration=buses["narration"]
    narration[:]=sosfilt(voice_sos,narration,axis=0)
    peak=uniform_filter1d(maximum_filter1d(np.abs(narration[:,0]),701),1101)
    narration*=np.minimum(1,(.36+np.maximum(0,peak-.36)*.47)/np.maximum(.36,peak))[:,None]
    folder=out/"music"
    for name in BUS_NAMES:
        data=buses.get(name)
        if data is None:
            data=np.zeros((n,2),np.float32)
        save(folder/(name+".wav"),data)
    joint=np.zeros((n,2),np.float32)
    effects=np.zeros((n,2),np.float32)
    for name,data in buses.items():
        joint+=data
        if name in {"foley","cartoon","cinematic"}:
            effects+=data
    save(out/"sfx/sfx-stem.wav",effects)
    save(folder/"premaster.wav",joint)
    master(folder/"premaster.wav",folder/"master.wav",folder/"master-measurements.json")
    write(out/"storyboard/audio-cue-sheet.json",{"buses":BUS_NAMES,"effects":cues,
          "music":[{"beat":b["id"],"theme":b["music"],"start":b["startFrame"]/FPS,
                    "ends":(b["startFrame"]+b["frames"])/FPS} for b in timeline["beats"]]})
