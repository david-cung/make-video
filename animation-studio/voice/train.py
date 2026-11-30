"""Export reviewed datasets and run the published local GPU trainers when authorized."""
import argparse
import os
from pathlib import Path
import re
import shlex
import shutil
import tempfile

from audio import ROOT, authorized, digest, key, read_json, run, samples, write_json
from dataset import SPLITS, validate
from evaluation import Evaluator
from language import normalize
from providers import Request, provider_for, reference_for
from vieneu_training import adapted_trainer


def within(path, parent):
    if not path.resolve().is_relative_to(parent.resolve()):
        raise ValueError(f"Expected {path} to be within {parent}")
    return path


def package(manifest, directory):
    target = manifest["target"]
    final = directory / "metadata" / (target + "-export-" + key(manifest)[:12])
    if final.is_dir():
        for name in SPLITS:
            parent = final / name
            expected = manifest["splits"][name]
            if any(digest(parent / ("raw_audio" if target == "vieneu" else "wavs") / (row["id"] + ".wav"))
                   != row["sha256"] for row in expected):
                raise ValueError(f"Exported audio has changed: {parent}")
            if (parent / "metadata.csv").read_text() != metadata(expected, target):
                raise ValueError(f"Exported transcript has changed: {parent}")
        return final
    with tempfile.TemporaryDirectory(dir=final.parent) as folder:
        temporary = Path(folder) / "dataset"
        for name in SPLITS:
            rows = manifest["splits"][name]
            parent = temporary / name
            audio = parent / ("raw_audio" if target == "vieneu" else "wavs")
            audio.mkdir(parents=True)
            for row in rows:
                shutil.copy2(directory / row["audio"], audio / (row["id"] + ".wav"))
            (parent / "metadata.csv").write_text(metadata(rows, target), encoding="utf-8")
        temporary.rename(final)
    return final


def metadata(rows, target):
    if target == "f5":
        return "audio_name|text\n" + "".join(f"wavs/{row['id']}.wav|{row['text'].casefold()}\n" for row in rows)
    return "".join(f"{row['id']}.wav|{row['text']}\n" for row in rows)


def model_rights(config):
    weights, vocab = Path(config["baseCheckpoint"]).resolve(), Path(config["vocab"]).resolve()
    rights = config["baseRights"]
    if (rights.get("sha256") != digest(weights) or not rights.get("source") or not rights.get("license")
            or rights.get("allowsTraining") is not True or rights.get("vocabSha256") != digest(vocab)):
        raise ValueError("A reviewed license and matching checkpoint and vocabulary hashes are required.")
    return weights, vocab


def python_command(config, target, upstream):
    if config.get("python"):
        return shlex.split(config["python"])
    return ["uv", "run", "--project", str(upstream), "python"] if target == "vieneu" else ["python"]


def command_plan(manifest, manifest_file, directory, upstream, config, action, exported, resume):
    name = config["run"]
    if not re.fullmatch(r"[a-z][a-z0-9-]{0,63}", name):
        raise ValueError("Use a lowercase slug as the run ID.")
    checkpoints = directory / "checkpoints"
    target = manifest["target"]
    py = python_command(config, target, upstream)
    run_dir = checkpoints / name
    if target == "vieneu":
        base = config.get("base", "pnnbao-ump/VieNeu-TTS-v3-Turbo")
        tensors = run_dir / "features"
        prepare = []
        for split in SPLITS:
            destination = tensors / (split + ".parquet")
            prepare.append([*py, upstream / "finetune/prepare_dataset.py", "--dataset-dir", exported / split,
                            "--out", destination, "--base", base])
        train = [*py, upstream / "finetune/.studio_train_lora.py", "--base", base, "--data", tensors / "train.parquet",
                 "--run", name, "--output-dir", checkpoints, "--max-steps", config.get("maxSteps", 150),
                 "--save-every", config.get("saveEvery", 25), "--eval-every", config.get("evalEvery", 25),
                 "--num-workers", config.get("workers", 2), "--grad-checkpoint"]
        chosen = Path(config.get("adapter", run_dir / "adapter")).resolve()
        anchor, _ = authorized(manifest["speakerAnchor"], "training")
        merge = [[*py, upstream / "finetune/merge_lora.py", "--base", base, "--adapter", chosen, "--out", run_dir / "merged"],
                 [*py, upstream / "finetune/make_voice.py", "--audio", anchor, "--name", config["voiceId"], "--out", run_dir / "merged"]]
        actions = {"prepare": prepare, "train": [train], "resume": [train], "export": merge}
        environment = {"VOICE_VALIDATION_PARQUET": str(tensors / "validation.parquet")}
        if action in {"train", "resume"}:
            paths = [tensors / (s + ".parquet") for s in SPLITS]
            environment["VOICE_TRAINING_IDENTITY"] = key([digest(manifest_file), config, [digest(p) if p.exists() else None for p in paths]])
            if action == "resume":
                if not resume:
                    raise ValueError("VieNeu resume requires --checkpoint with a local state directory.")
                local = within(resume, run_dir)
                if not (local / "resume.pt").is_file() or not (local / "adapter_model.safetensors").is_file():
                    raise ValueError("VieNeu resume requires both the adapter and optimizer state.")
                environment["VOICE_RESUME_CHECKPOINT"] = str(local.resolve())
        return actions[action], environment, run_dir
    checkpoint, vocab = model_rights(config)
    train_name = "studio-" + name
    native_data = upstream / "data" / train_name
    # The fork reads this preserved vocabulary as an existence gate during feature prep.
    prepare = [[*py, "src/f5_tts/train/datasets/prepare_csv_wavs.py", exported / "train", native_data,
                "--workers", config.get("workers", 2)]]
    train = [[*py, "src/f5_tts/train/finetune_cli.py", "--exp_name", "F5TTS_Base", "--dataset_name", train_name,
              "--tokenizer", "char", "--finetune", "--pretrain", checkpoint, "--epochs", config.get("epochs", 2),
              "--learning_rate", config.get("learningRate", 1e-5), "--batch_size_per_gpu", config.get("batchFrames", 2500),
              "--num_warmup_updates", config.get("warmupUpdates", 30),
              "--save_per_updates", config.get("saveEvery", 50), "--last_per_updates", config.get("saveEvery", 50)]]
    if action == "prepare":
        if checkpoint.parent == native_data:
            raise ValueError("Pretrained weights must be stored separately from generated data.")
        tokens = set(vocab.read_text(encoding="utf-8").splitlines())
        missing = set("".join(row["text"].casefold() for row in manifest["splits"]["train"])) - tokens
        if missing:
            raise ValueError(f"Characters missing from existing checkpoint vocab: {''.join(sorted(missing))!r}. Normalize or use the upstream matching embedding expansion.")
    return {"prepare": prepare, "train": train, "resume": train, "export": []}[action], {}, run_dir


def gpu(python, upstream):
    run(*python, "-c", "import torch; assert torch.cuda.is_available(), 'CUDA GPU required'", cwd=upstream)


def check_prepared(directory, manifest, names):
    path = directory / "studio-prepared.json"
    if not path.is_file():
        raise ValueError("Run prepare with the reviewed dataset before training.")
    record = read_json(path)
    if record["manifest"] != key(manifest) or record["files"] != {name: digest(directory / name) for name in names}:
        raise ValueError("Prepared data no longer matches the reviewed manifest.")


def execute(args, manifest, config, upstream, cwd, commands, env, destination):
    target, name, action = manifest["target"], config["run"], args.action
    upstream_env = {**os.environ, **env, "WANDB_MODE": "disabled"}
    python = python_command(config, target, upstream)
    if action in {"train", "resume"}:
        gpu(python, cwd)
    if target == "vieneu":
        feature_dir = destination / "features"
        if action == "prepare":
            feature_dir.mkdir(parents=True, exist_ok=True)
        if action in {"train", "resume"}:
            check_prepared(feature_dir, manifest, [f"{s}.parquet" for s in SPLITS])
            if action == "train" and (destination / "train_args.json").exists():
                raise ValueError("Run already exists. Choose resume or a new run ID.")
            upstream_log = upstream / "finetune/.studio_train_lora.py"
            adapted_trainer(upstream / "finetune/train_lora.py", upstream_log)
        if action == "export" and (destination / "merged").exists():
            raise ValueError("Merged checkpoint already exists.")
    else:
        checkpoint, vocab = model_rights(config)
        native_train = upstream / "data" / f"studio-{name}"
        native_checkpoints = upstream / "ckpts" / f"studio-{name}"
        if action == "prepare":
            native_train.mkdir(parents=True, exist_ok=True)
            required = upstream / "data/your_training_dataset/vocab.txt"
            required.parent.mkdir(parents=True, exist_ok=True)
            if required.exists() and digest(required) != digest(vocab):
                raise ValueError(f"F5 checkout already uses another vocabulary: {required}")
            if not required.exists():
                shutil.copy2(vocab, required)
            shutil.copy2(vocab, native_train / "vocab.txt")
        if action in {"train", "resume"}:
            check_prepared(native_train, manifest, ["raw.arrow", "duration.json", "vocab.txt"])
            if digest(native_train / "vocab.txt") != digest(vocab):
                raise ValueError("Run prepare with the matching checkpoint vocab.")
            state = native_checkpoints / "studio-run.json"
            identity = key([manifest, config, digest(checkpoint), digest(vocab)])
            if action == "train":
                if native_checkpoints.exists() and any(native_checkpoints.iterdir()):
                    raise ValueError("Use resume or a new run name.")
                write_json(state, {"identity": identity})
            elif (not state.is_file() or read_json(state)["identity"] != identity or
                  not any(native_checkpoints.glob("model_*.pt"))):
                raise ValueError("No matching native F5 resumable checkpoint.")
        if action == "export":
            checkpoint_name = config.get("exportCheckpoint", "model_last.pt")
            selected = within(native_checkpoints / checkpoint_name, native_checkpoints)
            if not re.fullmatch(r"model_(?:last|[0-9]+)\.pt", selected.name) or not selected.is_file():
                raise ValueError("Export a trained F5 model checkpoint.")
            if (destination / "f5-export").exists():
                raise ValueError("F5 export already exists.")
            destination.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=destination) as folder:
                artifact = Path(folder) / "f5-export"
                artifact.mkdir()
                shutil.copy2(selected, artifact / "model.pt")
                shutil.copy2(vocab, artifact / "vocab.txt")
                write_json(artifact / "provenance.json", {"base": config["baseRights"], "trainManifest": key(manifest),
                                                           "modelSha256": digest(artifact / "model.pt")})
                artifact.rename(destination / artifact.name)
    for cmd in commands:
        run(*cmd, cwd=cwd, env=upstream_env)
    if action == "prepare":
        # Never start training after an upstream reader silently skipped a reviewed row.
        for split in (SPLITS if target == "vieneu" else ("train",)):
            if target == "vieneu":
                run(*python, "-c", "import sys,pyarrow.parquet as p; assert p.ParquetFile(sys.argv[1]).metadata.num_rows == int(sys.argv[2])",
                    feature_dir / f"{split}.parquet", len(manifest["splits"][split]), cwd=cwd, env=upstream_env)
            else:
                if len(read_json(native_train / "duration.json")["duration"]) != len(manifest["splits"][split]):
                    raise ValueError("F5 preparation dropped reviewed audio rows.")
        prepared = feature_dir if target == "vieneu" else native_train
        paths = ([prepared / f"{split}.parquet" for split in SPLITS] if target == "vieneu" else
                 [prepared / "raw.arrow", prepared / "duration.json", prepared / "vocab.txt"])
        write_json(prepared / "studio-prepared.json",
                   {"manifest": key(manifest), "files": {path.name: digest(path) for path in paths}})


def held_out(manifest, directory, profile_path, output):
    profile = read_json(profile_path)
    if profile["characterId"] != manifest["characterId"] or profile["provider"] != manifest["target"]:
        raise ValueError("Use the held-out character's Vietnamese profile and matching provider.")
    engine = provider_for(profile)
    evaluator = Evaluator()
    anchor, _ = authorized(manifest["speakerAnchor"], "training")
    feature = evaluator.feature(samples(anchor, 16000))
    rows = []
    for part in ("validation", "test"):
        for clip in manifest["splits"][part]:
            reference = reference_for(profile, clip["emotion"])
            if reference and (reference[0].is_relative_to(directory / "clean") or
                              digest(reference[0]) in {item["sourceSha256"] for item in manifest["splits"][part]}):
                raise ValueError("Evaluation reference must be from a separate recording.")
            phrase = normalize(clip["text"], clip["dialect"], profile.get("pronunciation"))
            path, info = engine.render(Request(phrase, profile["rate"], 1040), reference)
            metrics = evaluator.measure(path, phrase, clip["dialect"], feature)
            rows.append({"split": part, "id": clip["id"], "expected": phrase, "wav": str(path), **info, **metrics})
    write_json(output, {"status": "awaiting-human-listening", "rows": rows})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "train", "resume", "export", "held-out"))
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--upstream", type=Path)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--profile", type=Path)
    parser.add_argument("--checkpoint", type=Path)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    directory = args.manifest.resolve().parent.parent
    manifest = validate(args.manifest, directory)
    if args.action == "held-out":
        if not args.profile:
            parser.error("--profile is required for held-out.")
        held_out(manifest, directory, args.profile, directory / "metadata" / "held-out-results.json")
        return
    if not args.upstream or not args.config:
        parser.error("--upstream and --config are required.")
    upstream = args.upstream.resolve()
    config = read_json(args.config)
    commit = run("git", "-C", upstream, "rev-parse", "HEAD", capture_output=True, text=True).stdout.strip()
    tracked = run("git", "-C", upstream, "status", "--porcelain", "--untracked-files=no",
                  capture_output=True, text=True).stdout
    if commit != config["upstreamRevision"] or tracked:
        raise ValueError("Use the reviewed upstream revision with clean tracked source files.")
    exported = package(manifest, directory)
    commands, environment, destination = command_plan(manifest, args.manifest, directory, upstream, config,
                                                       args.action, exported, args.checkpoint)
    cwd = directory if manifest["target"] == "vieneu" else upstream
    plan_path = directory / "metadata" / f"{config['run']}-{args.action}.json"
    write_json(plan_path, {"commands": [list(map(str, cmd)) for cmd in commands], "upstream": str(upstream),
                           "cwd": str(cwd), "environment": environment, "dataset": str(exported), "output": str(destination)})
    print(f"Validated local plan: {plan_path}", flush=True)
    if args.execute:
        execute(args, manifest, config, upstream, cwd, commands, environment, destination)


if __name__ == "__main__":
    main()
