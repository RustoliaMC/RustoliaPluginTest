from copy import deepcopy
import json
import unittest
from unittest.mock import Mock

from lab import window_close as window
from servers.run import WINDOW_MODES, observe_window


class WindowCloseTest(unittest.TestCase):
    def test_pairs(self):
        self.assertEqual(set(WINDOW_MODES), {"window_" + m for m in window.MODES})
        for mode in window.MODES:
            ref = window.expected(mode)
            self.assertEqual(window.validate(dict(canvas=ref, rustolia=ref), mode), "match")
            side = deepcopy(ref)
            side["client"]["otherPackets"] = 1
            pair = dict(canvas=ref, rustolia=side)
            self.assertEqual(window.validate(pair, mode), "difference")
            self.assertIn("client", window.report_fields(dict(observations=pair, mode=mode))["rows"])
            with self.assertRaisesRegex(ValueError, "control"):
                window.validate(dict(canvas=side, rustolia=ref), mode)
        self.assertEqual(window.expected("inventory")["action"], 1)
        self.assertEqual(window.expected("player")["events"][-1]["reason"], "PLUGIN")
        self.assertEqual(window.expected("reason")["events"][-1]["reason"], "CANT_USE")
        self.assertFalse(window.expected("watch")["client"]["closed"])

    def test_independent_delivery(self):
        ref = window.expected("inventory")
        for section, key, value in (("client", "closed", False), ("client", "packets", 0),
                                    ("client", "matched", False), ("later", "actor", False)):
            candidate = deepcopy(ref)
            candidate[section][key] = value
            self.assertEqual(window.validate(dict(canvas=ref, rustolia=candidate), "inventory"), "difference")
        side = window.expected("watch")
        for action in ("unsupported", "illegal_state", "missing", 0, 1):
            side["action"] = action
            self.assertEqual(window.validate(dict(canvas=ref, rustolia=side), "inventory"), "difference")
        for action in (True, -1, "void", "private"):
            with self.assertRaisesRegex(ValueError, "action"):
                window.validate(dict(canvas=ref, rustolia=dict(ref, action=action)), "inventory")
        for section, key, value in (("opened", "opened", False), ("client", "closed", 1),
                                    ("client", "packets", True), ("before", "actor", 1), ("after", "raw", "")):
            wrong = deepcopy(ref)
            wrong[section][key] = value
            with self.assertRaises(ValueError):
                window.validate(dict(canvas=ref, rustolia=wrong), "inventory")
        wrong = deepcopy(ref)
        wrong["events"][-1]["reason"] = "private"
        with self.assertRaises(ValueError):
            window.validate(dict(canvas=ref, rustolia=wrong), "inventory")

    def test_action_and_later_delivery(self):
        for mode in window.MODES:
            ref = window.expected(mode)
            server, bots = Mock(), Mock()
            bots.request.side_effect = [{}, ref["opened"], {}, ref["client"]]
            records = [dict(type="chest_event", **e) for e in ref["events"]]
            records.insert(4, dict(type="window_action", **{k: ref[k] for k in ("action", "before", "after")}))
            records.append(dict(type="window_later", later=ref["later"]))
            server.receive.side_effect = ["RPT " + json.dumps(dict(run="a", **r)) for r in records]
            self.assertEqual(observe_window(server, bots, "a", {}), ref)
            self.assertEqual([c.args[0] for c in bots.request.call_args_list],
                             ["chest-place", "chest-open", "chest-watch", "chest-sample"])
            self.assertEqual([c.args[0] for c in server.send.call_args_list], ["rpt view a Alice", "rpt inspect a"])
