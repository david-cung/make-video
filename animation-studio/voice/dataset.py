"""Build consent-verified, speaker/session-separated voice training manifests."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import re

import numpy as np

from audio import CACHE, ROOT, authorized, digest, metrics, read_json, samples, wave_write, write_json
from evaluation import Evaluator, words

EMOTIONS = {"neutral", "happy", "angry", "confused", "sarcastic", "surprised", "sad", "whispering", "excited"}
SPLITS = ("train", "validation", "test")
RATES = {"vieneu": 48_000, "f5": 24_000}


class Silero:
    def __init__(self, model):
        from onnxruntime import InferenceSession, SessionOptions
        options = SessionOptions()
        options.intra_op_num_threads = 1
        self.session = InferenceSession(str(model), sess_options=options, providers=["CPUExecutionProvider"])

    def segments(self, x):
        state = np.zeros((2, 1, 128), dtype=np.float32)
        context = np.zeros(64, dtype=np.float32)
        start, last, segments = None, 0, []
        for at in range(0, len(x), 512):
            chunk = np.pad(x[at:at + 512], (0, max(0, at + 512 - len(x))))
            frame = np.concatenate((context, chunk)).reshape(1, -1)
            prob, state = self.session.run(None, {"input": frame, "state": state, "sr": np.array(16000, dtype=np.int64)})
            context = chunk[-64:]
            if prob.item() >= .5:
                start = at if start is None else start
                last = at + 512
            elif start is not None and at - last >= 7200:
                if last - start >= 3200:
                    segments.append((max(0, start - 2400), min(len(x), last + 3200)))
                start = None
        if start is not None and last - start >= 3200:
            segments.append((max(0, start - 2400), min(len(x), last + 3200)))
        return segments


def character_path(character, base):
    if not re.fullmatch(r"[a-z][a-z0-9-]{0,63}", character):
        raise ValueError("Character IDs must be lowercase slugs.")
    directory = base.resolve() / character
    for role in ("raw", "clean", "metadata", "references", "checkpoints"):
        (directory / role).mkdir(parents=True, exist_ok=True)
    return directory


def fingerprint(audio):
    import librosa
    mel = librosa.feature.mfcc(y=audio, sr=16000, n_mfcc=14, n_fft=512, hop_length=160)[1:]
    at = np.linspace(0, mel.shape[1] - 1, 48)
    profile = np.vstack([np.interp(at, np.arange(len(row)), row) for row in mel])
    v = (profile - profile.mean(axis=1, keepdims=True)).reshape(-1)
    return v / max(1e-9, np.linalg.norm(v))


def build(directory, sources, corrections, target, evaluator, vad, anchor, speaker_min):
    sha_seen, fingerprints, rows = set(), [], []
    rate = RATES[target]
    for source in sources:
        recording, approval = authorized(source, "training")
        if not recording.is_relative_to((directory / "raw").resolve()) or approval["speaker"] != directory.name:
            raise ValueError(f"Recording is outside this character's raw directory or its speaker differs: {recording}")
        dialect, group, emotion = source["dialect"], source["sessionId"], source["emotion"]
        if dialect not in {"southern", "northern", "central"} or not group or emotion not in EMOTIONS:
            raise ValueError(f"Missing dialect, session or emotion: {recording}")
        if approval["sha256"] in sha_seen:
            print(f"Exact original duplicate skipped: {recording.name}")
            continue
        sha_seen.add(approval["sha256"])
        analysis = samples(recording, 16_000)
        master = samples(recording, rate)
        segments = vad.segments(analysis)
        if not segments:
            raise ValueError(f"No speech detected in {recording.name}. Review the recording manually.")
        for start, end in segments:
            seconds = (end - start) / 16000
            clip_id = f"{approval['sha256'][:20]}-{start}-{end}"
            if not (3 if target == "vieneu" else 1) <= seconds <= (15 if target == "vieneu" else 24):
                rows.append({"id": clip_id, "source": recording.name, "seconds": seconds,
                             "status": "edit-source-segmentation"})
                continue
            clip = analysis[start:end]
            feature = fingerprint(clip)
            duplicated = next((other_id for other_id, before, length in fingerprints
                               if abs(seconds - length) < .36 and float(feature @ before) > .965), None)
            if duplicated:
                rows.append({"id": clip_id, "source": recording.name, "duplicateOf": duplicated, "status": "duplicate"})
                continue
            fingerprints.append((clip_id, feature, seconds))
            output = directory / "clean" / target / (clip_id + ".wav")
            wave_write(output, master[round(start * rate / 16000):round(end * rate / 16000)], rate)
            quality = metrics(output)
            raw_peak = float(np.max(np.abs(clip)))
            flags = [label for test, label in ((raw_peak > .995 or quality["clippedFraction"] > .001, "check-clipping"),
                     (quality["percentileContrastDb"] < 14, "check-background-or-reverb"),
                     (quality["peak"] < .035, "check-low-level")) if test]
            vector = evaluator.feature(clip)
            cosine = float(vector @ anchor) if vector is not None and anchor is not None else None
            if cosine is None or cosine < speaker_min:
                flags.append("check-speaker")
            review = corrections.get(clip_id, {})
            text = " ".join(review.get("text", "").strip().split())
            label = review.get("emotion", emotion)
            valid = bool(len(words(text, dialect)) >= 3 and "|" not in text and label in EMOTIONS and
                         review.get("speakerVerified") is True and review.get("qualityApproved") is True and review.get("reviewer"))
            rows.append({"id": clip_id, "source": recording.name, "sourceSha256": approval["sha256"],
                         "authorization": source, "sessionId": group, "audio": str(output.relative_to(directory)),
                         "sha256": digest(output), "sampleRate": rate, "seconds": seconds, "text": text,
                         "speechDraft": evaluator.transcribe(clip), "speaker": approval["speaker"], "emotion": label,
                         "dialect": dialect, "speakerCosine": cosine, "consentVerified": True,
                         "review": review, "flags": flags, "status": "approved" if valid else "review"})
    return rows


def split(rows, preferred):
    grouped = defaultdict(list)
    for row in rows:
        if row["status"] == "approved":
            grouped[row["sessionId"]].append(row)
    if any(value not in SPLITS for value in preferred.values()):
        raise ValueError("Invalid requested split.")
    result = {name: [] for name in SPLITS}
    # Keep all clips from an original recording session in one split.
    order = sorted(grouped, key=lambda group: digest_string(group))
    ratio = {"train": .80, "validation": .10, "test": .10}
    total = sum(map(len, grouped.values()))
    for group in order:
        if group in preferred:
            result[preferred[group]].extend(grouped[group])
    pending = [group for group in order if group not in preferred]
    for name in ("test", "validation", "train"):
        if not result[name] and pending:
            result[name].extend(grouped[pending.pop(0)])
    for group in pending:
        name = max(SPLITS, key=lambda value: total * ratio[value] - len(result[value]))
        result[name].extend(grouped[group])
    return result


def digest_string(value):
    from hashlib import sha256
    return sha256(value.encode()).hexdigest()


def validate(manifest_path, directory):
    manifest = read_json(manifest_path)
    if (not manifest["trainReady"] or not all(manifest["splits"].get(s) for s in SPLITS)
            or manifest["characterId"] != directory.name):
        raise ValueError("Training requires three disjoint reviewed splits and verified consent.")
    groups, recordings, audio, utterances = {}, {}, set(), {}
    for name in SPLITS:
        for row in manifest["splits"][name]:
            source, ledger = authorized(row["authorization"], "training")
            path = (directory / row["audio"]).resolve()
            transcript = tuple(words(row["text"], row["dialect"]))
            if (source.name != row["source"] or ledger["sha256"] != row["sourceSha256"]
                    or ledger["speaker"] != directory.name or row["status"] != "approved"
                    or row["review"].get("speakerVerified") is not True or not row["review"].get("reviewer")
                    or row["review"].get("qualityApproved") is not True or not transcript
                    or not path.is_relative_to((directory / "clean").resolve()) or digest(path) != row["sha256"]
                    or row["sha256"] in audio or groups.setdefault(row["sessionId"], name) != name
                    or recordings.setdefault(row["sourceSha256"], name) != name
                    or utterances.setdefault(transcript, name) != name):
                raise ValueError(f"Unsafe, stale or overlapping dataset row: {row['id']}")
            audio.add(row["sha256"])
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("character")
    parser.add_argument("--base", type=Path, default=ROOT / "data/voices")
    parser.add_argument("--target", required=True, choices=RATES)
    parser.add_argument("--sources", type=Path, required=True)
    parser.add_argument("--corrections", type=Path)
    parser.add_argument("--silero", type=Path, default=CACHE / "models/silero_vad.onnx")
    parser.add_argument("--speaker-min", type=float, default=.5, help="Flag only. Identity requires a human review.")
    args = parser.parse_args()
    directory = character_path(args.character, args.base)
    plan = read_json(args.sources)
    if not plan.get("recordings"):
        parser.error("No authorized recordings. Training has not started.")
    reference, entry = authorized(plan["speakerAnchor"], "training")
    if entry["speaker"] != args.character or not reference.is_relative_to((directory / "references").resolve()):
        parser.error("The speaker anchor must be a consent-verified file under this character's references.")
    if any(authorized(row, "training")[1]["sha256"] == entry["sha256"] for row in plan["recordings"]):
        parser.error("Use a speaker anchor recorded separately from the training sessions.")
    evaluator = Evaluator()
    corrections = read_json(args.corrections) if args.corrections else {}
    anchor = evaluator.feature(samples(reference, 16000))
    rows = build(directory, plan["recordings"], corrections, args.target, evaluator, Silero(args.silero), anchor, args.speaker_min)
    splits = split(rows, plan.get("sessionSplits", {}))
    manifest = {"version": 1, "characterId": args.character, "target": args.target, "sampleRate": RATES[args.target],
                "speakerAnchor": plan["speakerAnchor"], "splits": splits, "rows": rows,
                "trainReady": all(splits.values()) and all(row["status"] in {"approved", "duplicate"} for row in rows)}
    output = directory / "metadata" / (args.target + "-dataset.json")
    write_json(output, manifest)
    if manifest["trainReady"]:
        try:
            validate(output, directory)
        except ValueError:
            manifest["trainReady"] = False
            write_json(output, manifest)
            raise
    print(f"{output}: {dict(Counter(row['status'] for row in rows))}; trainReady={manifest['trainReady']}")


if __name__ == "__main__":
    main()
