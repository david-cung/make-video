"""Export deterministic art assets or assemble the measured narration and audio buses."""
from pathlib import Path
import argparse

from assets import asset_exports, gallery
from mix import make_mix
from shared import OUT, read, write


def main():
    p=argparse.ArgumentParser()
    p.add_argument("stage",choices=("assets","mix"))
    p.add_argument("--output",type=Path,default=OUT)
    opts=p.parse_args()
    out=opts.output.resolve()
    if opts.stage=="assets":
        write(out/"reports/art-provenance.json",asset_exports(out))
        gallery(out)
    else:
        make_mix(read(out/"narration/narration-timeline.json"),out)


if __name__=="__main__":
    main()
