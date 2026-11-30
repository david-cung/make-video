"""Upgrade the existing Emerald mode with source-art-only production rendering."""
import subprocess
import wave

from production import ROOT, HERE, fictional_run, load
from shared import FPS, RATE, digest, read, write
from quality_assets import MODEL_ROLES, SPECIES, prepare_originals, validate_cast
from soundtrack import FOLEY, melody, place, sounds
from verify import verify, verify_file
from mix import make_mix
import render

OUT=ROOT/"output/pokemon-quality-upgrade"
LEGACY=ROOT/"output/pokemon-studio"
PREVIEW_NAMES=("pokemon-character-test","pokemon-encounter-test","pokemon-battle-test")
FULL={s:set(MODEL_ROLES) for s in SPECIES}
DEMO_CAST={
    "mudkip":{"three-quarter-neutral","three-quarter-happy","three-quarter-confused","three-quarter-scared",
              "side-neutral","side-attack","side-battle-ready","side-damage"},
    "poochyena":{"side-neutral","three-quarter-confused","side-attack"},
    "nosepass":{"side-battle-ready","side-attack"},
    "shroomish":{"side-battle-ready"},
}
PROJECT=HERE/"quality-demo.json"
PLATES=("research-porch","coastal-grass","stone-hall")
STAGING={
 "meet-clip": ("Starter introduction",["mica","mudkip"],["kneel","double-take","grin"],
    ["neutral","surprised","amused"],"Clip noses the board and takes it. Hold Mica's explanation until the bite lands.",
    "low two-shot, then eye-level close-up", "Move from Mica on the left to Clip under the warm window light.",
    "Distinct authored cutouts, held reaction, recoil and scrapbook prop overlay",
    "adventure", [("clack","bite",0),("tick","hold",0)]),
 "wrong-button": ("Encounter with a failed catch opportunity",["mica","mudkip","poochyena"],
    ["run","double-take","disappointed"],["alert","shock","dry disbelief"],
    "Grass bends where Poochyena enters. Mica reaches for Bag, hits Run and sees the path empty.",
    "ground-level side view, brief button insert, return to the path", "A diagonal path carries Poochyena's movement away from Mica.",
    "Foreground grass, transparent character action, abrupt interface insert and dust",
    "comedy",[("grass","emerge",0),("wrong","wrong",0),("footstep","flee",0)]),
 "rock-tomb": ("Flash-forward payoff at Rustboro Gym",["mica","mudkip","nosepass","shroomish"],
    ["shield","double-take"],["worry","decision"],"Nosepass launches Rock Tomb. Clip staggers; Mica switches to Receipt.",
    "wide across a diagonally staged hall, tighter impact insert, return to wide",
    "Opponents face across the floor; Mica's hands and Clip's reaction stay in the cut.",
    "Wind-up and impact keyframes, rock trajectory, shake, recoil, dust and switched cutout",
    "suspense",[("stone","wind-up",3),("thud","impact",0),("cloth","switch",0)]),
}


def archive_previous(out):
    folder=out/"reports/source"
    folder.mkdir(parents=True,exist_ok=True)
    inputs={"script":LEGACY/"reports/story-script.md","storyboard":LEGACY/"storyboard/storyboard.json",
            "video":LEGACY/"previews/full-animatic.mp4"}
    paths={}
    for key in ("script","storyboard"):
        path=inputs[key]
        target=folder/path.name
        target.write_bytes(path.read_bytes())
        paths[key]={"file":str(target.relative_to(out)),"sha256":digest(path)}
    srt=folder/"decoded-original.srt"
    subprocess.run(["ffmpeg","-v","error","-y","-i",str(inputs["video"]),"-map","0:s:0",str(srt)],check=True)
    paths["subtitles"]={"file":str(srt.relative_to(out)),"sha256":digest(srt)}
    paths["originalVideo"]={"file":str(inputs["video"].relative_to(ROOT)),"sha256":digest(inputs["video"])}
    write(folder/"source-manifest.json",paths)


def rigid_marks(beat):
    key=beat["id"]
    lead=beat["leadFrames"]
    pos=[round(v["startSample"]*FPS/RATE)+lead for v in beat["selected"]["sentences"]]
    if key=="meet-clip":
        marks={"bite":pos[1]+10,"hold":pos[2]+12}
        camera=[{"frame":0,"view":[31,19]},{"frame":marks["bite"]-10,"view":[60,31]}]
    elif key=="wrong-button":
        marks={"emerge":pos[0]+26,"wrong":pos[2]+14,"flee":pos[2]+24}
        camera=[{"frame":0,"view":[29,17]},{"frame":pos[1]+5,"view":[55,23]},
                {"frame":marks["flee"],"view":[22,34]}]
    else:
        marks={"wind-up":pos[0]+13,"impact":pos[0]+37,
               "recover":pos[1]+19,"switch":pos[3]+14}
        camera=[{"frame":0,"view":[21,10]},{"frame":marks["wind-up"]+7,"view":[58,31]},
                {"frame":marks["recover"],"view":[32,13]}]
    return marks,camera


def plan_quality(out,original=None,cast=None):
    plan=read(out/"narration/narration-timeline.json")
    if not 25<=plan["duration"]<=35:
        raise ValueError("Quality demo narration must produce 25–35 seconds of actual frames.")
    _,fight=fictional_run(load())
    actions={e["id"]:e for e in fight["actions"]}
    rock=actions["nosepass-rock-two"]
    if rock["move"]!="rock-tomb" or not rock["hit"] or rock["after"]["hp"]!=13:
        raise ValueError("Battle action no longer matches the spoken story. Review the evidence first.")
    facts=set(actions)|{"starter","route101","route101-run"}
    shots=[]
    for beat,plate in zip(plan["beats"],PLATES,strict=True):
        key=beat["id"]
        (purpose,characters,poses,expressions,action,camera,composition,
         animation,music,cues)=STAGING[key]
        marks,view=rigid_marks(beat)
        if max(marks.values())>=beat["frames"] or not set(beat["evidence"])<=facts:
            raise ValueError(f"Shot {key} lacks matching measured timing or evidence.")
        beat.update(renderer="pokemon-quality",style=plate,environment=plate,music=music,
                    effects=[(event,(marks[at]+shift)/beat["frames"]) for event,at,shift in cues])
        beat["musicRestFrames"]=([marks["wrong"]-4,marks["flee"]+10]
                                 if key=="wrong-button" else None)
        motion={"localFrames":marks,"camera":view,"action":rock if key=="rock-tomb" else None}
        if original is not None and cast is not None:
            bplate=original["environments"][plate]
            bposes={k:original["trainer"]["poses"][k] for k in poses}
            beat["quality"]={"plate":{**bplate,"path":str(out/bplate["path"])},
                 "poses":{k:{**a,"path":str(out/a["path"])} for k,a in bposes.items()},
                 "cast":{s:cast[s] for s in characters if s!="mica"},"motion":motion}
        shots.append({"id":key,"purpose":purpose,"narration":beat["narration"],"characters":characters,
           "species":[c for c in characters if c!="mica"],"trainerPoses":poses,"expressions":expressions,
           "action":action,"environment":plate,"camera":camera,"composition":composition,
           "animation":animation,"requiredAssets":[plate,*characters],"evidence":beat["evidence"],
           "startFrame":beat["startFrame"],"frames":beat["frames"],"music":music,
           "effects":[{"name":e,"frame":beat["startFrame"]+marks[at]+shift} for e,at,shift in cues],
           "actionFrames":{k:beat["startFrame"]+v for k,v in marks.items()}})
    intro,_,arena=plan["beats"]
    opening=31
    if intro["leadFrames"]<opening:
        raise ValueError("Hold the first line until the Rock Tomb teaser has played.")
    opening_sound=[("stone",4),("thud",26)]
    intro["effects"]=[*((name,frame/intro["frames"]) for name,frame in opening_sound),*intro["effects"]]
    if original is not None and cast is not None:
        intro["quality"]["teaser"]={"frames":opening,"sourceFrame":arena["quality"]["motion"]["localFrames"]["wind-up"]-2,
                                     "beat":arena}
    shots[0]["openingTeaser"]={"frames":opening,"event":"nosepass-rock-two","cueFrames":[4,26],
        "action":"Cut from rock wind-up through impact, then match-cut to the banged clipboard.",
        "characters":["mica","mudkip","nosepass"],"environment":"stone-hall"}
    write(out/"storyboard/quality-storyboard.json",{"title":plan["title"],"fictional":True,"fps":FPS,
        "duration":plan["duration"],"shots":shots})
    write(out/"battle-animation/rock-tomb-choreography.json",{"event":rock,"sequence":shots[-1]})
    return plan


def quality_ambience(beat,length,offset):
    return place({**beat,"style":"route" if beat["style"]=="coastal-grass" else beat["style"]},length,offset)


def measured_audio(out):
    plan=plan_quality(out)
    make_mix(plan,out,theme_audio=melody,fx_bus=FOLEY,effect_audio=sounds,ambience_audio=quality_ambience)
    return plan


def evaluate(out,manifest):
    original=prepare_originals(out)
    cast,errors=validate_cast(manifest,DEMO_CAST)
    full,full_errors=validate_cast(manifest,FULL)
    if cast:
        original["species"]["registered"]=cast
        original["species"]["state"]="Validated files for the listed cast"
    original["species"]["fullLibraryRegistered"]=sorted(full)
    write(out/"reports/asset-rights-manifest.json",original)
    narration=out/"narration/narration.wav"
    plan=plan_quality(out)
    with wave.open(str(narration),"rb") as wav:
        if wav.getframerate()!=RATE or wav.getnframes()!=plan["frames"]*RATE//FPS:
            raise ValueError("Narration WAV does not match the three-shot storyboard.")
    report={"G1_species_art":not errors,"G2_species_identity":not errors,
            "G3_original_environment_files":True,"G4_measured_narration":True,
            "G5_action_storyboard":True,"G6_battle_test":"pending","G7_demo_no_placeholders":"pending",
            "renderBlockers":errors,"fullLibraryBlockers":full_errors}
    write(out/"reports/quality-gates.json",report)
    return original,cast,errors


def quality(out,stage,manifest=None):
    if stage=="quality-prepare":
        archive_previous(out)
        original=prepare_originals(out)
        plan=measured_audio(out)
        print(f"{len(original['environments'])} plates, {len(original['trainer']['poses'])} trainer poses, {plan['duration']:.3f}s narration and mix.")
        return
    if not manifest:
        default=out/"pokemon-assets/manifest.json"
        manifest=default if default.exists() else None
    original,cast,errors=evaluate(out,manifest)
    if errors:
        raise SystemExit("Production is blocked by the character-art gate.\n"+"\n".join(f"- {e}" for e in errors))
    if stage=="quality-check":
        print("Art registry and narration validated.")
        return
    plan=plan_quality(out,original,cast)
    render.WORK=ROOT/".cache/pokemon-quality-upgrade"
    targets=[out/"previews"/(name+".mp4") for name in PREVIEW_NAMES]
    final=out/"final/pokemon-quality-demo.mp4"
    if stage=="quality-demo" and final.exists():
        raise FileExistsError(f"Already rendered {final}; select a versioned output directory.")
    measured_audio(out)
    metrics=out/"reports/quality-clip-metrics.json"
    gates=out/"reports/quality-gates.json"
    records={}
    for beat,path in zip(plan["beats"],targets,strict=True):
        render.assemble(out,[(beat,0,beat["frames"])],path)
        records[path.name]={**verify_file(path,beat["frames"]),"sha256":digest(path)}
    write(metrics,records)
    write(gates,{**read(gates),"G6_battle_test":True})
    if stage=="quality-tests":
        return
    candidate=out/"final/pokemon-quality-demo.reviewing.mp4"
    render.assemble(out,[(b,0,b["frames"]) for b in plan["beats"]],candidate,subtitles=True)
    result=verify(out,candidate,do_asr=False,report_name="quality-demo-verification.json")
    candidate.rename(final)
    write(out/"reports/quality-demo-verification.json",{**result,"media":str(final)})
    write(gates,{**read(gates),"G7_demo_no_placeholders":True,
                  "humanCreativeReview":"pending","humanListeningReview":"pending"})
    print(f"Technically verified demo at {final}; human creative review pending.")
