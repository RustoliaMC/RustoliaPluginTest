"""Compare one viewer's entity tracking, tab entry and visibility events."""
MODES = ("player", "entity", "repeat", "tab", "hidden")
TABS = ("absent", "listed", "unlisted")
RESULTS = ("ok", "unsupported", "true", "false", "illegal_state")


def expected(mode):
    if mode not in MODES:
        raise ValueError("Unknown visibility mode")
    events, steps = [], []
    tab = mode == "tab"
    for n in (1, 2):
        show = n == 2
        visible = tab or show
        state = dict(player=visible, entity=visible, reverse=True)
        if tab:
            state["listed"] = show
        else:
            events.append(dict(step=n, kind="show" if show else "hide", alice=True, bob=True,
                               visible=visible, owned=True, handlers=True))
        result = "true" if tab else "illegal_state" if mode == "hidden" and not show else "ok"
        steps.append(dict(result=result, immediate=state, later=state.copy(), bob_entity=visible,
                          bob_tab="listed" if show else "unlisted" if tab else "absent",
                          alice_entity=True, alice_tab="listed"))
    return dict(steps=steps, events=events)


def validate(observations, mode):
    control = expected(mode)
    if set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Expected paired visibility observations")
    reference = expected("player")["events"][0]
    for side in observations.values():
        if (not isinstance(side, dict) or side.keys() != control.keys()
                or not isinstance(side["events"], list) or len(side["events"]) > 16
                or not isinstance(side["steps"], list) or len(side["steps"]) != 2):
            raise ValueError("Invalid visibility observations")
        for step, ref in zip(side["steps"], control["steps"]):
            if (not isinstance(step, dict) or step.keys() != ref.keys() or step["result"] not in RESULTS
                    or any(type(step[k]) is not bool for k in ("bob_entity", "alice_entity"))
                    or any(step[k] not in TABS for k in ("bob_tab", "alice_tab"))):
                raise ValueError("Invalid visibility step")
            for phase in ("immediate", "later"):
                state = step[phase]
                if (not isinstance(state, dict) or state.keys() != ref[phase].keys()
                        or any(type(v) is not bool and (k != "listed" or v is not None) for k, v in state.items())):
                    raise ValueError("Invalid visibility state")
        for e in side["events"]:
            if (not isinstance(e, dict) or e.keys() != reference.keys()
                    or type(e["step"]) is not int or e["step"] not in (1, 2)
                    or e["kind"] not in ("show", "hide")
                    or any(type(e[k]) is not bool for k in ("alice", "bob", "owned", "handlers", "visible"))):
                raise ValueError("Invalid visibility event")
    if observations["canvas"] != control:
        raise ValueError("Canvas visibility control failed")
    return "match" if observations["rustolia"] == control else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    return run_pair(bundle, work, "vis_" + mode, accept_eula)


def report_fields(record):
    mode = record["mode"]
    action = {
        "player": "Call hidePlayer(plugin, Alice), then showPlayer(plugin, Alice).",
        "entity": "Call hideEntity(plugin, Alice), then showEntity(plugin, Alice).",
        "repeat": "Call hidePlayer twice, then showPlayer twice with the same plugin and target.",
        "tab": "Call unlistPlayer(Alice), then listPlayer(Alice).",
        "hidden": "Call hidePlayer, try listPlayer on the hidden target, then showPlayer.",
    }[mode]
    left, right = (record["observations"][k] for k in ("canvas", "rustolia"))
    rows = []
    for key in ("steps", "events"):
        if len(left[key]) != len(right[key]):
            rows.append(f"| {key} | {len(left[key])} | {len(right[key])} |")
        for i, (x, y) in enumerate(zip(left[key], right[key]), 1):
            rows.extend(f"| {key} {i} / {k} | {x[k]} | {y[k]} |" for k in sorted(x) if x[k] != y[k])
    return dict(title=f"One-way player visibility differs during {mode}",
                impact="A plugin controlling visibility sees different state or client tracking.",
                rows="\n".join(rows), steps="\n".join([
                    "1. Start with two mutually visible players in the same loaded chunk.",
                    "2. Trigger the changes by selecting successive hotbar slots as Alice.",
                    "3. Use Bob's entity scheduler. " + action,
                    "4. After each change compare visibility events, Java reads, tab lists and entity tracking."
                ]))
