"""Alternate hotbar selections, checking the event, two scheduled reads and the two clients."""
SAMPLES = 48
CATEGORIES = ("previous", "requested", "mixed", "unexpected")
ITEMS = ("stick", "diamond")


def _category(value, prior, target):
    if value == target:
        return "requested"
    if value == prior:
        return "previous"
    return "unexpected"


def _summary(values):
    if "unexpected" in values:
        return "unexpected"
    return values[0] if len(set(values)) == 1 else "mixed"


def summarize(samples, empty=False):
    if len(samples) != SAMPLES:
        raise ValueError("Incomplete slot samples")
    # Report whether every transition agreed, some lagged, or every one lagged.
    # Individual positions and counts stay in the per-run logs.
    groups = {key: [] for key in ("event_slot", "event_hand", "first_slot", "first_hand",
                                  "second_slot", "second_hand", "actor", "observer")}
    for index, (row, view) in enumerate(samples, 1):
        if (type(row["number"]) is not int or row["number"] != index or row["owned"] is not True
                or any(type(row[k]) is not int for k in ("before", "first", "second"))):
            raise ValueError("Invalid scheduled sample")
        cycle = 3 if empty else 2
        target, prior = index % cycle, (index - 1) % cycle

        def hand(item, java=False):
            if empty:
                if java and item == "null":
                    return "null"
                return "air" if item == "air" else "unexpected"
            return _category(item, ITEMS[prior], ITEMS[target])

        for field, name in (("before", "event"), ("first", "first"), ("second", "second")):
            groups[name + "_slot"].append(_category(row[field], prior, target))
            groups[name + "_hand"].append(hand(row[field + "_hand"], java=True))
        for key in ("actor", "observer"):
            groups[key].append(hand(view[key]))
    return dict(selections=SAMPLES, **{key: _summary(values) for key, values in groups.items()})


def expected(empty=False):
    after = "air" if empty else "requested"
    return dict(selections=SAMPLES, event_slot="previous", event_hand="air" if empty else "previous",
                first_slot="requested", first_hand=after, second_slot="requested", second_hand=after,
                actor=after, observer=after)


def validate(observations, mode):
    if mode not in ("scheduled", "empty") or set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Expected paired scheduled slot observations")
    ref = expected(mode == "empty")
    allowed = {key: (("air", "unexpected") if value == "air" else CATEGORIES)
               for key, value in ref.items() if key != "selections"}
    if mode == "empty":
        for key in ("event_hand", "first_hand", "second_hand"):
            allowed[key] = ("air", "null", "mixed", "unexpected")
    for side in observations.values():
        if (not isinstance(side, dict) or side.keys() != ref.keys()
                or type(side["selections"]) is not int or side["selections"] != SAMPLES
                or any(side[k] not in values for k, values in allowed.items())):
            raise ValueError("Invalid scheduled slot observations")
    if observations["canvas"] != ref:
        raise ValueError("Canvas scheduled slot control failed")
    return "match" if observations["rustolia"] == ref else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    return run_pair(bundle, work, "scheduled_empty" if mode == "empty" else "scheduled_slot", accept_eula)


def report_fields(record):
    left, right = (record["observations"][k] for k in ("canvas", "rustolia"))
    rows = [f"| {k} | {left[k]} | {right[k]} |" for k in sorted(left) if left[k] != right[k]]
    initial = ("Leave slots 0, 1 and 2 empty." if record.get("mode") == "empty"
               else "Put a stick in slot zero and a diamond in slot one.")
    return dict(title="Scheduled hotbar reads differ after PlayerItemHeldEvent",
                impact="A task scheduled by the selection listener can read a different slot or hand.",
                rows="\n".join(rows), steps="\n".join([
                    f"1. {initial} Join a second player to watch.",
                    "2. Cycle those slots with Mineflayer. In PlayerItemHeldEvent at MONITOR read the slot and hand.",
                    "3. Read both again in EntityScheduler.run and a second task scheduled by the first.",
                    f"4. Wait for both tasks and both clients before the next input. Check {SAMPLES} transitions.",
                    "5. Mixed means both the previous and requested value, or both AIR and null for an empty hand."
                ]))
