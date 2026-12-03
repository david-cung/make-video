"""Cast the straight narrator and the anime parody characters in Spanish."""
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
OUT=HERE.parents[1]/"output/speaking-in-anime-es"
WORK=OUT/"work"
NAME="y-si-tu-colega-hablara-como-en-un-anime-es-ES"
FPS=60
FRAMES=35015
sys.path.insert(0,str(HERE.parent/"early-twenties"))
from twenties_voice import collect, mix

VOICES={"n":"em_alex","d":"em_santa","z":"ef_dora","j":"ef_dora",
        "g":"em_alex","t":"em_alex","b":"em_santa","r":"em_alex","u":"em_santa","v":"em_alex"}
PACE={"n":1.12,"d":.98,"z":1.14,"j":1.02,"g":1.01,"t":1.20,"b":1.13,"r":1.06,"u":.92,"v":1.07}


def pronounce(text):
    replacements=(("Blade Heart Academy","Bleíd Jart Acádemi"),("Milo-kun","Milo kun"),
                  ("Zoe-san","Zói san"),("Jess-san","Yés san"),("Grimes","Graims"),
                  ("Dex","Deks"),("Vince","Vins"),("Jess","Yés"),("Zoe","Zói"))
    for original,spoken in replacements:
        text=text.replace(original,spoken)
    return text


if __name__=="__main__":
    if sys.argv[1:]==["mix"]:
        mix(OUT)
    else:
        collect(dialogue=HERE/"dialogue.tsv",output=OUT,name=NAME,frames=FRAMES,fps=FPS,
                voices=VOICES,pace=PACE,pronounce=pronounce)
