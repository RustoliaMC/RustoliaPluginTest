"""Check a player scheduler game mode request against the live clients and the event stream."""
MODES = ("allow", "cancel", "adventure", "same")
GAMES = ("CREATIVE", "SURVIVAL", "ADVENTURE", "SPECTATOR")
CLIENT_MODES = tuple(x.lower() for x in GAMES)
CAUSES = ("PLUGIN", "COMMAND", "DEFAULT_GAMEMODE", "HARDCORE_DEATH", "GAMEMODE_SWITCHER", "UNKNOWN")
PHASES = ("LOWEST", "NORMAL", "HIGH_IGNORE", "MONITOR")


def expected(mode):
    if mode not in MODES:
        raise ValueError("Unsupported game mode case")
    cancel = mode == "cancel"
    target = {"adventure": "ADVENTURE", "same": "CREATIVE"}.get(mode, "SURVIVAL")
    current = "CREATIVE" if cancel else target
    events = []
    if mode != "same":
        for phase in PHASES:
            if cancel and phase == "HIGH_IGNORE":
                continue
            events.append(dict(priority=phase, current="CREATIVE", proposed=target, cause="PLUGIN",
                               cancelled=cancel and phase != "LOWEST", owned=True, handlers=True, during_call=True))
    return dict(events=events, applied=current, later=current, flight=current == "CREATIVE", flying=False,
                actor=current.lower(), observer=current.lower(), bob="creative")


def validate(observations, mode):
    control = expected(mode)
    if set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Expected both game mode observations")
    event_fields = expected("allow")["events"][0]
    for side in observations.values():
        if (not isinstance(side, dict) or side.keys() != control.keys()
                or any(type(side[k]) is not type(control[k]) for k in control)
                or any(side[k] not in CLIENT_MODES for k in ("actor", "observer", "bob"))
                or side["applied"] not in GAMES or side["later"] not in GAMES or len(side["events"]) > 16):
            raise ValueError("Invalid game mode state")
        for event in side["events"]:
            if (not isinstance(event, dict) or event.keys() != event_fields.keys()
                    or any(type(event[k]) is not type(event_fields[k]) for k in event_fields)
                    or event["priority"] not in PHASES or event["current"] not in GAMES
                    or event["proposed"] not in GAMES or event["cause"] not in CAUSES):
                raise ValueError("Invalid game mode callback")
    if observations["canvas"] != control:
        raise ValueError("Canvas game mode control failed")
    return "match" if observations["rustolia"] == control else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    return run_pair(bundle, work, "mode_" + mode, accept_eula)


def report_fields(record):
    mode = record["mode"]
    left, right = (record["observations"][k] for k in ("canvas", "rustolia"))
    rows = [f"| {k} | {left[k]} | {right[k]} |" for k in sorted(left)
            if k != "events" and left[k] != right[k]]
    a, b = left["events"], right["events"]
    if len(a) != len(b):
        rows.append(f"| Listener calls | {len(a)} | {len(b)} |")
    for i, (x, y) in enumerate(zip(a, b), 1):
        rows.extend(f"| Callback {i} / {k} | {x[k]} | {y[k]} |" for k in sorted(x) if x[k] != y[k])
    target = {"adventure": "ADVENTURE", "same": "CREATIVE"}.get(mode, "SURVIVAL")
    rule = ("Cancel the mode change at NORMAL." if mode == "cancel" else "Leave the change uncancelled.")
    return dict(title=f"Player.setGameMode({target}) differs during {mode}",
                impact="The plugin or players see a different result after a scheduled mode request.",
                rows="\n".join(rows), steps="\n".join([
                    "1. Join two players in creative mode. Check that Bob sees Alice in creative mode.",
                    "2. Have Alice select slot 1. On her next entity tick, call " + f"setGameMode(GameMode.{target}).",
                    "3. " + rule,
                    "4. Compare the event and immediate mode with a later player read, Alice's mode and Bob's player list."
                ]))
