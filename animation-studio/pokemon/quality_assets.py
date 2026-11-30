"""Prepare original art and validate licensed character cutouts for the quality cut."""
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import label

from shared import digest, read, write

SPECIES=("mudkip","poochyena","shroomish","geodude","nosepass")
MODEL_ROLES=("front-neutral","side-neutral","three-quarter-neutral","three-quarter-happy",
             "three-quarter-confused","three-quarter-angry","three-quarter-scared","side-battle-ready",
             "side-attack","side-damage","three-quarter-victory")
MICA={
    "kneel":(0,0,505,510),
    "run":(510,0,1019,510),
    "double-take":(1023,0,1536,516),
    "grin":(0,512,509,1024),
    "shield":(510,515,1021,1024),
    "disappointed":(1021,516,1536,1024),
}
FACES={
    "kneel":(222,71,357,207),
    "run":(770,49,916,163),
    "double-take":(1164,44,1325,158),
    "grin":(143,529,286,649),
    "shield":(683,660,837,778),
    "disappointed":(1124,649,1294,776),
}
SETS=("research-porch","hillside-town","coastal-grass","woodland-roots","sandstone-town","stone-hall")


def connected_cutout(rgba):
    """Keep the figure's opaque island and contiguous clean antialias, removing backdrop haze."""
    alpha=np.asarray(rgba.getchannel("A"))
    # Scene assets must be real large transparent figures. This helper is used
    # only for the original trainer sheet, which carries a faint vignette.
    components,n=label(alpha>=190)
    if not n:
        raise ValueError("No opaque drawing on the trainer sheet.")
    counts=np.bincount(components.ravel())
    counts[0]=0
    anchor=components==np.argmax(counts)
    softer,ns=label(alpha>=110)
    ids=np.unique(softer[anchor])
    repaired=np.where(np.isin(softer,ids[ids>0]),np.clip((alpha.astype(float)-105)*2.4,0,255),0)
    result=rgba.copy()
    result.putalpha(Image.fromarray(repaired.astype("uint8")))
    bounds=result.getbbox()
    if not bounds:
        raise ValueError("Alpha cleanup removed the original trainer figure.")
    return result.crop(bounds)


def prepare_originals(out):
    sheet=out/"character-assets/mica-pose-sheet.png"
    poses={}
    expressions={}
    with Image.open(sheet) as im:
        sheet_size=im.size
        if sheet_size!=(1536,1024) or im.mode!="RGBA":
            raise ValueError(f"Expected the reviewed Mica alpha sheet, found {sheet_size}/{im.mode}.")
        for key,crop in MICA.items():
            target=out/f"poses/mica-{key}.png"
            target.parent.mkdir(parents=True,exist_ok=True)
            pose=connected_cutout(im.crop(crop))
            pose.save(target)
            poses[key]={"path":str(target.relative_to(out)),"sha256":digest(target),"size":list(pose.size)}
            face=im.crop(FACES[key])
            overlay=face.getchannel("A").point(lambda a:max(0,min(255,int((a-105)*2.4))))
            face.putalpha(overlay)
            dest=out/f"expressions/mica-{key}.png"
            dest.parent.mkdir(parents=True,exist_ok=True)
            face.save(dest)
            expressions[key]={"path":str(dest.relative_to(out)),"sha256":digest(dest)}
    backgrounds={}
    for key in SETS:
        p=out/f"environments/{key}.png"
        with Image.open(p) as im:
            im.load()
            if im.width<1536 or abs(im.width/im.height-16/9)>.03:
                raise ValueError(f"Landscape plate has unexpected dimensions: {p}")
            backgrounds[key]={"path":str(p.relative_to(out)),"sha256":digest(p),
                              "size":list(im.size),"method":"Built-in image generation, original scenery"}
    original={"trainer":{"id":"mica","identity":"Coral field jacket, asymmetrical dark braided hair and teal barrette",
                        "source":str(sheet.relative_to(out)),"sha256":digest(sheet),
                        "method":"Built-in image generation with the studio's original Mica as identity reference",
                        "poses":poses,"expressions":expressions},
              "environments":backgrounds,"species":{"required":list(SPECIES),"registered":{},
                 "state":"Requires source art from the user or an authorized supplier."}}
    write(out/"reports/asset-rights-manifest.json",original)
    write(out/"character-assets/mica-manifest.json",original["trainer"])
    return original


def image_variant(row,base):
    p=Path(row["path"])
    p=(p if p.is_absolute() else base/p).resolve()
    if not p.is_file() or digest(p)!=row.get("sha256"):
        raise ValueError("PNG is missing or its digest changed.")
    with Image.open(p) as im:
        im.load()
        if im.format!="PNG" or im.mode!="RGBA":
            raise ValueError("Species cutouts must be RGBA PNG.")
        if min(im.size)<128 or max(im.size)>6000:
            raise ValueError("Cutout dimensions are outside 128–6000 px.")
        alpha=im.getchannel("A")
        bounds=alpha.point(lambda a:255 if a>=128 else 0).getbbox()
        if not bounds or alpha.getextrema()[0]>0:
            raise ValueError("A visible body and transparent exterior are required.")
        if min(bounds[2]-bounds[0],bounds[3]-bounds[1])<115:
            raise ValueError("Visible cutout bounds are too small.")
    return {"path":str(p),"sha256":row["sha256"]}


def validate_cast(manifest,requested):
    """Return authentic cutout paths for the authored roles, or explicit errors."""
    if not manifest or not manifest.is_file():
        return {},[f"{name}: authorized illustration pack missing ({', '.join(sorted(roles))})"
                   for name,roles in requested.items()]
    doc=read(manifest).get("species",{})
    errors=[]
    resolved={}
    for species,roles in requested.items():
        row=doc.get(species,{})
        if not all(isinstance(row.get(k),str) and row[k].strip() for k in ("source","rights")):
            errors.append(f"{species}: source and recorded usage rights missing.")
            continue
        review=row.get("review",{})
        if not (review.get("reviewer") and review.get("recognizable") is True and review.get("consistent") is True):
            errors.append(f"{species}: visual identity review missing.")
            continue
        checked={}
        for role in sorted(roles):
            asset=row.get("poses",{}).get(role)
            if not asset:
                errors.append(f"{species}: missing cutout {role}.")
                continue
            try:
                ref=image_variant(asset,manifest.parent)
                if ref["sha256"]!=review.get("reviewedHashes",{}).get(role):
                    raise ValueError("PNG differs from the reviewed cutout.")
                if any(v["sha256"]==ref["sha256"] for v in checked.values()):
                    raise ValueError("Distinct pose roles need distinct drawings.")
                checked[role]=ref
            except (OSError,ValueError,KeyError) as error:
                errors.append(f"{species} {role}: {error}")
        if roles<=checked.keys():
            resolved[species]={"source":row["source"],"rights":row["rights"],"poses":checked}
    return resolved,errors
