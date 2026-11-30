"""Objective audio signals and opt-in blind listener forms."""
import os
from pathlib import Path
import re

import numpy as np

from audio import CACHE, metrics, samples
from language import normalize


def edits(a, b):
    row = list(range(len(b) + 1))
    for i, left in enumerate(a, 1):
        next_row = [i]
        for j, right in enumerate(b, 1):
            next_row.append(min(row[j] + 1, next_row[-1] + 1, row[j - 1] + (left != right)))
        row = next_row
    return row[-1]


def words(text, dialect):
    return re.findall(r"[^\W_]+", normalize(text, dialect).casefold(), flags=re.UNICODE)


class Evaluator:
    def __init__(self, model_dir=None, speaker_model=None):
        import sherpa_onnx
        model_dir = Path(model_dir or os.environ.get("VOICE_WHISPER_DIR", CACHE / "models/sherpa-onnx-whisper-base"))
        tokens = list(model_dir.glob("*-tokens.txt"))
        if len(tokens) != 1 or ".en-" in tokens[0].name:
            raise ValueError("Install a multilingual Sherpa-ONNX Whisper model.")
        prefix = tokens[0].name.removesuffix("-tokens.txt")
        self.name = f"Whisper {prefix} multilingual INT8, language vi"
        speaker_model = speaker_model or CACHE / "models/wespeaker_en_voxceleb_resnet34.onnx"
        self.whisper = sherpa_onnx.OfflineRecognizer.from_whisper(
            str(model_dir / f"{prefix}-encoder.int8.onnx"), str(model_dir / f"{prefix}-decoder.int8.onnx"),
            str(tokens[0]), language="vi", num_threads=2)
        self.embedding = None
        if speaker_model.is_file():
            config = sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(speaker_model), num_threads=2)
            self.embedding = sherpa_onnx.SpeakerEmbeddingExtractor(config)

    def transcribe(self, x, language="vi"):
        stream = self.whisper.create_stream()
        stream.set_option("language", language)
        stream.set_option("max_tokens_per_second", "12")
        stream.accept_waveform(16_000, x)
        self.whisper.decode_stream(stream)
        return stream.result.text.strip()

    def feature(self, x):
        if self.embedding is None:
            return None
        stream = self.embedding.create_stream()
        stream.accept_waveform(16_000, x)
        stream.input_finished()
        if not self.embedding.is_ready(stream):
            return None
        v = np.asarray(self.embedding.compute(stream))
        norm = np.linalg.norm(v)
        return v / norm if norm else None

    def measure(self, path, text, dialect, anchor=None):
        x = samples(path, 16_000)
        transcript = self.transcribe(x)
        expected, actual = words(text, dialect), words(transcript, dialect)
        chars, heard_chars = "".join(expected), "".join(actual)
        vector = self.feature(x) if anchor is not None else None
        word_errors, char_errors = edits(expected, actual), edits(chars, heard_chars)
        signal = metrics(path)
        return {**signal, "transcript": transcript, "wordErrors": word_errors, "charErrors": char_errors,
                "referenceWords": len(expected), "referenceChars": len(chars),
                "wer": round(word_errors / max(1, len(expected)), 4),
                "cer": round(char_errors / max(1, len(chars)), 4),
                "speakerCosine": round(float(anchor @ vector), 4) if vector is not None else None,
                "artifactFlags": [label for test, label in (
                    (signal["clippedFraction"] > .001, "possible-clipping"),
                    (signal["internalSilenceMs"] > 900, "long-internal-gap"),
                    (signal["peak"] < .035, "low-peak")) if test]}
