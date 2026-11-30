"""Export original trainer and type-art assets with an asset rights inventory."""
from PIL import Image, ImageDraw

from pokemon_art import (AMBER, COLOR, ENV, INK, PALE, POSES, W, H, box, environment, icon,
                         mica, notebook, put, trainer, txt)
from production import OUT
from shared import digest, write


def save(path,im):
    path.parent.mkdir(exist_ok=True,parents=True)
    im.save(path)
    return {"file":str(path),"sha256":digest(path),"provenance":"Original studio illustration"}


def export(out=OUT):
    entries=[]
    views=Image.new("RGB",(1440,775),"#2f3449")
    d=ImageDraw.Draw(views,"RGBA")
    txt(d,58,49,"MICA  /  TRAINER MODEL",42,PALE,"headline")
    txt(d,63,111,"CORAL FIELD JACKET  •  TEAL HAIRCLIP  •  ASYMMETRIC TWIST",17,AMBER,"mono")
    for i,view in enumerate(("front","side","three-quarter","back")):
        x=188+356*i
        box(d,(x-158,161,x+158,695),"#4b5360",r=19)
        im=trainer("confident","neutral",view,size=437)
        put(views,im,x,633)
        txt(d,x,664,view.upper(),20,PALE,"mono","mm")
        entries.append(save(out/f"trainer-assets/{view}.png",im))
    entries.append(save(out/"trainer-assets/model-sheet.png",views))
    pose_sheet=Image.new("RGB",(1440,1008),"#33394d")
    dp=ImageDraw.Draw(pose_sheet,"RGBA")
    txt(dp,47,42,"MICA  /  FIELD POSES",39,PALE,"headline")
    for i,p in enumerate(POSES):
        x=180+360*(i%4)
        y=296+222*(i//4)
        face={"panic":"scared","cry":"tearful","facepalm":"embarrassed","shock":"scared",
              "defeated":"sad","celebrate":"excited","command":"determined"}.get(p,"focus")
        im=trainer(p,face,size=176)
        put(pose_sheet,im,x,y)
        txt(dp,x,y+16,p.upper(),18,PALE,"mono","mm")
        entries.append(save(out/f"trainer-assets/poses/{p}.png",trainer(p,face,size=520)))
    entries.append(save(out/"trainer-assets/pose-library.png",pose_sheet))
    emblems=Image.new("RGB",(1536,780),"#36364b")
    ed=ImageDraw.Draw(emblems)
    txt(ed,54,44,"FIELD MARKS  /  TYPE EMBLEMS",40,PALE,"headline")
    txt(ed,57,105,"Original nonfigurative data symbols",19,AMBER,"mono")
    for i,element in enumerate(COLOR):
        x=122+i%7*216
        y=234+i//7*203
        icon(ed,x,y,59,element,35)
        txt(ed,x,y+88,element.upper(),18,PALE,"mono","mm")
        im=Image.new("RGBA",(256,256))
        icon(ImageDraw.Draw(im),128,128,107,element,35)
        entries.append(save(out/f"pokemon-assets/{element}.png",im))
    entries.append(save(out/"pokemon-assets/type-symbols.png",emblems))
    for name in ENV:
        entries.append(save(out/f"environments/{name}.png",environment(name)))
    cover=environment("arena").copy()
    cv=ImageDraw.Draw(cover,"RGBA")
    notebook(cv,74,140,684,329)
    txt(cv,136,193,"MY FIRST",52,INK,"headline")
    txt(cv,133,265,"EMERALD",83,INK,"headline")
    txt(cv,136,378,"NUZLOCKE",48,INK,"headline")
    icon(cv,1016,272,104,"water",26)
    icon(cv,1129,507,65,"rock",74)
    mica(cover,842,705,521,"panic","scared")
    box(cv,(90,542,500,598),INK,r=14)
    txt(cv,115,570,"FICTIONAL REENACTMENT",23,PALE,"mono","lm")
    entries.append(save(out/"final/thumbnail.png",cover))
    write(out/"trainer-assets/character-manifest.json",{"trainer":"Mica","version":1,
          "views":["front","side","three-quarter","back"],"poses":list(POSES),
          "personality":"Overprepared in writing, impatient under pressure, comes to trust the team.",
          "signature":"Asymmetrical hair, turquoise bar clip, coral field jacket, notebook.",
          "speciesTreatment":"Nonfigurative original type emblems. Named Pokémon are shown as data and referenced in narration."})
    write(out/"reports/asset-rights-manifest.json",{"originalArt":entries,"referenceUsedInExport":False,
          "commercialScope":"Manifest records the media origins and is not permission from the Pokémon rights holders.",
          "voice":{"model":"Kokoro 82M v1.0","stock":"af_heart","license":"Apache-2.0",
                   "source":"https://huggingface.co/hexgrad/Kokoro-82M"},
          "score":"Original synthesized cue set in animation-studio/pokemon/soundtrack.py",
          "footage":[],"officialGameArtworkUsed":False})
    print(f"Exported {len(entries)} authored illustrations.")
