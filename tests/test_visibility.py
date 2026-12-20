from copy import deepcopy
import json
import unittest
from unittest.mock import Mock

from lab import visibility
from servers.run import observe_visibility


class Visibility(unittest.TestCase):
    def test_hide_and_unlist_have_distinct_effects(self):
        for mode in visibility.MODES:
            ref = visibility.expected(mode)
            self.assertEqual(visibility.validate(dict(canvas=ref, rustolia=deepcopy(ref)), mode), "match")
            self.assertEqual(len(ref["events"]), 0 if mode == "tab" else 2)
            first, second = ref["steps"]
            self.assertEqual(first["bob_tab"], "unlisted" if mode == "tab" else "absent")
            self.assertEqual(first["bob_entity"], mode == "tab")
            self.assertTrue(first["alice_entity"] and second["bob_entity"])
            self.assertEqual(first["result"] == "illegal_state", mode == "hidden")
            for k, v in (("result", "unsupported"), ("bob_entity", False), ("alice_tab", "unlisted")):
                side = deepcopy(ref)
                side["steps"][1][k] = v
                pair = dict(canvas=ref, rustolia=side)
                self.assertEqual(visibility.validate(pair, mode), "difference")
                self.assertIn(k, visibility.report_fields(dict(mode=mode, observations=pair))["rows"])

    def test_malformed_views_and_missing_event(self):
        ref = visibility.expected("player")
        missed = dict(ref, events=[])
        self.assertEqual(visibility.validate(dict(canvas=ref, rustolia=missed), "player"), "difference")
        with self.assertRaisesRegex(ValueError, "control"):
            visibility.validate(dict(canvas=missed, rustolia=ref), "player")
        for key, field, value in (("events", "kind", "private"), ("events", "step", True),
                                  ("steps", "alice_tab", "unknown"), ("steps", "immediate", {"name": "Bob"}),
                                  ("steps", "later", {"player": 1, "entity": False, "reverse": True})):
            side = deepcopy(ref)
            side[key][0][field] = value
            with self.assertRaises(ValueError):
                visibility.validate(dict(canvas=ref, rustolia=side), "player")

    def test_aggregate_two_slot_changes(self):
        for mode in visibility.MODES:
            ref = visibility.expected(mode)
            server, bots = Mock(), Mock()
            lines, responses = [], []
            for n, step in enumerate(ref["steps"], 1):
                responses.append({k: step[k] for k in ("bob_entity", "alice_entity", "bob_tab", "alice_tab")})
                for event in ref["events"]:
                    if event["step"] == n:
                        lines.append("RPT " + json.dumps(dict(type="vis_event", run="a", **event)))
                lines.append("RPT " + json.dumps(dict(type="vis_action", run="a", step=n, result=step["result"],
                                                      state=step["immediate"])))
                lines.append("RPT " + json.dumps(dict(type="vis_inspected", run="a", step=n, state=step["later"])))
            server.receive.side_effect = lines
            bots.request.side_effect = responses
            self.assertEqual(observe_visibility(server, bots, "a", {}), ref)
            self.assertEqual(server.send.call_count, 2)
            server.receive.side_effect = lines[-1:]
            bots.request.side_effect = responses
            with self.assertRaises(RuntimeError):
                observe_visibility(server, bots, "a", {})
