"""Direct and effective permission checks after each natural player input."""

MODES = ("grant", "deny", "string", "object", "stacked", "duplicate")


def expected(mode):
    if mode not in MODES:
        raise ValueError("Unknown temporary permission test")
    unset = mode in ("object", "string")
    granted = mode not in ("deny", "stacked")
    states, events = [], []
    for step in range(1, 4 if mode == "duplicate" else 3):
        initial = step == 1
        present = initial or mode == "stacked"
        allowed = granted if initial else mode == "stacked"
        source = "selected" if initial else "prior" if present else "none"
        if initial:
            result = "added"
        elif unset:
            result = "unset"
        elif step == 3:
            result = "false"
        else:
            events.append(dict(step=step, same=True, owner=True, owned=True))
            result = "removed" if mode == "deny" else "true"
        state = dict(string=allowed, object=allowed, set=present, object_set=present,
                     owner=True, player=True, listener=True, mapped=granted if initial or not unset else None,
                     count=int(present), effective=allowed if present else None, info_player=present,
                     attachment=source, isolated=True)
        states.append(dict(result=result, immediate=state, later=state.copy(),
                           actor=["yes" if allowed else "no"], observer=[]))
    return dict(steps=states, events=events)


def _state(value):
    bits = ("string", "object", "set", "object_set", "owner", "player", "listener", "info_player", "isolated")
    return (isinstance(value, dict)
            and value.keys() == {*bits, "mapped", "effective", "count", "attachment"}
            and all(type(value[k]) is bool for k in bits)
            and all(value[k] is None or type(value[k]) is bool for k in ("mapped", "effective"))
            and type(value["count"]) is int and 0 <= value["count"] <= 64
            and value["attachment"] in ("selected", "prior", "default", "other", "none"))


def _valid_step(step):
    return (isinstance(step, dict) and step.keys() == {"result", "immediate", "later", "actor", "observer"}
            and step["result"] in ("added", "unset", "removed", "true", "false", "unsupported", "invalid", "missing")
            and _state(step["immediate"]) and _state(step["later"])
            and all(isinstance(step[k], list) and len(step[k]) <= 8 and
                    all(message in ("yes", "no", "other") for message in step[k]) for k in ("actor", "observer")))


def validate(observations, mode):
    control = expected(mode)
    n = len(control["steps"])
    if set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Expected two permission observations")
    for side in observations.values():
        if (not isinstance(side, dict) or side.keys() != control.keys()
                or not isinstance(side["steps"], list) or len(side["steps"]) != n
                or not all(_valid_step(step) for step in side["steps"])
                or not isinstance(side["events"], list) or len(side["events"]) > 8
                or any(not isinstance(e, dict) or e.keys() != {"step", "same", "owner", "owned"}
                       or type(e["step"]) is not int or not 1 <= e["step"] <= n
                       or not all(type(e[k]) is bool for k in ("same", "owner", "owned"))
                       for e in side["events"])):
            raise ValueError("Invalid permission data")
    if observations["canvas"] != control:
        raise ValueError("Canvas permission control failed")
    return "match" if observations["rustolia"] == control else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    return run_pair(bundle, work, "perm_" + mode, accept_eula)

def report_fields(record):
    mode = record["mode"]
    change = {
        "grant": "Grant the node by name. Call the returned attachment's remove method.",
        "deny": "Deny the node by name, then call Player.removeAttachment.",
        "string": "Use setPermission then unsetPermission on a new attachment by mixed-case name.",
        "object": "Use setPermission then unsetPermission on a new attachment with a Permission object.",
        "stacked": "Add a grant and a denial by name, then remove the denial.",
        "duplicate": "Grant the node by name and call remove once, then again on a third selection.",
    }[mode]
    left, right = (record["observations"][k] for k in ("canvas", "rustolia"))
    rows = []
    for index, (a, b) in enumerate(zip(left["steps"], right["steps"]), 1):
        for k in ("actor", "observer", "result"):
            if a[k] != b[k]:
                rows.append(f"| {index} / {k} | {a[k]} | {b[k]} |")
        for phase in ("immediate", "later"):
            x, y = a[phase], b[phase]
            rows.extend(f"| {index} / {phase} / {k} | {x[k]} | {y[k]} |" for k in sorted(x) if x[k] != y[k])
    if left["events"] != right["events"]:
        rows.append(f'| removal callbacks | {left["events"]} | {right["events"]} |')
    return dict(title=f"PermissionAttachment behavior differs for {mode}",
                impact="A plugin sees a different temporary permission or removal callback.",
                rows="\n".join(rows), steps="\n".join([
                    "1. Start with two players without rustoliaprobe.temporary. Select successive slots on Alice.",
                    "2. " + change,
                    "3. Install a removal callback on the tested attachment when added.",
                    "4. Check string and object queries, effective entries and both clients after each operation."
                ]))
