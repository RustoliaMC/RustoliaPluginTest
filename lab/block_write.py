"""Block.setType on supported air in a loaded, owned chunk with a stone control."""
from . import block_break

MATERIALS = ("stone", "ender_chest", "chest", "barrel")
CHANNELS = ("later", "alice", "bob")


def expected(mode="quiet"):
    materials = MATERIALS if mode == "quiet" else (*MATERIALS, "stone")
    return dict(writes=[dict(unsupported=False, immediate=m) for m in materials],
                **{key: list(materials) for key in CHANNELS})


def validate(observations, mode):
    if mode not in ("quiet", "default", "physics") or set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Expected two block write observations")
    target = expected(mode)
    control = 0 if mode == "quiet" else len(MATERIALS)
    plain = {}
    for name, side in observations.items():
        if not isinstance(side, dict) or not isinstance(side.get("samples"), dict):
            raise ValueError("Missing block samples")
        plain[name] = {k: v for k, v in side.items() if k != "samples"}
        samples = side["samples"]
        if (samples.keys() != target.keys()
                or any(not isinstance(v, list) or len(v) != len(target["writes"]) for v in samples.values())):
            raise ValueError("Invalid sample count")
        for row in samples["writes"]:
            if (not isinstance(row, dict) or set(row) != {"unsupported", "immediate"}
                    or type(row["unsupported"]) is not bool or row["immediate"] not in (*MATERIALS, "air")):
                raise ValueError("Invalid setter result")
        for key in CHANNELS:
            if any(m not in (*MATERIALS, "air") for m in samples[key]):
                raise ValueError("Invalid observed block")
        if any(samples[k][control] != ref[control] for k, ref in target.items()):
            raise ValueError("Stone control failed")
    if block_break.validate(plain, "allow") != "match":
        raise ValueError("Independent player break control failed")
    if observations["canvas"]["samples"] != target:
        raise ValueError("Canvas block write control failed")
    return "match" if observations["rustolia"]["samples"] == target else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    return run_pair(bundle, work, "write_" + mode, accept_eula)


def report_fields(record):
    samples = record["observations"]["rustolia"]["samples"]
    args = {"quiet": "material, false", "default": "material", "physics": "material, true"}[record["mode"]]
    rows, failures = [], []
    for i, material in enumerate(MATERIALS):
        write = samples["writes"][i]
        visible = [write["immediate"], *(samples[k][i] for k in CHANNELS)]
        result = "UnsupportedOperationException" if write["unsupported"] else "Returned"
        if write["unsupported"] or any(m != material for m in visible):
            failures.append(material.upper())
        rows.append(f"| {material} | Returned, {material} in all reads | {result}, " + " / ".join(visible) + " |")
    control = (" Include an extra STONE write with physics disabled as the control."
               if record["mode"] != "quiet" else "")
    return dict(title=f"Block.setType({args}) differs for " + ", ".join(failures),
                impact="A plugin cannot reliably create these blocks in supported air. "
                       "Reads are ordered by immediate Bukkit, later Bukkit, Alice and Bob.",
                rows="\n".join(rows), steps="\n".join([
                    "1. In a loaded chunk on its owning region, prepare four air blocks above stone supports.",
                    f"2. Call `block.setType({args})` separately for STONE, ENDER_CHEST, CHEST and BARREL." + control,
                    "3. Record UnsupportedOperationException per write and check each type immediately.",
                    "4. Have Alice break an adjacent stone. Check the row on both clients and on the region again."
                ]))
