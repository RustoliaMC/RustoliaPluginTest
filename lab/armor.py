"""Player armor through the inventory and equipment interfaces with a second client observing."""
from copy import deepcopy

from . import player_storage as storage

STEPS = {
    "empty": "Leave all four armor slots empty.",
    "index": "Call PlayerInventory.setItem at indices 36 through 39.",
    "named": "Call setBoots through setHelmet on PlayerInventory.",
    "wear": "Call setBoots through setHelmet on EntityEquipment.",
    "quiet": "Call the four EntityEquipment armor setters with silent set to true.",
    "namedfalse": "Call the four EntityEquipment armor setters with silent set to false.",
    "slotfalse": "Call EntityEquipment.setItem with each armor slot and silent set to false.",
    "slots": "Call PlayerInventory.setItem with FEET, LEGS, CHEST and HEAD.",
    "equip": "Call EntityEquipment.setItem with FEET, LEGS, CHEST and HEAD.",
    "silent": "Call EntityEquipment.setItem with each armor slot and silent set to true.",
    "array": "Call PlayerInventory.setArmorContents with four pieces.",
    "outfit": "Call EntityEquipment.setArmorContents with four pieces.",
}
MODES = tuple(STEPS)
GEAR = ("boots", "leggings", "chestplate", "helmet")
CLIENT_ITEMS = (*GEAR, "air", "other")
ERRORS = ("invalid", "unsupported", "bounds", "missing")
SLOTS = ("indices", "inventory", "equipment", "slots", "equip_slots")
ARRAYS = ("array", "outfit")


def expected(mode):
    if mode not in MODES:
        raise ValueError("Unexpected armor mode")
    ref = storage.expected("blank")
    empty = mode == "empty"
    actions = 0 if empty else 1 if mode in ("array", "outfit") else 4
    worn = dict(same=True, holder=True)
    for key in (*SLOTS, *ARRAYS):
        blank = "null" if key in ("indices", *ARRAYS) else "air"
        worn[key] = [blank] * 4 if empty else list(GEAR)
    ref.update(result=dict(actions=["accepted"] * actions, worn=worn), readback=deepcopy(worn),
               armor=["air"] * 4 if empty else list(GEAR), observer_armor=["air"] * 4 if empty else list(GEAR))
    return ref


def _items(items, choices, *, array=False):
    return (isinstance(items, list) and (len(items) <= 64 if array else len(items) == 4)
            and all(item in choices for item in items))


def _worn(worn, ref):
    if (not isinstance(worn, dict) or worn.keys() != ref.keys() or type(worn["same"]) is not bool
            or (type(worn["holder"]) is not bool and worn["holder"] not in ERRORS)):
        return False
    for key in SLOTS:
        if not _items(worn[key], (*CLIENT_ITEMS, "null", *ERRORS)):
            return False
    for key in ARRAYS:
        value = worn[key]
        if value not in (*ERRORS, "null") and not _items(value, (*CLIENT_ITEMS, "null"), array=True):
            return False
    return True


def validate(observations, mode):
    ref = expected(mode)
    if set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Expected both armor observations")
    for side in observations.values():
        if (not isinstance(side, dict) or side.keys() != ref.keys() or side["before"] != ref["before"]
                or not all(storage._state(side[k]) for k in ("immediate", "later", "actor"))
                or not all(storage._item(side[k]) for k in ("actor_hand", "observer", "observer_off"))
                or not all(_items(side[k], CLIENT_ITEMS) for k in ("armor", "observer_armor"))):
            raise ValueError("Invalid armor setup or client data")
        result = side["result"]
        if (not isinstance(result, dict) or result.keys() != {"actions", "worn"}
                or not isinstance(result["actions"], list) or len(result["actions"]) != len(ref["result"]["actions"])
                or any(a not in ("accepted", *ERRORS) for a in result["actions"])
                or not _worn(result["worn"], ref["readback"]) or not _worn(side["readback"], ref["readback"])):
            raise ValueError("Invalid armor observation")
    if observations["canvas"] != ref:
        raise ValueError("Canvas armor control failed")
    return "match" if observations["rustolia"] == ref else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    return run_pair(bundle, work, "armor_" + mode, accept_eula)


def report_fields(record):
    mode = record["mode"]
    left, right = (record["observations"][k] for k in ("canvas", "rustolia"))
    rows = [f"| {k} | {left[k]} | {right[k]} |" for k in sorted(left) if left[k] != right[k]]
    return dict(title=f"Player armor differs from Canvas during {mode}",
                impact="A Java plugin may read or equip different armor than the player and nearby viewers see.",
                rows="\n".join(rows), steps="\n".join([
                    "1. Start with empty storage, hands and armor. Have another player watch.",
                    "2. Switch from slot 0 to 1. Use the player's scheduler after the change.",
                    "3. " + STEPS[mode] + ("" if mode == "empty" else " Use diamond armor in boots-to-helmet order."),
                    "4. Check inventory and equipment slots, arrays and named getters. Check the armor on both clients.",
                    "5. Repeat the Java reads in a later player task."
                ]))
