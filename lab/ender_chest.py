"""Two independent inventories behind one ender chest, opened by actual player inputs."""
PLAYERS = ("Alice", "Bob")
PHASES = ("LOWEST", "NORMAL", "HIGH_IGNORE", "MONITOR", "CLOSE")
REASONS = ("NONE", "PLAYER", "UNKNOWN", "TELEPORT", "CANT_USE", "UNLOADED", "OPEN_NEW",
           "DISCONNECT", "DEATH", "PLUGIN")
ITEMS = (("diamond", 2), ("emerald", 3))
KINDS = ("ENDER_CHEST", "CHEST", "CRAFTING", "CREATIVE", "PLAYER", "HOPPER")


def expected(mode):
    if mode not in ("allow", "cancel"):
        raise ValueError("Unknown ender chest mode")
    contents, clients, events, views = [], [], [], []
    for player, (item, count) in zip(PLAYERS, ITEMS):
        cancelled = mode == "cancel" and player == "Alice"
        first = dict(item=item, count=count, size=27)
        contents.append(dict(**first, kind="ENDER_CHEST", matches=True, closed=True))
        shown = dict(item="air", count=0, size=0) if cancelled else first
        clients.append(dict(**shown, opened=not cancelled, other_closed=True, rest_empty=True))
        window = dict(item="air", count=0, size=5, kind="CRAFTING", view_type="CREATIVE") if cancelled else dict(
            **first, kind="ENDER_CHEST", view_type="ENDER_CHEST")
        views.append(dict(**window, player=player, owned=True, viewer=True))
        for phase in PHASES:
            if cancelled and phase in ("HIGH_IGNORE", "CLOSE"):
                continue
            events.append(dict(**first, priority=phase, player=player, owned=True, view=True,
                               kind="ENDER_CHEST", view_type="ENDER_CHEST",
                               cancelled=cancelled and phase != "LOWEST", reason="PLAYER" if phase == "CLOSE" else "NONE"))
    return dict(before=contents, clients=clients, events=events, views=views, after=[row.copy() for row in contents])


def validate(observations, mode):
    control = expected(mode)
    if set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Expected paired ender chest observations")
    for side in observations.values():
        if not isinstance(side, dict) or side.keys() != control.keys():
            raise ValueError("Incomplete ender chest observations")
        for phase, items in side.items():
            if not isinstance(items, list) or (len(items) > 48 if phase == "events" else len(items) != 2):
                raise ValueError("Invalid ender chest observation count")
            sample = control[phase][0]
            for row in items:
                if (not isinstance(row, dict) or row.keys() != sample.keys()
                        or any(type(value) is not type(sample[k]) for k, value in row.items())
                        or row["item"] not in ("diamond", "emerald", "air")
                        or not 0 <= row["size"] <= 128 or not 0 <= row["count"] <= 127):
                    raise ValueError("Invalid ender chest inventory")
                if phase != "clients" and row["kind"] not in KINDS:
                    raise ValueError("Unexpected inventory type")
                if phase in ("events", "views") and (row["player"] not in PLAYERS or row["view_type"] not in KINDS):
                    raise ValueError("Invalid inventory view")
                if phase == "events" and (row["priority"] not in PHASES or row["reason"] not in REASONS):
                    raise ValueError("Invalid ender chest callback")
    if observations["canvas"] != control:
        raise ValueError("Canvas ender chest control failed")
    return "match" if observations["rustolia"] == control else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    return run_pair(bundle, work, "ender_" + mode, accept_eula)


def report_fields(record):
    left, right = (record["observations"][key] for key in ("canvas", "rustolia"))
    rows, impact = [], []
    for phase in ("before", "clients", "views", "after"):
        for player, a, b in zip(PLAYERS, left[phase], right[phase]):
            for k in sorted(a):
                if a[k] != b[k]:
                    rows.append(f"| {phase} / {player} / {k} | {a[k]} | {b[k]} |")
            if a != b:
                impact.append(f"The {phase} reading for {player} differed.")
    a, b = left["events"], right["events"]
    rows.append(f"| Callbacks | {len(a)} | {len(b)} |")
    if a != b:
        impact.append("The Java plugin received different inventory events.")
        for i, (x, y) in enumerate(zip(a, b), 1):
            if x != y:
                rows.extend(f"| Callback {i} / {k} | {x[k]} | {y[k]} |" for k in sorted(x) if x[k] != y[k])
                break
    rule = ("Cancel only Alice's InventoryOpenEvent at NORMAL." if record["mode"] == "cancel"
            else "Leave InventoryOpenEvent unchanged.")
    return dict(title="Ender chest access differs between Rustolia and Canvas", impact=" ".join(impact),
                rows="\n".join(rows), steps="\n".join([
                    "1. Use two fresh players and one ender chest. Give Alice two diamonds and Bob three emeralds "
                    "in slot zero of their own ender chest inventories.",
                    "2. " + rule,
                    "3. Have Alice place and use the chest. Read getOpenInventory() on her entity scheduler "
                    "before the client closes it. Repeat the interaction with Bob.",
                    "4. Compare the windows and Java callbacks, then inspect both inventories on their entity schedulers."
                ]))
