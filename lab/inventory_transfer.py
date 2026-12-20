"""Separate the cursor read from click delivery while moving five diamonds."""
from .inventory_click import check_item, stack

MODES = ("transfer", "watch")


def expected(mode):
    if mode not in MODES:
        raise ValueError("Unsupported transfer")
    pickup = dict(step="pickup", hand=stack(0), next_slot=stack(0), actor=stack(0), observer=stack(0), carried=stack(5))
    deposit = dict(step="deposit", hand=stack(0), next_slot=stack(5), actor=stack(0), observer=stack(0),
                   carried=stack(0), second=stack(5))
    events = []
    if mode == "transfer":
        pickup.update(cursor=stack(5), view_cursor=stack(5))
        deposit.update(cursor=stack(0), view_cursor=stack(0))
    else:
        events = [dict(step="pickup", raw=36), dict(step="deposit", raw=37)]
    return dict(events=events, states=[pickup, deposit])


def validate(observations, mode):
    control = expected(mode)
    if set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Expected two transfer observations")
    for side in observations.values():
        if (not isinstance(side, dict) or side.keys() != control.keys() or not isinstance(side["states"], list)
                or len(side["states"]) != 2 or not isinstance(side["events"], list)
                or len(side["events"]) > (8 if mode == "watch" else 0)):
            raise ValueError("Invalid move")
        for state, model in zip(side["states"], control["states"]):
            if not isinstance(state, dict) or state.keys() != model.keys() or state["step"] != model["step"]:
                raise ValueError("Invalid move phase")
            for key in state.keys() - {"step"}:
                check_item(state[key])
        for event in side["events"]:
            if (not isinstance(event, dict) or event.keys() != {"step", "raw"}
                    or event["step"] not in ("pickup", "deposit")
                    or type(event["raw"]) is not int or not -999 <= event["raw"] <= 127):
                raise ValueError("Invalid raw click")
    if observations["canvas"] != control:
        raise ValueError("Canvas transfer control failed")
    return "match" if observations["rustolia"] == control else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    return run_pair(bundle, work, "click_" + mode, accept_eula)


def report_fields(record):
    move = record["mode"] == "transfer"
    left, right = (record["observations"][k] for k in ("canvas", "rustolia"))
    rows = []
    if left["events"] != right["events"]:
        rows.append(f"| Click events | {left['events']} | {right['events']} |")
    for x, y in zip(left["states"], right["states"]):
        rows.extend(f"| {x['step']} / {k} | {x[k]} | {y[k]} |" for k in sorted(x) if x[k] != y[k])
    return dict(title="Cursor state during inventory transfer" if move else "Click delivery during inventory transfer",
                impact="The plugin observes different behavior while a player transfers a stack between hotbar slots.",
                rows="\n".join(rows), steps="\n".join([
                    "1. In Survival, give Alice five diamonds in the first hotbar slot. Refresh her inventory.",
                    "2. " + ("Read both cursor APIs on Alice's player scheduler after each click." if move
                             else "Register an unfiltered LOWEST listener for InventoryClickEvent and record getRawSlot()."),
                    "3. Pick up the stack in slot 36 with a left click. Wait for inspection.",
                    "4. Left click empty slot 37. Compare the two clients and the later player inventory."
                ]))
