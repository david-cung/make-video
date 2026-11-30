"""Record beat/sentence takes, benchmark stock voices and lock production to PCM."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from math import ceil
from pathlib import Path
import argparse
import re
import shutil
import sys
import time
import wave

from shared import FPS, RATE, SAMPLES, ROOT, HERE, OUT, WORK, read, write, invoke

sys.path.insert(0,str(HERE.parent/"voice"))
from providers import KokoroProvider, Request, VieNeuProvider

RATES={"panic":1.04,"confidence":1.04,"embarrassment":1.01,"suspicion":1.02,"confusion":.98,
       "remorse":.88,"fear":1.01,"determination":1.0,"relief":.94,"pride":.99}
TAIL={"roof":10,"rock":12,"under":21,"sail":8,"sun":18,"rent":22}


def pcm(path):
    with wave.open(str(path),"rb") as f:
        if (f.getnchannels(),f.getsampwidth(),f.getframerate())!=(1,2,RATE):
            raise ValueError(f"Expected 48 kHz mono PCM16: {path}")
        return f.readframes(f.getnframes())


def wav(path,data):
    path.parent.mkdir(exist_ok=True,parents=True)
    target=path.with_suffix(".partial.wav")
    with wave.open(str(target),"wb") as f:
        f.setparams((1,2,RATE,0,"NONE","not compressed"))
        f.writeframes(data)
    target.replace(path)


def voice(settings,language):
    if language=="en":
        return KokoroProvider({"voiceId":settings["voice"],"dialect":settings["locale"]})
    if language=="vi":
        return VieNeuProvider(settings["providerConfig"])
    raise ValueError("Select en or vi and provide a verified local voice configuration.")


def cues(path,text):
    rh=ROOT/".cache/animation-tools/Rhubarb-Lip-Sync-1.14.0-macOS/rhubarb"
    if not rh.is_file():
        rh=shutil.which("rhubarb")
    if not rh:
        raise ValueError("Rhubarb is required for the illustrated mouth animation.")
    key=sha256(path.read_bytes()+text.encode()).hexdigest()
    cache=WORK/"lip"/(key+".json")
    if not cache.is_file():
        cache.parent.mkdir(exist_ok=True,parents=True)
        transcript=cache.with_suffix(".txt")
        transcript.write_text(text,encoding="utf-8")
        tmp=cache.with_suffix(".partial.json")
        invoke(rh,"-q","--threads",1,"-f","json","-r","pocketSphinx","-d",transcript,"-o",tmp,path)
        tmp.replace(cache)
    return read(cache)["mouthCues"]


def take(provider,beat,rate,index,variant,folder):
    chunks=re.split(r"(?<=[.!?])\s+",beat["narration"].strip())
    track=bytearray()
    timing=[]
    words=[]
    for k,line in enumerate(chunks):
        if not line:
            continue
        speed=max(.8,min(1.19,rate+(0.025 if k==0 and beat.get("effect","")=="urgent" else 0)))
        spoken=line
        for name,pronunciation in beat.get("pronunciations",{}).items():
            spoken=re.sub(r"(?<!\w)"+re.escape(name)+r"(?!\w)",lambda _:pronunciation,spoken,flags=re.IGNORECASE)
        sentence, info=provider.render(Request(spoken,speed,81901+index*13+k))
        piece=pcm(sentence)
        start=len(track)//2
        track.extend(piece)
        end=len(track)//2
        timing.append({"text":line,"startSample":start,"endSample":end})
        tokens=line.split()
        weights=[max(2,len(w.strip(".,!?"))) for w in tokens]
        x=0
        for word,n in zip(tokens,weights):
            a=start+round((end-start)*x/sum(weights))
            x+=n
            b=start+round((end-start)*x/sum(weights))
            words.append({"word":word,"startSample":a,"endSample":b,"method":"estimated within measured sentence"})
        if k<len(chunks)-1:
            pause=(.12 if beat["id"] in {"roof","rock","patch"} and k==len(chunks)-2 else .052)
            if beat["id"]=="under" and k==1:
                pause=.22
            track.extend(bytes(round(pause*RATE)*2))
    path=folder/f"{beat['id']}-{variant}.wav"
    wav(path,track)
    return {"path":str(path),"samples":len(track)//2,"seconds":round(len(track)/2/RATE,4),
            "sentences":timing,"words":words,"rate":rate,"sha256":sha256(track).hexdigest()}


def stamp(seconds):
    m=round(seconds*1000)
    return f"{m//3600000:02}:{m//60000%60:02}:{m//1000%60:02},{m%1000:03}"


def subtitles(data,target):
    rows=[]
    for beat in data["beats"]:
        start=(beat["startFrame"]+beat["leadFrames"])/FPS
        for sentence in beat["selected"]["sentences"]:
            a=start+sentence["startSample"]/RATE
            b=start+sentence["endSample"]/RATE
            rows.append(f"{len(rows)+1}\n{stamp(a)} --> {stamp(b)}\n{sentence['text']}\n")
    target.write_text("\n".join(rows),encoding="utf-8")


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--project",type=Path,default=HERE/"pilot.json")
    p.add_argument("--output",type=Path,default=OUT)
    args=p.parse_args()
    project=read(args.project)
    out=args.output.resolve()
    provider=voice(project["narrator"],project["language"])
    folder=out/"narration"
    benchmarks=[]
    if project["language"]=="en":
        audition={**project["beats"][0],"id":"audition"}
        for preset,locale in ((project["narrator"]["voice"],project["narrator"]["locale"]),("am_michael","en-us"),("bm_george","en-gb")):
            client=provider if preset==project["narrator"]["voice"] else voice({"voice":preset,"locale":locale},"en")
            start=time.monotonic()
            meta=take(client,audition,1,0,preset,folder/"auditions")
            benchmarks.append({"preset":preset,"duration":meta["seconds"],"file":meta["path"],
                               "elapsedThisRun":round(time.monotonic()-start,2),"model":client.identity()})
    timeline=[]
    pos=0
    track=bytearray()
    with ThreadPoolExecutor(max_workers=3) as pool:
        pending=[]
        for i,beat in enumerate(project["beats"]):
            length=len(beat["narration"].split())
            if length<3:
                raise ValueError(f"Narration too short for {beat['id']}")
            rate=beat.get("deliveryRate",RATES.get(beat["emotion"],1.0))
            takes=[take(provider,beat,rate,i,"a",folder/"raw")]
            if beat["id"] in {"roof","rock","under","sail","rent"} or beat.get("alternateTake"):
                takes.append(take(provider,beat,rate*.92,i,"b",folder/"raw"))
            preferred=beat.get("preferredTake","b" if beat["id"] in {"under","rent"} else "a")
            pick=1 if preferred=="b" and len(takes)>1 else 0
            candidate=takes[pick]
            src=Path(candidate["path"])
            dest=folder/"selected"/(beat["id"]+".wav")
            dest.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(src,dest)
            selected=dict(candidate,path=str(dest))
            begin=beat.get("leadFrames",4)
            if type(begin) is not int or not 0<=begin<=FPS*4:
                raise ValueError(f"Invalid narration lead at {beat['id']}.")
            n=ceil(selected["samples"]/SAMPLES)+begin+beat.get("tailFrames",TAIL.get(beat["id"],10))
            item={**beat,"startFrame":pos,"frames":n,"leadFrames":begin,"selected":selected,
                  "takes":takes,"selection":"slower reflection and callback space" if pick else "shorter take with authored delivery rate"}
            timeline.append(item)
            pending.append((item,pool.submit(cues,dest,beat["narration"])) if project["language"]=="en" else (item,None))
            clip=pcm(dest)
            track.extend(bytes(begin*SAMPLES*2))
            track.extend(clip)
            track.extend(bytes((n-begin)*SAMPLES*2-len(clip)))
            pos+=n
            print(f"[VOICE] {beat['id']} {selected['seconds']:.2f}s",flush=True)
        for beat,future in pending:
            beat["mouth"]=future.result() if future else []
    wav(folder/"narration.wav",track)
    model={"title":project["title"],"language":project["language"],"fps":FPS,"frames":pos,"duration":pos/FPS,
           "voice":provider.identity(),"narrator":project["narrator"],"project":project,"beats":timeline,
           "wordAlignment":"Estimated token lengths inside sample-measured synthesized sentences. Mouth motion uses Rhubarb on selected English WAVs."}
    write(folder/"narration-timeline.json",model)
    write(folder/"narration-performance-plan.json",
          [{"id":b["id"],"emotion":b["emotion"],"selection":b["selection"],"takes":b["takes"],
            "performanceRate":b["selected"]["rate"]} for b in timeline])
    write(folder/"word-timestamps.json",[
        {"beat":b["id"],"words":[{**w,"absoluteStart":(b["startFrame"]+b["leadFrames"])/FPS+w["startSample"]/RATE,
                                  "absoluteEnd":(b["startFrame"]+b["leadFrames"])/FPS+w["endSample"]/RATE}
                                 for w in b["selected"]["words"]]} for b in timeline])
    write(folder/"sentence-timestamps.json",[
        {"beat":b["id"],"sentences":[{**s,"absoluteStart":(b["startFrame"]+b["leadFrames"])/FPS+s["startSample"]/RATE,
                                      "absoluteEnd":(b["startFrame"]+b["leadFrames"])/FPS+s["endSample"]/RATE}
                                     for s in b["selected"]["sentences"]]} for b in timeline])
    write(folder/"emotional-beat-timestamps.json",
          [{"beat":b["id"],"emotion":b["emotion"],"start":b["startFrame"]/FPS,
            "end":(b["startFrame"]+b["frames"])/FPS} for b in timeline])
    write(folder/"voice-benchmarks.json",benchmarks)
    subtitles(model,folder/"pilot.srt")
    print(f"[TIMELINE] {pos} frames, {pos/FPS:.3f}s",flush=True)


if __name__=="__main__":
    main()
