"""Download bounded public PokéAPI metadata and Emerald evidence with a local cache."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess
from urllib.parse import urlparse

ROOT=Path(__file__).resolve().parents[2]
CACHE=ROOT/".cache/pokemon-studio"
API="https://pokeapi.co/api/v2/"
PRET="https://raw.githubusercontent.com/pret/pokeemerald/master/"
SPECIES=("mudkip","marshtomp","swampert","poochyena","mightyena","shroomish","breloom","geodude",
         "graveler","golem","nosepass")
MOVES=("water-gun","rock-tomb","absorb","tackle","growl","harden","block","rock-throw","defense-curl",
       "leech-seed","stun-spore","mud-slap","bide")
TYPES=("water","rock","ground","grass","dark","normal","electric","fighting","ghost","steel","fire",
       "psychic","ice","bug","dragon","poison","flying")
PATHS=("src/data/trainer_parties.h","src/data/pokemon/species_info.h","src/data/battle_moves.h",
       "src/data/pokemon/level_up_learnsets.h","src/data/wild_encounters.json","src/battle_main.c",
       "src/battle_util.c","src/pokemon.c","src/battle_script_commands.c")


def grab(url,path,refresh):
    if path.is_file() and not refresh:
        return path
    parsed=urlparse(url)
    if parsed.scheme!="https" or parsed.hostname not in {"pokeapi.co","raw.githubusercontent.com"}:
        raise ValueError(f"Unexpected evidence host: {url}")
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix(".pending")
    subprocess.run(["curl","-fLsS","--connect-timeout","6","--max-time","24","--retry","1",
                    "--max-filesize","20000000","-o",str(temp),url],check=True)
    if path.suffix==".json":
        json.loads(temp.read_text())
    temp.replace(path)
    return path


def api_file(resource,slug):
    return CACHE/"api"/f"{resource}--{slug}.json"


def jobs():
    for resource, values in (("version",("emerald",)),("version-group",("emerald",)),("generation",("generation-iii",)),
        ("pokemon",SPECIES),("pokemon-species",SPECIES),("move",MOVES),("type",TYPES),
        ("location-area",("hoenn-route-101-area","petalburg-woods-area"))):
        for name in values:
            yield API+resource+"/"+name+"/",api_file(resource,name)
    for name in PATHS:
        yield PRET+name,CACHE/"evidence"/Path(name).name


def refresh(force):
    requests=list(jobs())
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures=[(item,pool.submit(grab,*item,force)) for item in requests]
        problems=[]
        for item,future in futures:
            try:
                future.result()
            except (subprocess.CalledProcessError,ValueError) as exc:
                if item[1].name.startswith("location-area--"):
                    print(f"Location resource unavailable, using Emerald map evidence: {item[0]}",flush=True)
                else:
                    problems.append((item[0],str(exc)))
        if problems:
            raise RuntimeError(problems)
        seen=set()
        chains=[]
        for sp in SPECIES:
            data=json.loads(api_file("pokemon-species",sp).read_text())
            url=data["evolution_chain"]["url"]
            key=url.rstrip("/").rsplit("/",1)[1]
            if key not in seen:
                seen.add(key)
                chains.append((url,api_file("evolution-chain",key)))
        list(pool.map(lambda item:grab(*item,force),chains))
    requests+=chains
    manifest=[{"url":url,"file":str(path.relative_to(CACHE)),"sha256":hashlib.sha256(path.read_bytes()).hexdigest()}
              for url,path in requests if path.is_file()]
    (CACHE/"fetch-manifest.json").write_text(json.dumps(manifest,indent=2)+"\n")
    print(f"Cached {len(manifest)} public metadata and source records.")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--refresh",action="store_true")
    refresh(parser.parse_args().refresh)
