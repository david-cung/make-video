"""Prepare a versioned alpha layer from a local illustration and optional segmentation mask."""
import argparse
from pathlib import Path

from PIL import Image, ImageFilter, ImageOps

from shared import digest, write


def prepare(source,target,mask=None,identity=None,rights=None,graph=None,condition=None,trim=True):
    if not rights or not identity:
        raise ValueError("Layer intake needs identity and rights.")
    with Image.open(source) as im:
        layer=ImageOps.exif_transpose(im).convert("RGBA")
    if mask:
        with Image.open(mask) as im:
            alpha=ImageOps.exif_transpose(im).convert("L")
        if alpha.size!=layer.size:
            raise ValueError("Segmentation mask dimensions must match the drawing.")
        alpha=alpha.filter(ImageFilter.MedianFilter(3))
        layer.putalpha(alpha)
    bounds=layer.getchannel("A").getbbox()
    if not bounds:
        raise ValueError("The layer is transparent after cleanup.")
    if trim:
        layer=layer.crop(bounds)
    target.parent.mkdir(parents=True,exist_ok=True)
    temp=target.with_suffix(".partial.png")
    layer.save(temp)
    temp.replace(target)
    result={"path":str(target.resolve()),"sha256":digest(target),"sourceSha256":digest(source),
            "source":str(source.resolve()),"maskSha256":digest(mask) if mask else None,
            "identity":identity,"rights":rights,"bounds":bounds if trim else [0,0,*layer.size],
            "graphSha256":digest(graph) if graph else None,
            "referenceSha256":digest(condition) if condition else None}
    write(target.with_suffix(".json"),result)
    return result


def verify_layer(layer):
    file=Path(layer["path"])
    if not layer.get("rights") or not layer.get("identity") or digest(file)!=layer["sha256"]:
        raise ValueError(f"Asset license, identity or file digest failed: {file}")
    with Image.open(file) as img:
        if img.mode!="RGBA":
            raise ValueError(f"Layer must be RGBA: {file}")
    if layer.get("depth") not in {"foreground","midground","background"}:
        raise ValueError("Layer depth must be background, midground or foreground.")
    if not (1<=int(layer["height"])<=2000):
        raise ValueError("Layer height is outside the supported display bounds.")


def main():
    p=argparse.ArgumentParser()
    p.add_argument("source",type=Path)
    p.add_argument("target",type=Path)
    p.add_argument("--mask",type=Path)
    p.add_argument("--identity",required=True)
    p.add_argument("--rights",required=True)
    p.add_argument("--graph",type=Path)
    p.add_argument("--condition",type=Path)
    p.add_argument("--preserve-frame",action="store_true")
    args=p.parse_args()
    row=prepare(args.source,args.target,args.mask,args.identity,args.rights,args.graph,args.condition,not args.preserve_frame)
    print(row["path"])


if __name__=="__main__":
    main()
