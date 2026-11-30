"""Original cut-paper animation artwork with editable pose and expression drawings."""
from functools import lru_cache
from math import cos, pi, sin
from random import Random

import numpy as np
from PIL import Image, ImageDraw, ImageFont

W,H=1280,720
INK="#201d35"
CREAM="#fff1d7"
SKIN="#b57157"
SKIN_LIGHT="#d49a74"
OUTFIT="#286571"
HIGHLIGHT="#51a2a2"
HAIR="#302840"
SCARF="#eebb65"
PINK="#e58482"
PLUM="#423759"
TEAL="#4ea7a3"
FONTDIR="/System/Library/Fonts/Supplemental"
FILES={"headline":"Arial Black.ttf","text":"Trebuchet MS Bold.ttf","mono":"Courier New Bold.ttf"}


@lru_cache(maxsize=70)
def font(size,kind):
    try:
        return ImageFont.truetype(f"{FONTDIR}/{FILES[kind]}",size)
    except OSError:
        return ImageFont.truetype("DejaVuSans-Bold.ttf",size)


def txt(d,x,y,text,size=27,color=CREAM,kind="text",anchor=None,stroke=0):
    d.text((x,y),text,font=font(size,kind),fill=color,anchor=anchor,
           stroke_width=stroke,stroke_fill=INK)


def poly(d,pts,color,edge=INK,width=4):
    d.polygon(pts,fill=color)
    if edge and width:
        d.line([*pts,pts[0]],fill=edge,width=width,joint="curve")


def line(d,pts,color=INK,w=4):
    d.line(pts,fill=color,width=w,joint="curve")


def ellipse(d,box,color,edge=INK,width=3):
    d.ellipse(box,fill=color,outline=edge,width=width)


def box(d,b,color,edge=None,r=6,w=3):
    d.rounded_rectangle(b,r,fill=color,outline=edge,width=w)


def star(d,x,y,r,color=SCARF):
    poly(d,[(x,y-r),(x+r*.23,y-r*.22),(x+r,y),(x+r*.24,y+r*.18),
            (x,y+r),(x-r*.20,y+r*.21),(x-r,y),(x-r*.23,y-r*.22)],color,None)


def ease(x):
    t=min(1,max(0,x))
    return t*t*(3-2*t)


# Shoulder, elbow and wrist plus pelvis, knee and foot are authored per pose.
# Limb contours are built around those silhouettes with separately drawn hands, boots and coat.
POSES={
"neutral":((174,197),(226,314,215,386),(360,311,358,386),(249,411,218,506),(329,414,339,506),0,0),
"talk":((173,190),(215,332,254,358),(361,290,414,270),(251,410,238,506),(332,413,349,507),-8,0),
"explain":((171,190),(198,297,171,259),(368,282,426,236),(262,419,245,506),(331,414,363,506),-7,-8),
"point":((183,207),(220,334,235,369),(383,275,469,260),(249,436,225,510),(332,416,355,508),5,13),
"think":((170,200),(218,340,303,353),(367,313,319,242),(248,413,231,509),(331,422,345,508),-10,7),
"sit":((166,259),(209,378,247,403),(366,370,380,398),(206,428,164,501),(367,420,379,498),-6,5),
"walk_left":((166,187),(211,311,196,345),(385,309,421,319),(222,407,176,511),(376,419,414,488),-5,-5),
"walk_right":((180,186),(206,286,173,264),(371,330,340,366),(290,402,349,502),(315,417,264,510),6,-4),
"sprint":((202,212),(214,297,158,300),(404,283,469,225),(220,432,111,464),(377,412,465,475),34,24),
"sprint_air":((207,164),(212,270,151,298),(410,259,448,199),(268,390,206,453),(404,365,466,427),34,30),
"jump":((185,137),(207,253,159,215),(383,230,406,175),(227,343,220,434),(372,338,423,409),17,9),
"land":((178,257),(184,351,158,390),(393,343,434,386),(215,421,171,510),(371,424,406,508),9,8),
"celebrate":((176,163),(202,224,156,149),(389,225,451,129),(241,421,206,506),(341,419,388,506),10,0),
"defeated":((169,246),(215,365,235,406),(355,364,346,404),(253,421,244,506),(325,431,336,507),-14,10),
"confused":((169,191),(209,282,150,241),(383,294,444,246),(247,415,219,506),(331,413,349,506),-14,-6),
"shock":((175,161),(195,266,151,197),(391,261,439,193),(232,413,185,507),(347,413,389,506),0,-8),
"angry":((190,208),(201,306,237,335),(383,306,351,335),(242,420,208,509),(346,417,386,508),15,15),
"shrug":((169,205),(202,313,139,280),(389,317,448,284),(251,415,232,507),(330,414,351,507),-4,5),
"suspicious":((183,209),(224,341,267,363),(361,320,307,366),(249,420,206,507),(351,414,381,508),-10,11),
"smug":((171,205),(207,316,259,337),(383,318,321,339),(251,414,231,508),(343,414,373,508),-11,0),
"scared":((164,200),(208,294,246,227),(363,292,335,219),(251,433,243,507),(325,432,340,506),-12,3),
"tired":((170,229),(214,361,210,405),(358,369,353,404),(250,434,241,505),(337,427,358,504),-13,5),
"cry":((169,239),(220,323,264,235),(356,330,322,251),(257,426,254,510),(325,419,333,508),-10,3),
"laugh":((162,214),(208,322,262,354),(373,328,319,360),(239,411,202,509),(341,407,386,510),-26,-4),
"facepalm":((165,210),(218,315,256,181),(373,340,395,365),(251,420,232,507),(335,421,362,508),-10,4),
"look_back":((146,202),(204,310,182,351),(374,330,408,353),(258,411,214,506),(346,413,390,501),-14,-18),
"look_up":((165,174),(204,296,187,347),(388,306,419,320),(247,406,206,507),(340,418,380,507),-22,-8),
"hold":((172,193),(215,314,243,270),(371,312,342,271),(246,424,215,506),(337,423,372,507),0,3),
"reach":((205,222),(214,315,191,351),(415,272,479,232),(250,418,183,510),(362,419,423,504),24,22),
"dramatic":((178,176),(194,250,150,186),(398,230,458,159),(235,415,181,509),(347,408,389,506),-8,4),
"hero":((176,182),(195,307,238,337),(396,304,354,336),(239,423,184,506),(343,418,400,506),-4,0),
"settle":((166,246),(198,370,238,372),(373,358,413,377),(213,420,172,502),(365,417,437,497),-4,0),
"crouch":((186,263),(210,371,238,411),(390,372,436,427),(220,432,173,510),(388,425,420,509),13,12),
"kneel":((174,257),(205,374,271,413),(393,354,415,405),(221,420,187,498),(373,444,418,498),2,11),
"brace":((187,203),(202,290,163,271),(395,311,436,300),(221,439,162,505),(370,405,442,493),10,13),
"haul":((163,215),(215,304,270,263),(372,270,415,236),(228,422,165,510),(361,405,426,499),-4,-12),
"relieved":((164,203),(215,330,245,362),(373,303,413,286),(246,419,220,507),(331,410,356,507),-14,-3),
}

# eye height, pupil offset, brow slope, mouth family, small face squash
FACES={
"neutral":(16,3,0,"soft",0),"happy":(9,2,-4,"smile",-3),"excited":(22,2,0,"grin",4),
"smug":(8,6,14,"smirk",-5),"suspicious":(8,12,18,"line",0),"confused":(15,-8,17,"slant",1),
"worried":(15,-8,-21,"frown",0),"scared":(23,-6,-10,"small",6),"terrified":(26,1,-14,"scream",13),
"angry":(12,7,23,"teeth",0),"furious":(14,6,28,"scream",4),"sad":(10,-6,-24,"frown",-4),
"devastated":(10,-10,-28,"small",-3),"embarrassed":(10,-12,-10,"slant",-3),
"disappointed":(7,6,-11,"frown",-2),"deadpan":(8,1,0,"line",-5),
"surprised":(22,2,1,"small",6),"disbelief":(19,12,20,"slant",2),
}


def mouth(d,x,y,kind,cue="X",width=46):
    if cue not in {"X","A"}:
        kind={"B":"teeth","C":"small","D":"scream","E":"small","F":"small","G":"teeth","H":"grin"}.get(cue,kind)
        if cue in {"E","F"}:
            width=int(width*.63)
    r=width/2
    if kind in {"line","soft","slant","frown","smirk"}:
        if kind=="frown":
            line(d,[(x-r,y+5),(x-9,y),(x+9,y),(x+r,y+5)],INK,5)
        else:
            lt=6 if kind=="slant" else 0
            rt=-8 if kind=="smirk" else 0
            line(d,[(x-r,y+lt),(x-9,y+2),(x+9,y+3),(x+r,y+rt)],INK,5)
        return
    height={"smile":12,"grin":18,"small":13,"scream":30,"teeth":12}[kind]
    ellipse(d,(x-r,y-height,x+r,y+height),INK,None)
    if kind not in {"small"}:
        box(d,(x-r*.69,y-height*.70,x+r*.69,y-height*.20),CREAM,r=4)
    if kind in {"scream","grin"}:
        ellipse(d,(x-r*.46,y+height*.35,x+r*.42,y+height*.88),PINK,None)


def head(view,expression,cue,blink=False):
    im=Image.new("RGBA",(300,282))
    d=ImageDraw.Draw(im)
    eye_height,offset,brow,mood,squash=FACES[expression]
    front=view!="back"
    narrow=view=="side"
    # The profile nose and the rear hairline have their own contours.
    if narrow:
        silhouette=[(47,190),(51,105),(72,59),(127,35),(201,54),(220,95),
                    (220,136),(243,159),(225,171),(231,207),(205,236),(150,249),(102,228)]
    elif view=="front":
        silhouette=[(50,122),(71,83),(115,56),(186,56),(228,83),(250,122),(245,187),
                    (220,222),(177,247+squash),(122,247+squash),(80,222),(55,187)]
    else:
        silhouette=[(46,123),(61,82),(111,57),(188,62),(227,87),(246,133),
                    (241,189),(218,227+squash),(182,247+squash),(122,245+squash),
                    (71,223),(51,185)]
    poly(d,silhouette,SKIN if front else HAIR,width=6)
    if front:
        ellipse(d,(59,147,95,202),SKIN_LIGHT,INK,4)
        d.arc((68,155,88,188),260,80,INK,3)
        if view=="front":
            ellipse(d,(224,147,252,198),SKIN,INK,4)
        if not narrow:
            ellipse(d,(93,209,212,242+squash),SKIN,None)
            line(d,[(168,154),(166,176),(179,178)],"#824e4a",4)
        hues=[(99,82,176,68),(122,43,194,80),(168,32,237,87),(204,40,264,95),
              (222,72,272,135),(123,67,191,120),(76,69,151,134)]
    else:
        hues=[(90,62,163,133),(131,45,212,141),(171,33,253,144),(211,53,268,150),(49,101,128,199),
              (83,147,212,240),(165,115,249,235)]
    poly(d,[(49,147),(44,112),(69,64),(122,44),(171,54),(234,65),(248,130),
            (222,110),(185,102),(155,127),(110,137),(87,169),(72,160)],HAIR,width=6)
    for i,b in enumerate(hues):
        if b[1]>b[3] or b[0]>b[2]:
            continue
        ellipse(d,b,HAIR,INK,4)
        if i%2==1:
            x1,y1,x2,y2=b
            d.arc((x1+10,y1+10,x2-6,y2-5),204,307,"#645052",4)
    poly(d,[(215,69),(251,49),(268,21),(273,57),(265,90),(237,111),(219,96)],
         SCARF,width=5)
    line(d,[(253,62),(251,81),(237,95)],"#b88b52",4)
    if not front:
        return im
    eyes=[(194,141)] if narrow else ([(120,148),(178,148)] if view=="front" else [(132,150),(195,146)])
    for i,(x,y) in enumerate(eyes):
        bump=brow*(1 if i==0 else -1)
        line(d,[(x-19,y-eye_height-13+bump*.29),(x+16,y-eye_height-13-bump*.22)],INK,6)
        if blink or expression=="happy":
            d.arc((x-18,y-13,x+19,y+10),185,350,INK,5)
        else:
            n=17 if narrow else (17 if i==0 else 20)
            ellipse(d,(x-n,y-eye_height,x+n,y+eye_height),CREAM,INK,4)
            pr=6 if expression in {"terrified","surprised"} else 8
            px=x+max(-8,min(n-7,offset))
            ellipse(d,(px-pr,y-pr,px+pr,y+pr),INK,None)
            ellipse(d,(px-2,y-4,px+2,y),CREAM,None)
    if expression in {"worried","embarrassed","furious"}:
        for x,y in [(105,183),(208,181)]:
            line(d,[(x-9,y+6),(x-5,y),(x,y+5),(x+5,y-2),(x+10,y+3)],"#b95e64",3)
    mouth(d,198 if narrow else 167,209+squash*.4,mood,cue,40 if narrow else 52)
    return im


def limb(d,a,b,c,color,w):
    line(d,[a,b,c],INK,w+10)
    for x,y in [a,b,c]:
        r=(w+8)/2
        ellipse(d,(x-r,y-r,x+r,y+r),INK,None)
    line(d,[a,b,c],color,w)
    r=w/2
    for x,y in [a,b,c]:
        ellipse(d,(x-r,y-r,x+r,y+r),color,None)


def hand(d,x,y,kind="closed",finger=1):
    if kind=="point":
        poly(d,[(x-21,y-11),(x+14,y-13),(x+52,y-20),(x+55,y-7),(x+24,y),(x+19,y+13),
                (x-11,y+20),(x-25,y+9)],SKIN_LIGHT,width=5)
    elif kind=="spread":
        poly(d,[(x-21,y-12),(x-24,y-43),(x-13,y-49),(x-8,y-22),(x,y-47),(x+11,y-46),
                (x+13,y-20),(x+22,y-34),(x+30,y-28),(x+22,y+12),(x+3,y+23),(x-21,y+11)],SKIN_LIGHT,width=5)
    else:
        box(d,(x-21,y-17,x+21,y+17),SKIN_LIGHT,INK,11,5)
        line(d,[(x+8,y-9),(x+8,y+3),(x+2,y+7)],"#8d5952",3)


@lru_cache(maxsize=240)
def avatar(pose,expression,view="three-quarter",cue="X",blink=False,size=490,flipped=False):
    im=Image.new("RGBA",(560,550))
    d=ImageDraw.Draw(im)
    origin,left,right,near,far,tilt,lean=POSES[pose]
    sx,hy=origin
    top=hy+42
    hip=top+107 if pose not in {"sit","settle","land","crouch","kneel"} else top+84
    center=287+lean
    for i,(kx,ky,fx,fy) in enumerate((far,near)):
        hx=center+(31 if not i else -27)
        limb(d,(hx,hip),(kx,ky),(fx,fy),"#563a52" if i else "#402e4c",39)
        flip=1 if fx>=kx-10 else -1
        poly(d,[(fx-21,fy-27),(fx+21,fy-28),(fx+34*flip,fy-17),
                (fx+45*flip,fy-11),(fx+44*flip,fy+11),(fx-21*flip,fy+13)],
             "#774b59",width=5)
        line(d,[(fx-16,fy+5),(fx+30*flip,fy+6)],SCARF,4)
    ex,ey,wx,wy=left
    limb(d,(center-38,top+13),(ex,ey),(wx,wy),OUTFIT,36)
    hand(d,wx,wy,"spread" if pose in {"shock","dramatic","celebrate","confused"} else "closed")
    coat=[(center-51,top),(center-18,top-21),(center+42,top-10),(center+78,top+15),
          (center+66,hip),(center+16,hip+13),(center-62,hip)]
    poly(d,coat,OUTFIT,width=6)
    poly(d,[(center-45,top+22),(center-19,top+18),(center+6,hip+8),(center-56,hip-1)],HIGHLIGHT,None)
    line(d,[(center+23,top+17),(center+34,hip+7)],INK,4)
    rect_box=(center+40,top+62,center+61,top+83)
    box(d,rect_box,SCARF,INK,4)
    if view=="back":
        poly(d,[(center-27,top+2),(center-31,top+97),(center+22,top+105),(center+43,top+18)],
             "#427b83",width=4)
        line(d,[(center-34,top+63),(center+29,top+66)],SCARF,6)
    ex,ey,wx,wy=right
    limb(d,(center+58,top+15),(ex,ey),(wx,wy),HIGHLIGHT,39)
    hand(d,wx,wy,"point" if pose=="point" else ("spread" if pose in {"facepalm","shock","dramatic","celebrate","confused","reach"} else "closed"))
    if view!="back":
        poly(d,[(center-56,top-11),(center-17,top-6),(center+28,top-13),(center+59,top+1),
                (center+48,top+25),(center+10,top+38),(center-41,top+21)],SCARF,width=5)
    if pose in {"sprint","sprint_air","brace","haul"}:
        poly(d,[(center-43,top+9),(center-102,top+3),(center-152,top-11),(center-134,top+15),
                (center-83,top+35),(center-38,top+27)],SCARF,width=5)
    face=head(view,expression,cue,blink)
    face=face.rotate(tilt,resample=Image.Resampling.BICUBIC,expand=True)
    im.alpha_composite(face,(round(sx+117-face.width/2),round(hy-120-face.height/4)))
    if pose in {"facepalm","cry","scared"}:
        hand(d,left[2],left[3],"spread" if pose=="facepalm" else "closed")
    if view=="side" and pose=="neutral":
        torso=im.crop((125,308,425,550)).resize((219,242),Image.Resampling.BICUBIC)
        im.paste((0,0,0,0),(0,308,560,550))
        im.alpha_composite(torso,(168,308))
    if flipped:
        im=im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    return im.resize((round(size*560/550),size),Image.Resampling.LANCZOS)


def put(im,source,x,y):
    im.paste(source,(round(x-source.width/2),round(y-source.height)),source)


def rook(im,x,y,size,pose,expression,cue="X",blink=False,view="three-quarter",flipped=False):
    put(im,avatar(pose,expression,view,cue,blink,size,flipped),x,y)


PALETTES={
 "dawn":("#edab97","#ffd991","#719796","#4c6c7c","#6b9685","#adbc84"),
 "camp":("#a2b5ba","#ffe7a5","#73928a","#486871","#547f6f","#a4a874"),
 "ditch":("#a5c0c4","#ffe0af","#73978d","#3c7181","#5b867c","#a9ad7d"),
 "nest":("#bd8890","#f9c196","#8c7586","#5a5874","#5d6d77","#908574"),
 "storm":("#35405f","#a99bb4","#526489","#3c6481","#31475e","#54718b"),
}


def waves(d,y,x_shift=0,water="#6599a3",back="#305365",amt=0):
    start=-220+(x_shift%188)
    pts=[(start+i*36,y+amt*sin(i*.8)+8*sin(i*1.15)) for i in range(52)]
    poly(d,[*pts,(1690,y+78),(-220,y+78)],water,None)
    for base in range(8,45,14):
        for k in range(13):
            x=start+k*121+(base*7)%91
            line(d,[(x,y+base),(x+23,y+base-2),(x+47,y+base-4)],back,2)


def fern(d,x,y,sz,color,edge):
    line(d,[(x,y),(x-4*sz,y-49*sz)],edge,max(1,int(sz*3)))
    for j in range(5):
        h=(10+j*7)*sz
        q=21*sz-j*2.6*sz
        for direction in [-1,1]:
            poly(d,[(x,y-h),(x+q*direction,y-h-11*sz),
                    (x+q*.8*direction,y-h-1*sz),(x,y-h+7*sz)],color,edge,1)


def ridge(d,coords,color,edge=None):
    poly(d,[*coords,(1280,720),(0,720)],color,edge,2)


@lru_cache(maxsize=12)
def background(name):
    sky,sun,hills,water,soil,grass=PALETTES[name]
    im=Image.new("RGB",(W,H),sky)
    d=ImageDraw.Draw(im,"RGBA")
    rng=Random(name)
    ellipse(d,(797,-4,1076,275),sun,None)
    for i in range(18):
        x=rng.randrange(-210,1300); y=rng.randrange(61,305)
        line(d,[(x,y),(x+rng.randrange(44,302),y)],(255,237,208,42),rng.randrange(1,8))
    for j in range(2):
        coords=[(i*80,275+53*sin(i*.56+j)+32*cos(i*1.2+j)) for i in range(17)]
        ridge(d,coords,hills if j==0 else PALETTES[name][4])
    ridge(d,[(0,360),(219,342),(484,369),(760,342),(1069,353),(1280,331)],water)
    for j in range(31):
        x=rng.randrange(-70,W); y=rng.randrange(380,669)
        line(d,[(x,y),(x+46+j%8*7,y-2)],(217,229,205,80),2 if j%2 else 3)
    if name=="storm":
        for j in range(4):
            x=41+j*390; y=310+j%2*40
            poly(d,[(x-140,y+78),(x-49,y+13),(x-4,y-29),(x+39,y+20),(x+127,y+31),
                    (x+195,y+89)],"#485674",None)
        ridge(d,[(0,573),(87,553),(157,582),(245,559),(309,590),(367,616),(474,605),(513,661),
                 (910,663),(939,636),(1061,586),(1172,591),(1280,549)],soil)
    elif name=="ditch":
        ridge(d,[(0,465),(151,423),(324,441),(420,401),(633,535),(721,551),(860,407),(1014,415),(1280,360)],soil)
        poly(d,[(637,493),(774,475),(684,540),(704,581),(635,628),(628,720),(363,720),(454,659),
                (528,617),(600,583),(586,548)],water,None)
    elif name=="nest":
        ridge(d,[(0,407),(120,375),(269,422),(454,369),(720,400),(928,350),(1280,381)],soil)
        poly(d,[(0,0),(302,0),(254,86),(160,132),(139,294),(67,456),(0,502)],"#514c61",None)
        poly(d,[(1280,0),(986,0),(1028,86),(1088,166),(1172,197),(1227,420),(1280,467)],"#514c61",None)
        ellipse(d,(425,419,871,643),"#d1ae90",None)
    else:
        ridge(d,[(0,480),(101,456),(248,435),(359,456),(457,510),(632,476),(720,493),
                 (868,449),(1008,435),(1106,461),(1280,419)],soil)
        ridge(d,[(0,524),(219,474),(344,492),(506,562),(629,539),(763,558),(944,499),
                 (1092,485),(1280,469)],grass)
    for i in range(104):
        x=rng.randrange(-6,W); y=rng.randrange(532,H)
        line(d,[(x,y),(x+rng.randrange(4,27),y-rng.randrange(0,4))],(24,47,57,44),2)
    if name not in {"storm","nest"}:
        for i in range(26):
            x=rng.randrange(0,W); y=rng.randrange(489,746)
            if x<234 or x>995 or y<524:
                fern(d,x,y,rng.randrange(7,18)/10,"#426c65","#345c60")
    data=np.array(im,dtype=np.int16)
    noise=np.random.default_rng(87).integers(-4,5,(H,W,1),dtype=np.int16)
    return Image.fromarray(np.uint8(np.clip(data+noise,0,255)))


def sign(d,x,y,s=1,label="PRIVATE",lean=0):
    v=lambda pts:[(x+i*s+j*lean,y+j*s) for i,j in pts]
    poly(d,v([(-6,26),(8,25),(9,137),(-8,138)]),"#77515d",width=4)
    poly(d,v([(-68,-19),(68,-24),(72,37),(-63,42)]),"#e3ac79",width=4)
    if s>.3:
        txt(d,x+2,y+8,label,max(11,round(19*s)),INK,"mono","mm")


def mat(d,x,y,s=1,tilt=0):
    def points(coords):
        return [(x+u*s,y+v*s+u*tilt) for u,v in coords]
    poly(d,points([(-110,-25),(78,-37),(117,26),(-86,34)]),"#b86567",width=5)
    line(d,points([(-90,-14),(66,-25),(91,15),(-75,22),(-90,-14)]),"#f7b079",3)
    txt(d,x+1,y,"WELCOME",round(23*s),CREAM,"mono","mm")


def egg(d,x,y,s=1,crack=0):
    ellipse(d,(x-24*s,y-38*s,x+25*s,y+27*s),"#fae4b6",INK,4)
    d.arc((x-17*s,y-26*s,x+18*s,y+17*s),168,283,"#d3a883",4)
    for i in range(4):
        q=sin(i*3.2)*12*s
        p=y+(i*11-18)*s
        ellipse(d,(x+q-2.5*s,p-2.5*s,x+q+2.5*s,p+2.5*s),"#b6a2b2",None)
    if crack:
        line(d,[(x-12*s,y-8*s),(x+3*s,y-13*s),(x-1*s,y-4*s),(x+11*s,y-8*s)],INK,3)


def crab(d,x,y,s=1,t=0,emotion="plain",house=False,sail=0):
    base=26*sin(t*9)
    v=lambda pts:[(x+i*s,y+j*s) for i,j in pts]
    for i in range(3):
        dx=36*(i+1)
        delta=base*(1 if i%2 else -1)
        for side in (-1,1):
            xs=side*dx
            leg=v([(xs*.56,-49),(xs*1.12,-47+delta*.20),(xs*1.26,3+delta*.45)])
            line(d,leg,INK,round(17*s)+2)
            line(d,leg,"#b26459",max(3,round(10*s)))
    poly(d,v([(-87,-60),(-71,-111),(-23,-133),(23,-130),(72,-108),(89,-56),(58,-31),(-50,-26)]),
         "#c77662",width=max(3,round(6*s)))
    poly(d,v([(-68,-106),(-23,-132),(24,-130),(71,-108),(45,-80),(-32,-86)]),"#e8a575",None)
    for side in (-1,1):
        xx=x+side*26*s
        yy=y-111*s
        line(d,[(xx,yy+19*s),(xx,yy-8*s)],INK,max(2,round(6*s)))
        ellipse(d,(xx-16*s,yy-22*s,xx+17*s,yy+10*s),CREAM,INK,max(2,round(4*s)))
        pg=4*s if emotion!="sad" else -4*s
        ellipse(d,(xx+pg-5*s,yy-12*s,xx+pg+5*s,yy+3*s),INK,None)
    for side in (-1,1):
        xx=x+side*101*s
        yy=y-76*s+side*base*.23*s
        poly(d,[(xx-16*s,yy+13*s),(xx-26*s,yy-8*s),(xx-13*s,yy-30*s),
                (xx+1*s,yy-13*s),(xx+21*s,yy-26*s),(xx+30*s,yy+1*s),(xx+11*s,yy+18*s)],
             "#dc9170",width=max(2,round(4*s)))
    if emotion=="sad":
        line(d,v([(-9,-69),(1,-72),(9,-69)]),INK,max(2,round(4*s)))
    else:
        line(d,v([(-9,-71),(1,-67),(11,-71)]),INK,max(2,round(4*s)))
    if house:
        cabin(d,x,y-128*s,1.16*s,sail)


def cabin(d,x,y,s=1,sail=0):
    v=lambda pts:[(x+i*s,y+j*s) for i,j in pts]
    poly(d,v([(-116,8),(-113,-112),(96,-113),(106,7)]),"#a66f71",width=max(5,round(7*s)))
    poly(d,v([(-130,-104),(-38,-181),(62,-180),(126,-99)]),"#eaa882",width=max(5,round(8*s)))
    poly(d,v([(-28,-177),(62,-180),(126,-99),(13,-101)]),"#c37e72",width=max(4,round(5*s)))
    poly(d,v([(-91,-35),(-90,-89),(-42,-89),(-44,-34)]),"#ffe1a0",width=max(3,round(5*s)))
    line(d,v([(-66,-86),(-67,-36)]),INK,max(2,round(4*s)))
    poly(d,v([(38,6),(34,-72),(78,-71),(82,8)]),"#594763",width=max(3,round(5*s)))
    poly(d,v([(-62,-166),(-61,-215),(-33,-217),(-30,-174)]),"#a47778",width=max(3,round(5*s)))
    if sail:
        n=15*sin(sail*9)
        line(d,v([(-48,-205),(-16,-280)]),INK,max(3,round(6*s)))
        poly(d,v([(-16,-277),(80,-302+n),(148,-265+n*.2),(93,-211+n),(-41,-222)]),
             SCARF,width=max(3,round(5*s)))
        txt(d,x+58*s,y+(-259+n*.4)*s,"100",round(43*s),INK,"headline","mm")


def plank(d,x,y,s=1,tilt=.1):
    poly(d,[(x-78*s,y-13*s-78*tilt),(x+78*s,y-17*s+78*tilt),
            (x+86*s,y+14*s+86*tilt),(x-73*s,y+17*s-73*tilt)],"#ad796a",width=4)
    line(d,[(x-64*s,y+4*s-64*tilt),(x+59*s,y+2*s+59*tilt)],"#7d565b",3)


def sheet_text(d,title,detail=None):
    txt(d,63,56,title,44,CREAM,"headline")
    if detail:
        txt(d,67,118,detail,19,SCARF,"mono")
