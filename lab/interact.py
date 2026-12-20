"""Result flags, click coordinates and placement from a single Mineflayer right click."""
MODES = ("allow", "hit", "cancel", "restore", "deny", "block")
PHASES = ("LOWEST", "NORMAL", "HIGH_IGNORE", "HIGHEST", "MONITOR")
ACTIONS = ("RIGHT_CLICK_BLOCK", "RIGHT_CLICK_AIR", "LEFT_CLICK_BLOCK", "LEFT_CLICK_AIR", "PHYSICAL")
FACES = ("NORTH", "WEST", "SOUTH", "EAST", "UP", "DOWN", "SELF")
RESULTS = ("DEFAULT", "ALLOW", "DENY")
HITS = ("center", "absent", "other", "unsupported")


def expected(mode):
    if mode not in MODES:
        raise ValueError("Unsupported interaction")
    events = []
    block, item = "ALLOW", "DEFAULT"
    for phase in PHASES:
        if phase == "NORMAL":
            if mode in ("cancel", "restore", "block"):
                block = "DENY"
            if mode in ("cancel", "restore", "deny"):
                item = "DENY"
        if phase == "HIGH_IGNORE" and block == "DENY":
            continue
        if phase == "HIGHEST" and mode == "restore":
            block = item = "DEFAULT"
        event = dict(priority=phase, action="RIGHT_CLICK_BLOCK", hand="HAND", face="SOUTH",
                     has_block=True, has_item=True, block_item=True, stone=True, dirt=True, stack=True,
                     target=True, handlers=True, owned=True, cancelled=block == "DENY",
                     block_use=block, item_use=item)
        if mode == "hit":
            event.update(relative="center", absolute="center")
        events.append(event)
    allowed = mode in ("allow", "hit", "restore")
    result = "dirt" if allowed else "air"
    placements = [dict(after=len(events), cancelled=False)] if allowed else []
    return dict(events=events, placements=placements, actor=result, observer=result, world=result)


def validate(observations, mode):
    control = expected(mode)
    if set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Expected two interaction observations")
    event = control["events"][0]
    for side in observations.values():
        if (not isinstance(side, dict) or side.keys() != control.keys()
                or any(type(side[k]) is not type(control[k]) for k in control)
                or any(side[k] not in ("air", "stone", "dirt") for k in ("world", "actor", "observer"))
                or len(side["events"]) > 20 or len(side["placements"]) > 4):
            raise ValueError("Invalid interaction result")
        for e in side["events"]:
            if (not isinstance(e, dict) or e.keys() != event.keys()
                    or any(type(e[k]) is not type(event[k]) for k in event)
                    or e["action"] not in ACTIONS or e["priority"] not in PHASES or e["face"] not in FACES
                    or e["hand"] not in ("HAND", "OFF_HAND", "NONE")
                    or e["block_use"] not in RESULTS or e["item_use"] not in RESULTS
                    or mode == "hit" and (e["relative"] not in HITS or e["absolute"] not in HITS)):
                raise ValueError("Invalid interaction callback")
        for p in side["placements"]:
            if (not isinstance(p, dict) or p.keys() != {"after", "cancelled"}
                    or type(p["after"]) is not int or not 0 <= p["after"] <= len(side["events"])
                    or type(p["cancelled"]) is not bool):
                raise ValueError("Invalid placement callback")
    if observations["canvas"] != control:
        raise ValueError("Canvas interaction control failed")
    return "match" if observations["rustolia"] == control else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    return run_pair(bundle, work, "interact_" + mode, accept_eula)


def report_fields(record):
    mode = record["mode"]
    rule = {
        "allow": "Leave the event untouched.",
        "hit": "Read getClickedPosition() and getInteractionPoint() in each listener.",
        "cancel": "At NORMAL, call setCancelled(true).",
        "restore": "Cancel at NORMAL and clear the cancellation at HIGHEST.",
        "deny": "At NORMAL, call setUseItemInHand(DENY).",
        "block": "At NORMAL, call setUseInteractedBlock(DENY).",
    }[mode]
    left, right = (record["observations"][k] for k in ("canvas", "rustolia"))
    rows = [f"| {k} | {left[k]} | {right[k]} |" for k in ("actor", "observer", "world", "placements")
            if left[k] != right[k]]
    a, b = left["events"], right["events"]
    if len(a) != len(b):
        rows.append(f"| Interaction callbacks | {len(a)} | {len(b)} |")
    for i, (x, y) in enumerate(zip(a, b), 1):
        rows.extend(f"| Callback {i} / {k} | {x[k]} | {y[k]} |" for k in sorted(x) if x[k] != y[k])
    return dict(title=f"PlayerInteractEvent differs on right click ({mode})",
                impact="The plugin or clients observed a different interaction while placing dirt.",
                rows="\n".join(rows), steps="\n".join([
                    "1. Give Alice eight dirt blocks in her main hand in creative. Have Bob watch the stone.",
                    "2. Listen for PlayerInteractEvent. " + rule,
                    "3. Right click the center of the south face of the stone with air in front of it.",
                    "4. Compare both use results, BlockPlaceEvent and the adjacent block for the plugin and both clients."
                ]))
