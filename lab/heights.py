"""World height lookups on the region owning a player-broken column."""
from . import block_break

MAPS = ("default", "MOTION_BLOCKING", "MOTION_BLOCKING_NO_LEAVES", "OCEAN_FLOOR", "WORLD_SURFACE")
HEIGHTS = ("y_xz", "y_loc", "block_xz", "block_loc")
FLAGS = ("column", "unchanged")


def expected(y):
    return {name: dict.fromkeys(HEIGHTS, y) | dict.fromkeys(FLAGS, True) for name in MAPS}


def validate_table(table):
    if not isinstance(table, dict) or set(table) != set(MAPS):
        raise ValueError("Invalid heightmaps")
    for row in table.values():
        if (not isinstance(row, dict) or set(row) != set(HEIGHTS + FLAGS)
                or any(type(row[k]) is not int or not -2048 <= row[k] <= 2048 for k in HEIGHTS)
                or any(type(row[k]) is not bool for k in FLAGS)):
            raise ValueError("Invalid heightmap observation")


def validate(observations, mode):
    if mode != "height" or set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Expected paired heightmap observations")
    plain = {}
    for name, side in observations.items():
        if (not isinstance(side, dict) or not isinstance(side.get("before"), list)
                or len(side["before"]) > 100 or "after" not in side):
            raise ValueError("Incomplete height observations")
        plain[name] = {k: v for k, v in side.items() if k not in ("before", "after")}
        for table in side["before"] + [side["after"]]:
            validate_table(table)
    block_break.validate(plain, "allow")
    for side in observations.values():
        if len(side["before"]) != sum(e["priority"] == "LOWEST" for e in side["events"]):
            raise ValueError("Missing heightmap read at LOWEST")
    ref = observations["canvas"]
    if ref["before"] != [expected(201)] or ref["after"] != expected(199):
        raise ValueError("Canvas heightmap control failed")
    return "match" if observations["rustolia"] == ref else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    if mode != "height":
        raise ValueError("Unknown height probe mode")
    return run_pair(bundle, work, "height", accept_eula)


def report_fields(record):
    report = block_break.report_fields(dict(record, mode="allow"))
    a, b = (record["observations"][key] for key in ("canvas", "rustolia"))
    rows = []
    for phase in ("before", "after"):
        if phase == "before" and not b[phase]:
            continue
        left, right = (v[phase][0] if phase == "before" else v[phase] for v in (a, b))
        for name in MAPS:
            for key in HEIGHTS + FLAGS:
                if left[name][key] != right[name][key]:
                    rows.append(f"| {phase} / {name} / {key} | {left[name][key]} | {right[name][key]} |")
    if rows:
        report["title"] = "Heightmap queries disagree with Canvas during a block break"
        report["rows"] += "\n" + "\n".join(rows)
        report["impact"] = "A plugin reading the top of a column sees different heightmap results."
    report["steps"] += ("\n5. Compare highest block and Y at LOWEST and after the break, both by X/Z and by "
                        "fractional Location in that column. The highest stone moves from Y=201 to Y=199.")
    return report
