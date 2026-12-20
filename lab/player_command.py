"""Compare a real plugin command, its preprocess event and player-only responses."""
MODES = ("allow", "cancel", "replace", "alias", "metadata", "usage")
PHASES = ("LOWEST", "NORMAL", "HIGH_IGNORE", "MONITOR")
VALUES = ("green", "blue", "other")
REPLIES = (*VALUES, "usage")


def expected(mode):
    if mode not in MODES:
        raise ValueError("Unsupported command test")
    events = []
    if mode in ("allow", "cancel", "replace"):
        for phase in PHASES:
            cancelled = mode == "cancel" and phase != "LOWEST"
            if cancelled and phase == "HIGH_IGNORE":
                continue
            message = "blue" if mode == "replace" and phase != "LOWEST" else "green"
            events.append(dict(priority=phase, message=message, cancelled=cancelled, owned=True, handlers=True))
    args = "blue" if mode == "replace" else "green"
    call = dict(after=len(events), actor=True, sender=True, owned=True, name=True, args=args,
                route="alias" if mode == "alias" else "main")
    if mode == "metadata":
        call.update(primary=True, alias=True, plugin=True, aliases=True, label=True, description=True, usage=True)
    reply = "usage" if mode == "usage" else args
    return dict(events=events, calls=[] if mode == "cancel" else [call],
                actor=[] if mode == "cancel" else [reply], observer=[])


def shape(value, model):
    return (isinstance(value, dict) and value.keys() == model.keys()
            and all(type(value[k]) is type(model[k]) for k in model))


def validate(observations, mode):
    control = expected(mode)
    if set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Expected both command observations")
    event = expected("allow")["events"][0]
    call = expected("metadata" if mode == "metadata" else "allow")["calls"][0]
    for side in observations.values():
        if (not shape(side, control) or len(side["events"]) > 16 or len(side["calls"]) > 4
                or any(len(side[k]) > 8 or any(v not in REPLIES for v in side[k]) for k in ("actor", "observer"))):
            raise ValueError("Invalid command observations")
        for e in side["events"]:
            if not shape(e, event) or e["priority"] not in PHASES or e["message"] not in VALUES:
                raise ValueError("Invalid preprocess event")
        for dispatched in side["calls"]:
            if (not shape(dispatched, call) or dispatched["route"] not in ("main", "alias", "other")
                    or dispatched["args"] not in VALUES or not 0 <= dispatched["after"] <= len(side["events"])):
                raise ValueError("Invalid command invocation")
    if observations["canvas"] != control:
        raise ValueError("Canvas command control failed")
    return "match" if observations["rustolia"] == control else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    return run_pair(bundle, work, "command_" + mode, accept_eula)


def report_fields(record):
    mode = record["mode"]
    rule = {
        "allow": "Leave PlayerCommandPreprocessEvent unchanged.",
        "cancel": "Cancel PlayerCommandPreprocessEvent at NORMAL.",
        "replace": "Replace the message with /rptcheck Blue 8 at NORMAL.",
        "alias": "Use the alias declared in plugin.yml.",
        "metadata": "Look up the primary command and alias, then compare the declaration to the active command.",
        "usage": "Have the executor return false so that Bukkit sends the usage text.",
    }[mode]
    left, right = (record["observations"][k] for k in ("canvas", "rustolia"))
    rows = [f"| {k} | {left[k]} | {right[k]} |" for k in ("actor", "observer") if left[k] != right[k]]
    for key in ("events", "calls"):
        a, b = left[key], right[key]
        if len(a) != len(b):
            rows.append(f"| {key} count | {len(a)} | {len(b)} |")
        for i, (x, y) in enumerate(zip(a, b), 1):
            rows.extend(f"| {key} {i} / {k} | {x[k]} | {y[k]} |" for k in sorted(x) if x[k] != y[k])
    label = "rptalias" if mode == "alias" else "rptcheck"
    return dict(title=f"Plugin command differs during {mode}",
                impact="The command invoked by a player behaves differently for the plugin or clients.",
                rows="\n".join(rows), steps="\n".join([
                    "1. Join Alice and Bob. Register the player command and alias via plugin.yml.",
                    "2. " + rule,
                    f"3. Have Alice issue /{label} Green 7 once.",
                    "4. Compare listener and executor observations with the replies received by both players."
                ]))
