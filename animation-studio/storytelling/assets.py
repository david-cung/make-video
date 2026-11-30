"""Export editable studio art, model turns, thumbnails and provenance."""
from pathlib import Path
from PIL import Image, ImageDraw

from drawing import *
from shared import digest, write

CANDIDATES=[
    {"name":"Rook","silhouette":"Round curls and a backward mustard ribbon","palette":[OUTFIT,SCARF,HAIR],
     "reason":"Readable ribbon in profile and good contrast in wet environments."},
    {"name":"Nix","silhouette":"Long head, bucket cap and angular rain smock","palette":["#af626d","#6e8a83","#453e56"],
     "reason":"Angular outline plays well in dry sets but loses definition amid broken timber."},
    {"name":"Pip","silhouette":"Square overshirt, divot cap and oversized goggles","palette":["#5f7390","#d49b64","#584372"],
     "reason":"Clear outfit, but goggles conceal small eye reactions."},
]


def write_image(im,path):
    path.parent.mkdir(exist_ok=True,parents=True)
    im.save(path)


def concepts():
    im=Image.new("RGB",(1400,645),"#2d344d")
    d=ImageDraw.Draw(im,"RGBA")
    sheet_text(d,"NARRATOR CONCEPTS","01  /  ORIGINAL CHANNEL CHARACTERS")
    for i,candidate in enumerate(CANDIDATES):
        x=250+448*i
        box(d,(x-199,157,x+199,568),"#4c5064",r=26)
        color,accessory,hair=candidate["palette"]
        if i==0:
            rook(im,x,498,332,"explain","happy")
        else:
            poly(d,[(x-109,485),(x-95,346),(x+105,346),(x+133,485)],color,width=8)
            if i==1:
                poly(d,[(x-66,269),(x+88,273),(x+70,378),(x+1,413),(x-66,364)],SKIN,width=7)
                poly(d,[(x-93,270),(x-48,181),(x+35,184),(x+81,251),(x+117,275),(x+12,290)],accessory,width=7)
                for j in (0,1):
                    ellipse(d,(x-35+70*j,294,x-5+70*j,321),INK,None)
            else:
                box(d,(x-78,234,x+82,398),SKIN,INK,14,7)
                poly(d,[(x-82,268),(x-61,185),(x+21,203),(x+56,178),(x+91,257)],hair,width=7)
                for j in (0,1):
                    ellipse(d,(x-67+77*j,276,x-1+77*j,334),accessory,INK,6)
                    ellipse(d,(x-46+77*j,286,x-18+77*j,321),CREAM,INK,4)
            mouth(d,x+5,353,"smirk")
        txt(d,x,529,candidate["name"].upper(),24,CREAM,"headline","mm")
    txt(d,73,607,"SELECTED  /  ROOK",21,SCARF,"mono")
    return im


def turnarounds(folder):
    views=("front","side","three-quarter","back")
    sheet=Image.new("RGB",(1500,940),"#26374a")
    d=ImageDraw.Draw(sheet,"RGBA")
    sheet_text(d,"ROOK  /  MODEL SHEET","RIBBON AT BACK RIGHT  ·  MUSTARD SCARF  ·  TEAL WORK JACKET")
    for i,view in enumerate(views):
        x=197+i*366
        y=601
        box(d,(x-162,161,x+162,663),"#3a5360",r=19)
        for g in (249,372,502,591):
            line(d,[(x-134,g),(x+134,g)],(224,238,220,59),2)
        im=avatar("neutral","neutral",view,size=444)
        put(sheet,im,x,y)
        txt(d,x,633,view.upper(),19,CREAM,"mono","mm")
        write_image(im,folder/(view+".png"))
    for i,c in enumerate([HAIR,SKIN,SKIN_LIGHT,SCARF,OUTFIT,HIGHLIGHT,PLUM]):
        x=88+i*114
        box(d,(x,717,x+87,781),c,INK,10,5)
        txt(d,x,800,c,14,CREAM,"mono")
    for i,(mood,cue) in enumerate([("deadpan","X"),("happy","B"),("scared","F"),("terrified","D")]):
        x=944+i*130
        ellipse(d,(x-47,712,x+47,807),"#49526a",None)
        mouth(d,x,763,FACES[mood][3],cue,49)
        txt(d,x,829,cue,17,CREAM,"mono","mm")
    hand(d,125,880,"closed")
    hand(d,225,880,"spread")
    hand(d,356,880,"point")
    txt(d,455,882,"HANDS  /  HOLD · SPREAD · POINT",19,CREAM,"mono","lm")
    write_image(sheet,folder/"model-sheet.png")


def asset_exports(out):
    target=out/"character-design"
    write_image(concepts(),target/"concepts.png")
    turnarounds(target)
    for pose in POSES:
        write_image(avatar(pose,"neutral",size=550),out/"character-poses"/(pose+".png"))
    for mode in FACES:
        write_image(head("three-quarter",mode,"X"),out/"expressions"/(mode+".png"))
    for k in PALETTES:
        write_image(background(k),out/"backgrounds"/(k+".png"))
    for label,fn in (
        ("welcome-mat",lambda d:mat(d,285,211,1.75)),
        ("private-sign",lambda d:sign(d,301,135,1.5)),
        ("storm-roof",lambda d:cabin(d,308,353,1.2,sail=.8)),
        ("shell-egg",lambda d:egg(d,299,218,2.35)),
        ("patch",lambda d:crab(d,302,330,1.68,.08)),
    ):
        im=Image.new("RGBA",(600,460))
        fn(ImageDraw.Draw(im))
        write_image(im,out/"props"/(label+".png"))
    sheet=Image.new("RGB",(1420,1020),"#263349")
    d=ImageDraw.Draw(sheet)
    sheet_text(d,"ROOK  /  POSE LIBRARY",f"{len(POSES)} PURPOSE-BUILT BODY POSES")
    for i,pose in enumerate(POSES):
        x=108+(i%7)*200
        y=293+(i//7)*167
        put(sheet,avatar(pose,"neutral",size=140),x,y)
        txt(d,x,y+12,pose,16,CREAM,"mono","mm")
    write_image(sheet,out/"character-poses/pose-library.png")
    write(out/"reports/character-manifest.json",{"id":"rook","version":1,"selection":CANDIDATES[0],
          "allConcepts":CANDIDATES,"views":["front","side","three-quarter","back"],"poses":list(POSES),
          "expressions":list(FACES),"mouthCues":["X","A","B","C","D","E","F","G","H"],
          "identity":"Curly silhouette, mustard ribbon behind head, teal jacket, plum pants, amber-lined boots."})
    rights=[]
    for folder in ("character-design","character-poses","expressions","backgrounds","props"):
        for item in sorted((out/folder).glob("*.png")):
            rights.append({"file":str(item.relative_to(out)),"source":"Original studio drawing", "sha256":digest(item)})
    return rights


def gallery(out):
    parent=out/"final"
    for fn,size in [("thumbnail.png",(1280,720)),("poster.png",(1920,1080))]:
        im=background("storm").copy()
        d=ImageDraw.Draw(im,"RGBA")
        poly(d,[(0,0),(679,0),(729,720),(0,720)],(30,34,53,186),None)
        crab(d,915,625,1.56,.08,house=True,sail=.65)
        rook(im,953,398,354,"shock","terrified")
        txt(d,72,130,"100 DAYS",110,CREAM,"headline",stroke=3)
        txt(d,83,287,"MY HOUSE",58,SCARF,"headline",stroke=2)
        txt(d,83,370,"RAN AWAY",58,SCARF,"headline",stroke=2)
        txt(d,88,581,"AN ORIGINAL FICTIONAL ADVENTURE",20,CREAM,"mono")
        write_image(im.resize(size,Image.Resampling.LANCZOS),parent/fn)
