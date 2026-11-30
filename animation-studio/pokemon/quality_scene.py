"""Character-cutout staging for the Emerald quality demo."""
from bisect import bisect_right
from functools import lru_cache
from math import cos, pi, sin
from random import Random

from PIL import Image, ImageDraw, ImageOps

from drawing import W, H, box, ellipse, ease, line, poly, put, star, txt
from pokemon_art import INK, PALE, AMBER, WATER, ROCK, HOT
from shared import FPS


@lru_cache(maxsize=32)
def bitmap(path, background=False):
    with Image.open(path) as source:
        if background:
            return ImageOps.fit(source.convert("RGB"),(W+80,H+45),Image.Resampling.LANCZOS)
        crop=source.getchannel("A").point(lambda a:255 if a>=112 else 0).getbbox()
        return source.crop(crop)


@lru_cache(maxsize=300)
def cutout(path,height,flipped,squash,angle):
    art=bitmap(path)
    width=round(art.width*height/art.height/squash)
    art=art.resize((width,round(height*squash)),Image.Resampling.LANCZOS)
    if flipped:
        art=ImageOps.mirror(art)
    if angle:
        art=art.rotate(angle,Image.Resampling.BICUBIC,expand=True)
    return art


def actor(im,path,x,y,size,*,flip=False,squash=1,angle=0,shadow=True):
    if shadow:
        d=ImageDraw.Draw(im,"RGBA")
        ellipse(d,(x-size*.41,y-8,x+size*.41,y+13),(27,30,22,62),None)
        ellipse(d,(x-size*.24,y-4,x+size*.24,y+8),(27,26,24,78),None)
    art=cutout(path,round(size),flip,round(squash,2),round(angle))
    put(im,art,x,y)


def air(d,frame,soil=False):
    for i in range(14):
        x=(i*97+frame*(1.3+(i%5)*.24))%1390-52
        y=(170+(i*149)%480)+13*sin(i+frame/64)
        r=(.6+i%4)*(.72+.28*sin(i+frame/16))
        color=(235,209,151,145 if soil else 98)
        ellipse(d,(x-r,y-r,x+r,y+r),color,None)


def grass(d,t):
    rng=Random(879)
    for i in range(46):
        side=-1 if i<23 else 1
        x=(104+side*(i%23)*8) if side<0 else (1042+(i%23)*13)
        y=724+rng.randrange(3,34)
        height=rng.randrange(27,122)
        wave=sin(t*2.8+.26*i)*13
        color=("#586237","#778144","#435836","#849050")[i%4]
        poly(d,[(x-11,y),(x+15+wave,y-height),(x+13+wave*.4,y-height//2),(x+13,y)],color,None)


def slate(d,label,detail=None):
    box(d,(41,37,43+max(194,len(label)*11),75),(29,31,43,227),r=10)
    txt(d,58,57,label,16,PALE,"mono","lm")
    if detail:
        txt(d,42,96,detail,24,PALE,"text",stroke=2)


def field_note(d,x,y,angle=0):
    pts=[(x-81,y-34),(x+68,y-44+angle),(x+81,y+40+angle),(x-64,y+53)]
    poly(d,pts,"#e4c28d",INK,5)
    poly(d,[(x-70,y-26),(x+53,y-36+angle),(x+65,y+32+angle),(x-55,y+42)],"#fff0c8",INK,2)
    box(d,(x-24,y-38,x+26,y-20),"#6b686b",INK,6)
    for i in range(3):
        line(d,[(x-46,y-8+i*13),(x+33,y-15+i*13+angle)],"#b89470",3)


class QualityScene:
    def __init__(self,beat):
        self.b=beat
        self.layout=beat["quality"]
        self.plate=bitmap(self.layout["plate"]["path"],True)
        self.mica_poses=self.layout["poses"]
        self.cast=self.layout["cast"]
        self.kind=beat["id"]
        self.motion=beat["quality"]["motion"]
        self.times=self.motion["localFrames"]
        teaser=self.layout.get("teaser")
        self.teaser=(teaser,QualityScene(teaser["beat"])) if teaser else None

    def local(self,frame):
        cam=self.motion["camera"]
        key=bisect_right([m["frame"] for m in cam],frame)-1
        x,y=cam[max(key,0)]["view"]
        t=frame/FPS
        return self.plate.crop((x+round(6*sin(t)),y,x+W+round(6*sin(t)),y+H)).copy()

    def char(self,im,species,pose,x,y,size,**opts):
        actor(im,self.cast[species]["poses"][pose]["path"],x,y,size,**opts)

    def trainer(self,im,pose,x,y,size,**opts):
        actor(im,self.mica_poses[pose]["path"],x,y,size,**opts)

    def frame(self,frame,animatic=False):
        if self.teaser and frame<self.teaser[0]["frames"]:
            cue,arena=self.teaser
            return arena.frame(cue["sourceFrame"]+frame)
        img=self.local(frame)
        d=ImageDraw.Draw(img,"RGBA")
        if self.kind=="meet-clip":
            self.porch(img,d,frame)
        elif self.kind=="wrong-button":
            self.route(img,d,frame)
        else:
            self.battle(img,d,frame)
        slate(d,"FICTIONAL EMERALD ADVENTURE")
        return img

    def porch(self,im,d,f):
        t=f/FPS
        bite,hold=self.times["bite"],self.times["hold"]
        anticipation=ease((f-bite+15)/15)
        landed=ease((f-bite)/12)
        release=ease((f-hold)/18)
        close=self.motion["camera"][1]["frame"]<=f
        x=823-(160 if close else 77)*anticipation+19*landed
        y=(515 if not close else 570)-36*sin(landed*pi)
        pose=("three-quarter-neutral" if f<bite-8 else ("side-attack" if f<bite+12 else "three-quarter-happy"))
        air(d,f)
        self.trainer(im,"kneel" if f<bite else ("double-take" if f<hold-4 else "grin"),
                     375 if not close else 297,657,433 if not close else 506)
        field_note(d,x-121+37*release,y-34,1-18*landed)
        self.char(im,"mudkip",pose,x,y,257 if not close else 354,squash=1-.09*sin(landed*pi),angle=2*sin(f/9))
        if f>=hold:
            txt(d,x+146,211,"CLIP",47,PALE,"headline","mm",2)
        if 0<=f-bite<16:
            for i in range(8):
                at=(f-bite)/16
                star(d,x-54+at*91*cos(i*2.399),y-116+at*69*sin(i*2.399),10*(1-at),PALE)

    def route(self,im,d,f):
        reveal,wrong,flight=(self.times[k] for k in ("emerge","wrong","flee"))
        t=f/FPS
        arrival=ease((f-reveal)/22)
        exit=ease((f-flight)/25)
        insert=wrong-7 <= f < wrong+14
        self.trainer(im,"run" if f<reveal else ("double-take" if f<flight else "disappointed"),
                     309+74*ease(f/37),665,440 if f<flight else 361,angle=1.4*sin(t*5))
        self.char(im,"mudkip","three-quarter-confused" if f>=wrong else "side-neutral",614,644,173,
                  angle=2*sin(t*3))
        if f>=reveal and exit<1:
            pose="side-neutral" if f<wrong else ("three-quarter-confused" if f<flight else "side-attack")
            self.char(im,"poochyena",pose,1021-165*arrival+347*exit,581-26*sin(pi*exit),215,
                      angle=3.5*sin(pi*arrival))
        grass(d,t)
        air(d,f)
        if insert:
            d.rectangle((0,0,W,H),fill=(29,36,34,97))
            box(d,(505,227,1046,430),"#382c3c",INK,23,6)
            box(d,(544,271,746,378),"#e4ca99",INK,13,4)
            box(d,(792,271,1004,378),HOT if f>=wrong else "#e4ca99",INK,13,4)
            txt(d,646,326,"BAG",32,INK,"headline","mm")
            txt(d,898,326,"RUN",32,INK,"headline","mm")
            star(d,648+244*ease((f-wrong+7)/7),396,13,AMBER)
        if f>=flight:
            p=(f-flight)/22
            if 0<=p<1:
                for j in range(10):
                    x=863+j*13+120*p
                    y=589-24*sin(pi*p)*sin(j*2.9)
                    r=9*(1-p)
                    ellipse(d,(x-r,y-r,x+r,y+r),(224,202,162,130),None)

    def battle(self,im,d,f):
        wind,hit,recover,switch=(self.times[k] for k in ("wind-up","impact","recover","switch"))
        event=self.motion["action"]
        x1,y1,x2,y2=(563,640,1002,520)
        after=f-hit
        tight=self.motion["camera"][1]["frame"]<=f<self.motion["camera"][2]["frame"]
        if tight:
            x1,y1,x2,y2=(542,664,1035,535)
        recoil=0 if after<0 else 61*ease(after/5)*(1-ease((after-7)/14))
        stage="side-battle-ready" if f<wind else ("side-damage" if hit<=f<recover else "three-quarter-scared")
        enemy="side-attack" if wind<=f<recover else "side-battle-ready"
        self.trainer(im,"shield" if f<hit+16 else "double-take",251 if not tight else 220,698,
                     535 if not tight else 575,angle=sin(f*.20)*(3 if abs(after)<9 else 0))
        self.char(im,"nosepass",enemy,x2,y2,298 if not tight else 342,flip=True,
                  squash=1-.08*sin(ease((f-wind)/19)*pi),angle=-5*sin(ease((f-wind)/27)*pi))
        if f<switch:
            self.char(im,"mudkip",stage,x1-recoil,y1-21*sin(max(0,1-min(1,after/17))*pi),244 if not tight else 305,
                      angle=recoil/5,squash=1-recoil*.0013)
        else:
            self.char(im,"shroomish","side-battle-ready",x1-21*ease((f-switch)/17),y1,218,
                      squash=1-.12*sin(ease((f-switch)/19)*pi))
        air(d,f,True)
        if f>=wind and f<hit:
            pass_time=ease((f-wind)/max(1,hit-wind))
            for i in range(4):
                progress=max(0,pass_time-.07*i)
                bx=x2+(x1-x2)*progress+i*7
                by=y2+(y1-y2-97)*progress-(96+i*20)*sin(progress*pi)
                r=(18+i*6)*(1+.17*sin(17*progress))
                pts=[(bx+r*cos(k*pi/3+f*.057),by+r*.84*sin(k*pi/3+f*.057)) for k in range(6)]
                poly(d,pts,ROCK,INK,4)
                line(d,[pts[0],pts[1],pts[2]],PALE,3)
                line(d,[(bx+20,by+11),(bx+72+i*11,by-11)],(236,209,166,180),3)
        if 0<=after<23:
            p=after/23
            if after<3:
                star(d,x1,y1-111,118*(1-p),PALE)
            for i in range(21):
                k=i*2.399
                x=x1+158*p*cos(k)
                y=y1-110+96*p*sin(k)
                r=max(1,round(11*(1-p)))
                ellipse(d,(x-r,y-r,x+r,y+r),(214,168,121,168),None)
        if hit+7<=f<switch:
            old=event["before"]["hp"]; current=event["after"]["hp"]; maximum=event["after"]["maxHP"]
            hp=round(old+(current-old)*ease((f-hit-6)/10))
            box(d,(58,119,328,191),(36,34,45,221),r=11)
            txt(d,74,136,f"CLIP      {hp} / {maximum} HP",15,PALE,"mono")
            box(d,(75,165,310,177),"#584d52",r=5)
            box(d,(75,165,75+235*hp/maximum,177),HOT if hp<=15 else AMBER,r=5)
