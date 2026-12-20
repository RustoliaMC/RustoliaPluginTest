"""Same-chunk teleport, completion and player observations."""
MODES = ("allow", "cancel", "replace", "cause")
PHASES = ("LOWEST", "NORMAL", "HIGH_IGNORE", "MONITOR")
POSITIONS = ("start", "requested", "redirected", "bob", "other")
CAUSES = ("PLUGIN", "COMMAND", "UNKNOWN", "ENDER_PEARL", "NETHER_PORTAL", "END_PORTAL", "SPECTATE",
          "END_GATEWAY", "CONSUMABLE_EFFECT", "DISMOUNT", "EXIT_BED")


def expected(mode):
    if mode not in MODES:
        raise ValueError("Unsupported teleport")
    cancelled = mode == "cancel"
    location = {"cancel": "start", "replace": "redirected"}.get(mode, "requested")
    events = []
    for priority in PHASES:
        if cancelled and priority == "HIGH_IGNORE":
            continue
        first = priority == "LOWEST"
        target = "redirected" if mode == "replace" and not first else "requested"
        events.append({"priority": priority, "cause": "COMMAND" if mode == "cause" else "PLUGIN",
                       "from": "start", "to": target, "cancelled": cancelled and not first,
                       "owned": True, "handlers": True})
    post = [] if cancelled else [{"cause": events[0]["cause"], "from": "start", "to": location,
                                 "owned": True, "handlers": True, "after": len(events)}]
    return dict(events=events, post=post, player_events=0, success=not cancelled, post_seen=not cancelled,
                after=len(events), location=location, actor=location, observer=location, bob="bob")


def validate(observations, mode):
    control = expected(mode)
    if set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Expected a teleport pair")
    event = control["events"][0]
    post = expected("allow")["post"][0]
    for side in observations.values():
        if (not isinstance(side, dict) or side.keys() != control.keys()
                or any(type(side[k]) is not type(control[k]) for k in control)
                or any(side[k] not in POSITIONS for k in ("location", "actor", "observer", "bob"))
                or not 0 <= side["player_events"] <= 8 or len(side["post"]) > 8
                or not 0 <= side["after"] <= len(side["events"]) <= 16):
            raise ValueError("Invalid teleport observations")
        for row in side["events"]:
            if (not isinstance(row, dict) or row.keys() != event.keys()
                    or any(type(row[k]) is not type(event[k]) for k in event)
                    or row["priority"] not in PHASES or row["cause"] not in CAUSES
                    or row["from"] not in POSITIONS or row["to"] not in POSITIONS):
                raise ValueError("Invalid teleport callback")
        for row in side["post"]:
            if (not isinstance(row, dict) or row.keys() != post.keys()
                    or any(type(row[k]) is not type(post[k]) for k in post)
                    or row["cause"] not in CAUSES or row["from"] not in POSITIONS or row["to"] not in POSITIONS
                    or not 0 <= row["after"] <= len(side["events"])):
                raise ValueError("Invalid post teleport callback")
    if observations["canvas"] != control:
        raise ValueError("Canvas teleport control failed")
    return "match" if observations["rustolia"] == control else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    return run_pair(bundle, work, "teleport_" + mode, accept_eula)


def report_fields(record):
    mode = record["mode"]
    rule = {
        "allow": "Leave EntityTeleportAsyncEvent unchanged.",
        "cause": "Pass TeleportCause.COMMAND to teleportAsync.",
        "cancel": "At NORMAL cancel EntityTeleportAsyncEvent.",
        "replace": "At NORMAL call setTo with a destination two blocks east and one north of the start.",
    }[mode]
    left, right = (record["observations"][k] for k in ("canvas", "rustolia"))
    rows = [f"| {k} | {left[k]} | {right[k]} |" for k in sorted(left)
            if k != "events" and left[k] != right[k]]
    a, b = left["events"], right["events"]
    if len(a) != len(b):
        rows.append(f"| Callbacks | {len(a)} | {len(b)} |")
    for i, (x, y) in enumerate(zip(a, b), 1):
        rows.extend(f"| Callback {i} / {k} | {x[k]} | {y[k]} |" for k in sorted(x) if x[k] != y[k])
    return dict(title=f"Player.teleportAsync differs during {mode}",
                impact="The plugin or clients observe different behavior on a short teleport.",
                rows="\n".join(rows), steps="\n".join([
                    "1. Join two creative players on a flat platform inside one loaded chunk.",
                    "2. Have Alice change hotbar slots. On her entity scheduler request a teleport three blocks east.",
                    "3. " + rule,
                    "4. Compare the event, future result, scheduled player location and both clients."
                ]))
