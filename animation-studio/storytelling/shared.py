"""Shared file, timing and media contracts for the storytelling mode."""
from pathlib import Path
import hashlib
import json
import subprocess

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
OUT=ROOT/"output/storytelling-studio"
WORK=ROOT/".cache/storytelling"
FPS=24
RATE=48000
SAMPLES=RATE//FPS

def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))

def write(path,data):
    path=Path(path)
    path.parent.mkdir(exist_ok=True,parents=True)
    temp=path.with_suffix(path.suffix+".partial")
    temp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    temp.replace(path)

def invoke(*args,**opts):
    return subprocess.run([str(a) for a in args],check=True,**opts)

def ff(*args,**opts):
    return invoke("ffmpeg","-nostdin","-v","error","-y",*args,**opts)

def probe(path):
    return json.loads(invoke("ffprobe","-v","error","-show_format","-show_streams","-of","json",path,
                             stdout=subprocess.PIPE).stdout)

def digest(path):
    with open(path,"rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()
