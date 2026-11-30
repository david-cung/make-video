from pathlib import Path
import json

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WORK = ROOT / ".cache/fieldlocke"
OUT = ROOT / "output/last-light-relay"
FPS = 24
WIDTH, HEIGHT = 1280, 720


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".partial.json")
    temporary.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_story():
    cards = []
    for line in (HERE / "story.txt").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("//"):
            continue
        if line.startswith("# "):
            stage, chapter = line[2:].split(" | ",1)
            continue
        mode, subject, event, tone, speech = line.split(" | ",4)
        cards.append(dict(id=f"beat-{len(cards)+1:03}", stage=stage, chapter=chapter,
                          view=mode, subject=subject, event=event, tone=tone, text=speech))
    return cards
