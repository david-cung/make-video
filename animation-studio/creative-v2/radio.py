"""Prepare measured baseline and directed reads. The picture gate is separate."""
from pathlib import Path
import math
import os
import sys

import numpy as np
from scipy.signal import butter, sosfilt

from benchmark import LocalVoices

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "episode-001"))
from prepare import rhubarb
from audio import ROOT, digest, read_json, wave_write, write_json
from evaluation import Evaluator
from language import normalize
from providers import Request

FOLDER=Path(__file__).resolve().parent
OUT=ROOT/"output/creative-v2"
WORK=ROOT/".cache/creative-v2"
FPS=24
RATE=48000
INCUMBENT={"teo":"Adam","ba-tu":"Mỹ Duyên","anh-ba":"Đức Trí","to-truong":"Thái Sơn"}
DIRECTED_ORDER={"teo":["Đức Trí","Minh Triết"],"ba-tu":["Kim Thanh","Thục Đoan"],
                "anh-ba":["Thái Sơn","Adam"],"to-truong":["Minh Triết","Đức Trí"]}


def casting(report):
    chosen={}
    for role, incumbent in INCUMBENT.items():
        rows={row["voice"]:row["aggregate"]["CER"] for row in report["casting"] if row["role"]==role}
        # Preserve role direction. When comparable alternatives remain, prefer the tested first choice.
        chosen[role]=next((voice for voice in DIRECTED_ORDER[role] if rows[voice]<=max(.23,rows[incumbent]+.06)),incumbent)
    return chosen


def take(beat, provider, voice, role, index, evaluator, binary):
    direct=role=="directed"
    speech=normalize(beat["text"],"southern")
    rate=beat["pace"] if direct else (1.06 if beat["actor"]=="teo" else 1.03)
    requests=[]
    for number in range(beat.get("takes",1) if direct else 1):
        change=(0,.045,-.035)[number]
        req=Request(speech,round(rate+change,3),19000+index*37+number,(.72,.83,.64)[number] if direct else .72,
                    beat.get("pauseAfter","") if direct else "",beat["pauseMs"] if direct else 0,
                    beat["emphasis"] if direct else "")
        path,_=provider.render(req)
        metric=evaluator.measure(path,speech,"southern")
        score=metric["cer"]+.25*len(metric["artifactFlags"])+.025*number
        requests.append((score,number,metric,path))
    _,number,metric,path=min(requests,key=lambda row:row[0])
    info=rhubarb({"id":role+"-"+beat["id"],"audio":str(path.relative_to(ROOT)),"sha256":digest(path)},binary)
    span=math.ceil(metric["duration"]*FPS)
    mouth=[]
    for cue in info["mouth"]:
        start=max(0,min(span,round(cue["start"]*FPS)))
        end=max(0,min(span,round(cue["end"]*FPS)))
        if end>start:
            mouth.append({"start":start,"end":end,"value":cue["value"]})
    return {"audio":info["audio"],"sha256":info["sha256"],"voice":voice,"seconds":metric["duration"],
            "frames":span,"mouth":mouth,"selected":number+1,"selectionStatus":"provisional",
            "attempts":[{"number":i+1,"audio":str(wav.relative_to(ROOT)),"cer":stats["cer"],
                         "wer":stats["wer"],"flags":stats["artifactFlags"]} for _,i,stats,wav in requests]}


def foley():
    generator=np.random.default_rng(287)
    for name,length in (("seal",.29),("pour",2.26),("counter",.24),("paper",.47)):
        t=np.arange(round(length*RATE))/RATE
        noise=generator.normal(0,1,len(t))
        if name=="pour":
            fizz=sosfilt(butter(3,[410,3800],btype="bandpass",fs=RATE,output="sos"),noise)
            envelope=np.clip(t/.12,0,1)*np.clip((length-t)/.28,0,1)
            pulse=(.72+.16*np.sin(2*np.pi*15*t)+.12*np.sin(2*np.pi*31*t))
            audio=.13*fizz*envelope*pulse+.021*np.sin(2*np.pi*(114*t+13*t*t))*envelope
        else:
            hz={"seal":310,"counter":156,"paper":542}[name]
            decay=np.clip(t/.008,0,1)*np.exp(-22*t if name!="paper" else -8*t)
            audio=decay*(.32*np.sin(2*np.pi*hz*t)+.12*noise)
        wave_write(WORK/(name+".wav"),audio,RATE)


def main():
    source=read_json(FOLDER/"story.json")
    chosen=casting(read_json(OUT/"voice-benchmark.json"))
    engine,evaluator=LocalVoices(),Evaluator()
    binary=Path(os.environ.get("RHUBARB_BIN", ROOT/".cache/animation-tools/Rhubarb-Lip-Sync-1.14.0-macOS/rhubarb"))
    providers={kind:{actor:engine.provider("v3turbo",voice) for actor,voice in cast.items() if actor in {"teo","ba-tu"}}
               for kind,cast in (("baseline",INCUMBENT),("directed",chosen))}
    ids={beat["id"] for beat in source["beats"]}
    if len(ids)!=len(source["beats"]):
        raise ValueError("Beat IDs must be unique.")
    cursor=round(.4*FPS)
    completed=[]
    for index,beat in enumerate(source["beats"]):
        if "text" in beat:
            clips={kind:take(beat,items[beat["actor"]],(INCUMBENT if kind=="baseline" else chosen)[beat["actor"]],kind,index,evaluator,binary)
                   for kind,items in providers.items()}
            span=max(clip["frames"] for clip in clips.values())
            item={**beat,"start":cursor,"end":cursor+span,"takesByVersion":clips}
            cursor=item["end"]+round(beat["response"]*FPS)
            print("[READ]",beat["id"],f"{span/FPS:.2f}s",flush=True)
        else:
            item={**beat,"start":cursor,"end":cursor+round(beat["seconds"]*FPS)}
            cursor=item["end"]
        completed.append(item)
    if not 30*FPS<=cursor<=60*FPS:
        raise ValueError(f"Measured script spans {cursor/FPS:.2f}s. Revise an action or line to fit 30–60s.")
    foley()
    write_json(OUT/"pilot-plan.json",{"title":source["title"],"sourceHash":digest(FOLDER/"story.json"),
                                     "frames":cursor,"fps":FPS,"beats":completed,
                                     "baselineCast":INCUMBENT,"provisionalCast":chosen})
    print("[PLAN]",cursor/FPS,"seconds",chosen,flush=True)


if __name__=="__main__":
    main()
