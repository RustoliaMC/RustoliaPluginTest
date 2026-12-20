"""Named assertions for a persistent-data-bearing stack crossing the public inventory API."""
from . import swap_hands

CHECKS = ("initial_empty", "detached_meta", "set_meta", "meta_independent", "typed", "keys", "absent",
          "wrong_type_rejected", "copy_preserve", "copy_replace", "removed", "merge", "clear",
          "amount_independent", "edited", "clone_isolated", "stack_roundtrip", "inventory_before",
          "event_item", "inventory_after", "actor_amounts", "observer_amounts")


def validate(observations, mode):
    if mode != "data" or set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Expected paired item data observations")
    plain = {}
    for name, side in observations.items():
        if not isinstance(side, dict) or not isinstance(side.get("checks"), dict):
            raise ValueError("Missing item assertions")
        plain[name] = {k: v for k, v in side.items() if k != "checks"}
    swap_hands.validate(plain, "allow")
    for side in observations.values():
        checks = side["checks"]
        valid = set(CHECKS)
        if not any(e["priority"] == "LOWEST" for e in side["events"]):
            valid.discard("event_item")
        if set(checks) != valid or not all(type(value) is bool for value in checks.values()):
            raise ValueError("Invalid item assertions")
    if not all(observations["canvas"]["checks"].values()):
        raise ValueError("Canvas item data control failed")
    return "match" if observations["canvas"] == observations["rustolia"] else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    if mode != "data":
        raise ValueError("Unknown item data mode")
    return run_pair(bundle, work, "swap_data", accept_eula)


def report_fields(record):
    report = swap_hands.report_fields(dict(record, mode="allow"))
    checks = record["observations"]["rustolia"]["checks"]
    failed = [k for k in CHECKS if not checks.get(k)]
    report["title"] = "Item data differs during a player hand swap"
    if failed:
        report["impact"] = (report["impact"] + " Rustolia failed or omitted "
                            + ", ".join(f"`{key}`" for key in failed) + ".").strip()
        for key in failed:
            report["rows"] += f"\n| `{key}` | Passed | " + ("Failed" if key in checks else "Absent") + " |"
    report["steps"] = "\n".join([
        "1. Set an integer tag with value 7 on a stack of three sticks. Test copying, editing and serialization.",
        "2. Give Alice the stack in her main hand and a diamond in her off hand. Have Bob watch.",
        "3. Swap hands once. Read the integer on the event destination and on Alice's off-hand item afterward.",
        "4. Compare the named checks and both clients' equipment with Canvas."
    ])
    return report
