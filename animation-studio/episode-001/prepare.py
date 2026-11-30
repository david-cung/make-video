"""Ingest the immutable source script and prepare local voice recordings for Episode 001."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "voice"))
from audio import ROOT, read_json, samples, write_json
from evaluation import Evaluator
from language import normalize
from providers import Request, VieNeuProvider

EPISODE = ROOT / "episodes/episode-001"
WORK = ROOT / ".cache/episode-001"
VOICES = {
    "Tèo": {"id": "teo", "preset": "Adam", "rate": 1.06},
    "Bà Tư": {"id": "ba-tu", "preset": "Mỹ Duyên", "rate": 1.03},
    "Anh Ba": {"id": "anh-ba", "preset": "Đức Trí", "rate": 1.04},
    "Chú Tổ Trưởng": {"id": "to-truong", "preset": "Thái Sơn", "rate": 1.02},
}
# Read directions for the emotional turns and final joke. The script text stays verbatim.
TURN = {
    (1, 1): ("bright", 1.11), (2, 1): ("warm", 1.03), (2, 2): ("dry", 1.06),
    (3, 2): ("suspicious", .99), (4, 1): ("annoyed", 1.09), (5, 1): ("annoyed", 1.08),
    (6, 1): ("angry", 1.14), (6, 2): ("indignant", 1.1),
    (7, 1): ("annoyed", 1.06), (8, 2): ("smug", .99), (9, 1): ("realization", 1.01),
    (10, 1): ("muttered", 1.02), (11, 1): ("angry", 1.16), (11, 2): ("dry", 1.01),
    (12, 1): ("angry", 1.09), (12, 2): ("smug", 1.03),
    (13, 1): ("announcement", 1.07), (14, 1): ("indignant", 1.12),
    (14, 2): ("indignant", 1.1), (15, 1): ("mock-formal", 1.13),
    (15, 2): ("confused", 1.01), (16, 2): ("surprised", 1.14),
    (17, 1): ("exasperated", 1.08), (17, 2): ("bright", 1.12), (18, 1): ("warm", 1.07),
}


def timestamp(value):
    minutes, seconds = map(int, value.split(":"))
    return minutes * 60 + seconds


def ingest():
    source = EPISODE / "script.txt"
    raw = source.read_bytes()
    preserved = EPISODE / "script.md"
    if preserved.exists() and preserved.read_bytes() != raw:
        raise ValueError("script.md differs from script.txt. Resolve the competing masters before producing.")
    if not preserved.exists():
        preserved.write_bytes(raw)
    script = preserved.read_text(encoding="utf-8")
    scenes = []
    heading = re.compile(r"^\[Cảnh (\d+) \| (\d\d:\d\d) - (\d\d:\d\d)\] (.+)$", re.M)
    matches = list(heading.finditer(script))
    for index, match in enumerate(matches):
        number, start, end, title = match.groups()
        number = int(number)
        block = script[match.end():matches[index + 1].start() if index + 1 < len(matches) else len(script)]
        sfx = re.search(r"^SFX: (.+)$", block, re.M)
        prompt = re.search(r"^AI Video Prompt:\n(.+)$", block, re.M)
        if not sfx or not prompt:
            raise ValueError(f"Missing sound or visual directions on scene {number}.")
        turns = []
        for turn, line in enumerate(re.findall(r"^- (.+)$", block, re.M), 1):
            role, authored = line.split(": ", 1)
            actors = role.split(" & ")
            if any(actor not in VOICES for actor in actors):
                raise ValueError(f"Uncast speaker: {role}")
            stage_direction = re.match(r"^\(([^)]+)\) ", authored)
            spoken = authored[stage_direction.end():] if stage_direction else authored
            # Keep the sentence text in each piece. Spaces at joins remain in authored and spoken.
            phrases = []
            pending = ""
            for piece in re.split(r"(?<=[.!?]) +(?=[À-ỸA-Z])", spoken):
                pending = (pending + " " + piece).strip()
                if len(pending.split()) >= 5:
                    phrases.append(pending)
                    pending = ""
            if pending:
                if phrases:
                    phrases[-1] += " " + pending
                else:
                    phrases.append(pending)
            delivery, rate = TURN.get((number, turn), ("conversational", VOICES[actors[0]]["rate"]))
            turns.append({"id": f"s{number:02}-l{turn:02}", "role": role, "actors": [VOICES[a]["id"] for a in actors],
                          "authored": authored, "spoken": spoken, "phrases": phrases, "sourceLine": "- " + line,
                          "direction": stage_direction[1] if stage_direction else None, "delivery": delivery, "rate": rate})
        scenes.append({"id": f"s{number:02}", "number": number, "start": timestamp(start), "end": timestamp(end),
                       "title": title, "scriptSfx": sfx[1], "visualPrompt": prompt[1], "dialogue": turns})
    if (len(scenes) != 18 or [s["number"] for s in scenes] != list(range(1, 19))
            or scenes[0]["start"] != 0 or scenes[-1]["end"] != 420
            or any(s["start"] >= s["end"] or not s["dialogue"] for s in scenes)
            or any(one["end"] != two["start"] for one, two in zip(scenes, scenes[1:]))):
        raise ValueError("Expected 18 ordered, contiguous, non-empty scenes from 00:00 to 07:00.")
    if [t["sourceLine"] for s in scenes for t in s["dialogue"]] != re.findall(r"^(- .+)$", script, re.M):
        raise ValueError("Dialogue was lost during parsing.")
    return {"id": "episode-001", "title": script.splitlines()[0], "language": "vi", "source": "script.md",
            "sha256": hashlib.sha256(raw).hexdigest(), "durationSeconds": 420, "cast": VOICES, "scenes": scenes}


def rhubarb(item, binary):
    path = ROOT / item["audio"]
    target = WORK / "cues" / (item["sha256"] + ".json")
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.is_file():
        scratch = target.with_suffix(f".{item['id']}.json")
        try:
            subprocess.run([str(binary), "-q", "--threads", "1", "-r", "phonetic", "-f", "json", "-o", str(scratch), str(path)], check=True)
            info = read_json(scratch)
            if not any(cue["value"] != "X" for cue in info["mouthCues"]):
                raise ValueError(f"No speech cues detected for {item['id']}")
            write_json(target, info)
        finally:
            scratch.unlink(missing_ok=True)
    item["mouth"] = read_json(target)["mouthCues"]
    return item


def speech(plan):
    from vieneu import Vieneu

    binary = Path(os.environ.get("RHUBARB_BIN", ROOT / ".cache/animation-tools/Rhubarb-Lip-Sync-1.14.0-macOS/rhubarb"))
    if not binary.is_file():
        candidate = shutil.which(str(binary.name))
        if not candidate:
            raise FileNotFoundError("Rhubarb is required. Set RHUBARB_BIN or install it in the animation tool cache.")
        binary = Path(candidate)
    evaluator = Evaluator()
    engine = Vieneu(mode="v3turbo", backend="onnx", threads=3)
    providers = {}
    for profile in VOICES.values():
        provider = VieNeuProvider({"voiceId": profile["preset"], "mode": "v3turbo"})
        provider.engine = engine
        providers[profile["id"]] = provider
    jobs = []
    cached = {}
    prepared = WORK / "speech.json"
    if prepared.is_file():
        previous = read_json(prepared)
        if previous["sourceSha256"] == plan["sha256"]:
            cached = {(old["turn"], old["actor"], old["text"]): old for old in previous["lines"]
                      if old["objective"]["cer"] <= .24}
    index = 0
    with ThreadPoolExecutor(max_workers=3) as worker:
        for scene in plan["scenes"]:
            for turn in scene["dialogue"]:
                for n, phrase in enumerate(turn["phrases"]):
                    expected = normalize(phrase, "southern", {"Alo": "a lô"})
                    for actor in turn["actors"]:
                        index += 1
                        item_id = f"{turn['id']}-p{n+1:02}-{actor}"
                        before = cached.get((turn["id"], actor, phrase))
                        if before and before["speech"] == expected:
                            jobs.append(worker.submit(rhubarb, {**before, "id": item_id, "part": n}, binary))
                            continue
                        alternatives = []
                        for attempt, temperature in enumerate([.72, .64, .81, .57, .85]):
                            req = Request(expected, turn["rate"] * (1 - .035 * attempt), 4100 + index * 5 + attempt,
                                          temperature)
                            audio, meta = providers[actor].render(req)
                            measured = evaluator.measure(audio, expected, "southern")
                            score = measured["cer"] + .35 * len(measured["artifactFlags"])
                            alternatives.append((score, audio, meta, measured))
                            if score <= .16:
                                break
                        _, audio, meta, measured = min(alternatives, key=lambda row: row[0])
                        item = {"id": item_id, "turn": turn["id"], "scene": scene["id"],
                                "actor": actor, "part": n, "text": phrase, "speech": expected,
                                "audio": str(audio.relative_to(ROOT)), "sha256": meta["sha256"],
                                "seconds": meta["seconds"], "voice": next(p["preset"] for p in VOICES.values() if p["id"] == actor),
                                "takes": len(alternatives), "provisionalSelection": True,
                                "objective": {"asr": measured["transcript"], "wer": measured["wer"], "cer": measured["cer"],
                                              "flags": measured["artifactFlags"]}}
                        jobs.append(worker.submit(rhubarb, item, binary))
                        print(f"[VOICE] {item['id']} {item['seconds']:.2f}s CER={measured['cer']:.2f}", flush=True)
        completed = [job.result() for job in jobs]
    write_json(WORK / "speech.json", {"sourceSha256": plan["sha256"], "asr": evaluator.name, "lines": completed})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--script-only", action="store_true")
    args = parser.parse_args()
    plan = ingest()
    write_json(WORK / "script-plan.json", plan)
    print(f"[SCRIPT] {len(plan['scenes'])} scenes, {sum(len(s['dialogue']) for s in plan['scenes'])} complete script turns", flush=True)
    if not args.script_only:
        speech(plan)


if __name__ == "__main__":
    main()
