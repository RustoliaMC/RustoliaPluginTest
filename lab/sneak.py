"""One shift input, its event callbacks and the separately observed crouching state."""
from .held_slot import PRIORITIES


def expected(mode):
    if mode not in ("allow", "cancel"):
        raise ValueError("Unknown sneak mode")
    cancel = mode == "cancel"
    return dict(actor_input=True, observer=not cancel, server=not cancel, flags=32,
                inputs=[dict(flags=32, owned=True, handlers=True)],
                events=[dict(priority=p, proposed=True, before=False, cancelled=cancel and p != "LOWEST",
                             owned=True, handlers=True)
                        for p in PRIORITIES if not cancel or p != "HIGH_IGNORE"])


def valid_flags(value):
    return type(value) is int and 0 <= value < 128


def validate(observations, mode):
    control = expected(mode)
    if set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Expected paired sneak observations")
    for side in observations.values():
        if (not isinstance(side, dict) or side.keys() != control.keys() or side["actor_input"] is not True
                or any(type(side[key]) is not bool for key in ("observer", "server"))
                or not valid_flags(side["flags"])):
            raise ValueError("Invalid sneak input or player state")
        for key, field in (("inputs", "flags"), ("events", "priority")):
            if not isinstance(side[key], list) or len(side[key]) > 32:
                raise ValueError("Invalid sneak event stream")
            for event in side[key]:
                if (not isinstance(event, dict) or event.keys() != control[key][0].keys()
                        or any(type(v) is not bool for k, v in event.items() if k != field)
                        or (key == "inputs" and not valid_flags(event["flags"]))
                        or (key == "events" and event["priority"] not in PRIORITIES)):
                    raise ValueError("Invalid sneak callback")
    if observations["canvas"] != control:
        raise ValueError("Canvas sneak control failed")
    return "match" if observations["rustolia"] == control else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    return run_pair(bundle, work, "sneak_" + mode, accept_eula)


def report_fields(record):
    left, right = (record["observations"][name] for name in ("canvas", "rustolia"))
    rows, impact = [], []
    for key, label in (("inputs", "PlayerInputEvent"), ("events", "PlayerToggleSneakEvent"),
                       ("flags", "Bukkit input mask"), ("server", "Bukkit sneaking"),
                       ("observer", "Bob sees Alice crouching")):
        a, b = left[key], right[key]
        if isinstance(a, list):
            if a != b:
                impact.append(f"The plugin received different {label} callbacks.")
            label += " callbacks"
            a, b = len(a), len(b)
        elif a != b:
            impact.append(f"{label} was {b} on Rustolia and {a} on Canvas.")
        rows.append(f"| {label} | {a} | {b} |")
    rule = ("Cancel PlayerToggleSneakEvent at NORMAL." if record["mode"] == "cancel"
            else "Leave the event untouched.")
    return dict(title="Sneak key input differs in the " + record["mode"] + " case",
                impact=" ".join(impact), rows="\n".join(rows),
                steps="\n".join([
                    "1. Have Alice and Bob stand facing the same stone block on a platform.",
                    "2. Listen for PlayerInputEvent and PlayerToggleSneakEvent. " + rule,
                    "3. Hold only the sneak key on Alice. Observe her from Bob's client.",
                    "4. Compare the callbacks, current input and sneaking state on Alice's entity scheduler."
                ]))
