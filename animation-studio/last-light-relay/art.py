"""Original ink-and-paper characters and islands for The Last Light Relay."""
from functools import lru_cache
from math import sin, cos
from random import Random

import numpy as np
from PIL import Image, ImageDraw, ImageFont

INK = "#182d37"
PAPER = "#ffebbe"
GOLD = "#ffc962"
CORAL = "#fe876d"
PALE = "#fff4d7"
TEAL = "#65d3b6"
FONT_ROOT = "/System/Library/Fonts/Supplemental"
FONTS = {"title":"Arial Black.ttf", "label":"Trebuchet MS Bold.ttf",
         "body":"Trebuchet MS.ttf", "mono":"Courier New Bold.ttf", "serif":"Georgia Italic.ttf"}
COLORS = {
    "harbor": ("#facf9d","#ffe1ac","#4c9e96","#23656b","#9a7d55","#d8ad72"),
    "wind": ("#9ed7db","#e9efbf","#519f9f","#285c71","#957d63","#d1b782"),
    "mud": ("#f0ba95","#f4ca8e","#987f76","#475d66","#835e59","#b78a75"),
    "fog": ("#afc9bc","#deead0","#7da99f","#4a716f","#6a7772","#b7b699"),
    "ferry": ("#a4d4d4","#ffe3a1","#4b95a9","#295a77","#827759","#cda77b"),
    "salt": ("#f6a58e","#ffe799","#609ba1","#385e73","#b87159","#eab488"),
    "mirror": ("#abbadc","#f4d0af","#7b9db7","#424c75","#83758f","#b8a6b7"),
    "final": ("#53668e","#bcb1cc","#3d6484","#243c5b","#5f566c","#a0959d"),
}
HUES = {"Mara":CORAL,"Button":"#6cd4bc","Invoice":"#ffad72","Clack":"#b3be69",
        "Quilt":"#b6a7db","Kettle":"#df785a","Prism":"#b5e6ee"}
PIN = [(249,460),(385,381),(486,449),(596,342),(728,400),(823,309),(967,353),(1037,224)]


@lru_cache(maxsize=80)
def font(size, kind="label"):
    try:
        return ImageFont.truetype(f"{FONT_ROOT}/{FONTS[kind]}",size)
    except OSError:
        return ImageFont.truetype("DejaVuSans-Bold.ttf",size)


def text(draw, point, words, size=22, fill=INK, kind="label", anchor=None, stroke=0):
    draw.text(point, words, font=font(size,kind), fill=fill, anchor=anchor,
              stroke_width=stroke, stroke_fill=INK)


def poly(draw, points, fill, edge=INK, width=4):
    draw.polygon(points, fill=fill)
    if edge and width:
        draw.line([*points,points[0]], fill=edge, width=width, joint="curve")


def rect(draw, box, radius, fill, edge=None, width=2):
    draw.rounded_rectangle(tuple(round(v) for v in box),radius, fill,edge,width)


def ellipse(draw, box, fill, edge=INK, width=3):
    draw.ellipse(box, fill, edge,width)


def line(draw, points, fill=INK, width=4):
    draw.line(points,fill,width,joint="curve")


def star(draw,x,y,r,color=GOLD):
    poly(draw,[(x,y-r),(x+r*.19,y-r*.22),(x+r,y),(x+r*.19,y+r*.22),(x,y+r),
               (x-r*.19,y+r*.22),(x-r,y),(x-r*.19,y-r*.22)],color,None)


def weave(draw, points, fill="#0c4145", width=3):
    for i in range(0,len(points)-1,2):
        line(draw,points[i:i+2],fill,width)


def lighthouse(d,x,y,h,lit=False):
    s=h/240
    p=lambda pts:[(x+i*s,y+j*s) for i,j in pts]
    if lit:
        poly(d,p([(-4,-171),(-500,-243),(-610,-142),(-4,-154)]),(255,221,126,54),None)
        poly(d,p([(-4,-171),(500,-243),(610,-142),(-4,-154)]),(255,221,126,64),None)
    poly(d,p([(-37,0),(-28,-147),(28,-147),(34,0)]),"#d0b9a0")
    poly(d,p([(7,0),(5,-147),(28,-147),(34,0)]),"#8c8a95",None)
    poly(d,p([(-31,-77),(31,-92),(32,-69),(-33,-55)]),"#ba6e62",None)
    poly(d,p([(-43,-144),(43,-144),(40,-157),(-42,-157)]),"#5c626e")
    rect(d,(*p([(-30,-195)])[0],*p([(30,-158)])[0]),3,"#ffe08a" if lit else "#857a87",INK,3)
    line(d,p([(0,-194),(0,-157)]),INK,5)
    poly(d,p([(-41,-195),(0,-228),(41,-195)]),"#b96557")
    line(d,p([(0,-227),(0,-241)]),INK,3)
    rect(d,(*p([(-10,-38)])[0],*p([(10,-1)])[0]),3,"#354c56")


def house(d,x,y,w,h,wall,roof):
    poly(d,[(x,y),(x,y-h),(x+w,y-h),(x+w,y)],wall,width=2)
    poly(d,[(x-9,y-h+2),(x+w*.45,y-h-w*.42),(x+w+10,y-h+2)],roof,width=2)
    rect(d,(x+w*.2,y-h*.68,x+w*.39,y-h*.35),2,"#ffe39d",INK,2)
    rect(d,(x+w*.58,y-h*.69,x+w*.78,y-h*.34),2,"#ffe39d",INK,2)


@lru_cache(maxsize=24)
def shore(stage, memory=False, daylight=False):
    sky,sun,water,deep,soil,sand = COLORS[stage]
    if daylight:
        sky,sun,water,deep,soil,sand = "#f9c89d","#ffe07e","#599c9d","#346672","#9a6f6a","#c8a58e"
    w,h=1280,720
    image=Image.new("RGB",(w,h),sky)
    d=ImageDraw.Draw(image,"RGBA")
    rng=Random(stage+str(daylight))
    ellipse(d,(705,-27,1029,297),sun,None)
    for i in range(9):
        x=rng.randrange(-50,1250)
        y=rng.randrange(40,284)
        line(d,[(x,y),(x+rng.randint(53,234),y-3)],(255,242,202,79),rng.randint(1,5))
    poly(d,[(0,245),(143,238),(214,200),(330,221),(398,214),(488,264),(598,255),
            (695,210),(805,232),(916,227),(1027,269),(1142,235),(1280,256),(1280,461),(0,461)],
         sand,None)
    poly(d,[(0,294),(318,279),(535,291),(682,278),(846,283),(1050,270),(1280,284),
            (1280,720),(0,720)],water,None)
    for i in range(85):
        y=rng.randrange(304,718)
        x=rng.randrange(-70,1280)
        length=rng.randrange(8,80)+(y-304)//18
        tint=(250,245,202,57) if i%4 else (25,57,70,56)
        line(d,[(x,y),(x+length,y-1),(x+length+7,y-3)],tint,rng.randrange(1,5))
    poly(d,[(0,470),(152,453),(311,489),(489,478),(628,526),(788,503),(940,535),
            (1070,506),(1280,548),(1280,720),(0,720)],soil,deep,4)
    poly(d,[(0,512),(152,478),(312,513),(494,500),(628,545),(778,525),(964,569),
            (1067,526),(1280,572),(1280,720),(0,720)],sand,None)
    for i in range(170):
        x=rng.randrange(-10,1280)
        y=rng.randrange(max(530,519+x//22),720)
        r=rng.choice([1,2,2,4,7])
        line(d,[(x,y),(x+r*3,y-r)],(29,51,53,45),r//3+1)
    if stage in {"harbor","wind","fog","salt"}:
        for i in range(5):
            x=55+i*91 if stage!="salt" else 749+i*93
            y=439+(i%3)*9
            if stage=="fog":
                rect(d,(x,y-60,x+68,y-15),4,"#e5be84",INK,2)
                poly(d,[(x-8,y-57),(x+5,y-82),(x+61,y-82),(x+77,y-57)],
                     ["#f0b485","#db8181","#84b9a8"][i%3],width=2)
                for k in (0,1,2):
                    ellipse(d,(x+10+k*20,y-45,x+18+k*20,y-27),"#ffe59d",INK,1)
            else:
                house(d,x,y,59,46+i%2*9,["#f1bf92","#ead2a6","#a5cfb8"][i%3],
                      ["#9c6258","#526f72","#b47a62"][i%3])
    if stage=="wind":
        for i in range(6):
            x=91+i*158
            line(d,[(x,406),(x,278-i%2*28)],INK,4)
            poly(d,[(x,281-i%2*28),(x+30,290-i%2*28),(x,299-i%2*28)],CORAL,INK,2)
    if stage=="fog":
        for i in range(4):
            rect(d,(105*i-117,332+i*23,105*i+655,351+i*23),14,(237,248,218,86))
    if stage=="ferry":
        poly(d,[(72,447),(445,468),(383,500),(141,511)],"#93665b",INK)
        for x in [115,426,905,1120]:
            line(d,[(x,476),(x,351)],INK,7)
        line(d,[(118,359),(425,373),(682,393),(907,369),(1117,356)],"#e5d0a0",6)
    if stage=="mirror":
        for i in range(8):
            x=65+i*156
            y=385+(i%3)*26
            poly(d,[(x,y),(x+63,y-19),(x+104,y-10),(x+54,y+1)],"#bde0d8",deep,2)
            star(d,x+37,y-18,10,PALE)
    if stage=="final":
        poly(d,[(700,443),(754,405),(802,381),(878,368),(937,351),(1034,355),
                 (1127,383),(1201,422),(1280,421),(1280,540),(698,500)],"#393f5c",deep,3)
        for i in range(7):
            x=760+i*23
            y=498-i*14
            line(d,[(x,y),(x+92,y-6),(x+97,y-16)],"#b1a0a7",5)
        lighthouse(d,1014,392,271,daylight)
    arr=np.array(image,dtype=np.int16)
    grain=np.random.default_rng(34).integers(-4,5,(h,w,1),dtype=np.int16)
    result=Image.fromarray(np.uint8(np.clip(arr+grain,0,255)))
    if memory:
        result=Image.blend(result,Image.new("RGB",(w,h),"#f5cb98"),.28)
    return result


def mouth(d,x,y,c,scale=1,skin=PALE):
    w={"A":12,"B":15,"C":20,"D":26,"E":14,"F":11,"G":18,"H":21,"X":13}.get(c,13)*scale
    h={"A":1,"B":5,"C":10,"D":14,"E":12,"F":12,"G":6,"H":9,"X":2}.get(c,2)*scale
    if h<=2:
        d.arc((x-w,y-4,x+w,y+5),8,171,INK,3)
    else:
        ellipse(d,(x-w*.66,y-h*.58,x+w*.66,y+h*.58),INK,None)
        if c in {"D","H","B","C","G"}:
            rect(d,(x-w*.36,y-h*.38,x+w*.36,y-h*.05),2,skin)


def eye(d,x,y,blink=False,down=False):
    if blink:
        d.arc((x-9,y-6,x+9,y+6),22,158,INK,4)
        return
    ellipse(d,(x-9,y-11,x+9,y+11),PALE,INK,2)
    yy=y+4 if down else y
    ellipse(d,(x-1,yy-5,x+7,yy+5),INK,None)


@lru_cache(maxsize=128)
def character(name, mood, mouth_cue="X", blink=False):
    image=Image.new("RGBA",(360,360))
    d=ImageDraw.Draw(image)
    quiet=mood=="quiet"
    urgent=mood=="urgent"
    if name=="Mara":
        poly(d,[(30,360),(44,309),(92,266),(134,251),(219,250),(268,281),(304,318),(320,360)],
             "#384b63",width=6)
        poly(d,[(55,360),(80,305),(135,269),(147,327),(166,360)],CORAL,width=5)
        poly(d,[(191,360),(215,313),(235,268),(284,315),(308,360)],"#df775b",width=5)
        poly(d,[(132,233),(145,289),(176,316),(216,286),(219,220)],"#dda080",width=5)
        poly(d,[(125,272),(159,290),(182,316),(207,289),(225,266),(238,286),
                (210,332),(169,338),(127,302)],"#5bb5a5",width=5)
        poly(d,[(77,129),(62,92),(92,56),(122,36),(180,13),(234,48),(287,104),(294,158),
                (273,219),(243,247),(106,253),(66,205)],"#df9657",width=6)
        poly(d,[(61,104),(91,51),(181,16),(235,53),(267,95),(216,71),(159,69),(130,95),(98,136)],
             "#ffd581",width=5)
        ellipse(d,(79,89,272,265),"#294753",None)
        poly(d,[(127,109),(182,91),(236,123),(245,154),(236,221),(210,250),
                (174,260),(141,247),(117,226),(109,187),(101,155)],"#e9ac89",width=5)
        poly(d,[(86,166),(91,118),(123,94),(183,88),(230,102),(245,136),(220,131),
                (217,109),(186,130),(168,142),(145,132),(132,166),(103,179)],"#284853",width=4)
        ellipse(d,(224,161,251,194),"#e9ac89",INK,4)
        eye(d,147,171,blink,quiet); eye(d,193,169,blink,quiet)
        line(d,[(138,156 if quiet else 148),(151,148 if quiet else 151),(157,150 if quiet else 154)],INK,4)
        line(d,[(185,150 if quiet else 153),(194,147 if quiet else 145),(204,151 if quiet else 148)],INK,4)
        line(d,[(169,181),(164,195),(177,196)],"#9c5d55",3)
        ellipse(d,(118,198,140,205),"#d18475",None)
        ellipse(d,(199,196,219,203),"#d18475",None)
        mouth(d,173,221,mouth_cue,1.22)
        line(d,[(89,310),(103,330),(101,356)],"#ffd27b",6)
        line(d,[(259,300),(241,331),(242,355)],"#ffd27b",6)
        if urgent:
            rect(d,(250,221,278,312),13,"#e9ac89",INK,4)
            rect(d,(263,215,292,267),10,"#e9ac89",INK,4)
            rect(d,(280,240,305,271),10,"#e9ac89",INK,4)
    elif name=="Button":
        for x in (105,228):
            rect(d,(x-23,273,x+20,326),13,"#a86556",INK,5)
            rect(d,(x-34,310,x+27,332),8,"#ebae67",INK,5)
        ellipse(d,(134,36,217,135),"#cf8a58",INK,6)
        ellipse(d,(153,57,199,112),"#193b45",INK,4)
        poly(d,[(71,260),(86,218),(96,142),(133,98),(177,90),(212,99),
                (241,129),(260,229),(285,267),(264,290),(92,289)],"#64bfa9",width=6)
        poly(d,[(192,100),(218,106),(241,129),(260,229),(283,267),(264,286),
                (220,286),(210,245),(208,177)],"#3d9393",None)
        d.arc((84,104,238,266),158,252,"#b6e6bb",7)
        rect(d,(71,261,284,290),14,"#ebac66",INK,6)
        eye(d,138,190,blink,quiet); eye(d,188,188,blink,quiet)
        mouth(d,166,223,MOUTH_CALM[quiet],.94)
        line(d,[(101,243),(120,248)],"#2d786c",3)
        line(d,[(227,237),(245,244)],"#2d786c",3)
        ellipse(d,(154,274,186,308),"#d88b56",INK,4)
    elif name=="Invoice":
        line(d,[(258,173),(300,191),(303,228),(265,248),(291,278),(278,311)],"#ad675f",5)
        for x,y in ((296,213),(275,252),(288,283)):
            poly(d,[(x-13,y-8),(x,y),(x+12,y-9),(x+9,y+10),(x,y+3),(x-14,y+10)],
                 "#ffc467",width=2)
        poly(d,[(35,124),(156,64),(312,146),(177,250),(123,215)],"#f5a469",width=6)
        poly(d,[(35,124),(179,143),(312,146),(177,250),(179,143)],"#ee795d",width=4)
        poly(d,[(156,68),(179,143),(37,125)],"#ffd797",width=3)
        poly(d,[(103,151),(120,169),(102,179),(70,169)],"#fee2a7",width=3)
        eye(d,143,156,blink,quiet)
        line(d,[(131,140),(151,144)],INK,4)
        line(d,[(190,177),(254,164)],"#b76360",5)
        line(d,[(187,193),(226,184)],"#b76360",3)
    elif name=="Clack":
        for x in (96,263):
            ellipse(d,(x-49,188,x+50,297),"#62674b",INK,6)
            ellipse(d,(x-36,204,x+36,282),"#8b935b",INK,4)
            line(d,[(x-29,233),(x+29,251)],"#dbca83",6)
            line(d,[(x-27,260),(x+27,224)],"#dbca83",5)
            rect(d,(x-42,280,x+41,307),7,"#a67156",INK,4)
        poly(d,[(88,208),(103,104),(144,62),(230,73),(269,115),(282,219),
                (250,264),(117,260)],"#a4ab6a",width=6)
        poly(d,[(103,104),(144,62),(229,73),(269,115),(188,108)],"#d0c681",width=4)
        poly(d,[(221,112),(269,115),(282,221),(250,264),(218,261)],"#727f56",width=4)
        rect(d,(119,136,216,213),12,"#596650",INK,4)
        eye(d,146,165,blink,quiet); eye(d,184,167,blink,quiet)
        mouth(d,167,193,"A" if quiet else "B",.86)
        for x in (133,164,201):
            ellipse(d,(x,224,x+9,233),"#d8bb73",INK,2)
    elif name=="Quilt":
        poly(d,[(40,248),(44,194),(91,155),(178,150),(226,140),(309,164),(328,212),(306,276),
                (248,294),(115,289),(62,276)],"#a294be",width=6)
        for i in range(6):
            x=56+i*43
            poly(d,[(x,224),(x+23,181-i%2*8),(x+43,181-i%2*5),(x+29,238),
                    (x+36,268),(x+7,280)],["#a4af8e","#ccb3cf","#8f91b4"][i%3],width=3)
        line(d,[(53,249),(113,262),(179,259),(252,257),(311,242)],"#566e61",8)
        ellipse(d,(99,184,238,253),"#d5bed1",INK,5)
        eye(d,139,216,blink or not urgent,quiet); eye(d,184,213,blink or not urgent,quiet)
        mouth(d,163,234,"X",.85)
        line(d,[(267,162),(264,132),(280,125)],"#617c6a",4)
    elif name=="Kettle":
        for x in (106,223):
            rect(d,(x,270,x+39,322),11,"#a15351",INK,5)
            rect(d,(x-12,310,x+42,326),8,"#d48759",INK,4)
        ellipse(d,(75,99,278,292),"#bb6656",INK,6)
        rect(d,(201,51,251,127),13,"#8e5552",INK,5)
        ellipse(d,(196,45,256,61),"#e69b63",INK,4)
        rect(d,(111,129,231,241),22,"#523f48",INK,5)
        rect(d,(122,140,220,222),18,"#e49157",INK,4)
        eye(d,147,169,blink,quiet); eye(d,189,168,blink,quiet)
        mouth(d,169,201,"C",.93)
        for x,y in ((94,207),(239,188),(222,246),(100,240)):
            line(d,[(x,y),(x+15,y-1)],"#e29565",4)
        ellipse(d,(133,246,196,269),"#e5bd6f",INK,4)
    elif name=="Prism":
        for i in range(3):
            x=85+i*84
            line(d,[(x+15,236),(x+6,268),(x,290)],INK,9)
            ellipse(d,(x-16,281,x+17,299),"#7bb9bb",INK,4)
        poly(d,[(54,204),(87,130),(162,74),(208,84),(290,144),(301,210),(245,270),
                (138,267),(80,241)],"#a4dce0",width=6)
        poly(d,[(87,130),(150,162),(162,76),(209,83),(222,165),(290,144),
                (300,209),(223,246),(149,232),(80,241),(54,204)],"#73a6ba",width=4)
        poly(d,[(150,162),(222,165),(223,246),(149,232)],"#d5eeee",width=4)
        eye(d,169,193,blink,quiet); eye(d,203,194,blink,quiet)
        mouth(d,185,225,"X",.63)
        star(d,239,133,30,PALE)
        star(d,116,184,12,"#f8d7a7")
    return image


MOUTH_CALM={True:"A",False:"X"}


@lru_cache(maxsize=300)
def sprite(name,mood,mouth_cue,blink,size,pixel=False):
    image=character(name,mood,mouth_cue,blink)
    if pixel:
        return image.resize((48,48),Image.Resampling.NEAREST).resize((size,size),Image.Resampling.NEAREST)
    return image.resize((size,size),Image.Resampling.LANCZOS)


def put(image,name,x,y,size,mood="calm",mouth_cue="X",blink=False,pixel=False):
    layer=sprite(name,mood,mouth_cue,blink,size,pixel)
    image.paste(layer,(round(x-size/2),round(y-size)),layer)


def lamp(d,x,y,s=1,glow=True):
    if glow:
        for r in [87,59,39]:
            ellipse(d,(x-r*s,y-r*s,x+r*s,y+r*s),(255,216,103,21),None)
    poly(d,[(x-34*s,y+40*s),(x-62*s,y+17*s),(x-63*s,y+31*s),(x-36*s,y+53*s),
            (x+60*s,y+53*s),(x+67*s,y+39*s)],"#9a6555",width=4)
    rect(d,(x-28*s,y-26*s,x+29*s,y+39*s),6,"#3a5860",INK,4)
    rect(d,(x-18*s,y-18*s,x+17*s,y+24*s),6,GOLD if glow else "#7a8289",INK,3)
    poly(d,[(x-39*s,y-24*s),(x,y-54*s),(x+42*s,y-24*s)],"#cb8862",width=4)
    if glow:
        star(d,x,y+1*s,14*s,PALE)


def gull(d,x,y,s,color):
    d.arc((x-18*s,y-9*s,x+2*s,y+7*s),186,349,color,max(1,round(s*2)))
    d.arc((x-1*s,y-9*s,x+18*s,y+7*s),190,348,color,max(1,round(s*2)))


@lru_cache(maxsize=64)
def walking_sprite(mood, blink, size, step):
    """Keep the close-up illustration and add a planted lower-body pose for wides."""
    image=Image.new("RGBA",(360,460))
    d=ImageDraw.Draw(image)
    shift=(0,8,14,8,0,-8,-14,-8)[step]
    for x,delta,boot in [(111,shift,"#6d7e75"),(199,-shift,"#82978b")]:
        poly(d,[(x,323),(x+59,326),(x+47+delta,418),(x+14+delta,423)],
             "#354c63",width=6)
        rect(d,(x+9+delta,399,x+53+delta,435),8,boot,INK,5)
        poly(d,[(x+8+delta,421),(x+48+delta,420),(x+72+delta,433),
                (x+73+delta,451),(x+3+delta,451)],"#624e53",width=5)
        line(d,[(x+10+delta,444),(x+68+delta,444)],"#cba783",3)
    image.alpha_composite(character("Mara",mood,"X",blink))
    return image.resize((round(size*360/460),size),Image.Resampling.LANCZOS)


def walk(image,x,y,size,mood,blink,t,still=False):
    step=0 if still else int(t*7)%8
    sprite=walking_sprite(mood,blink,size,step)
    image.paste(sprite,(round(x-sprite.width/2),round(y-size)),sprite)


def cupboard(d,t,a):
    flare=smooth_action(a)
    rect(d,(137,181,393,589),14,"#9b6258",INK,7)
    rect(d,(162,211,374,562),4,"#493e45",INK,5)
    d.polygon([(169,242),(367,244),(360,260),(166,259)],fill="#bd8264")
    door=152+179*flare
    poly(d,[(166,210),(363-door,249),(363-door,579),(166,563)],"#b78064",width=6)
    if door<181:
        ellipse(d,(344-door,393,355-door,404),GOLD,INK,3)
    if flare>.26:
        x=370+188*flare
        y=390+147*flare
        xx=430-151*flare
        yy=552-26*flare
        line(d,[(x,y),(xx,yy)],"#8b6359",12)
        poly(d,[(xx-30,yy+14),(xx-7,yy-4),(xx+12,yy+3),(xx-6,yy+38),
                (xx-43,yy+31)],"#d8b579",width=4)
        for i in range(4):
            line(d,[(xx-12+i*5,yy+9),(xx-34+i*8,yy+26)],"#967256",2)


def smooth_action(a):
    x=max(0,min(1,(a-.17)/.46))
    return x*x*(3-2*x)


def porches(d,t,a):
    pivot=779
    base=552
    span=49+121*(.5+.5*cos(t*1.27+2))
    slide=5*sin(t*2)
    for x in (pivot-8,pivot+198):
        line(d,[(x,base),(x,base-252)],INK,9)
    poly(d,[(pivot,base-101),(pivot+span,base-110+slide),(pivot+span,base-29+slide),
            (pivot,base-19)],"#c28969",width=5)
    for i in (0,1,2,3):
        x=pivot+span*(i+.5)/4
        line(d,[(x,base-97),(x,base-28)],"#694e55",3)
    line(d,[(672,284),(784,320),(968,302),(1095,254)],"#614d54",4)
    for i in range(4):
        x=735+i*104
        y=308-8*abs(i-1)
        stretch=32*sin(t*5+i)
        poly(d,[(x,y),(x+20,y-2),(x+43+stretch,y+45),
                (x+3+stretch,y+55),(x-14+stretch,y+39)],(CORAL,CREAM_ART,"#a3d3b7","#bdabca")[i],
             width=3)


CREAM_ART="#fcdd99"


def receipt(d,x,y,slip=.0):
    points=[(x,y),(x+163,y+9),(x+171,y+179),(x+146,y+192),(x+124,y+179),
            (x+107,y+191),(x+87,y+177),(x+70,y+191),(x+54,y+174),(x+32,y+187),(x+9,y+178)]
    poly(d,points,"#fff2c4",width=4)
    text(d,(x+21,y+31),"PORCH RUN",20,INK,"mono")
    text(d,(x+22,y+70),"Clothesline",14,INK,"mono")
    text(d,(x+24,y+106),"Paid",16,"#b26662","mono")
    if slip>.45:
        text(d,(x+24,y+133),"Drying fee +1",13,INK,"mono")


def bell_on_rail(d,x,y,lit=False):
    line(d,[(x-78,y+54),(x+99,y+32)],INK,11)
    line(d,[(x-59,y+52),(x-57,y+103)],INK,7)
    line(d,[(x+82,y+36),(x+86,y+89)],INK,7)
    ellipse(d,(x-17,y-61,x+19,y-26),"#b78157",INK,4)
    poly(d,[(x-32,y+35),(x-22,y-26),(x-12,y-40),(x+16,y-42),
            (x+28,y-27),(x+39,y+35)],"#69b6aa",width=5)
    rect(d,(x-35,y+28,x+42,y+43),7,"#e2ad71",INK,4)
    ellipse(d,(x-7,y+33,x+14,y+51),"#e4a467",INK,4)
    if lit:
        star(d,x+36,y-15,17,PALE)
