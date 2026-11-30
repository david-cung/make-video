"""Original adventure motif and battle/field foley, using the shared studio master."""
from functools import lru_cache
from math import pi

import numpy as np

from production import timed
from mix import FX, make_mix, note, noise, add, tile, effect
from shared import RATE

MOODS={
"adventure":(104,(57,64,62,60),"felt"),"exploration":(86,(50,57,55,60),"pluck"),
"curiosity":(91,(60,57,65,62),"felt"),"comedy":(115,(55,50,60,53),"pluck"),
"battle":(132,(45,52,43,47),"pluck"),"suspense":(73,(44,51,46,44),"drone"),
"reflection":(68,(52,48,55,50),"felt"),"resolution":(93,(57,60,52,55),"felt"),
"celebration":(121,(60,64,62,55),"pluck"),"failure":(81,(50,43,44,47),"felt"),
}
FOLEY={**FX,"water":"cinematic","leaf":"cinematic","stone":"cinematic","ribbon":"cartoon",
       "wrong":"cartoon","catch":"foley","grass":"ambience","footstep":"foley"}


@lru_cache(maxsize=12)
def melody(name):
    bpm,roots,style=MOODS[name]
    beat=60/bpm
    out=np.zeros((round(beat*32*RATE),2),np.float32)
    for i,root in enumerate(roots):
        t=beat*i*8
        add(out,note(7.91*beat,root-12,"drone"),t,.10,-.19)
        pattern=((0,0),(.75,7),(2.5,3 if name in {"suspense","reflection"} else 4),(3.5,7),
                 (5,12),(6.75,9))
        for j,(offset,pitch) in enumerate(pattern):
            if name in {"reflection","suspense"} and j in (1,3,5):
                continue
            add(out,note(1.32*beat,root+pitch+12,style),t+offset*beat,.067 if j%2==0 else .044,(-1)**j*.31)
        if name in {"battle","celebration","adventure"}:
            for j in (0,2,3.25,5.5,6.6):
                add(out,note(.17,40 if j%2==0 else 47,"pluck"),t+j*beat,.043,.12)
    return out


@lru_cache(maxsize=20)
def sounds(key):
    if key in FX:
        return effect(key)
    secs={"water":.68,"leaf":.51,"stone":.60,"ribbon":.57,"wrong":.29,
          "catch":.44,"grass":.88,"footstep":.25}[key]
    tx=np.arange(round(secs*RATE),dtype=np.float32)/RATE
    ramp=np.minimum(tx/.026,1)*np.exp(-4.6*tx)*np.minimum((secs-tx)/.095,1)
    if key in {"wrong","catch","ribbon"}:
        base={"wrong":255,"catch":510,"ribbon":683}[key]
        phase=2*pi*(base*tx+(-100 if key=="wrong" else 120)*tx**2)
        return (np.sin(phase)+.30*np.sin(1.91*phase))*ramp*.18
    band={"water":(390,3300),"leaf":(940,4300),"stone":(76,1050),
          "grass":(1100,4600),"footstep":(75,600)}[key]
    n=noise(secs,*band,len(key)*268)
    body=np.sin(2*pi*(84*tx-32*tx**2))*np.exp(-14*tx)
    return (n*.68+(body*.47 if key in {"stone","footstep"} else 0))*ramp*.29


@lru_cache(maxsize=2)
def wind(key):
    return noise(15,190 if key else 90,1320 if key else 620,817)


def place(beat,n,offset):
    green=beat["style"] in {"route","forest"}
    return tile(wind(green),n,offset)*(.032 if green else .009)


def mix_pokemon(out):
    plan=timed(out)
    for beat in plan["beats"]:
        if beat["id"]=="switch":
            beat["quietHold"]=True
    make_mix(plan,out,theme_audio=melody,fx_bus=FOLEY,effect_audio=sounds,ambience_audio=place)
    print(f"Original score and mastered buses: {plan['duration']:.3f}s",flush=True)
