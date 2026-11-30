"""Direct replacement takes and build a new mix plan against the v2 edit."""
import hashlib
import math
import os
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "voice"))
from audio import ROOT, digest, ffmpeg, key, read_json, wave_write, write_json
from evaluation import Evaluator
from language import normalize
from prepare import VOICES, WORK, rhubarb
from providers import Request, VieNeuProvider

HERE = Path(__file__).resolve().parent
OUT = ROOT / "output/episode-001"
BASE = OUT / "v2-data"
EDIT = OUT / "audio-edit-data"
RUN = WORK / "audio-edit"
RATE = 48_000


def read_clip(path, pace=1):
    result = ffmpeg("-i", path, "-vn", "-ac", 1, "-ar", RATE, "-af", f"atempo={pace:.6f}",
                    "-f", "f32le", "-", capture_output=True)
    return np.frombuffer(result.stdout, dtype="<f4").copy()


def shorten_padding(pcm):
    step = RATE // 100
    blocks = pcm[:len(pcm) // step * step].reshape(-1, step)
    rms = np.sqrt(np.mean(blocks**2, axis=1))
    voiced = np.flatnonzero(rms > max(.0016, float(rms.max()) * .018))
    if not len(voiced):
        return pcm
    # Keep room for unvoiced consonants and the tail of each read.
    return pcm[max(0, voiced[0] - 4)*step:min(len(pcm), (voiced[-1]+8)*step)]


def voice_take(line, guide, fps, provider, evaluator, binary):
    text = normalize(line["text"], "southern", {"Alo": "a lô"})
    marker = guide.get("through")
    if marker:
        first, found, second = text.partition(marker)
        if not found or not second.strip():
            raise ValueError(f"Invalid dialogue break {marker!r} in {line['id']}")
        clauses = [first+found, second.strip()]
    else:
        clauses = [text]
    if len(clauses) != len(guide["rates"]):
        raise ValueError(f"Each clause needs a pace in {line['id']}")
    available = math.floor(guide["latestEnd"] * fps) - line["start"]
    budget = available / fps
    if budget < .2:
        raise ValueError(f"No space for {line['id']}")
    seed = int(hashlib.sha256(line["id"].encode()).hexdigest()[:7], 16)
    options = []
    direction_id = key([line["sha256"], guide])[:10]
    for take, (change, temperature) in enumerate([(0,.72),(.045,.83),(-.035,.64)], 1):
        tracks = []
        for i, (clause, rate) in enumerate(zip(clauses, guide["rates"])):
            path, _ = provider.render(Request(clause.strip(), rate+change, seed+take*5+i, temperature))
            if i:
                tracks.append(np.zeros(round(guide["pauseMs"]/1000*RATE), dtype=np.float32))
            tracks.append(shorten_padding(read_clip(path)))
        pcm = np.concatenate(tracks)
        staged = RUN / f"{line['id']}-{direction_id}-take-{take}.wav"
        wave_write(staged, pcm, RATE)
        speed = max(1, len(pcm)/RATE/max(.15, budget-.05))
        if speed > 1.25:
            continue
        if speed > 1:
            pcm = read_clip(staged,speed)
            wave_write(staged,pcm,RATE)
        seconds = len(pcm)/RATE
        if math.ceil(seconds*fps)>available:
            continue
        result = evaluator.measure(staged,text,"southern")
        score = result["cer"] + .4*len(result["artifactFlags"]) + (speed-1)*.19
        options.append((score,staged,result,seconds))
    if not options:
        print(f"[VOICE] Original fallback: no alternate fits {line['id']}",flush=True)
        return line
    _, path, metrics, seconds = min(options,key=lambda item:item[0])
    base_cer = line["objective"]["cer"]
    if metrics["cer"] > max(.34,base_cer+.16):
        print(f"[VOICE] Original fallback: uncertain words for {line['id']}",flush=True)
        return line
    source = rhubarb({"id":line["id"],"audio":str(path.relative_to(ROOT)),"sha256":digest(path)}, binary)
    span = math.ceil(seconds*fps)
    mouth = [{"start":max(0,min(span,round(c["start"]*fps))),
              "end":max(0,min(span,round(c["end"]*fps))), "value":c["value"]} for c in source["mouth"]]
    mouth = [c for c in mouth if c["start"]<c["end"]]
    if not any(c["value"]!="X" for c in mouth):
        raise ValueError(f"Replacement has no visemes for {line['id']}")
    print(f"[VOICE] {line['id']} {seconds:.2f}s, CER {base_cer:.2f} → {metrics['cer']:.2f}",flush=True)
    return {**line,"audio":source["audio"],"sha256":source["sha256"],"duration":seconds,"end":line["start"]+span,
            "mouth":mouth,"attempts":3,"selection":"directed-stock-preset","intent":guide["intent"],
            "objective":{"asr":metrics["transcript"],"wer":metrics["wer"],"cer":metrics["cer"],"flags":metrics["artifactFlags"]}}


def music_segment(cue, start, end, gain, fade, fps):
    length=end-start
    return {**cue,"start":start,"duration":length,"sourceIn":cue.get("sourceIn",0)+start-cue["start"],
            "frame":cue["frame"]+round((start-cue["start"])*fps),
            "gainDb":gain,"fadeIn":min(fade[0],length/3),"fadeOut":min(fade[1],length/3)}


def rework_music(scene, sound, hold, fps):
    original=sound["music"][0]
    gain=original["gainDb"] - (3 if scene["number"]!=12 else 0)
    start,end=original["start"],original["start"]+original["duration"]
    if scene["number"]==12:
        # Give the headset its own perspective. Let it bloom after the click, then sit behind the reply.
        perspective = start+16/fps
        return [music_segment({**original,"lowpassHz":4400},start,perspective,-9,(.045,.09),fps),
                music_segment(original,perspective,end,-15,(.09,.45),fps)]
    if hold:
        a,b=(round(t*fps)/fps for t in hold)
        return [music_segment(original,left,right,level,fade,fps) for left,right,level,fade in (
            (start,a,gain,(.30,.17)), (a,b,gain-11,(.12,.12)), (b,end,gain,(.20,.42))) if right>left]
    return [{**original,"gainDb":gain}]


def stamp(frame,fps):
    ms=round(frame/fps*1000)
    return f"{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}"


def main():
    from vieneu import Vieneu

    config=read_json(HERE/"audio-direction.json")
    timeline=read_json(BASE/"animation-timeline.json")
    dialogue=read_json(BASE/"dialogue-timeline.json")
    audio=read_json(BASE/"audio-cue-sheet.json")
    available={line["id"] for scene in timeline["scenes"] for line in scene["lines"]}
    if (set(config["takes"])|set(config["starts"]))-available:
        raise ValueError("An authored voice edit does not match the v2 timeline.")
    fps=timeline["fps"]
    binary=Path(os.environ.get("RHUBARB_BIN", ROOT/".cache/animation-tools/Rhubarb-Lip-Sync-1.14.0-macOS/rhubarb"))
    evaluator=Evaluator()
    model=Vieneu(mode="v3turbo",backend="onnx",threads=3)
    providers={}
    for voice in VOICES.values():
        provider=VieNeuProvider({"voiceId":voice["preset"],"mode":"v3turbo"})
        provider.engine=model
        providers[voice["id"]]=provider
    retakes, shifted, pictures, srt = [], [], [], []
    for scene, voices, sound in zip(timeline["scenes"],dialogue["scenes"],audio["scenes"],strict=True):
        prior=scene["lines"]
        if len(prior)!=len(sound["narration"]):
            raise ValueError("Speech automation no longer matches v2.")
        updated=[]
        for line in prior:
            item=line
            if line["id"] in config["starts"]:
                start=round(config["starts"][line["id"]]*fps)
                item={**item,"start":start,"end":start+line["end"]-line["start"]}
                shifted.append({"id":item["id"],"before":line["start"]/fps,"after":start/fps})
            if line["id"] in config["takes"]:
                item=voice_take(item,config["takes"][line["id"]],fps,providers[line["actor"]],evaluator,binary)
                if item["sha256"]!=line["sha256"]:
                    retakes.append({"id":item["id"],"cerBefore":line["objective"]["cer"],
                                    "cerAfter":item["objective"]["cer"],"intention":item["intent"]})
            updated.append(item)
        for a,b in zip(updated,updated[1:]):
            if a["end"]>b["start"] and not (a["turn"]==b["turn"] and a["actor"]!=b["actor"]):
                raise ValueError(f"Overlapping solo dialogue: {a['id']} and {b['id']}")
        if any(not 0<=line["start"]<line["end"]<=scene["frames"] for line in updated):
            raise ValueError(f"Dialogue exceeds {scene['id']}")
        shot_changes=config["shots"].get(scene["id"],{})
        if shot_changes:
            for index,shot in enumerate(scene["shots"]):
                if shot["id"] in shot_changes:
                    if index==0:
                        raise ValueError("Cannot move the first shot.")
                    shot["start"]=round(shot_changes[shot["id"]]*fps)
                    scene["shots"][index-1]["end"]=shot["start"]
            if any(shot["start"]>=shot["end"] for shot in scene["shots"]):
                raise ValueError("An audio-motivated cut has no duration.")
        if updated!=prior or shot_changes:
            pictures.append(scene["id"])
        scene["lines"]=updated
        for cap in scene["captions"]:
            assert any(l["turn"]==cap["turn"] and l["text"]==cap["text"] for l in prior), cap
            group=[l for l in updated if l["turn"]==cap["turn"] and l["text"]==cap["text"]]
            cap["start"],cap["end"]=min(l["start"] for l in group),max(l["end"] for l in group)
            srt.append((cap["text"],scene["startFrame"]+cap["start"],scene["startFrame"]+cap["end"]))
        voices.update(lines=updated,captions=scene["captions"])
        sound["narration"]=[{**cue,"path":line["audio"],"start":line["start"]/fps,"duration":line["duration"],
                             "frame":scene["startFrame"]+line["start"]} for cue,line in zip(sound["narration"],updated,strict=True)]
        sound["music"]=rework_music(scene,sound,config["scoreHolds"].get(scene["id"]),fps)
        sound["ambience"]=[{**cue,"gainDb":cue["gainDb"]-4} for cue in sound["ambience"]]
        if scene["number"]==16:
            for cue in sound["effects"]:
                if cue["path"].endswith("/crowd.wav"):
                    cue["start"]=13.50
                    cue["frame"]=scene["startFrame"]+round(cue["start"]*fps)
        sound["ducking"]={"musicDb":-7,"effectsDb":-4}
        sound["dialogueFilter"]=("highpass=f=76,equalizer=f=300:t=o:w=1.2:g=-2.4,"
                                 "equalizer=f=2500:t=o:w=1.4:g=1.6,"
                                 "acompressor=threshold=0.13:ratio=2.25:attack=11:release=92:makeup=1.12")
    for name,data in (("animation-timeline",timeline),("dialogue-timeline",dialogue),("audio-cue-sheet",audio)):
        write_json(EDIT/(name+".json"),data)
    write_json(EDIT/"changes.json",{"pictureScenes":pictures,"retakes":retakes,"shifted":shifted,
                                   "referenceUsage":"editorial and rhythm analysis of the supplied video; no samples in mix"})
    subtitle="\n".join(f"{i}\n{stamp(a,fps)} --> {stamp(b,fps)}\n{text}\n" for i,(text,a,b) in enumerate(srt,1))
    (EDIT/"episode-001-audio-v3.srt").write_text(subtitle,encoding="utf-8")
    print(f"Prepared {len(retakes)} replacement lines and {len(pictures)} scenes for re-render.",flush=True)


if __name__=="__main__":
    main()
