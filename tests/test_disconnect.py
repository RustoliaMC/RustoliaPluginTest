from copy import deepcopy
import json
import unittest
from unittest.mock import Mock

from lab import disconnect
from servers.run import observe_disconnect


class Disconnect(unittest.TestCase):
    def test_close_and_quit_reference_order(self):
        idle = disconnect.expected("idle")["events"]
        opened = disconnect.expected("chest")["events"]
        self.assertEqual([e["priority"] for e in idle], ["LOWEST", "MONITOR", "CLOSE"])
        self.assertEqual((idle[-1]["inventory"], idle[-1]["reason"]), ("CRAFTING", "UNLOADED"))
        self.assertEqual(opened[1:], idle)
        self.assertEqual((opened[0]["inventory"], opened[0]["reason"]), ("CHEST", "CANT_USE"))

    def test_client_state_and_order(self):
        for mode in ("idle", "chest"):
            ref = disconnect.expected(mode)
            side = deepcopy(ref)
            pair = dict(canvas=ref, rustolia=side)
            self.assertEqual(disconnect.validate(pair, mode), "match")
            side["events"].reverse()
            self.assertEqual(disconnect.validate(pair, mode), "difference")
            side["events"] = [e for e in ref["events"] if e["priority"] != "CLOSE"]
            self.assertEqual(disconnect.validate(pair, mode), "difference")
            report = disconnect.report_fields(dict(observations=pair, mode=mode))
            self.assertIn("UNLOADED", report["rows"])
            with self.assertRaisesRegex(ValueError, "control"):
                disconnect.validate(dict(canvas=side, rustolia=ref), mode)

    def test_missing_or_invalid_evidence(self):
        ref = disconnect.expected("idle")
        for field, value in (("seen", False), ("ended", 1), ("chest", True)):
            side = deepcopy(ref)
            side["client"][field] = value
            with self.assertRaises(ValueError):
                disconnect.validate(dict(canvas=ref, rustolia=side), "idle")
        for field, value in (("reason", "private"), ("inventory", "private"), ("sync", 1), ("extra", "/private")):
            side = deepcopy(ref)
            side["events"][-1][field] = value
            with self.assertRaises(ValueError):
                disconnect.validate(dict(canvas=ref, rustolia=side), "idle")

    def test_no_close_sent_before_departure(self):
        for mode in ("idle", "chest"):
            ref = disconnect.expected(mode)
            server, bots = Mock(), Mock()
            window = dict(opened=True, size=27, item="air", count=0, rest_empty=True, other_closed=True)
            bots.request.side_effect = ([{}, window] if mode == "chest" else []) + [ref["client"]]
            lines = ['RPT {"type":"disconnect_event","run":"other"}']
            for event in ref["events"]:
                lines.append("RPT " + json.dumps(dict(type="disconnect_event", run="a", **event)))
            lines.append("RPT " + json.dumps(dict(type="disconnect_inspected", run="a", **ref["server"])))
            server.receive.side_effect = lines
            result = observe_disconnect(server, bots, "a", dict(material="stone"), "disconnect_" + mode)
            self.assertEqual(result, ref)
            actions = [c.args[0] for c in bots.request.call_args_list]
            self.assertEqual(actions, ["chest-place", "chest-open", "disconnect"] if mode == "chest" else ["disconnect"])
            server.send.assert_called_once_with("rpt inspect a")
