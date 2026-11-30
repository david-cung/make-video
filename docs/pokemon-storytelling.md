# Pokémon Emerald storytelling studio

The separate `pokemon-storytelling` mode uses the local narration, PCM mix and H.264 export stages from animated storytelling. Its gameplay knowledge is pinned to Emerald, PokéAPI version 9, version group 6, Generation III. The bundled pilot is a fictional Hoenn run. The rendered visual language uses Mica, original paper sets, nonfigurative emblems, creature names and measured battle graphics. Licensed recordings can be attached to separately authored source-led projects.

## Run the bundled pilot

```sh
npm run pokemon-storytelling -- knowledge
npm run pokemon-storytelling -- prepare
npm run pokemon-storytelling -- assets
npm run pokemon-storytelling -- narration
npm run pokemon-storytelling -- mix
npm run pokemon-storytelling -- benchmarks
npm run pokemon-storytelling -- animatic
npm run pokemon-storytelling -- final --approval PATH
```

Read the decoded test clips and compare the raw and alternate audio before the final step. A human review record needs `reviewer`, `voiceApproved: true`, `creativeApproved: true`, `narrationSha256`, `benchmarkSha256` (keyed by the five MP4 file stems), and `animaticSha256`. Review metadata is in `reports/benchmark-metrics.json` and `reports/animatic-verification.json`. The final step verifies the exact approved files and writes a separately named master.

The executable review covers the authored animation and numerical evidence. Some creative and pronunciation judgments remain human. Kokoro is the default English engine. A Vietnamese project supplies `language: "vi"` and the narrator's local `providerConfig` including the selected VieNeu mode and preset. Set `STORYTELLING_VOICE_PYTHON` to the studio voice environment.

## Knowledge, rules and playback

The committed normalized registry is derived from 71 cached metadata/source records. `knowledge --refresh` updates the public metadata and republishes the registry, and the upstream records are checksummed. The registry covers 11 species and their included relatives, 13 moves, all 17 Gen III types, the two encounter locations used here and Roxanne's Emerald party. The Emerald evidence governs mechanics and locations. PokéAPI provides version identifiers, localized names, learnsets for comparison, species records, evolution-family metadata, and historical type relationships. The current API's default modern move fields don't define Emerald damage classification. [PokéAPI](https://github.com/PokeAPI/pokeapi) · [Emerald move data](https://github.com/pret/pokeemerald/blob/master/src/data/battle_moves.h) · [Emerald species data](https://github.com/pret/pokeemerald/blob/master/src/data/pokemon/species_info.h)

The standard rules track the first eligible area encounter, permanent faint retirement and nicknames. Optional rules cover a cap, bag items, Set mode, duplicate families, shiny exceptions, monotype, hardcore defaults and configured randomizer tables. The optional clauses apply only to the active rule version. Gifts and the initial starter are handled separately in the bundled scenario. Learnsets, type tables, party metadata, simulated battle inputs and the bounded math kernel are distinct from the original game runtime. The kernel models the evidenced physical/special split, fixed move order inputs, supported damage rolls, HP, speed, Oran Berry and Absorb. It omits full trainer AI, most move effects, weather and complete game reproduction. Pilot numbers belong to that explicit model.

## Use source gameplay

```sh
npm run pokemon-storytelling -- ingest --footage RECORDING.mp4 --rights RIGHTS --highlights MARKERS.json --output PATH
npm run pokemon-storytelling -- ingest --log LOG.json --output PATH
npm run pokemon-storytelling -- prepare --project PROJECT.json --log LOG.json --output PATH
npm run pokemon-storytelling -- narration --project PROJECT.json --output PATH
```

An event log needs `game: "emerald"`, `generation: 3`, `origin`, `rules`, and an ordered `events` list. Each row has an `id`, `kind` and `seconds`. Optional `files` include provenance and rights for authorized recordings, screenshots or structured save metadata exports. An event can reference a zero-indexed `sourceFile` entry. Raw emulator savestates are outside the parser. Events such as captures, failed captures, flee, level, evolution, trainer/rival/gym, battle-move, faint, victory and defeat can be recorded. Supported move names, encounter eligibility, retirements, versions and selected numeric snapshots are checked. An imported event remains an attributed source claim.

An authored project uses the pilot's schema, with `fictional: false` and evidence IDs from that log. A clip fills a beat or appears picture-in-picture via `sourceFootage`. Include the attributed `path`, `rights`, `provenance`, `start`, `layout`, and optional `crop`, `rate` and `keepAudio`. Footage, narration and edits must keep the original outcome. The media index uses cut proposals and supplied events, and it does not infer event semantics from pixels. The pilot is separate from recorded-mode preparations. Give each episode its own output path.

## Skills

`pokemon-knowledge-engine` covers versioned facts and Nuzlocke validation. `pokemon-gameplay-analyzer` builds the source event and rights index. `pokemon-story-writer` covers story, team personality and gaming comedy. `pokemon-battle-animation` covers action, state and tracking. `pokemon-visual-storytelling` covers trainer art, world art and shot design. `pokemon-audio-director` uses the existing narrator and creative-quality skills for voice, mix and review. The benchmark stages use the actual shared frame cache and encoders.
