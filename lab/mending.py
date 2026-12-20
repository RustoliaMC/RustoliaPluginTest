"""Observe consumption of a fixed grant by one damaged Mending tool."""
from .experience import state
from .held_slot import PRIORITIES

MODES = ("allow", "bypass", "cancel", "direct")


def expected(mode):
    if mode not in MODES:
        raise ValueError("Unknown mending action")
    cancel, direct = mode == "cancel", mode == "direct"
    damage = 0 if mode in ("allow", "direct") else 8
    points = 0 if direct else 6 if damage else 2
    xp = state(0, round(1000 * points / 7), points)
    server = dict(xp, damage=damage)
    events = [] if mode == "bypass" else [
        dict(priority=p, damage=8, repair=8, consumed=4, hand=True, cancelled=cancel and p != "LOWEST",
             owned=True, handlers=True) for p in PRIORITIES if not cancel or p != "HIGH_IGNORE"
    ]
    return dict(result="ok", remaining=2 if direct else None, immediate=server, later=server.copy(), events=events,
                actor=None if direct else xp, tool=damage, observed_tool=damage, observer_clear=True)


def validate(observations, mode):
    control = expected(mode)
    if set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Expected paired mending observations")

    def integer(value):
        return type(value) is int and -(2**31) <= value < 2**31

    def numbers(value, keys):
        return isinstance(value, dict) and value.keys() == keys and all(integer(v) for v in value.values())

    reference = expected("allow")["events"][0]
    for side in observations.values():
        if (not isinstance(side, dict) or side.keys() != control.keys()
                or side["result"] not in ("ok", "unsupported")
                or not all(integer(side[k]) for k in ("tool", "observed_tool"))
                or (side["remaining"] is not None and not integer(side["remaining"]))
                or type(side["observer_clear"]) is not bool
                or not all(numbers(side[k], control[k].keys()) for k in ("immediate", "later"))
                or (side["actor"] is not None and not numbers(side["actor"], state().keys()))
                or not isinstance(side["events"], list) or len(side["events"]) > 32):
            raise ValueError("Invalid mending observations")
        for e in side["events"]:
            if (not isinstance(e, dict) or e.keys() != reference.keys() or e["priority"] not in PRIORITIES
                    or any(type(e[k]) is not bool for k in ("hand", "owned", "handlers", "cancelled"))
                    or not all(integer(e[k]) for k in ("repair", "damage", "consumed"))):
                raise ValueError("Invalid mending event")
    if observations["canvas"] != control:
        raise ValueError("Canvas mending control failed")
    return "match" if observations["rustolia"] == control else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    return run_pair(bundle, work, "mend_" + mode, accept_eula)


def report_fields(record):
    mode = record["mode"]
    method = {"direct": "applyMending(6)", "bypass": "giveExp(6)"}.get(mode, "giveExp(6, true)")
    action = "Cancel PlayerItemMendEvent at NORMAL." if mode == "cancel" else "Leave any mend event unchanged."
    left, right = (record["observations"][k] for k in ("canvas", "rustolia"))
    rows = [f"| {k} | {left[k]} | {right[k]} |" for k in sorted(left) if k != "events" and left[k] != right[k]]
    a, b = left["events"], right["events"]
    if len(a) != len(b):
        rows.append(f"| Mend callbacks | {len(a)} | {len(b)} |")
    for i, (x, y) in enumerate(zip(a, b), 1):
        rows.extend(f"| Callback {i} / {k} | {x[k]} | {y[k]} |" for k in sorted(x) if x[k] != y[k])
    return dict(title=f"Player.{method} differs with a damaged Mending tool",
                impact="The plugin or players see different repair or experience behavior.",
                rows="\n".join(rows), steps="\n".join([
                    "1. Give a fresh player one diamond pickaxe with Mending I and eight damage in hotbar slot 1.",
                    f"2. Have Alice select it and run Player.{method} on her entity scheduler.",
                    "3. " + action,
                    "4. Compare the callbacks, repair, remaining points and held pickaxe seen by Alice and Bob."
                ]))
