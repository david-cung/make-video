"""Animate the original Marsh Trial boards and prepare the existing Remotion stack."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from hashlib import sha256
from math import cos, pi, sin
from pathlib import Path
from random import Random
import shutil
import subprocess
import sys

from PIL import Image, ImageDraw, ImageOps

from drawing import W, H, INK, CREAM, box, ease, ellipse, line, poly, put, star, txt
from shared import FPS, ROOT, digest, read, write
from render import validate

OUT=ROOT/"output/original-storytime"
WORK=ROOT/".cache/original-storytime"
BGS={
    "falling-rock":"stone-hall","the-rules":"hillside-town","clip":"research-porch",
    "run-away":"coastal-grass","receipt":"woodland-roots","hall":"stone-hall",
    "switch":"stone-hall","finish":"stone-hall",
}
AMBER="#f4c477"
WATER="#8eddd7"
ORANGE="#e47e54"
GREEN="#bce5a0"
EMPTY=(0,0,0,0)
CAST={
    "falling-rock":["mica","clip","bellwader"],"the-rules":["mica"],"clip":["mica","clip"],
    "run-away":["mica","clip","hedgerunner"],"receipt":["mica","clip","receipt"],
    "hall":["mica","clip","kiln-crab","bellwader"],"switch":["mica","clip","receipt","bellwader"],
    "finish":["mica","clip","receipt","bellwader"],
}
BEAT_DESCRIPTIONS={
    "falling-rock":"Wind-up, rock crosses the floor, Clip reels; Mica raises a clipboard.",
    "the-rules":"Mica runs out of the hillside town; one quick notebook insert.",
    "clip":"Clip snatches the clipboard in the porch two-shot, then keeps it in the reverse.",
    "run-away":"Grass parts, the hare enters, Mica strikes the Run bell, the hare exits.",
    "receipt":"Clip loops around Receipt twice while she keeps the same expression.",
    "hall":"Two distinct water impacts and a match cut; the Bellwader interrupts the victory pose.",
    "switch":"Hold on Clip's reaction, clear the field, and let Receipt fly across the vacated space.",
    "finish":"Receipt's silk catches the stone, the Bellwader stumbles; find the bite in the notebook.",
}


@lru_cache(maxsize=24)
def plate(name):
    with Image.open(OUT/"images"/(name+".png")) as source:
        return ImageOps.fit(source.convert("RGB"),(W,H),Image.Resampling.LANCZOS)


@lru_cache(maxsize=185)
def cutout(name,height,flip,tilt):
    with Image.open(OUT/"images"/(name+".png")) as source:
        width=round(source.width*height/source.height)
        layer=source.resize((width,height),Image.Resampling.LANCZOS)
    if flip:
        layer=ImageOps.mirror(layer)
    if tilt:
        layer=layer.rotate(tilt,Image.Resampling.BICUBIC,expand=True)
    return layer


def actor(im,name,x,y,height,*,flip=False,tilt=0,shadow=True,step=0):
    if shadow:
        d=ImageDraw.Draw(im,"RGBA")
        ellipse(d,(x-height*.36,y-8,x+height*.42,y+11),(29,31,25,70),None)
    layer=cutout(name,max(60,round(height/4)*4),flip,round(tilt/2)*2)
    put(im,layer,x,y+step)


def camera(im,focus):
    if focus is None:
        return im
    return im.crop(focus).resize((W,H),Image.Resampling.BILINEAR)


def glow(d,f,warm=True):
    for i in range(15):
        x=(i*227+f*(1.15+i%3*.41))%1380-30
        y=140+(i*113)%490+14*sin(f/91+i)
        r=1.2+(i%4)*.6
        ellipse(d,(x-r,y-r,x+r,y+r),(255,226,156,110) if warm else (190,229,185,107),None)


def grasses(d,f):
    rng=Random(542)
    for i in range(27):
        x=(rng.choice((20,122,1144,1263)))+rng.randint(-50,50)
        y=744+rng.randint(-17,19)
        s=rng.randint(40,117)
        delta=19*sin(f*.18+i*.6)
        poly(d,[(x-10,y),(x+21+delta,y-s),(x+15+delta*.5,y-s*.48),(x+10,y)],
             ("#485a34","#70824a","#485d3d")[i%3],None)


def notebook(d,x,y,s=1,damage=False,words=None):
    p=lambda pts:[(x+u*s,y+v*s) for u,v in pts]
    outline=[(-93,-53),(88,-61),(97,66),(-102,75)]
    if damage:
        outline=[(-93,-53),(11,-58),(15,-42),(28,-50),(35,-40),(46,-50),(88,-61),(97,66),(-102,75)]
    poly(d,p(outline),"#e7bf87",INK,4)
    clipped=[(-82,-41),(85,-50),(86,54),(-90,63)]
    if damage:
        clipped=[(-82,-41),(7,-45),(18,-31),(31,-39),(39,-19),(56,-37),(85,-50),(86,54),(-90,63)]
    poly(d,p(clipped),"#fff0c9",INK,2)
    for i in range(4):
        line(d,p([(-69,-23+i*18),(68,-27+i*18)]),"#d0af8f",2)
    box(d,(x-25*s,y-57*s,x+25*s,y-39*s),"#95947f",INK,5)
    if words:
        txt(d,x,y+7*s,words,round(24*s),INK,"mono","mm")


def bell(d,x,y,s,ring,bag=False):
    box(d,(x-112*s,y-38*s,x+112*s,y+32*s),"#c89563",INK,11)
    ellipse(d,(x-76*s,y-70*s,x-2*s,y+9*s),"#e9c08f",INK,4)
    poly(d,[(x+21*s,y+2*s),(x+27*s,y-52*s),(x+62*s,y-61*s),
            (x+87*s,y-22*s),(x+94*s,y+4*s)],"#f4b552",INK,4)
    ellipse(d,(x+49*s,y-70*s,x+66*s,y-53*s),ORANGE,INK,3)
    if ring:
        d.arc((x+12*s,y-106*s,x+110*s,y-8*s),193,342,"#fff2b5",4)
        star(d,x+87*s,y-69*s,21,AMBER)
    txt(d,x-38*s,y+20*s,"SNACK",round(15*s),INK,"mono","mm")
    txt(d,x+57*s,y+20*s,"RUN",round(15*s),INK,"mono","mm")


def rock(d,x,y,r,angle):
    points=[(x+r*cos(i*pi/3+angle),y+r*.77*sin(i*pi/3+angle)) for i in range(6)]
    poly(d,points,"#a28774",INK,5)
    poly(d,[points[0],points[1],points[2],(x-7,y+2)],"#685666",None)
    line(d,[points[3],points[4],points[5]],"#e6c9a5",3)


def cloud(d,x,y,a,kind="dust"):
    if not 0<=a<1:
        return
    for i in range(24):
        angle=i*2.39996
        red=15+155*a*(.60+((i*7)%9)/20)
        px=x+red*cos(angle)
        py=y+red*.55*sin(angle)-35*a
        r=max(1,round((1-a)*(2+i%6)))
        tint=(245,201,127,170) if kind=="dust" else (205,246,217,209)
        ellipse(d,(px-r,py-r,px+r,py+r),tint,None)


def jet(d,x,y,ex,ey,a):
    if not 0<=a<=1:
        return
    for i in range(15):
        u=max(0,a*1.6-i*.047)
        if u>1:
            continue
        xx=x+(ex-x)*u
        yy=y+(ey-y)*u-37*sin(pi*u)
        r=10+min(30,(14-i)*2)
        ellipse(d,(xx-r,yy-r*.38,xx+r,yy+r*.38),WATER if i%2 else "#d5f6e4",None)


def marks(beat):
    lead=beat["leadFrames"]
    points=[lead+round(x["startSample"]*FPS/48000) for x in beat["selected"]["sentences"]]
    key=beat["id"]
    match key:
        case "falling-rock": return 33,min(points[1],90)
        case "the-rules": return (points[-1],)
        case "clip": return points[1]+12,points[2],points[3]
        case "run-away": return 23,points[2]+9,points[3]+8,points[4]
        case "receipt": return points[1],points[2],points[3]
        case "hall": return 23,48,points[1],points[1]+26,beat["frames"]-39
        case "switch": return points[2],points[3]+6
        case "finish": return 37,points[1]+17,points[2],points[3],points[4]
        case _: raise ValueError(f"Unknown story beat: {key}")


def frame(beat,f):
    key=beat["id"]
    t=f/FPS
    n=beat["frames"]
    scene=BGS[key]
    if key=="finish" and f>=marks(beat)[2]:
        scene="sandstone-town"
    im=plate(scene).copy()
    d=ImageDraw.Draw(im,"RGBA")
    glow(d,f,key in {"falling-rock","hall","switch","finish"})
    crop=None
    if key=="falling-rock":
        hit,reverse=marks(beat)
        pull=ease((f-5)/25)
        recoil=82*ease((f-hit)/9)*(1-ease((f-hit-9)/20))
        actor(im,"bellwader-1" if f<hit+17 else "bellwader-0",1030,550,382,tilt=-4*sin(t*8))
        actor(im,"clip-0" if f<hit else "clip-2",587-recoil,648,269,tilt=recoil*.15,step=-12*sin(pull*pi))
        actor(im,"mica-shield" if f<reverse else "mica-double-take",258,689,498 if f>=reverse else 445)
        if f<hit+17:
            rock(d,1000-414*pull,298+232*pull-112*sin(pull*pi),35+17*pull,f*.13)
        if f>=hit:
            cloud(d,592,615,(f-hit)/28)
            if f-hit<4:
                star(d,568,528,116-(f-hit)*12,CREAM)
        if hit+5<f<reverse-3:
            crop=(232,115,1144,628)
        if f>=reverse:
            crop=(0,75,966,618)
    elif key=="the-rules":
        note,=marks(beat)
        x=67+602*ease(f/(note+8))
        y=630-34*sin(pi*min(1,f/n))
        actor(im,"mica-run",x+60,y,340,step=-12*abs(sin(f*.79)),tilt=2*sin(f*.66))
        grasses(d,f)
        if f>=note:
            d.rectangle((0,0,W,H),fill=(45,39,37,93))
            notebook(d,719,381,2.84,words="FIRST MEET")
            if f>note+19:
                star(d,965,350,24,ORANGE)
    elif key=="clip":
        bite,name,reverse=marks(beat)
        close=name<=f
        step=ease((f-bite+12)/18)
        x=868-149*step
        y=(577 if not close else 601)-19*sin(pi*step)
        actor(im,"mica-kneel" if f<bite else ("mica-double-take" if f<reverse else "mica-grin"),
              335,662,454)
        actor(im,"clip-1" if bite-7<=f<bite+10 else "clip-0",x,y,266,tilt=-5*sin(step*pi))
        drift=ease((f-bite)/28)
        notebook(d,x+146-40*drift,y-119+53*drift,.73,damage=f>=bite)
        if 0<=f-bite<16:
            cloud(d,x-42,y-113,(f-bite)/16)
        if close:
            crop=(388,126,1268,621)
        if f>=reverse:
            txt(d,1014,269,"CLIP",70,CREAM,"headline","mm",3)
    elif key=="run-away":
        entry,ring,exit,stare=marks(beat)
        approach=ease((f-entry)/25)
        out=ease((f-exit)/19)
        actor(im,"mica-run" if f<entry else ("mica-double-take" if f<stare else "mica-disappointed"),
              291+57*ease(f/31),686,423,step=-6*sin(f*.8) if f<entry else 0)
        actor(im,"clip-0",627,646,190,flip=f>=stare,tilt=-6*ease((f-stare)/9))
        if f>=entry and out<1:
            pose=1 if f>=exit else (0 if f<ring else 2)
            actor(im,"hedgerunner-"+str(pose),1111-196*approach+492*out,
                  620-44*sin(pi*out),270 if pose!=1 else 184,tilt=-3*sin(pi*out))
        grasses(d,f)
        if ring-8<=f<ring+13:
            d.rectangle((0,0,W,H),fill=(31,34,31,130))
            bell(d,657,389,2.84,f>=ring)
        elif f>=stare:
            crop=(36,133,996,673)
    elif key=="receipt":
        name,go,look=marks(beat)
        done=max(1,look-go)
        p=min(1,max(0,(f-go)/done))
        phase=4*pi*p
        x=884-211*cos(phase) if f>=go else 443+230*ease(f/go)
        y=598+54*sin(phase)
        actor(im,"mica-kneel" if f<look else "mica-grin",248,690,414)
        if y<=609:
            actor(im,"clip-1" if go<=f<look else "clip-0",x,y,167,flip=sin(phase)>0,step=-11*abs(sin(f*.72)))
        actor(im,"receipt-0",872,600,266,tilt=1*sin(f*.2))
        if y>609:
            actor(im,"clip-1" if go<=f<look else "clip-0",x,y,167,flip=sin(phase)>0,step=-16*abs(sin(f*.72)))
        grasses(d,f)
        if name<=f<go:
            txt(d,877,211,"RECEIPT",67,CREAM,"headline","mm",3)
        if f>=look:
            crop=(418,137,1266,614)
    elif key=="hall":
        w1,h1,w2,h2,boss=marks(beat)
        cycle=0 if f<w2-3 else 1
        wind,hit=(w1,h1) if cycle==0 else (w2,h2)
        before_boss=f<boss
        done=ease((f-hit)/12)
        xx=933+87*done if before_boss else 1000
        yy=558-32*sin(pi*done)
        if before_boss:
            actor(im,f"kiln-crab-{cycle if f<hit else 2}",xx,yy,253,tilt=14*done,flip=False)
        else:
            actor(im,"bellwader-0",1010,558,413)
        actor(im,"mica-grin" if f<h2+16 else "mica-double-take",270,693,410)
        actor(im,"clip-1" if wind-7<=f<hit+11 else "clip-0",566,642,231,
              tilt=-4*sin(t*12) if wind<=f<=hit else 0)
        if before_boss:
            jet(d,627,486,928,440,(f-wind)/(hit-wind))
            cloud(d,959,489,(f-hit)/18,"water")
            if hit-2<=f<hit+3:
                star(d,928,465,95,CREAM)
            if w2+8<=f<h2+13:
                crop=(303,196,1228,716)
        else:
            crop=(370,45,1280,557)
    elif key=="switch":
        hold,send=marks(beat)
        actor(im,"bellwader-0",1076,533,310)
        if f<send+13:
            actor(im,"clip-2" if f<hold else "clip-0",641-290*ease((f-send)/13),652,218,flip=f>=send)
        actor(im,"mica-kneel" if f<hold else "mica-shield",264,689,504)
        if f>=send:
            p=ease((f-send)/24)
            actor(im,"receipt-1",458+438*p,579-103*sin(pi*p),235,
                  tilt=10*sin(f*.43),shadow=False)
        if f<hold:
            crop=(0,102,1010,670)
    else:
        catch,fall,win,back,payoff=marks(beat)
        turn=ease((f-fall)/13)
        if f<win:
            actor(im,"bellwader-1" if f<catch else "bellwader-2",1027+136*turn,566+76*turn,352,
                  tilt=-31*turn)
            actor(im,"receipt-1" if f<fall else "receipt-2",686,542-33*sin(f*.14),283,
                  tilt=5*sin(f*.54),shadow=False)
            actor(im,"mica-shield",269,704,470)
            arrive=ease(f/max(1,catch))
            xx=1013-281*arrive
            yy=302+129*arrive-84*sin(arrive*pi)
            if f<fall:
                rock(d,xx,yy,52,f*.11)
            if catch-7<=f<fall:
                for i in range(12):
                    a=i*2*pi/12
                    line(d,[(686+27*cos(a),440+27*sin(a)),(xx+51*cos(a),yy+33*sin(a))],"#e1edbd",3)
                for r in (38,53,71):
                    d.arc((xx-r,yy-r,xx+r,yy+r),f*7,f*7+262,GREEN,3)
            cloud(d,1101,578,(f-fall)/24)
        else:
            actor(im,"mica-grin" if f<back else "mica-kneel",438,680,460)
            actor(im,"receipt-2",895,570+17*sin(f*.36),246,shadow=False)
            actor(im,"clip-0",696,644,213,tilt=3*sin(f*.21))
            if f>=back:
                notebook(d,763,482,1.5,damage=True,words="PLAN")
            if f>=payoff:
                d.rectangle((0,0,W,H),fill=(36,29,29,104))
                notebook(d,670,385,3.9,damage=True,words="PLAN")
                poly(d,[(568,348),(610,337),(624,359),(650,341),(666,367),(694,350),(711,369),
                        (683,399),(554,392)],"#d0a276",INK,3)
                if f>=n-9:
                    im=Image.blend(im,Image.new("RGB",(W,H),INK),ease((f-n+9)/9))
    return camera(im,crop)


def compose_clip(beat,target):
    total=beat["frames"]
    ffmpeg=["ffmpeg","-nostdin","-v","error","-y","-f","rawvideo","-pix_fmt","rgb24","-s",f"{W}x{H}",
            "-r",str(FPS//2),"-i","-","-vf","fps=24,scale=1920:1080:flags=lanczos",
            "-filter_threads","1","-c:v","libx264","-threads","2","-preset","veryfast","-crf","18",
            "-pix_fmt","yuv420p","-bf","0","-frames:v",str(total),"-an"]
    temp=target.with_suffix(".partial.mp4")
    with subprocess.Popen([*ffmpeg,str(temp)],stdin=subprocess.PIPE) as proc:
        for f in range(0,total,2):
            proc.stdin.write(frame(beat,f).tobytes())
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError(f"Could not encode {beat['id']}")
    validate(temp,total)
    temp.replace(target)
    print(f"[PICTURE] {beat['id']} {total} frames",flush=True)
    return target


def prepare(plan):
    clips=OUT/"animated-clips"
    bound=[]
    art=[{"file":str(p.relative_to(OUT)),"source":"Original studio image generation","sha256":digest(p)}
         for p in sorted((OUT/"images").rglob("*.png"))]
    write(OUT/"images/manifest.json",art)
    write(OUT/"storyboard.json",{
      "title":plan["title"],"fictional":True,"fps":FPS,"duration":plan["duration"],
      "shots":[{"id":b["id"],"startFrame":b["startFrame"],"frames":b["frames"],
        "characters":CAST[b["id"]],"background":BGS[b["id"]],"animation":BEAT_DESCRIPTIONS[b["id"]],
        "localActionFrames":marks(b),"narration":b["narration"]} for b in plan["beats"]]})
    script=["# "+plan["title"],"","An original animated fictional story about the Marsh Trial.",""]
    for b in plan["beats"]:
        script.extend((f"## {b['startFrame']/FPS:.2f}s · {b['id'].replace('-',' ').title()}","",b["narration"],""))
    (OUT/"script.md").write_text("\n".join(script))
    shutil.copyfile(OUT/"narration/narration.wav",OUT/"narration.wav")
    shutil.copyfile(OUT/"narration/pilot.srt",OUT/"subtitles.en.srt")
    handoff=[]
    for b in plan["beats"]:
        dst=clips/(b["id"]+".mp4")
        handoff.append({"name":b["id"],"file":f"animated-clips/{dst.name}","from":b["startFrame"],"frames":b["frames"]})
        bound.append((b,dst))
    props={"totalFrames":plan["frames"],"clips":handoff,"titleAt":plan["beats"][1]["startFrame"]+5,
           "title":plan["title"]}
    write(WORK/"remotion-props.json",props)
    return bound


def main():
    p=argparse.ArgumentParser()
    p.add_argument("stage",choices=("prepare","picture","stills"))
    args=p.parse_args()
    plan=read(OUT/"narration/narration-timeline.json")
    jobs=prepare(plan)
    if args.stage=="stills":
        for b,picture in jobs:
            for i,f in enumerate(dict.fromkeys((5,*marks(b),b["frames"]-10))):
                frame(b,min(f,b["frames"]-1)).resize((640,360)).save(WORK/f"test-{b['id']}-{i}.jpg")
    if args.stage=="picture":
        sig=sha256((digest(Path(__file__))+"".join(digest(p) for p in sorted((OUT/"images").glob("*.png")))+
                    digest(OUT/"narration/narration-timeline.json")).encode()).hexdigest()
        stamp=WORK/"picture-revision.json"
        existing=read(stamp) if stamp.is_file() else {}
        missing=[(b,p) for b,p in jobs if not p.is_file() or existing.get(b["id"])!=sig]
        with ProcessPoolExecutor(max_workers=4) as pool:
            pending=[(b,p,pool.submit(compose_clip,b,p)) for b,p in missing]
            for b,p,future in pending:
                future.result()
                existing[b["id"]]=sig
                write(stamp,existing)


if __name__=="__main__":
    main()
