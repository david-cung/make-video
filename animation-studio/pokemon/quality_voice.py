"""Render dry, identical acting prompts with the installed stock English voices."""
import argparse
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"storytelling"))
from narrate import take, voice
from shared import ROOT, write, digest

LINES={
    "excitement":"There he is! Okay, Clip, try to look like this was our idea.",
    "sarcasm":"Great. I spent all morning planning and my thumb picked Run.",
    "panic":"Clip, move! Move! That rock is coming right at you.",
    "deadpan":"He bit the clipboard. I promoted him to management.",
    "disappointment":"I only got one chance in that grass. I walked away from it.",
    "suspense":"He was still standing. I took my hand off the button.",
    "celebration":"Receipt, you did it! You're going at the top of the page."
}


def benchmark(out):
    rows=[]
    for preset,locale in (("af_heart","en-us"),("am_michael","en-us"),("bm_george","en-gb")):
        provider=voice({"voice":preset,"locale":locale},"en")
        for i,(emotion,line) in enumerate(LINES.items()):
            timing=take(provider,{"id":emotion,"narration":line},1.0,71+i,preset,out/"narration/acting-benchmark")
            path=Path(timing["path"])
            rows.append({"file":str(path.relative_to(out)),"sha256":digest(path),"seconds":timing["seconds"],
                "script":line,"intent":emotion,"preset":preset,"locale":locale,"speed":1.0})
    write(out/"reports/voice-benchmark-data.json",{"provider":provider.identity(),"dry":True,"samples":rows,
                           "humanListening":"pending","fallback":"raise an error"})
    print(f"Voices: {len(rows)} dry WAVs",flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,default=ROOT/"output/pokemon-quality-upgrade")
    benchmark(p.parse_args().output.resolve())
