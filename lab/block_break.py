"""Driver for the two initial behavior checks. Keep protocol details here."""
import re

PRIORITIES = ["LOWEST", "LOW", "NORMAL", "HIGH", "HIGH_IGNORE", "HIGHEST", "MONITOR"]


def expected(mode):
    if mode not in ("allow", "cancel", "restore"):
        raise ValueError("Unknown probe mode")
    cancel = mode == "cancel"
    block = "stone" if cancel else "air"
    events = []
    for priority in PRIORITIES:
        if priority == "HIGH_IGNORE" and mode != "allow":
            continue
        cancelled = (mode != "allow" and priority in ("NORMAL", "HIGH")) or (
            cancel and priority in ("HIGHEST", "MONITOR"))
        events.append(dict(priority=priority, player="Alice", material="stone", owned=True,
                           cancelled=cancelled))
    return dict(events=events, world=block, actor=block, observer=block)


def validate(observations, mode):
    """Only publish known, structured fields. Anything else needs investigation."""
    if set(observations) != {"canvas", "rustolia"}:
        raise ValueError("Missing paired observations")
    for side in observations.values():
        if set(side) != {"events", "world", "actor", "observer"}:
            raise ValueError("Incomplete evidence")
        for key in ("world", "actor", "observer"):
            if not re.fullmatch("[a-z0-9_]{1,64}", side[key]):
                raise ValueError("Invalid material")
        if not isinstance(side["events"], list) or len(side["events"]) > 100:
            raise ValueError("Invalid event list")
        for e in side["events"]:
            if (set(e) != {"priority", "player", "material", "owned", "cancelled"}
                    or e["priority"] not in PRIORITIES or e["player"] not in ("Alice", "Bob")
                    or type(e["owned"]) is not bool or type(e["cancelled"]) is not bool
                    or not re.fullmatch("[a-z0-9_]{1,64}", e["material"])):
                raise ValueError("Invalid event payload")
    if observations["canvas"] != expected(mode):
        raise ValueError("Canvas control failed. Investigate the fixture before comparing.")
    return "match" if observations["canvas"] == observations["rustolia"] else "difference"


def execute(bundle, work, mode, accept_eula):
    from servers.run import run_pair
    return run_pair(bundle, work, mode, accept_eula)


def report_fields(record):
    """Summarize client, world and listener evidence without diagnosing the cause."""
    cancel = record["mode"] == "cancel"
    action = "after BlockBreakEvent cancellation" if cancel else "after an uncancelled BlockBreakEvent"
    if record["mode"] == "restore":
        action = "after a higher-priority listener clears BlockBreakEvent cancellation"
    expected = record["observations"]["canvas"]
    actual = record["observations"]["rustolia"]
    rows = []
    impact = []
    title = None
    for key, label, subject in (("actor", "Alice's client", "The mining client"),
                                ("observer", "Bob's client", "The observing client"),
                                ("world", "Bukkit world", "The Bukkit world")):
        left, right = expected[key], actual[key]
        if left != right:
            title = title or f"{subject} reports {right} {action}"
            impact.append(f"{label} reports `{right}` on Rustolia and `{left}` on Canvas {action}.")
            right = f"**`{right}`**"
        else:
            right = f"`{right}`"
        rows.append(f"| {label} | `{left}` | {right} |")

    left, right = expected["events"], actual["events"]
    rows.append(f"| Listener callbacks | {len(left)} | {len(right)} |")
    if left != right:
        # Show the first divergence even if the two sequences have equal lengths.
        i = next((i for i, pair in enumerate(zip(left, right)) if pair[0] != pair[1]),
                 min(len(left), len(right)))

        def describe(events):
            if i == len(events):
                return "No callback"
            e = events[i]
            cancelled = "cancelled" if e["cancelled"] else "active"
            owned = "owning region" if e["owned"] else "outside owning region"
            return f"`{e['priority']}` · {e['player']} · `{e['material']}` · {cancelled} · {owned}"

        rows.append(f"| Callback {i + 1} | {describe(left)} | {describe(right)} |")
        title = title or f"BlockBreakEvent listener delivery differs in the {record['mode']} scenario"
        impact.append(f"The plugin first observes a difference at callback {i + 1} "
                      f"in the `{record['case']}` scenario.")

    behavior = ("Cancel the event at `NORMAL` with `setCancelled(true)`."
                if cancel else "Leave the event uncancelled.")
    if record["mode"] == "restore":
        behavior = "Call `setCancelled(true)` at `NORMAL` and `setCancelled(false)` at `HIGHEST`."
    steps = [
        "1. Load RustoliaProbe on each clean server. Connect Alice and Bob in creative mode.",
        "2. Observe `BlockBreakEvent` at every priority, including a second `HIGH` listener "
        "with `ignoreCancelled = true`. " + behavior,
        "3. Have Alice break a stone block while Bob watches the same block.",
        "4. Compare the callbacks, the final block state on both clients and the Bukkit read on the owning region.",
    ]
    return dict(title=title, impact=" ".join(impact), rows="\n".join(rows), steps="\n".join(steps))
