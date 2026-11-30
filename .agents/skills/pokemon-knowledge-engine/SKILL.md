---
name: pokemon-knowledge-engine
description: "Build and verify Emerald-specific facts, versioned Nuzlocke rules and challenge state."
---

Run `npm run pokemon-storytelling -- knowledge` for the cached registry. Pin the version group, generation, species form, location and source file. Use `--refresh` for an explicit public-data refresh. Cross-check outgoing damage classes, move fields and level learnsets against the Emerald records. Reject unknown or conflicting data.

Use `challenge.py` for one encounter per area, permanent faint retirement, nickname records, level caps, restrictions, and logged rule changes. Require a versioned encounter table for randomizers. Generate the rules ledger, chronological state and data provenance. Validate the rule between all visual or narration claims.
