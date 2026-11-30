"""Build a frame-locked comparison or synthesize a registered episode's dialogue."""
import argparse
import math
from pathlib import Path
import tempfile

from audio import PUBLIC, ROOT, digest, read_json, samples, write_json
from evaluation import Evaluator
from language import normalize
from providers import Request, provider_for, reference_for

STUDIO = ROOT / "animation-studio"
REGISTRY = STUDIO / "configs/voice-registry.json"
EPISODE = STUDIO / "episodes/vietnamese-dialogue.json"
DIRECTING = STUDIO / "configs/vietnamese-performance.json"
OUT = ROOT / "output"
TAKE_COUNTS = {"ordinary": 1, "important": 3, "punchline": 5}
VARIATIONS = [(1, 0, .79), (.95, 70, .71), (1.05, -55, .86), (.92, 115, .76), (1.04, 140, .90)]


def lines(episode):
    return [beat for scene in episode["scenes"] for beat in scene["beats"] if "dialogue" in beat]


def profiles(registry):
    if registry.get("version") != 1:
        raise ValueError("Unknown registry version.")
    roles = {}
    for item in registry["characters"]:
        role = (item["characterId"], item["language"])
        if role in roles or not .75 <= item["rate"] <= 1.35:
            raise ValueError(f"Duplicate or invalid profile: {role}")
        roles[role] = item
    return roles


def take_score(take, seconds, desired_pause):
    metric = take["metrics"]
    pacing = abs(metric["duration"] - seconds) / max(1, seconds)
    gap = max(0, metric["internalSilenceMs"] - desired_pause - 500) / 1000
    return 1.6 * pacing + min(1., metric["cer"]) * .65 + gap + 2 * len(metric["artifactFlags"])


def cast_episode(episode, directing, registry, variant, evaluate=None, picks=None):
    roles = profiles(registry)
    system = {}
    manifest, candidates = {}, {}
    anchors = {}
    dialogue_beats = lines(episode)
    for index, beat in enumerate(dialogue_beats):
        dialogue = beat["dialogue"]
        speaker = dialogue["speaker"]
        profile = roles[(speaker, episode["language"])]
        directive = directing.get(beat["id"], {})
        improved = variant == "improved"
        if speaker not in system:
            runtime = {**profile}
            if variant == "baseline" and profile["provider"] == "vieneu":
                runtime["mode"] = "v3nano"
            system[speaker] = provider_for(runtime)
        provider = system[speaker]
        expected = normalize(dialogue["text"], profile["dialect"], profile["pronunciation"]) if episode["language"] == "vi" else dialogue["text"]
        speech = expected if improved or episode["language"] != "vi" else dialogue["text"]
        if episode["language"] == "en":
            for word, pronunciation in profile["pronunciation"].items():
                speech = speech.replace(word, pronunciation)
        reference = reference_for(profile, directive.get("emotion", "neutral")) if improved else None
        if evaluate and speaker not in anchors:
            anchor, _ = provider.render(Request("Bữa nay tui ghé quán nói chuyện với bạn một chút.", 1, 724), reference)
            anchors[speaker] = evaluate.feature(samples(anchor, 16_000))
        total = TAKE_COUNTS[directive.get("priority", "ordinary")] if improved else 1
        pace = directive.get("rate", profile["rate"]) if improved else profile["rate"]
        marker = directive.get("pauseAfter", "") if improved else ""
        pause = directive.get("pauseMs", 0) if marker else 0
        emphasis = directive.get("emphasis", "") if improved else ""
        jobs = [(str(n + 1), Request(speech, round(pace * speed, 4), 2900 + index * 7 + n,
                                    temperature, marker, max(0, pause + shift) if marker else 0, emphasis),
                 reference) for n, (speed, shift, temperature) in enumerate(VARIATIONS[:total])]
        takes = []
        for number, (path, metadata) in provider.batch(jobs):
            measurements = (evaluate.measure(path, expected, profile["dialect"], anchors[speaker]) if evaluate
                            else {"duration": metadata["seconds"], "cer": 0, "artifactFlags": [], "internalSilenceMs": 0})
            takes.append({"number": int(number), "path": str(path.relative_to(ROOT)), "metrics": measurements, **metadata})
        target = directive.get("targetSeconds", min(beat["seconds"] - .3, len(speech.split()) / 3.55 + pause / 1000))
        chosen = min(takes, key=lambda take: take_score(take, max(.5, target), pause))
        if picks and beat["id"] in picks:
            chosen = next((take for take in takes if take["number"] == picks[beat["id"]]), None)
            if chosen is None:
                raise ValueError(f"Invalid reviewed take for {beat['id']}")
        source = ROOT / chosen["path"]
        destination = PUBLIC / (chosen["sha256"] + ".wav")
        destination.parent.mkdir(parents=True, exist_ok=True)
        if not destination.exists() or digest(destination) != chosen["sha256"]:
            with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as copy:
                temporary = Path(copy.name)
                try:
                    copy.write(source.read_bytes())
                    copy.flush()
                    temporary.replace(destination)
                finally:
                    temporary.unlink(missing_ok=True)
        lead = directive.get("leadFrames", 6)
        interruption = directive.get("interrupts")
        if interruption and (index + 1 >= len(dialogue_beats) or dialogue_beats[index + 1]["id"] != interruption):
            raise ValueError(f"Interrupting beat must follow {beat['id']} in dialogue order.")
        tail = 3 if interruption else 8
        manifest[beat["id"]] = {"speaker": speaker, "text": dialogue["text"], "sha256": chosen["sha256"],
                                "file": str(destination.relative_to(ROOT / "public")),
                                "leadFrames": lead, "tailFrames": tail, "seconds": chosen["seconds"],
                                "take": chosen["number"]}
        candidates[beat["id"]] = {"direction": directive, "selected": chosen["number"],
                                  "selection": "listener" if picks and beat["id"] in picks else "provisional",
                                  "takes": takes}
        print(f"{variant} {beat['id']} take {chosen['number']}/{total} {chosen['seconds']:.2f}s", flush=True)
    return manifest, candidates


def lock(episode, manifests):
    total, holds = 0, []
    for scene in episode["scenes"]:
        for beat in scene["beats"]:
            need = max((math.ceil(data["seconds"] * 30) + data["leadFrames"] + data["tailFrames"]
                        for manifest in manifests if (data := manifest.get(beat["id"]))), default=0)
            is_interrupt = any(manifest.get(beat["id"], {}).get("tailFrames") == 3 for manifest in manifests)
            frames = max(need, 15 if is_interrupt else round(beat["seconds"] * 30))
            if beat.get("deliberateHold"):
                holds.append(beat)
            beat["seconds"] = frames / 30
            total += frames
    if total > episode["duration"] * 30:
        raise ValueError(f"Combined speech windows require {total / 30:.2f}s. Shorten the script or extend the comparison.")
    spare = episode["duration"] * 30 - total
    if holds:
        # Keep the cut-off followed by a quick reply and give surplus time to the planned reaction.
        holds[0]["seconds"] = min(20, holds[0]["seconds"] + spare / 30)
    return episode



def keep_timing(episode, locked, manifests):
    def picture_signature(plan):
        return {**plan, "scenes": [{**scene, "beats": [
            {key: value for key, value in beat.items() if key != "seconds"} for beat in scene["beats"]
        ]} for scene in plan["scenes"]]}
    if picture_signature(episode) != picture_signature(locked):
        raise ValueError("The existing episode lock belongs to a different picture plan.")
    for beat in lines(locked):
        slots = round(beat["seconds"] * 30)
        for manifest in manifests:
            line = manifest[beat["id"]]
            need = math.ceil(line["seconds"] * 30) + line["leadFrames"] + line["tailFrames"]
            if need > slots:
                raise ValueError(f"Take for {beat['id']} needs {need} frames, with {slots} locked. Choose a shorter take or re-time the episode.")
    return locked


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--episode", type=Path, default=EPISODE)
    parser.add_argument("--directing", type=Path)
    parser.add_argument("--registry", type=Path, default=REGISTRY)
    parser.add_argument("--work", type=Path, default=OUT / "voice-demo")
    parser.add_argument("--picks", type=Path)
    parser.add_argument("--keep-timing", type=Path, help="Keep a previous locked episode when revising individual takes.")
    parser.add_argument("--variant", choices=("baseline", "improved", "both"), default="both")
    parser.add_argument("--evaluate", action="store_true")
    args = parser.parse_args()
    episode, registry = map(read_json, (args.episode, args.registry))
    path = args.directing or (DIRECTING if args.episode.resolve() == EPISODE else None)
    directions = read_json(path) if path else {}
    if args.evaluate and episode["language"] != "vi":
        parser.error("This benchmark is Vietnamese. Omit --evaluate for an English episode.")
    ids = {beat["id"] for beat in lines(episode)}
    if set(directions) - ids:
        parser.error("Directing plan includes unknown dialogue beat IDs.")
    if args.picks and args.variant == "baseline":
        parser.error("Reviewed take choices are for the improved cut.")
    if args.picks and set(read_json(args.picks)) - ids:
        parser.error("Reviewed take choices include unknown dialogue beat IDs.")
    evaluate = Evaluator() if args.evaluate else None
    variants = ["baseline", "improved"] if args.variant == "both" else [args.variant]
    manifests = []
    results = {}
    for variant in variants:
        manifest, takes = cast_episode(episode, directions, registry, variant, evaluate,
                                       read_json(args.picks) if args.picks and variant == "improved" else None)
        manifests.append(manifest)
        results[variant] = (manifest, takes)
    locked = (keep_timing(episode, read_json(args.keep_timing), manifests) if args.keep_timing
              else lock(episode, manifests))
    for variant, (manifest, takes) in results.items():
        write_json(args.work / f"{variant}-voices.json", {"version": 1, "episodeId": episode["id"], "lines": manifest})
        write_json(args.work / f"{variant}-takes.json", takes)
    write_json(args.work / "locked-episode.json", locked)
    write_json(OUT / "voice-registry.json", registry)


if __name__ == "__main__":
    main()
