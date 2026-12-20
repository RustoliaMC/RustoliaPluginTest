"""Client hotbar selection, correction and equipment broadcast."""
PRIORITIES = ("LOWEST", "NORMAL", "HIGH_IGNORE", "MONITOR")
ITEMS = ("stick", "diamond", "air")


def expected(mode):
    if mode not in ("allow", "cancel"):
        raise ValueError("Unknown selection mode")
    cancel = mode == "cancel"
    item = "stick" if cancel else "diamond"
    slot = 0 if cancel else 1
    return dict(events=[dict(priority=p, previous=0, next=1, selected=0, owned=True,
                             cancelled=cancel and p != "LOWEST")
                        for p in PRIORITIES if p != "HIGH_IGNORE" or not cancel],
                server_slot=slot, actor_slot=slot, actor=item, observer=item, server_hand=item,
                corrections=[0] if cancel else [])


def valid_slot(value):
    return type(value) is int and 0 <= value <= 8


def validate(observations, mode):
    control = expected(mode)
    if set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Missing paired observations")
    for side in observations.values():
        if not isinstance(side, dict) or side.keys() != control.keys():
            raise ValueError("Incomplete hotbar evidence")
        if any(side[k] not in ITEMS for k in ("actor", "observer", "server_hand")):
            raise ValueError("Unexpected held item")
        if not all(valid_slot(side[k]) for k in ("actor_slot", "server_slot")):
            raise ValueError("Invalid hotbar index")
        corrections = side["corrections"]
        if not isinstance(corrections, list) or len(corrections) > 20 or not all(map(valid_slot, corrections)):
            raise ValueError("Invalid correction packets")
        events = side["events"]
        if not isinstance(events, list) or len(events) > 32:
            raise ValueError("Invalid event sequence")
        for e in events:
            if (not isinstance(e, dict) or e.keys() != control["events"][0].keys()
                    or e["priority"] not in PRIORITIES or type(e["owned"]) is not bool
                    or type(e["cancelled"]) is not bool
                    or not all(valid_slot(e[k]) for k in ("previous", "next"))
                    or not (valid_slot(e["selected"]) if e["owned"] else e["selected"] == -1)):
                raise ValueError("Invalid held item callback")
    if observations["canvas"] != control:
        raise ValueError("Canvas hotbar control failed")
    return "match" if observations["rustolia"] == control else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    return run_pair(bundle, work, "slot_" + mode, accept_eula)


def report_fields(record):
    left, right = (record["observations"][key] for key in ("canvas", "rustolia"))
    cancelled = record["mode"] == "cancel"
    rows, changes = [], []
    for key, label in (("server_slot", "Bukkit selected slot"), ("server_hand", "Bukkit main hand"),
                       ("actor_slot", "Alice's selected slot"), ("actor", "Alice's held item"),
                       ("observer", "Bob's view of Alice's main hand"), ("corrections", "Slot packets to Alice")):
        rows.append(f"| {label} | `{left[key]}` | `{right[key]}` |")
        if left[key] != right[key]:
            changes.append(f"{label} was `{right[key]}` on Rustolia and `{left[key]}` on Canvas.")
    def describe(events):
        return ", ".join(e["priority"] + (" (cancelled)" if e["cancelled"] else "") for e in events) or "None"
    rows.append(f"| Callbacks | {describe(left['events'])} | {describe(right['events'])} |")
    if left["events"] != right["events"]:
        changes.append("The plugin received different PlayerItemHeldEvent callbacks or slot values.")
    rule = "Cancel at NORMAL." if cancelled else "Leave the event uncancelled."
    return dict(title="Hotbar state or callbacks differ after selecting a new slot" if not cancelled else
                "Hotbar selection differs after cancelling PlayerItemHeldEvent",
                rows="\n".join(rows), impact=" ".join(changes),
                steps="\n".join([
                    "1. Connect Alice and Bob near each other with the Java probe enabled.",
                    "2. Give Alice a stick in selected slot 0 and a diamond in slot 1. Confirm Bob sees the stick.",
                    "3. Listen at LOWEST, NORMAL, HIGH with ignoreCancelled, and MONITOR. " + rule,
                    "4. Have Alice select slot 1. Compare callback values, inventory, correction packets and both clients."
                ]))
