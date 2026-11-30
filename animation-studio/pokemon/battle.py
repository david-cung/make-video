"""Replay a limited Gen III singles teaching scenario with computed rolls and HP."""
from copy import deepcopy
from fractions import Fraction
from random import Random

STATS=("hp","attack","defense","speed","special-attack","special-defense")
NATURE_STATS=("attack","defense","speed","special-attack","special-defense")


def stats(species,level,iv,ev=0,nature=0):
    if not 1<=level<=100 or not 0<=iv<=31:
        raise ValueError("Invalid level or IV.")
    evs=ev if isinstance(ev,dict) else {k:ev for k in STATS}
    if sum(evs.values())>510 or any(not 0<=e<=255 for e in evs.values()):
        raise ValueError("Generation III EV allocation exceeds its limits.")
    out={}
    for key,v in species["baseStats"].items():
        x=(2*v+iv+evs.get(key,0)//4)*level//100
        if key=="hp":
            out[key]=x+level+10
        else:
            up=NATURE_STATS[nature//5]
            down=NATURE_STATS[nature%5]
            gain=100 if up==down else (110 if key==up else (90 if key==down else 100))
            out[key]=(x+5)*gain//100
    return out


def effectiveness(registry,element,types):
    result=Fraction(1)
    for t in types:
        result*=Fraction(registry["typeChart"][element].get(t,1))
    return result


def make_mon(registry,key,species,level,iv,*,nickname=None,ev=0,nature=0,item="none",move_ids=()):
    profile=registry["species"][species]
    s=stats(profile,level,iv,ev,nature)
    return {"id":key,"species":species,"name":profile["name"],"nickname":nickname or profile["name"],"level":level,
            "types":profile["types"],"ability":profile["abilities"][0],"stat":s,"hp":s["hp"],"maxHP":s["hp"],
            "speedStage":0,"heldItem":item,"natureIndex":nature,"iv":iv,"ev":ev,"pp":{m:registry["moves"][m]["pp"] for m in move_ids}}


def opponent_party(registry):
    def game_name_value(s):
        return sum(0xBB+ord(x)-ord("A") for x in s)
    seed=0
    party=[]
    for i,p in enumerate(registry["trainers"]["roxanne"]["party"],1):
        nickname=registry["species"][p["species"]]["name"].upper()
        seed+=game_name_value("ROXANNE")+game_name_value(nickname)
        nature=(0x78+(seed<<8))%25
        party.append(make_mon(registry,f"roxanne-{i}",p["species"],p["level"],31*p["ivPreset"]//255,
                              nature=nature,item=p["item"],move_ids=p["moves"]))
    return party


def speed(m):
    stage=m["speedStage"]
    return m["stat"]["speed"]*(max(stage,0)+2)//(max(-stage,0)+2)


class Singles:
    def __init__(self,registry,seed):
        self.db=registry
        self.rng=Random(seed)
        self.event_log=[]
        self.turn=0

    def mark(self,key,kind,**record):
        e={"id":key,"turn":self.turn,"kind":kind,**deepcopy(record)}
        self.event_log.append(e)
        return e

    def strike(self,k,attacker,defender,slug):
        spec=self.db["moves"][slug]
        if not spec["power"] or not attacker["hp"] or not defender["hp"] or attacker["pp"].get(slug,0)<1:
            raise ValueError(f"{k}: unsupported or unusable attack {slug}.")
        if spec["effect"] not in {"hit","absorb","speed-down-hit"}:
            raise ValueError(f"{k}: effect {spec['effect']} is outside this kernel.")
        attacker["pp"][slug]-=1
        before,actor_before=deepcopy(defender),deepcopy(attacker)
        roll=self.rng.randint(1,100)
        if roll>spec["accuracy"]:
            self.mark(k,"battle-move",move=slug,moveName=spec["name"],element=spec["type"],hit=False,
                      accuracyRoll=roll,damage=0,actorBefore=actor_before,actorAfter=attacker,
                      before=before,after=defender,effectiveness=1)
            return
        critical=self.rng.randrange(16)==0
        random_factor=100-self.rng.randrange(16)
        m=effectiveness(self.db,spec["type"],defender["types"])
        atk,defn=("attack","defense") if spec["class"]=="physical" else ("special-attack","special-defense")
        power=spec["power"]
        if attacker["ability"]=="torrent" and spec["type"]=="water" and attacker["hp"]<=attacker["maxHP"]//3:
            power=power*150//100
        damage=((2*attacker["level"]//5+2)*power*attacker["stat"][atk]//defender["stat"][defn]//50)+2
        damage*=2 if critical else 1
        if spec["type"] in attacker["types"]:
            damage=damage*15//10
        for typ in defender["types"]:
            f=Fraction(self.db["typeChart"][spec["type"]].get(typ,1))
            damage=damage*f.numerator//f.denominator
            if f and not damage:
                damage=1
        loss=min(defender["hp"],max(1,damage*random_factor//100) if m else 0)
        defender["hp"]-=loss
        if loss and defender["hp"] and spec["effect"]=="speed-down-hit":
            defender["speedStage"]=max(-6,defender["speedStage"]-1)
        if loss and spec["effect"]=="absorb":
            attacker["hp"]=min(attacker["maxHP"],attacker["hp"]+max(1,loss//2))
        self.mark(k,"battle-move",move=slug,moveName=spec["name"],element=spec["type"],hit=True,damage=loss,
                  effectiveness=float(m),critical=critical,accuracyRoll=roll,randomFactor=random_factor,
                  actorBefore=actor_before,actorAfter=attacker,before=before,after=defender)
        if defender["heldItem"]=="oran-berry" and 0<defender["hp"]<=defender["maxHP"]//2:
            old=deepcopy(defender)
            defender["heldItem"]="none"
            defender["hp"]=min(defender["maxHP"],defender["hp"]+10)
            self.mark("nosepass-berry","item-trigger",item="oran-berry",before=old,after=defender)

    def exchange(self,p,e,player,enemy):
        self.turn+=1
        available=[(p,player,enemy),(e,enemy,player)]
        available.sort(key=lambda t:(self.db["moves"][t[0][1]]["priority"],speed(t[1])),reverse=True)
        for (key,move), attacker, target in available:
            if attacker["hp"] and target["hp"]:
                self.strike(key,attacker,target,move)


def pilot_battle(registry,seed):
    clip=make_mon(registry,"clip","mudkip",14,24,nickname="Clip",ev={"special-attack":44,"hp":12},
                 move_ids=["water-gun"])
    receipt=make_mon(registry,"receipt","shroomish",14,24,nickname="Receipt",ev={"special-attack":52,"hp":12},
                    move_ids=["absorb"])
    opponents=opponent_party(registry)
    run=Singles(registry,seed)
    initial=deepcopy({"clip":clip,"receipt":receipt,"opponents":opponents})
    for i,(key,enemy) in enumerate(zip(("geodude-a","geodude-b","nosepass"),opponents),1):
        run.mark(key+"-enter","entrance",opponent=enemy,player=clip)
        run.exchange((key+("-hit" if i<3 else "-hit-one"),"water-gun"),
                     (key+("-retaliation" if i<3 else "-rock-one"),"rock-tomb"),clip,enemy)
        if i<3 and enemy["hp"]:
            return initial,run.event_log,clip,receipt,enemy
    nose=opponents[-1]
    if not clip["hp"] or not nose["hp"]:
        return initial,run.event_log,clip,receipt,nose
    run.exchange(("nosepass-hit-two","water-gun"),("nosepass-rock-two","rock-tomb"),clip,nose)
    if not clip["hp"] or not nose["hp"]:
        return initial,run.event_log,clip,receipt,nose
    run.turn+=1
    run.mark("switch-receipt","switch",previous=clip,player=receipt,opponent=nose)
    run.strike("rock-on-receipt",nose,receipt,"rock-tomb")
    for i in range(1,9):
        if not nose["hp"] or not receipt["hp"]:
            break
        tag="absorb-one" if i==1 else f"absorb-{i}"
        run.exchange((tag,"absorb"),(f"rock-reply-{i}","rock-tomb"),receipt,nose)
    if not nose["hp"]:
        run.mark("finish","victory",player=receipt,opponent=nose)
    return initial,run.event_log,clip,receipt,nose
