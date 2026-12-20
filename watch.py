#!/usr/bin/env python3
"""Opt-in foreground supervisor on Linux, or Windows with a Debian test worker."""
import argparse
from datetime import datetime, timezone
import errno
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import time
import uuid

from lab.storage import ROOT, backup, connect, now, sources_path, state_path, sync_cases

UPSTREAM = "https://github.com/RustoliaMC/Rustolia.git"


def head():
    output = subprocess.check_output(["git", "ls-remote", "--exit-code", UPSTREAM, "refs/heads/main"],
                                     text=True, timeout=60, stdin=subprocess.DEVNULL,
                                     env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
    match = re.fullmatch(r"([a-f0-9]{40})\s+refs/heads/main", output.strip())
    if not match:
        raise RuntimeError("Unexpected upstream response")
    return match[1]


def plan(db, sha, instant, idle):
    last = db.execute("""SELECT * FROM sessions WHERE outcome='complete'
                         ORDER BY id DESC LIMIT 1""").fetchone()
    if not last:
        return "baseline"
    if last["head"] != sha:
        return "regression"
    if not db.execute("""SELECT 1 FROM sessions WHERE outcome='complete' AND
                       reason IN ('baseline','full') AND substr(finished,1,10)=?""",
                      (instant.date().isoformat(),)).fetchone():
        return "full"
    if (instant - datetime.fromisoformat(last["finished"])).total_seconds() >= idle:
        return "explore"
    return None


def prompt(reason, sha, args):
    publish = ("Push reviewed test work and verified exports only to RustoliaMC/RustoliaPluginTest main."
               if args.publish else "Local commits only. No remote writes.")
    report = ("You may submit independently reproduced Rustolia issues and test-only PRs per AGENTS.md."
              if args.report else "Keep upstream reports as private drafts. No upstream writes.")
    worker = ""
    if os.getenv("RPT_WORKER"):
        worker = f"""Keep Codex, Git, GitHub authentication and the authoritative SQLite ledger on Windows.
Use noninteractive PowerShell and python lab.py on Windows. Never copy credentials to Debian.
Use the following Windows commands instead of local Linux build and trial instructions.
python "$env:RPT_WORKER" status
python "$env:RPT_WORKER" prepare {sha}
python "$env:RPT_WORKER" run {sha} CASE --accept-eula
python "$env:RPT_WORKER" logs RUN_ID
Replace CASE and RUN_ID with actual case and run identifiers. The worker handles Debian builds and live tests.
"""
    return f"""Conduct one {reason} investigation on Rustolia main at {sha}.
Read AGENTS.md and docs/agent.md first. Private state is {state_path()}.
The operator supplied --accept-eula for these isolated trials. {publish} {report}
{worker}Use this exact SHA, check your prior tasks and run the relevant paired tests yourself.
End your final response with a line containing only COMPLETE for a finished batch,
or BLOCKED when the batch needs intervention. Stop after one batch. Never start a watcher."""


def codex_program():
    if sys.platform != "win32":
        return ["codex"]
    # Prefer the user's npm installation. Bypass cmd.exe and PowerShell shims so
    # that paths, UUIDs and the stdin prompt need no shell escaping.
    shim = shutil.which("codex.cmd")
    node = shutil.which("node.exe")
    if shim and node:
        cli = Path(shim).parent / "node_modules/@openai/codex/bin/codex.js"
        if cli.is_file():
            return [node, str(cli)]
    return [shutil.which("codex.exe") or "codex.exe"]


def command(thread, state, message):
    argv = [*codex_program(), "exec", "--sandbox", "workspace-write", "--add-dir", str(state),
            "-c", "sandbox_workspace_write.network_access=true",
            "-c", 'approval_policy="never"', "--json", "--output-last-message", str(message)]
    if ROOT.parent.name == "worktrees":
        argv.extend(["--add-dir", str(sources_path())])
    if (ROOT / ".git").is_dir():
        argv.extend(["--add-dir", str(ROOT / ".git")])
    if thread:
        argv.extend(["resume", str(uuid.UUID(thread))])
    return argv + ["-"]


def stop_tree(process):
    if sys.platform == "win32":
        taskkill = Path(os.environ["SystemRoot"]) / "System32/taskkill.exe"
        try:
            subprocess.run([str(taskkill), "/PID", str(process.pid), "/T", "/F"],
                           timeout=15, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
        except (OSError, subprocess.TimeoutExpired):
            pass
        if process.poll() is None:
            process.kill()
        process.wait()
        return
    os.killpg(process.pid, signal.SIGTERM)
    try:
        process.wait(15)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.wait()


def get_thread(log):
    with log.open(encoding="utf8", errors="replace") as stream:
        for line in stream:
            try:
                event = json.loads(line)
                if isinstance(event, dict) and event.get("type") == "thread.started":
                    return str(uuid.UUID(event["thread_id"]))
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
    return None


def turn(db, sha, reason, args):
    state = state_path()
    prior = db.execute("SELECT thread FROM sessions WHERE thread IS NOT NULL ORDER BY id DESC LIMIT 1").fetchone()
    thread = prior[0] if prior and not args.fresh else None
    logdir = state / "sessions" / uuid.uuid4().hex
    logdir.mkdir(parents=True)
    log, message = logdir / "events.jsonl", logdir / "final.md"
    with db:
        job = db.execute("""INSERT INTO sessions(head,reason,started,outcome)
                            VALUES(?,?,?,'active')""", (sha, reason, now())).lastrowid
    outcome = "failed"
    print(f"{reason} {sha} · private session {job}", flush=True)
    try:
        argv = command(thread, state, message)
        with log.open("xb") as stream, (logdir / "stderr.log").open("xb") as stderr:
            flags = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW}
                     if sys.platform == "win32" else {"start_new_session": True})
            process = subprocess.Popen(argv, cwd=ROOT, stdin=subprocess.PIPE, stdout=stream, stderr=stderr,
                                       **flags)
            try:
                process.communicate(prompt(reason, sha, args).encode(), timeout=args.timeout)
            finally:
                if process.poll() is None:
                    stop_tree(process)
        thread = get_thread(log) or thread
        if process.returncode or not thread or not message.is_file():
            raise RuntimeError("Codex did not finish cleanly")
        lines = message.read_text("utf8").strip().splitlines()
        outcome = "blocked"
        if lines and lines[-1].strip() == "COMPLETE":
            # A successful CLI exit is not evidence of a tested commit.
            done = db.execute("""SELECT DISTINCT case_id FROM runs WHERE rustolia=? AND
                              started >= (SELECT started FROM sessions WHERE id=?)
                              AND outcome IN ('match','difference')""", (sha, job)).fetchall()
            expected = {r[0] for r in db.execute("SELECT id FROM test_cases WHERE active")}
            if done and (reason == "explore" or expected.issubset({r[0] for r in done})):
                outcome = "complete"
    finally:
        if log.is_file() and outcome == "failed":
            thread = get_thread(log) or thread
        with db:
            db.execute("UPDATE sessions SET thread=?,finished=?,outcome=? WHERE id=?",
                       (thread, now(), outcome, job))
    print(f"Session {job} {outcome}. See {logdir}", flush=True)
    return outcome


def acquire_lock(path):
    lock = path.open("a+b")
    try:
        if sys.platform == "win32":
            import msvcrt
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        lock.close()
        if exc.errno in (errno.EAGAIN, errno.EACCES, errno.EDEADLK):
            raise BlockingIOError("another watcher holds this state directory") from exc
        raise
    return lock


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--once", action="store_true", help="one live batch")
    mode.add_argument("--loop", action="store_true", help="poll for changes and investigate idle areas")
    parser.add_argument("--accept-eula", action="store_true", required=True)
    parser.add_argument("--poll", type=int, default=120)
    parser.add_argument("--idle", type=int, default=900)
    parser.add_argument("--timeout", type=int, default=7200)
    parser.add_argument("--fresh", action="store_true", help="start a fresh thread for the first batch")
    parser.add_argument("--publish", action="store_true", help="allow reviewed pushes to RustoliaPluginTest")
    parser.add_argument("--report", action="store_true", help="also allow upstream issues and test-only PRs")
    args = parser.parse_args()
    if args.report and not args.publish:
        parser.error("--report requires --publish")
    if min(args.poll, args.idle, args.timeout) < 1:
        parser.error("requires positive intervals (seconds)")
    if sys.platform == "win32":
        worker = Path(os.getenv("RPT_WORKER", ""))
        if not worker.is_absolute() or worker.suffix.lower() != ".py" or not worker.is_file():
            parser.error("set RPT_WORKER to the absolute path of the Windows Debian worker helper (.py)")
    elif sys.platform == "linux":
        os.umask(0o077)
    else:
        parser.error("requires Linux or Windows with RPT_WORKER")
    state = state_path()
    if not (state / "coverage.sqlite3").exists():
        parser.error("initialize the inventory with python lab.py init first")
    sources_path().mkdir(parents=True, exist_ok=True)
    os.environ["RPT_STATE"] = str(state)
    if sys.platform == "linux":
        os.environ["TMPDIR"] = str(state)
        for var, folder in (("GRADLE_USER_HOME", "gradle"), ("CARGO_HOME", "cargo"), ("npm_config_cache", "npm")):
            os.environ[var] = str(state / folder)
    try:
        lock = acquire_lock(state / "watch.lock")
    except BlockingIOError as exc:
        parser.error(str(exc))
    with lock:
        supervise(state, args)


def supervise(state, args):
    db = connect(state / "coverage.sqlite3")
    sync_cases(db)
    with db:
        db.execute("UPDATE sessions SET finished=?,outcome='interrupted' WHERE outcome='active'", (now(),))
    while True:
        try:
            sha = head()
        except (OSError, subprocess.SubprocessError, RuntimeError) as exc:
            if args.once:
                raise
            print(f"Could not read main: {exc}", file=sys.stderr, flush=True)
            time.sleep(args.poll)
            continue
        instant = datetime.now(timezone.utc)
        reason = plan(db, sha, instant, args.idle)
        if reason or args.once:
            snapshot = state / "backups" / (instant.date().isoformat() + ".sqlite3")
            if not snapshot.exists():
                backup(db, snapshot)
            if turn(db, sha, reason or "explore", args) != "complete":
                sys.exit("Paused. Review the private session log, then resume explicitly.")
            args.fresh = False
            if args.once:
                return
        time.sleep(args.poll)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("Stopped")
