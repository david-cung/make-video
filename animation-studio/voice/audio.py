"""Local PCM conversion, validation, and waveform measurements."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import wave

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / ".cache/voice"
PUBLIC = ROOT / "public/animation-runs/expressive-voice"


def run(*args, **kwargs):
    return subprocess.run([str(a) for a in args], check=True, **kwargs)


def ffmpeg(*args, **kwargs):
    return run(os.environ.get("FFMPEG", "ffmpeg"), "-nostdin", "-v", "error", *args, **kwargs)


def duration(path):
    value = float(run(os.environ.get("FFPROBE", "ffprobe"), "-v", "error", "-show_entries",
                      "format=duration", "-of", "csv=p=0", path, capture_output=True, text=True).stdout)
    if not np.isfinite(value) or not 0.1 <= value:
        raise ValueError(f"Invalid duration {value}: {path}")
    return value


def samples(path, rate):
    data = ffmpeg("-i", path, "-vn", "-ac", 1, "-ar", rate, "-f", "f32le", "-",
                  capture_output=True).stdout
    return np.frombuffer(data, dtype="<f4").copy()


def wave_write(path, data, rate):
    data = np.asarray(data).squeeze()
    if data.ndim != 1 or len(data) < rate // 10 or not np.isfinite(data).all() or np.max(np.abs(data)) < .001:
        raise ValueError(f"No usable speech for {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(suffix=".wav", dir=path.parent)
    os.close(fd)
    try:
        with wave.open(temp, "wb") as out:
            out.setparams((1, 2, rate, 0, "NONE", "not compressed"))
            out.writeframes(np.rint(np.clip(data, -1, 1) * 32767).astype("<i2").tobytes())
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def key(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def metrics(path):
    x = samples(path, 16_000)
    blocks = x[:len(x) // 320 * 320].reshape(-1, 320)
    power = np.sqrt(np.mean(blocks**2, axis=1))
    active = np.flatnonzero(power > max(.002, power.max() * .043))
    gaps = np.diff(active) if len(active) > 1 else [0]
    quiet = float(np.quantile(power, .1))
    loud = float(np.quantile(power, .9))
    return {"duration": duration(path), "peak": round(float(np.max(np.abs(x))), 5),
            "clippedFraction": round(float(np.mean(np.abs(x) > .995)), 6),
            "internalSilenceMs": int(max(0, max(gaps) - 1) * 20),
            "tailSilenceMs": int((len(power) - 1 - active[-1]) * 20) if len(active) else None,
            "percentileContrastDb": round(20 * np.log10((loud + 1e-6) / (quiet + 1e-6)), 2)}


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as f:
        temporary = Path(f.name)
        try:
            f.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
            f.flush()
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def authorized(asset, purpose):
    """Reference must carry a checked local ledger and match the authorized bytes."""
    path = (ROOT / asset["path"]).resolve()
    ledger = (ROOT / asset["ledger"]).resolve()
    entry = read_json(ledger)
    if (not path.is_file() or entry.get("sha256") != digest(path) or entry.get("consentVerified") is not True
            or not entry.get("speaker") or not entry.get("rightsRecord") or purpose not in entry.get("allowedUses", [])):
        raise ValueError(f"Missing or mismatched explicit {purpose} authorization for {path}")
    return path, entry
