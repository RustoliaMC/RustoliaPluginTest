"""Host and worker paths, without starting a watcher, Codex or a VM."""
import errno
import os
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import watch
from lab.storage import connect


class HostTest(unittest.TestCase):
    def test_worker_prompt_keeps_credentials_and_ledger_local(self):
        options = SimpleNamespace(publish=False, report=False)
        with patch.dict(os.environ, RPT_WORKER="helper.py"):
            text = watch.prompt("regression", "a" * 40, options)
        for command in ("status", "prepare " + "a" * 40, "logs RUN_ID",
                        "run " + "a" * 40 + " CASE --accept-eula"):
            self.assertIn('python "$env:RPT_WORKER" ' + command, text)
        self.assertIn("Local commits only", text)
        self.assertIn("Never copy credentials", text)
        self.assertIn("python lab.py", text)
        with patch.dict(os.environ):
            os.environ.pop("RPT_WORKER", None)
            self.assertNotIn("RPT_WORKER", watch.prompt("baseline", "a" * 40, options))

    @patch("watch.sys.platform", "win32")
    def test_npm_and_native_launchers(self):
        with patch("watch.shutil.which", side_effect=["bin dir/codex.cmd", "node.exe"]), \
                patch.object(Path, "is_file", return_value=True):
            argv = watch.codex_program()
        self.assertEqual(argv, ["node.exe", str(Path("bin dir/node_modules/@openai/codex/bin/codex.js"))])
        with patch("watch.shutil.which", side_effect=[None, None, "another/codex.exe"]):
            self.assertEqual(watch.codex_program(), ["another/codex.exe"])

    @patch("watch.sys.platform", "win32")
    def test_windows_lock_at_byte_zero_and_contention(self):
        handle = Mock()
        path = Mock()
        path.open.return_value = handle
        windows = Mock()
        with patch.dict("sys.modules", msvcrt=windows):
            self.assertIs(watch.acquire_lock(path), handle)
            handle.seek.assert_called_once_with(0)
            windows.locking.assert_called_once_with(handle.fileno(), windows.LK_NBLCK, 1)
            windows.locking.side_effect = PermissionError(errno.EACCES, "locked")
            with self.assertRaises(BlockingIOError):
                watch.acquire_lock(path)
            handle.close.assert_called_once_with()

    @patch("watch.sys.platform", "win32")
    @patch("watch.subprocess.CREATE_NEW_PROCESS_GROUP", 512, create=True)
    @patch("watch.subprocess.CREATE_NO_WINDOW", 0x8000000, create=True)
    @patch.dict(os.environ, SystemRoot="Windows", RPT_WORKER="worker.py")
    @patch("watch.subprocess.run")
    @patch("watch.subprocess.Popen")
    @patch("builtins.print")
    def test_timeout_closes_new_windows_session(self, _, popen, run):
        child = popen.return_value
        child.pid = 333
        child.poll.return_value = None
        child.communicate.side_effect = subprocess.TimeoutExpired(["codex"], 1)
        args = SimpleNamespace(fresh=True, publish=False, report=False, timeout=1)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            db = connect(root / "ledger.sqlite3")
            try:
                with patch("watch.state_path", return_value=root), \
                        patch("watch.codex_program", return_value=["fake.exe"]), \
                        self.assertRaises(subprocess.TimeoutExpired):
                    watch.turn(db, "b" * 40, "baseline", args)
                self.assertEqual(db.execute("SELECT outcome FROM sessions").fetchone()[0], "failed")
            finally:
                db.close()
        self.assertNotIn("resume", popen.call_args.args[0])
        self.assertEqual(popen.call_args.kwargs["creationflags"], 0x8000200)
        self.assertEqual(run.call_args.args[0][1:], ["/PID", "333", "/T", "/F"])
        child.kill.assert_called_once_with()
        child.wait.assert_called_once_with()

    @patch("watch.sys.platform", "linux")
    def test_linux_group_shutdown(self):
        process = Mock(pid=9)
        with patch("watch.os.killpg", create=True) as kill:
            watch.stop_tree(process)
        kill.assert_called_once_with(9, watch.signal.SIGTERM)
        process.wait.assert_called_once_with(15)
        self.assertEqual(watch.codex_program(), ["codex"])


if __name__ == "__main__":
    unittest.main()
