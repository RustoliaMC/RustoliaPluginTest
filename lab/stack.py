"""Detached ItemStack creation inside a player's region, without writing the object to a slot."""
from . import player_storage as storage

STEPS = {
    "single": "ItemStack.of(Material.DIAMOND)",
    "count": "ItemStack.of(Material.DIAMOND, 5)",
    "snowball": "ItemStack.of(Material.SNOWBALL, 16)",
    "sword": "ItemStack.of(Material.DIAMOND_SWORD)",
    "over": "ItemStack.of(Material.DIAMOND, 65)",
    "empty": "ItemStack.empty()",
    "zero": "ItemStack.of(Material.DIAMOND, 0)",
    "negative": "ItemStack.of(Material.DIAMOND, -1)",
    "water": "ItemStack.of(Material.WATER)",
    "legacy": "new ItemStack(Material.DIAMOND)",
    "amount": "new ItemStack(Material.DIAMOND, 5)",
    "air": "new ItemStack(Material.AIR)",
    "noitems": "new ItemStack(Material.DIAMOND, 0)",
    "copyofnull": "new ItemStack((ItemStack) null)",
    "nullmaterial": "new ItemStack((Material) null)",
}
MODES = tuple(STEPS)
ERRORS = ("invalid", "unsupported", "missing", "state", "null_pointer")
TYPES = ("diamond", "diamond_sword", "snowball", "stick", "water", "air", "null", "other")
LIMITS = {"diamond": 64, "stick": 64, "diamond_sword": 1, "snowball": 16, "air": 64}


def describe(material, amount):
    return dict(type=material, amount=amount, empty=material == "air" or amount == 0, limit=LIMITS[material])


def expected(mode):
    ref = storage.expected("contents")
    if mode in ("zero", "negative", "water", "noitems", "copyofnull", "nullmaterial"):
        result = "invalid"
    elif mode in ("empty", "air"):
        result = describe("air", 0)
    elif mode in ("single", "legacy"):
        result = describe("diamond", 1)
    elif mode in ("count", "amount"):
        result = describe("diamond", 5)
    elif mode == "snowball":
        result = describe("snowball", 16)
    elif mode == "sword":
        result = describe("diamond_sword", 1)
    elif mode == "over":
        result = describe("diamond", 65)
    else:
        raise ValueError("Unknown stack creation mode")
    ref["result"] = result
    return ref


def valid_item(item):
    if item == "null" or item in ERRORS:
        return True
    if not isinstance(item, dict) or item.keys() != {"type", "amount", "empty", "limit"}:
        return False
    for key, value in item.items():
        if value in ERRORS:
            continue
        if key == "type":
            if value not in TYPES:
                return False
        elif key == "empty":
            if type(value) is not bool:
                return False
        elif type(value) is not int or not -128 <= value <= 256:
            return False
    return True


def check_storage(side, ref):
    if (not isinstance(side, dict) or side.keys() != ref.keys() or side["before"] != ref["before"]
            or not all(storage._state(side[k]) and all(int(i) < 36 for i in side[k]["storage"])
                       for k in ("immediate", "later", "actor"))
            or not all(storage._item(side[k]) and side[k] != "null" for k in ("actor_hand", "observer", "observer_off"))):
        raise ValueError("Invalid stack comparison setup or client observations")


def validate(observations, mode):
    ref = expected(mode)
    if set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Expected both stack observations")
    for side in observations.values():
        check_storage(side, ref)
        if not valid_item(side["result"]):
            raise ValueError("Unexpected stack creation result")
    if observations["canvas"] != ref:
        raise ValueError("Canvas stack creation control failed")
    return "match" if observations["rustolia"] == ref else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    return run_pair(bundle, work, "stack_" + mode, accept_eula)


def report_fields(record):
    mode = record["mode"]
    a, b = (record["observations"][side] for side in ("canvas", "rustolia"))
    rows = [f"| {key} | {a[key]} | {b[key]} |" for key in sorted(a) if a[key] != b[key]]
    return dict(title=f"ItemStack creation differs from Canvas during {mode}",
                impact="Plugins may receive a different item, stack limit or exception before using any inventory setter.",
                rows="\n".join(rows), steps="\n".join([
                    "1. Join in Survival with another player watching. Use the personal inventory.",
                    "2. Put three diamonds each in slots 1 and 8, two sticks in 2, two diamonds in 5 and four offhand.",
                    "3. Select slot 1 from slot 0. Schedule a player task after selection.",
                    f"4. Evaluate `{STEPS[mode]}`. Record any exception.",
                    "5. For a returned stack read its type, amount, emptiness and maximum stack size.",
                    "6. Keep the returned item separate. Check the inventory and both clients for changes."
                ]))
