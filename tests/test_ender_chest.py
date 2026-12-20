from copy import deepcopy
import json
import unittest
from unittest.mock import Mock, call

from lab import ender_chest
from servers.run import observe_chest


class EnderChest(unittest.TestCase):
    def test_player_isolation_and_permission_outcomes(self):
        for mode in ("allow", "cancel"):
            ref = ender_chest.expected(mode)
            pair = dict(canvas=ref, rustolia=deepcopy(ref))
            self.assertEqual(ender_chest.validate(pair, mode), "match")
            self.assertEqual(ref["clients"][0]["opened"], mode == "allow")
            self.assertEqual(ref["clients"][1]["item"], "emerald")
            self.assertEqual([e["player"] for e in ref["events"] if e["priority"] == "CLOSE"],
                             ["Alice", "Bob"] if mode == "allow" else ["Bob"])
            for phase in ("before", "clients", "views", "after", "events"):
                side = deepcopy(ref)
                side[phase][-1]["item"] = "diamond"
                pair["rustolia"] = side
                self.assertEqual(ender_chest.validate(pair, mode), "difference")
                report = ender_chest.report_fields(dict(observations=pair, mode=mode))
                self.assertIn("item", report["rows"])
                self.assertTrue(report["impact"])

    def test_missing_event_and_failed_reference(self):
        ref = ender_chest.expected("allow")
        pair = dict(canvas=ref, rustolia={**ref, "events": []})
        self.assertEqual(ender_chest.validate(pair, "allow"), "difference")
        with self.assertRaisesRegex(ValueError, "control"):
            ender_chest.validate(dict(canvas=pair["rustolia"], rustolia=ref), "allow")

    def test_malformed_data_is_not_a_result(self):
        ref = ender_chest.expected("cancel")
        for change in ({"count": False}, {"item": "private"}, {"reason": "path"}, {"other": True},
                       {"kind": "private"}, {"view_type": "path"}):
            side = deepcopy(ref)
            side["events"][0].update(change)
            with self.assertRaises(ValueError):
                ender_chest.validate(dict(canvas=ref, rustolia=side), "cancel")

    def test_only_active_chest_callbacks_are_collected(self):
        server, bots = Mock(), Mock()
        ref = ender_chest.expected("allow")
        bots.request.side_effect = [{}, ref["clients"][0], {}, ref["clients"][1], {}]

        def packet(marker, **row):
            return "RPT " + json.dumps(dict(type=marker, run="a", **row))

        server.receive.side_effect = [
            'RPT {"type":"ender_event","run":"old"}',
            packet("ender_event", **ref["events"][0]),
            packet("ender_view", **ref["views"][0]),
            packet("ender_event", **ref["events"][4]),
            packet("ender_view", **ref["views"][1]),
            packet("ender_inspected", before=ref["before"], after=ref["after"]),
        ]
        result = observe_chest(server, bots, "a", dict(material="stone"), "ender_allow")
        self.assertEqual(result["events"], [ref["events"][0], ref["events"][4]])
        self.assertEqual(result["views"], ref["views"])
        self.assertEqual(result["clients"], ref["clients"])
        self.assertEqual(server.send.call_args_list,
                         [call("rpt view a Alice"), call("rpt view a Bob"), call("rpt inspect a")])
