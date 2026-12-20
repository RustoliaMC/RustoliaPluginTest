"""The event's proposed items are destinations, ordered main hand then off hand."""
PRIORITIES = ("LOWEST", "NORMAL", "HIGH_IGNORE", "MONITOR")
ITEMS = ("stick", "diamond", "emerald", "air", "null")
ORIGINAL = ("stick", "diamond")
SWAPPED = ("diamond", "stick")
REPLACED = ("emerald", "air")


def expected(mode):
    if mode not in ("allow", "cancel", "replace"):
        raise ValueError("Unknown hand swap mode")
    events = []
    final = SWAPPED
    for priority in PRIORITIES:
        if priority == "HIGH_IGNORE" and mode == "cancel":
            continue
        if priority == "NORMAL" and mode == "replace":
            final = REPLACED
        events.append(dict(priority=priority, owned=True, main=final[0], off=final[1],
                           cancelled=priority != "LOWEST" and mode == "cancel"))
    if mode == "cancel":
        final = ORIGINAL
    return dict(events=events, server=list(final), actor=list(final), observer=list(final))


def validate(observations, mode):
    control = expected(mode)
    if set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Missing paired observations")
    for side in observations.values():
        if not isinstance(side, dict) or side.keys() != control.keys():
            raise ValueError("Incomplete hand swap evidence")
        for key in ("actor", "observer", "server"):
            hands = side[key]
            if not isinstance(hands, list) or len(hands) != 2 or any(item not in ITEMS for item in hands):
                raise ValueError("Invalid item pair")
        if not isinstance(side["events"], list) or len(side["events"]) > 32:
            raise ValueError("Invalid swap event stream")
        for event in side["events"]:
            if (not isinstance(event, dict) or event.keys() != control["events"][0].keys()
                    or event["main"] not in ITEMS or event["off"] not in ITEMS
                    or type(event["owned"]) is not bool or type(event["cancelled"]) is not bool
                    or event["priority"] not in PRIORITIES):
                raise ValueError("Invalid swap callback")
    if observations["canvas"] != control:
        raise ValueError("Canvas hand swap control failed")
    return "match" if observations["rustolia"] == control else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    return run_pair(bundle, work, "swap_" + mode, accept_eula)


def report_fields(record):
    left, right = (record["observations"][key] for key in ("canvas", "rustolia"))
    rows, impact = [], []
    for key, label in (("server", "Bukkit inventory"), ("actor", "Alice's inventory"),
                       ("observer", "Bob's view of Alice")):
        expected_pair, actual = (" / ".join(side[key]) for side in (left, right))
        rows.append(f"| {label} (main / off) | {expected_pair} | {actual} |")
        if actual != expected_pair:
            impact.append(f"{label} shows {actual} on Rustolia and {expected_pair} on Canvas.")
    rows.append(f"| Callbacks | {len(left['events'])} | {len(right['events'])} |")
    if left["events"] != right["events"]:
        impact.append("The plugin observed different swap callbacks or destination items.")
    instruction = {
        "allow": "Leave the event unchanged.",
        "cancel": "Cancel the event at NORMAL.",
        "replace": "At NORMAL set the main-hand item to an emerald and call `setOffHandItem(null)`.",
    }[record["mode"]]
    return dict(title="PlayerSwapHandItemsEvent differs in the " + record["mode"] + " case",
                impact=" ".join(impact), rows="\n".join(rows),
                steps="\n".join([
                    "1. Give Alice a stick in the main hand and a diamond in the off hand. Have Bob watch both.",
                    "2. Listen to PlayerSwapHandItemsEvent at LOWEST, NORMAL, HIGH with ignoreCancelled, and MONITOR.",
                    "3. " + instruction + " Have Alice press the swap key once.",
                    "4. Compare both destination items in each listener and both hands on the server and clients."
                ]))
