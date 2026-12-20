from copy import deepcopy
import json
import unittest
from unittest.mock import Mock

from lab import teleport
from servers.run import observe_teleport


class Teleport(unittest.TestCase):
    def test_change_cause_cancel_and_redirect(self):
        for mode in teleport.MODES:
            ref = teleport.expected(mode)
            self.assertEqual(teleport.validate(dict(canvas=ref, rustolia=deepcopy(ref)), mode), "match")
            self.assertEqual(ref["events"][0]["to"], "requested")
            self.assertEqual(ref["events"][0]["cause"], "COMMAND" if mode == "cause" else "PLUGIN")
            self.assertEqual(ref["location"], {"cancel": "start", "replace": "redirected"}.get(mode, "requested"))
            self.assertEqual(ref["after"], 3 if mode == "cancel" else 4)
            for field in ("location", "actor", "observer", "bob", "success", "after"):
                value = {"success": not ref["success"], "after": 0}.get(field, "other")
                pair = dict(canvas=ref, rustolia={**ref, field: value})
                self.assertEqual(teleport.validate(pair, mode), "difference")
                self.assertTrue(teleport.report_fields(dict(mode=mode, observations=pair))["rows"])

    def test_invalid_markers_and_control(self):
        ref = teleport.expected("allow")
        missed = {**ref, "events": [], "post": [], "after": 0}
        self.assertEqual(teleport.validate(dict(canvas=ref, rustolia=missed), "allow"), "difference")
        with self.assertRaisesRegex(ValueError, "control"):
            teleport.validate(dict(canvas=missed, rustolia=ref), "allow")
        for key, value in (("post", []), ("player_events", 1)):
            self.assertEqual(teleport.validate(dict(canvas=ref, rustolia={**ref, key: value}), "allow"), "difference")
        for k, v in (("from", "private"), ("cause", "text"), ("owned", 1), ("other", 3)):
            side = deepcopy(ref)
            side["events"][0][k] = v
            with self.assertRaises(ValueError):
                teleport.validate(dict(canvas=ref, rustolia=side), "allow")

    def test_inspection_after_completion(self):
        for mode in teleport.MODES:
            server, bots = Mock(), Mock()
            ref = teleport.expected(mode)
            bots.request.return_value = {k: ref[k] for k in ("actor", "observer", "bob")}
            lines = ["RPT " + json.dumps(dict(run="a", type="teleport_event", **e)) for e in ref["events"]]
            for post in ref["post"]:
                row = {k: v for k, v in post.items() if k != "after"}
                lines.append("RPT " + json.dumps(dict(run="a", type="teleport_post", **row)))
            done = "RPT " + json.dumps(dict(run="a", type="teleport_done", success=ref["success"]))
            inspect = "RPT " + json.dumps(dict(run="a", type="teleport_inspected", location=ref["location"]))
            server.receive.side_effect = lines + [done, inspect]
            self.assertEqual(observe_teleport(server, bots, "a", dict(x=4)), ref)
            server.send.assert_called_once_with("rpt inspect a")
            for extra in ([inspect], [done, done, inspect]):
                server.receive.side_effect = lines + extra
                with self.assertRaises(RuntimeError):
                    observe_teleport(server, bots, "a", dict(x=4))
