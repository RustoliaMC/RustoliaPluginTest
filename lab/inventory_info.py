"""Compare player inventory metadata and iteration on two owning player tasks."""
from copy import deepcopy

from . import player_storage as storage

REPLACE = ("replace_empty", "replace_short", "replace_full", "replace_over", "replace_storage", "replace_trim")
ITERATE = ("edit", "iter_first", "iter_back", "iter_start", "iter_add", "iter_remove")
TRAVERSAL = ("iterator", "offset", "reverse", *ITERATE)
MODES = ("owners", "viewers", "location", "limit", "lower", "negative", "zero", "previous", "contents",
         "roundtrip", "iterable", *TRAVERSAL, *REPLACE)
ERRORS = ("invalid", "unsupported", "bounds", "illegal_state", "exhausted")
OWNERS = ("player", "base", "live", "snapshot")
IDENTITY = ("actor", "other", "null")


def initial(mode=None):
    return storage.initial("blank" if mode == "iter_first" else "contents")


def replacement(mode):
    if mode == "replace_empty":
        return dict(storage={}, off="air")
    if mode == "replace_short":
        return dict(storage={"1": "stick x5", "2": "diamond x1"}, off="air")
    if mode == "replace_trim":
        return dict(storage={}, off="diamond x4")
    if mode == "replace_storage":
        return storage.initial("full")
    if mode in ("replace_full", "replace_over"):
        # The pinned Canvas setter iterates over its own 43 slots even for a longer input.
        return dict(storage={"1": "stick x5", "35": "diamond x1"}, off="stick x7")
    raise ValueError("Unknown replacement")


def expected(mode):
    if mode not in MODES:
        raise ValueError("Unknown inventory info mode")
    ref = storage.expected("blank" if mode == "iter_first" else "contents")
    action = "read"
    if mode == "owners":
        value = dict.fromkeys(OWNERS, "actor")
    elif mode == "roundtrip":
        value = dict(actor="same", player="same", base="same")
    elif mode == "viewers":
        value = dict(count=1, actor=True)
    elif mode == "location":
        value = "actor"
    elif mode in ("limit", "lower", "negative", "zero", "previous"):
        action = dict(lower="accepted", negative="invalid", zero="accepted", previous="invalid").get(mode, "read")
        value = dict(lower=16, previous=16, zero=0).get(mode, 99)
    else:
        if mode in ("edit", "iter_back"):
            action = "accepted"
            for k in ("immediate", "later", "actor"):
                ref[k]["storage"]["1"] = "stick x5"
            ref.update(observer="stick x5", actor_hand="stick x5")
        elif mode == "iter_first":
            action = "accepted"
            for k in ("immediate", "later", "actor"):
                ref[k]["storage"]["0"] = "stick x1"
        elif mode == "iter_start":
            action = "illegal_state"
        elif mode in ("iter_add", "iter_remove"):
            action = "unsupported"
        if mode in REPLACE:
            action = "accepted"
            after = replacement(mode)
            for k in ("immediate", "later", "actor"):
                ref[k] = deepcopy(after)
            main = after["storage"].get("1", "air")
            ref.update(observer=main, actor_hand=main, observer_off=after["off"])
        occupied = dict(ref["immediate"]["storage"])
        if ref["immediate"]["off"] != "air":
            occupied["40"] = ref["immediate"]["off"]
        if mode == "iterable":
            value = dict(length=43, occupied=occupied)
        elif mode == "contents" or mode in REPLACE:
            value = dict(size=43, contents=dict(length=43, occupied=occupied))
        else:
            value = dict(visited=42 if mode in ("offset", "edit") else 43, indices=True, occupied=occupied)
    ref["result"] = dict(action=action, value=value)
    ref["readback"] = dict(action="read", value=deepcopy(value))
    return ref


def _size(v):
    return type(v) is int and -1 <= v <= 100


def _value(v, mode):
    if v in (*ERRORS, "null"):
        return True
    if mode == "owners":
        return isinstance(v, dict) and v.keys() == set(OWNERS) and all(x in (*IDENTITY, *ERRORS) for x in v.values())
    if mode == "roundtrip":
        return (isinstance(v, dict) and v.keys() == {"actor", "base", "player"}
                and all(x in ("same", "null", "other", "no_holder", *ERRORS) for x in v.values()))
    if mode == "iterable":
        return v == "overflow" or storage._result(v, "contents")
    if mode == "viewers":
        return (isinstance(v, dict) and v.keys() == {"count", "actor"}
                and type(v["count"]) is int and 0 <= v["count"] <= 10 and type(v["actor"]) is bool)
    if mode == "location":
        return v in IDENTITY
    if mode in ("limit", "lower", "negative", "zero", "previous"):
        return _size(v) or (mode == "previous" and type(v) is int and v == -2)
    if mode == "contents" or mode in REPLACE:
        if not isinstance(v, dict) or v.keys() != {"size", "contents"}:
            return False
        items = v["contents"]
        return ((v["size"] in ERRORS or _size(v["size"]))
                and (items in (*ERRORS, "null") or storage._result(items, "contents")))
    return (mode in TRAVERSAL and (v == "overflow" or (
        isinstance(v, dict) and v.keys() == {"visited", "indices", "occupied"}
        and type(v["visited"]) is int and 0 <= v["visited"] <= 64
        and type(v["indices"]) is bool and storage._slots(v["occupied"]))))


def validate(observations, mode):
    ref = expected(mode)
    if set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Expected paired inventory observations")
    for side in observations.values():
        if (not isinstance(side, dict) or side.keys() != ref.keys() or side["before"] != initial(mode)
                or not all(storage._state(side[k]) for k in ("immediate", "later", "actor"))
                or not all(storage._item(side[k]) for k in ("actor_hand", "observer", "observer_off"))):
            raise ValueError("Invalid inventory setup or client observation")
        for phase in ("result", "readback"):
            allowed = ("read",)
            if phase == "result" and mode in ("lower", "negative", "zero", "previous", *ITERATE, *REPLACE):
                allowed = ("accepted", *ERRORS) + (("wrong_slot",) if mode == "edit" else ())
            record = side[phase]
            if (not isinstance(record, dict) or record.keys() != {"action", "value"}
                    or record["action"] not in allowed or not _value(record["value"], mode)):
                raise ValueError("Invalid inventory evidence")
    if observations["canvas"] != ref:
        raise ValueError("Canvas inventory control failed")
    return "match" if observations["rustolia"] == ref else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    return run_pair(bundle, work, "info_" + mode, accept_eula)


def report_fields(record):
    mode = record["mode"]
    action = {
        "owners": "Compare the player and base holders and both getHolder(boolean) results with the owner.",
        "roundtrip": "Call InventoryHolder.getInventory on the player and both holder views. Check object identity.",
        "iterable": "Use a Java enhanced for loop over the InventoryHolder inventory. Record every occupied slot.",
        "viewers": "Check the number of viewers and whether that list includes the player.",
        "location": "Compare the inventory location with the player's location.",
        "limit": "Check the initial maximum stack size.",
        "lower": "Call setMaxStackSize(16) and check the maximum stack size.",
        "negative": "Call setMaxStackSize(-1) and check the exception and resulting limit.",
        "zero": "Call setMaxStackSize(0) and check whether zero is retained.",
        "previous": "Set the limit to 16 and check it. Call setMaxStackSize(-2) and check for rejection.",
        "contents": "Compare getSize and every index of getContents, including the offhand at slot 40.",
        "replace_empty": "Call setContents with a zero-length ItemStack array.",
        "replace_short": "Call setContents with null, five sticks and a diamond.",
        "replace_full": "Call setContents with 43 entries. Put five sticks in 1, a diamond in 35 and seven sticks in 40.",
        "replace_over": ("Call setContents with 44 entries. Use five sticks in 1, a diamond in 35, "
                         "seven sticks in 40 and two diamonds in 43."),
        "replace_storage": "Call setStorageContents with 61 diamonds in slot 1 and 64 sticks in each other storage slot.",
        "replace_trim": "Call setStorageContents with a zero-length ItemStack array.",
        "iterator": "Walk the full inventory with iterator() and next().",
        "reverse": "Use iterator(-1) and previous() to walk the inventory backwards.",
        "offset": "Walk the inventory forwards from iterator(1).",
        "edit": "Use iterator(1), next() and set() to replace the selected stack with five sticks.",
        "iter_first": "Use iterator(), next() and set() to put a stick in slot 0.",
        "iter_back": "Use iterator(2), previous() and set() to put five sticks in slot 1.",
        "iter_start": "Call set with five sticks on iterator(1) before moving the cursor.",
        "iter_add": "Use iterator(1), next() and add() to try to insert five sticks.",
        "iter_remove": "Use iterator(1), next() and remove() to try to remove the selected slot."
    }[mode]
    left, right = (record["observations"][k] for k in ("canvas", "rustolia"))
    rows = [f"| {k} | {left[k]} | {right[k]} |" for k in sorted(left) if left[k] != right[k]]
    return dict(title=f"Player inventory {mode} differs from Canvas",
                impact="A plugin can see different player inventory state when managing items.",
                rows="\n".join(rows), steps="\n".join([
                    ("1. Start with an empty player inventory." if mode == "iter_first" else
                     "1. Put three diamonds in slots 1 and 8, two in 5, two sticks in 2 and four diamonds offhand."),
                    "2. Select slot 1 from slot 0 with another player watching.",
                    "3. Use the player's scheduler. " + action,
                    "4. Check both clients and repeat the reads in a later player task."
                ]))
