"""Emerald storytelling stage, with commands re-timed from verified battle cues."""
from bisect import bisect_right
from copy import deepcopy
from math import cos, pi, sin
from random import Random

from PIL import Image, ImageDraw

from pokemon_art import *
from shared import FPS


def capsule(d,x,y,word,color=PALE,width=None):
    width=width or 44+len(word)*11
    box(d,(x,y,x+width,y+37),"#2d3046",INK,11)
    box(d,(x+12,y+12,x+22,y+22),color,r=3)
    txt(d,x+31,y+19,word,15,PALE,"mono","lm")


def type_bar(d,x,y,text,color):
    box(d,(x,y,x+185,y+31),color,INK,8)
    txt(d,x+92,y+16,text,16,INK,"mono","mm")


def gauge(d,x,y,w,mon,mode="full"):
    if not mon:
        return
    ratio=mon["hp"]/max(1,mon["maxHP"])
    color=HOT if ratio<.29 else (AMBER if ratio<.54 else GRASS)
    c=COLOR[mon["types"][0]]
    box(d,(x,y,x+w,y+97),"#242b40",INK,15)
    icon(d,x+40,y+43,24,mon["types"][0],13)
    txt(d,x+79,y+13,mon["nickname"].upper(),23,c)
    txt(d,x+w-17,y+25,f"LV {mon['level']}",17,PALE,"mono","rm")
    box(d,(x+79,y+50,x+w-20,y+61),"#535364",r=5)
    end=x+79+(w-99)*ratio
    if end>x+79:
        box(d,(x+79,y+50,end,y+61),color,r=5)
    txt(d,x+79,y+70,f"{mon['hp']} / {mon['maxHP']} HP",16,PALE,"mono")
    if mon["speedStage"]<0:
        txt(d,x+w-16,y+78,f"SPEED {mon['speedStage']:+d}",14,AMBER,"mono","rm")


def accent(d,t,x0=30,y0=180,w=1240,h=398,motion=1):
    for i in range(16):
        x=(i*131+t*57*motion)%w+x0
        y=(i*49+t*13)%h+y0
        r=3+i%4
        star(d,x,y,r,((255,230,161,82) if i%2 else (177,206,208,84)))


def foliage(d,t,height=720):
    for i in range(14):
        x=i*102-55
        y=height+5+i%2*17
        spread=29+7*sin(t*1.1+i)
        for j in range(4):
            at=x+j*18
            poly(d,[(at-8,y),(at+spread, y-32-(i*12+j*15)%52),(at+16,y-9),(at+32,y)],
                 (52,96,83,220) if i%2 else (64,114,91,211),None)


def plate_shadow(d,x,y,r):
    ellipse(d,(x-r*1.35,y-15,x+r*1.35,y+19),(37,35,54,119),None)
    ellipse(d,(x-r*.72,y-10,x+r*.72,y+9),(216,185,177,71),None)


def model_event(d,event,elapsed,start,target,short=False):
    ax,ay=start
    tx,ty=target
    if elapsed<-.67 or elapsed>.65:
        return
    element=event.get("element","normal")
    color=COLOR[element]
    if event["kind"]!="battle-move":
        return
    if elapsed<0:
        flight=ease((elapsed+.57)/.57)
        x=ax+(tx-ax)*flight
        y=ay+(ty-ay)*flight-65*sin(flight*pi)
        if element=="water":
            for i in range(12):
                at=max(0,flight-i*.031)
                xx=ax+(tx-ax)*at
                yy=ay+(ty-ay)*at-65*sin(at*pi)
                r=8+(11-i)*3
                ellipse(d,(xx-r,yy-r*.44,xx+r,yy+r*.44),WATER if i%2 else "#bff1e5",None)
        elif element=="rock":
            for i in range(4):
                xx=x+22*i*sin(i*2.2+elapsed)
                yy=y+(i%2)*29-20*i
                r=17+(i%3)*15
                pts=[(xx+r*cos(j*pi/3+flight),yy+r*sin(j*pi/3+flight)) for j in range(6)]
                contour(d,pts,color,4)
        elif element=="grass":
            for i in range(19):
                p=(flight+i/19)%1
                xx=tx+(ax-tx)*p
                yy=ty+(ay-ty)*p-64*sin(pi*p)+36*sin(13*p)
                star(d,xx,yy,5+(i%6),GRASS)
        elif element=="fire":
            for i in range(6):
                xx=x+i*19*(1 if ax>tx else -1)
                yy=y+16*sin(i+flight*12)
                poly(d,[(xx-19,yy),(xx,yy-31),(xx+6,yy-12),(xx+22,yy-28),(xx+16,yy+18)],color,None)
        elif element=="electric":
            zig=[(ax,ay)]
            for i in range(1,8):
                p=flight*i/7
                zig.append((ax+(tx-ax)*p,ay+(ty-ay)*p+(22 if i%2 else -19)))
            line(d,zig,PALE,8)
            line(d,zig,color,4)
        else:
            for i in range(5):
                xx=x+32*sin(i*2+flight)
                yy=y+29*cos(i*2+flight)
                if element=="ice":
                    poly(d,[(xx,yy-23),(xx+11,yy),(xx,yy+23),(xx-11,yy)],color,None)
                else:
                    d.arc((xx-31,yy-31,xx+31,yy+31),45+int(elapsed*90),295+int(elapsed*90),color,4)
        if elapsed<-.37:
            d.arc((ax-65,ay-67,ax+65,ay+66),145,350,PALE,4)
    elif event.get("hit") and elapsed<.44:
        q=elapsed/.44
        if elapsed<.11:
            star(d,tx,ty,78*(1-q),PALE)
        for i in range(22):
            r=(40+i*4)*q
            u=i*2.399
            xx=tx+r*cos(u)
            yy=ty+.71*r*sin(u)
            w=max(2,round((1-q)*(4+i%8)))
            line(d,[(xx,yy),(xx-2*w*cos(u),yy-2*w*sin(u))],color,w)


class PokemonScene:
    def __init__(self,beat):
        self.beat=beat
        self.span=beat["frames"]/FPS
        self.style=beat["style"]
        self.data=beat["pokemon"]
        self.cues=self.data["cues"]
        self.flavor=beat["id"]
        self.mouth=beat.get("mouth",[])
        self.ends=[m["start"] for m in self.mouth]
        self.width=W
        self.height=H
        self.sets={"battle":"arena","rules":"lab","starter":"lab","route":"route","forest":"forest",
                   "map":"town","arena":"arena","reaction":"gym","wrap":"town",
                   "recorded":"lab","recorded-narrator":"lab"}
        self.background=environment(self.sets[self.style])
        self.sentences=[(beat["leadFrames"]/FPS+s["startSample"]/48000)/self.span
                        for s in beat["selected"]["sentences"]]

    def speech(self,t):
        a=t-self.beat["leadFrames"]/FPS
        i=bisect_right(self.ends,a)-1
        return self.mouth[i]["value"] if i>=0 and a<self.mouth[i]["end"] else "X"

    def line_at(self,n,fallback):
        return self.sentences[n] if n<len(self.sentences) else fallback

    def voice_plate(self,frame):
        im=environment("lab").copy()
        d=ImageDraw.Draw(im,"RGBA")
        t=frame/FPS
        accent(d,t)
        notebook(d,75,154,525,335)
        txt(d,148,210,"MICA",58,INK,"headline")
        txt(d,151,287,"EMERALD RUN",26,INK,"mono")
        txt(d,151,337,"Narrator audition",22,INK)
        mica(im,910,717,593,"talk" if t<4.25 else "facepalm","focus" if t<4.25 else "deadpan",
             self.speech(t),"three-quarter",t%3.2>3.04)
        capsule(d,57,44,"FICTIONAL REENACTMENT" if self.beat.get("fictional",True) else "RECORDED CHALLENGE",WATER)
        return im

    def frame(self,frame,animatic=False):
        f=min(frame,self.beat["frames"]-1)
        t=f/FPS
        a=f/self.beat["frames"]
        image=self.background.copy()
        d=ImageDraw.Draw(image,"RGBA")
        cue=self.speech(t)
        blink=t>1 and 2.25<t%3.17<2.40
        if self.style in {"recorded","recorded-narrator"}:
            return self.voice_plate(f)
        if self.style in {"battle","arena"}:
            self.fight(image,d,a,t,cue,blink)
        elif self.style=="reaction":
            self.reaction(image,d,a,t,cue,blink)
        elif self.style=="rules":
            self.rules(image,d,a,t,cue,blink)
        elif self.style=="starter":
            self.starter(image,d,a,t,cue,blink)
        elif self.style in {"route","forest"}:
            self.encounter(image,d,a,t,cue,blink)
        elif self.style=="map":
            self.chart(image,d,a,t,cue,blink)
        else:
            self.finish(image,d,a,t,cue,blink)
        capsule(d,42,32,"FICTIONAL REENACTMENT",WATER)
        if animatic:
            capsule(d,1000,32,"ANIMATIC",AMBER,237)
        return image

    def arena_state(self,a):
        state=deepcopy(self.data["startState"])
        enemy=deepcopy(self.data.get("opponent"))
        active="receipt" if self.flavor=="absorb" else "clip"
        effect=None
        stamp=-100
        for i,q in enumerate(self.cues):
            when=q["fraction"]
            ev=q["event"]
            if self.flavor=="geodude" and i==1 and a>=when-.105:
                enemy=deepcopy(self.data["secondOpponent"])
            if abs(a-when)*self.span<.70:
                effect=ev
                stamp=(a-when)*self.span
            if a<when:
                continue
            if ev["kind"]=="switch":
                active=ev["player"]["id"]
            for v in ("actorAfter","after"):
                m=ev.get(v)
                if not m:
                    continue
                if m["id"] in {"clip","receipt"}:
                    state[m["id"]]=m
                else:
                    enemy=m
        return state,active,enemy,effect,stamp

    def fight(self,im,d,a,t,cue,blink):
        state,active,enemy,fx,stamp=self.arena_state(a)
        left=state[active]
        camera_low=self.flavor in {"cold","nosepass"} or (.45<a<.62 and self.flavor=="absorb")
        y=392 if camera_low else 408
        x1,x2=(436,922) if camera_low else (463,918)
        tile=65 if camera_low else 50
        if self.flavor=="cold" and a<.105:
            f=ease(a/.105)
            for i in range(8):
                x=(i*158+t*359)%1330
                line(d,[(x,174+i%5*27),(x+70,178+i%5*27)],(244,214,168,122),3)
            notebook(d,416,126,726,174)
            txt(d,468,166,"THE FIRST GYM",52,INK,"headline")
            txt(d,474,236,"AN EMERALD NUZLOCKE REENACTMENT",20,INK,"mono")
        else:
            capsule(d,52,93,("FLASH-FORWARD" if self.flavor=="cold" else "RUSTBORO GYM"),AMBER)
        accent(d,t,321,166,869,324,2 if camera_low else 1)
        if fx and fx["kind"]=="battle-move" and -.43<stamp<.27 and self.flavor!="geodude":
            # A tighter pose layout for the impact keeps the data overlays pinned.
            x1,x2,y,tile=511,938,359,85
            for i in range(12):
                start_x=(i*177+t*298)%1360-48
                start_y=205+i%6*33
                line(d,[(start_x,start_y),(start_x+116,start_y+13)],(242,223,198,100),3)
        if fx and fx["kind"]=="battle-move" and 0<stamp<.24:
            if fx["before"]["id"]==active:
                x1-=32*(1-ease(stamp/.24))
            else:
                x2+=32*(1-ease(stamp/.24))
        if self.flavor=="absorb" and a>.84:
            for i in range(14):
                star(d,(i*84+t*46)%1280,165+(i*51)%377,7+(i%3)*4,AMBER)
        if left["hp"]:
            plate_shadow(d,x1,y+73,tile)
            icon(d,x1,y+5*sin(t*4),tile,left["types"][0],int(t*65))
        if enemy and enemy["hp"]:
            plate_shadow(d,x2,y+77,tile+14)
            icon(d,x2,y+6*cos(t*3),tile+12,enemy["types"][0],-int(t*45))
        elif enemy:
            for i in range(11):
                star(d,x2+66*sin(i*27+t),y+58*cos(i*7)-4*i,4+i%5,ROCK)
        if fx and fx["kind"]=="battle-move":
            forward=fx["actorBefore"]["id"] in {"clip","receipt"}
            model_event(d,fx,stamp,(x1,y) if forward else (x2,y),(x2,y) if forward else (x1,y))
            if -.12<stamp<.7:
                caption=fx["moveName"].upper()
                if fx.get("hit") and stamp>=0:
                    caption+="   "+("CRITICAL" if fx.get("critical") else (f"×{fx['effectiveness']:g}" if fx["effectiveness"]!=1 else f"−{fx['damage']} HP"))
                elif not fx.get("hit") and stamp>=0:
                    caption+="   MISSED"
                box(d,(462,478,822,526),INK,r=12)
                txt(d,642,503,caption,21,PALE,"mono","mm")
        if fx and fx["kind"]=="item-trigger" and stamp>=0:
            type_bar(d,1024,298,"ORAN BERRY",GRASS)
            for j in range(5):
                star(d,x2+65*sin(j*2),y-93+17*j,9,GRASS)
        if self.flavor=="geodude" and .67<a<.93:
            type_bar(d,836,105,"WATER ×4",WATER)
            txt(d,837,151,"Rock ×2  ·  Ground ×2",20,PALE)
        if self.flavor=="nosepass" and .04<a<.25:
            type_bar(d,861,103,"WATER ×2",WATER)
            txt(d,861,151,"Pure Rock",21,PALE)
        if self.flavor=="absorb" and a>.86:
            notebook(d,544,128,470,146)
            txt(d,778,169,"RECEIPT WINS",39,INK,"headline","mm")
            txt(d,777,228,"Clip stays on the team.",21,INK,"text","mm")
        gauge(d,307,544,335,left)
        gauge(d,863,544,334,enemy)
        pose="command" if fx and fx.get("hit") and fx.get("actorBefore",{}).get("id")==active else ("panic" if left["hp"]<=15 else "brace")
        expr="scared" if left["hp"]<=15 else "determined"
        if self.flavor=="absorb" and a>.86:
            pose,expr="celebrate","happy"
        mica(im,192,680,373 if not camera_low else 420,pose,expr,cue if a>.16 else "X",
             "side" if camera_low and a<.77 else "three-quarter",blink)

    def rules(self,im,d,a,t,cue,blink):
        notebook(d,520,130,658,431)
        txt(d,582,162,"CHALLENGE NOTES",31,INK,"headline")
        notes=[("01","First eligible encounter"),("02","Faint = retire"),("03","Name every teammate"),
               ("+","No player bag items in battle"),("+","Level cap 15")]
        spacing=(.0,.22,.39,.57,.75)
        for i,(number,phrase) in enumerate(notes):
            y=239+i*53
            if a+.055<spacing[i]:
                continue
            box(d,(583,y-6,632,y+27),("#eca58b" if i>2 else "#a0c3ad"),INK,8)
            txt(d,607,y+10,number,17,INK,"mono","mm")
            txt(d,653,y+11,phrase,27,INK,"text","lm")
        mica(im,317,684,536,"confident" if a<.52 else "talk",
             "excited" if a<.52 else "focus",cue,"three-quarter",blink)
        if a<.32:
            txt(d,55,98,"My First Pokémon",32,PALE,"headline")
            txt(d,55,142,"Emerald Nuzlocke",32,PALE,"headline")

    def starter(self,im,d,a,t,cue,blink):
        accent(d,t,553,130,660,373)
        pose="choose" if a<.55 else ("command" if a<.83 else "think")
        mica(im,335,684,563,pose,"happy" if a<.57 else "embarrassed",cue,"three-quarter",blink)
        x=879+34*sin(t*4)*ease((a-.54)/.22)
        y=392+12*sin(t*4.7)
        if a>.72:
            for i in range(6):
                line(d,[(x-156-i*12,y-73+i*22),(x-100,y-71+i*22)],(205,246,235,156),3)
        plate_shadow(d,x,y+99,105)
        icon(d,x,y,111,"water",int(t*48))
        type_bar(d,783,527,"WATER",WATER)
        txt(d,883,168,"CLIP",77,PALE,"headline","mm",2)
        txt(d,884,236,"Mudkip   •   Starter",26,PALE,"text","mm")
        if a>.58:
            txt(d,881,599,"Field note 01: initiative",24,PALE,"mono","mm",1)
        else:
            txt(d,881,600,"Lv 5",22,PALE,"mono","mm",1)

    def encounter(self,im,d,a,t,cue,blink):
        woods=self.style=="forest"
        accent(d,t,441,152,780,398)
        caption="PETALBURG WOODS" if woods else "ROUTE 101"
        capsule(d,42,92,caption,GRASS)
        entered=ease((a-.05)/.31)
        x=1136-288*entered
        y=448+15*sin(t*3.4)
        if not woods and a>.63:
            x+=290*ease((a-.63)/.14)
        element="grass" if woods else "dark"
        if a>.10:
            plate_shadow(d,x,y+70,55)
            icon(d,x,y,63+int(5*sin(t*3)),element,int(t*69))
            txt(d,x,328,"SHROOMISH" if woods else "POOCHYENA",41,PALE,"headline","mm",2)
        if woods and a>.35:
            show=ease((a-.34)/.14)
            for i in range(3):
                r=(91+43*i)*show
                d.arc((x-r,y-r,x+r,y+r),int(t*180)+i*60,int(t*180)+i*60+175,
                      GRASS if i%2==0 else PALE,3)
            if a>.56:
                notebook(d,689,540,438,101)
                txt(d,906,576,"RECEIPT",35,INK,"headline","mm")
                txt(d,907,615,"First eligible  •  Lv 5",16,INK,"mono","mm")
        if not woods and .37<a<.83:
            notebook(d,721,482,423,157)
            box(d,(778,518,905,573),"#dfc798",INK,11)
            box(d,(942,518,1083,573),HOT if a>.5 else "#dfc798",INK,11)
            txt(d,841,546,"BAG",25,INK,"headline","mm")
            txt(d,1013,546,"RUN",25,INK,"headline","mm")
            dot=897+116*ease((a-.43)/.12)
            star(d,dot,593,11,HOT)
            if a>.62:
                txt(d,826,616,"Area slot used.",18,INK,"mono")
        pose=(("throw" if .25<a<.5 else "choose") if woods else ("walk-left" if a<.30 else
              ("shock" if a<.67 else "facepalm")))
        mica(im,366,681,539 if not woods else 508,pose,
             ("focus" if woods else ("embarrassed" if a>.49 else "excited")),cue,"three-quarter",blink)
        foliage(d,t)

    def roster(self,d,x,y,team,badges=()):
        box(d,(x,y,x+220,y+166),"#252a3c",INK,13)
        txt(d,x+15,y+13,"FIELD TEAM",17,PALE,"mono")
        for i,m in enumerate(team.values()):
            if i>=3:
                break
            top=y+52+i*33
            icon(d,x+28,top+8,12,m["type"][0],12)
            txt(d,x+50,top,m["nickname"].upper(),16,COLOR[m["type"][0]],"mono")
            txt(d,x+205,top+1,str(m["level"]),14,PALE,"mono","ra")
            if m["status"]!="current":
                txt(d,x+197,top+17,m["status"].upper(),11,HOT,"mono","ra")
        txt(d,x+15,y+135,f"BADGES {len(badges)} / 8",14,AMBER,"mono")

    def chart(self,im,d,a,t,cue,blink):
        notebook(d,96,128,856,464)
        pins=[(200,441),(347,390),(499,460),(659,336),(822,247)]
        names=["Littleroot","Route 101","Petalburg Woods","Rustboro","Gym"]
        for i in range(4):
            x,y=pins[i]
            ex,ey=pins[i+1]
            for j in range(9):
                p=j/8
                u=x+(ex-x)*p; v=y+(ey-y)*p+18*sin(p*pi)
                ellipse(d,(u-3,v-3,u+3,v+3),HOT if a>=i/4 else "#a5a091",None)
        for i,(x,y) in enumerate(pins):
            r=23+4*sin(6*t) if i==int(min(a*5,4)) else 18
            ellipse(d,(x-r,y-r,x+r,y+r),AMBER if a>(i-.2)/5 else PALE,INK,4)
            label_y=y+49 if i!=1 and i!=3 else y-40
            txt(d,x,label_y,names[i],18,INK,"text","mm")
        mica(im,1084,695,424,"walk-left" if int(t*6)%2 else "walk-right","focus",cue,"side",blink)
        txt(d,143,158,"HOENN FIELD ROUTE",27,INK,"mono")
        if a>.53:
            self.roster(d,1009,113,self.data["team"],self.data["badges"])
            txt(d,142,526,"CLIP   Lv 14      RECEIPT   Lv 14",20,INK,"mono")
            txt(d,144,556,"WATER GUN         ABSORB",17,INK,"mono")
        if a>.72:
            txt(d,641,164,"FLAWLESS",26,HOT,"headline")
            line(d,[(634,184),(788,169),(792,187),(637,177)],INK,4)

    def reaction(self,im,d,a,t,cue,blink):
        state,active,enemy,fx,stamp=self.arena_state(a)
        if a<.43:
            d.rectangle((0,144,W,535),fill=(57,50,64,102))
            mica(im,423,903,811,"think","worried",cue,"three-quarter",blink)
            gauge(d,791,244,344,state["clip"])
            txt(d,795,378,"A free choice.",30,PALE,"headline")
            txt(d,797,425,"One turn to make it.",23,PALE)
        else:
            accent(d,t,421,123,819,431)
            x1,x2=565,978
            icon(d,x1,367,71,state[active]["types"][0],int(t*42))
            icon(d,x2,365,77,"rock",int(t*21))
            mica(im,286,717,438,"choose","focus",cue,"side",blink)
            gauge(d,388,518,361,state[active])
            gauge(d,813,518,361,enemy)
            if fx and fx["kind"]=="battle-move":
                model_event(d,fx,stamp,(x2,365),(x1,367))
            if a>.51:
                capsule(d,515,143,"SWITCHED IN RECEIPT",GRASS,270)

    def finish(self,im,d,a,t,cue,blink):
        notebook(d,648,133,542,432)
        txt(d,711,187,"POST-GYM NOTES",33,INK,"headline")
        rows=["Read the health bar","Trust Receipt","Move the Run button"]
        for i,label in enumerate(rows):
            if a<.20+i*.17:
                continue
            y=284+i*70
            box(d,(714,y-12,756,y+25),"#dbbb88",INK,5)
            txt(d,782,y+6,label,25,INK,"text","lm")
            if i<2:
                line(d,[(723,y+4),(732,y+15),(748,y-5)],"#397b65",5)
            else:
                line(d,[(721,y+2),(751,y+13),(724,y+15),(750,y+1)],HOT,5)
        txt(d,717,510,"STONE BADGE  /  SIMULATED",18,INK,"mono")
        if a<.41:
            for i in range(9):
                star(d,230+i*38,175+i%3*43+9*sin(t*4+i),8+i%5,AMBER)
        mica(im,331,684,546,"celebrate" if a<.43 else "facepalm","happy" if a<.43 else "embarrassed",
             cue,"three-quarter",blink)
        if a>.96:
            im.paste(Image.blend(im,Image.new("RGB",(W,H),INK),ease((a-.96)/.04)))
