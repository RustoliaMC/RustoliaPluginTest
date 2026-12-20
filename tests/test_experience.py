from copy import deepcopy
import json
import unittest
from unittest.mock import Mock

from lab import experience
from servers.run import observe_experience


class Experience(unittest.TestCase):
    def test_client_and_java_state(self):
        for mode in experience.MODES:
            ref = experience.expected(mode)
            self.assertEqual(experience.validate(dict(canvas=ref, rustolia=deepcopy(ref)), mode), "match")
            self.assertEqual(ref["immediate"], ref["later"])
            self.assertEqual(bool(ref["events"]), mode in {"points", "mending", "levels", "level", "convert"})
            if mode in ("fake", "display"):
                self.assertEqual(ref["later"], experience.state())
                self.assertNotEqual(ref["actor"], ref["later"])
            for k, v in (("actor", None), ("observer_clear", False), ("result", "unsupported"),
                         ("immediate", {**ref["immediate"], "level": 15}),
                         ("later", {**ref["later"], "points": 103})):
                pair = dict(canvas=ref, rustolia={**ref, k: v})
                self.assertEqual(experience.validate(pair, mode), "difference")
                self.assertIn(k, experience.report_fields(dict(mode=mode, observations=pair))["rows"])

    def test_reject_invalid_markers_and_control(self):
        ref = experience.expected("points")
        missed = {**ref, "events": []}
        self.assertEqual(experience.validate(dict(canvas=ref, rustolia=missed), "points"), "difference")
        with self.assertRaisesRegex(ValueError, "control"):
            experience.validate(dict(canvas=missed, rustolia=ref), "points")
        for k, v in (("events", [{"before": 0}]), ("result", "private"), ("observer_clear", 1),
                     ("actor", {**ref["actor"], "level": False}), ("later", {**ref["later"], "name": "text"})):
            with self.assertRaises(ValueError):
                experience.validate(dict(canvas=ref, rustolia={**ref, k: v}), "points")

    def test_level_event_before_or_after_return(self):
        for mode in experience.MODES:
            ref = experience.expected(mode)
            server, bots = Mock(), Mock()
            bots.request.return_value = {k: ref[k] for k in ("actor", "observer_clear")}
            events = ["RPT " + json.dumps(dict(run="a", type="xp_event", **e)) for e in ref["events"]]
            call = "RPT " + json.dumps(dict(run="a", type="xp_applied", result="ok", state=ref["immediate"]))
            later = "RPT " + json.dumps(dict(run="a", type="xp_inspected", state=ref["later"]))
            for lines in (events + [call, later], [call] + events + [later]):
                server.receive.side_effect = lines
                self.assertEqual(observe_experience(server, bots, "a", {}), ref)
            for lines in ([later], [call, call, later]):
                server.receive.side_effect = lines
                with self.assertRaises(RuntimeError):
                    observe_experience(server, bots, "a", {})
