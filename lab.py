#!/usr/bin/env python3
"""Local Java plugin test ledger. Nothing runs in the background."""
import argparse
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

from lab import evidence
from lab.storage import backup, connect, initialize, now, state_path, sync_cases


def parser():
    cli = argparse.ArgumentParser(description=__doc__)
    actions = cli.add_subparsers(dest="action", required=True)
    actions.add_parser("status", help="show inventory, local work and verified outcome counts")
    init = actions.add_parser("init", help="initialize the inventory and recover published evidence")
    init.add_argument("--signatures", type=Path, help="offline ApiDump signatures.tsv")
    find = actions.add_parser("search", help="look up overloads by owner, name or JVM descriptor")
    find.add_argument("query", nargs="?", default="")
    find.add_argument("--kind", choices=["class", "field", "constructor", "method"])
    find.add_argument("--unassigned", action="store_true", help="show members without a planned scenario")
    find.add_argument("--limit", type=int, default=30)
    task = actions.add_parser("task", help="queue or update a private investigation")
    task.add_argument("subject")
    task.add_argument("--id", type=int)
    task.add_argument("--state", choices=["queued", "investigating", "blocked", "done"], default="queued")
    task.add_argument("--notes", default="")
    actions.add_parser("tasks")
    actions.add_parser("cases", help="list version-controlled scenarios")
    run = actions.add_parser("run", help="explicitly start a live, paired trial")
    run.add_argument("case")
    run.add_argument("--bundle", type=Path, required=True)
    run.add_argument("--accept-eula", action="store_true", required=True)
    recent = actions.add_parser("runs", help="show recent private trial outcomes")
    recent.add_argument("--case")
    recent.add_argument("--sha")
    recent.add_argument("--limit", type=int, default=15)
    show = actions.add_parser("show", help="inspect local evidence before verification")
    show.add_argument("run_id")
    review = actions.add_parser("verify", help="promote the latest reviewed trial, without publication")
    review.add_argument("run_id")
    review.add_argument("--issue", type=int)
    review.add_argument("--pr", type=int)
    review.add_argument("--reviewed", required=True, action="store_true")
    draft = actions.add_parser("draft", help="write a private issue draft for a verified difference")
    draft.add_argument("case")
    draft.add_argument("sha")
    report = actions.add_parser("export", help="write verified reports locally without committing")
    report.add_argument("--check", action="store_true")
    actions.add_parser("backup", help="make a consistent private snapshot")
    return cli


def dump(rows):
    for row in rows:
        print(json.dumps(dict(row), ensure_ascii=False))


def execute(db, args):
    action = args.action
    if action == "init":
        initialize(db, args.signatures)
        evidence.restore(db)
    else:
        sync_cases(db)
    if action in ("status", "init"):
        print("Private state:", state_path())
        dump(db.execute("SELECT kind,COUNT(*) AS declarations FROM api_members GROUP BY kind"))
        for table in ("test_cases", "tasks", "runs", "verified", "sessions"):
            print(table, db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
        dump(db.execute("SELECT outcome,COUNT(*) AS trials FROM runs GROUP BY outcome"))
    elif action == "search":
        if args.limit < 1:
            raise ValueError("Expected a positive limit")
        dump(db.execute("""SELECT id,kind FROM api_members
                WHERE instr(lower(id), lower(?)) AND (? IS NULL OR kind=?)
                AND (?=0 OR NOT EXISTS (SELECT 1 FROM targets WHERE member_id=api_members.id))
                ORDER BY id LIMIT ?""", (args.query, args.kind, args.kind, args.unassigned, args.limit)))
    elif action == "task":
        with db:
            params = (args.subject, args.state, args.notes, now())
            if args.id is not None:
                if not db.execute("UPDATE tasks SET subject=?,state=?,notes=?,updated=? WHERE id=?",
                                  (*params, args.id)).rowcount:
                    raise ValueError("Unknown task")
            else:
                print("Task", db.execute("INSERT INTO tasks VALUES(NULL,?,?,?,?)", params).lastrowid)
    elif action == "tasks":
        dump(db.execute("SELECT * FROM tasks WHERE state!='done' ORDER BY updated"))
    elif action == "cases":
        for row in db.execute("SELECT definition FROM test_cases WHERE active ORDER BY id"):
            print(row[0])
    elif action == "run":
        evidence.measure(db, args.case, args.bundle, args.accept_eula)
    elif action == "runs":
        dump(db.execute("""SELECT id,case_id,rustolia,profile,started,outcome FROM runs
                  WHERE (? IS NULL OR case_id=?) AND (? IS NULL OR rustolia=?)
                  ORDER BY started DESC LIMIT ?""", (args.case, args.case, args.sha, args.sha, args.limit)))
    elif action == "show":
        row = db.execute("SELECT * FROM runs WHERE id=?", (args.run_id,)).fetchone()
        if not row:
            raise ValueError("Unknown run")
        print(json.dumps(dict(row, observations=json.loads(row["observations"] or "null")), indent=2))
    elif action == "verify":
        print(json.dumps(evidence.verify(db, args.run_id, args.issue, args.pr), indent=2))
    elif action == "draft":
        print(evidence.draft(db, args.case, args.sha))
    elif action == "export":
        evidence.restore(db)
        evidence.export(db, check=args.check)
    elif action == "backup":
        path = state_path() / "backups" / (now().replace(":", "-") + ".sqlite3")
        backup(db, path)
        print(path)


def main():
    args = parser().parse_args()
    if os.name == "posix":
        os.umask(0o077)
    db = connect(state_path() / "coverage.sqlite3")
    try:
        execute(db, args)
    finally:
        db.close()


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, RuntimeError, sqlite3.Error, subprocess.CalledProcessError) as exc:
        sys.exit(f"lab: {exc}")
