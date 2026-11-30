"""Prepare a source-grounded Codex writing brief and validate authored projects."""
import argparse
from pathlib import Path
import re

from drawing import FACES, PALETTES, POSES
from mix import FX, THEMES
from scenes import FORMATS
from shared import HERE, read, write
from tracker import validate_tracker

CATEGORIES=("gaming-challenge","gaming-adventure","personal","life-comedy","survival","history",
            "science","fiction","education","internet-culture")
SOURCES=("topic","script","gameplay","event-log","research","personal-story","footage","fiction")
GENERIC=re.compile(r"\b(?:little did i know|but everything changed|what happened next was unbelievable)\b",re.I)
REQUIRED=("id","act","purpose","evidence","emotion","stakes","narration","visual","environment",
          "camera","pose","expression","animation","music","effects","transition","humor")
ID=re.compile(r"[a-z0-9-]+\Z")


def project_check(project):
    if not ID.fullmatch(project["id"]) or not project["title"].strip():
        raise ValueError("Project needs a readable title and a filesystem-safe ID.")
    if (project["category"] not in CATEGORIES or project["language"] not in {"en","vi"}
            or not isinstance(project["fictional"],bool)):
        raise ValueError("Choose an available category, language and explicit fiction status.")
    if project["narrator"]["id"]!="rook":
        raise ValueError("The bundled animation library renders Rook. Add a registered character rig for other narrators.")
    beats=project["beats"]
    if not beats or beats[0]["purpose"]!="cold_open":
        raise ValueError("The first beat must establish the story's concrete hook.")
    previous=0
    ids=set()
    for b in beats:
        missing=[k for k in REQUIRED if k not in b]
        if missing:
            raise ValueError(f"Beat fields missing: {missing}")
        if not ID.fullmatch(b["id"]) or b["id"] in ids or b["act"]<previous or not 1<=b["act"]<=3:
            raise ValueError(f"Unsafe ID, duplicate ID or incorrect act order in {b['id']}")
        if b["pose"] not in POSES or b["expression"] not in FACES or b["environment"] not in PALETTES:
            raise ValueError(f"Unregistered pose, expression or background: {b['id']}")
        if b["visual"] not in FORMATS or b["music"] not in THEMES or not b["narration"].strip():
            raise ValueError(f"Unknown format, unknown score or missing narration: {b['id']}")
        if not b["evidence"] or any(not isinstance(e,str) or not e for e in b["evidence"]):
            raise ValueError(f"Source evidence is missing: {b['id']}")
        if not project["fictional"] and any(e.startswith("fiction:") for e in b["evidence"]):
            raise ValueError(f"Real narration cannot use fictional evidence: {b['id']}")
        if b["visual"] in {"gameplay","source"} and not b.get("sourceFootage"):
            raise ValueError(f"Real source footage is missing: {b['id']}")
        if any(key not in FX or not 0<=fraction<=1 for key,fraction in b["effects"]):
            raise ValueError(f"Unknown or out-of-range effect: {b['id']}")
        if GENERIC.search(b["narration"]) and not b.get("exceptionReason"):
            raise ValueError(f"Revise generic narration or give the editorial reason at {b['id']}")
        if b.get("challenge"):
            validate_tracker(b["challenge"])
        previous=b["act"]
        ids.add(b["id"])
    return beats


def intake(kind,source,category,language,fictional,output):
    if kind in {"topic","fiction"}:
        data={"text":source}
    elif kind=="personal-story" and (len(source)>255 or not Path(source).is_file()):
        data={"text":source}
    elif kind in {"gameplay","footage"}:
        if not Path(source).is_file():
            raise FileNotFoundError(source)
        data={"path":str(Path(source).resolve()),"indexCommand":"python animation-studio/storytelling/media.py"}
    else:
        p=Path(source)
        data={"path":str(p.resolve()),"text":p.read_text(encoding="utf-8")}
    if kind=="event-log":
        data={"events":read(source),"path":str(Path(source).resolve())}
    sample=read(HERE/"pilot.json")
    model={"sourceKind":kind,"source":data,"category":category,"language":language,"fictional":fictional,
           "roles":["researcher","showrunner","narrative-writer","comedy-writer","character-writer",
                    "script-doctor","pacing-editor","audience-perspective"],
           "instructions":[
            "Draft three original approaches with different conflicts and ending payoffs.",
            "Score or compare phrasing with concrete examples. Revise the selected script after critique.",
            "If input is an authored script, retain its words in a copy and present revisions separately.",
            "Cite event IDs, time ranges, or research excerpts for real claims. Label fictional reconstruction.",
            "Use beat-specific visual staging and meaningful changes. Allocate time using actual WAV duration.",
           ],"exampleBeat":sample["beats"][0],"exampleNarrator":sample["narrator"],
           "supported":{"visuals":sorted(FORMATS),"poses":sorted(POSES),"expressions":sorted(FACES),
                        "environments":sorted(PALETTES),"effects":sorted(FX),"score":sorted(THEMES)}}
    write(output,model)
    print(output)


def main():
    p=argparse.ArgumentParser()
    actions=p.add_subparsers(dest="command",required=True)
    v=actions.add_parser("validate")
    v.add_argument("project",type=Path)
    a=actions.add_parser("intake")
    a.add_argument("kind",choices=SOURCES)
    a.add_argument("value")
    a.add_argument("--category",choices=CATEGORIES,default="fiction")
    a.add_argument("--language",choices=("en","vi"),default="en")
    a.add_argument("--fictional",action="store_true")
    a.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    if args.command=="validate":
        beats=project_check(read(args.project))
        print(f"Validated {len(beats)} story beats.")
    else:
        intake(args.kind,args.value,args.category,args.language,args.fictional or args.kind=="fiction",args.output)


if __name__=="__main__":
    main()
