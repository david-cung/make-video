"""Composite Milo's new cel and translate the burned-in source dialogue strip."""
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
import csv
import textwrap

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from anime_voice import HERE, WORK, FPS, FRAMES

W,H=1280,720
S=W/192
CAP_TOP,CAP_BOTTOM=582,634
CAP_MID=607
FONT=Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf")


def guides():
    rows={}
    for line in (HERE/"milo.tsv").read_text().splitlines():
        i,x,y,r,mood=line.split()
        rows[int(i)]=(float(x)*S,float(y)*S,float(r)*S,mood)
    return rows


def cuts():
    with (HERE/"source-cuts.csv").open() as f:
        return [(int(i),round(float(a)*FPS),round(float(b)*FPS)) for i,a,b in csv.reader(f)]


def original_captions():
    rows=defaultdict(list)
    for line in (WORK/"original-caption-boxes.tsv").read_text().splitlines():
        fields=line.split("\t",5)
        if len(fields)!=6:
            continue
        f,x,y,w,h=map(int,fields[:5])
        if 584<=y<=613 and w>=12 and 8<=h<=42 and len(fields[5].strip())>=2:
            rows[f].append((x,y,w,h))
    return rows


@lru_cache(maxsize=1)
def contour_template():
    points=np.array([
        [-.98,.14],[-.81,-.49],[-.52,-.78],[-.10,-.94],[.38,-.91],
        [.73,-.70],[.97,-.37],[1.05,-.07],[.98,.26],[.83,.44],
        [.82,.68],[.56,.91],[.18,.99],[-.26,.94],[-.61,.78],[-.86,.53],
    ],dtype=np.float32)
    # A short Catmull–Rom interpolation keeps the oval's outline smooth at 720p.
    spans=[]
    for j,now in enumerate(points):
        p0,p1,p2,p3=points[(j-1)%len(points)],now,points[(j+1)%len(points)],points[(j+2)%len(points)]
        for t in (0,.25,.5,.75):
            spans.append(.5*(2*p1+(-p0+p2)*t+(2*p0-5*p1+4*p2-p3)*t*t+
                              (-p0+3*p1-3*p2+p3)*t*t*t))
    return np.asarray(spans)


def find_head(crop,anchor, radius, travelling):
    gray=cv2.cvtColor(crop,cv2.COLOR_BGR2GRAY)
    b,g,r=(p.astype(np.int16) for p in cv2.split(crop))
    range_=np.maximum.reduce((r,g,b))-np.minimum.reduce((r,g,b))
    c_x,c_y=anchor
    results=[]
    for threshold in (192,146,107):
        raw=(gray>=threshold)&(range_<=34)
        cs,_=cv2.findContours(np.uint8(raw)*255,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
        for c in cs:
            x,y,w,h=cv2.boundingRect(c)
            if not .65*radius<=w<=2.70*radius or not .65*radius<=h<=2.68*radius:
                continue
            if not .67<=w/h<=1.48 or not .63<=cv2.contourArea(c)/(w*h)<=.902:
                continue
            px,py=x+w/2,y+h/2
            distance=(((px-c_x)**2+(py-c_y)**2)**.5)/radius
            if distance>(1.76 if travelling else 1.35):
                continue
            # The source head is outlined in charcoal. Reject circular lights and reflections.
            matte=np.zeros_like(gray)
            cv2.drawContours(matte,[c],-1,255,-1)
            edge_width=max(5,round(w*.09)|1)
            rim=cv2.dilate(matte,np.ones((edge_width,edge_width),np.uint8))>matte
            if not np.any(rim):
                continue
            contrast=float(np.median(gray[matte>0])-np.percentile(gray[rim],43))
            if contrast<20:
                continue
            size_discrepancy=abs((w+h)/(4*radius)-.83)
            score=distance+.36*size_discrepancy+(.20 if threshold<140 else 0)-min(.24,contrast/490)
            results.append((score,matte,(x,y,w,h)))
        if results:
            return min(results,key=lambda result:result[0])
    return None


def replace_milo(frame, guide, previous, voice_mouth):
    gx,gy,r,mood=guide
    if previous:
        gx=.10*gx+.90*previous[0]
        gy=.10*gy+.90*previous[1]
    x0=max(0,round(gx-2.15*r)); x1=min(W,round(gx+2.15*r))
    y0=max(69,round(gy-1.90*r)); y1=min(651,round(gy+1.90*r))
    if x1<=x0 or y1<=y0:
        return previous,False
    area=frame[y0:y1,x0:x1]
    candidate=find_head(area,(gx-x0,gy-y0),r,bool(previous))
    if candidate is None:
        return previous,False
    _,matte,(x,y,w,h)=candidate
    cx,cy=x+(w-1)/2,y+(h-1)/2
    rx,ry=w*.52,h*.518
    shape=np.rint(contour_template()*[rx,ry]+[cx,cy]).astype(np.int32)
    alpha=np.zeros_like(matte)
    cv2.fillPoly(alpha,[shape],255,lineType=cv2.LINE_AA)
    gray=cv2.cvtColor(area,cv2.COLOR_BGR2GRAY)
    inside=gray[matte>0]
    light=int(np.percentile(inside,81))
    edge=(max(10,round(light*.085)),)*3
    outer=np.zeros_like(matte)
    width=max(2,round(w*.056))
    cv2.polylines(outer,[shape],True,255,width,lineType=cv2.LINE_AA)
    former=cv2.dilate(matte,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(width*2+1,width*2+1)))
    clean=(former>0)&(alpha<72)&(outer<62)
    # Leave the hood attached along the bottom of the source silhouette.
    clean[max(0,y+round(h*.97)):]=False
    clean &= (gray<light-4)|(matte>0)
    output=cv2.inpaint(area,np.uint8(clean)*255,3,cv2.INPAINT_TELEA) if np.count_nonzero(clean)>8 else area.copy()
    fill=(max(0,light-3),light,min(255,light+2))
    for stencil,color in ((alpha,fill),(outer,edge)):
        interior=stencil==255
        output[interior]=color
        boundary=(stencil>0)&~interior
        a=stencil[boundary][:,None].astype(np.float32)/255
        output[boundary]=np.uint8(output[boundary]*(1-a)+np.asarray(color)*a+.5)
    def p(u,v):
        return (round(cx+rx*u),round(cy+ry*v))
    eyes=[p(-.235,-.24),p(.365,-.205)]
    d=max(1,round(w*.029))
    for k,eye in enumerate(eyes):
        if mood=="happy" and not voice_mouth:
            cv2.ellipse(output,eye,(d*2,d),0,189,351,edge,max(1,d//2),lineType=cv2.LINE_AA)
        else:
            cv2.circle(output,eye,d,edge,-1,lineType=cv2.LINE_AA)
        if mood in {"scared","curious","tense","sad"}:
            sign=(1 if k else -1)
            if mood=="tense":
                sign*=-1
            brow_y=eye[1]-d*3
            cv2.line(output,(eye[0]-d*2,brow_y-sign*d),(eye[0]+d*2,brow_y+sign*d),
                     edge,max(1,d//3),lineType=cv2.LINE_AA)
    if mood=="scared" and not voice_mouth:
        cv2.ellipse(output,p(.075,.285),(d,d*2),0,0,360,edge,-1,lineType=cv2.LINE_AA)
    else:
        width1=max(2,w//24)
        v=.24
        rise=.40 if mood in {"plain","happy","curious"} else .26 if mood=="flat" else .12
        curve=np.array([p(-.43+.97*(i/20),v+(rise-v)*np.sin((i/20)*np.pi)-.12*(i/20)) for i in range(21)])
        if voice_mouth:
            lower=np.array([p(-.43+.97*(i/20),v+(rise-v+.14+.135*voice_mouth)*np.sin((i/20)*np.pi)-.12*(i/20))
                            for i in range(20,-1,-1)])
            cv2.fillPoly(output,[np.vstack((curve,lower)).astype(np.int32)],edge,lineType=cv2.LINE_AA)
            if voice_mouth==2:
                cv2.ellipse(output,p(.06,rise+.19),(max(2,w//12),max(1,w//37)),
                            0,0,360,(101,114,176),-1,lineType=cv2.LINE_AA)
        else:
            cv2.polylines(output,[curve.astype(np.int32)],False,edge,width1,lineType=cv2.LINE_AA)
    area[:]=output
    return (x0+cx,y0+cy),True


def erase_english(frame, boxes, original_speaking=False):
    if not boxes and not original_speaking:
        return False
    strip=frame[CAP_TOP:CAP_BOTTOM,160:1120]
    gray=cv2.cvtColor(strip,cv2.COLOR_BGR2GRAY)
    white=cv2.inRange(strip,(204,204,204),(255,255,255))
    dark=np.uint8(gray<=59)*255
    contact=cv2.dilate(dark,np.ones((5,5),np.uint8))
    edges=cv2.bitwise_and(white,contact)
    cn,labels,stats,centers=cv2.connectedComponentsWithStats(edges,connectivity=8)
    paint=np.zeros_like(gray)
    letters=[]
    for i in range(1,cn):
        x,y,w,h,a=stats[i]
        cx,cy=centers[i]
        cy+=CAP_TOP; cx+=160
        if a<4 or not 3<=h<=32 or w>50 or not 590<=cy<=623:
            continue
        near=(any(bx-255 <= cx < bx+bw+255 and by-8<=cy<=by+bh+8 for bx,by,bw,bh in boxes)
              if boxes else 270<=cx<=1010)
        if near:
            letters.append((i,cx,cy))
    if len(letters)<(2 if boxes else 4):
        return False
    for i,_,_ in letters:
        x,y,w,h,a=stats[i]
        paint[y:y+h,x:x+w] |= np.uint8(labels[y:y+h,x:x+w]==i)*255
    paint=cv2.dilate(paint,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(11,11)))
    strip[:]=cv2.inpaint(strip,paint,4,cv2.INPAINT_TELEA)
    return True


@lru_cache(maxsize=160)
def artwork(text, backing):
    lines=textwrap.wrap(text,51,break_long_words=False)
    size=27 if len(lines)<=2 else 24
    if len(lines)>2:
        lines=textwrap.wrap(text,62,break_long_words=False)
    font=ImageFont.truetype(str(FONT),size)
    img=Image.new("RGBA",(1000,64))
    d=ImageDraw.Draw(img)
    if backing:
        width=max(font.getlength(line) for line in lines)
        height=len(lines)*(size+1)+5
        d.rounded_rectangle((500-width/2-9,33-height/2,500+width/2+9,33+height/2),
                            radius=7,fill=(16,17,23,244))
    for i,line in enumerate(lines):
        y=33+(i-(len(lines)-1)/2)*(size+1)
        d.text((500,y),line,font=font,anchor="mm",fill="#fffdfb",stroke_width=3,stroke_fill="#101117")
    data=np.asarray(img)
    alpha=data[...,3]
    xs=np.flatnonzero(np.any(alpha,axis=0))
    if not len(xs):
        return 0,None,None
    a,b=int(xs.min()),int(xs.max())+1
    return a+140,data[:,a:b,:3][...,::-1].copy(),(alpha[:,a:b,None]/255).astype(np.float32)


def put_caption(frame,text,backing=False):
    if not text:
        return
    x,bgr,alpha=artwork(text,backing)
    if bgr is None:
        return
    y=CAP_MID-33
    band=frame[y:y+bgr.shape[0],x:x+bgr.shape[1]]
    band[:]=np.uint8(band*(1-alpha)+bgr*alpha+.5)
