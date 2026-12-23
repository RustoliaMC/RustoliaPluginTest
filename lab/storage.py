"""Local SQLite state. Public data has a separate, restricted export path."""
import hashlib
import json
import os
import sqlite3
import subprocess
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = json.loads((ROOT / "baseline.json").read_text("utf8"))


def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def state_path():
    if ROOT.parent.name == "worktrees" and ROOT.parent.parent.name == "agent":
        default = ROOT.parent.parent / "plugin-test"
    else:
        default = Path.home() / ".local" / "state" / "rustolia-plugin-test"
    out = Path(os.getenv("RPT_STATE", default)).expanduser().resolve()
    if out == ROOT or ROOT in out.parents:
        raise ValueError("RPT_STATE must be outside the test repository")
    return out


def sources_path():
    parent = ROOT.parent if ROOT.parent.name == "worktrees" else state_path() / "worktrees"
    return parent / "rpt-upstream"


def connect(path):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=15)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA journal_mode=WAL")
    version = db.execute("PRAGMA user_version").fetchone()[0]
    schema = (ROOT / "database/schema.sql").read_text("utf8")
    try:
        if version == 1:
            # Historical builds did not record a profile. Keep their evidence
            # separate and copy their JSON verbatim into the expanded key.
            db.executescript("""
                BEGIN IMMEDIATE;
                ALTER TABLE runs ADD COLUMN profile TEXT NOT NULL DEFAULT ''
                    CHECK(profile IN ('','debug','release'));
                ALTER TABLE verified RENAME TO verified_v1;
            """ + schema + """
                INSERT INTO verified(case_id,rustolia,harness,record)
                    SELECT case_id,rustolia,harness,record FROM verified_v1;
                DROP TABLE verified_v1;
                COMMIT;
            """)
        elif version == 0:
            db.executescript("BEGIN IMMEDIATE;\n" + schema + "\nCOMMIT;")
        elif version != 2:
            raise ValueError("Unsupported database version")
    except Exception:
        db.close()
        raise
    return db


def save(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(content, encoding="utf8", newline="\n")
    tmp.replace(path)


def acquire(directory):
    """Only on explicit init. Validate both inputs before launching the API reader."""
    directory.mkdir(parents=True, exist_ok=True)
    jar, source = directory / "canvas-api.jar", directory / "ApiDump.java"
    url = ("https://raw.githubusercontent.com/RustoliaMC/Rustolia/"
           + BASE["dump_revision"] + "/parity/api/ApiDump.java")
    for path, uri, digest in [(source, url, BASE["dump_sha256"]),
                              (jar, BASE["api_jar"], BASE["jar_sha256"])]:
        if path.is_file() and sha(path.read_bytes()) == digest:
            continue
        request = urllib.request.Request(uri, headers={"User-Agent": "RustoliaPluginTest/1.0"})
        with urllib.request.urlopen(request, timeout=60) as response:
            raw = response.read()
        if sha(raw) != digest:
            raise ValueError(f"Unexpected digest for {path.name}")
        path.write_bytes(raw)
    java = str(Path(os.environ["JAVA_HOME"]) / "bin/java") if "JAVA_HOME" in os.environ else "java"
    subprocess.run([java, str(source), str(jar), str(directory)], check=True)
    return directory / "signatures.tsv"


def declarations(data):
    for row in data.decode("utf8").splitlines():
        parts = row.split("\t")
        owner, kind = parts[0].replace("/", "."), parts[1]
        if owner.startswith(("net.minecraft.", "org.bukkit.craftbukkit.")):
            continue
        key = owner
        if kind in ("method", "field"):
            name, descriptor = parts[2:4]
            key += "#" + name + (":" if kind == "field" else "") + descriptor
            if name == "<init>":
                kind = "constructor"
        elif kind != "class":
            raise ValueError(f"Unknown declaration type {kind}")
        yield key, owner, kind, row


def initialize(db, signatures=None):
    digest = BASE["api_sha256"]
    current = db.execute("SELECT value FROM meta WHERE key='api_sha256'").fetchone()
    if current and current[0] != digest:
        raise ValueError("New API baseline requires an explicit inventory migration or a fresh RPT_STATE")
    if signatures is not None or current is None:
        raw = (signatures or acquire(state_path() / "inventory")).read_bytes()
        if sha(raw) != digest:
            raise ValueError("Canvas API signature digest differs from baseline.json")
        if not current:
            with db:
                db.executemany("INSERT INTO api_members VALUES (?,?,?,?)", declarations(raw))
                db.execute("INSERT INTO meta VALUES ('api_sha256',?)", (digest,))
    sync_cases(db)


def cases():
    for path in sorted((ROOT / "scenarios").glob("*.json")):
        case = json.loads(path.read_text("utf8"))
        if case["id"] != path.stem or not case["members"] or not case["title"]:
            raise ValueError(f"Invalid scenario {path.name}")
        yield case


def sync_cases(db):
    if not db.execute("SELECT 1 FROM meta WHERE key='api_sha256' AND value=?",
                      (BASE["api_sha256"],)).fetchone():
        raise ValueError("Run python lab.py init with the pinned API first")
    with db:
        db.execute("UPDATE test_cases SET active=0")
        db.execute("DELETE FROM targets")
        for case in cases():
            db.execute("""INSERT INTO test_cases VALUES(?,?,1) ON CONFLICT(id)
                          DO UPDATE SET definition=excluded.definition, active=1""",
                       (case["id"], json.dumps(case, sort_keys=True)))
            db.executemany("INSERT INTO targets VALUES(?,?)",
                           [(case["id"], member) for member in case["members"]])


def backup(db, path):
    if path.exists():
        raise ValueError(f"Backup already exists: {path}")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    dest = sqlite3.connect(path)
    try:
        db.backup(dest)
        if dest.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("Backup integrity check failed")
    finally:
        dest.close()
