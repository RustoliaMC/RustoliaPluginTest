"""Driver for the two initial behavior checks. Keep protocol details here."""
import re

PRIORITIES = ["LOWEST", "LOW", "NORMAL", "HIGH", "HIGH_IGNORE", "HIGHEST", "MONITOR"]


def expected(mode):
    if mode not in ("allow", "cancel"):
        raise ValueError("Unknown probe mode")
    cancel = mode == "cancel"
    block = "stone" if cancel else "air"
    events = [
        dict(priority=p, player="Alice", material="stone", owned=True, cancelled=cancel and n >= 2)
        for n, p in enumerate(PRIORITIES) if p != "HIGH_IGNORE" or not cancel
    ]
    return dict(events=events, world=block, actor=block, observer=block)


def validate(observations, mode):
    """Only publish known, structured fields. Anything else needs investigation."""
    if set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Missing paired observations")
    for side in observations.values():
        if set(side) != {"events", "world", "actor", "observer"}:
            raise ValueError("Incomplete evidence")
        for key in ("world", "actor", "observer"):
            if not re.fullmatch("[a-z0-9_]{1,64}", side[key]):
                raise ValueError("Invalid material")
        if not isinstance(side["events"], list) or len(side["events"]) > 100:
            raise ValueError("Invalid event list")
        for e in side["events"]:
            if (set(e) != {"priority", "player", "material", "owned", "cancelled"}
                    or e["priority"] not in PRIORITIES or e["player"] not in ("Alice", "Bob")
                    or type(e["owned"]) is not bool or type(e["cancelled"]) is not bool
                    or not re.fullmatch("[a-z0-9_]{1,64}", e["material"])):
                raise ValueError("Invalid event payload")
    if observations["canvas"] != expected(mode):
        raise ValueError("Canvas control failed. Investigate the fixture before comparing.")
    return "match" if observations["canvas"] == observations["rustolia"] else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    return run_pair(bundle, work, mode, accept_eula)
