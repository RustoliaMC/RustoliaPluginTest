"""Offline checks only. No child processes, ports or Minecraft clients."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from servers import build, run


def record(kind, **fields):
    return "12:30 [RustoliaProbe] RPT " + json.dumps(dict(type=kind, run="r", **fields))


class RunnerTest(unittest.TestCase):
    def setUp(self):
        self.target = dict(x=8, y=201, z=8, material="stone")
        self.server = Mock()
        self.bots = Mock()
        self.bots.request.return_value = {"actor": "air", "observer": "air"}

    def trial(self, *log):
        self.server.receive.side_effect = [
            "noise", record("prepared", mode="allow", **self.target), *log,
            record("inspected", material="air")]
        return run.observe(self.server, self.bots, "allow", "r")

    def test_joins_ready_in_either_order(self):
        self.server.receive.side_effect = [
            record("ready"), "RUSTOLIA READY 127.0.0.1:12345",
            "Done (3.2s)!", record("ready")]
        run.ready(self.server, "rustolia", 12345)
        run.ready(self.server, "canvas", 12345)
        self.assertEqual(self.server.receive.call_count, 4)

    def test_evidence(self):
        sequence = ("LOWEST", "NORMAL", "HIGH_IGNORE", "HIGH", "MONITOR", "MONITOR")
        events = [record("event", priority=p, player="Alice", cancelled=False, owned=True, **self.target)
                  for p in sequence]
        result = self.trial(*events, record("world", material="air"))
        self.bots.request.assert_called_once_with("break", 35, **self.target)
        self.assertEqual([c.args[0] for c in self.server.send.call_args_list],
                         ["rpt prepare r allow", "rpt inspect r"])
        self.assertEqual([e["priority"] for e in result["events"]],
                         ["LOWEST", "NORMAL", "HIGH", "HIGH_IGNORE", "MONITOR", "MONITOR"])
        self.assertEqual(set(result["events"][0]), set(run.EVENT_KEYS))
        self.assertEqual(result["actor"], "air")

    def test_missing_event_uses_explicit_world_read(self):
        evidence = self.trial(record("event").replace('"r"', '"stale"'))
        self.assertEqual(evidence["events"], [])
        self.assertEqual(evidence["world"], "air")

    def test_inconclusive_on_probe_failure(self):
        with self.assertRaisesRegex(RuntimeError, "probe error"):
            self.trial(record("error", reason="fixture-failure"))
        with self.assertRaisesRegex(RuntimeError, "target mismatch"):
            self.trial(record("event", x=0, y=0, z=0))

    def test_no_implicit_eula(self):
        with patch.object(run, "one_side") as boot:
            with self.assertRaisesRegex(RuntimeError, "EULA"):
                run.run_pair(Path("."), Path("ignored"), "allow", False)
        boot.assert_not_called()

    def test_isolated_server_settings(self):
        properties = run.properties(15000).splitlines()
        for required in ("server-ip=127.0.0.1", "server-port=15000", "enable-rcon=false",
                         "enable-query=false", "spawn-protection=0", "online-mode=false"):
            self.assertIn(required, properties)

    @patch.object(build, "command")
    def test_refresh_only_replaces_probe_with_the_pinned_classpath(self, command):
        with TemporaryDirectory(dir=Path(__file__).parent) as temp:
            bundle = Path(temp)
            dep = bundle / "api.jar"
            dep.write_bytes(b"original")
            (bundle / "api-classpath.txt").write_text(str(dep) + "\n", encoding="utf-8")
            probe = bundle / "Probe.jar"
            probe.write_bytes(b"first")
            manifest = dict(build.BASE, **build.compile_probe(bundle))
            (bundle / "manifest.json").write_text(json.dumps(manifest))
            command.reset_mock()
            command.side_effect = lambda *args: probe.write_bytes(b"new")
            refreshed = build.refresh_probe(bundle)
            self.assertEqual(command.call_count, 1)
            self.assertEqual(command.call_args.args[2], "probe/build.py")
            self.assertEqual(refreshed["probe_sha256"], build.sha256(probe))
            self.assertNotEqual(refreshed["probe_sha256"], manifest["probe_sha256"])
            self.assertEqual(refreshed, json.loads((bundle / "manifest.json").read_text()))
            dep.write_bytes(b"different")
            with self.assertRaisesRegex(RuntimeError, "classpath changed"):
                build.refresh_probe(bundle)
            self.assertEqual(command.call_count, 1)


if __name__ == "__main__":
    unittest.main()
