"""Create English two-line captions using measured speech windows and audible pauses."""
from math import sqrt
from pathlib import Path
import re
import struct
import wave

from common import FPS, OUT, ROOT, read_json

FRAME_SAMPLES=2000


def groups(text):
    words=text.split()
    rows=[]
    while words:
        fitting=0
        for i in range(1,min(len(words),15)+1):
            if len(" ".join(words[:i]))<=73:
                fitting=i
        hard=max(1,fitting)
        candidate=next((i for i in range(hard,max(4,hard-5)-1,-1)
                        if words[i-1][-1] in ".,!?;"),hard)
        use=hard if len(words)-candidate in (1,2) else candidate
        rows.append(" ".join(words[:use]))
        words=words[use:]
    return rows


def clock(frame):
    ms=round(frame*1000/FPS)
    return f"{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}"


def silence(path):
    with wave.open(str(path),"rb") as stream:
        if stream.getframerate()!=48000 or stream.getsampwidth()!=2 or stream.getnchannels()!=1:
            raise ValueError(f"Expected mono PCM16 at 48 kHz: {path}")
        energy=[]
        while True:
            data=stream.readframes(FRAME_SAMPLES)
            if not data:
                break
            square=sum(value*value for value, in struct.iter_unpack("<h",data))
            energy.append(sqrt(square/(len(data)/2)))
    cutoff=max(125,max(energy)*.032)
    start=None
    pauses=[]
    for i,rms in enumerate(energy):
        if rms<=cutoff and start is None:
            start=i
        if rms>cutoff and start is not None:
            if i-start>=3:
                pauses.append((start+i)//2)
            start=None
    return pauses


def lines(row):
    if len(row)<=42:
        return row
    words=row.split()
    sizes=[len(" ".join(words[:i])) for i in range(1,len(words))]
    split=min(range(1,len(words)),key=lambda i:abs(sizes[i-1]-len(row)/2)
              +(6 if words[i-1].casefold() in {"a","an","the","to","of","my","that","and"} else 0))
    return " ".join(words[:split])+"\n"+" ".join(words[split:])


def cues(plan):
    rows=[]
    for beat in plan["beats"]:
        parts=groups(beat["text"])
        weights=[sum(max(3,len(w.strip(".,!?"))) for w in part.split()) for part in parts]
        pauses=silence(ROOT/beat["path"])
        span=beat["speechFrames"]
        offset=beat["start"]+beat["lead"]
        start=0
        acc=0
        for i,(part,weight) in enumerate(zip(parts,weights)):
            acc+=weight
            stop=round(span*acc/sum(weights))
            if i<len(parts)-1:
                tolerance=17 if re.search(r"[.!?,;]$",part) else 7
                candidate=min((v for v in pauses if v>=start+20 and abs(v-stop)<=tolerance),
                              key=lambda v:abs(v-stop),default=stop)
                stop=min(max(start+16,candidate),span-16*(len(parts)-i-1))
            rows.append((offset+start,offset+stop,lines(part)))
            start=stop
    return rows


def write(plan,target):
    subtitles=cues(plan)
    temporary=target.with_suffix(".partial.srt")
    temporary.write_text("\n".join(f"{i}\n{clock(a)} --> {clock(b)}\n{text}\n"
                                   for i,(a,b,text) in enumerate(subtitles,1)),encoding="utf-8")
    temporary.replace(target)
    return subtitles


if __name__=="__main__":
    model=read_json(OUT/"timeline.json")
    output=OUT/"last-light-relay.en.srt"
    print(f"{len(write(model,output))} English captions written: {output}")
