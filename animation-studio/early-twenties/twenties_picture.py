"""Retarget only the main actor on the flattened source frames."""
from collections import defaultdict
from pathlib import Path
import csv

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
W, H, FPS = 1280, 720, 24
GUIDE_SCALE = W / 192


def guides():
    rows = defaultdict(list)
    for line in (HERE / "face-guides.tsv").read_text().splitlines():
        index, x, y, radius, mode = line.split()
        rows[int(index)].append((float(x)*GUIDE_SCALE, float(y)*GUIDE_SCALE,
                                float(radius)*GUIDE_SCALE, mode))
    return rows


def cuts():
    with (HERE / "source-cuts.csv").open() as stream:
        return [(int(i), round(float(a)*FPS), round(float(b)*FPS)) for i,a,b in csv.reader(stream)]


def chroma(crop, mode):
    b, g, r = (a.astype(np.int16) for a in cv2.split(crop))
    span = np.maximum.reduce((b,g,r))-np.minimum.reduce((b,g,r))
    pale = (r>=206) & (g>=208) & (b>=214) & (span<=31)
    ice = (r>=107) & (g>=146) & (b>=188) & (b-r>=20) & (g-r>=3) & (b-g>=7) & (b-r<=94)
    if mode=="dim":
        pale |= (r>=110)&(g>=120)&(b>=132)&(span<=43)&(b>=r+2)
        ice |= (r>=79)&(g>=94)&(b>=133)&(b-r>=21)&(b-g>=12)&(b-r<=95)
    return np.uint8(pale|ice)*255, pale, ice


def choose(mask, cx, cy, radius, previous, mode):
    h,w=mask.shape
    kernel=cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(5,5))
    joined=cv2.morphologyEx(mask,cv2.MORPH_CLOSE,kernel)
    contours,_=cv2.findContours(joined,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
    best=None
    for cont in contours:
        x,y,bw,bh=cv2.boundingRect(cont)
        area=cv2.contourArea(cont)
        if area<max(195,radius*radius*.060) or not .47 < bw/max(bh,1) < 2.95:
            continue
        if bw>radius*2.45 or bh>radius*2.11:
            continue
        fill=area/(bw*bh)
        if fill<.48 or fill>.914 and bw>70 and bh>50:
            continue
        xc,yc=x+bw/2,y+bh/2
        distance=((xc-cx)**2+1.22*(yc-cy)**2)**.5/radius
        guide_inside=cv2.pointPolygonTest(cont,(cx,cy),False)>=0
        if distance>(.53 if mode=="face" else .66) or distance>.33 and not guide_inside:
            continue
        closeness=0
        if previous:
            px,py=previous
            closeness=((xc-px)**2+(yc-py)**2)**.5/radius
        rim=sum((x<=1,y<=1,x+bw>=w-1,y+bh>=h-1))
        size_penalty=max(0,.42-bw/radius)+max(0,.35-bh/radius)
        score=distance+.23*closeness+.20*rim+.7*size_penalty-(.50 if guide_inside else 0)
        if best is None or score<best[0]:
            best=(score,cont,(x,y,bw,bh))
    return best


def facial_codes(crop, face):
    b,g,r=(p.astype(np.int16) for p in cv2.split(crop))
    warm=(r>g+45)&(r>b+43)&(r>111)&(face>0)
    ys,xs=np.nonzero(warm)
    if len(xs)<10:
        return None
    return float(np.median(xs)),float(np.median(ys)),float(len(xs))


def curve(points, t):
    p0,p1,p2,p3=(np.float32(p) for p in points)
    k=1-t
    return tuple(np.rint(k**3*p0+3*k*k*t*p1+3*k*t*t*p2+t**3*p3).astype(int))


def dot_shape(crop, region, box, mouth, warm, expression):
    x,y,w,h=box
    if w<25 or h<18:
        return crop
    out=crop.copy()
    body=region.copy()
    lens=out[body>0]
    if not len(lens):
        return crop
    # Retain original illumination. Remove old facial marks only within the face.
    light=lens[np.min(lens,axis=1)>175]
    if len(light)<len(lens)*.38:
        return crop
    level=int(np.percentile(np.mean(light,axis=1),84))
    dot=max(1,round(w*.025))
    color=(max(7,level//20),)*3
    facefill=(min(255,level+3),min(255,level+5),min(255,level+6))
    out[body>0]=facefill
    cy=y+h*.42
    dx=0
    if warm:
        dx=max(-w*.11,min(w*.11,(warm[0]-(x+w*.5))*.40))
    for k,pos in enumerate((.34,.69)):
        point=(int(x+w*pos+dx),int(cy))
        if body[point[1],point[0]]:
            if expression=="closed":
                cv2.ellipse(out,point,(dot*2,dot),0,3,175,color,max(1,dot//2),lineType=cv2.LINE_AA)
            else:
                cv2.circle(out,point,dot,color,-1,lineType=cv2.LINE_AA)
            if expression in {"tense","upset"}:
                direction=-1 if k else 1
                if expression=="upset":
                    direction*=-1
                cv2.line(out,(point[0]-dot*2,point[1]-dot*3-direction*dot),
                         (point[0]+dot*2,point[1]-dot*3+direction*dot),color,
                         max(1,dot//2),lineType=cv2.LINE_AA)
    a=(x+w*.29+dx,y+h*.59)
    z=(x+w*.74+dx,y+h*.57)
    swell=h*(.16 if mouth else .12)
    if expression in {"tense","upset"}:
        swell*=(-.47 if not mouth else -.16)
    cubic=[a,(a[0]+w*.13,a[1]+swell),(z[0]-w*.09,z[1]+swell),z]
    pts=np.array([curve(cubic,float(t)) for t in np.linspace(0,1,16)],dtype=np.int32)
    width=max(2,round(w*.027))
    if mouth:
        extra=h*(.10 if mouth==2 else .05)
        bottom=[z,(z[0]-w*.11,z[1]+swell+extra),(a[0]+w*.11,a[1]+swell+extra),a]
        path=np.vstack([pts,np.array([curve(bottom,float(t)) for t in np.linspace(0,1,16)])])
        cv2.fillPoly(out,[path.astype(np.int32)],color,lineType=cv2.LINE_AA)
        if mouth==2:
            center=tuple(pts[len(pts)//2]+(0,max(1,round(h*.02))))
            cv2.ellipse(out,center,(max(1,round(w*.095)),max(1,round(h*.024))),0,0,360,
                        (104,110,182),-1,lineType=cv2.LINE_AA)
    else:
        cv2.polylines(out,[pts],False,color,width,lineType=cv2.LINE_AA)
    return np.where(body[...,None]>0,out,crop)


def edit(frame, hint, mouth, previous, expression="smile"):
    source_x,source_y,radius,mode=hint
    if mode in {"tense","closed","upset"}:
        expression,mode=mode,"face"
    look_x,look_y=source_x,source_y
    if previous:
        px,py=previous
        look_x=.52*source_x+.48*px
        look_y=.54*source_y+.46*py
    x0,x1=max(0,int(look_x-1.21*radius)),min(W,int(look_x+1.21*radius+1))
    y0,y1=max(0,int(look_y-1.04*radius)),min(H,int(look_y+1.04*radius+1))
    crop=frame[y0:y1,x0:x1]
    mask,pale,ice=chroma(crop,mode)
    track=(previous[0]-x0,previous[1]-y0) if previous else None
    candidate=choose(mask,look_x-x0,look_y-y0,radius,track,mode)
    if candidate is None:
        return previous,preserve_pose(crop,look_x-x0,look_y-y0,radius,mode)
    _,cont,box=candidate
    x,y,w,h=box
    comp=np.zeros(mask.shape,np.uint8)
    cv2.drawContours(comp,[cont],-1,255,-1)
    hull=comp>0
    if np.count_nonzero(pale&hull)<max(30,np.count_nonzero(hull)*(.04 if mode=="dim" else .13)) and mode not in {"dim","side"}:
        return previous,preserve_pose(crop,look_x-x0,look_y-y0,radius,mode)
    # Respect the original edge and occluders. Recolour only the source cel's pale paint.
    tinted=(ice|pale)&hull
    if not np.any(tinted):
        return previous,False
    b,g,r=cv2.split(crop)
    val=(.26*r.astype(np.float32)+.48*g+.26*b)
    neutral=np.minimum(255,val + (12 if mode!="dim" else 4)).astype(np.uint8)
    recolor=crop.copy()
    for i,offset in enumerate((0,1,2)):
        recolor[...,i][tinted]=np.minimum(255,neutral[tinted].astype(np.int16)+offset)
    if mode=="face" and .72 < w/max(h,1) < 2.02:
        warm=facial_codes(crop,comp)
        safe=cv2.erode(comp,np.ones((max(3,round(w*.014)),)*2,np.uint8))
        aligned=abs(x+w/2-(look_x-x0))<=w*.29 and abs(y+h/2-(look_y-y0))<=h*.29
        if aligned and cv2.pointPolygonTest(cont,(look_x-x0,look_y-y0),False)>=0 and w>=radius*.63 and h>=radius*.60:
            recolor=dot_shape(recolor,safe,box,mouth,warm,expression)
    crop[:]=recolor
    return (x0+x+w/2,y0+y+h/2),True


def preserve_pose(crop,x,y,radius,mode):
    if mode=="dim":
        return False
    # This paint swatch is shared by the lead's shaded skin in the source cels.
    swatch=cv2.inRange(crop,(244,204,174),(255,220,195))
    yy,xx=np.ogrid[:crop.shape[0],:crop.shape[1]]
    oval=((xx-x)/(radius*.87))**2+((yy-y)/(radius*.94))**2<=1
    chosen=(swatch>0)&oval
    if np.count_nonzero(chosen)<max(25,int(radius*radius*.007)):
        return False
    colors=crop[chosen].astype(np.int16)
    l=np.minimum(241,(colors[:,0]+2*colors[:,1]+colors[:,2])//4+13)
    crop[chosen]=np.array((l,l+1,l+2)).T.astype(np.uint8)
    return True
