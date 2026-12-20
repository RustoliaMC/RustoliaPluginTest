"""Compare live potion effects, subsequent changes and player metadata."""
from .held_slot import PRIORITIES

MODES = ("add", "cancel", "remove", "veto", "stronger", "prevent", "weaker", "force")


def description(amplifier, speed=False):
    if amplifier is None:
        return None
    label = "speed" if speed else "invisibility"
    return {label: True, "amplifier": amplifier, "duration": -1, "infinite": True,
            "ambient": False, "particles": False, "icon": True}


def state(amplifier, speed=False):
    active = amplifier is not None
    return dict(has=active, effect=description(amplifier, speed), count=int(active), listed=active,
                invisible=active and not speed)


def expected(mode):
    speed = mode.startswith("speed_")
    mode = mode.removeprefix("speed_")
    if mode not in MODES:
        raise ValueError("Unknown potion mode")
    events, steps = [], []
    weaker = mode in ("weaker", "force")
    active = None
    for step in ((1,) if mode in ("add", "cancel") else (1, 2)):
        cancel = mode == "cancel" or (step == 2 and mode == "veto")
        remove = step == 2 and mode in ("remove", "veto")
        action = "ADDED" if step == 1 else "REMOVED" if remove else "CHANGED"
        override = not weaker if action == "CHANGED" else None
        new = None if remove else int((step == 1) == weaker)
        for priority in PRIORITIES:
            if priority == "NORMAL" and action == "CHANGED" and mode in ("force", "prevent"):
                override = mode == "force"
            if priority == "HIGH_IGNORE" and cancel:
                continue
            events.append(dict(step=step, priority=priority, action=action, plugin=True, source=False, modified=True,
                               old=description(active, speed), new=description(new, speed), override=override,
                               cancelled=cancel and priority != "LOWEST", owned=True, handlers=True))
        accepted = not cancel and override is not False
        # On Canvas the effect collection changes before the entity flag is refreshed.
        previous_flag = not speed and active is not None
        # With equal infinite durations, forcing the weaker change returns
        # true but leaves the stronger amplifier in the collection and on the client.
        if accepted and not (step == 2 and mode == "force"):
            active = new
        result = "void" if remove else str(accepted).lower()
        packet = None if active is None else dict(amplifier=active, duration=-1)
        immediate = dict(state(active, speed), invisible=previous_flag)
        steps.append(dict(result=result, immediate=immediate, later=state(active, speed), actor=packet,
                          actor_flag=not speed and active is not None, observer=None,
                          observer_flag=not speed and active is not None,
                          observer_clear=True))
    return dict(events=events, steps=steps)


def _valid(value, spec):
    if spec in ("effect", "speed"):
        shape = description(0, spec == "speed")
        return value is None or _valid(value, {k: type(v) for k, v in shape.items()})
    if spec == "packet":
        return value is None or _valid(value, {"amplifier": int, "duration": int})
    if isinstance(spec, dict):
        return (isinstance(value, dict) and value.keys() == spec.keys()
                and all(_valid(value[k], match) for k, match in spec.items()))
    if isinstance(spec, tuple):
        return any(type(v) is type(value) and v == value for v in spec)
    return type(value) is spec and (spec is not int or -(2**31) <= value < 2**31)


def validate(observations, mode):
    control = expected(mode)
    if set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Expected potion pair")
    effect = "speed" if mode.startswith("speed_") else "effect"
    java = dict(has=bool, effect=effect, count=int, listed=bool, invisible=bool)
    steps = dict(result=("true", "false", "void", "unsupported"), immediate=java, later=java,
                 actor="packet", actor_flag=bool, observer="packet", observer_flag=bool, observer_clear=bool)
    events = dict(step=tuple(range(1, 1 + len(control["steps"]))), priority=PRIORITIES,
                  action=("ADDED", "CHANGED", "CLEARED", "REMOVED"), plugin=bool, source=bool, modified=bool,
                  old=effect, new=effect, override=(None, False, True), cancelled=bool, owned=bool, handlers=bool)
    for side in observations.values():
        if (not isinstance(side, dict) or side.keys() != control.keys()
                or not isinstance(side["steps"], list) or len(side["steps"]) != len(control["steps"])
                or not all(_valid(step, steps) for step in side["steps"])
                or not isinstance(side["events"], list) or len(side["events"]) > 32
                or not all(_valid(event, events) for event in side["events"])):
            raise ValueError("Invalid potion observations")
    if observations["canvas"] != control:
        raise ValueError("Canvas potion control failed")
    return "match" if observations["rustolia"] == control else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    return run_pair(bundle, work, "potion_" + mode, accept_eula)


def report_fields(record):
    effect = "speed" if record["mode"].startswith("speed_") else "invisibility"
    mode = record["mode"].removeprefix("speed_")
    action = {
        "add": "Leave the addition unchanged.",
        "cancel": "Cancel the addition at NORMAL.",
        "remove": "Remove the effect after the first inspection.",
        "veto": "Request removal, then cancel the removal at NORMAL.",
        "stronger": "Apply a second effect with amplifier one.",
        "prevent": "Apply a stronger effect and setOverride(false) at NORMAL.",
        "weaker": "Apply a second effect with amplifier zero.",
        "force": "Apply a weaker effect and setOverride(true) at NORMAL.",
    }[mode]
    initial = 1 if mode in ("force", "weaker") else 0
    left, right = (record["observations"][k] for k in ("canvas", "rustolia"))
    rows = []
    for key in ("steps", "events"):
        if len(left[key]) != len(right[key]):
            rows.append(f"| {key} | {len(left[key])} | {len(right[key])} |")
        for i, (x, y) in enumerate(zip(left[key], right[key]), 1):
            rows.extend(f"| {key} {i} / {k} | {x[k]} | {y[k]} |" for k in sorted(x) if x[k] != y[k])
    return dict(title=f"EntityPotionEffectEvent differs during {effect} {mode}",
                impact="The plugin or clients see different effect state.",
                rows="\n".join(rows), steps="\n".join([
                    "1. Have Alice select the next hotbar slot while Bob watches.",
                    f"2. Schedule infinite {effect} on Alice at amplifier {initial} with only the icon enabled.",
                    "3. " + action,
                    "4. After each action inspect the callbacks, effect getters, client effects and invisibility flags."
                ]))
