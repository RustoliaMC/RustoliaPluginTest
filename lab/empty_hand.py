"""Empty hand accessors during the natural selection and a settled inspection."""

HANDS = ("main", "off", "hand_slot", "off_slot", "equipment_main", "equipment_off",
         "equipment_slot", "equipment_off_slot")
READS = ("air", "nonempty_air", "null", "unsupported", "other")


def expected():
    state = dict(storage="null", same=True, **dict.fromkeys(HANDS, "air"))
    return dict(event=state, later=state.copy(), actor="air", observer="air")


def validate(observations, mode):
    if mode != "hands" or set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Expected paired empty hand observations")
    ref = expected()
    for side in observations.values():
        if (not isinstance(side, dict) or side.keys() != ref.keys()
                or any(side[k] not in ("air", "other") for k in ("actor", "observer"))):
            raise ValueError("Invalid hand observations")
        for phase in ("event", "later"):
            row = side[phase]
            if (not isinstance(row, dict) or row.keys() != ref[phase].keys() or type(row["same"]) is not bool
                    or any(row[k] not in READS for k in (*HANDS, "storage"))):
                raise ValueError("Invalid hand read")
    if observations["canvas"] != ref:
        raise ValueError("Canvas hand control failed")
    return "match" if observations["rustolia"] == ref else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    return run_pair(bundle, work, "empty_hands", accept_eula)


def report_fields(record):
    left, right = (record["observations"][k] for k in ("canvas", "rustolia"))
    rows = []
    for phase in ("event", "later"):
        a, b = left[phase], right[phase]
        rows.extend(f"| {phase} / {k} | {a[k]} | {b[k]} |" for k in sorted(a) if a[k] != b[k])
    rows.extend(f"| {k} | {left[k]} | {right[k]} |" for k in ("actor", "observer") if left[k] != right[k])
    return dict(title="Empty hand accessors differ during a hotbar change",
                impact="A plugin inspecting empty player equipment sees a different value.",
                rows="\n".join(rows), steps="\n".join([
                    "1. With an empty inventory select slot one from slot zero while another player watches.",
                    "2. At PlayerItemHeldEvent MONITOR compare the nullable storage slot with each hand accessor.",
                    "3. Check inventory and equipment, including getItem with HAND and OFF_HAND.",
                    "4. Compare both clients and repeat the Java reads in a later owned player task."
                ]))
