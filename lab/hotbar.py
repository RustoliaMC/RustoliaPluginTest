"""Programmatic selection after a settled, independently observed player input."""
from . import held_slot, player_storage

TARGETS = {"watch": None, "first": 0, "middle": 4, "last": 8, "same": 1, "negative": -1, "over": 9,
           "reply": 0, "noreply": 0, "repeat": None, "delayed": 0}
REPLIES = {"reply": ([0], []), "noreply": ([], [0]), "repeat": ([1], []), "delayed": ([0], [0])}
MODES = tuple(TARGETS)
ITEMS = {0: "stick x1", 1: "diamond x1", 4: "stick x4", 8: "diamond x8"}


def expected(mode):
    if mode not in TARGETS:
        raise ValueError("Unknown programmatic selection")
    requested = TARGETS[mode]
    valid = requested in ITEMS
    slot = requested if valid else 1
    hand = ITEMS[slot]
    action = "read" if requested is None else "accepted" if valid else "invalid"
    result = dict(before=dict(actor="diamond", observer="diamond", selected=1, corrections=[]),
                  events=held_slot.expected("allow")["events"],
                  immediate=dict(selected=slot, hand=hand, action=action),
                  later=dict(selected=slot, hand=hand, action="read"),
                  client=dict(actor=hand, observer=hand, selected=slot, otherSlot=0,
                              packets=[slot] if valid else [], other=[]))
    if mode in REPLIES:
        sent, withheld = REPLIES[mode]
        result["client"].update(sent=sent.copy(), withheld=withheld.copy())
        result["immediate"]["callbacks"] = len(result["events"])
    if mode == "delayed":
        waiting = expected("noreply")
        result["waiting"] = dict(client=waiting["client"], server=waiting["later"], callbacks=len(waiting["events"]))
    return result


def _slot(value):
    return type(value) is int and -1 <= value <= 9


def _packets(v):
    return isinstance(v, list) and len(v) <= 32 and all(_slot(n) for n in v)


def validate(observations, mode):
    ref = expected(mode)
    if set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Expected both hotbar observations")
    for side in observations.values():
        if (not isinstance(side, dict) or side.keys() != ref.keys() or side["before"] != ref["before"]
                or type(side["before"]["selected"]) is not int):
            raise ValueError("Expected a settled hotbar selection")
        events = side["events"]
        if (not isinstance(events, list) or not 4 <= len(events) <= 48
                or events[:4] != ref["events"]):
            raise ValueError("Missing natural held item callbacks")
        for e in events:
            if (not isinstance(e, dict) or e.keys() != ref["events"][0].keys()
                    or type(e["owned"]) is not bool or type(e["cancelled"]) is not bool
                    or e["priority"] not in held_slot.PRIORITIES
                    or not all(_slot(e[k]) for k in ("previous", "next", "selected"))):
                raise ValueError("Invalid hotbar event")
        client = side["client"]
        if (not isinstance(client, dict) or client.keys() != ref["client"].keys()
                or not all(_packets(client[k]) for k in ("packets", "other"))
                or not all(held_slot.valid_slot(client[k]) for k in ("selected", "otherSlot"))
                or not all(player_storage._item(client[k]) and client[k] != "null" for k in ("actor", "observer"))):
            raise ValueError("Invalid client selection evidence")
        for k in ("immediate", "later"):
            step = side[k]
            actions = ("read",) if k == "later" or TARGETS[mode] is None else ("accepted", "invalid", "bounds", "unsupported")
            if (not isinstance(step, dict) or step.keys() != ref[k].keys() or step["action"] not in actions
                    or not _slot(step["selected"]) or not player_storage._item(step["hand"])):
                raise ValueError("Invalid player task evidence")
        if mode in REPLIES:
            count = side["immediate"]["callbacks"]
            if (type(count) is not int or not 4 <= count <= len(events)
                    or any(not _packets(client[k]) or client[k] != ref["client"][k] for k in ("sent", "withheld"))
                    or client["packets"] != ref["client"]["packets"]):
                raise ValueError("Unconfirmed selection exchange or callback count")
        if mode == "delayed":
            waiting = side["waiting"]
            if (not isinstance(waiting, dict) or waiting.keys() != ref["waiting"].keys()
                    or type(waiting["callbacks"]) is not int
                    or not side["immediate"]["callbacks"] <= waiting["callbacks"] <= len(events)):
                raise ValueError("Invalid callback count before delayed reply")
            # Validate the intermediate view just as strictly as a whole no-reply trial.
            sample = dict(events=events[:waiting["callbacks"]], before=side["before"], immediate=side["immediate"],
                          later=waiting["server"], client=waiting["client"])
            validate(dict(canvas=expected("noreply"), rustolia=sample), "noreply")
    if observations["canvas"] != ref:
        raise ValueError("Canvas programmatic selection control failed")
    return "match" if observations["rustolia"] == ref else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    return run_pair(bundle, work, "hotbar_" + mode, accept_eula)


def report_fields(record):
    requested = TARGETS[record["mode"]]
    call = "Keep the current selection." if requested is None else f"Call setHeldItemSlot({requested})."
    call += {"reply": " Let Mineflayer send the slot back.",
             "noreply": " Withhold Mineflayer's reply for slot zero.",
             "delayed": " Wait three seconds. Compare both clients and Java before releasing the slot reply.",
             "repeat": " Have the client send slot one again."}.get(record["mode"], "")
    left, right = (record["observations"][k] for k in ("canvas", "rustolia"))
    rows = [f"| {k} | {left[k]} | {right[k]} |" for k in sorted(left) if left[k] != right[k]]
    return dict(title=f"Player hotbar selection differs during {record['mode']}",
                impact="A Java plugin may see a different active item than the player or a nearby observer.",
                rows="\n".join(rows), steps="\n".join([
                    "1. Put one and four sticks in slots 0 and 4, and one and eight diamonds in slots 1 and 8.",
                    "2. Switch from slot 0 to 1. Confirm both players see a diamond in hand.",
                    "3. Run a task on the player scheduler. " + call,
                    "4. Inspect the new index and hand immediately, on each client, and in a later player task.",
                    "5. Compare incoming selection packets and any additional held item events."
                ]))
