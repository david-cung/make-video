"""Story-driven staging, source inserts, and timed animation on twos."""
from bisect import bisect_right
from math import cos, pi, sin
from random import Random

from PIL import Image, ImageDraw

from drawing import *
from shared import FPS
from tracker import draw_tracker

FORMATS={"performance","reenactment","environment","gameplay","source","infographic","explanation",
         "paper","reaction","action","emotion","introduction","item","tracker","journey","metaphor",
         "comedy","flashback"}


def marker(d,day,label=None):
    box(d,(51,46,227,86),INK,r=14)
    txt(d,68,66,day,20,CREAM,"mono","lm")
    if label:
        txt(d,56,106,label,23,CREAM,"text",stroke=2)


def overlay(d,t,intensity=1):
    for i in range(47):
        x=(i*131-321*t*intensity)%1400-57
        y=(i*67+178*t*intensity)%742-12
        line(d,[(x,y),(x-26*intensity,y+32*intensity)],(209,224,238,116),2)
    for j in range(11):
        x=(j*132+t*92)%1330-34
        y=522+j%4*29
        line(d,[(x,y),(x+42,y-7),(x+76,y-7)],(200,226,222,100),2)


def splash(d,x,y,at):
    if not 0<=at<=1:
        return
    for i in range(21):
        s=sin(i*89)
        xx=x+at*(230*s)
        yy=y-53*(1+sin(i*17.3))*sin(pi*at)
        r=max(1,round(4*(1-at)*(1+i%4)))
        ellipse(d,(xx-r,yy-r,xx+r,yy+2*r),("#d5e5dd" if i%2 else "#79b4b6"),None)


def dust(d,x,y,t):
    for i in range(7):
        a=(t*1.6+i/7)%1
        xx=x-87*a-(i%3)*19
        yy=y-45*sin(a*pi)
        r=2+12*a
        ellipse(d,(xx-r,yy-r,xx+r,yy+r),(242,211,179,round(130*(1-a))),None)


def bug(d,x,y,t):
    for i in range(9):
        p=(x+i*61+27*cos(t*.79+i),y+20*sin(t+i))
        star(d,*p,3+i%3,"#ffe5ae")


def ramp(d,t,broken=False,detail=False):
    n=6 if not broken else 4
    for i in range(n):
        x=(341+i*103) if not detail else 124+i*135
        y=523-i*20 if not detail else 465-i*29
        plank(d,x,y,.9 if not detail else 1.25,-.2)
        if i in {0,2,n-1}:
            line(d,[(x,y+12),(x,y+74)],"#634855",7)
    if not broken:
        k=559 if not detail else 449
        j=456 if not detail else 373
        sign(d,k,j,.8 if not detail else 1.3,"PRIVATE",-.13)
    else:
        a=ease((t-.08)*1.7)
        plank(d,744+145*a,452+142*a,.9,a*.55)
        if a>.12:
            splash(d,832,593,a)


class Scene:
    def __init__(self,beat):
        self.b=beat
        self.env=beat["environment"]
        self.bg=background(self.env)
        self.pose=beat["pose"]
        self.face=beat["expression"]
        self.kind=beat["animation"]
        self.mode=beat["visual"]
        self.span=beat["frames"]/FPS
        mouth=beat.get("mouth") or []
        self.mouth=mouth
        self.starts=[c["start"] for c in mouth]
        self.trans=beat.get("transition","hard_cut")
        self.fx=beat.get("effects",[])
        self.layers=[]
        for layer in beat.get("layers",[]):
            with Image.open(layer["path"]) as bitmap:
                height=layer["height"]
                asset=bitmap.resize((round(height*bitmap.width/bitmap.height),height),Image.Resampling.LANCZOS)
            self.layers.append((layer,asset))
        self.cam=beat["camera"]
        selected=beat["selected"]
        self.sentence_cuts=[(beat["leadFrames"]/FPS+c["startSample"]/48000)/self.span
                            for c in selected["sentences"]]
        self.variants={"wide":(380,610),"medium":(470,649),"close":(660,840),
                       "detail":(530,810),"low":(530,668),"high":(330,566),
                       "extreme_wide":(240,593),"extreme_close":(805,880),
                       "over_shoulder":(490,719),"pov":(295,612)}
    def on(self,number,fallback):
        return self.sentence_cuts[number] if number<len(self.sentence_cuts) else fallback
    def speech(self,t):
        curr=t-self.b["leadFrames"]/FPS
        p=bisect_right(self.starts,curr)-1
        return self.mouth[p]["value"] if p>=0 and curr<self.mouth[p]["end"] else "X"
    def layer(self,image,depth,a):
        for layer,asset in self.layers:
            if layer["depth"]==depth:
                x=layer["x"]+layer.get("travelX",0)*ease(a)
                y=layer["y"]+layer.get("travelY",0)*ease(a)
                put(image,asset,x,y)
    def frame(self,f,animatic=False):
        f=max(0,min(f,self.b["frames"]-1))
        if animatic:
            # Keep the three planned cut points of story, work in held key poses.
            f=[8,int(self.b["frames"]*.49),int(self.b["frames"]*.82)][min(2,int(f*3/self.b["frames"]))]
        t=f/FPS
        a=f/self.b["frames"]
        image=self.bg.copy()
        d=ImageDraw.Draw(image,"RGBA")
        self.layer(image,"background",a)
        if self.env=="storm":
            overlay(d,t)
        elif self.env=="nest":
            bug(d,311,370,t)
        self.layer(image,"midground",a)
        blink=2.22<t%3.41<2.35
        cue=self.speech(t)
        if self.kind in {"run","break","sail","land"}:
            self.action(image,d,t,a,blink,cue)
        elif self.kind=="diagram":
            self.diagram(image,d,t,a,blink,cue)
        elif self.kind=="mat":
            self.rock(image,d,t,a,blink,cue)
        elif self.kind=="steal":
            self.steal(image,d,t,a,blink,cue)
        elif self.kind=="reveal":
            self.reveal(image,d,t,a,blink,cue)
        elif self.kind=="nest":
            self.nest(image,d,t,a,blink,cue)
        elif self.kind=="sign":
            self.callback(image,d,t,a,blink,cue)
        else:
            self.generic(image,d,t,a,blink,cue)
        self.layer(image,"foreground",a)
        if self.b.get("challenge"):
            draw_tracker(d,self.b["challenge"],a)
        if animatic:
            box(d,(33,658,330,696),INK,r=11)
            txt(d,51,678,f"ANIMATIC  /  {self.b['id'].upper()}",16,CREAM,"mono","lm")
        return image
    def action(self,im,d,t,a,blink,cue):
        if self.kind=="land":
            if a>=self.on(2,.77):
                cabin(d,796,491,1.84)
                mat(d,761,650,1.75)
                rook(im,375,774,577,"relieved","happy",cue,blink)
                for j in range(3):
                    x=627+j*123
                    y=637+9*sin(t*3+j)
                    crab(d,x,y,.49,t+j)
                    if a<.83:
                        star(d,x-44,y-43,11,CREAM)
                return
            p=ease(a*2.4)
            x=493+216*p
            y=593+8*sin(t*3)*(1-p)
            crab(d,x,y,1.12,t*(1-p),house=True)
            if a>=.46:
                for j in range(3):
                    crab(d,x+145+j*83,y+34+j%2*9,.24,t+j)
                mat(d,x+47,y+22,.56)
                rook(im,x-261,638,437,"relieved","happy",cue,blink)
            else:
                splash(d,x-147,y,1-ease(a*2))
                rook(im,x+60,y-320,258,"land","happy","X",blink)
            if a<.24:
                marker(d,"DAY 100","The far bank")
            return
        going=self.kind=="run"
        sail=self.kind=="sail"
        if self.kind=="break" and .34<a<.54:
            waves(d,437,t*190,"#5e8394",(210,231,225,112),31)
            waves(d,567,t*330,"#6b9ca9",(210,231,225,130),17)
            p=ease((a-.34)/.20)
            plank(d,650+344*p,437+63*p,3.85,.44+p*.18)
            line(d,[(0,386),(336,505),(365,548)],"#f2c391",9)
            for j in range(7):
                x=228+j*127+44*p
                y=461+j%3*43+25*sin(t*9+j)
                star(d,x,y,3+j%3*3,"#d5e4d7")
            splash(d,621+180*p,514+49*p,(t*.88)%1)
            return
        if going:
            x=802+77*sin(.70*t)-171*ease((a-.54)*2.2)
            y=643+17*sin(t*3.1)
            s=1.12 if a<.46 else 1.18
            if a<.28:
                marker(d,"DAY 99","Original fictional adventure")
        elif sail:
            x=500+379*ease((a-.22)/.74)
            y=643+12*sin(t*2.5)
            s=1.11 if a<.57 else 1.05
        else:
            x=552+125*ease((a-.25)*1.65)
            y=626+17*sin(t*3.8)
            s=1.09
            if a<.26:
                ramp(d,t,False)
            else:
                ramp(d,t-.26*self.span,True)
        if self.env=="storm":
            waves(d,600,t*105,"#5e8394",(210,231,225,112),21 if going else 11)
        if going or sail:
            for j in range(8):
                x1=(t*440+j*171)%1450-90
                y1=289+j*29
                line(d,[(x1,y1),(x1+129+j%3*58,y1+19)],(229,234,222,142),3)
        crab(d,x,y,s,t if going or not sail else .64*t,"sad" if self.kind=="break" else "plain",True,
             sail=max(a-.20,0)*self.span if sail else 0)
        roof_y=y-s*(128+183*1.16)
        if going and a<.2:
            # Show the impossible silhouette in the first frame.
            pose="brace"
        elif going:
            pose="sprint" if int(t*8)%2 else "sprint_air"
        elif sail:
            pose="reach" if a<.35 else "haul"
        else:
            pose="brace" if a<.62 else "scared"
        x1=x+37+(7+23*sin(t*7) if going else 0)
        y1=roof_y+14+9*sin(t*7 if going else t*4)
        rs=min(round(224*s),max(175,round(y1-24)))
        rook(im,x1,y1,rs,pose,self.face,cue if a>.68 and going else "X",blink,
             "side" if (going and a>=.38) or sail else "three-quarter")
        if sail and a>.30:
            line(d,[(x1+24,y1-rs*.40),(x-47,y1+5),(x-48-s*7,y1-56)],"#f1ce91",4)
        if self.kind=="break" and .265<a<.276:
            poly(d,[(695,395),(725,366),(738,417),(787,371),(765,434),(810,458),
                    (752,458),(760,509),(723,480),(684,512),(693,459),(649,441)],"#ffe9b3",INK,5)
        splash(d,x-112*s,y-10,(t*.72)%1)
        if self.env=="storm" and a>.35:
            waves(d,699,-t*170,"#729a9d",(196,226,225,160),9)
    def diagram(self,im,d,t,a,blink,cue):
        if a<.58:
            rook(im,391,660,547,"hero" if a<.29 else self.pose,self.face,cue,blink)
        else:
            rook(im,213,692,448,"point","confused",cue,blink)
        box(d,(655,124,1186,562),"#26354a",INK,23,6)
        txt(d,704,168,"SURVIVAL RULE",21,SCARF,"mono")
        txt(d,698,211,"100 SUNSETS",54,CREAM,"headline")
        for j in range(10):
            xx=703+45*j
            ellipse(d,(xx,322,xx+29,351),SCARF if j<int(10*ease(a/.51)) else "#49566a",None)
        if a>.18:
            txt(d,707,392,"One roof. Every night.",24,CREAM)
        if a>.59:
            poly(d,[(685,451),(1133,425),(1149,504),(695,527)],"#ce7076",width=5)
            txt(d,919,474,"ISLAND RULE  /  GET OFF",22,CREAM,"mono","mm")
    def rock(self,im,d,t,a,blink,cue):
        hit=self.on(3,.61)
        rock=[(535,482),(623,420),(821,421),(990,495),(984,578),(877,619),(598,610),(525,555)]
        if a<hit:
            poly(d,rock,"#848392",width=8)
            poly(d,[(535,482),(623,420),(821,421),(990,495),(881,527),(622,508)],"#b1a5a3",width=5)
            mat(d,757,486,.86)
            rook(im,399,665,502,self.pose if a<.31 else "think",
                 "smug" if a<.38 else "suspicious",cue,blink)
            if a>.21:
                line(d,[(598,548),(617,545)],INK,4)
                ellipse(d,(607,539,622,553),INK,None)
        elif a<hit+.12:
            b=ease((a-hit)/.12)
            poly(d,[(x+111*b,y-72*sin(b*pi)) for x,y in rock],"#a4979d",width=7)
            rook(im,413-82*b,654,499,"shock","surprised","X",False)
            mat(d,761-446*b,471-145*sin(b*pi),.91,-.19)
            for j in range(7):
                x=303+j*80
                line(d,[(x,204+j%3*42),(x+55,230+j%3*42)],(255,240,206,170),4)
        else:
            # Reaction hold. The foreground mat lands with the face pinned beneath.
            box(d,(0,353,1280,720),"#a9ab7e")
            poly(d,[(756,496),(1164,507),(1245,638),(1123,692),(807,657)],"#8f8593",width=10)
            rook(im,520,852,730,"settle","deadpan",cue,blink)
            mat(d,492,377,1.89,-.07)
            ellipse(d,(1029,568,1066,601),CREAM,INK,4)
            ellipse(d,(1053,578,1068,593),INK,None)
            if a<hit+.24:
                dust(d,477,650,t)
    def steal(self,im,d,t,a,blink,cue):
        if a<.49:
            marker(d,"FIRST WEEK")
            for j in range(3):
                plank(d,826,573-18*j,.96,-.13)
        fade=ease((a-.18)/.48)
        x=1050-368*fade+335*ease((a-.81)/.19)
        y=609+7*sin(t*6)
        rook(im,352,657,490,"point" if a<.49 else "suspicious","suspicious",cue,blink)
        crab(d,x,y,1.25,t,"plain")
        if a<.50 and a>.20:
            plank(d,x-12,y-88,.87,.1)
        elif a>=.50:
            sign(d,(x+32 if a>.81 else 902),468+20*ease((a-.81)/.19),1.05,"PRIVATE",-.14)
        if .32<a<.54:
            txt(d,1021,165,"PATCH",50,CREAM,"headline","mm",2)
            txt(d,1021,215,"Suspiciously handy",24,CREAM,"text","mm",2)
    def reveal(self,im,d,t,a,blink,cue):
        if a<self.on(1,.39):
            marker(d,"DAY 98")
            for i in range(9):
                x=187+i*82
                y=605-i*22
                if i<2+13*a:
                    for j in [-1,1]:
                        ellipse(d,(x+j*15-4,y+j*7-4,x+j*15+7,y+j*7+4),"#597879",None)
            rook(im,526,636,386,"crouch","confused",cue,blink,view="back")
            ramp(d,t)
        elif a<self.on(2,.74):
            ramp(d,t,detail=True)
            crab(d,890,482,.72,t)
            rook(im,287,730,451,"think","disbelief",cue,blink,"side")
        else:
            ramp(d,t,detail=True)
            line(d,[(455,330),(447,279),(533,258)],SCARF,5)
            box(d,(523,224,1111,283),INK,r=14)
            txt(d,549,254,"A HANDRAIL. ON PURPOSE.",24,CREAM,"mono","lm")
    def nest(self,im,d,t,a,blink,cue):
        cut=self.on(1,.39)
        if a<cut:
            for i in range(5):
                plank(d,287+i*173,306+i%2*18,1.17,-.15+i*.04)
            crab(d,793,604,.79,t*.23,"sad")
            rook(im,373,661,520,"kneel","worried",cue,blink,"side")
            for i in range(3):
                egg(d,628+i*57,576+i%2*22,.89)
        else:
            for i in range(8):
                x=414+i*63
                line(d,[(x,541+i%2*13),(x+25,607),(x+79,624)],"#9c766d",4)
            for i in range(3):
                egg(d,576+i*78,535+i%2*23,1.58)
            rook(im,386,758,537,"kneel","sad","X",blink,"back")
            if a>.82:
                crab(d,1023,611,.97,t*.24,"sad")
    def callback(self,im,d,t,a,blink,cue):
        if a<.28:
            cabin(d,840,538,2)
            mat(d,716,624,1.21)
            rook(im,356,682,496,"hold","happy",cue,blink)
        else:
            # Reverse angle built as an interior, with clear staging for the prop handoff.
            d.rectangle((0,0,1280,720),fill="#756078")
            for j in range(7):
                x=j*207
                line(d,[(x,8),(x+38,460),(x+8,720)],"#5b4b64",6)
            poly(d,[(0,492),(675,489),(850,475),(1280,448),(1280,720),(0,720)],"#bd947a",width=5)
            box(d,(740,86,1081,370),"#f4c390",INK,6,9)
            line(d,[(899,92),(900,368)],INK,7)
            x=948-220*ease((a-.42)/.35)
            crab(d,x,638,1.21,t*.36)
            sign(d,x-42,446,.88,"PRIVATE",-.12)
            rook(im,395,743,592,"facepalm" if a>.68 else "talk","embarrassed",cue,blink)
            mat(d,682,671,1.02)
            if a>.87:
                box(d,(434,61,847,121),INK,r=20)
                txt(d,640,92,"ROOMMATES",31,CREAM,"headline","mm")
        if a>.965:
            im.paste(Image.blend(im,Image.new("RGB",(W,H),INK),ease((a-.965)/.035)))
    def generic(self,im,d,t,a,blink,cue):
        size,y=self.variants.get(self.cam,self.variants["medium"])
        x=410+288*ease(a)
        pose=self.pose
        if self.mode=="action":
            pose=["brace",self.pose,"land"][min(2,int(a*3))]
            dust(d,x,y,t)
        if self.mode in {"journey","tracker","infographic","explanation"}:
            box(d,(769,132,1197,425),INK,r=15)
            for i in range(6):
                rect=(804+59*i,347,846+59*i,383)
                box(d,rect,SCARF if i<=round(a*5) else "#577078",r=5)
            txt(d,804,193,self.b.get("overlay","Progress"),37,CREAM)
        if self.mode in {"paper","flashback"}:
            d.rectangle((29,29,1250,685),outline=CREAM,width=4)
        rook(im,x,y,round(size),pose,self.face,cue,blink,
             view="side" if self.cam=="pov" else ("back" if self.cam=="over_shoulder" else "three-quarter"))
