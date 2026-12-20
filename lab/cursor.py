"""Direct cursor setters on the player's own view with no intervening client clicks."""
from copy import deepcopy

from . import player_storage as storage

STEPS = {
    "read": "Compare the initial survival cursor with the inventory view and both clients.",
    "player": "Set five sticks on the cursor through HumanEntity.",
    "view": "Set five sticks on the cursor through InventoryView.",
    "emptyplayer": "Pass null to HumanEntity.setItemOnCursor with an empty cursor.",
    "emptyview": "Pass null to InventoryView.setCursor with an empty cursor.",
}
MODES = tuple(STEPS)
ERRORS = ("unsupported", "invalid", "missing", "state", "null_pointer")


def expected(mode):
    if mode not in STEPS:
        raise ValueError("Unknown cursor mode")
    ref = storage.expected("contents")
    stack = "stick x5" if mode in ("player", "view") else "air"
    before = dict(player="air", view="air")
    after = dict(player=stack, view=stack)
    ref.update(result=dict(before=before, action="read" if mode == "read" else "accepted", after=after),
               readback=deepcopy(after), actor_cursor=stack, observer_cursor="air")
    return ref


def _snapshot(value):
    return (isinstance(value, dict) and value.keys() == {"player", "view"}
            and all(storage._item(x) or x in ERRORS for x in value.values()))


def validate(observations, mode):
    ref = expected(mode)
    if set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Expected both cursor observations")
    for side in observations.values():
        if (not isinstance(side, dict) or side.keys() != ref.keys() or side["before"] != ref["before"]
                or not all(storage._state(side[k]) for k in ("immediate", "later", "actor"))
                or not all(storage._item(side[k]) and side[k] != "null"
                           for k in ("actor_hand", "observer", "observer_off", "actor_cursor", "observer_cursor"))):
            raise ValueError("Invalid cursor setup or client observation")
        result = side["result"]
        actions = ("read",) if mode == "read" else ("accepted", *ERRORS)
        if (not isinstance(result, dict) or result.keys() != {"before", "action", "after"}
                or result["action"] not in actions or not _snapshot(result["before"])
                or not _snapshot(result["after"]) or not _snapshot(side["readback"])):
            raise ValueError("Invalid Java cursor readback")
    if observations["canvas"] != ref:
        raise ValueError("Canvas cursor control failed")
    return "match" if observations["rustolia"] == ref else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    return run_pair(bundle, work, "cursor_" + mode, accept_eula)


def report_fields(record):
    mode = record["mode"]
    left, right = (record["observations"][key] for key in ("canvas", "rustolia"))
    rows = [f"| {key} | {left[key]} | {right[key]} |" for key in sorted(left) if left[key] != right[key]]
    return dict(title=f"Survival cursor differs from Canvas during {mode}",
                impact="A Java plugin can see a different cursor from the stack the player is carrying.",
                rows="\n".join(rows), steps="\n".join([
                    "1. Use a Survival player and a nearby observer with empty cursors and their personal views.",
                    "2. Give the actor three diamonds each in 1 and 8, two sticks in 2, two diamonds in 5 and four offhand.",
                    "3. Select slot 1 from 0. On the player's scheduler read getItemOnCursor and getCursor.",
                    "4. " + STEPS[mode],
                    "5. Repeat both reads immediately and later. Check both players' cursors and hands without clicking."
                ]))
