"""Check changes to all 36 player storage slots and the offhand without opening a container."""
from copy import deepcopy

MODES = ("merge", "full", "remove", "any", "exact", "material", "slot", "clear", "lookup",
         "assign", "limit", "invalid", "nullfirst", "nullarray", "contents", "blank", "one", "equipment")
NULL_INPUTS = ("invalid", "nullfirst", "nullarray")
ITEMS = {"air", "null", "other"} | {f"{name} x{n}" for name in ("stick", "diamond") for n in range(1, 100)}


def initial(mode):
    if mode not in MODES:
        raise ValueError("Unknown storage test")
    if mode in ("blank", "one"):
        return dict(storage={"1": "stick x1"} if mode == "one" else {}, off="air")
    if mode == "merge":
        storage = {"1": "diamond x61", "2": "stick x62"}
    elif mode == "full":
        storage = {str(k): "stick x64" for k in range(36)}
        storage["1"] = "diamond x61"
    else:
        storage = {"1": "diamond x3", "2": "stick x2", "5": "diamond x2", "8": "diamond x3"}
    return dict(storage=storage, off="diamond x4")


def expected(mode):
    before = initial(mode)
    after = deepcopy(before)
    slots = after["storage"]
    result = "void"
    if mode == "merge":
        slots.update({"0": "diamond x2", "1": "diamond x64", "2": "stick x64"})
        result = {}
    elif mode == "full":
        slots["1"] = "diamond x64"
        result = {"0": "diamond x2", "1": "stick x2"}
    elif mode in ("remove", "any"):
        after["storage"] = {"2": "stick x1"}
        if mode == "any":
            after["off"] = "diamond x2"
            result = {}
        else:
            result = {"0": "diamond x2"}
    elif mode == "exact":
        del slots["1"], slots["8"]
    elif mode == "material":
        after["storage"] = {"2": "stick x2"}
    elif mode == "slot":
        del slots["1"]
    elif mode in ("clear", "blank", "one", "equipment"):
        after = dict(storage={}, off="air")
    elif mode == "assign":
        after["storage"] = {"1": "stick x5", "2": "diamond x1"}
    elif mode in ("limit", *NULL_INPUTS):
        # Canvas processes each stack before validating the following element.
        if mode == "invalid":
            slots["2"] = "stick x4"
        result = "invalid"
    elif mode == "contents":
        result = dict(length=36, occupied=slots.copy())
    elif mode == "lookup":
        result = dict(first=1, first_exact=5, empty=0, missing=-1, eight=True, nine=False, pair=True,
                      triple=False, total=True, short=False,
                      all={"1": "diamond x3", "5": "diamond x2", "8": "diamond x3"},
                      exact={"1": "diamond x3", "8": "diamond x3"})
    main = after["storage"].get("1", "air")
    return dict(before=before, result=result, immediate=after, later=deepcopy(after),
                actor=deepcopy(after), actor_hand=main, observer=main, observer_off=after["off"])


def _item(value):
    return isinstance(value, str) and value in ITEMS


def _slots(value):
    allowed = {str(i) for i in range(43)}
    return isinstance(value, dict) and all(k in allowed and _item(v) for k, v in value.items())


def _state(value):
    return (isinstance(value, dict) and value.keys() == {"storage", "off"}
            and _slots(value["storage"]) and _item(value["off"]))


def _result(result, mode):
    if result in ("unsupported", "invalid"):
        return True
    if (mode in NULL_INPUTS and result == "null_pointer") or (mode == "limit" and result == "bounds"):
        return True
    if mode == "contents":
        return (isinstance(result, dict) and result.keys() == {"length", "occupied"}
                and type(result["length"]) is int and 0 <= result["length"] <= 100
                and _slots(result["occupied"]))
    if mode == "lookup":
        return (isinstance(result, dict) and result.keys() == expected(mode)["result"].keys()
                and _slots(result["all"]) and _slots(result["exact"])
                and all(type(result[k]) is int and -1 <= result[k] < 43
                        for k in ("first", "first_exact", "empty", "missing"))
                and all(type(result[k]) is bool for k in ("eight", "nine", "pair", "triple", "total", "short")))
    return _slots(result) if mode in ("merge", "full", "remove", "any", *NULL_INPUTS) else result == "void"


def validate(observations, mode):
    ref = expected(mode)
    if set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Expected two player storage observations")
    for side in observations.values():
        if (not isinstance(side, dict) or side.keys() != ref.keys() or not _result(side["result"], mode)
                or not all(_state(side[k]) for k in ("before", "immediate", "later", "actor"))
                or not all(_item(side[k]) for k in ("actor_hand", "observer", "observer_off"))):
            raise ValueError("Invalid player storage evidence")
        if side["before"] != ref["before"]:
            raise ValueError("Inconsistent player inventory setup")
    if observations["canvas"] != ref:
        raise ValueError("Canvas player storage control failed")
    return "match" if observations["rustolia"] == ref else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    return run_pair(bundle, work, "storage_" + mode, accept_eula)

def report_fields(record):
    mode = record["mode"]
    action = {
        "merge": "Call addItem with five diamonds and two sticks with existing partial stacks.",
        "full": "Fill the inventory except for three units of diamond capacity. Add five diamonds and two sticks.",
        "remove": "Call removeItem with ten diamonds and one stick.",
        "any": "Call removeItemAnySlot with ten diamonds and one stick.",
        "exact": "Call remove for an exact stack of three diamonds.",
        "material": "Call remove for the diamond material.",
        "slot": "Call clear for the selected slot.",
        "assign": "Call setStorageContents with null, five sticks and one diamond.",
        "limit": "Call setStorageContents with 37 entries including stacks in 1 and 36.",
        "invalid": "Call addItem with two sticks and a second null argument.",
        "nullfirst": "Call addItem with null followed by two sticks.",
        "nullarray": "Call addItem with a null ItemStack array.",
        "contents": "Check the length and occupied indices of getStorageContents.",
        "clear": "Call clear with no arguments.",
        "equipment": "Call player.getEquipment().clear() with no arguments.",
        "blank": "Call clear with no arguments.",
        "one": "Call clear with no arguments.",
        "lookup": "Compare first, all, contains, containsAtLeast and firstEmpty for diamond stacks."
    }[mode]
    left, right = (record["observations"][k] for k in ("canvas", "rustolia"))
    rows = []
    for field in ("result", "actor_hand", "observer", "observer_off"):
        if left[field] != right[field]:
            rows.append(f"| {field} | {left[field]} | {right[field]} |")
    for field in ("immediate", "later", "actor"):
        a, b = left[field], right[field]
        if a["off"] != b["off"]:
            rows.append(f'| {field} / offhand | {a["off"]} | {b["off"]} |')
        a, b = a["storage"], b["storage"]
        for slot in sorted(a.keys() | b.keys(), key=int):
            if a.get(slot) != b.get(slot):
                rows.append(f"| {field} / slot {slot} | {a.get(slot, 'empty')} | {b.get(slot, 'empty')} |")
    setup = {
        "merge": "Leave slot 0 empty. Put 61 diamonds in 1 and 62 sticks in 2.",
        "full": ("Put 61 diamonds in 1 and 64 sticks in each other storage slot. "
                 "Work in groups of nine with a 20 tick pause between groups.")
    }.get(mode, "Put three diamonds each in 1 and 8, two diamonds in 5 and two sticks in 2.")
    setup = {"blank": "Start with an empty inventory.", "one": "Start with just one stick in slot 1."}.get(
        mode, setup + " Put four diamonds in the offhand.")
    return dict(title=f"Player inventory differs during {mode}",
                impact="The plugin or the clients see different player inventory contents or returned values.",
                rows="\n".join(rows), steps="\n".join([
                    f"1. {setup}",
                    "2. With Bob watching, switch Alice from slot zero to slot one.",
                    "3. On the player scheduler, check the starting contents. " + action,
                    "4. Check the return value, all storage slots and both clients. Repeat the Java reads."
                ]))
