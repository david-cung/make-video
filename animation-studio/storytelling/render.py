"""Storyboard compilation, scene cache, review previews and verified 1080p export."""
from concurrent.futures import ProcessPoolExecutor, as_completed
from hashlib import sha256
from pathlib import Path
import argparse
import json
import re
import subprocess
import sys

from PIL import ImageDraw

from drawing import INK, CREAM, W, H, box, background, rook, txt
from media import validate_clip
from matte import verify_layer
from scenes import Scene, FORMATS
from shared import FPS, HERE, OUT, RATE, WORK, digest, ff, probe, read, write

BENCHMARKS=(
    ("narration-test","roof",0,"voice"),
    ("illustrated-story-test","patch",0,"picture"),
    ("character-reaction-test","rock",12,"picture"),
    ("action-animation-test","storm",0,"picture"),
)


def asset_hash():
    return sha256(b"".join((HERE/p).read_bytes() for p in ("drawing.py","scenes.py","tracker.py","render.py"))).hexdigest()


def seconds(frames):
    return f"{frames/FPS:.10f}"


def video_report(path):
    info=probe(path)
    v=next(s for s in info["streams"] if s["codec_type"]=="video")
    a=next((s for s in info["streams"] if s["codec_type"]=="audio"),None)
    return v,a


def validate(path,count):
    v,a=video_report(path)
    if (v["codec_name"],v["width"],v["height"],v["r_frame_rate"],v["pix_fmt"],int(v["nb_frames"]))!=(
        "h264",1920,1080,"24/1","yuv420p",count):
        raise ValueError(f"Encoded stream failed picture validation: {path}")
    if a and (a["codec_name"],a["channels"],a["sample_rate"])!=("aac",2,str(RATE)):
        raise ValueError(f"Encoded stream failed audio validation: {path}")
    if a and abs(float(a["duration"])-count/FPS)>.045:
        raise ValueError(f"Encoded audio duration differs from picture: {path}")
    return v,a


def plate(beat,scene,frame):
    image=background("nest").copy()
    d=ImageDraw.Draw(image)
    box(d,(64,62,552,148),INK,r=22)
    txt(d,90,98,"NARRATOR PERFORMANCE",23,CREAM,"mono","lm")
    t=frame/FPS
    rook(image,867,806,741,"talk","surprised" if t>4 else "worried",scene.speech(t),t%3<.14)
    return image


def scene_for(source):
    mode=source.get("renderer")
    if mode in {"pokemon","pokemon-quality"}:
        adapter=HERE.parent/"pokemon"
        if str(adapter) not in sys.path:
            sys.path.insert(0,str(adapter))
        if mode=="pokemon-quality":
            from quality_scene import QualityScene
            return QualityScene(source)
        from pokemon_scene import PokemonScene
        return PokemonScene(source)
    return Scene(source)


def encode(task):
    source,clip,first,count,kind=task
    if clip.is_file():
        validate(clip,count)
        return clip,count
    temporary=clip.with_suffix(".partial.mp4")
    scene=scene_for(source)
    cmd=["ffmpeg","-nostdin","-v","error","-y","-f","rawvideo","-pix_fmt","rgb24",
         "-video_size",f"{W}x{H}","-r",str(FPS//2),"-i","-"]
    media=source.get("sourceFootage") if kind!="voice" else None
    if media and media.get("layout","full")=="full":
        rate=float(media.get("rate",1))
        start=float(media.get("start",0))+first/FPS*rate
        crop=media.get("crop")
        geometric=f"crop={crop['w']}:{crop['h']}:{crop['x']}:{crop['y']}," if crop else ""
        geometry=f"{geometric}setpts=PTS/{rate},fps={FPS},scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2"
        ff("-ss",start,"-i",media["path"],"-vf",geometry,"-an","-frames:v",count,"-pix_fmt","yuv420p",
           "-c:v","libx264","-threads",2,"-preset","veryfast","-crf",18,"-bf",0,"-g",48,
           "-video_track_timescale",24000,temporary)
        validate(temporary,count)
        temporary.replace(clip)
        return clip,count
    if media:
        rate=float(media.get("rate",1))
        cmd += ["-ss",str(float(media.get("start",0))+float(seconds(first))*rate),"-i",media["path"]]
        crop=media.get("crop")
        crop_filter=f"crop={crop['w']}:{crop['h']}:{crop['x']}:{crop['y']}," if crop else ""
        filters=f"[0:v]fps={FPS},scale=1920:1080[base];[1:v]{crop_filter}setpts=PTS/{rate},fps={FPS},scale=800:450:force_original_aspect_ratio=decrease[src];[base][src]overlay=W-w-48:48[v]"
        cmd+=["-filter_complex_threads","1","-filter_complex",filters,"-map","[v]"]
    else:
        cmd+=["-vf",f"fps={FPS},scale=1920:1080:flags=lanczos"]
    cmd+=["-an","-frames:v",str(count),"-pix_fmt","yuv420p","-c:v","libx264","-threads","2",
          "-filter_threads","1","-preset","veryfast","-crf","18","-bf","0","-g","48",
          "-video_track_timescale","24000",str(temporary)]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as p:
        try:
            for j in range(0,count,2):
                f=min(first+j,source["frames"]-1)
                if kind=="voice":
                    frame=scene.voice_plate(f) if hasattr(scene,"voice_plate") else plate(source,scene,f)
                else:
                    frame=scene.frame(f,kind=="animatic")
                p.stdin.write(frame.tobytes())
            p.stdin.close()
            if p.wait():
                raise RuntimeError(f"Picture encode failed for {source['id']}.")
        except BaseException:
            p.kill()
            raise
    validate(temporary,count)
    temporary.replace(clip)
    return clip,count


def blocks(out,entries,kind="picture",workers=4):
    cache=WORK/"picture"
    cache.mkdir(exist_ok=True,parents=True)
    key=asset_hash()
    pokemon=None
    if any(beat.get("renderer") in {"pokemon","pokemon-quality"} for beat,_,_ in entries):
        pokemon=sha256(b"".join((HERE.parent/"pokemon"/filename).read_bytes()
                               for filename in ("pokemon_art.py","pokemon_scene.py","quality_scene.py"))).hexdigest()
    tasks=[]
    for beat,start,count in entries:
        src=beat.get("sourceFootage")
        provenance=digest(src["path"]) if src else ""
        identity={k:v for k,v in beat.items() if k not in {"startFrame","takes"}}
        if "selected" in identity:
            identity["selected"]={k:v for k,v in identity["selected"].items() if k!="path"}
        sig=sha256(json.dumps([key,pokemon if beat.get("renderer") in {"pokemon","pokemon-quality"} else None,identity,start,count,kind,provenance],sort_keys=True).encode()).hexdigest()
        tasks.append((beat,cache/f"{beat['id']}-{sig[:20]}.mp4",start,count,kind))
    with ProcessPoolExecutor(max_workers=workers) as pool:
        queued=[pool.submit(encode,task) for task in tasks]
        result=[future.result() for future in queued]
    return result


def assemble(out,entries,target,kind="picture",subtitles=False):
    clips=blocks(out,entries,kind)
    tmp=target.with_suffix(".partial.mp4")
    concat=WORK/(target.stem+".ffconcat")
    concat.write_text("ffconcat version 1.0\n"+"".join(
        f"file 'picture/{p.name}'\nduration {seconds(n)}\n" for p,n in clips))
    inp=out/("narration/narration.wav" if kind=="voice" else "music/master.wav")
    filters=[]
    pieces=[]
    for i,(beat,start,count) in enumerate(entries):
        beginning=(beat["startFrame"]+start)*2000
        last=min((beat["startFrame"]+beat["frames"])*2000,beginning+count*2000)
        filters.append(f"[1:a]atrim=start_sample={beginning}:end_sample={last},asetpts=PTS-STARTPTS,apad,atrim=end_sample={count*2000}[a{i}]")
        pieces.append(f"[a{i}]")
    join="".join(pieces)+f"concat=n={len(entries)}:v=0:a=1"
    if kind=="voice":
        count=sum(v for _,_,v in entries)*2000
        join+=f",loudnorm=I=-15.5:TP=-2:LRA=10,aresample={RATE},atrim=end_sample={count},asetpts=N/SR/TB"
    filters.append(join+"[aout]")
    target.parent.mkdir(exist_ok=True,parents=True)
    base=["-f","concat","-safe",0,"-i",concat,"-i",inp]
    if subtitles:
        base+=["-i",out/"narration/pilot.srt"]
    audio_lang={"en":"eng","vi":"vie"}[read(out/"narration/narration-timeline.json")["language"]]
    extra=["-map","2:s","-c:s","mov_text","-metadata:s:s:0",f"language={audio_lang}"] if subtitles else []
    ff(*base,"-filter_complex",";".join(filters),"-map","0:v:0","-map","[aout]",*extra,
       "-c:v","copy","-c:a","aac","-ac",2,"-ar",RATE,"-b:a","192k","-metadata:s:a:0",f"language={audio_lang}",
       "-movflags","+faststart",tmp)
    total=sum(n for _,_,n in entries)
    validate(tmp,total)
    tmp.replace(target)
    print(f"[RENDER] {target.relative_to(out)} {total/FPS:.3f}s",flush=True)
    return target


def compile_shots(out,plan):
    storyboard=[]
    last=0
    ids=set()
    for beat in plan["beats"]:
        if beat["id"] in ids or beat["startFrame"]!=last or beat["frames"]<1:
            raise ValueError("Duplicate, missing or reordered story beat.")
        ids.add(beat["id"])
        if beat["visual"] not in FORMATS or not beat["evidence"]:
            raise ValueError("Visual format or source evidence missing.")
        footage=beat.get("sourceFootage")
        if beat["visual"] in {"gameplay","source"} and not footage:
            raise ValueError(f"{beat['id']} requires a real source asset.")
        if footage:
            validate_clip(footage,beat["frames"]/FPS)
        for layer in beat.get("layers",[]):
            verify_layer(layer)
        storyboard.append({"shotId":"shot_"+beat["id"],"storyBeatId":beat["id"],"narration":beat["narration"],
            "visualType":beat["visual"],"characterId":plan["narrator"]["id"],"emotion":beat["emotion"],
            "pose":beat["pose"],"environment":beat["environment"],"camera":beat["camera"],
            "animation":beat["animation"],"music":beat["music"],"soundEffects":beat["effects"],
            "transition":beat["transition"],"sourceFootage":footage,"startFrame":last,
            "endFrame":last+beat["frames"],"evidence":beat["evidence"]})
        last+=beat["frames"]
    if last!=plan["frames"]:
        raise ValueError("Numerical storyboard duration differs from the measured timeline.")
    folder=out/"storyboard"
    write(folder/"storyboard.json",{"title":plan["title"],"fps":FPS,"frames":last,"shots":storyboard})
    write(folder/"shot-list.json",storyboard)
    write(folder/"story-beats.json",plan["project"]["beats"])
    return storyboard


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("stage",choices=("benchmarks","review","final"))
    parser.add_argument("--output",type=Path,default=OUT)
    parser.add_argument("--approval",type=Path)
    args=parser.parse_args()
    out=args.output.resolve()
    plan=read(out/"narration/narration-timeline.json")
    compile_shots(out,plan)
    beats={b["id"]:b for b in plan["beats"]}
    all_beats=[(b,0,b["frames"]) for b in beats.values()]
    if args.stage=="benchmarks":
        preferred=("performance","reenactment","reaction","action")
        for i,(name,key,offset,kind) in enumerate(BENCHMARKS):
            beat=beats.get(key) or next((b for b in beats.values() if b["visual"]==preferred[i]),plan["beats"][min(i,len(beats)-1)])
            assemble(out,[(beat,min(offset,beat["frames"]-1),240)],out/f"previews/{name}.mp4",kind)
    elif args.stage=="review":
        for name,*_ in BENCHMARKS:
            if not validate(out/f"previews/{name}.mp4",240)[1]:
                raise ValueError(f"Benchmark {name} needs a valid AAC track.")
        assemble(out,all_beats,out/"previews/full-animatic.mp4","animatic",True)
        spans=(("roof",0,168),("rock",95,168),("under",47,168),("sail",63,216))
        if all(key in beats for key,_,_ in spans):
            trailer=[(beats[key],start,length) for key,start,length in spans]
        else:
            timed=plan["beats"]
            indices=sorted({round(i*(len(timed)-1)/3) for i in range(4)})
            remaining=min(plan["frames"],30*FPS)
            trailer=[]
            for p,j in enumerate(indices):
                if not remaining: break
                b=timed[j]
                length=min(b["frames"],round(remaining/(len(indices)-p)))
                trailer.append((b,max(0,(b["frames"]-length)//3),length))
                remaining-=length
        assemble(out,trailer,out/"previews/production-preview.mp4")
        assemble(out,all_beats,out/"previews/full-production-review.mp4",subtitles=True)
    else:
        if not args.approval or not args.approval.is_file():
            raise SystemExit("The final export requires a recorded human listening review. Render the review package first.")
        approval=read(args.approval)
        if approval.get("approved") is not True or not str(approval.get("reviewer","")).strip():
            raise SystemExit("Approval must identify the reviewer and record approved=true.")
        if approval.get("narrationSha256")!=digest(out/"narration/narration.wav"):
            raise SystemExit("Approval refers to a different narration WAV.")
        report=out/"reports/technical-review.json"
        review=out/"previews/full-production-review.mp4"
        if not report.is_file() or not review.is_file() or read(report).get("mediaSha256")!=digest(review):
            raise SystemExit("Verify the current reviewed production cut first.")
        candidate=out/"final/animated-storytelling-pilot.mp4"
        if candidate.exists():
            raise SystemExit("Final already exists. Use a new output directory for a new version.")
        assemble(out,all_beats,candidate,subtitles=True)


if __name__=="__main__":
    main()
