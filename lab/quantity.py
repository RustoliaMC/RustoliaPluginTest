"""Compare copy independence and in-place count changes on detached Java items."""
from . import player_storage as storage, stack

STEPS = {
    "clone": "source.clone()",
    "copy": "new ItemStack(source)",
    "single": "source.asOne()",
    "three": "source.asQuantity(3)",
    "same": "source.asQuantity(5)",
    "more": "source.asQuantity(65)",
    "nothing": "source.asQuantity(0)",
    "type": "source.withType(Material.STICK)",
    "typematch": "source.withType(Material.DIAMOND)",
    "air": "source.withType(Material.AIR)",
    "add": "source.add()",
    "increase": "source.add(3)",
    "limit": "source.add(3)",
    "full": "source.add()",
    "sword": "source.add(5)",
    "subtract": "source.subtract()",
    "decrease": "source.subtract(3)",
    "last": "source.subtract()",
    "under": "source.subtract(7)",
}
MODES = tuple(STEPS)
COPIES = ("clone", "copy", "single", "three", "same", "more", "nothing", "type", "typematch", "air")
EDIT = tuple(mode for mode in COPIES if mode not in ("nothing", "air"))


def initial(mode):
    if mode == "full":
        return stack.describe("snowball", 16)
    if mode == "sword":
        return stack.describe("diamond_sword", 1)
    return stack.describe("diamond", {"limit": 63, "last": 1}.get(mode, 5))


def expected(mode):
    if mode not in STEPS:
        raise ValueError("Unknown quantity operation")
    ref = storage.expected("contents")
    before = initial(mode)
    if mode in ("nothing", "air", "last", "under"):
        value = stack.describe("air", 0)
    elif mode in ("full", "sword"):
        value = before.copy()
    elif mode == "type":
        value = stack.describe("stick", 5)
    else:
        counts = {"single": 1, "three": 3, "more": 65, "add": 6, "increase": 8,
                  "limit": 64, "subtract": 4, "decrease": 2}
        value = stack.describe("diamond", counts.get(mode, 5))
    source = before if mode in COPIES else value
    edited = stack.describe(value["type"], 7) if mode in EDIT else "skipped"
    operation = dict(same=mode not in COPIES, value=value, source=source.copy(), edited=edited)
    ref["result"] = dict(before=before, operation=operation, after=source.copy())
    return ref


def _valid(result, mode):
    if (not isinstance(result, dict) or result.keys() != {"before", "operation", "after"}
            or result["before"] != initial(mode) or not stack.valid_item(result["before"])
            or not stack.valid_item(result["after"])):
        return False
    op = result["operation"]
    if op in stack.ERRORS:
        return True
    return (isinstance(op, dict) and op.keys() == {"same", "value", "source", "edited"}
            and type(op["same"]) is bool and stack.valid_item(op["value"]) and stack.valid_item(op["source"])
            and (stack.valid_item(op["edited"]) if mode in EDIT else op["edited"] == "skipped"))


def validate(observations, mode):
    ref = expected(mode)
    if set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Expected both stack quantity observations")
    for side in observations.values():
        stack.check_storage(side, ref)
        if not _valid(side["result"], mode):
            raise ValueError("Invalid stack input or quantity response")
    if observations["canvas"] != ref:
        raise ValueError("Canvas stack change control failed")
    return "match" if observations["rustolia"] == ref else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    return run_pair(bundle, work, "quantity_" + mode, accept_eula)


def report_fields(record):
    mode = record["mode"]
    a, b = (record["observations"][side] for side in ("canvas", "rustolia"))
    rows = [f"| {key} | {a[key]} | {b[key]} |" for key in sorted(a) if a[key] != b[key]]
    source = initial(mode)
    steps = [
        "1. Join in Survival with an observer and leave the default personal inventory active."
        "2. Put three diamonds each in slots 1 and 8, two sticks in 2, two diamonds in 5 and four offhand.",
        "3. Select slot 1 from 0. In a subsequent player task create the source with "
        f"`ItemStack.of(Material.{source['type'].upper()}, {source['amount']})`.",
        f"4. Evaluate `{STEPS[mode]}`. Compare object identity and read both stacks."
    ]
    if mode in EDIT:
        steps.append("5. Change the returned count to seven and check both values again.")
    steps.append(f"{len(steps) + 1}. Check the player inventory and both clients for unintended changes.")
    return dict(title=f"ItemStack quantity or identity differs from Canvas during {mode}",
                impact="A plugin can see an unexpected count or change the original while working on a copy.",
                rows="\n".join(rows), steps="\n".join(steps))
