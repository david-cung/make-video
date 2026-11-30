"""Validate versioned challenge events and keep fainted teammates retired."""
from copy import deepcopy

DEFAULT={"levelCap":None,"noBagItems":False,"setMode":False,"dupes":False,"shiny":False,
         "monotype":None,"hardcore":False,"randomizer":False,"randomizerAreas":{}}
STARTERS={"treecko","torchic","mudkip"}


def ruleset(config):
    if config.keys()-DEFAULT.keys():
        raise ValueError(f"Unknown Nuzlocke rules {config.keys()-DEFAULT.keys()}")
    result={**DEFAULT,**config}
    if result["hardcore"]:
        result.update(noBagItems=True,setMode=True)
        if not result["levelCap"]:
            raise ValueError("Hardcore rules need a current level cap.")
    if result["levelCap"] is not None and (type(result["levelCap"]) is not int or not 1<=result["levelCap"]<=100):
        raise ValueError("Level cap must be an integer from 1 to 100.")
    if result["randomizer"] and not result["randomizerAreas"]:
        raise ValueError("Supply game/seed-specific randomizer location overrides.")
    return result


class Challenge:
    def __init__(self,registry,config):
        self.data=registry
        self.rules=ruleset(config)
        self.initial=deepcopy(self.rules)
        self.ledger=[]
        self.team={}
        self.used_areas=set()
        self.pending=None
        self.version=1
        self.badges=[]
        self.active=None
        self.has_balls=False

    def check(self,condition,why):
        if not condition:
            raise ValueError(why)

    def member(self,tag,require_alive=True):
        self.check(tag in self.team and (not require_alive or self.team[tag]["status"]!="fainted"),
                   f"Unknown or permanently retired teammate {tag}.")
        return self.team[tag]

    def legal_level(self,level):
        self.check(type(level) is int and 1<=level<=100,"Battle level must be an integer from 1 to 100.")
        if self.rules["levelCap"]:
            self.check(level<=self.rules["levelCap"],"Player level crossed the active cap.")

    def add(self,event):
        tag,slug=event["member"],event["species"]
        self.check(tag not in self.team and isinstance(event.get("nickname"),str) and event["nickname"].strip(),
                   "Team IDs must be unique and every survivor needs a nickname.")
        self.legal_level(event["level"])
        row=self.data["species"][slug]
        restricted=self.rules["monotype"]
        self.check(not restricted or restricted in row["types"],"Species violates the monotype rule.")
        self.team[tag]={"id":tag,"nickname":event["nickname"],"species":slug,"type":row["types"],"level":event["level"],
                        "status":"current" if len([m for m in self.team.values() if m["status"]=="current"])<6 else "reserve",
                        "history":[event["id"]]}

    def event(self,event):
        e=deepcopy(event)
        tag=e["id"]
        if self.ledger and any(r["id"]==tag for r in self.ledger):
            raise ValueError(f"Duplicate evidence ID {tag}")
        kind=e["kind"]
        if kind=="rules":
            self.check(not self.ledger,"Rules belong at the beginning.")
        elif kind=="rule-change":
            self.check(str(e.get("reason","")).strip(),"Rule changes need a reason in the timeline.")
            e["previous"]=deepcopy(self.rules)
            self.rules=ruleset({**self.rules,**e["changes"]})
            self.version+=1
        elif kind=="starter":
            self.check(not self.team and e["species"] in STARTERS and e["level"]==5,"Invalid Emerald starter.")
            self.add(e)
            self.active=e["member"]
        elif kind=="balls":
            self.has_balls=True
        elif kind=="encounter":
            self.check(not self.pending,"Resolve the preceding encounter first.")
            areas=self.rules["randomizerAreas"] if self.rules["randomizer"] else self.data["areaLandEncounters"]
            self.check(e["level"] in areas.get(e["area"],{}).get(e["species"],[]),
                       f"{e['species']} at this level is unsupported for {e['area']} in this dataset.")
            shiny=e.get("shiny",False) and self.rules["shiny"] and self.has_balls
            family=self.data["species"].get(e["species"],{}).get("evolutionFamily")
            dup=self.rules["dupes"] and family is not None and any(
                self.data["species"][m["species"]]["evolutionFamily"]==family for m in self.team.values())
            mono=self.rules["monotype"]
            type_allowed=not mono or mono in self.data["species"].get(e["species"],{}).get("types",[])
            eligible=bool(self.has_balls and e["area"] not in self.used_areas and not dup and type_allowed)
            if eligible:
                self.used_areas.add(e["area"])
            e["eligibility"]="shiny exception" if shiny else ("first eligible" if eligible else "ineligible")
            self.pending={"area":e["area"],"species":e["species"],"level":e["level"],"canCatch":bool(eligible or shiny)}
        elif kind in {"caught","run","failed-catch","encounter-faint"}:
            self.check(self.pending and self.pending["area"]==e["area"],"No matching encounter to resolve.")
            if kind=="caught":
                self.check(self.pending["canCatch"],"This encounter is ineligible for capture.")
                e.update(species=self.pending["species"],level=self.pending["level"])
                self.add(e)
            self.pending=None
        elif kind=="level":
            m=self.member(e["member"])
            self.legal_level(e["level"])
            self.check(e["level"]>=m["level"],"Player level cannot decrease.")
            m.update(level=e["level"])
            for move in e.get("learned",[]):
                self.check(any(d["move"]==move and d["level"]<=e["level"]
                               for d in self.data["species"][m["species"]]["levelUp"]),f"Cannot learn {move} at this level.")
            m["history"].append(tag)
        elif kind=="evolve":
            m=self.member(e["member"])
            source=self.data["species"][m["species"]]
            root=self.data["evolutions"][source["evolutionFamily"]]
            def find(node):
                if node["species"]==m["species"]:
                    return node
                for child in node["next"]:
                    found=find(child["node"])
                    if found:
                        return found
                return None
            self.check(any(edge["node"]["species"]==e["species"] and any(
                (method["trigger"]=="level-up" and method["minLevel"] is not None and m["level"]>=method["minLevel"])
                or (method["trigger"]=="trade" and e.get("trigger")=="trade" and method["heldItem"]==e.get("heldItem"))
                for method in edge["methods"]) for edge in find(root)["next"]),"Evolution precondition not met.")
            m.update(species=e["species"],type=self.data["species"][e["species"]]["types"])
            m["history"].append(tag)
        elif kind=="faint":
            m=self.member(e["member"])
            m["status"]="fainted"
            m["history"].append(tag)
            if self.active==m["id"]:
                self.active=None
        elif kind in {"reserve","current"}:
            m=self.member(e["member"])
            if kind=="current" and m["status"]!="current":
                self.check(sum(v["status"]=="current" for v in self.team.values())<6,"The active team is full.")
            m["status"]=kind
            m["history"].append(tag)
            if self.active==m["id"] and kind=="reserve":
                self.active=None
        elif kind=="switch":
            m=self.member(e["member"])
            self.check(m["status"]=="current","Cannot send a reserve member before moving it onto the team.")
            self.check(not(self.rules["setMode"] and e.get("betweenOpponentsOffer")),"Set mode forbids this free switch.")
            self.active=m["id"]
            m["history"].append(tag)
        elif kind=="bag-item":
            self.check(not self.rules["noBagItems"] or not e.get("duringBattle"),"Player bag items are blocked in battle.")
        elif kind=="badge":
            self.check(e["badge"] in {v["badge"] for v in self.data["trainers"].values()} and e["badge"] not in self.badges,
                       "Badge is unavailable or already earned.")
            self.badges.append(e["badge"])
        elif kind in {"gym","rival","trainer","battle-move","item-trigger","victory","defeat","snapshot"}:
            if e.get("player"):
                self.member(e["player"])
        else:
            raise ValueError(f"Unregistered event type {kind}")
        e["order"]=len(self.ledger)
        e["rulesVersion"]=self.version
        e["team"]=deepcopy(self.team)
        e["badges"]=list(self.badges)
        self.ledger.append(e)
        return e

    def export(self):
        if self.pending:
            raise ValueError("An eligible encounter or its outcome is still unresolved.")
        return {"game":"emerald","generation":3,"initialRules":self.initial,"rules":self.rules,"events":self.ledger,
                "team":self.team,"badges":self.badges,"consumedAreas":sorted(self.used_areas)}
