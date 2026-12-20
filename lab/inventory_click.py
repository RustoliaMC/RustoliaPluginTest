"""Single left or right pickup in a survival player's inventory."""
MODES = ("allow", "right", "cancel", "deny", "restore", "view")
PHASES = ("LOWEST", "NORMAL", "HIGH_IGNORE", "HIGHEST", "MONITOR")
CATEGORIES = ("QUICKBAR", "CONTAINER", "OUTSIDE", "ARMOR", "RESULT", "CRAFTING", "FUEL")
ACTIONS = ("PICKUP_ALL", "PICKUP_HALF", "PICKUP_SOME", "PICKUP_ONE", "NOTHING", "UNKNOWN",
           "PLACE_ALL", "PLACE_ONE", "PLACE_SOME", "SWAP_WITH_CURSOR", "MOVE_TO_OTHER_INVENTORY")


def stack(amount):
    return dict(item="diamond" if amount else "air", count=amount)


def expected(mode):
    if mode not in MODES:
        raise ValueError("Unsupported inventory click")
    right = mode == "right"
    events = []
    result = "DEFAULT"
    for priority in PHASES:
        if priority == "NORMAL" and mode in ("cancel", "deny", "restore"):
            result = "DENY"
        if priority == "HIGH_IGNORE" and result == "DENY":
            continue
        if priority == "HIGHEST" and mode == "restore":
            result = "ALLOW"
        event = dict(priority=priority, owned=True, handlers=True, click="RIGHT" if right else "LEFT",
                     action="PICKUP_HALF" if right else "PICKUP_ALL", raw=36, slot=0, hotbar=-1,
                     category="QUICKBAR", left=not right, right=right, shift=False, current=stack(5),
                     cursor=stack(0), result=result, cancelled=result == "DENY")
        if mode == "view":
            event.update(type_name="CRAFTING", viewer=True, bottom=True, converted=0, slot_type="QUICKBAR",
                         stack=stack(5), view_cursor=stack(0))
        events.append(event)
    taken = 0 if result == "DENY" else 3 if right else 5
    return dict(events=events, hand=stack(5 - taken), cursor=stack(taken), actor=stack(5 - taken),
                observer=stack(5 - taken), carried=stack(taken))


def check_item(item):
    if (not isinstance(item, dict) or item.keys() != {"item", "count"} or item["item"] not in ("air", "diamond")
            or type(item["count"]) is not int or not 0 <= item["count"] <= 127):
        raise ValueError("Invalid click item")


def validate(observations, mode):
    control = expected(mode)
    if set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Expected two inventory observations")
    event = control["events"][0]
    for side in observations.values():
        if (not isinstance(side, dict) or side.keys() != control.keys()
                or not isinstance(side["events"], list) or len(side["events"]) > 20):
            raise ValueError("Invalid click observation")
        for k in ("hand", "cursor", "actor", "observer", "carried"):
            check_item(side[k])
        for row in side["events"]:
            if (not isinstance(row, dict) or row.keys() != event.keys()
                    or any(type(row[k]) is not type(event[k]) for k in event)
                    or row["priority"] not in PHASES or row["action"] not in ACTIONS
                    or row["click"] not in ("LEFT", "RIGHT", "SHIFT_LEFT", "SHIFT_RIGHT", "UNKNOWN")
                    or row["result"] not in ("DEFAULT", "ALLOW", "DENY") or row["category"] not in CATEGORIES
                    or any(not -999 <= row[k] <= 127 for k in row if type(row[k]) is int)):
                raise ValueError("Invalid click callback")
            for k in ("current", "cursor"):
                check_item(row[k])
            if mode == "view":
                if row["type_name"] not in ("CRAFTING", "PLAYER", "CREATIVE") or row["slot_type"] not in CATEGORIES:
                    raise ValueError("Invalid click view")
                check_item(row["stack"])
                check_item(row["view_cursor"])
    if observations["canvas"] != control:
        raise ValueError("Canvas inventory click control failed")
    return "match" if observations["rustolia"] == control else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    return run_pair(bundle, work, "click_" + mode, accept_eula)


def report_fields(record):
    mode = record["mode"]
    rule = {
        "allow": "Leave the click untouched.", "right": "Leave the click untouched.",
        "cancel": "Cancel the event at NORMAL.", "deny": "Set the event result to DENY at NORMAL.",
        "restore": "Cancel the event at NORMAL and clear cancellation at HIGHEST.",
        "view": "Read the slot and cursor through the event's inventory view.",
    }[mode]
    button = "Right" if mode == "right" else "Left"
    left, right = (record["observations"][k] for k in ("canvas", "rustolia"))
    rows = [f"| {k} | {left[k]} | {right[k]} |" for k in sorted(left) if k != "events" and left[k] != right[k]]
    a, b = left["events"], right["events"]
    if len(a) != len(b):
        rows.append(f"| Callbacks | {len(a)} | {len(b)} |")
    for i, (x, y) in enumerate(zip(a, b), 1):
        rows.extend(f"| Callback {i} / {k} | {x[k]} | {y[k]} |" for k in sorted(x) if x[k] != y[k])
    return dict(title=f"InventoryClickEvent differs on hotbar pickup ({mode})",
                impact="The plugin or players see a different result when picking up diamonds in the hotbar.",
                rows="\n".join(rows), steps="\n".join([
                    "1. In Survival, give Alice five diamonds in the first hotbar slot. Have Bob watch her hand.",
                    "2. Register InventoryClickEvent listeners. " + rule,
                    f"3. {button} click that slot with an empty cursor in the player inventory.",
                    "4. Check the event, a later hand and cursor read, Alice's inventory and Bob's view."
                ]))
