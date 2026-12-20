from copy import deepcopy
import json
import unittest
from unittest.mock import Mock

from lab import interact
from servers.run import observe_interact


class Interaction(unittest.TestCase):
    def test_use_decisions_and_cancellation_are_independent(self):
        for mode in interact.MODES:
            ref = interact.expected(mode)
            self.assertEqual(interact.validate(dict(canvas=ref, rustolia=deepcopy(ref)), mode), "match")
            phases = [e["priority"] for e in ref["events"]]
            self.assertEqual("HIGH_IGNORE" in phases, mode in ("allow", "hit", "deny"))
            self.assertEqual(bool(ref["placements"]), mode in ("allow", "hit", "restore"))
            for field in ("placements", "events", "actor", "world", "observer"):
                alternative = {"events": [], "placements": [] if ref["placements"] else [dict(after=0, cancelled=True)]}
                side = {**ref, field: alternative.get(field, "stone")}
                if field == "events" and ref["placements"]:
                    side["placements"] = [dict(after=0, cancelled=False)]
                pair = dict(canvas=ref, rustolia=side)
                self.assertEqual(interact.validate(pair, mode), "difference")
                self.assertTrue(interact.report_fields(dict(mode=mode, observations=pair))["rows"])
        item = interact.expected("deny")["events"][-1]
        self.assertEqual((item["cancelled"], item["block_use"], item["item_use"]), (False, "ALLOW", "DENY"))
        block = interact.expected("block")["events"][-1]
        self.assertEqual((block["cancelled"], block["block_use"], block["item_use"]), (True, "DENY", "DEFAULT"))
        restored = interact.expected("restore")["events"][-1]
        self.assertEqual((restored["block_use"], restored["item_use"]), ("DEFAULT", "DEFAULT"))

    def test_reject_unexpected_data_and_broken_control(self):
        ref = interact.expected("hit")
        for field in ("relative", "absolute"):
            other = deepcopy(ref)
            other["events"][0][field] = "absent"
            self.assertEqual(interact.validate(dict(canvas=ref, rustolia=other), "hit"), "difference")
            with self.assertRaisesRegex(ValueError, "control"):
                interact.validate(dict(canvas=other, rustolia=other), "hit")
        for field, value in (("relative", "private"), ("target", 1), ("block_use", "path"), ("extra", 0)):
            bad = deepcopy(ref)
            bad["events"][0][field] = value
            with self.assertRaises(ValueError):
                interact.validate(dict(canvas=ref, rustolia=bad), "hit")
        for value in (True, -1, 6):
            bad = deepcopy(ref)
            bad["placements"][0]["after"] = value
            with self.assertRaises(ValueError):
                interact.validate(dict(canvas=ref, rustolia=bad), "hit")

    def test_placement_order_and_support_coordinates(self):
        server, bots = Mock(), Mock()
        target = dict(x=3, y=201, z=-17, material="stone")
        ref = interact.expected("allow")
        bots.request.return_value = dict(actor="dirt", observer="dirt")

        def line(kind, **kw):
            return "RPT " + json.dumps(dict(type=kind, run="a", **kw))

        events = []
        for event in ref["events"]:
            row = dict(event, x=3, y=201, z=-17)
            del row["target"]
            events.append(line("interact_event", **row))
        placement = line("interact_place", cancelled=False)
        inspect = line("inspected", material="dirt")
        server.receive.side_effect = events + [placement, inspect]
        self.assertEqual(observe_interact(server, bots, "a", target, "interact_allow"), ref)
        server.receive.side_effect = [placement] + events + [inspect]
        wrong = observe_interact(server, bots, "a", dict(target, z=0), "interact_allow")
        self.assertEqual(wrong["placements"][0]["after"], 0)
        self.assertFalse(wrong["events"][0]["target"])
        self.assertEqual(interact.validate(dict(canvas=ref, rustolia=wrong), "allow"), "difference")
