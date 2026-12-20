"""Drop key actions with observable inventory rollback, event mutation and item replication."""

from copy import deepcopy

PHASES = ("LOWEST", "NORMAL", "HIGH_IGNORE", "MONITOR")
MODES = ("allow", "cancel", "stack", "replace")


def diamond(amount):
    return dict(item="diamond" if amount else "air", count=amount)


def expected(mode):
    if mode not in MODES:
        raise ValueError("Unsupported player drop mode")
    cancelled = mode == "cancel"
    amount = 3 if mode == "stack" else 1
    debit = diamond(3 - amount)
    hand = diamond(3) if cancelled else debit
    dropped = dict(item="emerald", count=2) if mode == "replace" else diamond(amount)
    events = []
    for priority in PHASES:
        if cancelled and priority == "HIGH_IGNORE":
            continue
        first = priority == "LOWEST"
        events.append(dict(priority=priority, cancelled=cancelled and not first, owned=True, handlers=True,
                           hand=debit.copy(), dropped=diamond(amount) if first else dropped.copy(), rejected=False))
    client = dict(hand=hand.copy(), drops=[] if cancelled else [dropped], spawned=int(not cancelled))
    return dict(events=events, hand=hand, same_slot=True, total=hand["count"], clients=[deepcopy(client), client],
                same_entities=True)


def _item(value):
    if (not isinstance(value, dict) or value.keys() != {"item", "count"}
            or value["item"] not in ("air", "diamond", "emerald")
            or type(value["count"]) is not int or not 0 <= value["count"] <= 127):
        raise ValueError("Invalid dropped item")


def validate(observations, mode):
    control = expected(mode)
    if set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Expected two drop observations")
    for side in observations.values():
        if (not isinstance(side, dict) or side.keys() != control.keys()
                or type(side["same_slot"]) is not bool or type(side["same_entities"]) is not bool
                or type(side["total"]) is not int or not 0 <= side["total"] <= 128
                or not isinstance(side["clients"], list) or len(side["clients"]) != 2
                or not isinstance(side["events"], list) or len(side["events"]) > 16):
            raise ValueError("Invalid drop observations")
        _item(side["hand"])
        for client in side["clients"]:
            if (not isinstance(client, dict) or client.keys() != control["clients"][0].keys()
                    or type(client["spawned"]) is not int or not 0 <= client["spawned"] <= 8
                    or not isinstance(client["drops"], list) or len(client["drops"]) > 8):
                raise ValueError("Invalid drop client")
            _item(client["hand"])
            for drop in client["drops"]:
                _item(drop)
        for event in side["events"]:
            if (not isinstance(event, dict) or event.keys() != control["events"][0].keys()
                    or event["priority"] not in PHASES
                    or any(type(event[k]) is not bool for k in ("owned", "handlers", "cancelled", "rejected"))):
                raise ValueError("Invalid drop callback")
            _item(event["hand"])
            _item(event["dropped"])
    if observations["canvas"] != control:
        raise ValueError("Canvas player drop control failed")
    return "match" if observations["rustolia"] == control else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    return run_pair(bundle, work, "drop_" + mode, accept_eula)


def report_fields(record):
    mode = record["mode"]
    rule = dict(allow="Allow the drop.", stack="Allow the drop.",
                cancel="Cancel PlayerDropItemEvent at NORMAL.",
                replace="At NORMAL replace the dropped item with two emeralds via Item.setItemStack().")[mode]
    action = "the full stack" if mode == "stack" else "one diamond"
    left, right = (record["observations"][k] for k in ("canvas", "rustolia"))
    rows = []
    for key in ("hand", "same_slot", "total", "same_entities"):
        if left[key] != right[key]:
            rows.append(f"| {key} | {left[key]} | {right[key]} |")
    for phase in ("clients", "events"):
        a, b = left[phase], right[phase]
        if len(a) != len(b):
            rows.append(f"| {phase} count | {len(a)} | {len(b)} |")
        for i, (x, y) in enumerate(zip(a, b), 1):
            rows.extend(f"| {phase} {i} / {k} | {x[k]} | {y[k]} |" for k in sorted(x) if x[k] != y[k])
    return dict(title="Player drop differs during " + mode,
                impact="The plugin or clients observed different results when a player dropped " + action + ".",
                rows="\n".join(rows), steps="\n".join([
                    "1. Give Alice three diamonds in her selected slot. Wait until Bob sees her holding them.",
                    "2. " + rule,
                    f"3. Drop {action} using the player drop action, with Bob watching.",
                    "4. Compare the callbacks, both hands, dropped entities and subsequent inventory contents."
                ]))
