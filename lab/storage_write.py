"""Isolate indexed writes from inventory helpers and compare each view with the accepted writes."""
from .player_storage import _state, _item

MODES = ("single", "forward", "reverse", "repeat", "split", "light", "paced", "empty")
STATUSES = ("complete", "invalid", "unsupported", "bounds")


def plan(mode):
    if mode == "single":
        return [("17", "stick x64")]
    if mode == "repeat":
        return [("1", f"stick x{i + 1}") for i in range(36)]
    if mode == "empty":
        return [("1", None)] * 36
    if mode == "light":
        return [(str(i), "stick x1") for i in range(36)]
    if mode not in MODES:
        raise ValueError("Unknown inventory write mode")
    order = range(35, -1, -1) if mode == "reverse" else range(36)
    return [(str(i), "diamond x61" if i == 1 else "stick x64") for i in order]


def initial():
    return dict(storage={}, off="air")


def summarize(raw, mode):
    writes = plan(mode)
    if (not isinstance(raw, dict) or raw.keys() != {"before", "result", "immediate", "later", "actor",
                                                  "actor_hand", "observer", "observer_off"}
            or raw["before"] != initial()
            or not all(_state(raw[k]) for k in ("immediate", "later", "actor"))
            or not all(_item(raw[k]) for k in ("actor_hand", "observer", "observer_off"))):
        raise ValueError("Invalid slot write setup or observations")
    res = raw["result"]
    if (not isinstance(res, dict) or res.keys() != {"completed", "status"} or res["status"] not in STATUSES
            or type(res["completed"]) is not int or not 0 <= res["completed"] <= len(writes)
            or (res["completed"] == len(writes)) != (res["status"] == "complete")):
        raise ValueError("Invalid slot write progress")
    completed = res["completed"]
    progress = "all" if completed == len(writes) else "none" if not completed else "partial"
    accepted = dict(storage={i: item for i, item in writes[:completed] if item is not None}, off="air")
    main = accepted["storage"].get("1", "air")
    # A partial write can stop at different indices on successive fresh servers.
    # Compare every slot against the exact successful prefix before summarizing it.
    return dict(requested=len(writes), progress=progress, result=res["status"],
                immediate_agrees=raw["immediate"] == accepted, later_agrees=raw["later"] == accepted,
                actor_agrees=raw["actor"] == accepted, actor_hand_agrees=raw["actor_hand"] == main,
                observer_agrees=raw["observer"] == main, observer_off_clear=raw["observer_off"] == "air")


def expected(mode):
    return dict(requested=len(plan(mode)), progress="all", result="complete", immediate_agrees=True,
                later_agrees=True, actor_agrees=True, actor_hand_agrees=True, observer_agrees=True,
                observer_off_clear=True)


def validate(observations, mode):
    ref = expected(mode)
    if set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Expected paired indexed writes")
    for side in observations.values():
        if (not isinstance(side, dict) or side.keys() != ref.keys()
                or type(side["requested"]) is not int or side["requested"] != ref["requested"]
                or side["progress"] not in ("all", "none", "partial")
                or (side["progress"] == "partial" and ref["requested"] == 1)
                or side["result"] not in STATUSES
                or (side["progress"] == "all") != (side["result"] == "complete")
                or not all(type(side[k]) is bool for k in ref if type(ref[k]) is bool)):
            raise ValueError("Invalid indexed write observations")
    if observations["canvas"] != ref:
        raise ValueError("Canvas indexed write control failed")
    return "match" if observations["rustolia"] == ref else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    return run_pair(bundle, work, "writes_" + mode, accept_eula)


def report_fields(record):
    left, right = (record["observations"][k] for k in ("canvas", "rustolia"))
    rows = [f"| {k} | {left[k]} | {right[k]} |" for k in sorted(left) if left[k] != right[k]]
    action = {
        "single": "Write 64 sticks to slot 17.",
        "forward": "Fill slots 0 through 35 in ascending order in one task.",
        "reverse": "Fill slots 35 through 0 in descending order in one task.",
        "repeat": "Set slot 1 to 1 through 36 sticks in one task.",
        "split": "Fill slots 0 through 35 in four consecutive tasks of nine writes each.",
        "empty": "Set the already empty slot 1 to null 36 times in one task.",
        "light": "Set one stick in each slot from 0 through 35 in one task.",
        "paced": "Fill slots 0 through 35 in four tasks of nine writes, waiting 20 ticks between groups.",
    }[record["mode"]]
    stacks = "Use 61 diamonds in slot 1 and 64 sticks elsewhere. " if record["mode"] in (
        "forward", "reverse", "split", "paced") else ""
    return dict(title="Indexed player inventory writes differ from Canvas",
                impact="A plugin may stop before populating the player's storage slots.",
                rows="\n".join(rows), steps="\n".join([
                    "1. Start with an empty player inventory. Select slot one from zero while a second player watches.",
                    "2. Use PlayerInventory.setItem on the player's scheduler. " + action,
                    "3. " + stacks + "Stop at the first exception.",
                    "4. Compare all slots with the successful writes immediately and later. Check both clients."
                ]))
