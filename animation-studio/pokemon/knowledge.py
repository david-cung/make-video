"""Build an Emerald-only knowledge registry from cached metadata and version evidence."""
import argparse
import hashlib
import json
from pathlib import Path
import re

from bootstrap import CACHE, PRET, API, SPECIES, MOVES, TYPES, api_file

HERE=Path(__file__).resolve().parent
STAT_FIELDS={"hp":"HP","attack":"Attack","defense":"Defense","speed":"Speed",
             "special-attack":"SpAttack","special-defense":"SpDefense"}
SPECIAL={"fire","water","electric","grass","ice","psychic","dragon","dark"}
COUNTS={"no_damage_to":0,"half_damage_to":.5,"double_damage_to":2}


def commit(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix(path.suffix+".partial")
    temp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n")
    temp.replace(path)


def api(resource,name):
    return json.loads(api_file(resource,name).read_text())


def name(value):
    return value.lower().replace("_","-")


def ckey(value):
    return value.upper().replace("-","_")


def fields(body,tag):
    match=re.search(r"\."+tag+r"\s*=\s*([^,\n}]+)",body)
    if not match:
        raise ValueError(f"Missing Emerald field {tag}")
    return match[1].strip()


def c_record(text,tag):
    header=re.search(r"\["+re.escape(tag)+r"\]\s*=\s*\{",text)
    if not header:
        raise ValueError(f"Record missing in Emerald source: {tag}")
    begin=header.end()
    depth=1
    for i,char in enumerate(text[begin:],begin):
        depth+=(char=="{")-(char=="}")
        if depth==0:
            return text[begin:i]
    raise ValueError(f"Unterminated Emerald record {tag}")


def vector(body,tag,prefix):
    match=re.search(r"\."+tag+r"\s*=\s*\{([^}]+)\}",body)
    if not match:
        raise ValueError(f"Missing array {tag}")
    return list(dict.fromkeys(name(k) for k in re.findall(prefix+r"([A-Z_0-9]+)",match[1])
                              if k!="NONE"))


def proof(file):
    rel={"species_info.h":"src/data/pokemon/species_info.h",
         "trainer_parties.h":"src/data/trainer_parties.h",
         "level_up_learnsets.h":"src/data/pokemon/level_up_learnsets.h",
         "battle_moves.h":"src/data/battle_moves.h","wild_encounters.json":"src/data/wild_encounters.json"}
    return PRET+rel[file]


def table(file):
    return (CACHE/"evidence"/file).read_text()


def species_row(slug,species_c,learn_c):
    record=c_record(species_c,"SPECIES_"+ckey(slug))
    item=api("pokemon",slug)
    sp=api("pokemon-species",slug)
    if sp["generation"]["url"].rstrip("/").split("/")[-1] not in {"1","2","3"}:
        raise ValueError(f"{slug} was introduced after Emerald.")
    group=[m for m in item["moves"] if any(d["version_group"]["name"]=="emerald" for d in m["version_group_details"])]
    at="".join(w.capitalize() for w in slug.split("-"))
    match=re.search(r"s"+at+r"LevelUpLearnset\[\]\s*=\s*\{(.*?)\};",learn_c,re.S)
    if not match:
        raise ValueError(f"Missing Emerald learnset {slug}")
    levelup=[{"move":name(move),"level":int(lvl)} for lvl,move in
             re.findall(r"LEVEL_UP_MOVE\(\s*(\d+),\s*MOVE_([A-Z_0-9]+)\)",match[1])]
    api_level={(m["move"]["name"],detail["level_learned_at"]) for m in group for detail in m["version_group_details"]
               if detail["version_group"]["name"]=="emerald" and detail["move_learn_method"]["name"]=="level-up"}
    if api_level and any((m["move"],m["level"]) not in api_level for m in levelup):
        raise ValueError(f"PokéAPI and extracted Emerald learnset disagree for {slug}.")
    display=next(n["name"] for n in sp["names"] if n["language"]["name"]=="en")
    return {"name":display,"dex":sp["id"],"types":vector(record,"types","TYPE_"),
            "abilities":vector(record,"abilities","ABILITY_"),"catchRate":int(fields(record,"catchRate")),
            "baseStats":{k:int(fields(record,"base"+v)) for k,v in STAT_FIELDS.items()},
            "introduced":sp["generation"]["name"],"evolutionFamily":sp["evolution_chain"]["url"].rstrip("/").split("/")[-1],
            "levelUp":levelup,"versionMoves":[m["move"]["name"] for m in group],
            "sources":[API+"pokemon/"+slug+"/",proof("species_info.h"),proof("level_up_learnsets.h")]}


def move_row(slug,move_c):
    row=c_record(move_c,"MOVE_"+ckey(slug))
    item=api("move",slug)
    element=name(fields(row,"type").removeprefix("TYPE_"))
    pwr=int(fields(row,"power"))
    title=next(n["name"] for n in item["names"] if n["language"]["name"]=="en")
    return {"name":title,"type":element,"power":pwr,"accuracy":int(fields(row,"accuracy")),
            "pp":int(fields(row,"pp")),"priority":int(fields(row,"priority")),
            "class":"status" if not pwr else ("special" if element in SPECIAL else "physical"),
            "effect":name(fields(row,"effect").removeprefix("EFFECT_")),
            "sources":[API+"move/"+slug+"/",proof("battle_moves.h")]}


def chart():
    result={}
    for key in TYPES:
        raw=api("type",key)
        candidates=sorted((int(h["generation"]["url"].rstrip("/").split("/")[-1]),h["damage_relations"])
                          for h in raw["past_damage_relations"] if int(h["generation"]["url"].rstrip("/").split("/")[-1])>=3)
        relations=candidates[0][1] if candidates else raw["damage_relations"]
        result[key]={item["name"]:effect for bucket,effect in COUNTS.items() for item in relations[bucket]
                     if item["name"] in TYPES}
    for attack,defense,expected in [("water","rock",2),("water","ground",2),("rock","water",1),
                                    ("electric","ground",0),("ghost","steel",.5),("dark","steel",.5)]:
        if result[attack].get(defense,1)!=expected:
            raise ValueError(f"Unexpected Gen III chart entry {attack}/{defense}")
    return result


def evolutions(registry):
    known=set(registry)
    def links(node):
        slug=node["species"]["name"]
        return {"species":slug,"next":[
            {"methods":[{"trigger":v["trigger"]["name"],"minLevel":v["min_level"],
                         "item":v["item"]["name"] if v["item"] else None,
                         "heldItem":v["held_item"]["name"] if v["held_item"] else None}
                        for v in child["evolution_details"]],
             "node":links(child)} for child in node["evolves_to"] if child["species"]["name"] in known]}
    return {family:links(api("evolution-chain",family)["chain"]) for family in
            sorted({r["evolutionFamily"] for r in registry.values()})}


def locations():
    data=json.loads(table("wild_encounters.json"))["wild_encounter_groups"][0]["encounters"]
    areas={}
    for tag,label in [("MAP_ROUTE101","route-101"),("MAP_PETALBURG_WOODS","petalburg-woods")]:
        matches=next(r for r in data if r["map"]==tag)["land_mons"]["mons"]
        rows={}
        for mon in matches:
            rows.setdefault(name(mon["species"].removeprefix("SPECIES_")),set()).update(
                range(mon["min_level"],mon["max_level"]+1))
        areas[label]={k:sorted(v) for k,v in rows.items()}
    return areas


def roxanne():
    text=table("trainer_parties.h")
    body=re.search(r"sParty_Roxanne1\[\]\s*=\s*\{(.*?)\n\};",text,re.S)[1]
    mons=[]
    for mon in body.split(".species =")[1:]:
        slug=name(re.match(r"\s*SPECIES_([A-Z_0-9]+)",mon)[1])
        # Level, IV and species are in the same per-mon record.
        mons.append({"species":slug,"item":name(fields(mon,"heldItem").removeprefix("ITEM_")),
                     "moves":vector(mon,"moves","MOVE_")})
    for entry,(iv,level) in zip(mons,re.findall(r"\.iv = (\d+),\s*\.lvl = (\d+)",body)):
        entry.update(ivPreset=int(iv),level=int(level))
    if [(x["species"],x["level"]) for x in mons]!=[("geodude",12),("geodude",12),("nosepass",15)]:
        raise ValueError("Unexpected Emerald Roxanne party.")
    return mons


def build():
    version=api("version","emerald")
    group=api("version-group","emerald")
    if version["version_group"]["name"]!="emerald" or group["generation"]["name"]!="generation-iii":
        raise ValueError("Expected Emerald version group in generation III.")
    sc=table("species_info.h")
    lc=table("level_up_learnsets.h")
    mc=table("battle_moves.h")
    species={k:species_row(k,sc,lc) for k in SPECIES}
    return {"game":"emerald","region":"hoenn","generation":3,"versionId":version["id"],
            "versionGroupId":group["id"],"species":species,
            "moves":{k:move_row(k,mc) for k in MOVES},"typeChart":chart(),
            "areaLandEncounters":locations(),"evolutions":evolutions(species),
            "trainers":{"roxanne":{"area":"rustboro","badge":"stone","party":roxanne(),"source":proof("trainer_parties.h")}},
            "facts":{"physicalSpecialRule":"Gen III damaging category follows type.",
                     "sturdy":"In Emerald, prevents one-hit KO moves. It is not a full-HP survival rule.",
                     "starterChoices":["treecko","torchic","mudkip"],"levelCaps":{"roxanne":15}},
            "sources":{"encounters":proof("wild_encounters.json"),"calculator":PRET+"src/pokemon.c",
                       "battleCommands":PRET+"src/battle_script_commands.c","typeChart":API+"type/",
                       "version":API+"version/emerald/"},
            "downloads":json.loads((CACHE/"fetch-manifest.json").read_text())}


def load(path=HERE/"emerald-knowledge.json"):
    data=json.loads(Path(path).read_text())
    if (data["game"],data["generation"],data["versionGroupId"])!=("emerald",3,6):
        raise ValueError("This registry belongs to Pokémon Emerald (Generation III, group 6).")
    return data


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--output",type=Path,default=HERE/"emerald-knowledge.json")
    args=parser.parse_args()
    result=build()
    commit(args.output,result)
    print("Verified",len(result["species"]),"species,",len(result["moves"]),"moves,",len(result["typeChart"]),"types.")
