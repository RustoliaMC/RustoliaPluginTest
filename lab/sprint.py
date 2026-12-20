"""Natural sprint actions, cancellation and the other player's view."""
MODES = ("allow", "cancel", "restore", "stop", "veto")
PRIORITIES = ("LOWEST", "NORMAL", "HIGH_IGNORE", "HIGHEST", "MONITOR")


def expected(mode):
    if mode not in MODES:
        raise ValueError("Unsupported sprint mode")
    events, states = [], []
    for start in ([True, False] if mode in ("stop", "veto") else [True]):
        cancel = mode in ("cancel", "restore") if start else mode == "veto"
        cancelled = False
        for priority in PRIORITIES:
            if priority == "NORMAL" and cancel:
                cancelled = True
            if priority == "HIGH_IGNORE" and cancelled:
                continue
            if priority == "HIGHEST" and mode == "restore":
                cancelled = False
            events.append(dict(start=start, priority=priority, proposed=start, before=not start,
                               cancelled=cancelled, owned=True, handlers=True))
        result = start != cancelled
        states.append(dict(actor_input=start, observer=result, server=result))
    return dict(events=events, states=states)


def validate(observations, mode):
    control = expected(mode)
    if set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Expected paired sprint observations")
    for side in observations.values():
        if (not isinstance(side, dict) or side.keys() != control.keys()
                or not isinstance(side["states"], list) or len(side["states"]) != len(control["states"])
                or not isinstance(side["events"], list) or len(side["events"]) > 32):
            raise ValueError("Invalid sprint observations")
        for state, ref in zip(side["states"], control["states"]):
            if (not isinstance(state, dict) or state.keys() != ref.keys()
                    or any(type(v) is not bool for v in state.values()) or state["actor_input"] != ref["actor_input"]):
                raise ValueError("Invalid sprint action")
        for event in side["events"]:
            if (not isinstance(event, dict) or event.keys() != control["events"][0].keys()
                    or any(type(v) is not bool for k, v in event.items() if k != "priority")
                    or event["priority"] not in PRIORITIES):
                raise ValueError("Invalid sprint callback")
    if observations["canvas"] != control:
        raise ValueError("Canvas sprint control failed")
    return "match" if observations["rustolia"] == control else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    return run_pair(bundle, work, "sprint_" + mode, accept_eula)


def report_fields(record):
    mode = record["mode"]
    effect = {
        "allow": "Leave the event unchanged.",
        "cancel": "Cancel the request at NORMAL.",
        "restore": "Cancel at NORMAL, then setCancelled(false) at HIGHEST.",
        "stop": "After inspection release the sprint key and inspect again.",
        "veto": "After inspection release the key, cancel the stop request at NORMAL and inspect again.",
    }[mode]
    left, right = (record["observations"][k] for k in ("canvas", "rustolia"))
    rows = []
    for key in ("states", "events"):
        if len(left[key]) != len(right[key]):
            rows.append(f"| {key} | {len(left[key])} | {len(right[key])} |")
        for index, (x, y) in enumerate(zip(left[key], right[key]), 1):
            rows.extend(f"| {key} {index} / {k} | {x[k]} | {y[k]} |" for k in sorted(x) if x[k] != y[k])
    return dict(title=f"PlayerToggleSprintEvent differs during {mode}",
                impact="The plugin or the watching player observes different sprint behavior.",
                rows="\n".join(rows), steps="\n".join([
                    "1. Join two idle players on a stone platform.",
                    "2. Start sprinting with Mineflayer's sprint control without forward movement.",
                    "3. " + effect,
                    "4. Compare the listener trace, Player.isSprinting and Bob's view of Alice."
                ]))
