"""Original event-led roster and challenge tracker for real or fictional stories."""
from drawing import INK, CREAM, SCARF, TEAL, PINK, box, ease, txt

KEYS={"title","progress","milestone","rules","roster","inventory","victories","failures","boss","achievement"}


def validate_tracker(tracker):
    unknown=set(tracker)-KEYS
    if unknown:
        raise ValueError(f"Unknown challenge tracker fields: {', '.join(sorted(unknown))}")
    if not str(tracker.get("title","")).strip():
        raise ValueError("Challenge tracker needs a title.")
    for item in [tracker.get("progress"),*[r.get("health") for r in tracker.get("roster",[])]]:
        if item:
            previous,now,maximum=(item[k] for k in ("from","to","max"))
            if not 0<=previous<=maximum or not 0<=now<=maximum or not maximum:
                raise ValueError("Challenge gauge exceeds its declared range.")


def gauge(d,coords,item,t):
    x,y,w,h=coords
    before,after,maximum=(item[k] for k in ("from","to","max"))
    now=before+(after-before)*ease((t-.43)/.28)
    box(d,(x,y,x+w,y+h),"#405566",r=5)
    if now>0:
        box(d,(x,y,x+w*now/maximum,y+h),TEAL if now>maximum*.24 else PINK,r=5)
    return f"{round(now)}/{maximum}"


def draw_tracker(d,tracker,t,x=768,y=89,w=444):
    box(d,(x,y,x+w,y+494),"#24384c",INK,17,4)
    txt(d,x+25,y+25,tracker["title"][:28],28,CREAM)
    y+=69
    if tracker.get("progress"):
        value=gauge(d,(x+25,y,w-146,13),tracker["progress"],t)
        txt(d,x+w-106,y-4,value,17,SCARF,"mono")
    y+=38
    for field in ("boss","milestone","achievement"):
        if tracker.get(field):
            txt(d,x+25,y,str(tracker[field])[:32],19,SCARF)
            y+=28
    for r in tracker.get("roster",[])[:4]:
        label=r["name"]
        if "level" in r:
            label+="  Lv "+str(r["level"])
        dtag=r.get("statusBefore") if t<.58 else r.get("status")
        txt(d,x+25,y,label[:26],17,CREAM)
        if dtag:
            txt(d,x+w-27,y,str(dtag)[:12],14,PINK if dtag=="eliminated" else TEAL,"mono","ra")
        if r.get("health"):
            gauge(d,(x+25,y+24,w-50,8),r["health"],t)
        y+=41
    for row in tracker.get("rules",[])[:2]:
        txt(d,x+25,y,str(row)[:39],16,CREAM)
        y+=24
    if tracker.get("inventory"):
        tags="  ".join(f"{k}×{v}" for k,v in tracker["inventory"].items())
        txt(d,x+25,y,tags[:35],15,CREAM,"mono")
        y+=27
    if "victories" in tracker or "failures" in tracker:
        txt(d,x+25,y,f"W {tracker.get('victories',0)}   L {tracker.get('failures',0)}",17,TEAL,"mono")
