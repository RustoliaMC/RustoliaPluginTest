"""A command on either side of the normal Mineflayer teleport confirmation."""
from .player_command import PHASES, shape

MODES = ("allow", "pending")
TAGS = ("move", "green", "blue")


def expected(mode):
    if mode not in MODES:
        raise ValueError("Unknown arrival mode")
    events, calls = [], []
    for tag in TAGS:
        events.extend(dict(priority=p, message=tag, cancelled=False, owned=True, handlers=True) for p in PHASES)
        calls.append(dict(after=len(events), actor=True, sender=True, owned=True, name=True, args=tag, route="main"))
    order = ["move", "green", "ack", "blue"] if mode == "pending" else ["move", "ack", "green", "blue"]
    return dict(order=order, events=events, calls=calls, actor=list(TAGS), observer=[])


def validate(observations, mode):
    ref = expected(mode)
    if set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Expected two arrival observations")
    for side in observations.values():
        if (not shape(side, ref) or side["order"] != ref["order"]
                or len(side["events"]) > 20 or len(side["calls"]) > 5):
            raise ValueError("Unconfirmed command send order or invalid arrival trace")
        for key in ("actor", "observer"):
            if len(side[key]) > 5 or any(tag not in (*TAGS, "other", "usage") for tag in side[key]):
                raise ValueError("Unexpected arrival reply")
        for e in side["events"]:
            if (not shape(e, ref["events"][0]) or e["priority"] not in PHASES
                    or e["message"] not in (*TAGS, "other")):
                raise ValueError("Invalid command event")
        for call in side["calls"]:
            if (not shape(call, ref["calls"][0]) or not 0 <= call["after"] <= len(side["events"])
                    or call["route"] not in ("main", "alias", "other") or call["args"] not in (*TAGS, "other")):
                raise ValueError("Invalid command invocation")
        # A missing sample is meaningful only between two intact dispatches.
        count = len(PHASES)
        if (len(side["events"]) < 2 * count or len(side["calls"]) < 2
                or side["events"][:count] != ref["events"][:count]
                or side["events"][-count:] != ref["events"][-count:]
                or side["calls"][0] != ref["calls"][0]
                or side["calls"][-1] != dict(ref["calls"][-1], after=len(side["events"]))
                or side["actor"][:1] != ["move"] or side["actor"][-1:] != ["blue"]):
            raise ValueError("Incomplete arrival command controls")
    if observations["canvas"] != ref:
        raise ValueError("Canvas arrival control failed")
    return "match" if observations["rustolia"] == ref else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    return run_pair(bundle, work, "arrival_" + mode, accept_eula)


def report_fields(record):
    when = "before" if record["mode"] == "pending" else "after"
    left, right = (record["observations"][s] for s in ("canvas", "rustolia"))

    def describe(side, key):
        if key == "events":
            return [(e["priority"], e["message"], e["cancelled"]) for e in side[key][len(PHASES):-len(PHASES)]]
        if key == "calls":
            return [c["args"] for c in side[key]]
        return side[key]

    rows = [f"| {k} | {describe(left, k)} | {describe(right, k)} |"
            for k in ("events", "calls", "actor", "observer") if left[k] != right[k]]
    return dict(title=f"Plugin command differs {when} teleport confirmation",
                impact="A player command during a teleport differs in event delivery, execution or reply.",
                rows="\n".join(rows), steps="\n".join([
                    "1. Join two players with the probe. Run /rptcheck Move 1 to teleport Alice three blocks.",
                    f"2. Send /rptcheck Green 7 {when} the regular confirmation of the new position.",
                    "3. Confirm both clients see Alice arrive. Then run /rptcheck Blue 8.",
                    "4. Check send order, Java preprocessing, command dispatch and replies to both players."
                ]))
