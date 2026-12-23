"""Static fixture data only. Never start a network client, server or Codex."""
import json
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import watch
from lab import block_break, evidence
from lab.storage import BASE, ROOT, backup, cases, connect, declarations, initialize, sync_cases
from servers.run import run_pair


class LocalLab(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.db = connect(self.folder / "test.sqlite3")
        self.addCleanup(self.db.close)
        with self.db:
            self.db.execute("INSERT INTO meta VALUES ('api_sha256',?)", (BASE["api_sha256"],))
            for case in cases():
                for key in case["members"]:
                    self.db.execute("INSERT OR IGNORE INTO api_members VALUES (?,?,?,?)",
                                    (key, "test", "method", "test"))
        sync_cases(self.db)
        self.counter = 0
        self.report = self.folder / "verified.json"

    def trial(self, mode="allow", change=None, sha="a", outcome=None, profile="release"):
        self.counter += 1
        result = dict(canvas=block_break.expected(mode), rustolia=block_break.expected(mode))
        if change:
            result["rustolia"].update(change)
        verdict = outcome or block_break.validate(result, mode)
        when = f"2026-03-10T00:00:{self.counter:02}+00:00"
        rid = str(self.counter)
        with self.db:
            self.db.execute("INSERT INTO runs VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                            (rid, "block-break." + mode, sha * 40, BASE["canvas"], "b" * 40,
                             "c" * 64, when, when, verdict, json.dumps(result), "private diagnostic", profile))
        return rid

    def test_offline_inventory(self):
        parsed = list(declarations(b"api/X\tclass\tPUBLIC\napi/X\tmethod\ta\t()V\n"
                                   b"api/X\tmethod\ta\t(I)V\napi/X\tfield\tb\tI\n"
                                   b"api/X\tmethod\t<init>\t()V\nnet/minecraft/Server\tclass\n"
                                   b"org/bukkit/craftbukkit/CraftWorld\tclass\n"))
        self.assertEqual([r[0] for r in parsed],
                         ["api.X", "api.X#a()V", "api.X#a(I)V", "api.X#b:I", "api.X#<init>()V"])
        self.assertEqual(parsed[-1][2], "constructor")
        wrong = self.folder / "wrong.tsv"
        wrong.write_bytes(b"wrong")
        with self.assertRaisesRegex(ValueError, "digest"):
            initialize(self.db, wrong)

    def test_equal_surfaces_missing_events_are_not_a_pass(self):
        with self.assertRaisesRegex(ValueError, "Canvas control"):
            block_break.validate({k: {**block_break.expected("allow"), "events": []}
                                  for k in ("canvas", "rustolia")}, "allow")

    def test_never_publish_raw_fields(self):
        obs = {k: block_break.expected("cancel") for k in ("canvas", "rustolia")}
        obs["rustolia"]["internal_log"] = "private"
        with self.assertRaises(ValueError):
            block_break.validate(obs, "cancel")

    def test_report_counts_latest_evidence_once_and_deduplicates_api_members(self):
        for revision in ("a", "c"):
            self.trial(sha=revision)
            latest = evidence.verify(self.db, self.trial(sha=revision))
        self.trial("cancel", sha="c")
        cancel = evidence.verify(self.db, self.trial("cancel", sha="c"))
        self.assertTrue(set(latest["members"]) & set(cancel["members"]))
        members = set(latest["members"]) | set(cancel["members"])
        owners = {name.split("#")[0] for name in members}
        evidence.export(self.db, self.report)
        text = self.report.with_name("README.md").read_text("utf8")
        self.assertIn("**4 paired trials**", text)
        self.assertIn(f"**{len(members)} distinct API declarations**", text)
        self.assertIn(f"**{len(owners)} Java type", text)
        self.assertEqual(len(json.loads(self.report.read_text())["results"]), 3)

    def test_match_review_export_and_recovery(self):
        first = self.trial()
        with self.assertRaises(ValueError):
            evidence.verify(self.db, first)
        last = self.trial()
        evidence.export(self.db, self.report)
        self.assertEqual(json.loads(self.report.read_text())["results"], [])
        result = evidence.verify(self.db, last)
        self.assertEqual(result["outcome"], "match")
        evidence.export(self.db, self.report)
        self.assertNotIn("private", self.report.read_text())
        self.db.execute("DELETE FROM verified")
        evidence.restore(self.db, self.report)
        evidence.restore(self.db, self.report)
        self.assertEqual(evidence.records(self.db), [result])
        evidence.export(self.db, self.report, check=True)
        path = self.folder / "backup.sqlite3"
        backup(self.db, path)
        copy = sqlite3.connect(path)
        self.addCleanup(copy.close)
        self.assertEqual(copy.execute("SELECT COUNT(*) FROM verified").fetchone()[0], 1)

    def test_cancellation_reversed_before_monitor_needs_own_control(self):
        side = block_break.expected("restore")
        self.assertEqual([e["priority"] for e in side["events"]],
                         ["LOWEST", "LOW", "NORMAL", "HIGH", "HIGHEST", "MONITOR"])
        self.assertEqual([e["cancelled"] for e in side["events"]], [False, False, True, True, False, False])
        self.assertEqual([side[k] for k in ("actor", "observer", "world")], ["air"] * 3)
        self.trial("restore")
        rid = self.trial("restore")
        with self.assertRaisesRegex(ValueError, "allow control"):
            evidence.verify(self.db, rid)
        self.trial()
        self.assertEqual(evidence.verify(self.db, rid)["outcome"], "match")
        pair = dict(canvas=side, rustolia=block_break.expected("allow"))
        self.assertEqual(block_break.validate(pair, "restore"), "difference")
        pair["canvas"] = block_break.expected("cancel")
        with self.assertRaisesRegex(ValueError, "control"):
            block_break.validate(pair, "restore")

    def test_differences_need_consistent_repeats_and_control(self):
        for _ in range(3):
            rid = self.trial("cancel", {"actor": "air"})
        with self.assertRaisesRegex(ValueError, "allow control"):
            evidence.verify(self.db, rid)
        self.trial()
        result = evidence.verify(self.db, rid, issue=42)
        self.assertEqual(result["outcome"], "difference")
        self.assertEqual(result["issue"], 42)
        evidence.export(self.db, self.report)
        self.assertIn("issues/42", (self.folder / "README.md").read_text("utf8"))
        with patch("lab.evidence.state_path", return_value=self.folder):
            report = evidence.draft(self.db, "block-break.cancel", "a" * 40)
            body = report.read_text("utf8")
            self.assertNotIn("private diagnostic", body)
            self.assertIn("[Java API] The mining client reports air after BlockBreakEvent cancellation", body)
            self.assertIn("| Alice's client | `stone` | **`air`** |", body)
            self.assertIn("3 consecutive paired trials", body)
            self.assertIn("python3 lab.py run block-break.cancel", body)
            self.assertIn(f"/blob/{result['harness']}/scenarios/block-break.cancel.json", body)
            self.assertIn(result["canvas"], body)
            self.assertIn(result["probe"], body)
            self.assertIn("setCancelled(Z)V", body)
            self.assertNotIn(str(self.folder), body)
            self.assertEqual(json.loads(body.split("```json")[1].split("```")[0]), result["observations"])
            with self.assertRaisesRegex(ValueError, "existing draft"):
                evidence.draft(self.db, "block-break.cancel", "a" * 40)

    def test_issue_identifies_changed_or_missing_callbacks_without_client_drift(self):
        for missing in (False, True):
            with self.subTest(missing=missing), tempfile.TemporaryDirectory(dir=self.folder) as directory:
                events = block_break.expected("allow")["events"]
                if missing:
                    events.pop()
                else:
                    events[-1]["owned"] = False
                for _ in range(3):
                    rid = self.trial(change={"events": events})
                evidence.verify(self.db, rid)
                with patch("lab.evidence.state_path", return_value=Path(directory)):
                    body = evidence.draft(self.db, "block-break.allow", "a" * 40).read_text("utf8")
                self.assertIn("Callback 7", body)
                self.assertIn("No callback" if missing else "outside owning region", body)
                self.assertIn("Leave the event uncancelled", body)
                self.assertNotIn("setCancelled(true)", body)
                self.assertIn("BlockBreakEvent listener delivery differs", body)

    def test_match_never_produces_a_bug_draft(self):
        self.trial()
        evidence.verify(self.db, self.trial())
        with self.assertRaisesRegex(ValueError, "confirmed difference"):
            evidence.draft(self.db, "block-break.allow", "a" * 40)

    def test_sha256_test_repository_and_sha1_upstream(self):
        self.trial()
        last = self.trial()
        with self.db:
            self.db.execute("UPDATE runs SET harness=?", ("d" * 64,))
        record = evidence.verify(self.db, last)
        self.assertEqual(len(record["harness"]), 64)
        self.assertEqual(len(record["rustolia"]), 40)
        with self.assertRaises(ValueError):
            evidence.validate_record(dict(record, harness="d" * 63))

    def test_cli_run_with_mocked_observation(self):
        (self.folder / "Probe.jar").write_bytes(b"offline")
        data = {**BASE, "rustolia": "a" * 40, "probe_sha256": evidence.sha(b"offline"), "profile": "debug"}
        (self.folder / "manifest.json").write_text(json.dumps(data))
        expected = {k: block_break.expected("allow") for k in ("canvas", "rustolia")}
        with patch("lab.evidence.git", side_effect=["", "b" * 40]), \
                patch("lab.evidence.state_path", return_value=self.folder), \
                patch("lab.block_break.execute", return_value=expected), patch("builtins.print"):
            evidence.measure(self.db, "block-break.allow", self.folder, True)
        run = self.db.execute("SELECT outcome,profile FROM runs").fetchone()
        self.assertEqual(tuple(run), ("match", "debug"))
        self.assertFalse(evidence.records(self.db))

    def test_build_profiles_separate_trials_controls_and_history(self):
        self.trial(profile="debug")
        with self.assertRaisesRegex(ValueError, "consecutive"):
            evidence.verify(self.db, self.trial())
        release = evidence.verify(self.db, self.trial())
        self.trial("cancel", profile="debug", sha="c")
        last = self.trial("cancel", profile="debug", sha="c")
        self.trial(sha="c")
        with self.assertRaisesRegex(ValueError, "allow control"):
            evidence.verify(self.db, last)
        self.trial(profile="debug")
        debug = evidence.verify(self.db, self.trial(profile="debug"))
        self.assertEqual([release["profile"], debug["profile"]], ["release", "debug"])
        evidence.export(self.db, self.report)
        self.assertIn(" (debug) |", (self.folder / "README.md").read_text("utf8"))
        self.db.execute("DELETE FROM verified")
        evidence.restore(self.db, self.report)
        self.assertEqual(evidence.records(self.db), [release, debug])
        for invalid in ("", "custom", None, ["debug"]):
            with self.assertRaisesRegex(ValueError, "build profile"):
                evidence.validate_record(dict(debug, profile=invalid))

    def test_draft_replays_the_verified_profile(self):
        for _ in range(3):
            last = self.trial(change={"actor": "stone"}, profile="debug")
        evidence.verify(self.db, last)
        with patch("lab.evidence.state_path", return_value=self.folder):
            body = evidence.draft(self.db, "block-break.allow", "a" * 40).read_text("utf8")
        self.assertIn('tools/prepare.py "$RUSTOLIA_SHA" --profile debug', body)
        self.assertIn(" (debug)", body)

    def test_profile_upgrade_preserves_unknown_history_and_is_idempotent(self):
        path = self.folder / "legacy.sqlite3"
        self.trial(profile="")
        old = evidence.verify(self.db, self.trial(profile=""))
        self.assertNotIn("profile", old)
        encoded = json.dumps(old)
        legacy = sqlite3.connect(path)
        with legacy:
            legacy.executescript("""
                PRAGMA user_version=1;
                CREATE TABLE runs(id TEXT PRIMARY KEY,case_id TEXT,rustolia TEXT,finished TEXT);
                INSERT INTO runs VALUES ('1','block-break.allow','a','time');
                CREATE TABLE verified(case_id TEXT,rustolia TEXT,harness TEXT,record TEXT,
                                      PRIMARY KEY(case_id,rustolia,harness));
            """)
            legacy.execute("INSERT INTO verified VALUES (?,?,?,?)",
                           (old["case"], old["rustolia"], old["harness"], encoded))
        legacy.close()
        for _ in range(2):
            db = connect(path)
            try:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 2)
                self.assertEqual(db.execute("SELECT profile FROM runs WHERE id='1'").fetchone()[0], "")
                self.assertEqual(db.execute("SELECT record FROM verified").fetchone()[0], encoded)
                self.assertEqual(evidence.records(db), [old])
            finally:
                db.close()
        with self.assertRaisesRegex(ValueError, "consecutive"):
            evidence.verify(self.db, self.trial())

    def test_failed_infrastructure_splits_cohort(self):
        self.trial()
        self.trial(outcome="inconclusive")
        rid = self.trial()
        with self.assertRaisesRegex(ValueError, "consecutive"):
            evidence.verify(self.db, rid)

    def test_different_revisions_or_different_observations_do_not_combine(self):
        self.trial(sha="d")
        with self.assertRaises(ValueError):
            evidence.verify(self.db, self.trial())
        self.trial(change={"observer": "stone"})
        self.trial(change={"actor": "stone"})
        with self.assertRaises(ValueError):
            evidence.verify(self.db, self.trial(change={"actor": "stone"}))

    def test_no_live_launch_or_network_by_default(self):
        with patch("subprocess.Popen") as popen:
            with self.assertRaises(ValueError):
                evidence.measure(self.db, "block-break.allow", self.folder, False)
            with self.assertRaises(RuntimeError):
                run_pair(self.folder, self.folder, "allow", False)
            popen.assert_not_called()

    def test_scheduling_and_resume(self):
        now = watch.datetime(2026, 7, 12, 2, tzinfo=watch.timezone.utc)
        self.assertEqual(watch.plan(self.db, "a", now, 900), "baseline")
        with self.db:
            self.db.execute("""INSERT INTO sessions VALUES
                             (1,'a','baseline',?, ?,NULL,'complete')""", (now.isoformat(), now.isoformat()))
        self.assertEqual(watch.plan(self.db, "b", now, 900), "regression")
        self.assertIsNone(watch.plan(self.db, "a", now, 900))
        self.assertEqual(watch.plan(self.db, "a", now.replace(hour=4), 900), "explore")
        self.assertEqual(watch.plan(self.db, "a", now.replace(day=13), 900), "full")
        uid = "12345678-1234-1234-1234-123456789abc"
        log = self.folder / "log"
        log.write_text(json.dumps({"type": "thread.started", "thread_id": uid}))
        self.assertEqual(watch.get_thread(log), uid)
        self.assertEqual(watch.command(uid, self.folder, log)[-3:], ["resume", uid, "-"])

    def test_committed_reports_are_consistent(self):
        evidence.restore(self.db, ROOT / "results/verified.json")
        evidence.export(self.db, check=True)

    def test_supervisor_requires_actual_evidence_even_if_agent_claims_completion(self):
        uid = "eae2757c-b716-455f-9764-7aad57ec95ad"
        args = SimpleNamespace(publish=False, report=False, fresh=False, timeout=60)

        def pretend(argv, **kwargs):
            from unittest.mock import Mock
            self.assertIn("--json", argv)
            kwargs["stdout"].write(json.dumps(dict(type="thread.started", thread_id=uid)).encode())
            Path(argv[argv.index("--output-last-message")+1]).write_text("COMPLETE")
            return Mock(returncode=0)

        with patch("watch.state_path", return_value=self.folder), \
                patch("watch.subprocess.Popen", side_effect=pretend) as popen, patch("builtins.print"):
            self.assertEqual(watch.turn(self.db, "a"*40, "baseline", args), "blocked")
            self.assertEqual(watch.turn(self.db, "a"*40, "baseline", args), "blocked")
            self.assertEqual(popen.call_args.args[0][-3:], ["resume", uid, "-"])
        self.assertFalse(evidence.records(self.db))
