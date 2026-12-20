"""A player's equipment drop chances through the current and legacy Java interfaces."""
import math

from . import player_storage as storage

MODES = ("named", "slots", "legacy", "setnamed", "setslots", "setlegacy")
ERRORS = ("unsupported", "missing", "invalid")
SLOTS = ("main hand", "offhand", "feet", "legs", "chest", "head", "body", "saddle")


def _labels(mode):
    if mode not in MODES:
        raise ValueError("Unexpected drop chance mode")
    return SLOTS[:1] if mode.endswith("legacy") else SLOTS if mode.endswith("slots") else SLOTS[:6]


def expected(mode):
    size = len(_labels(mode))
    ref = storage.expected("contents")
    actions = ["unsupported"] * size if mode.startswith("set") else []
    ref.update(result=dict(before=[1.0] * size, after=[1.0] * size, actions=actions), readback=[1.0] * size)
    return ref


def _values(values, size):
    return (isinstance(values, list) and len(values) == size
            and all((type(x) in (int, float) and abs(x) <= 3.403e38 and math.isfinite(x))
                    or x in (*ERRORS, "nonfinite") for x in values))


def validate(observations, mode):
    ref = expected(mode)
    size = len(ref["readback"])
    if set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Expected two drop chance observations")
    for side in observations.values():
        if (not isinstance(side, dict) or side.keys() != ref.keys() or side["before"] != ref["before"]
                or not all(storage._state(side[k]) for k in ("immediate", "later", "actor"))
                or not all(storage._item(side[k]) for k in ("actor_hand", "observer", "observer_off"))):
            raise ValueError("Invalid drop chance setup or client observation")
        result = side["result"]
        if (not isinstance(result, dict) or result.keys() != ref["result"].keys()
                or not isinstance(result["actions"], list) or len(result["actions"]) != len(ref["result"]["actions"])
                or any(a not in (*ERRORS, "accepted") for a in result["actions"])
                or not all(_values(values, size) for values in (result["before"], result["after"], side["readback"]))):
            raise ValueError("Invalid equipment chance data")
    if observations["canvas"] != ref:
        raise ValueError("Canvas drop chance control failed")
    return "match" if observations["rustolia"] == ref else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    return run_pair(bundle, work, "chance_" + mode, accept_eula)


def report_fields(record):
    mode = record["mode"]
    left, right = (record["observations"][k] for k in ("canvas", "rustolia"))
    rows = [f"| {k} | {left[k]} | {right[k]} |" for k in sorted(left) if left[k] != right[k]]
    family = ("deprecated hand" if mode.endswith("legacy") else
              "slot-based" if mode.endswith("slots") else "named")
    change = " Try each corresponding setter with 0.25f and record exceptions." if mode.startswith("set") else ""
    return dict(title=f"Player {family} equipment drop chances differ from Canvas",
                impact="A plugin reading or changing equipment drop chances on a player may take a different path.",
                rows="\n".join(rows), steps="\n".join([
                    "1. Give a player three diamonds in slot 1 and four in the offhand. Switch from slot 0 to 1.",
                    "2. Get EntityEquipment on the player scheduler. Use the " + family + " methods.",
                    "3. Read drop chances in this order. " + ", ".join(_labels(mode)) + "." + change,
                    "4. Read them again immediately and in a later task. Check the inventory and both clients."
                ]))
