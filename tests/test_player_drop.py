from copy import deepcopy
import json
import unittest
from unittest.mock import Mock

from lab import player_drop
from servers.run import observe_drop


class PlayerDrop(unittest.TestCase):
    def test_inventory_and_both_replicas(self):
        for mode in player_drop.MODES:
            ref = player_drop.expected(mode)
            pair = dict(canvas=ref, rustolia=deepcopy(ref))
            self.assertEqual(player_drop.validate(pair, mode), "match")
            self.assertEqual(ref["total"], dict(allow=2, cancel=3, stack=0, replace=2)[mode])
            self.assertEqual(ref["clients"][0], ref["clients"][1])
            self.assertEqual(ref["clients"][0]["hand"], ref["hand"])
            self.assertEqual(ref["events"][0]["dropped"]["item"], "diamond")
            if mode == "cancel":
                self.assertEqual([e["priority"] for e in ref["events"]], ["LOWEST", "NORMAL", "MONITOR"])
                self.assertEqual(ref["clients"][0]["drops"], [])
            elif mode == "replace":
                self.assertEqual(ref["clients"][1]["drops"], [dict(item="emerald", count=2)])
            else:
                self.assertEqual(ref["clients"][1]["drops"][0]["count"], 3 - ref["total"])

    def test_one_sided_replication_and_rejected_mutation(self):
        for field in ("spawned", "drops", "hand"):
            ref = player_drop.expected("allow")
            other = deepcopy(ref)
            other["clients"][1][field] = player_drop.expected("cancel")["clients"][1][field]
            pair = dict(canvas=ref, rustolia=other)
            self.assertEqual(player_drop.validate(pair, "allow"), "difference")
            self.assertIn(field, player_drop.report_fields(dict(mode="allow", observations=pair))["rows"])
            with self.assertRaisesRegex(ValueError, "control"):
                player_drop.validate(dict(canvas=other, rustolia=ref), "allow")
        ref = player_drop.expected("replace")
        other = deepcopy(ref)
        other["events"][1]["rejected"] = True
        self.assertEqual(player_drop.validate(dict(canvas=ref, rustolia=other), "replace"), "difference")

    def test_bounded_output(self):
        ref = player_drop.expected("allow")
        for key, value in [("item", "private"), ("count", -1), ("count", True), ("other", "path")]:
            other = deepcopy(ref)
            other["clients"][0]["drops"][0][key] = value
            with self.assertRaises(ValueError):
                player_drop.validate(dict(canvas=ref, rustolia=other), "allow")

    def test_collect_only_this_run_and_inspect_even_without_callbacks(self):
        server, bots = Mock(), Mock()
        ref = player_drop.expected("stack")
        bots.request.return_value = {k: ref[k] for k in ("clients", "same_entities")}
        final = dict(type="drop_inspected", run="a", hand=ref["hand"], same_slot=True, total=0)
        for events in (ref["events"], []):
            lines = ['RPT {"type":"drop_event","run":"old"}']
            lines.extend("RPT " + json.dumps(dict(type="drop_event", run="a", **event)) for event in events)
            server.receive.side_effect = lines + ["RPT " + json.dumps(final)]
            observed = observe_drop(server, bots, "a", dict(material="stone"), "drop_stack")
            self.assertEqual(observed, {**ref, "events": events})
            server.send.assert_called_with("rpt inspect a")
            bots.request.assert_called_with("drop", 25, stack=True, material="stone")
