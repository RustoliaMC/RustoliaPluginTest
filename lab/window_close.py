"""Measure the server action, close callback and both client windows before cleanup."""
from . import chest

MODES = ("watch", "inventory", "player", "reason", "view")
CLOSE = {
    "watch": "Leave the chest open without making a close call.",
    "inventory": "Call player.getInventory().close() and record the viewer count it returns.",
    "player": "Call player.closeInventory().",
    "reason": "Call player.closeInventory(InventoryCloseEvent.Reason.CANT_USE).",
    "view": "Call player.getOpenInventory().close().",
}


def expected(mode):
    if mode not in MODES:
        raise ValueError("Unexpected window mode")
    control = chest.expected("reason")
    events = [e for e in control["events"] if e["player"] == "Alice"]
    close = mode != "watch"
    if close:
        events[-1]["reason"] = "CANT_USE" if mode == "reason" else "PLUGIN"
    else:
        events.pop()
    viewers = dict(count=1, actor=True)
    action = dict(inventory=1, watch="watch").get(mode, "void")
    return dict(opened=control["clients"][0], events=events, action=action,
                before=viewers, after=viewers.copy(), later=viewers.copy(),
                client=dict(closed=close, matched=True, packets=int(close), callbacks=int(close),
                            otherPackets=0, otherClosed=True))


def _count(n):
    return type(n) is int and 0 <= n <= 32


def validate(observations, mode):
    ref = expected(mode)
    if set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Expected paired window observations")
    for side in observations.values():
        if not isinstance(side, dict) or side.keys() != ref.keys():
            raise ValueError("Invalid window fields")
        chest._validate_row(side["opened"], ref["opened"])
        if side["opened"] != ref["opened"]:
            raise ValueError("Expected a single open chest")
        for phase in ("before", "after", "later"):
            v = side[phase]
            if (not isinstance(v, dict) or v.keys() != {"actor", "count"}
                    or type(v["actor"]) is not bool or not _count(v["count"])):
                raise ValueError("Invalid viewer data")
        action = side["action"]
        if mode == "watch":
            valid = action == "watch"
        else:
            valid = (action in ("unsupported", "illegal_state", "missing")
                     or (_count(action) if mode == "inventory" else action == "void"))
        if not valid:
            raise ValueError("Invalid close action")
        client = side["client"]
        if (not isinstance(client, dict) or client.keys() != ref["client"].keys()
                or not all(_count(client[k]) for k in ("packets", "callbacks", "otherPackets"))
                or not all(type(client[k]) is bool for k in ("closed", "matched", "otherClosed"))):
            raise ValueError("Invalid client window observation")
        if not isinstance(side["events"], list) or len(side["events"]) > 32:
            raise ValueError("Invalid window event count")
        for row in side["events"]:
            closing = isinstance(row, dict) and row.get("priority") == "CLOSE"
            chest._validate_row(row, ref["events"][0] if not closing else chest.expected("reason")["events"][-1])
    if observations["canvas"] != ref:
        raise ValueError("Canvas window control failed")
    return "match" if observations["rustolia"] == ref else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    return run_pair(bundle, work, "window_" + mode, accept_eula)


def report_fields(record):
    mode = record["mode"]
    left, right = (record["observations"][k] for k in ("canvas", "rustolia"))
    rows = [f"| {k} | {left[k]} | {right[k]} |" for k in sorted(left) if left[k] != right[k]]
    return dict(title=f"Java inventory close differs for {mode}",
                impact="A plugin can see a different close result or lose the reason for a player leaving a chest.",
                rows="\n".join(rows), steps="\n".join([
                    "1. Have Alice place one chest and open it while Bob watches nearby.",
                    "2. Wait for the empty 27-slot window. Run a task on Alice's scheduler.",
                    "3. " + CLOSE[mode],
                    "4. Record the close event and reason. Check both clients for server close packets.",
                    "5. Read the player inventory viewers again in a later task before either client disconnects."
                ]))
