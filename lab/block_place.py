"""Natural main-hand placement with separate cancellation and build permissions."""
PRIORITIES = ("LOWEST", "NORMAL", "HIGH_IGNORE", "MONITOR")
MATERIALS = ("air", "dirt", "stone", "unknown")
FLAGS = ("actor", "owned", "same_position", "cancelled", "can_build")


def expected(mode):
    if mode not in ("allow", "cancel", "deny"):
        raise ValueError("Unknown placement mode")
    block = "dirt" if mode == "allow" else "air"
    events = []
    for p in PRIORITIES:
        if mode == "cancel" and p == "HIGH_IGNORE":
            continue
        events.append(dict(priority=p, hand="HAND", item="dirt", placed="dirt", replaced="air",
                           against="stone", actor=True, owned=True, same_position=True,
                           can_build=mode != "deny" or p == "LOWEST",
                           cancelled=mode == "cancel" and p != "LOWEST"))
    return dict(events=events, actor=block, observer=block, world=block)


def validate(observations, mode):
    control = expected(mode)
    if set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Missing paired observations")
    for side in observations.values():
        if not isinstance(side, dict) or side.keys() != control.keys():
            raise ValueError("Incomplete placement evidence")
        if any(side[k] not in MATERIALS for k in ("actor", "observer", "world")):
            raise ValueError("Unexpected placed block")
        if not isinstance(side["events"], list) or len(side["events"]) > 32:
            raise ValueError("Invalid placement event stream")
        for e in side["events"]:
            if (not isinstance(e, dict) or e.keys() != control["events"][0].keys()
                    or e["priority"] not in PRIORITIES or e["hand"] not in ("HAND", "OFF_HAND")
                    or any(type(e[k]) is not bool for k in FLAGS)
                    or any(e[k] not in MATERIALS for k in ("against", "placed", "replaced", "item"))):
                raise ValueError("Invalid placement callback")
    if observations["canvas"] != control:
        raise ValueError("Canvas placement control failed")
    return "match" if observations["rustolia"] == control else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    return run_pair(bundle, work, "place_" + mode, accept_eula)


def report_fields(record):
    before, after = (record["observations"][key] for key in ("canvas", "rustolia"))
    rows, impact = [], []
    for key, label in (("actor", "Alice's client"), ("observer", "Bob's client"), ("world", "Bukkit world")):
        rows.append(f"| {label} | {before[key]} | {after[key]} |")
        if before[key] != after[key]:
            impact.append(f"{label} shows {after[key]} on Rustolia and {before[key]} on Canvas.")
    a, b = before["events"], after["events"]
    rows.append(f"| Callbacks | {len(a)} | {len(b)} |")
    if a != b:
        for i, (x, y) in enumerate(zip(a, b), 1):
            if x != y:
                for k in sorted(x):
                    if x[k] != y[k]:
                        rows.append(f"| Callback {i}, {k} | {x[k]} | {y[k]} |")
                break
        impact.append("The plugin observed different placement callbacks or block data.")
    rule = {"allow": "Leave placement untouched.", "cancel": "Cancel the event at NORMAL.",
            "deny": "Call setBuild(false) at NORMAL without cancelling the event."}[record["mode"]]
    return dict(title="BlockPlaceEvent differs for the " + record["mode"] + " case",
                impact=" ".join(impact), rows="\n".join(rows), steps="\n".join([
                    "1. Place a stone support with air against its south face. Give Alice eight dirt blocks in creative mode.",
                    "2. Listen at LOWEST, NORMAL, HIGH with ignoreCancelled and MONITOR. " + rule,
                    "3. Have Alice use her main hand on the south face of the stone while Bob watches.",
                    "4. Compare the event and replaced state with both clients and a later Bukkit read on the owning region."
                ]))
