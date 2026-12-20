"""Compare Java experience state with actual and temporary client displays."""
MODES = ("points", "mending", "levels", "level", "progress", "lifetime", "convert", "display", "fake")
ACTIONS = {
    "points": "giveExp(19)",
    "mending": "giveExp(19, true)",
    "levels": "giveExpLevels(2)",
    "level": "setLevel(4)",
    "progress": "setExp(0.5f)",
    "lifetime": "setTotalExperience(123)",
    "convert": "setExperienceLevelAndProgress(19)",
    "display": "sendExperienceChange(0.25f)",
    "fake": "sendExperienceChange(0.5f, 9)",
}


def state(level=0, progress=0, points=0):
    return dict(level=level, progress=progress, points=points)


def expected(mode):
    if mode not in MODES:
        raise ValueError("Unsupported experience action")
    actual = {
        "points": state(2, 273, 19), "mending": state(2, 273, 19), "levels": state(2),
        "level": state(4), "progress": state(0, 500), "lifetime": state(0, 0, 123),
        "convert": state(2, 273), "display": state(), "fake": state(),
    }[mode]
    actor = {"display": state(0, 250), "fake": state(9, 500)}.get(mode, actual.copy())
    if mode == "convert":
        actual.update(calculated=19, needed=11, bar=11)
    level = actual["level"]
    events = [dict(before=0, after=level, level=level, owned=True, handlers=True, returned=True)] if level else []
    return dict(result="ok", immediate=actual, later=actual.copy(), events=events, actor=actor, observer_clear=True)


def validate(observations, mode):
    control = expected(mode)
    if set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Expected an experience comparison")

    def values(data, keys):
        return (isinstance(data, dict) and data.keys() == keys
                and all(type(n) is int and -(2**31) <= n < 2**31 for n in data.values()))

    for side in observations.values():
        if (not isinstance(side, dict) or side.keys() != control.keys()
                or side["result"] not in ("ok", "unsupported")
                or type(side["observer_clear"]) is not bool
                or not isinstance(side["events"], list) or len(side["events"]) > 16
                or not all(values(side[k], control[k].keys()) for k in ("immediate", "later"))
                or (side["actor"] is not None and not values(side["actor"], state().keys()))):
            raise ValueError("Invalid experience observations")
        for e in side["events"]:
            if (not isinstance(e, dict) or set(e) != {"before", "after", "level", "owned", "handlers", "returned"}
                    or not all(type(e[k]) is bool for k in ("owned", "handlers", "returned"))
                    or not all(type(e[k]) is int and 0 <= e[k] < 2**31 for k in ("before", "after", "level"))):
                raise ValueError("Invalid level change")
    if observations["canvas"] != control:
        raise ValueError("Canvas experience control failed")
    return "match" if observations["rustolia"] == control else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    return run_pair(bundle, work, "xp_" + mode, accept_eula)


def report_fields(record):
    action = ACTIONS[record["mode"]]
    left, right = (record["observations"][k] for k in ("canvas", "rustolia"))
    rows = [f"| {k} | {left[k]} | {right[k]} |" for k in sorted(left) if left[k] != right[k]]
    return dict(title=f"Player.{action} changes experience differently",
                impact="The Java plugin or the clients see different experience state.",
                rows="\n".join(rows), steps="\n".join([
                    "1. Join Alice and Bob with fresh inventories, empty experience bars and zero levels.",
                    f"2. Have Alice change slots and schedule Player.{action} on her entity scheduler.",
                    "3. Observe PlayerLevelChangeEvent, read experience immediately and again after the clients settle.",
                    "4. Compare the client updates for both players. Bar progress uses thousandths."
                ]))
