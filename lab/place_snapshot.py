"""Only read the replaced state at LOWEST, before any placement changes by listeners."""
from .block_place import MATERIALS

ASSOCIATIONS = ("same", "different", "illegal_state")


def expected():
    event = dict(priority="LOWEST", owned=True, actor=True, anchored=True,
                 state_world="same", state_block="same", replaced="air")
    return dict(events=[event], actor="dirt", observer="dirt", world="dirt")


def validate(observations, mode):
    control = expected()
    if mode != "snapshot" or set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Expected paired snapshot observations")
    for side in observations.values():
        if (not isinstance(side, dict) or side.keys() != control.keys()
                or any(side[k] not in MATERIALS for k in ("actor", "observer", "world"))
                or not isinstance(side["events"], list) or len(side["events"]) > 32):
            raise ValueError("Invalid placement snapshot")
        for event in side["events"]:
            if (not isinstance(event, dict) or event.keys() != control["events"][0].keys()
                    or event["priority"] != "LOWEST" or event["replaced"] not in MATERIALS
                    or any(type(event[k]) is not bool for k in ("owned", "actor", "anchored"))
                    or any(event[k] not in ASSOCIATIONS for k in ("state_world", "state_block"))):
                raise ValueError("Invalid snapshot callback")
    if observations["canvas"] != control:
        raise ValueError("Canvas snapshot control failed")
    return "match" if observations["rustolia"] == control else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    if mode != "snapshot":
        raise ValueError("Unknown snapshot mode")
    return run_pair(bundle, work, "place_snapshot", accept_eula)


def report_fields(record):
    a, b = (record["observations"][s] for s in ("canvas", "rustolia"))
    rows = [f"| LOWEST callbacks | {len(a['events'])} | {len(b['events'])} |"]
    if b["events"]:
        for key, method in (("replaced", "getType"), ("anchored", "isPlaced"),
                            ("state_world", "getWorld"), ("state_block", "getBlock")):
            rows.append(f"| `{method}()` | {a['events'][0][key]} | {b['events'][0][key]} |")
    for key in ("world", "actor", "observer"):
        rows.append(f"| Final block ({key}) | {a[key]} | {b[key]} |")
    return dict(title="BlockPlaceEvent replaced state differs when placing dirt against stone",
                impact="Listeners inspecting the previous block cannot rely on the same state as on Canvas.",
                rows="\n".join(rows), steps="\n".join([
                    "1. Have Alice place dirt in air against the south face of stone in creative mode.",
                    "2. At LOWEST read `event.getBlockReplacedState()` without changing the event.",
                    "3. Record `isPlaced()` and compare `getWorld()` and `getBlock()` to the placed block.",
                    "4. Record each IllegalStateException separately and check the block after placement."
                ]))
