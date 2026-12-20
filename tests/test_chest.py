from copy import deepcopy
import json
import unittest
from unittest.mock import Mock

from lab import chest
from servers.run import observe_chest


class Chest(unittest.TestCase):
    def test_access_and_denial(self):
        for mode in chest.MODES:
            ref = chest.expected(mode)
            self.assertEqual(chest.validate(dict(canvas=ref, rustolia=deepcopy(ref)), mode), "match")
            self.assertEqual([c["opened"] for c in ref["clients"]], [mode != "cancel", True])
            alice = [e for e in ref["events"] if e["player"] == "Alice"]
            self.assertEqual(len(alice), 3 if mode == "cancel" else 5)
            self.assertEqual(alice[-1]["cancelled"], mode == "cancel")
            self.assertEqual(len(ref["views"]), 2 if mode == "view" else 0)

    def test_event_delivery_and_independent_metadata(self):
        for mode, field, change in [
            ("allow", "handlers", False), ("cancel", "cancelled", False),
            ("view", "inventory", "CRAFTING"), ("reason", "reason", "UNKNOWN"),
        ]:
            ref = chest.expected(mode)
            side = deepcopy(ref)
            side["events"][1 if mode == "cancel" else -1][field] = change
            pair = dict(canvas=ref, rustolia=side)
            self.assertEqual(chest.validate(pair, mode), "difference")
            report = chest.report_fields(dict(observations=pair, mode=mode))
            self.assertIn(field, report["rows"])
            with self.assertRaisesRegex(ValueError, "control"):
                chest.validate(dict(canvas=side, rustolia=ref), mode)
            side["events"].clear()
            self.assertEqual(chest.validate(pair, mode), "difference")

    def test_unusable_client_or_malformed_views(self):
        for mode in ("reason", "view"):
            ref = chest.expected(mode)
            side = deepcopy(ref)
            side["clients"][0].update(opened=False, size=0)
            with self.assertRaisesRegex(ValueError, "Both players"):
                chest.validate(dict(canvas=ref, rustolia=side), mode)
        for key, value in [("kind", "unexpected"), ("size", True), ("viewer", "true"), ("private", "path")]:
            side = deepcopy(ref)
            side["views"][0][key] = value
            with self.assertRaises(ValueError):
                chest.validate(dict(canvas=ref, rustolia=side), "view")

    def test_capture_before_client_close_and_after_second_player(self):
        for mode in chest.MODES:
            ref = chest.expected(mode)
            server, bots = Mock(), Mock()
            bots.request.side_effect = [{}, ref["clients"][0], {}, ref["clients"][1], {}]
            lines = ['RPT {"type":"chest_event","run":"old"}']
            for i, player in enumerate(chest.PLAYERS):
                for event in ref["events"]:
                    if event["player"] != player:
                        continue
                    if mode == "view" and event["priority"] == "CLOSE":
                        lines.append("RPT " + json.dumps(dict(type="chest_view", run="a", **ref["views"][i])))
                    lines.append("RPT " + json.dumps(dict(type="chest_event", run="a", **event)))
            lines.append('RPT {"type":"chest_inspected","run":"a","closed":[true,true]}')
            server.receive.side_effect = lines
            result = observe_chest(server, bots, "a", dict(material="stone"), "chest_" + mode)
            self.assertEqual(result, ref)
            self.assertEqual([c.args[0] for c in bots.request.call_args_list],
                             ["chest-place", "chest-open", "chest-close", "chest-open", "chest-close"])
