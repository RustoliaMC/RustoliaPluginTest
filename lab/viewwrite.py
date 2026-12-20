"""Compare raw slot writes and unsupported operations on the current survival view."""
from copy import deepcopy

from . import player_storage as storage

STEPS = {
    "selected": "Replace the three diamonds in raw slot 37 with five sticks.",
    "inactive": "Replace the three diamonds in raw slot 44 with five sticks.",
    "storage": "Put five sticks into empty raw slot 9.",
    "offhand": "Replace four offhand diamonds in raw slot 45 with five sticks.",
    "clear": "Pass null for the selected stack in raw slot 37.",
    "empty": "Pass null for empty raw slot 9.",
    "open": "Call open on the player's current personal crafting view.",
    "opendirect": "Pass the current personal crafting view to HumanEntity.openInventory.",
    "rename": "Call setTitle on the personal crafting view with the string New.",
    "property": "Call setProperty with the furnace BURN_TIME property and 17 on the personal crafting view.",
    "direct": "Call HumanEntity.setWindowProperty with BURN_TIME and 17 on the personal crafting view.",
}
MODES = tuple(STEPS)
PROPERTIES = ("property", "direct")
ERRORS = ("invalid", "unsupported", "bounds", "state", "missing")


def expected(mode):
    if mode not in STEPS:
        raise ValueError("Unknown personal view change")
    ref = storage.expected("contents")
    after = ref["immediate"]
    result = "accepted"
    if mode in ("open", "opendirect", "rename"):
        result = "invalid"
    elif mode in PROPERTIES:
        result = False
    elif mode == "offhand":
        after["off"] = "stick x5"
    elif mode == "clear":
        del after["storage"]["1"]
    elif mode != "empty":
        slot = {"selected": "1", "inactive": "8", "storage": "9"}[mode]
        after["storage"][slot] = "stick x5"
    main = after["storage"].get("1", "air")
    ref.update(result=result, later=deepcopy(after), actor=deepcopy(after),
               actor_hand=main, observer=main, observer_off=after["off"])
    return ref


def _state(value):
    return storage._state(value) and all(int(k) < 36 for k in value["storage"])


def validate(observations, mode):
    ref = expected(mode)
    if set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Expected both observations for the inventory view")
    for side in observations.values():
        if (not isinstance(side, dict) or side.keys() != ref.keys() or side["before"] != ref["before"]
                or not all(_state(side[k]) for k in ("immediate", "later", "actor"))
                or not all(storage._item(side[k]) and side[k] != "null"
                           for k in ("actor_hand", "observer", "observer_off"))):
            raise ValueError("Invalid inventory view setup or client observations")
        result = side["result"]
        if result not in ERRORS and not (type(result) is bool if mode in PROPERTIES else result == "accepted"):
            raise ValueError("Unexpected inventory view operation result")
    if observations["canvas"] != ref:
        raise ValueError("Canvas inventory view control failed")
    return "match" if observations["rustolia"] == ref else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    return run_pair(bundle, work, "viewwrite_" + mode, accept_eula)


def report_fields(record):
    mode = record["mode"]
    left, right = (record["observations"][k] for k in ("canvas", "rustolia"))
    rows = [f"| {k} | {left[k]} | {right[k]} |" for k in sorted(left) if left[k] != right[k]]
    return dict(title=f"Personal inventory view change differs from Canvas during {mode}",
                impact="A plugin can receive a different result or leave the player with unexpected items.",
                rows="\n".join(rows), steps="\n".join([
                    "1. Use a fresh survival player with the personal crafting view and a nearby observer.",
                    "2. Put three diamonds each in 1 and 8, two sticks in 2, two diamonds in 5 and four offhand.",
                    "3. Select slot 1 from 0. In a player task after the selection event read getOpenInventory().",
                    "4. " + STEPS[mode],
                    "5. Check the return or exception, indexed contents now and later, and both players' hand views."
                ]))
