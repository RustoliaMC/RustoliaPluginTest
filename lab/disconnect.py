"""Deliberate player disconnect, confirmed by an independent client before server shutdown."""

from .ender_chest import KINDS, REASONS

QUIT_REASONS = ("DISCONNECTED", "KICKED", "TIMED_OUT", "ERRONEOUS_STATE")


def expected(mode):
    if mode not in ("idle", "chest"):
        raise ValueError("Unsupported disconnect mode")
    # Pin the observed Canvas order, including the personal crafting inventory on unload.
    events = []
    if mode == "chest":
        events.append(dict(priority="CLOSE", reason="CANT_USE", inventory="CHEST", owned=True, sync=True))
    quit_events = [dict(priority=p, reason="DISCONNECTED", owned=True, sync=True, handlers=True)
                   for p in ("LOWEST", "MONITOR")]
    events.extend(quit_events)
    events.append(dict(priority="CLOSE", reason="UNLOADED", inventory="CRAFTING", owned=True, sync=True))
    return dict(events=events, client=dict(ended=True, seen=True, chest=mode == "chest"),
                server=dict(alice_online=False, alice_found=False, bob_online=True, bob_found=True, count=1, listed=True))


def validate(observations, mode):
    control = expected(mode)
    if set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Expected both disconnect observations")
    for side in observations.values():
        if (not isinstance(side, dict) or side.keys() != control.keys() or not isinstance(side["events"], list)
                or len(side["events"]) > 16 or not isinstance(side["server"], dict)
                or side["server"].keys() != control["server"].keys()):
            raise ValueError("Invalid disconnect observation")
        if (side["client"] != control["client"] or any(type(v) is not bool for v in side["client"].values())
                or any(type(v) is not type(control["server"][k]) for k, v in side["server"].items())
                or not 0 <= side["server"]["count"] <= 2):
            raise ValueError("Invalid disconnect state or failed client control")
        for event in side["events"]:
            if not isinstance(event, dict) or event.get("priority") not in ("CLOSE", "LOWEST", "MONITOR"):
                raise ValueError("Invalid disconnect callback")
            close = event["priority"] == "CLOSE"
            template = control["events"][-1 if close else -2]
            if (event.keys() != template.keys() or any(type(v) is not type(template[k]) for k, v in event.items())
                    or event["reason"] not in (REASONS[1:] if close else QUIT_REASONS)
                    or (close and event["inventory"] not in KINDS)):
                raise ValueError("Invalid disconnect event fields")
    if observations["canvas"] != control:
        raise ValueError("Canvas disconnect control failed")
    return "match" if observations["rustolia"] == control else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    return run_pair(bundle, work, "disconnect_" + mode, accept_eula)


def report_fields(record):
    left, right = (record["observations"][key] for key in ("canvas", "rustolia"))

    def events(side):
        return ", ".join(f"{e.get('inventory', e['priority'])} ({e['reason']})" for e in side["events"]) or "None"

    rows = [f"| Callbacks in order | {events(left)} | {events(right)} |"]
    for a, b in zip(left["events"], right["events"]):
        if a["priority"] == b["priority"]:
            for key in sorted(a):
                if a[key] != b[key]:
                    rows.append(f"| {a['priority']} / {key} | {a[key]} | {b[key]} |")
    for key in sorted(left["server"]):
        a, b = (side["server"][key] for side in (left, right))
        if a != b:
            rows.append(f"| {key} | {a} | {b} |")
    start = ("Have Alice place a chest and hold the 27-slot window open." if record["mode"] == "chest"
             else "Leave both players idle with no external inventory open.")
    return dict(title="Disconnect callbacks differ while a second player remains online",
                impact="A plugin observes a different inventory and quit sequence when a player leaves.",
                rows="\n".join(rows), steps="\n".join([
                    "1. Join two fresh players. " + start,
                    "2. Record Alice's InventoryCloseEvent at MONITOR and PlayerQuitEvent at LOWEST and MONITOR.",
                    "3. Disconnect Alice from the client without sending a separate inventory close.",
                    "4. After Bob sees Alice leave, sample the online players before disconnecting Bob or stopping."
                ]))
