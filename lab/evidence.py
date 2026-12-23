"""Two-stage verification. A live observation alone never becomes a public result."""
import json
import re
import subprocess
import uuid

from . import (armor, arrival, block_break, block_place, block_write, chest, disconnect, ender_chest, experience, game_mode, heights, held_slot,
               interact, inventory_click, inventory_info, inventory_transfer, item_data, mending, place_snapshot, player_command,
               empty_hand, permission, player_drop, player_storage, potion, scheduled_slot, sneak, sprint,
               chance, cursor, extra, hands, hotbar, personal, quantity, stack, storage_write, swap_hands,
               teleport, viewwrite, visibility, window_close)
from .storage import BASE, ROOT, now, save, sha, state_path

DRIVERS = {"block_break": block_break, "block_place": block_place, "held_slot": held_slot,
           "item_data": item_data, "place_snapshot": place_snapshot, "sneak": sneak, "swap_hands": swap_hands,
           "heights": heights, "ender_chest": ender_chest, "block_write": block_write, "chest": chest,
           "chance": chance, "personal": personal, "viewwrite": viewwrite, "cursor": cursor,
           "stack": stack, "quantity": quantity,
           "window_close": window_close, "armor": armor, "hotbar": hotbar, "extra": extra, "hands": hands,
           "disconnect": disconnect, "player_drop": player_drop, "game_mode": game_mode, "interact": interact,
           "arrival": arrival, "player_command": player_command, "inventory_click": inventory_click, "inventory_transfer": inventory_transfer,
           "teleport": teleport, "experience": experience, "sprint": sprint, "mending": mending,
           "visibility": visibility, "potion": potion, "scheduled_slot": scheduled_slot, "empty_hand": empty_hand,
           "permission": permission, "player_storage": player_storage, "storage_write": storage_write,
           "inventory_info": inventory_info}
MIN_TRIALS = {"match": 2, "difference": 3}
PROFILES = ("debug", "release")
REPORT = ROOT / "results/verified.json"


def driver(case):
    return DRIVERS[case["driver"]]


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def case_for(db, case_id):
    row = db.execute("SELECT definition FROM test_cases WHERE active=1 AND id=?", (case_id,)).fetchone()
    if not row:
        raise ValueError("Missing scenario definition")
    return json.loads(row[0])


def measure(db, case_id, bundle, accept_eula):
    if not accept_eula:
        raise ValueError("Live execution requires --accept-eula")
    if git("status", "--porcelain", "--", "lab", "lab.py", "scenarios", "servers", "mineflayer",
           "baseline.json", "probe", "database/schema.sql"):
        raise ValueError("Commit the harness and scenario locally before collecting evidence")
    spec = case_for(db, case_id)
    head = git("rev-parse", "HEAD")
    info = json.loads((bundle / "manifest.json").read_text("utf8"))
    if any(info[k] != BASE[k] for k in ("api_sha256", "canvas", "minecraft")):
        raise ValueError("Bundle does not match pinned Canvas API")
    if not re.fullmatch("[0-9a-f]{40}", info["rustolia"]):
        raise ValueError("Expected full upstream SHA")
    if info.get("profile") not in PROFILES:
        raise ValueError("Expected a debug or release build profile")
    if info["probe_sha256"] != sha((bundle / "Probe.jar").read_bytes()):
        raise ValueError("Probe changed after provisioning")
    run_id = uuid.uuid4().hex
    work = state_path() / "runs" / run_id
    work.parent.mkdir(parents=True, exist_ok=True)
    with db:
        db.execute("""INSERT INTO runs (id,case_id,rustolia,canvas,harness,probe,started,outcome,profile)
                      VALUES (?,?,?,?,?,?,?,'running',?)""",
                   (run_id, case_id, info["rustolia"], info["canvas"], head, info["probe_sha256"],
                    now(), info["profile"]))
    print("Private run", run_id, flush=True)
    result, outcome, error = None, "inconclusive", "interrupted"
    try:
        result = driver(spec).execute(bundle.resolve(), work, spec["mode"], accept_eula)
        outcome = driver(spec).validate(result, spec["mode"])
        error = None
    except Exception as exc:
        error = str(exc)
        raise
    finally:
        with db:
            db.execute("""UPDATE runs SET finished=?,outcome=?,observations=?,error=? WHERE id=?""",
                       (now(), outcome, json.dumps(result, sort_keys=True), error, run_id))
    print(json.dumps({"run": run_id, "outcome": outcome, "observations": result}, indent=2))


def validate_record(record):
    fields = {"case", "driver", "mode", "members", "rustolia", "canvas", "harness", "probe",
              "verified_at", "outcome", "trials", "observations", "issue", "pr"}
    if "profile" in record:
        if record["profile"] not in PROFILES:
            raise ValueError("Invalid public build profile")
        fields.add("profile")
    if set(record) != fields:
        raise ValueError("Unexpected fields in public record")
    # RustoliaPluginTest uses SHA-256 Git objects. Rustolia and Canvas use SHA-1.
    for key, lengths in (("rustolia", (40,)), ("canvas", (40,)), ("harness", (40, 64)), ("probe", (64,))):
        if len(record[key]) not in lengths or not re.fullmatch("[a-f0-9]+", record[key]):
            raise ValueError("Expected complete revision or digest")
    if record["canvas"] != BASE["canvas"]:
        raise ValueError("Unexpected reference revision")
    if not re.fullmatch("[a-z0-9][a-z0-9_.-]*", record["case"]):
        raise ValueError("Invalid scenario ID")
    if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?\+00:00", record["verified_at"]):
        raise ValueError("Invalid UTC timestamp")
    if not isinstance(record["members"], list) or not record["members"]:
        raise ValueError("Missing API targets")
    if any(not re.fullmatch(r"[a-zA-Z0-9_.$#/;:()\[<>]+", m) for m in record["members"]):
        raise ValueError("Invalid public API identifier")
    for key in ("issue", "pr"):
        if record[key] is not None and (type(record[key]) is not int or record[key] < 1):
            raise ValueError("Invalid issue or PR number")
    result = driver(record).validate(record["observations"], record["mode"])
    if record["outcome"] != result or record["trials"] < MIN_TRIALS[result]:
        raise ValueError("Evidence does not support this verdict")


def store(db, record, *, restore_only=False):
    validate_record(record)
    action = "IGNORE" if restore_only else "REPLACE"
    db.execute(f"INSERT OR {action} INTO verified(case_id,rustolia,harness,record,profile) VALUES (?,?,?,?,?)",
               (record["case"], record["rustolia"], record["harness"],
                json.dumps(record, sort_keys=True), record.get("profile", "")))


def verify(db, run_id, issue=None, pr=None):
    run = db.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
    if not run or run["outcome"] not in MIN_TRIALS:
        raise ValueError("Select a completed, conclusive run")
    spec = case_for(db, run["case_id"])
    if run["case_id"].endswith((".cancel", ".restore", ".replace", ".deny", ".data", ".height", ".block", ".pending")):
        control = run["case_id"].rsplit(".", 1)[0] + ".allow"
        allowed = db.execute("""SELECT outcome FROM runs WHERE case_id=?
                              AND rustolia=? AND canvas=? AND harness=? AND probe=? AND profile=?
                              ORDER BY started DESC LIMIT 1""",
                             (control, run["rustolia"], run["canvas"], run["harness"],
                              run["probe"], run["profile"])).fetchone()
        if not allowed or allowed["outcome"] != "match":
            raise ValueError("Obtain a clean allow control on this build before verifying the variant")
    count = MIN_TRIALS[run["outcome"]]
    cohort = db.execute("""SELECT * FROM runs WHERE case_id=? AND rustolia=? AND harness=?
                           AND canvas=? AND probe=? AND profile=? ORDER BY started DESC LIMIT ?""",
                        (run["case_id"], run["rustolia"], run["harness"], run["canvas"],
                         run["probe"], run["profile"], count)).fetchall()
    if (len(cohort) < count or cohort[0]["id"] != run_id or
            any(row["outcome"] != run["outcome"] or row["observations"] != run["observations"]
                for row in cohort)):
        raise ValueError(f"Need {count} consecutive identical clean trials. Select the latest run.")
    record = {k: run[k] for k in ("rustolia", "canvas", "harness", "probe", "outcome")}
    if run["profile"]:
        record["profile"] = run["profile"]
    record.update(case=spec["id"], driver=spec["driver"], mode=spec["mode"],
                  members=spec["members"], trials=count, verified_at=run["finished"],
                  observations=json.loads(run["observations"]), issue=issue, pr=pr)
    with db:
        store(db, record)
    return record


def restore(db, path=REPORT):
    if not path.exists():
        return
    public = json.loads(path.read_text("utf8"))
    if public["schema"] != 1 or public["api_sha256"] != BASE["api_sha256"]:
        raise ValueError("Report version or API baseline mismatch")
    with db:
        for record in public["results"]:
            store(db, record, restore_only=True)


def records(db):
    return sorted((json.loads(r[0]) for r in db.execute("SELECT record FROM verified")),
                  key=lambda r: (r["verified_at"], r["case"]))


def draft(db, case_id, revision):
    matches = [r for r in records(db) if r["case"] == case_id and r["rustolia"] == revision]
    if not matches or matches[-1]["outcome"] != "difference":
        raise ValueError("A confirmed difference at that exact revision is required")
    r = matches[-1]
    validate_record(r)
    path = state_path() / "drafts" / f"{case_id}-{revision}.md"
    if path.exists():
        raise ValueError(f"Review existing draft at {path}")
    template = (ROOT / "templates/rustolia-bug.md").read_text("utf8")
    body = template.format(
        **driver(r).report_fields(r),
        source="https://github.com/RustoliaMC/RustoliaPluginTest",
        case_id=case_id, rustolia=revision, canvas=r["canvas"], harness=r["harness"],
        profile_arg=f" --profile {r['profile']}" if "profile" in r else "",
        profile_label=f" ({r['profile']})" if "profile" in r else "",
        trials=r["trials"], probe=r["probe"], date=r["verified_at"][:10],
        minecraft=BASE["minecraft"], protocol=BASE["protocol"],
        members="\n".join(f"- `{key}`" for key in r["members"]),
        observations=json.dumps(r["observations"], indent=2),
    )
    save(path, body)
    return path


def export(db, path=REPORT, check=False):
    all_rows = records(db)
    latest = {}
    for r in all_rows:
        validate_record(r)
        latest[r["case"]] = r
    payload = dict(schema=1, api_sha256=BASE["api_sha256"], results=all_rows)
    matches = sum(r["outcome"] == "match" for r in latest.values())
    lines = [
        "# Verified Java behaviors", "",
        f"**{matches} matched Canvas** and **{len(latest) - matches} differed** in the latest verified "
        "observation of each scenario. Each row identifies the revision tested.", "",
    ]
    if latest:
        members = {member for row in latest.values() for member in row["members"]}
        owners = {member.partition("#")[0] for member in members}
        trials = sum(row["trials"] for row in latest.values())
        lines += [f"The rows below represent **{trials} paired trials**. Their scenarios reference "
                  f"**{len(members)} distinct API declarations** across "
                  f"**{len(owners)} Java {'type' if len(owners) == 1 else 'types'}**. "
                  "Each match applies only to the behavior exercised.", ""]
        lines += ["| Scenario | Outcome | Rustolia | Test code | Date (UTC) | Tracking |",
                  "| --- | --- | --- | --- | --- | --- |"]
        for key, r in sorted(latest.items()):
            upstream = "https://github.com/RustoliaMC/Rustolia/"
            tests = "https://github.com/RustoliaMC/RustoliaPluginTest/"
            issue, pr = r["issue"], r["pr"]
            links = []
            if issue:
                links.append(f"[#{issue}]({upstream}issues/{issue})")
            if pr:
                links.append(f"[PR {pr}]({upstream}pull/{pr})")
            profile = f" ({r['profile']})" if "profile" in r else ""
            lines.append(f"| {key} | {r['outcome']} | [{r['rustolia'][:8]}]({upstream}commit/{r['rustolia']}){profile} "
                         f"| [{r['harness'][:8]}]({tests}tree/{r['harness']}) "
                         f"| {r['verified_at'][:10]} | {' '.join(links) or '—'} |")
    else:
        lines.append("No verified observations have been published yet.")
    lines += ["", "[Full observation history](verified.json) · [Testing method](../README.md)", ""]
    outputs = {path: json.dumps(payload, indent=2, sort_keys=True) + "\n",
               path.with_name("README.md"): "\n".join(lines)}
    for target, content in outputs.items():
        if check:
            if target.read_text("utf8") != content:
                raise ValueError(f"Stale {target.name}")
        else:
            save(target, content)
