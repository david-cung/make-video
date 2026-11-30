"""Measure the same stock prompts locally, with optional authorized comparison profiles."""
import argparse
import csv
from pathlib import Path
import random
import shutil

from audio import ROOT, read_json, samples, write_json
from evaluation import Evaluator
from language import normalize
from providers import Request, provider_for, reference_for
from produce import OUT, profiles


def aggregate(rows):
    return {"samples": len(rows), "wer": round(sum(x["wordErrors"] for x in rows) /
                                              max(1, sum(x["referenceWords"] for x in rows)), 4),
            "cer": round(sum(x["charErrors"] for x in rows) / max(1, sum(x["referenceChars"] for x in rows)), 4),
            "seconds": round(sum(x["duration"] for x in rows), 3),
            "generationSeconds": round(sum(x["generationSeconds"] for x in rows), 3),
            "flags": sum(bool(x["artifactFlags"]) for x in rows)}


def compare(items, methods, evaluator):
    rows, engines, anchors = [], {}, {}
    for label, profile_override in methods.items():
        for index, item in enumerate(items):
            if (label == "A-nano" and item["dialect"] == "central"):
                continue
            profile = {**item, "characterId": item["voiceId"], "language": "vi", "provider": "vieneu",
                       "emotionReferences": {}, "referenceAudio": None, **profile_override}
            if profile["dialect"] != item["dialect"]:
                continue
            voice = profile["voiceId"]
            if (label, voice) not in engines:
                engines[label, voice] = provider_for(profile.copy())
            provider = engines[label, voice]
            if (label, voice) not in anchors:
                path, _ = provider.render(Request("Bữa nay tui ghé quán nói chuyện với bạn một chút.", 1, 123),
                                          reference_for(profile, "neutral"))
                anchors[label, voice] = evaluator.feature(samples(path, 16_000))
            spoken = normalize(item["text"], item["dialect"], profile.get("pronunciation"))
            reference = reference_for(profile, item["emotion"])
            if profile_override["condition"] == "reference" and not reference:
                raise ValueError(f"{label} needs an authorized reference for {item['emotion']}.")
            requests = [("plain", spoken)]
            if label == "A-turbo" and item.get("cue"):
                requests.append(("experimental-cue", item["cue"] + " " + spoken))
            for kind, speech in requests:
                path, measured = provider.render(Request(speech, item.get("rate", 1), 400 + index), reference)
                signal = evaluator.measure(path, spoken, item["dialect"], anchors[label, voice])
                rows.append({"method": label, "kind": kind, "id": item["id"], "emotion": item["emotion"],
                             "voice": voice, "dialect": item["dialect"], "written": item["text"],
                             "expected": spoken, "cue": item.get("cue") if kind != "plain" else None,
                             "wav": str(path.relative_to(ROOT)), "model": measured["provider"],
                             "generationSeconds": measured["generationSeconds"], **signal})
            print(f"{label} {item['id']}: {rows[-1]['transcript']}", flush=True)
    return rows


def blind(rows, folder):
    wavs = folder / "wav"
    wavs.mkdir(parents=True, exist_ok=True)
    randomized = rows[:]
    random.Random(8238).shuffle(randomized)
    keys, forms = [], []
    for i, row in enumerate(randomized, 1):
        name = f"clip-{i:03}"
        shutil.copyfile(ROOT / row["wav"], wavs / f"{name}.wav")
        keys.append({"clip": name, "method": row["method"], "prompt": row["id"], "voice": row["voice"],
                     "kind": row["kind"], "intendedEmotion": row["emotion"]})
        forms.append([name, row["written"], row["dialect"], row["emotion"], "", "", "", "", "", ""])
    write_json(folder / "reviewer-key.json", keys)
    with (folder / "listener-form.csv").open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.writer(file)
        writer.writerow(["clip", "written", "expected accent", "intended delivery", "pronunciation (1-5)",
                         "naturalness (1-5)", "emotion (1-5)", "same character (1-5)",
                         "audible artifacts", "preferred take / notes"])
        writer.writerows(forms)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, default=ROOT / "animation-studio/configs/voice-benchmark.json")
    parser.add_argument("--comparisons", type=Path, help="Optional mapping from B-zero-shot, C-lora or D-f5 to a registered Vietnamese profile.")
    args = parser.parse_args()
    methods = {"A-nano": {"mode": "v3nano", "condition": "stock"},
               "A-turbo": {"mode": "v3turbo", "condition": "stock"}}
    unavailable = {"B-zero-shot": "No reviewed, authorized character reference recording.",
                   "C-lora": "No authorized training dataset or locally verified merged checkpoint.",
                   "D-f5": "No authorized native reference paired with a locally cleared Vietnamese checkpoint."}
    if args.comparisons:
        for label, profile in read_json(args.comparisons).items():
            if label not in unavailable:
                parser.error(f"Unknown comparison: {label}")
            profiles({"version": 1, "characters": [profile]})
            if label == "C-lora" and (profile["provider"] != "vieneu" or not profile.get("loraCheckpoint")):
                parser.error("C-lora requires a local merged VieNeu LoRA model.")
            if label == "B-zero-shot" and (profile["provider"] != "vieneu" or profile.get("loraCheckpoint")):
                parser.error("B-zero-shot requires stock VieNeu with an authorized reference.")
            if label == "D-f5" and profile["provider"] != "f5":
                parser.error("D-f5 requires the Vietnamese F5 provider.")
            methods[label] = {**profile, "condition": "merged" if label == "C-lora" else "reference"}
            unavailable.pop(label)
    evaluator = Evaluator()
    rows = compare(read_json(args.cases), methods, evaluator)
    common = set.intersection(*(set(row["id"] for row in rows if row["method"] == method and row["kind"] == "plain")
                                for method in methods))
    if not common:
        raise ValueError("The selected providers do not have a shared set of prompts. Supply matching dialect cases.")
    summary = {method: aggregate([row for row in rows if row["method"] == method and
                                  row["kind"] == "plain" and row["id"] in common]) for method in methods}
    blind(rows, OUT / "voice-listening")
    data = {"asr": evaluator.name, "speakerModel": "WeSpeaker ResNet34 VoxCeleb",
            "matchedPrompts": sorted(common), "results": summary, "objectiveRows": rows,
            "unavailable": {method: {"reason": reason, "metrics": None} for method, reason in unavailable.items()},
            "humanListening": {"status": "pending", "scores": None, "form": "output/voice-listening/listener-form.csv"}}
    write_json(OUT / "voice-benchmark.json", data)


if __name__ == "__main__":
    main()
