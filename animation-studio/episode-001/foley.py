"""Generate original neighborhood ambience and Foley at 48 kHz."""
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "voice"))
from audio import ROOT, wave_write

RATE = 48_000
OUT = ROOT / ".cache/episode-001/foley"
rng = np.random.default_rng(16001)


def time(seconds):
    return np.arange(round(seconds * RATE)) / RATE


def tone(t, start, finish=None):
    slope = ((finish or start) - start) / max(t[-1], .001)
    return np.sin(2 * np.pi * (start * t + slope * t**2 / 2))


def noise(t, saturation=1):
    return np.tanh(rng.normal(0, saturation, len(t)))


def decay(t, speed=16):
    return np.minimum(1, t * 125) * np.exp(-speed * t)


def put(x, layer, start):
    a = round(start * RATE)
    count = min(len(x) - a, len(layer))
    x[a:a + count] += layer[:count]


def sound(name, x):
    t = time(len(x) / RATE)
    x = x * np.clip(t / .009, 0, 1) * np.clip((t[-1] - t) / .032, 0, 1)
    wave_write(OUT / f"{name}.wav", x, RATE)


def impact(name, duration, frequency, pace, noise_gain=.08):
    t = time(duration)
    sound(name, (tone(t, frequency, frequency * .47) * .42 + noise(t) * noise_gain) * decay(t, pace))


def main():
    for name, length, frequency, pace in [
        ("tap", .22, 330, 26), ("bottle", .43, 480, 19), ("slam", .73, 116, 17),
        ("chair-click", .39, 625, 23), ("book", .38, 152, 25), ("ice", .48, 910, 14),
        ("speaker-click", .28, 246, 25), ("plop", .38, 180, 16),
    ]:
        impact(name, length, frequency, pace)
    for name, length, hz, end, gain in [
        ("boing", .8, 260, 105, .26), ("scooter-horn", .82, 530, 450, .23),
        ("whistle", .75, 1370, 1600, .26), ("ting", 1.4, 750, 747, .30),
        ("dog", .91, 172, 104, .36),
    ]:
        t = time(length)
        sound(name, (tone(t, hz, end) + .34 * tone(t, hz * 1.91, end * 1.9)) * gain * decay(t, 4.2 if name == "ting" else 8))
    for name, length, hz, end in [
        ("fridge", 1.0, 1040, 310), ("chair-scrape", 1.24, 420, 180),
        ("paper", .76, 1500, 930), ("sigh", .96, 175, 118), ("whoosh", .78, 80, 258),
    ]:
        t = time(length)
        sound(name, (noise(t) * .12 + tone(t, hz, end) * .17) * np.sin(np.pi * t / length)**2 *
              (.68 + .32 * np.sin(2 * np.pi * 11 * t)))
    for name, signature in [("steps", .47), ("scooter-rattle", .16)]:
        x = time(3) * 0
        t = time(.38)
        for i in range(5 if name == "steps" else 4):
            put(x, (tone(t, 117 + i * 5, 42) * .26 + .09 * noise(t)) * decay(t, 20), i * signature)
        sound(name, x)
    t = time(12)
    crickets = tone(t, 2310) * (.35 + .65 * np.sin(2 * np.pi * 8 * t)**4)
    bed = noise(t) * .011 + tone(t, 92) * .013 + tone(t, 120) * .01
    sound("noon", bed + crickets * (np.sin(2 * np.pi * .43 * t)**6) * .078)
    sound("night", bed * .55 + crickets * (np.sin(2 * np.pi * .61 * t)**12) * .035)
    sound("shop", bed + tone(t, 140) * .016)
    t = time(3.2)
    texture = np.convolve(noise(t), np.ones(44) / 44, mode="same")
    sound("crowd", texture * .32 * np.sin(np.pi * t / 3.2)**2)
    x = time(8) * 0
    t = time(.42)
    for i in range(16):
        note = [110, 110, 146.8, 130.8][(i // 4) % 4]
        kick = tone(t, 115, 39) * .33 * decay(t, 17)
        keys = (tone(t, note) * .16 + tone(t, note * 3) * .11) * decay(t, 10)
        put(x, kick + keys, i * .5)
        tck = time(.07)
        put(x, noise(tck) * decay(tck, 40) * .1, i * .5 + .26)
    sound("headphones", x)


if __name__ == "__main__":
    main()
