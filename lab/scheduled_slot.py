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


def summarize(samples):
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
        target, prior = index % 2, 1 - index % 2
        for field, name in (("before", "event"), ("first", "first"), ("second", "second")):
            groups[name + "_slot"].append(_category(row[field], prior, target))
            groups[name + "_hand"].append(_category(row[field + "_hand"], ITEMS[prior], ITEMS[target]))
        for key in ("actor", "observer"):
            groups[key].append(_category(view[key], ITEMS[prior], ITEMS[target]))
    return dict(selections=SAMPLES, **{key: _summary(values) for key, values in groups.items()})


def expected():
    return dict(selections=SAMPLES, event_slot="previous", event_hand="previous",
                first_slot="requested", first_hand="requested", second_slot="requested", second_hand="requested",
                actor="requested", observer="requested")


def validate(observations, mode):
    if mode != "scheduled" or set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Expected paired scheduled slot observations")
    ref = expected()
    for side in observations.values():
        if (not isinstance(side, dict) or side.keys() != ref.keys()
                or type(side["selections"]) is not int or side["selections"] != SAMPLES
                or any(v not in CATEGORIES for k, v in side.items() if k != "selections")):
            raise ValueError("Invalid scheduled slot observations")
    if observations["canvas"] != ref:
        raise ValueError("Canvas scheduled slot control failed")
    return "match" if observations["rustolia"] == ref else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    return run_pair(bundle, work, "scheduled_slot", accept_eula)


def report_fields(record):
    left, right = (record["observations"][k] for k in ("canvas", "rustolia"))
    rows = [f"| {k} | {left[k]} | {right[k]} |" for k in sorted(left) if left[k] != right[k]]
    return dict(title="Scheduled hotbar reads differ after PlayerItemHeldEvent",
                impact="A task scheduled by the selection listener can read a different slot or hand.",
                rows="\n".join(rows), steps="\n".join([
                    "1. Put a stick in slot zero and a diamond in slot one. Join a second player to watch.",
                    "2. Alternate those slots with Mineflayer. In PlayerItemHeldEvent at MONITOR read the slot and hand.",
                    "3. Read both again in EntityScheduler.run and a second task scheduled by the first.",
                    f"4. Wait for both tasks and both clients before the next input. Check {SAMPLES} transitions.",
                    "5. Mixed means some readings returned the previous value and others the requested value."
                ]))
