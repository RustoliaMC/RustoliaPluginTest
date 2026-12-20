"""Personal menu identity, raw slot mapping and reads through InventoryView."""
from . import player_storage as storage

STEPS = {
    "creative": "Read the type of the active personal inventory view in Creative.",
    "identity": "Check the view type, player, top inventory and identity of the bottom player inventory.",
    "sizes": "Read getSize on each inventory and countSlots on the whole view.",
    "menu": "Check whether getMenuType returns a menu for the personal crafting view.",
    "inventory": "Get each raw slot's inventory for 0 through 45 and OUTSIDE. Compare it to the top and bottom inventories.",
    "convert": "Call convertSlot on each visible raw slot from 0 through 45.",
    "types": "Call getSlotType on 0 through 45 and OUTSIDE.",
    "occupied": "Call getItem on raw slots 37, 38, 41, 44 and 45.",
    "empty": "Read every empty slot from 0 through 45. Check null and AIR separately.",
    "titles": "Read getTitle and getOriginalTitle on the unchanged personal view.",
    "component": "Compare the entire Adventure component from title() with literal and translatable titles.",
    "defaults": "On InventoryType.CRAFTING read the two default titles, default size, menu type and isCreatable.",
}
MODES = tuple(STEPS)
ERRORS = ("null", "unsupported", "missing", "invalid", "bounds")
TYPES = ("RESULT", "ARMOR", "CONTAINER", "CRAFTING", "FUEL", "OUTSIDE", "QUICKBAR", "other")
LABELS = ("Crafting", "Inventory", "container.crafting", "container.inventory", "empty", "other")
COMPONENTS = ("text_crafting", "text_inventory", "key_crafting", "key_inventory", "empty", "other")
OCCUPIED = {"37": "diamond x3", "38": "stick x2", "41": "diamond x2", "44": "diamond x3", "45": "diamond x4"}


def _convert(raw):
    if 5 <= raw < 9:
        return 39 - (raw - 5)
    if 36 <= raw <= 44:
        return raw - 36
    return 40 if raw == 45 else raw


def _type(raw):
    if raw == 0:
        return "RESULT"
    if raw <= 4:
        return "CRAFTING"
    if raw <= 8:
        return "ARMOR"
    return "CONTAINER" if raw <= 35 else "QUICKBAR"


def _expected_view(mode):
    if mode == "creative":
        return dict(type="creative")
    if mode == "identity":
        return dict(player="same", type="same", top="present", bottom="same")
    if mode == "sizes":
        return dict(top=5, bottom=43, count=48)
    if mode == "menu":
        return dict(menu="null")
    if mode == "titles":
        return dict(current="Crafting", original="Crafting")
    if mode == "component":
        return dict(component="key_crafting")
    if mode == "defaults":
        return dict(size=5, creatable=False, menu="null", legacy="Crafting", component="text_crafting")
    if mode == "inventory":
        return {**{str(i): "top" if i < 5 else "bottom" for i in range(46)}, "outside": "null"}
    if mode == "convert":
        return {str(i): _convert(i) for i in range(46)}
    if mode == "types":
        return {**{str(i): _type(i) for i in range(46)}, "outside": "OUTSIDE"}
    if mode == "occupied":
        return OCCUPIED.copy()
    if mode == "empty":
        return {str(i): "air" for i in range(46) if str(i) not in OCCUPIED}
    raise ValueError("Unknown personal inventory mode")


def expected(mode):
    result = storage.expected("contents")
    value = _expected_view(mode)
    result.update(result=value, readback=value.copy())
    return result


def _valid(mode, key, value):
    if value in ERRORS:
        return True
    if mode in ("convert", "sizes"):
        return type(value) is int and -999 <= value <= 256
    if mode == "creative":
        return value in ("creative", "crafting", "other")
    if mode in ("identity", "menu"):
        return value == "present" if key in ("menu", "top") else value in ("same", "other")
    if mode in ("titles", "component", "defaults"):
        if key == "size":
            return type(value) is int and 0 <= value <= 256
        if key == "creatable":
            return type(value) is bool
        if key == "menu":
            return value == "present"
        return value in (COMPONENTS if key == "component" else LABELS)
    if mode == "inventory":
        return value in ("top", "bottom", "other")
    if mode == "types":
        return value in TYPES
    return storage._item(value)


def validate(observations, mode):
    ref = expected(mode)
    if set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Expected both personal inventories")
    for side in observations.values():
        if (not isinstance(side, dict) or side.keys() != ref.keys() or side["before"] != ref["before"]
                or not all(storage._state(side[k]) for k in ("immediate", "later", "actor"))
                or not all(storage._item(side[k]) for k in ("actor_hand", "observer", "observer_off"))):
            raise ValueError("Invalid personal inventory setup or client view")
        for key in ("result", "readback"):
            view = side[key]
            if view in ERRORS:
                continue
            if (not isinstance(view, dict) or view.keys() != ref[key].keys()
                    or not all(_valid(mode, k, v) for k, v in view.items())):
                raise ValueError("Invalid personal inventory view")
    if observations["canvas"] != ref:
        raise ValueError("Canvas personal inventory control failed")
    return "match" if observations["rustolia"] == ref else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    return run_pair(bundle, work, "personal_" + mode, accept_eula)


def report_fields(record):
    mode = record["mode"]
    left, right = (record["observations"][k] for k in ("canvas", "rustolia"))
    rows = []
    for field in sorted(left):
        a, b = left[field], right[field]
        if a == b:
            continue
        if field in ("result", "readback") and isinstance(b, dict):
            for k in a:
                if a[k] != b[k]:
                    rows.append(f"| {field} / {k} | {a[k]} | {b[k]} |")
        else:
            rows.append(f"| {field} | {a} | {b} |")
    return dict(title=f"Personal InventoryView differs from Canvas during {mode}",
                impact="A plugin inspecting the personal crafting menu can identify the wrong inventory or item.",
                rows="\n".join(rows), steps="\n".join([
                    "1. Use the personal inventory in " + ("Creative" if mode == "creative" else "Survival")
                    + ". Have another player watch.",
                    "2. Put three diamonds each in slots 1 and 8, two sticks in 2, two diamonds in 5 and four offhand.",
                    "3. Switch from 0 to 1. On a player task get the open inventory view.",
                    "4. " + STEPS[mode],
                    "5. In a later task repeat the reads. Confirm both clients still see the held items."
                ]))
