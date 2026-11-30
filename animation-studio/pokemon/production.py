"""Compile the fictional pilot, import evidence, and bind game events to narration."""
from collections import defaultdict
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

HERE=Path(__file__).resolve().parent
STORY=HERE.parent/"storytelling"
sys.path.insert(0,str(STORY))
from shared import FPS, ROOT, ff, probe, read, write, digest
from media import ingest as index_video, validate_clip
from knowledge import load
from challenge import Challenge
from battle import pilot_battle

OUT=ROOT/"output/pokemon-studio"
WORK=ROOT/".cache/pokemon-studio"
PILOT=HERE/"pilot.json"
DEFAULT_RULES={"levelCap":15,"noBagItems":True}
SAFE_ID=re.compile(r"[a-z0-9-]+\Z")
PERSONALITIES={
 "clip":{"species":"mudkip","nickname":"Clip","personality":["eager","bold","impatient"],
         "relationship":"Mica mistakes his initiative for a complete strategy.",
         "strength":"Quick commitment and Water Gun.","weakness":"He cannot win the whole gym alone.",
         "runningJoke":"Every reckless move gets entered under initiative.",
         "development":"Trust means taking him off the field in time."},
 "receipt":{"species":"shroomish","nickname":"Receipt","personality":["patient","observant","steadfast"],
            "relationship":"Mica finally listens to the second teammate.",
            "strength":"Absorb recovers health while dealing damage.","weakness":"Lower speed makes each reply count.",
            "runningJoke":"She keeps the paperwork that proves who did the work.",
            "development":"The least flashy introduction gets the deciding turn."},
}
EVENT_CUES={
 "cold":[("replay","nosepass-rock-one",.47)],
 "geodude":[("battle","geodude-a-hit",.28),("battle","geodude-b-hit",.57)],
 "nosepass":[("battle","nosepass-hit-one",.17),("battle","nosepass-rock-one",.34),
             ("battle","nosepass-rock-two",.50),("battle","nosepass-hit-two",.62),("battle","nosepass-berry",.77)],
 "switch":[("battle","switch-receipt",.48),("battle","rock-on-receipt",.70)],
 "absorb":[("battle","rock-reply-1",.08),("battle","absorb-one",.20),("battle","rock-reply-2",.35),
           ("battle","absorb-2",.44),("battle","rock-reply-3",.56),("battle","absorb-3",.67),("battle","finish",.85)],
}


def claim(kind,key,**fields):
    return {"id":key,"kind":kind,**fields}


def fictional_run(db):
    c=Challenge(db,DEFAULT_RULES)
    entries=[
      claim("rules","start-rules"),
      claim("starter","starter",member="clip",species="mudkip",level=5,nickname="Clip"),
      claim("balls","got-balls",source="Fictional setup before eligible encounters"),
      claim("encounter","route101",area="route-101",species="poochyena",level=2),
      claim("run","route101-run",area="route-101"),
      claim("encounter","route101-repeat",area="route-101",species="poochyena",level=3),
      claim("run","route101-repeat-run",area="route-101"),
      claim("encounter","woods",area="petalburg-woods",species="shroomish",level=5),
      claim("caught","capture",area="petalburg-woods",member="receipt",nickname="Receipt"),
      claim("level","train-clip",member="clip",level=14,learned=["water-gun"]),
      claim("level","train-receipt",member="receipt",level=14,learned=["absorb"]),
      claim("gym","rustboro",leader="roxanne",player="clip"),
    ]
    for e in entries:
        c.event(e)
    initial,rows,clip,receipt,nose=pilot_battle(db,0)
    if not clip["hp"] or not receipt["hp"] or nose["hp"] or not rows[-1]["kind"]=="victory":
        raise ValueError("The recorded demo is inconsistent with the authored outcome.")
    for e in rows:
        kind=e["kind"]
        if kind=="switch":
            c.event(claim("switch",e["id"],member=e["player"]["id"],turn=e["turn"]))
        elif kind=="entrance":
            c.event(claim("gym",e["id"],opponent=e["opponent"]["species"],player=e["player"]["id"]))
        elif kind=="victory":
            c.event(claim("victory",e["id"],player=e["player"]["id"]))
        else:
            c.event(claim(kind,e["id"],battleTurn=e["turn"]))
    c.event(claim("badge","badge",badge="stone"))
    compiled=c.export()
    compiled.update(simulation=True,source="Fictional Emerald Nuzlocke scenario",
      modeledEvents={"captures":"Authored hypothetical encounters and catch decisions.",
                     "battle":"Seeded rolls on the recorded user/opponent choices; no full game AI or ROM random generator."})
    battle={"game":"emerald","generation":3,"battle":"roxanne","status":"fictional_model",
            "seed":0,"rules":{"topology":"Singles, held Oran Berry, no weather or field buffs, no full trainer AI",
            "damageRoll":"Uniform illustrative Gen III range 85–100%; no ROM PRNG replication.",
            "actorChoices":"Predetermined move selections; the seeded model computes accuracy, critical rolls, HP and recovery.",
            "nature":"Roxanne IV presets and name-based Generation III nature calculation. Player neutral natures and authored IVs/EVs."},
            "initial":initial,"actions":rows,"final":{"clip":clip,"receipt":receipt,"opponent":nose}}
    return compiled,battle


def imported_run(db,source,out):
    data=read(source)
    if data.get("game")!="emerald" or data.get("generation")!=3 or not data.get("origin"):
        raise ValueError("Include the Emerald generation and an evidence origin in the imported log.")
    c=Challenge(db,data.get("rules",{}))
    metadata=[]
    for row in data.get("files",[]):
        path=Path(row["path"]).expanduser().resolve(strict=True)
        if not row.get("rights") or not row.get("provenance"):
            raise ValueError("Each recording, screenshot or save metadata file needs rights and source.")
        metadata.append({"path":str(path),"rights":row["rights"],"provenance":row["provenance"],"sha256":digest(path)})
    rows=data["events"]
    preceding=-1.0
    for row in rows:
        at=float(row["seconds"])
        if not preceding<=at or not at>=0:
            raise ValueError("Imported events must be timestamped in chronological order.")
        preceding=at
        ref=row.get("sourceFile")
        if ref is not None and (type(ref) is not int or not 0<=ref<len(metadata)):
            raise ValueError("Event references missing source evidence.")
        if row["kind"]=="battle-move":
            slug=row.get("move")
            if slug not in db["moves"]:
                raise ValueError(f"Move {slug} is outside the verified Emerald registry.")
            verified=db["moves"][slug]
            if row.get("element",verified["type"])!=verified["type"]:
                raise ValueError("Logged move type conflicts with Emerald evidence.")
            for key in ("actorBefore","actorAfter","before","after"):
                state=row.get(key)
                if state and (state["species"] not in db["species"] or not 0<=state["hp"]<=state["maxHP"]):
                    raise ValueError(f"Invalid battle snapshot: {key}")
            if row.get("before") and row.get("after") and row.get("hit") and "damage" in row:
                if row["before"]["hp"]-row["after"]["hp"]!=row["damage"]:
                    raise ValueError("Damage and HP snapshots conflict.")
        c.event(row)
    result=c.export()
    result.update(simulation=False,origin=data["origin"],sourceLog=str(source.resolve()),
                  sourceSha256=digest(source),files=metadata,
                  validationScope="Validates challenge decisions, ordering and supported version facts. Supplied outcomes remain attributed to the log.")
    write(out/"gameplay/game-event-timeline.json",result)
    return result


def prepare(out,project_path=PILOT,source_log=None):
    registry=load()
    meta=read(project_path)
    if (meta["game"],meta["generation"],meta["region"])!=("emerald",3,"hoenn"):
        raise ValueError("Choose the Emerald/Hoenn dataset for this mode.")
    real=not meta.get("fictional")
    if real:
        if not source_log:
            raise ValueError("A recorded story needs an authorized versioned source log.")
        runs=imported_run(registry,source_log,out)
        battle={"game":"emerald","generation":3,"status":"attributed_source_log",
                "actions":[e for e in runs["events"] if e["kind"] in
                {"battle-move","item-trigger","switch","faint","victory","defeat"}]}
    else:
        runs,battle=fictional_run(registry)
    markers={x["id"]:x for x in runs["events"]}
    actions={x["id"]:x for x in battle["actions"]}
    allowed={r["path"]:r for r in runs.get("files",[])}
    write(out/"storyboard/authored-project.json",meta)
    ids=set()
    for b in meta["beats"]:
        if not SAFE_ID.fullmatch(b["id"]) or b["id"] in ids:
            raise ValueError("Beat IDs must be safe and unique.")
        ids.add(b["id"])
        missing=[k for k in b["evidence"] if k not in markers and k not in actions]
        if missing or not b["evidence"]:
            raise ValueError(f"Missing evidence for {b['id']}: {missing}")
        clip=b.get("sourceFootage")
        if clip:
            path=str(Path(clip["path"]).resolve())
            if path not in allowed or digest(path)!=allowed[path]["sha256"] or clip.get("rights")!=allowed[path]["rights"]:
                raise ValueError(f"Shot source must match the attributed file and rights in the log: {path}")
        if real and (b.get("style") in {"battle","arena","reaction"}) and not clip:
            raise ValueError("Use evidence-backed footage for a recorded battle or change to an authored trainer insert.")
    team={}
    for k,v in runs["team"].items():
        editorial=(PERSONALITIES.get(k,{}) if not real else meta.get("characterProfiles",{}).get(k,{}))
        team[k]={**v,**editorial,
                 "importantBattleHistory":[x["id"] for x in battle["actions"] if
                       any(x.get(field,{}).get("id")==k for field in ("actorBefore","player","before"))]}
    write(out/"pokemon-data/emerald-knowledge.json",registry)
    write(out/"pokemon-data/nuzlocke-rules.json",{"standard":["First eligible wild encounter per area",
          "Fainted teammates remain unavailable","Assign a nickname on capture"],
          "startCondition":"After the trainer obtains Poké Balls, starter exempt from wild limit.",
          "configuration":runs["initialRules"],"documentedChanges":[e for e in runs["events"] if e["kind"]=="rule-change"]})
    write(out/"pokemon-data/pokemon-team-registry.json",{"game":"emerald","editorialPersonalities":True,"team":team})
    write(out/"gameplay/game-event-timeline.json",runs)
    write(out/"battle-animation/battle-timeline.json",battle)
    lines=["# "+meta["title"],"","> "+("Attributed Emerald challenge log." if real else
          "Fictional Nuzlocke-inspired Emerald adventure. No gameplay recording."),""]
    for b in meta["beats"]:
        lines.extend((f"## {b['id'].replace('-',' ').title()}","",b["narration"],""))
    out.joinpath("reports").mkdir(parents=True,exist_ok=True)
    (out/"reports/story-script.md").write_text("\n".join(lines)+"\n")
    return meta,runs,battle


def timed(out):
    plan=read(out/"narration/narration-timeline.json")
    authored=read(out/"storyboard/authored-project.json")
    by_id={b["id"]:b for b in authored["beats"]}
    for measured in plan["beats"]:
        original=by_id[measured["id"]]
        if measured["narration"]!=original["narration"]:
            raise ValueError("Narration must be regenerated after a script change.")
        measured.update(original)
    run=read(out/"gameplay/game-event-timeline.json")
    fight=read(out/"battle-animation/battle-timeline.json")
    actions={e["id"]:e for e in fight["actions"]}
    history={e["id"]:e for e in run["events"]}
    if not authored.get("fictional"):
        shots=[]
        for b in plan["beats"]:
            event=history[b["evidence"][-1]]
            b["fictional"]=False
            b["renderer"]="pokemon"
            b["style"]="recorded" if b.get("sourceFootage") else "recorded-narrator"
            b["pokemon"]={"cues":[],"team":event["team"],"badges":event["badges"]}
            if b.get("sourceFootage"):
                validate_clip(b["sourceFootage"],b["frames"]/FPS)
            shots.append({"id":b["id"],"startFrame":b["startFrame"],"frames":b["frames"],
                          "evidence":b["evidence"],"sourceFootage":b.get("sourceFootage")})
        write(out/"storyboard/storyboard.json",{"game":"emerald","fictional":False,"shots":shots,"fps":FPS})
        return plan
    db=load()
    base=deepcopy(fight["initial"])
    shots=[]
    game_cues=[]
    for beat in plan["beats"]:
        key=beat["id"]
        try:
            event=history[beat["evidence"][-1]]
        except KeyError:
            event=next((history[ev] for ev in reversed(beat["evidence"]) if ev in history),{})
        cue_rows=[{"fraction":f,"event":actions[k],"replay":mode=="replay","frame":beat["startFrame"]+round(beat["frames"]*f)}
                  for mode,k,f in EVENT_CUES.get(key,())]
        game_cues.extend({"shot":key,"event":q["event"]["id"],"frame":q["frame"],"replay":q["replay"]} for q in cue_rows)
        beat["pokemon"]={"startState":deepcopy(base),"cues":cue_rows,
                         "team":event.get("team",{}),"badges":event.get("badges",[])}
        if key=="geodude":
            beat["pokemon"]["opponent"]=fight["initial"]["opponents"][0]
        if key in {"cold","nosepass","switch","absorb"}:
            beat["pokemon"]["opponent"]=deepcopy(base["opponents"][2])
            if key=="cold":
                beat["pokemon"]["startState"]["clip"]=actions["nosepass-rock-one"]["before"]
                beat["pokemon"]["opponent"]=actions["nosepass-rock-one"]["actorBefore"]
        for cue in cue_rows:
            e=cue["event"]
            if cue["replay"]:
                continue
            for v in ("actorAfter","after","player","opponent"):
                if v not in e:
                    continue
                m=e[v]
                if m["id"] in {"clip","receipt"}:
                    base[m["id"]]=m
                elif m["id"].startswith("roxanne-"):
                    base["opponents"][int(m["id"].split("-")[1])-1]=m
        if key=="geodude":
            beat["pokemon"]["secondOpponent"]=fight["initial"]["opponents"][1]
        beat["pokemon"]["facts"]={s:{k:f[k] for k in ("name","types","abilities")}
               for s,f in db["species"].items() if s in {"mudkip","shroomish","geodude","nosepass","poochyena"}}
        beat["effects"]=stage_effects(beat)
        shots.append({"id":key,"visual":beat["visual"],"shot":beat["style"],"startFrame":beat["startFrame"],
          "frames":beat["frames"],"narration":beat["narration"],"team":beat["pokemon"]["team"],
          "evidence":beat["evidence"],"gameEffects":[{"event":q["event"]["id"],"frame":q["frame"]} for q in cue_rows]})
    write(out/"storyboard/storyboard.json",{"game":"emerald","generation":3,"fictional":True,
                    "fps":FPS,"duration":plan["duration"],"shots":shots})
    write(out/"battle-animation/picture-cues.json",game_cues)
    return plan


def stage_effects(beat):
    effects={"rules":[["tick",.19],["tick",.42],["tick",.64]],
     "starter":[["clack",.24],["ribbon",.72]],"wrong-turn":[["grass",.14],["wrong",.53],["footstep",.71]],
     "receipt":[["grass",.14],["catch",.41],["chime",.75]],"training":[["footstep",.23],["footstep",.48]],
     "checklist":[["ribbon",.23],["tick",.54],["wrong",.88]]}
    result=deepcopy(effects.get(beat["id"],[]))
    for row in beat["pokemon"]["cues"]:
        event=row["event"]
        at=row["fraction"]
        typ=event["kind"]
        if typ=="switch":
            result.append(["cloth",at])
        elif typ=="victory":
            result.append(["chime",at])
        elif typ=="item-trigger":
            result.append(["catch",at])
        elif event.get("hit"):
            result.extend([[{"water":"water","rock":"stone","grass":"leaf"}.get(event["element"],"rush"),max(.02,at-.037)],
                           ["thud",at]])
        else:
            result.append(["rush",at])
    return result
