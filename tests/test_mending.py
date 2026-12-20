from copy import deepcopy
import json
import unittest
from unittest.mock import Mock

from lab import mending
from servers.run import observe_mending


class Mending(unittest.TestCase):
    def test_mend_and_exp_balances(self):
        for mode in mending.MODES:
            ref = mending.expected(mode)
            self.assertEqual(mending.validate(dict(canvas=ref, rustolia=deepcopy(ref)), mode), "match")
            self.assertEqual(ref["tool"], 8 if mode in ("cancel", "bypass") else 0)
            self.assertEqual(len(ref["events"]), {"cancel": 3, "bypass": 0}.get(mode, 4))
            self.assertEqual((8 - ref["tool"]) // 2 + (ref["remaining"] or ref["later"]["points"]), 6)
            for k, v in (("result", "unsupported"), ("tool", -1), ("observed_tool", 3), ("observer_clear", False),
                         ("remaining", 7), ("later", {**ref["later"], "damage": 9})):
                pair = dict(canvas=ref, rustolia={**ref, k: v})
                self.assertEqual(mending.validate(pair, mode), "difference")
                self.assertIn(k, mending.report_fields(dict(mode=mode, observations=pair))["rows"])

    def test_corrupt_or_missing_callbacks(self):
        ref = mending.expected("allow")
        missed = dict(ref, events=[])
        self.assertEqual(mending.validate(dict(canvas=ref, rustolia=missed), "allow"), "difference")
        with self.assertRaisesRegex(ValueError, "control"):
            mending.validate(dict(canvas=missed, rustolia=ref), "allow")
        for k, v in (("tool", True), ("result", "private"), ("actor", {"name": "Alice"}), ("remaining", False),
                     ("events", [{**ref["events"][0], "hand": 1}])):
            with self.assertRaises(ValueError):
                mending.validate(dict(canvas=ref, rustolia=dict(ref, **{k: v})), "allow")

    def test_merge_marks_and_client_views(self):
        for mode in mending.MODES:
            server, bots = Mock(), Mock()
            ref = mending.expected(mode)
            bots.request.return_value = {k: ref[k] for k in ("actor", "observer_clear", "tool", "observed_tool")}
            events = ["RPT " + json.dumps(dict(type="mend_event", run="a", **e)) for e in ref["events"]]
            call = "RPT " + json.dumps(dict(type="mend_applied", run="a", result="ok", remaining=ref["remaining"],
                                            state=ref["immediate"]))
            later = "RPT " + json.dumps(dict(type="mend_inspected", run="a", state=ref["later"]))
            server.receive.side_effect = events + [call, later]
            self.assertEqual(observe_mending(server, bots, "a", {}), ref)
            for lines in ([call, call], [later]):
                server.receive.side_effect = lines
                with self.assertRaises(RuntimeError):
                    observe_mending(server, bots, "a", {})
