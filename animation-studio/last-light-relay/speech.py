"""Record local English narration and time the picture from the actual WAV files."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import math
import os
import shutil
import subprocess
import sys
from pathlib import Path

from captions import write as write_captions
from common import FPS, HERE, ROOT, OUT, WORK, read_json, read_story, save_json
from relay import CAST, play

sys.path.insert(0, str(HERE.parent / "voice"))
from audio import digest
from providers import KokoroProvider, Request

PACE = {"bright": .96, "comic": .99, "urgent": 1.00, "calm": .95, "quiet": .89, "warm": .93}
HOLD = {"bright": .46, "comic": .59, "urgent": .43, "calm": .43, "quiet": .88, "warm": .77}


def align(binary, card, wav):
    path=WORK/"speech-cues"/(digest(wav)+".json")
    if not path.is_file():
        text=path.with_suffix(".txt")
        text.parent.mkdir(parents=True, exist_ok=True)
        text.write_text(card["text"],encoding="utf-8")
        temporary=path.with_suffix(".working.json")
        subprocess.run([str(binary),"-q","--threads","1","-r","pocketSphinx","-d",str(text),"-f","json",
                        "-o",str(temporary),str(wav)],check=True)
        temporary.replace(path)
    return read_json(path)["mouthCues"]


def main():
    story=read_story()
    result=play()
    event_ids={e["id"] for e in result["events"]}
    if any(c["event"]!="-" and c["event"] not in event_ids for c in story):
        raise ValueError("Unknown story event.")
    if any(s not in CAST and s!="Mara" for c in story for s in c["subject"].split(",")):
        raise ValueError("Unknown story character.")
    binary=Path(os.environ.get("RHUBARB_BIN",ROOT/".cache/animation-tools/Rhubarb-Lip-Sync-1.14.0-macOS/rhubarb"))
    if not binary.is_file():
        alternative=shutil.which("rhubarb")
        if not alternative:
            raise FileNotFoundError("Set RHUBARB_BIN or install Rhubarb.")
        binary=Path(alternative)
    model=KokoroProvider({"voiceId":"af_heart","dialect":"en-us"})
    timeline=OUT/"timeline.json"
    prior=read_json(timeline)["beats"] if timeline.is_file() else []
    seeds={b["text"]:b.get("seed",41001+i) for i,b in enumerate(prior)}
    timing, frames = [], 0
    with ThreadPoolExecutor(max_workers=4) as queue:
        pending=[]
        for index,card in enumerate(story):
            line=card["text"]
            seed=seeds.get(line,int.from_bytes(sha256(line.encode()).digest()[:4],"big"))
            path, info=model.render(Request(line,PACE[card["tone"]],seed))
            spoken=math.ceil(info["seconds"]*FPS)
            lead=6 if card["view"]!="chapter" else 11
            tail=HOLD[card["tone"]]+(1.12 if card["view"] in {"chapter","credits"} else 0)
            if index+1<len(story) and story[index+1]["chapter"]!=card["chapter"]:
                tail+=.67
            span=lead+spoken+round(tail*FPS)
            item={**card,"start":frames,"frames":span,"lead":lead,"speechFrames":spoken,
                  "speechSeconds":info["seconds"],"seed":seed,"path":str(path.relative_to(ROOT)),"sha256":info["sha256"]}
            timing.append(item)
            pending.append((item,queue.submit(align,binary,card,path)))
            frames+=span
            print("[VOICE]",card["id"],round(info["seconds"],2),"s",flush=True)
        for item, future in pending:
            item["mouth"]=future.result()
    doc={"title":"The Last Light Relay","fps":FPS,"frames":frames,"seconds":frames/FPS,
         "voice":model.identity(),"voicePreset":"af_heart","chapters":[],
         "simulation":result,"beats":timing}
    for beat in timing:
        if not doc["chapters"] or doc["chapters"][-1]["name"]!=beat["chapter"]:
            doc["chapters"].append({"name":beat["chapter"],"frame":beat["start"]})
    save_json(OUT/"timeline.json",doc)
    save_json(OUT/"relay-log.json",result)
    script=["# The Last Light Relay","", "An original animated retelling of a deterministic gamebook run.",""]
    current=""
    for card in story:
        if current!=card["chapter"]:
            current=card["chapter"]
            script.extend(["## "+current,""])
        script.extend([card["text"],""])
    (OUT/"script.md").write_text("\n".join(script),encoding="utf-8")
    write_captions(doc,OUT/"last-light-relay.en.srt")
    print("[PLAN]",len(story),"beats,",round(frames/FPS,2),"seconds",flush=True)


if __name__=="__main__":
    main()
