"""Common local rendering adapters. No service endpoints are used."""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from importlib.metadata import version
import os
from pathlib import Path
import random
import tempfile
import time

import numpy as np

from audio import CACHE, ROOT, authorized, digest, duration, ffmpeg, key, run, samples, wave_write, write_json, read_json


@dataclass(frozen=True)
class Request:
    text: str
    rate: float
    seed: int
    temperature: float = .8
    pause_after: str = ""
    pause_ms: int = 0
    emphasis: str = ""

    def chunks(self):
        if not self.pause_after:
            return [(self.text, 0)]
        first, marker, last = self.text.partition(self.pause_after)
        if not marker or not last.strip():
            raise ValueError(f"Pause marker must precede more speech: {self.pause_after!r}")
        return [(first + marker, self.pause_ms), (last.strip(), 0)]


class Provider(ABC):
    rate = 48_000

    def __init__(self, config):
        self.config = config

    @abstractmethod
    def identity(self):
        ...

    @abstractmethod
    def infer(self, text, request, reference, speed):
        ...

    def render(self, request, reference=None):
        if not request.text.strip() or not .75 <= request.rate <= 1.35 or not 0 <= request.pause_ms <= 1200:
            raise ValueError("Invalid speech text, rate or pause.")
        if request.emphasis and request.emphasis.casefold() not in request.text.casefold():
            raise ValueError(f"Emphasis phrase is absent: {request.emphasis}")
        seed = request.seed
        path = CACHE / "takes" / (key([digest(__file__), self.identity(), self.config, request.__dict__,
                                      [digest(reference[0]), reference[1]] if reference else None]) + ".wav")
        metadata = path.with_suffix(".json")
        if path.is_file() and metadata.is_file():
            previous = read_json(metadata)
            if previous["sha256"] == digest(path):
                duration(path)
                return path, previous
        start = time.monotonic()
        np.random.seed(seed)
        random.seed(seed)
        pieces = []
        for chunk, silence in request.chunks():
            focus = request.emphasis and request.emphasis.casefold() in chunk.casefold()
            speed = request.rate * (.95 if focus else 1)
            pieces.append(self.infer(chunk.strip(), request, reference, speed))
            if silence:
                pieces.append(np.zeros(self.rate * silence // 1000, dtype=np.float32))
        wave_write(path, np.concatenate(pieces), self.rate)
        result = {"sha256": digest(path), "seconds": duration(path),
                  "generationSeconds": round(time.monotonic() - start, 3),
                  "provider": self.identity(), "request": request.__dict__}
        write_json(metadata, result)
        return path, result

    def batch(self, jobs):
        for name, request, reference in jobs:
            try:
                yield name, self.render(request, reference)
            except Exception as error:
                raise RuntimeError(f"Synthesis failed for {name} using {type(self).__name__}: {error}") from error


def resample(data, source_rate, target_rate, speed=1):
    with tempfile.TemporaryDirectory() as directory:
        source = Path(directory) / "native.wav"
        wave_write(source, data, source_rate)
        raw = ffmpeg("-i", source, "-af", f"atempo={speed:.5f}", "-ar", target_rate,
                     "-f", "f32le", "-", capture_output=True).stdout
        return np.frombuffer(raw, dtype="<f4").copy()


def model_identity(path):
    path = Path(path).resolve()
    if not path.exists():
        raise ValueError(f"Missing local model: {path}")
    if path.is_file():
        return [path.name, digest(path)]
    return [[str(child.relative_to(path)), digest(child)] for child in sorted(path.rglob("*")) if child.is_file()]


class VieNeuProvider(Provider):
    def __init__(self, config):
        super().__init__(config)
        self.mode = config.get("mode", "v3turbo")
        if self.mode not in {"v3turbo", "v3nano"}:
            raise ValueError(f"Unsupported VieNeu variant: {self.mode}")
        self.backend = config.get("backend", "pytorch" if config.get("loraCheckpoint") else "onnx")
        self.model = config.get("loraCheckpoint")
        if self.model and (self.mode != "v3turbo" or self.backend != "pytorch"):
            raise ValueError("A merged Turbo LoRA checkpoint requires the PyTorch backend.")
        self.engine = None
        self.checkpoint = model_identity(self.model) if self.model else None
        hub = Path(os.environ.get("HF_HOME", ROOT / ".cache/huggingface-vieneu")) / "hub"
        self.revisions = {p.parent.parent.name: p.read_text().strip()
                          for p in sorted(hub.glob("models--*/refs/main")) if "VieNeu" in str(p) or "MOSS" in str(p)}

    def identity(self):
        return {"mode": self.mode, "version": version("vieneu"), "backend": self.backend,
                "checkpoint": self.checkpoint, "hubRevisions": self.revisions}

    def infer(self, text, request, reference, speed):
        if self.engine is None:
            from vieneu import Vieneu
            options = {"backend": self.backend} if self.mode == "v3turbo" else {}
            if self.model:
                options.update(backbone_repo=str(Path(self.model).resolve()), model_subfolder=self.config.get("modelSubfolder", "update"),
                               device=self.config.get("device", "cuda"))
            self.engine = Vieneu(mode=self.mode, **options)
        options = {"voice": self.config["voiceId"]}
        if reference:
            if self.mode != "v3turbo" or self.model:
                raise ValueError("This reference adapter requires stock Turbo, without a merged LoRA.")
            options = {"ref_audio": str(reference[0])}
        available = {name for _, name in self.engine.list_preset_voices()}
        if not reference and options["voice"] not in available:
            raise ValueError(f"Unknown {self.mode} preset {options['voice']!r}")
        if self.mode == "v3turbo":
            options["temperature"] = request.temperature
        audio = self.engine.infer(text, **options)
        return resample(audio, self.engine.sample_rate, self.rate, speed)


class F5TTSProvider(Provider):
    def __init__(self, config):
        super().__init__(config)
        self.weights = model_identity(config["checkpoint"])
        self.vocab = model_identity(config["vocab"])
        self.vocoder = model_identity(config["vocoderPath"])
        self.executable = config.get("cli", "f5-tts_infer-cli")
        if "/" in self.executable:
            self.executable = str(Path(self.executable).resolve())
        if Path(config["vocoderPath"]).resolve().name != "vocos-mel-24khz":
            raise ValueError("The Vietnamese fork requires a directory called vocos-mel-24khz.")

    def identity(self):
        return {"mode": "f5-vi", "weights": self.weights, "vocab": self.vocab,
                "vocoder": self.vocoder, "cli": self.executable}

    def infer(self, text, request, reference, speed):
        if not reference or not reference[1].strip():
            raise ValueError("F5-TTS requires an authorized reference with a corrected transcript.")
        path, transcript = reference
        if duration(path) > 10:
            raise ValueError("Use an F5 reference clip of ten seconds or less.")
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "speech.wav"
            # Pin the Vietnamese fork's legacy architecture, vocab and local vocoder.
            env = {**os.environ, "HF_HUB_OFFLINE": "1"}
            (Path(folder) / "checkpoints").symlink_to(Path(self.config["vocoderPath"]).resolve().parent)
            work = Path(folder) / "work"
            work.mkdir()
            run(self.executable, "--model", self.config.get("model", "F5TTS_Base"),
                "--ckpt_file", Path(self.config["checkpoint"]).resolve(), "--vocab_file", Path(self.config["vocab"]).resolve(),
                "--vocoder_name", "vocos", "--load_vocoder_from_local",
                "--ref_audio", path, "--ref_text", transcript, "--gen_text", text,
                "--speed", str(speed), "--output_dir", folder, "--output_file", output.name,
                cwd=work, env=env)
            return samples(output, self.rate)


class KokoroProvider(Provider):
    def __init__(self, config):
        super().__init__(config)
        self.models = Path(config.get("modelDir", ROOT / ".cache/kokoro"))
        self.weights = [model_identity(self.models / name) for name in ("kokoro-v1.0.onnx", "voices-v1.0.bin")]
        self.engine = None

    def identity(self):
        return {"mode": "kokoro-82m", "version": version("kokoro-onnx"), "weights": self.weights}

    def infer(self, text, request, reference, speed):
        if reference or self.config.get("loraCheckpoint"):
            raise ValueError("Kokoro stock voice adapter supports neither cloning nor custom LoRA.")
        if self.engine is None:
            from kokoro_onnx import Kokoro
            self.engine = Kokoro(str(self.models / "kokoro-v1.0.onnx"), str(self.models / "voices-v1.0.bin"))
        audio, rate = self.engine.create(text, voice=self.config["voiceId"],
                                         lang=self.config["dialect"], speed=speed)
        return resample(audio, rate, self.rate)


def reference_for(profile, emotion):
    asset = profile["emotionReferences"].get(emotion) or profile["emotionReferences"].get("neutral") or profile["referenceAudio"]
    if asset:
        path, ledger = authorized(asset, "reference")
        if ledger["speaker"] != profile["characterId"]:
            raise ValueError("Reference speaker differs from the registered character speaker.")
        return path, asset.get("text", "")


def provider_for(profile):
    selected = profile["provider"]
    if (profile["language"] not in {"vi", "en"} or
            (profile["language"] == "en") != (selected == "kokoro")):
        raise ValueError("Use Kokoro for English and a Vietnamese provider for Vietnamese.")
    return {"vieneu": VieNeuProvider, "f5": F5TTSProvider, "kokoro": KokoroProvider}[selected](profile)
