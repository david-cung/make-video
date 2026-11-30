"""A deterministic, original tide-relay gamebook and its recorded one-life run."""
from dataclasses import dataclass
from pathlib import Path

from common import WORK, save_json


@dataclass(frozen=True)
class Companion:
    name: str
    species: str
    stamina: int
    tow: int
    brace: int
    light: int


CAST = {
    c.name: c for c in [
        Companion("Button", "Bell buoy", 9, 3, 3, 2),
        Companion("Invoice", "Porch kite", 7, 2, 1, 4),
        Companion("Clack", "Mud mill", 10, 4, 3, 1),
        Companion("Quilt", "Reed raft", 9, 1, 4, 2),
        Companion("Kettle", "Kiln walker", 8, 2, 2, 4),
        Companion("Prism", "Mirror pod", 7, 1, 2, 4),
    ]
}

# Each destination accepts its first volunteer. A retired companion can never return.
ROUTE = [
    ("harbor", "Slipway", "Button", 3, [
        ("first-pull", "Button", "tow", 1, 0, "Launch the lamp from its cradle."),
    ]),
    ("wind", "Porch Run", "Invoice", 5, [
        ("catch-wind", "Invoice", "light", 2, 1, "Aim through the opening between gusts."),
    ]),
    ("mud", "Mud Shelf", "Clack", 11, [
        ("mud-one", "Clack", "tow", 3, 0, "Drag the sled out of the first rut."),
        ("mud-two", "Clack", "tow", 3, 0, "Pull again before the sand lets go."),
        ("mud-three", "Clack", "tow", 4, 0, "Finish the pull as the shelf floods."),
    ]),
    ("fog", "Fog Market", "Quilt", 7, [
        ("fog-small", "Button", "light", 1, 0, "Try the low lamp."),
        ("fog-bright", "Invoice", "light", 2, 0, "Send light above the stalls."),
        ("fog-anchor", "Quilt", "brace", 1, 0, "Pin the frame so the receiver can read it."),
    ]),
    ("ferry", "Rope Ferry", None, 8, [
        ("ferry-first", "Quilt", "brace", 2, 0, "Hold the far line through a wake."),
        ("ferry-second", "Quilt", "brace", 3, 0, "Catch the second wave sideways."),
    ]),
    ("salt", "Salt Stair", "Kettle", 10, [
        ("salt-kiln", "Kettle", "light", 3, 1, "Use the sheltered slot to warm the glass."),
        ("salt-kite", "Invoice", "light", 2, 0, "Pass the pulse around the corner."),
        ("salt-haul", "Button", "tow", 2, 0, "Pull the sled onto the street."),
    ]),
    ("mirror", "Mirror Flats", "Prism", 7, [
        ("mirror-aim", "Prism", "light", 3, 0, "Reflect the signal from the dry marker."),
        ("mirror-trace", "Button", "tow", 2, 0, "Lay a guide line through the glare."),
    ]),
    ("final", "Outer Light", None, 19, [
        ("final-brace", "Quilt", "brace", 2, 0, "Brace the receiver while the tower shakes."),
        ("final-kite", "Invoice", "light", 2, 0, "Carry the beam over the spray."),
        ("final-kiln", "Kettle", "light", 3, 0, "Dry the path across the upper lens."),
        ("final-mirror", "Prism", "light", 3, 0, "Aim the last reflection into the tower."),
        ("final-bell", "Button", "tow", 5, 0, "Tow the shutter three marks before the tide turns."),
    ]),
]


def play():
    choices, event = {}, []
    for stage, label, guest, target, moves in ROUTE:
        if stage == "final":
            before = choices.copy()
            for name in choices:
                if choices[name]:
                    choices[name] = min(CAST[name].stamina, choices[name] + 2)
            event.append(dict(id="camp", stage=stage, label="Shelter", action="REST",
                              before=before, roster=choices.copy(), target=target, progress=0))
        if guest:
            if guest in choices:
                raise ValueError("Duplicate first volunteer.")
            choices[guest] = CAST[guest].stamina
            event.append(dict(id="join-"+guest.lower(), stage=stage, label=label, action="RECRUIT",
                              name=guest, roster=choices.copy(), target=target, progress=0))
        points = 0
        for i, (key, name, skill, cost, bonus, note) in enumerate(moves):
            before = choices.copy()
            if choices.get(name, 0) <= 0 or points >= target:
                raise ValueError(f"Illegal move at {key}")
            power = getattr(CAST[name], skill) + bonus
            if key == "final-bell":
                safe = [n for n in choices if choices[n] > cost and CAST[n].tow >= target-points]
                if safe or power < target-points:
                    raise ValueError("Last shutter pull must be both necessary and achievable.")
            points += power
            choices[name] = max(0, choices[name] - cost)
            event.append(dict(id=key, stage=stage, label=label, name=name, action=skill.upper(), cost=cost,
                              power=power, before=before, roster=choices.copy(), note=note,
                              target=target, progress=min(points,target), retired=not choices[name], cleared=points>=target))
        if points < target:
            raise ValueError(f"Station not cleared: {stage}")
    return {"game":"Lowtide Relay","mode":"deterministic gamebook",
            "rules":["Take the first volunteer at a new stop.", "Zero stamina retires a companion permanently.",
                     "Work on the final move still counts.", "Keep the team's names."],
            "roster":{name:vars(value) for name,value in CAST.items()},
            "stations":[{"id":r[0],"name":r[1]} for r in ROUTE],
            "events":event,"cleared":8,"retired":[k for k,v in choices.items() if v==0],
            "survivors":[k for k,v in choices.items() if v]}


if __name__ == "__main__":
    model = play()
    save_json(WORK / "relay-log.json", model)
    print(model["cleared"], "stations cleared;", model["retired"], "retired.")
