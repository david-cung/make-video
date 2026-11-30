"""Frame-locked layouts, staging and gamebook playback."""
from bisect import bisect_right
from math import cos, pi, sin
from functools import lru_cache
from random import Random
from textwrap import wrap

from PIL import Image, ImageDraw

from art import (COLORS, CORAL, GOLD, HUES, INK, PALE, PAPER, PIN, TEAL, ellipse,
                 bell_on_rail, cupboard, gull, lamp, lighthouse, line, poly, porches,
                 put, receipt, rect, shore, star, text, walk)
from common import FPS, HEIGHT, WIDTH

CREAM = "#fff2d1"
NAVY = "#172e3b"
MID = "#305261"
WHITE = "#fff9e7"

MOVES = {
    "TOW": ("TOW", "Pull the storm lamp"),
    "BRACE": ("BRACE", "Hold against the tide"),
    "LIGHT": ("LIGHT", "Send a signal"),
}

LIGHT_EVENTS={"catch-wind","fog-small","fog-bright","salt-kiln","salt-kite","mirror-aim",
              "final-kite","final-kiln","final-mirror"}
BRACE_EVENTS={"fog-anchor","ferry-first","ferry-second","final-brace"}
TOW_EVENTS={"first-pull","mud-one","mud-two","mud-three","salt-haul","mirror-trace","final-bell"}


def smooth(value):
    t=max(0,min(value,1))
    return t*t*(3-2*t)


def progress_value(a,b,t):
    return round(a+(b-a)*t)


def banner(d,label,detail=None):
    width=33+len(label)*12
    rect(d,(46,39,46+width,79),18,NAVY)
    ellipse(d,(61,53,71,63),GOLD,None)
    text(d,(80,59),label.upper(),18,CREAM,anchor="lm")
    if detail:
        text(d,(56+width,59),detail,17,INK,"mono",anchor="lm")


def watermarks(d,t,stage):
    for i in range(14):
        x=(96*i+31+t*(35+i%5*9))%1430-114
        y=318+(i*37)%158+5*sin(2*t+i)
        line(d,[(x,y),(x+48+(i%6)*9,y-2),(x+62+(i%6)*9,y-5)],(252,239,209,88),2)
    if stage in {"final","ferry"}:
        for i in range(39):
            x=(i*81-t*235)%1360-55
            y=(15+i*74+t*122)%650
            line(d,[(x,y),(x-17,y+21)],(182,216,235,96),2)


def drawn_action(d,frame,stage,event,x,y,light_x,light_y,done):
    progress=smooth((frame-.28)/.48)
    if event in LIGHT_EVENTS:
        for width,color in [(23,(255,221,123,30)),(9,(255,224,140,94)),(3,(255,238,176,218))]:
            reach=(.18+.82*progress)
            line(d,[(x+20,y-92),(x+20+(light_x-x-20)*reach,y-92+(light_y-y+92)*reach)],color,width)
        for i in range(6):
            pos=(done*.32+i/6)%1
            xx=x+(light_x-x)*pos
            yy=y-86+(light_y-y+86)*pos+sin(pos*pi)*-10
            star(d,xx,yy,3+3*sin(done+i),PALE)
    if event in BRACE_EVENTS or event in TOW_EVENTS:
        cx=x+(light_x-x)*.55
        cy=y-31+11*cos(done*4)
        line(d,[(x+5,y-34),(cx,cy),(light_x,light_y+33)],INK,6)
        line(d,[(x+5,y-34),(cx,cy),(light_x,light_y+33)],"#e0b180",3)
    if event in TOW_EVENTS and progress>.1 and stage!="harbor":
        for i in range(15):
            pos=(i/15+done*.25)%1
            a=sin(i*23)*1.5+1
            xx=x+progress*20-pos*93
            yy=y-9-a*40*pos*(1-pos)
            ellipse(d,(xx,yy,xx+6+i%5,yy+2+i%4),"#dddbbd" if stage=="final" else "#e1ba87",None)


class Shot:
    def __init__(self, beat, simulation, index, total):
        self.beat=beat
        self.stage=beat["stage"]
        self.names=beat["subject"].split(",")
        self.mode=beat["view"]
        self.mood=beat["tone"]
        self.key=beat["event"]
        self.simulation=simulation
        self.event=next((e for e in simulation["events"] if e["id"]==self.key),None)
        self.cues=beat["mouth"]
        self.cue_starts=[cue["start"] for cue in self.cues]
        self.index=index
        self.total=total
        self.memory=self.mode=="memory"
        self.after=index>=total-8
        self.words=beat["text"]
        self.cold_open=beat["chapter"]=="The last pull"
        self.action_after=self.words.startswith("This time, I read the full cost")
        self.mem_stage="harbor" if self.key in {"first-pull","join-button"} else self.stage
        self.route=[s["id"] for s in simulation["stations"]]
        self.route_index=self.route.index(self.stage)
        self.background=shore(self.mem_stage if self.memory else self.stage,self.memory,self.after and not self.memory and self.stage=="final")
        self.right=index%3!=1
        self.effect_progress=.61 if self.key not in {"mud-three","final-bell"} else .74

    def mouth(self, t):
        local=t-self.beat["lead"]/FPS
        pos=bisect_right(self.cue_starts,local)-1
        if pos>=0 and local<self.cues[pos]["end"]:
            return self.cues[pos]["value"]
        return "X"

    def image(self, number):
        t=number/FPS
        span=self.beat["frames"]/FPS
        a=number/self.beat["frames"]
        mouth=self.mouth(t)
        blink=t%3.27<.16 and t>.85
        if self.mode=="field":
            return self.field(t,a,blink)
        if self.mode in {"portrait","memory"}:
            return self.portrait(t,a,mouth,blink)
        if self.mode=="group":
            return self.group(t,a,blink)
        if self.mode=="map":
            return self.map(t,a,blink)
        if self.mode in {"log","board"}:
            return self.log(t,a,mouth,blink)
        if self.mode=="chapter":
            return self.opening(t,a,mouth,blink)
        return self.credits(t/span,t)

    def field(self,t,a,blink):
        image=self.background.copy()
        d=ImageDraw.Draw(image,"RGBA")
        watermarks(d,t,self.stage)
        focus=(.37<a<.68 and self.mood in {"bright","comic","urgent"} and self.key not in {"mud-three","final-bell"})
        name=self.names[0]
        x=423 + smooth((a-.08)/.75)*132
        y=640 if self.stage!="ferry" else 606
        if self.stage=="final" and not self.after:
            x+=86*smooth((a-.43)/.32)
            y-=75*smooth((a-.44)/.3)
        if self.key=="mud-three":
            x+=47*smooth((a-.64)/.13)
        if name=="Invoice":
            y-=115+21*cos(t*2)
        if name=="Quilt" and self.stage=="ferry":
            y+=12*cos(t*2.2)
            poly(d,[(192,y-14),(680,y-25),(628,y+19),(263,y+23)],"#c38e73",width=5)
            for i in range(8):
                line(d,[(240+i*45,y-13),(269+i*45,y+11)],"#7c6663",2)
        if self.key.startswith("join-"):
            x+=140*(1-smooth((a-.1)/.44))
        lx=777+smooth((a-.27)/.57)*(56 if self.key in TOW_EVENTS else 17)
        ly=y-104
        if name=="Invoice":
            ly=y+56
        if self.action_after and a>.78:
            lighthouse(d,1014,392,271,True)
        if self.stage=="mirror" and name=="Prism":
            poly(d,[(670,606),(744,484),(812,491),(880,610)],"#a0bacb",INK,3)
            star(d,765,500,31,PALE)
        if self.stage=="fog":
            rect(d,(719,411,830,537),6,"#bba486",INK,5)
            rect(d,(733,426,815,475),3,"#eddb99",INK,4)
        if self.stage=="wind":
            porches(d,t,a)
            for i in range(9):
                yy=180+i*27
                xx=(i*193+t*145)%1350-60
                line(d,[(xx,yy),(xx+126,yy-9)],(250,251,211,155),2)
        ellipse(d,(x-95,y-26,x+101,y+8),(25,47,59,54),None)
        if name not in {"Mara","Invoice"}:
            ellipse(d,(lx-68,ly+30,lx+68,ly+57),(25,47,59,43),None)
        lamp(d,lx,ly,.92,not (self.key=="final-bell" and self.cold_open))
        if not self.after and not self.words.startswith("Button stood"):
            drawn_action(d,a,self.stage,self.key,x,y,lx,ly,t)
        if self.stage=="salt" and name=="Kettle":
            for i in range(8):
                age=(i/8+t*.28)%1
                xx=x+65+age*85+12*sin(t*2+i)
                yy=y-271-age*63
                rr=12+age*20
                ellipse(d,(xx-rr,yy-rr,xx+rr,yy+rr),(255,242,218,round(96*(1-age))),None)
        if self.after and self.key=="final-bell":
            bell_on_rail(d,980,572,a>.55)
            for i in range(12):
                star(d,lx-52+(i*81+t*17)%260,ly-98+(i*37)%113,4+(i%3)*4,PALE)
        mood="quiet" if self.mood=="quiet" else ("urgent" if self.key in {"final-bell","mud-three"} else "calm")
        if name=="Mara":
            walk(image,x,y+28,347,mood,blink,t,True)
        else:
            walk(image,238+8*sin(t*1.6),y+27,318,mood,blink,t,True)
            shift=sin(t*(3.9 if self.mood=="urgent" else 2.5))*(11 if name=="Invoice" else 5)
            quiet=self.mood=="quiet" or (self.key in {"mud-three","final-bell"} and a>.85 and not self.cold_open)
            if not (self.after and self.key=="final-bell"):
                put(image,name,x,y+shift,390 if name=="Quilt" else 344,"quiet" if quiet else self.mood,"X",blink)
        if focus:
            # Cut in on the work, then return to the establishing angle.
            area=(max(0,round(x-357)),145,min(WIDTH,round(x+609)),687)
            image=image.crop(area).resize((WIDTH,HEIGHT),Image.Resampling.BILINEAR)
            d=ImageDraw.Draw(image,"RGBA")
        if a<.24:
            label="OUTER LIGHT" if self.cold_open else self.simulation["stations"][self.route_index]["name"]
            banner(d,label)
        return image

    def portrait(self,t,a,mouth,blink):
        image=self.background.copy()
        d=ImageDraw.Draw(image,"RGBA")
        name=self.names[0]
        right=self.right
        if self.memory:
            d.rectangle((24,24,1256,696),outline=(255,237,196,183),width=3)
            banner(d,"Earlier")
            if self.words.startswith("The cupboard door"):
                cupboard(d,t,a)
                put(image,name,834-111*smooth(a/.64),654+7*sin(t*4),499,self.mood,"X",blink)
                return image
        else:
            tone=HUES[name]
            center=835 if right else 454
            ellipse(d,(center-314,10,center+333,657),tone,None)
            for radius in range(63,321,47):
                d.arc((center-radius,341-radius,center+radius,341+radius),196,331,(255,246,207,153),2)
            for i in range(6):
                xx=(1080 if right else 210)+sin(i*12)*128
                yy=152+i*60
                star(d,xx,yy,8+(i%3)*5,PALE)
        if len(self.names)>1:
            for j,member in enumerate(self.names):
                put(image,member,452+j*392,646+6*sin(t*2+j),473,
                    self.mood,"X",blink)
        else:
            size=614 if self.memory else (781 if name=="Mara" else 697)
            y=(717 if name=="Mara" else 714)+7*sin(t*2)
            x=(829 if right else 431)+10*sin(t*1.3)
            if .57<a<.83 and not self.memory and self.mood!="quiet":
                size+=102
                y+=36
            put(image,name,x,y,size,self.mood,mouth,blink)
            if name!="Mara":
                small_x=220 if right else 1065
                put(image,"Mara",small_x,691+4*sin(t*1.5),273,self.mood,mouth,blink)
                if not self.memory and a<.35:
                    tx=72 if right else 1015
                    text(d,(tx,186),name.upper(),37,NAVY,"title")
                    text(d,(tx,236),self.simulation["roster"][name]["species"],22,NAVY,"serif")
                if self.words.startswith("The keeper said") and .44<a<.83:
                    receipt(d,125 if right else 957,285+5*sin(t*2))
            elif self.mood=="comic" and .6<a<.84:
                mark_x=x+218
                text(d,(mark_x,138+6*sin(t*3)),"…",86,PALE,"title",anchor="mm",stroke=3)
        return image

    def group(self,t,a,blink):
        image=self.background.copy()
        d=ImageDraw.Draw(image,"RGBA")
        watermarks(d,t,self.stage)
        guests=["Mara",*self.names]
        spread=188 if len(guests)<6 else 159
        start=640-(len(guests)-1)*spread/2
        px=1061 if len(guests)<5 else 1158
        lamp(d,px,525,.77)
        if self.stage=="final" and not self.after:
            for i in range(8):
                xx=580+sin(t+i*2)*25
                yy=535-(10+4*i+t*18)%75
                star(d,xx,yy,3,GOLD)
        for i,name in enumerate(guests):
            x=start+i*spread+17*sin(t*1.1+i)
            y=609+5*cos(t*2+i)+(i%2)*19
            if name=="Invoice":
                y-=98
            if name=="Quilt":
                y+=28
            size=348 if name=="Mara" else 286
            if a<.16:
                y+=12*(1-smooth(a/.16))
            ellipse(d,(x-77,y-17,x+77,y+13),(43,51,53,62),None)
            if name=="Mara":
                walk(image,x,y+28,373,self.mood,blink,t,True)
            else:
                put(image,name,x,y,size,self.mood,"X",blink and i%3==0)
        if self.key=="camp":
            banner(d,"Camp","OUTER ISLAND")
        return image

    def map(self,t,a,blink):
        image=chart().copy()
        d=ImageDraw.Draw(image,"RGBA")
        reached=7 if self.after else self.route_index
        if self.words.startswith("A tow move"):
            reached=-1
        if self.key=="camp" or self.words.startswith("Behind us"):
            reached=6
        for i,(x,y) in enumerate(PIN):
            if i<7:
                x2,y2=PIN[i+1]
                for j in range(1,9):
                    p=(j+.33)/10
                    u=x+(x2-x)*p
                    v=y+(y2-y)*p+36*sin(p*pi)
                    ellipse(d,(u-3,v-3,u+3,v+3),"#e9cc85" if i>=reached else "#25685d",None)
            hue=GOLD if i==reached else ("#53bca4" if i<reached else CREAM)
            if i==reached:
                radius=24+4*sin(t*4)
                ellipse(d,(x-radius,y-radius,x+radius,y+radius),(239,179,77,131),None)
            ellipse(d,(x-13,y-13,x+13,y+13),hue,NAVY,3)
            text(d,(x,y+1),str(i+1),13,NAVY,anchor="mm")
            name=self.simulation["stations"][i]["name"]
            text(d,(x,y+31 if i%2==0 or i==7 else y-28),name,19,INK,anchor="mm",stroke=0)
        x,y=PIN[max(0,reached)]
        put(image,self.names[0],x-33,y-21+3*sin(t*2),128,self.mood,"X",blink)
        footer=f"{reached+1} / 8 CROSSINGS CLEARED"
        if reached>=0:
            rect(d,(44,611,414,668),12,NAVY)
            text(d,(64,640),footer,20,PALE,"mono",anchor="lm")
        return image

    def log(self,t,a,mouth,blink):
        image=console().copy()
        d=ImageDraw.Draw(image,"RGBA")
        name=self.names[0]
        event=self.event
        is_rules=not event and self.stage=="harbor"
        is_overview=bool(event and self.mode=="board")
        px=87
        segment=f"{self.route_index+1:02d}  /  CROSSING RECORD"
        text(d,(px,130),segment if not is_rules else "00  /  RELAY RULES",18,TEAL,"mono")
        label=event["label"] if event else ("Rulebook" if is_rules else self.beat["chapter"])
        text(d,(px,159),label,43,CREAM,"title")
        if is_rules:
            for index,(action,description) in enumerate(MOVES.values()):
                y=243+index*69
                color=(GOLD,TEAL,CORAL)[index]
                rect(d,(86,y,264,y+51),5,color)
                text(d,(175,y+25),action,20,NAVY,"mono",anchor="mm")
                text(d,(290,y+26),description,24,PALE,"body",anchor="lm")
            reveal=min(4,max(1,round(a*4.8)))
            for i,rule in enumerate(self.simulation["rules"][:reveal]):
                text(d,(93,476+i*33),f"{i+1:02d}  {rule}",20,CREAM,"body")
        elif event:
            # In the cold open, keep the choice on screen and save its outcome for the finale.
            held=self.cold_open or is_overview
            update=0 if held else smooth((a-self.effect_progress)/.12)
            hypothetical=is_overview and name in self.simulation["roster"] and name!=event.get("name")
            event_name=name if hypothetical else event.get("name",name)
            roster=event["roster"]
            before=event.get("before",roster)
            current=progress_value(before.get(event_name,0),roster.get(event_name,0),update)
            if hypothetical and self.key=="mud-two":
                current=roster[event_name]
            prior=max(0,event["progress"]-event.get("power",0))
            if self.key in {"mud-three","fog-anchor","final-bell"}:
                prior=next((prev["progress"] for prev in reversed(self.simulation["events"])
                            if prev["stage"]==event["stage"] and prev["action"] not in {"RECRUIT","REST"}
                            and self.simulation["events"].index(prev)<self.simulation["events"].index(event)),0)
            value=(event["progress"] if hypothetical and self.key=="mud-two"
                   else progress_value(prior,event["progress"],update))
            stats=self.simulation["roster"].get(event_name)
            if stats:
                name=event_name
                text(d,(px,229),name.upper(),31,HUES[name],"title")
                text(d,(px+2,276),stats["species"],21,CREAM,"serif")
                total=stats["stamina"]
                text(d,(px,354),"STAMINA",17,PALE,"mono")
                for j in range(total):
                    x=px+113+j*29
                    rect(d,(x,344,x+21,363),3,TEAL if j<current else "#3b555c")
                text(d,(px+122+total*29,354),f"{current:02d}/{total:02d}",19,CREAM,"mono",anchor="lm")
            text(d,(px,408),"WORK",17,PALE,"mono")
            goal=event["target"]
            for j in range(goal):
                x=px+83+j*23
                rect(d,(x,400,x+17,417),2,GOLD if j<value else "#3b555c")
            text(d,(px+92+goal*23,408),f"{value:02d}/{goal:02d}",19,CREAM,"mono",anchor="lm")
            cost=event.get("cost")
            if hypothetical:
                rect(d,(px,461,px+244,504),5,TEAL)
                text(d,(px+15,482),"ALTERNATE MOVE",20,NAVY,"mono",anchor="lm")
            elif cost:
                width=216 if event["action"]!="BRACE" else 238
                rect(d,(px,461,px+width,504),5,TEAL if cost<current else CORAL)
                text(d,(px+width/2,482),f"{event['action']}   −{cost} STM",20,NAVY,"mono",anchor="mm")
                text(d,(px+width+21,483),f"+{event['power']} WORK",18,PALE,"mono",anchor="lm")
            elif stats:
                rect(d,(px,461,px+294,504),5,TEAL)
                text(d,(px+14,483),"FIRST VOLUNTEER",19,NAVY,"mono",anchor="lm")
            if event.get("cleared") and update>=.97:
                text(d,(px,551),"✓  CROSSING CLEARED",21,GOLD,"label")
            else:
                note=event.get("note") or self.beat["chapter"]
                if hypothetical:
                    note="Switch to this companion before pulling."
                text(d,(px,552),wrap(note,52)[0],20,CREAM,"body")
            if event.get("retired") and update>=.97:
                text(d,(px,584),f"×  {event_name.upper()} RETIRED",20,CORAL,"label")
            elif is_overview and stats:
                stats_row="   ".join(f"{s.upper()} {stats[s]}" for s in ("tow","brace","light"))
                text(d,(px,586),stats_row,17,TEAL,"mono")
        inset=console_inset(self.stage,self.after)
        image.paste(inset,(797,159))
        d.rectangle((796,158,1167,447),outline="#54767a",width=2)
        put(image,name,976+9*sin(t*2),425+6*round(sin(t*3.6)),249,self.mood,mouth,blink,True)
        rect(d,(797,470,1166,589),8,"#294550")
        text(d,(818,489),"MARA  //  FIELD REPORT",15,TEAL,"mono")
        put(image,"Mara",1071+4*sin(t*2),588,135,self.mood,mouth,blink,True)
        if not self.cold_open:
            text(d,(817,550),f"STOP {self.route_index+1:02d}/08",17,CREAM,"mono")
        else:
            text(d,(817,550),"AWAITING MOVE",17,CREAM,"mono")
        return image

    def opening(self,t,a,mouth,blink):
        image=shore("harbor").copy()
        d=ImageDraw.Draw(image,"RGBA")
        watermarks(d,t,"harbor")
        for i in range(4):
            gull(d,195+i*105+t*26,245+i%3*31+8*sin(t*3+i),.7,INK)
        if t<4.6:
            d.rectangle((0,0,1280,720),fill=(22,45,58,93))
            text(d,(83,104),"A ONE-LIFE FIELD JOURNAL",23,CREAM,"mono")
            text(d,(78,151),"THE LAST",91,PALE,"title",stroke=2)
            text(d,(78,247),"LIGHT RELAY",88,PALE,"title",stroke=3)
            line(d,[(82,412),(485,412)],GOLD,5)
        put(image,"Mara",1011+11*sin(t*1.2),676,503,"warm",mouth,blink)
        lamp(d,718,543,1.1)
        put(image,"Button",582,631+6*sin(t*2),279,"warm","X",blink)
        return image

    def credits(self,a,t):
        image=shore("harbor",False,True).copy()
        d=ImageDraw.Draw(image,"RGBA")
        watermarks(d,t,"harbor")
        if a>.59:
            rect(d,(169,56,1111,387),22,(19,47,54,223))
            text(d,(640,122),"THE LAST LIGHT RELAY",42,CREAM,"title",anchor="mm")
            text(d,(640,186),"Original story, gamebook, illustrations and score",24,CREAM,"body",anchor="mm")
            text(d,(640,233),"Narrated with Kokoro • American English",19,TEAL,"mono",anchor="mm")
            text(d,(640,310),"Every crossing counts.",21,GOLD,"serif",anchor="mm")
            if .66<a<.91:
                receipt(d,1015,320+4*sin(t*2),a)
        else:
            text(d,(640,134),"THE CREW",53,INK,"title",anchor="mm")
            text(d,(640,200),"8 crossings cleared  /  2 oars on the wall",22,INK,"mono",anchor="mm")
        for index,name in enumerate(self.names):
            x=161+index*191
            y=600+9*sin(t*2+index)+(index%2)*15
            if name=="Invoice":
                y-=53
            put(image,name,x,y,224,"warm","X",False)
            text(d,(x,630),name,22,INK,anchor="mm")
        if a>.91:
            image=Image.blend(image,Image.new("RGB",(WIDTH,HEIGHT),NAVY),smooth((a-.91)/.09))
        return image


@lru_cache(maxsize=12)
def console_inset(stage,after):
    return shore(stage,False,after).resize((92,71),Image.Resampling.BILINEAR).resize(
        (368,287),Image.Resampling.NEAREST)


@lru_cache(maxsize=1)
def chart():
    image=Image.new("RGB",(WIDTH,HEIGHT),"#93b8ac")
    d=ImageDraw.Draw(image,"RGBA")
    for k in range(25,1278,65):
        line(d,[(k,0),(k,720)],(255,244,203,68),1)
    for k in range(16,700,45):
        line(d,[(0,k),(1280,k)],(255,244,203,68),1)
    for i,(x,y) in enumerate(PIN):
        rng=Random(127+i)
        land=[(x-91,y+18),(x-80,y-15),(x-50,y-40),(x-16,y-47),(x+11,y-36),
              (x+34,y-44),(x+83,y-23),(x+69,y+5),(x+80,y+24),(x+34,y+44),
              (x-4,y+49),(x-39,y+38),(x-73,y+49)]
        for radius,color in [(17,"#acc8b1"),(7,"#d8cc9b")]:
            poly(d,[(x+(xx-x)*(1+radius/72),y+(yy-y)*(1+radius/48)) for xx,yy in land],color,None)
        poly(d,land,"#efd4a0","#558f7c",2)
        for j in range(10):
            xx=x+rng.randint(-55,51)
            yy=y+rng.randint(7,32)
            line(d,[(xx,yy),(xx+4,yy-3)],"#a99474",1)
    for x,y in [(85,419),(1158,176),(1076,514),(653,527),(437,266),(208,280),(691,228)]:
        gull(d,x,y,.81,"#578c85")
    rect(d,(30,28,1251,688),13,None,"#4d837d",2)
    text(d,(65,74),"THE LOWTIDE ISLANDS",41,NAVY,"title")
    text(d,(67,137),"STORM LAMP ROUTE   /   FIELD CHART 01",17,NAVY,"mono")
    star(d,1148,565,48,NAVY)
    ellipse(d,(1113,530,1183,600),None,NAVY,2)
    text(d,(1148,507),"N",15,NAVY,"mono",anchor="mm")
    return image


@lru_cache(maxsize=1)
def console():
    image=Image.new("RGB",(WIDTH,HEIGHT),"#142b38")
    d=ImageDraw.Draw(image)
    d.rectangle((0,0,1280,96),fill="#28434d")
    text(d,(54,48),"LOWTIDE  /  GAMEBOOK LOG",23,CREAM,"mono",anchor="lm")
    text(d,(1223,49),"RUN 01    •    ONE LIFE",18,TEAL,"mono",anchor="rm")
    rect(d,(52,107,760,619),14,"#213b49","#567777",2)
    rect(d,(779,107,1184,619),14,"#1b333f","#567777",2)
    text(d,(797,130),"ILLUSTRATED TURN PLAYBACK",13,TEAL,"mono")
    for i in range(57,1221,34):
        y=666+int(2*sin(i))
        line(d,[(i,y),(i+20,y)],"#43656d",2)
    return image
