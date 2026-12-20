"""Line-oriented control of the local server and bot processes."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
from queue import Empty, Queue
import re
import signal
import subprocess
from threading import Thread
from time import monotonic
import uuid


class Channel:
    """Read continuously so verbose logs cannot block a pending action."""

    def __init__(self, child, log):
        self.child = child
        self.log = log
        self.lines = Queue()
        self.reader = Thread(target=self._read, daemon=True)
        self.reader.start()

    def _read(self):
        try:
            with self.log.open("xb") as dest:
                for raw in self.child.stdout:
                    dest.write(raw)
                    dest.flush()
                    self.lines.put(re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", raw.decode(errors="replace").strip()))
        finally:
            self.lines.put(None)

    def send(self, text):
        self.child.stdin.write((text + "\n").encode())
        self.child.stdin.flush()

    def receive(self, deadline):
        remaining = deadline - monotonic()
        try:
            if remaining <= 0:
                raise Empty
            line = self.lines.get(timeout=remaining)
        except Empty:
            raise RuntimeError(f"timeout waiting for output in {self.log}") from None
        if line is None:
            code = self.child.poll()
            reason = "unexpected EOF" if code is None else f"process exited with status {code}"
            raise RuntimeError(f"{reason}, see {self.log}")
        return line

    def request(self, action, timeout, **data):
        request_id = uuid.uuid4().hex
        self.send(json.dumps({"id": request_id, "action": action, **data}))
        response = json.loads(self.receive(monotonic() + timeout))
        if (not isinstance(response, dict) or response.get("id") != request_id
                or response.get("ok") is not True):
            raise RuntimeError(f"controller failed on {action}, see {self.log}")
        return response["result"]

    def finish(self, timeout):
        if self.child.wait(timeout=timeout):
            raise RuntimeError(f"unclean shutdown, see {self.log}")


@contextmanager
def controlled(argv, directory, label):
    # Do not pass the coordinating agent's credentials, JVM flags, data
    # overrides or user home to the server or bots.
    java = Path(os.environ["JAVA_HOME"]).resolve(strict=True)
    tmp = directory / "tmp"
    tmp.mkdir(exist_ok=True)
    env = {
        "PATH": str(java / "bin") + os.pathsep + os.environ["PATH"],
        "JAVA_HOME": str(java), "HOME": str(directory), "TMPDIR": str(tmp),
        "LC_ALL": "C.UTF-8", "RUSTOLIA_PLUGIN_TMPDIR": str(tmp),
    }
    log = directory.parent / (label + ".log")
    with (directory.parent / (label + ".stderr.log")).open("xb") as errors:
        child = subprocess.Popen(argv, cwd=directory, start_new_session=True, env=env,
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=errors if label == "bots" else subprocess.STDOUT)
        pipe = Channel(child, log)
        try:
            yield pipe
        finally:
            if child.poll() is None:
                try:
                    os.killpg(child.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                child.wait()
            pipe.reader.join(timeout=3)
            child.stdin.close()
            child.stdout.close()
