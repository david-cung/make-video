# Pokémon quality demo

The legacy fictional render uses type emblems for its actors. It remains a planning animatic. The quality renderer in the existing `pokemon-storytelling` mode takes separate transparent body drawings and keeps a fixed source and identity for each species. It has no emblem substitution.

## Commands

Run from the repository root.

```sh
npm run pokemon-storytelling -- narration --project animation-studio/pokemon/quality-demo.json --output output/pokemon-quality-upgrade
npm run pokemon-storytelling -- quality-prepare
npm run pokemon-storytelling -- quality-check --asset-manifest PATH
npm run pokemon-storytelling -- quality-tests --asset-manifest PATH
npm run pokemon-storytelling -- quality-demo --asset-manifest PATH
```

The default manifest is `output/pokemon-quality-upgrade/pokemon-assets/manifest.json`. Paths inside a supplied manifest may be absolute or relative to its directory. Confirm the rights holder's grant applies to animation, editing and intended distribution. File hashes bind those assertions and visual reviews to the exact illustrations used.

```json
{
  "species": {
    "mudkip": {
      "source": "Artist name and source details",
      "rights": "Exact permission or license and permitted uses",
      "review": {
        "reviewer": "Person who inspected the series of actual illustrations",
        "recognizable": true,
        "consistent": true,
        "reviewedHashes": {"front-neutral": "<sha256-of-reviewed-png>"}
      },
      "poses": {
        "front-neutral": {"path": "mudkip/front-neutral.png", "sha256": "<sha256-of-reviewed-png>"}
      }
    }
  }
}
```

The full library covers Mudkip, Poochyena, Shroomish, Geodude and Nosepass. Each has the following separate body drawings.

- `front-neutral`, `side-neutral`, `three-quarter-neutral`
- `three-quarter-happy`, `three-quarter-confused`, `three-quarter-angry`, `three-quarter-scared`
- `side-battle-ready`, `side-attack`, `side-damage`, `three-quarter-victory`

The production demo validates the exact pose IDs in `DEMO_CAST` in `quality.py`. Geodude is part of the full library and does not appear in the three demo scenes.

Side illustrations face right by default, so the stage can mirror the right-side opponent. Transparent RGBA PNGs need at least a 128×128 canvas, unobscured body outlines and no baked lettering or scenery. Tight stage bounding boxes are derived from alpha. Creative decisions about identity come from inspecting the artwork and recording the applicable hashes. Structural validation cannot establish whether a drawing resembles a species or whether a license text is genuine.

After character, encounter and battle tests pass the technical checks, the demo stage assembles the three shots, verifies the actual MP4 and stops for review. The 160-second legacy animatic is outside this workflow.
