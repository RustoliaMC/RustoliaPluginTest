"""Compare extra player inventory slots with Java equipment and visible hand updates."""
from copy import deepcopy

from . import player_storage as storage

FOCUSED = {
    "index_off": "Call PlayerInventory.setItem with index 40 and two diamonds.",
    "player_off": "Call PlayerInventory.setItem with OFF_HAND and two diamonds.",
    "player_body": "Call PlayerInventory.setItem with BODY and two diamonds.",
    "player_saddle": "Call PlayerInventory.setItem with SADDLE and three sticks.",
    "equipment_off": "Call EntityEquipment.setItem with OFF_HAND and two diamonds.",
    "equipment_body": "Call EntityEquipment.setItem with BODY and two diamonds.",
    "equipment_saddle": "Call EntityEquipment.setItem with SADDLE and three sticks.",
    "padpair": "Pass two entries to setExtraContents, five sticks and null.",
    "padfull": "Pass three entries to setExtraContents, five sticks and two nulls.",
    "overlong": "Pass four entries to setExtraContents, five sticks and three nulls.",
    "emptyfull": "Pass an array of three null entries to setExtraContents.",
    "array_body": "Call setExtraContents with null, two diamonds and null.",
    "array_saddle": "Call setExtraContents with null, null and three sticks.",
}
STEPS = {
    **FOCUSED,
    "blank": "Leave all three extra slots empty.",
    "read": "Inspect the offhand with empty body and saddle slots.",
    "single": "Call setExtraContents with five sticks in the only array entry.",
    "reset": "Call setExtraContents with an empty array.",
    "full": "Call setExtraContents with five sticks, two diamonds and three sticks, in that order.",
    "long": "Pass five sticks, two diamonds, three sticks and a diamond to setExtraContents.",
    "body": "Set inventory index 41 to two diamonds.",
    "saddle": "Set inventory index 42 to three sticks.",
    "lower": "Attempt to set player inventory index -1 to one stick.",
    "upper": "Attempt to set player inventory index 43 to one stick.",
}
MODES = tuple(STEPS)
READS = ("read", "blank")
ERRORS = ("array_bounds", "bounds", "invalid", "unsupported", "missing")


def initial(mode):
    if mode not in STEPS:
        raise ValueError("Unexpected extra slot mode")
    seeded = ("read", "single", "long", "reset", "padpair", "padfull", "emptyfull", "overlong")
    return dict(storage={}, off="diamond x4" if mode in seeded else "air")


def expected(mode):
    before = initial(mode)
    target = mode.rsplit("_", 1)[-1]
    occupied = {
        "off": ["diamond x2", "null", "null"],
        "padpair": ["stick x5", "null", "null"],
        "padfull": ["stick x5", "null", "null"],
        "read": ["diamond x4", "null", "null"],
        "single": ["stick x5", "null", "null"],
        "full": ["stick x5", "diamond x2", "stick x3"],
        "body": ["null", "diamond x2", "null"],
        "saddle": ["null", "null", "stick x3"],
        "long": ["diamond x4", "null", "null"],
        "overlong": ["diamond x4", "null", "null"],
    }.get(target, ["null"] * 3)
    equipment = ["air" if item == "null" else item for item in occupied]
    off = equipment[0]
    after = dict(storage={}, off=off)
    value = dict(indexed=occupied, extra=occupied.copy())
    if mode not in FOCUSED:
        value.update(inventory=equipment, equipment=equipment.copy(), offhand=off)
    action = "read" if mode in READS else {
        "lower": "array_bounds", "upper": "array_bounds", "long": "invalid", "overlong": "invalid"
    }.get(mode, "accepted")
    return dict(before=before, result=dict(action=action, value=value), readback=deepcopy(value),
                immediate=after, later=deepcopy(after), actor_hand="air", observer="air", actor_off=off, observer_off=off)


def _reading(x):
    return x in ERRORS or storage._item(x)


def _value(value, mode):
    groups = ("indexed",) if mode in FOCUSED else ("indexed", "inventory", "equipment")
    keys = {*groups, "extra"}
    if mode not in FOCUSED:
        keys.add("offhand")
    if not isinstance(value, dict) or value.keys() != keys or ("offhand" in keys and not _reading(value["offhand"])):
        return False
    for name in groups:
        items = value[name]
        if not isinstance(items, list) or len(items) != 3 or not all(_reading(item) for item in items):
            return False
    extra = value["extra"]
    return extra in (*ERRORS, "null") or (
        isinstance(extra, list) and len(extra) <= 64 and all(storage._item(item) for item in extra))


def validate(observations, mode):
    ref = expected(mode)
    if set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Expected both extra inventory observations")
    for side in observations.values():
        if (not isinstance(side, dict) or side.keys() != ref.keys() or side["before"] != ref["before"]
                or not all(storage._state(side[k]) for k in ("immediate", "later"))
                or not all(storage._item(side[k]) and side[k] != "null"
                           for k in ("actor_hand", "observer", "actor_off", "observer_off"))):
            raise ValueError("Invalid extra slot setup or hand observation")
        result = side["result"]
        actions = ("read",) if mode in READS else ("accepted", *ERRORS)
        if (not isinstance(result, dict) or result.keys() != {"action", "value"} or result["action"] not in actions
                or not _value(result["value"], mode) or not _value(side["readback"], mode)):
            raise ValueError("Invalid extra slot readback")
    if observations["canvas"] != ref:
        raise ValueError("Canvas extra slot control failed")
    return "match" if observations["rustolia"] == ref else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    return run_pair(bundle, work, "extra_" + mode, accept_eula)


def report_fields(record):
    mode = record["mode"]
    left, right = (record["observations"][k] for k in ("canvas", "rustolia"))
    rows = [f"| {k} | {left[k]} | {right[k]} |" for k in sorted(left) if left[k] != right[k]]
    setup = "Start with an empty inventory." if initial(mode)["off"] == "air" else (
        "Start with four diamonds offhand and no other items.")
    return dict(title=f"Extra player inventory slots differ from Canvas during {mode}",
                impact="A plugin can see different inventory and equipment state in the three extra player slots.",
                rows="\n".join(rows), steps="\n".join([
                    "1. " + setup + " Have another player watch.",
                    "2. Select slot 1 from slot 0. Use a player task after the event.",
                    "3. " + STEPS[mode],
                    ("4. Compare indices 40 to 42 and extra contents. Repeat in a later task." if mode in FOCUSED else
                     "4. Compare indices 40 to 42, extra contents and equipment. Repeat in a later task."),
                    "5. Inspect both hands from each client."
                ]))
