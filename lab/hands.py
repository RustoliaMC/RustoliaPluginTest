"""Occupied hand replacements after a real hotbar selection, as seen by Java and both players."""
from . import player_storage as storage

STEPS = {
    "watch": "Leave both hands unchanged.",
    "inventory": "Use setItemInMainHand and setItemInOffHand on PlayerInventory.",
    "equipment": "Use setItemInMainHand and setItemInOffHand on EntityEquipment.",
    "quiet": "Call both named EntityEquipment hand setters with silent set to true.",
    "audible": "Call both named EntityEquipment hand setters with silent set to false.",
    "slots": "Call EntityEquipment.setItem with HAND and OFF_HAND.",
    "silent": "Call EntityEquipment.setItem with HAND and OFF_HAND and silent set to true.",
    "normal": "Call EntityEquipment.setItem with HAND and OFF_HAND and silent set to false.",
    "legacy": "Call the deprecated PlayerInventory.setItemInHand with five sticks.",
    "old": "Call the deprecated EntityEquipment.setItemInHand with five sticks.",
}
MODES = tuple(STEPS)
LEGACY = ("legacy", "old")
ERRORS = ("invalid", "missing", "unsupported")


def expected(mode):
    if mode not in MODES:
        raise ValueError("Unknown hand equipment mode")
    ref = storage.expected("contents")
    count = 0 if mode == "watch" else 1 if mode in LEGACY else 2
    main = "stick x5" if count else "diamond x3"
    off = "stick x7" if count == 2 else "diamond x4"
    for key in ("immediate", "later", "actor"):
        ref[key]["storage"]["1"] = main
        ref[key]["off"] = off
    value = dict(main=main, equipment_main=main, slot=main, equipment_slot=main,
                 off=off, equipment_off=off, off_slot=off, equipment_off_slot=off)
    if mode in LEGACY:
        value.update(legacy=main, old=main)
    ref.update(result=dict(actions=["accepted"] * count, value=value), readback=value.copy(),
               actor_hand=main, observer=main, observer_off=off)
    return ref


def _read(value, ref):
    return (isinstance(value, dict) and value.keys() == ref.keys()
            and all(storage._item(v) or v in ERRORS for v in value.values()))


def validate(observations, mode):
    ref = expected(mode)
    if set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Expected both hand replacement observations")
    for side in observations.values():
        if (not isinstance(side, dict) or side.keys() != ref.keys() or side["before"] != ref["before"]
                or not all(storage._state(side[k]) for k in ("immediate", "later", "actor"))
                or not all(storage._item(side[k]) for k in ("actor_hand", "observer", "observer_off"))):
            raise ValueError("Invalid hand setup or client view")
        result = side["result"]
        if (not isinstance(result, dict) or result.keys() != {"actions", "value"}
                or not isinstance(result["actions"], list) or len(result["actions"]) != len(ref["result"]["actions"])
                or any(a not in ("accepted", *ERRORS) for a in result["actions"])
                or not _read(result["value"], ref["readback"]) or not _read(side["readback"], ref["readback"])):
            raise ValueError("Invalid hand equipment response")
    if observations["canvas"] != ref:
        raise ValueError("Canvas hand equipment control failed")
    return "match" if observations["rustolia"] == ref else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    return run_pair(bundle, work, "hands_" + mode, accept_eula)


def report_fields(record):
    mode = record["mode"]
    left, right = (record["observations"][k] for k in ("canvas", "rustolia"))
    rows = [f"| {k} | {left[k]} | {right[k]} |" for k in sorted(left) if left[k] != right[k]]
    return dict(title=f"Hand equipment differs from Canvas during {mode}",
                impact="A plugin changing a player's held items can leave different items in use or visible.",
                rows="\n".join(rows), steps="\n".join([
                    "1. Put three diamonds in slot 1 and four in the offhand. Have a second player watch.",
                    "2. Switch from slot 0 to 1. Use the player's scheduler after the change.",
                    "3. " + STEPS[mode] + (" Use five sticks in the main hand and seven in the offhand."
                                          if mode not in (*LEGACY, "watch") else ""),
                    "4. Inspect both hands via Java immediately and later, and compare both clients."
                ]))
