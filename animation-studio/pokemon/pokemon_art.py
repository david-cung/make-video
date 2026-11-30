"""Original Mica, Hoenn-inspired paper stages, and nonfigurative type emblems."""
from functools import lru_cache
from math import cos, pi, sin
from random import Random

import numpy as np
from PIL import Image, ImageDraw

from drawing import (W,H,box,ellipse,ease,limb,line,mouth,poly,put,star,txt)

INK="#211e35"
PALE="#fff2d5"
AMBER="#f9b773"
VIOLET="#aa9bd7"
HOT="#e86b67"
WATER="#71d7df"
GRASS="#a8d88a"
ROCK="#dcac88"
COLOR={"water":WATER,"grass":GRASS,"rock":ROCK,"ground":"#e1bc72","dark":VIOLET,
       "electric":"#f3d85d","fire":"#f48a69","ice":"#aaddf2","psychic":"#eb9fc7","flying":"#b7c7f2",
       "normal":"#eee2ca","bug":GRASS,"fighting":"#ed9c71","poison":VIOLET,"steel":"#bac7cd",
       "dragon":"#c3bdff","ghost":VIOLET}
SKIN="#bb7c65"
LIGHT="#e2aa81"
HAIR="#293040"
COAT="#b85c5b"
SUN="#e68b69"
PANTS="#34465c"

ENV={
 "town":("#f4bd9d","#e09d83","#648d76","#b4b280","town"),
 "lab":("#374256","#34425b","#31485a","#667982","interior"),
 "route":("#97bcc0","#80a6a2","#5d8e7f","#9eb982","grass"),
 "forest":("#597b79","#709989","#3b716c","#6b9478","woods"),
 "cave":("#56516b","#85707a","#574e6b","#958083","cave"),
 "beach":("#e4a893","#e3beab","#6196a0","#dcb589","beach"),
 "mountain":("#9ea9c2","#b1a4b7","#727c96","#a5909d","mountain"),
 "center":("#b89499","#ddac98","#756775","#b48c8c","interior"),
 "gym":("#826e78","#b9a185","#6c626c","#9a8584","gym"),
 "arena":("#413a56","#706177","#544865","#9a8584","arena"),
 "victory-road":("#534862","#7b657c","#474765","#948586","cave"),
 "league":("#8a8aa7","#dfb58d","#555e79","#a8a1a2","town"),
}

# Original limb paths are pose drawings, not transforms of a rigid avatar.
POSES={
 "choose":(0,0,((198,293),(223,335)),((379,262),(441,234)),((233,398),(213,487)),((331,408),(354,486))),
 "throw":(24,17,((205,281),(147,254)),((395,246),(486,209)),((227,417),(184,487)),((350,390),(408,485))),
 "walk-left":(-6,-5,((206,310),(184,338)),((365,282),(397,257)),((202,410),(161,489)),((341,426),(405,477))),
 "walk-right":(7,-2,((211,275),(172,253)),((366,316),(337,343)),((276,403),(324,492)),((302,424),(243,489))),
 "run":(29,9,((207,286),(149,305)),((398,260),(456,214)),((234,410),(145,441)),((363,387),(435,454))),
 "celebrate":(2,-26,((198,261),(168,150)),((378,241),(435,155)),((224,400),(203,487)),((347,397),(389,487))),
 "panic":(5,-11,((204,283),(221,184)),((368,277),(342,183)),((217,407),(179,485)),((373,395),(411,486))),
 "think":(-6,2,((209,323),(273,363)),((364,290),(303,235)),((234,405),(219,487)),((330,408),(353,488))),
 "command":(13,2,((207,320),(217,362)),((377,272),(468,239)),((220,396),(179,486)),((349,396),(394,488))),
 "cry":(-11,35,((206,315),(253,239)),((363,316),(328,247)),((243,415),(228,486)),((328,409),(346,486))),
 "facepalm":(-13,11,((212,300),(241,171)),((365,316),(392,357)),((236,413),(217,487)),((326,405),(344,488))),
 "shock":(1,-10,((195,259),(141,206)),((385,265),(437,198)),((218,408),(176,488)),((348,406),(393,488))),
 "defeated":(-12,37,((207,350),(237,390)),((363,352),(349,397)),((235,412),(219,487)),((324,427),(343,486))),
 "confident":(0,-7,((193,304),(230,333)),((374,302),(339,329)),((235,414),(216,486)),((322,401),(368,488))),
 "talk":(0,1,((205,316),(237,346)),((376,291),(425,268)),((232,400),(215,485)),((327,412),(354,485))),
 "brace":(10,16,((193,310),(158,288)),((398,314),(451,311)),((219,406),(155,481)),((360,394),(426,476))),
}
EXP={"neutral":(13,3,"soft",0),"excited":(18,4,"grin",-4),"determined":(12,8,"teeth",16),
 "happy":(8,2,"smile",-8),"deadpan":(7,5,"line",0),"scared":(25,1,"scream",-9),
 "embarrassed":(13,-8,"slant",5),"worried":(15,-7,"frown",-20),
 "angry":(12,8,"teeth",19),"sad":(10,-9,"frown",-22),"tearful":(10,-3,"small",-24),
 "focus":(13,8,"soft",6)}

def contour(draw,points,fill,stroke=5):
    poly(draw,points,fill,INK,stroke)

def palm(d,x,y,kind,tone=LIGHT):
    if kind=="point":
        contour(d,[(x-18,y-14),(x+9,y-16),(x+46,y-22),(x+50,y-10),(x+18,y),(x+18,y+13),(x-17,y+14)],tone,4)
    elif kind=="open":
        contour(d,[(x-17,y+13),(x-25,y-13),(x-20,y-25),(x-11,y-18),(x-8,y-39),
                   (x+3,y-40),(x+8,y-15),(x+16,y-29),(x+27,y-23),(x+20,y+15),(x+4,y+22)],tone,4)
    else:
        box(d,(x-18,y-15,x+19,y+15),tone,INK,7,4)
        line(d,[(x-1,y-8),(x+7,y-4),(x+5,y+5)],"#996657",3)


@lru_cache(maxsize=384)
def trainer(pose,expression,view="three-quarter",cue="X",size=480,blink=False):
    im=Image.new("RGBA",(550,525))
    d=ImageDraw.Draw(im)
    dx,dy,left,right,leg1,leg2=POSES[pose]
    center=290+dx
    chest=253+dy
    hip=chest+91 if dy<20 else chest+73
    for i,(knee,foot) in enumerate((leg2,leg1)):
        x,y=foot
        limb(d,(center+(-27 if i else 27),hip),knee,foot,PANTS if i else "#2b394f",37)
        contour(d,[(x-20,y-20),(x+18,y-20),(x+31,y-6),(x+32,y+11),(x-28,y+11)],PALE,5)
        line(d,[(x-23,y+6),(x+29,y+6)],AMBER,4)
    e,w=left
    limb(d,(center-46,chest+9),e,w,COAT,32)
    palm(d,*w,"open" if pose in {"shock","panic","celebrate"} else "closed")
    contour(d,[(center-58,chest),(center-24,chest-21),(center+41,chest-19),(center+71,chest+15),
               (center+54,hip+13),(center+4,hip+1),(center-57,hip+13)],COAT,6)
    poly(d,[(center-53,chest+12),(center-25,chest+3),(center-10,hip+4),(center-51,hip+10)],SUN,None)
    contour(d,[(center-20,chest-6),(center+22,chest-17),(center+33,hip),(center-4,hip)],"#3b5065",4)
    box(d,(center+39,chest+64,center+60,chest+82),AMBER,INK,4)
    e,w=right
    limb(d,(center+54,chest+11),e,w,SUN,35)
    palm(d,*w,"point" if pose in {"command","throw"} else ("open" if pose in {"shock","panic","celebrate"} else "closed"))
    hx=center+4
    hy=chest-99
    if view=="back":
        contour(d,[(hx-84,hy-48),(hx-62,hy-97),(hx-11,hy-108),(hx+48,hy-109),
                   (hx+86,hy-80),(hx+93,hy-7),(hx+59,hy+57),(hx+12,hy+75),
                   (hx-59,hy+47),(hx-87,hy+9)],HAIR,6)
        box(d,(center-33,chest+12,center+43,hip-5),"#8e5e64",INK,12,5)
    else:
        if view=="side":
            shape=[(-74,-48),(-39,-89),(28,-97),(79,-67),(85,-8),(103,8),(84,16),(84,45),
               (45,75),(-6,75),(-55,50),(-78,16)]
        else:
            shape=[(-80,-48),(-48,-79),(29,-88),(74,-63),(88,-24),(80,33),(58,63),
               (15,78),(-36,64),(-66,45),(-79,12)]
        contour(d,[(hx+x,hy+y) for x,y in shape],SKIN,6)
        ellipse(d,(hx-86,hy-6,hx-49,hy+35),LIGHT,INK,4)
        line(d,[(hx-63,hy+12),(hx-66,hy+21),(hx-67,hy+26)],"#955f53",3)
    # The silhouette is identified by a clipped asymmetric wave and a low twist.
    contour(d,[(hx-86,hy+3),(hx-99,hy-31),(hx-93,hy-73),(hx-60,hy-103),(hx+2,hy-115),
        (hx+38,hy-123),(hx+85,hy-106),(hx+111,hy-71),(hx+90,hy-81),(hx+69,hy-59),(hx+27,hy-56),
        (hx-6,hy-28),(hx-29,hy-33),(hx-51,hy-1),(hx-66,hy+7),(hx-76,hy-15)],HAIR,6)
    for i in range(3):
        x=hx-80-11*i
        y=hy+8+21*i
        ellipse(d,(x-18,y-9,x+19,y+21),HAIR,INK,4)
    box(d,(hx-116,hy+66,hx-87,hy+83),AMBER,INK,4)
    line(d,[(hx+11,hy-103),(hx+42,hy-106),(hx+78,hy-90)],"#586274",5)
    poly(d,[(hx-62,hy-53),(hx-38,hy-67),(hx-31,hy-62),(hx-54,hy-44)],WATER,INK,3)
    if view!="back":
        ey,look,mood,slope=EXP[expression]
        for i,x in enumerate(([hx+56] if view=="side" else [hx-20,hx+43])):
            y=hy-8
            j=slope if i==0 else -slope
            line(d,[(x-15,y-ey-11+j*.4),(x+15,y-ey-12-j*.4)],INK,5)
            if blink:
                line(d,[(x-14,y+1),(x+13,y+1)],INK,4)
            else:
                ellipse(d,(x-17,y-ey,x+17,y+ey),PALE,INK,4)
                pr=5 if expression=="scared" else 7
                ellipse(d,(x+look-pr,y-pr,x+look+pr,y+pr),INK,None)
        line(d,[(hx+13,hy+2),(hx+8,hy+19),(hx+19,hy+21)],"#8c5957",4)
        mouth(d,hx+(52 if view=="side" else 14),hy+45,mood,cue,46)
    if pose in {"facepalm","cry","panic"}:
        palm(d,*left[1],"open")
    if expression=="tearful":
        ellipse(d,(hx+43,hy+22,hx+52,hy+43),WATER,None)
    return im.resize((round(size*550/525),size),Image.Resampling.LANCZOS)


def mica(im,x,y,size,pose,expression,cue="X",view="three-quarter",blink=False):
    put(im,trainer(pose,expression,view,cue,size,blink),x,y)


def icon(d,x,y,r,element,angle=0,col=None):
    """Shape language for move/type data with no species likeness."""
    color=col or COLOR[element]
    ellipse(d,(x-r,y-r,x+r,y+r),"#263246",INK,4)
    d.arc((x-r+7,y-r+7,x+r-7,y+r-7),180+angle,340+angle,color,4)
    if element=="water":
        for off in (-.26,.17):
            points=[(x+r*(i/7*.96-.48),y+r*(off+.115*sin(i*pi/3+.7))) for i in range(8)]
            line(d,points,color,max(2,round(r*.11)))
    elif element in {"grass","bug"}:
        poly(d,[(x-r*.51,y+r*.36),(x-r*.33,y-r*.25),(x+r*.11,y-r*.51),
                (x+r*.50,y-r*.52),(x+r*.49,y-r*.02),(x+r*.11,y+r*.26)],color,None)
        line(d,[(x-r*.39,y+r*.27),(x+r*.32,y-r*.34)],"#415c63",3)
    elif element in {"rock","ground","steel"}:
        for i in range(2):
            h=r*(i*.34-.31)
            poly(d,[(x-r*.49,y+h),(x-r*.07,y+h-r*.21),(x+r*.43,y+h-r*.01),
                   (x+r*.03,y+h+r*.22)],color,None)
    elif element in {"dark","ghost","psychic"}:
        ellipse(d,(x-r*.46,y-r*.44,x+r*.38,y+r*.42),color,None)
        ellipse(d,(x-r*.19,y-r*.53,x+r*.54,y+r*.15),"#263246",None)
    else:
        star(d,x,y,r*.48,color)
        line(d,[(x-r*.42,y+r*.32),(x+r*.35,y-r*.31)],color,3)


def stairs(d,x,y,x2,y2,color):
    for k in range(7):
        a=k/7; b=(k+1)/7
        line(d,[(x+(x2-x)*a,y+(y2-y)*a),(x+(x2-x)*b,y+(y2-y)*a),
                (x+(x2-x)*b,y+(y2-y)*b)],color,6)


def tree(d,x,y,s,tint):
    contour(d,[(x-19*s,y),(x-12*s,y-141*s),(x-46*s,y-211*s),(x-25*s,y-225*s),
               (x+1*s,y-169*s),(x+37*s,y-231*s),(x+63*s,y-211*s),(x+30*s,y-136*s),
               (x+37*s,y)],"#4a555c",4)
    for i,(u,v) in enumerate(((-75,-228),(-25,-245),(38,-243),(92,-227))):
        ellipse(d,(x+(u-74)*s,y+(v-68)*s,x+(u+72)*s,y+(v+60)*s),tint,None)
    line(d,[(x+8*s,y-148*s),(x+4*s,y-29*s)],"#72706a",3)


def building(d,x,y,s,tint,roof="#a46568"):
    contour(d,[(x-92*s,y),(x-89*s,y-109*s),(x+76*s,y-116*s),(x+87*s,y)],tint,4)
    contour(d,[(x-111*s,y-109*s),(x-26*s,y-180*s),(x+114*s,y-115*s)],roof,5)
    box(d,(x-16*s,y-76*s,x+30*s,y),INK,r=4)
    for sign in (-1,1):
        xx=x+sign*57*s
        box(d,(xx-11*s,y-78*s,xx+12*s,y-46*s),"#ffe7ab",INK,4)


@lru_cache(maxsize=20)
def environment(key):
    sky,diaphanous,far,soil,mode=ENV[key]
    rng=Random(key)
    im=Image.new("RGB",(W,H),sky)
    d=ImageDraw.Draw(im,"RGBA")
    ellipse(d,(813,-46,1198,338),diaphanous,None)
    if mode in {"arena","gym","interior","cave"}:
        for i in range(9):
            xx=i*170-30
            y=112+8*(i%2)
            box(d,(xx,y,xx+109,y+270),far,INK,15)
            if mode in {"arena","gym"}:
                line(d,[(xx+4,y+33),(xx+105,y+37)],"#d8b997",5)
            if mode=="interior":
                box(d,(xx+10,y+21,xx+95,y+139),"#b0b8a9",INK,7)
                line(d,[(xx+15,y+91),(xx+91,y+91)],INK,4)
        if mode=="cave":
            for i in range(16):
                x=i*94
                poly(d,[(x-69,0),(x+59,0),(x+32,168+(i%4)*35),(x+7,65)],far,None)
        poly(d,[(0,451),(334,416),(838,427),(1280,401),(1280,720),(0,720)],soil,None)
        poly(d,[(175,577),(461,501),(1027,514),(1276,604),(948,706),(235,694)],"#857b88",INK,5)
        for i in range(10):
            x=i*163-82
            line(d,[(558+32*i,457),(x,711)],"#a496a1",3)
        for y in (495,534,592,664):
            line(d,[(180,y),(1128,y-9)],"#a49aa0",3)
    else:
        for j in range(2):
            poly(d,[(i*76,315+37*sin(i*.47+j)+52*cos(i*.8+2*j)) for i in range(18)]+
                 [(1280,720),(0,720)],far if not j else "#627d83",None)
        poly(d,[(0,472),(187,425),(335,447),(557,421),(741,447),(937,393),(1280,425),(1280,720),(0,720)],soil,None)
        if mode=="woods":
            for i in range(8):
                tree(d,(i*188+78)%1370-42,560+rng.randrange(-71,100),.67+rng.random()*.57,"#4f8276")
        elif mode=="town":
            for i in range(4):
                building(d,171+i*310,491+i%2*31,.82,("#bb9993","#b1a699")[i%2],("#9c626c","#567889")[i%2])
        elif mode=="beach":
            for i in range(3):
                y=488+i*62
                line(d,[(x,y+21*sin(x/93+i)) for x in range(0,1300,25)],"#c6e1d1",4)
        elif mode=="mountain":
            stairs(d,98,680,1092,390,PALE)
        for i in range(90):
            x=rng.randrange(-25,1280)
            y=rng.randrange(495,719)
            line(d,[(x-7,y-3),(x+3,y),(x+11,y-7)],(24,53,54,64),2)
    for i in range(34):
        x=rng.randrange(0,1280); y=rng.randrange(45,680); q=rng.randrange(2,9)
        line(d,[(x,y),(x+q,y-1)],(255,232,210,63),1)
    cells=np.array(im,dtype=np.int16)
    paper=np.random.default_rng(13).integers(-4,5,(H,W,1),dtype=np.int16)
    return Image.fromarray(np.uint8(np.clip(cells+paper,0,255)))


def notebook(d,x,y,w,h):
    box(d,(x,y,x+w,y+h),"#e8cc9d",INK,17,6)
    box(d,(x+16,y+16,x+w-16,y+h-13),"#fff0ce",INK,12)
    line(d,[(x+49,y+34),(x+49,y+h-31)],"#d79083",3)
    for i in range(1,max(2,int(h//40))):
        line(d,[(x+19,y+24+i*36),(x+w-18,y+24+i*36)],"#ddc4a3",2)
    box(d,(x+w*.34,y-15,x+w*.66,y+19),"#927d82",INK,6,5)
