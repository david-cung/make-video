"""CLI for a source-grounded Pokémon Emerald episode and review package."""
import argparse
from pathlib import Path
import sys

from production import HERE, OUT, ROOT, WORK, FPS, prepare, timed, imported_run, load, read, write, digest, index_video
from pokemon_assets import export
from bootstrap import refresh
from knowledge import build
import render
from verify import verify_file, verify
from soundtrack import mix_pokemon

BENCHMARKS=(
 ("narrator-test","cold",0,"voice"),
 ("pokemon-introduction","starter",0,"picture"),
 ("pokemon-encounter","receipt",25,"picture"),
 ("pokemon-battle","nosepass",93,"picture"),
 ("pokemon-reaction","switch",94,"picture"),
)


def render_benchmarks(out):
    plan=timed(out)
    beats={b["id"]:b for b in plan["beats"]}
    review={}
    for name,key,start,format in BENCHMARKS:
        active=beats.get(key,plan["beats"][len(review)%len(plan["beats"])])
        if active.get("sourceFootage") and format!="voice":
            available=(active["frames"]//FPS)*FPS
            if available<10*FPS:
                raise ValueError("Each source-backed benchmark needs at least ten seconds of source-backed picture.")
            start=min(start,active["frames"]-10*FPS)
        else:
            start=min(start,active["frames"]-1)
        path=render.assemble(out,[(active,start,10*FPS)],out/f"previews/{name}.mp4",format)
        review[name]={**verify_file(path,10*FPS),"sha256":digest(path)}
    write(out/"reports/benchmark-metrics.json",review)


def confirm_benchmarks(out):
    report=read(out/"reports/benchmark-metrics.json")
    for name,*_ in BENCHMARKS:
        p=out/f"previews/{name}.mp4"
        if digest(p)!=report.get(name,{}).get("sha256"):
            raise ValueError(f"Benchmark {name} was changed; verify it before continuing.")
        render.validate(p,10*FPS)


def animatic(out):
    confirm_benchmarks(out)
    plan=timed(out)
    entries=[(beat,0,beat["frames"]) for beat in plan["beats"]]
    path=render.assemble(out,entries,out/"previews/full-animatic.mp4","animatic",subtitles=True)
    verify(out,path,do_asr=False,report_name="animatic-verification.json")


def final(out,approval):
    if read(out/"narration/narration-timeline.json")["project"].get("fictional"):
        raise SystemExit("The emblem-only fictional pilot is an animatic. Use quality-demo with reviewed character art for production.")
    confirm_benchmarks(out)
    if not approval:
        raise SystemExit("Final export requires a human approval record for both voice and creative review.")
    a=read(approval)
    cuts={name:digest(out/f"previews/{name}.mp4") for name,*_ in BENCHMARKS}
    if not a.get("reviewer") or a.get("voiceApproved") is not True or a.get("creativeApproved") is not True:
        raise ValueError("The review needs an identified reviewer and separate voice and creative approvals.")
    if a.get("narrationSha256")!=digest(out/"narration/narration.wav") or a.get("benchmarkSha256")!=cuts:
        raise ValueError("The approved takes or benchmarks differ from the current versions.")
    arc=out/"previews/full-animatic.mp4"
    if not arc.is_file() or a.get("animaticSha256")!=digest(arc):
        raise ValueError("Approval must reference the current complete animatic.")
    path=out/"final/pokemon-nuzlocke-pilot.mp4"
    if path.exists():
        raise FileExistsError("Use a distinct output directory for an updated final.")
    plan=timed(out)
    render.assemble(out,[(b,0,b["frames"]) for b in plan["beats"]],path,subtitles=True)
    verify(out,path,do_asr=False)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage",choices=("knowledge","prepare","assets","mix","benchmarks","animatic","final","ingest",
                         "quality-prepare","quality-check","quality-tests","quality-demo"))
    parser.add_argument("--output",type=Path)
    parser.add_argument("--asset-manifest",type=Path)
    parser.add_argument("--project",type=Path,default=HERE/"pilot.json")
    parser.add_argument("--refresh",action="store_true")
    parser.add_argument("--approval",type=Path)
    parser.add_argument("--log",type=Path)
    parser.add_argument("--footage",type=Path)
    parser.add_argument("--rights")
    parser.add_argument("--highlights",type=Path)
    args=parser.parse_args()
    if args.stage.startswith("quality-"):
        from quality import OUT as QUALITY_OUT, quality
        quality((args.output or QUALITY_OUT).resolve(),args.stage,args.asset_manifest)
        return
    out=(args.output or OUT).resolve()
    render.WORK=WORK
    WORK.mkdir(exist_ok=True,parents=True)
    if args.stage=="knowledge":
        if args.refresh:
            refresh(True)
            write(HERE/"emerald-knowledge.json",build())
        write(out/"pokemon-data/emerald-knowledge.json",load())
    elif args.stage=="prepare":
        prepare(out,args.project,args.log)
    elif args.stage=="assets":
        export(out)
    elif args.stage=="mix":
        mix_pokemon(out)
    elif args.stage=="benchmarks":
        render_benchmarks(out)
    elif args.stage=="animatic":
        animatic(out)
    elif args.stage=="final":
        final(out,args.approval)
    else:
        if not args.log and not args.footage:
            parser.error("Provide --log or --footage.")
        if args.log:
            imported_run(load(),args.log,out)
        if args.footage:
            index_video(args.footage,args.highlights,out/"gameplay/source-index.json",args.rights or "")


if __name__=="__main__":
    main()
