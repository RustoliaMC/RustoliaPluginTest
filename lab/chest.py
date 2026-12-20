"""Ordinary chest event routing, window identity and user-initiated closing."""

from .ender_chest import KINDS, PHASES, PLAYERS, REASONS

MODES = ("allow", "cancel", "reason", "view")
CHEST = dict(kind="CHEST", size=27, empty=True, view_type="CHEST", viewer=True, bottom=True)


def expected(mode):
    if mode not in MODES:
        raise ValueError("Unknown chest mode")
    clients, events, views = [], [], []
    for player in PLAYERS:
        denied = mode == "cancel" and player == "Alice"
        clients.append(dict(opened=not denied, size=0 if denied else 27, item="air", count=0,
                            other_closed=True, rest_empty=True))
        if mode == "view":
            views.append(dict(**CHEST, player=player))
        for priority in PHASES:
            if denied and priority in ("HIGH_IGNORE", "CLOSE"):
                continue
            event = dict(player=player, priority=priority, cancelled=denied and priority != "LOWEST",
                         owned=True, handlers=True, sync=True)
            if mode == "reason" and priority == "CLOSE":
                event["reason"] = "PLAYER"
            if mode == "view":
                event.update(**CHEST, inventory="CHEST")
            events.append(event)
    return dict(clients=clients, events=events, views=views, closed=[True, True])


def _validate_row(row, template):
    if not isinstance(row, dict) or row.keys() != template.keys() or any(
            type(row[k]) is not type(v) for k, v in template.items()):
        raise ValueError("Invalid chest observation fields")
    for k, values in (("player", PLAYERS), ("priority", PHASES), ("reason", REASONS[1:]),
                      ("kind", KINDS), ("view_type", KINDS), ("inventory", KINDS), ("item", ("air", "chest"))):
        if k in row and row[k] not in values:
            raise ValueError("Invalid chest observation value")
    if not 0 <= row.get("size", 0) <= 128 or not 0 <= row.get("count", 0) <= 127:
        raise ValueError("Invalid chest size or count")


def validate(observations, mode):
    control = expected(mode)
    if set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Expected both chest observations")
    for side in observations.values():
        if (not isinstance(side, dict) or side.keys() != control.keys()
                or any(not isinstance(items, list) for items in side.values())
                or len(side["closed"]) != 2 or any(type(v) is not bool for v in side["closed"])
                or len(side["clients"]) != 2 or len(side["views"]) != len(control["views"])
                or len(side["events"]) > 48):
            raise ValueError("Invalid chest observation counts")
        for phase in ("clients", "views", "events"):
            for row in side[phase]:
                last = phase == "events" and isinstance(row, dict) and row.get("priority") == "CLOSE"
                _validate_row(row, control[phase][-1 if last else 0])
        if mode in ("reason", "view") and side["clients"] != control["clients"]:
            raise ValueError("Both players must see and close the same empty chest")
    if observations["canvas"] != control:
        raise ValueError("Canvas chest control failed")
    return "match" if observations["rustolia"] == control else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    return run_pair(bundle, work, "chest_" + mode, accept_eula)


def report_fields(record):
    mode = record["mode"]
    left, right = (record["observations"][k] for k in ("canvas", "rustolia"))
    rows = []
    for phase in ("clients", "events", "views", "closed"):
        a, b = left[phase], right[phase]
        if len(a) != len(b):
            rows.append(f"| {phase} count | {len(a)} | {len(b)} |")
        for i, (x, y) in enumerate(zip(a, b), 1):
            if x == y:
                continue
            if phase == "closed":
                rows.append(f"| Closed for {PLAYERS[i - 1]} | {x} | {y} |")
            else:
                for k in sorted(x.keys() | y.keys()):
                    if x.get(k) != y.get(k):
                        rows.append(f"| {phase} {i} / {k} | {x.get(k)} | {y.get(k)} |")
    focus = dict(allow="event delivery", cancel="cancellation", reason="the close reason", view="the inventory view")
    rule = ("Cancel only Alice's open at NORMAL." if mode == "cancel" else "Leave both opens uncancelled.")
    return dict(title="Ordinary chest differs in " + focus[mode],
                impact="A plugin sees different results for " + focus[mode] + " during normal player access.",
                rows="\n".join(rows), steps="\n".join([
                    "1. Have Alice place an empty, single chest and switch to an empty hand.",
                    "2. " + rule,
                    "3. Have Alice open it, wait for the slots and close it from the client if it opens. Repeat with Bob.",
                    "4. Compare client windows with Java open and close callbacks and the scheduled inventory checks."
                ]))
