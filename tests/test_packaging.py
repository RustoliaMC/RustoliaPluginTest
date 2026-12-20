from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock
import zipfile

from servers.build import MINECRAFT, paperclip, sha256
from servers.run import PLAYERS, collect_failure_logs, properties, seed_paperclip_cache, stage_rustolia, wait_for_joins


class LocalWorld(unittest.TestCase):
    def test_plugin_joins_required_in_either_order(self):
        a = 'INFO: RPT {"type":"join","player":"Alice"}'
        b = 'INFO: RPT {"type":"join","player":"Bob"}'
        for first, second in ((a, b), (b, a)):
            server = Mock()
            server.receive.side_effect = [first, "Player joined", second]
            wait_for_joins(server)
            self.assertEqual(server.receive.call_count, 3)
        server.receive.side_effect = [a, a]
        with self.assertRaisesRegex(RuntimeError, "repeated join"):
            wait_for_joins(server)
        server.receive.side_effect = [a, RuntimeError("timeout")]
        with self.assertRaisesRegex(RuntimeError, "timeout"):
            wait_for_joins(server)

    def test_only_staged_debug_host_gets_a_larger_stack(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle = Path(tmp) / "bundle"
            (bundle / "rustolia/plugin-host").mkdir(parents=True)
            for profile in ("debug", "release"):
                (bundle / "manifest.json").write_text('{"profile":"' + profile + '"}')
                stage = Path(tmp) / profile
                stage_rustolia(bundle, stage)
                args = stage / "plugin-host/jvm.args"
                if profile == "debug":
                    self.assertEqual(args.read_text(), "-Xss16m\n")
                else:
                    self.assertFalse(args.exists())
            self.assertFalse((bundle / "rustolia/plugin-host/jvm.args").exists())

    def test_failure_keeps_only_diagnostic_logs(self):
        with tempfile.TemporaryDirectory() as tmp:
            destination = Path(tmp)
            server = destination / "world"
            logs = server / "tmp/session.demo/logs"
            logs.mkdir(parents=True)
            (logs / "latest.log").write_text("Missing data")
            (logs / "other.txt").write_text("ignore")
            collect_failure_logs(server, destination)
            self.assertEqual((destination / "session.demo-latest.log").read_text(), "Missing data")
            self.assertFalse((destination / "session.demo-other.txt").exists())

    def test_only_named_loopback_clients(self):
        settings = dict(line.split("=", 1) for line in properties(32500).splitlines())
        self.assertEqual(settings["server-ip"], "127.0.0.1")
        self.assertEqual(settings["white-list"], "true")
        self.assertEqual(settings["max-players"], "2")
        self.assertEqual([player["name"] for player in PLAYERS], ["Alice", "Bob"])
        self.assertEqual(len({player["uuid"] for player in PLAYERS}), 2)


class PaperclipSelection(unittest.TestCase):
    def test_cache_requires_pinned_content_and_name(self):
        with tempfile.TemporaryDirectory() as root:
            directory = Path(root)
            source = directory / "gradle.jar"
            source.write_bytes(b"vanilla server")
            target = f"mojang_{MINECRAFT}.jar"
            digest = sha256(source)
            for name, expected in (("../other.jar", digest), (target, "0" * 64), (target, digest)):
                with zipfile.ZipFile(directory / "canvas.jar", "w") as archive:
                    archive.writestr("META-INF/download-context", f"{expected}\thttps://example.org/\t{name}\n")
                if expected == digest and name == target:
                    seed_paperclip_cache(directory, source)
                    self.assertEqual((directory / "cache" / target).read_bytes(), source.read_bytes())
                else:
                    with self.assertRaisesRegex(RuntimeError, "does not match"):
                        seed_paperclip_cache(directory, source)
                    self.assertFalse((directory / "cache").exists())

    def test_two_launchers_with_identical_main_class(self):
        with tempfile.TemporaryDirectory() as root:
            source = Path(root)
            libs = source / "canvas-server/build/libs"
            libs.mkdir(parents=True)
            for name in ("bundler", "paperclip", "second-paperclip"):
                path = libs / f"canvas-{name}.jar"
                with zipfile.ZipFile(path, "w") as archive:
                    archive.writestr("META-INF/MANIFEST.MF", "Main-Class: io.papermc.paperclip.Main\r\n")
                    if name != "bundler":
                        archive.writestr("META-INF/download-context", "test")
                        archive.writestr("META-INF/patches.list", "test")
                if name == "paperclip":
                    self.assertEqual(paperclip(source), path)
                else:
                    with self.assertRaisesRegex(RuntimeError, "expected one"):
                        paperclip(source)
