from copy import deepcopy
import json
import unittest
from unittest.mock import Mock

from lab import inventory_click as clicks
from servers.run import observe_click


class InventoryClicks(unittest.TestCase):
    def test_pickup_and_rollback(self):
        for mode in clicks.MODES:
            ref = clicks.expected(mode)
            self.assertEqual(clicks.validate(dict(canvas=ref, rustolia=deepcopy(ref)), mode), "match")
            count = 0 if mode in ("cancel", "deny") else 3 if mode == "right" else 5
            self.assertEqual(ref["cursor"], clicks.stack(count))
            self.assertEqual(ref["hand"], clicks.stack(5 - count))
            self.assertEqual(ref["events"][0]["current"], clicks.stack(5))
            for key in ("hand", "cursor", "actor", "observer", "carried", "events"):
                other = {**ref, key: clicks.stack(1) if key != "events" else []}
                pair = dict(canvas=ref, rustolia=other)
                self.assertEqual(clicks.validate(pair, mode), "difference")
                self.assertTrue(clicks.report_fields(dict(mode=mode, observations=pair))["rows"])
        restored = clicks.expected("restore")["events"]
        self.assertEqual([e["result"] for e in restored], ["DEFAULT", "DENY", "ALLOW", "ALLOW"])
        self.assertNotIn("HIGH_IGNORE", [e["priority"] for e in restored])

    def test_reject_wrong_reference_and_invalid_shapes(self):
        ref = clicks.expected("view")
        altered = deepcopy(ref)
        altered["events"][0]["bottom"] = False
        self.assertEqual(clicks.validate(dict(canvas=ref, rustolia=altered), "view"), "difference")
        with self.assertRaisesRegex(ValueError, "control"):
            clicks.validate(dict(canvas=altered, rustolia=altered), "view")
        for key, value in (("slot", True), ("slot", 9000), ("type_name", "text"), ("hotbar", None),
                           ("raw", -1000), ("other", 1), ("click", "invalid"), ("cursor", dict(item="air", count=True))):
            bad = deepcopy(ref)
            bad["events"][0][key] = value
            with self.assertRaises(ValueError):
                clicks.validate(dict(canvas=ref, rustolia=bad), "view")

    def test_read_cursor_and_hand_independently_of_callbacks(self):
        for mode in clicks.MODES:
            ref = clicks.expected(mode)
            server, bots = Mock(), Mock()
            bots.request.return_value = {k: ref[k] for k in ("actor", "observer", "carried")}
            lines = ["RPT " + json.dumps(dict(type="click_event", run="b", **e)) for e in ref["events"]]
            info = dict(type="click_inspected", run="b", hand=ref["hand"], cursor=ref["cursor"])
            lines.append("RPT " + json.dumps(info))
            server.receive.side_effect = lines
            self.assertEqual(observe_click(server, bots, "b", dict(x=7), "click_" + mode), ref)
            bots.request.assert_called_once_with("inventory-click", 30, x=7, right=mode == "right")
            server.receive.side_effect = lines[-1:]
            result = observe_click(server, bots, "b", dict(x=7), "click_" + mode)
            self.assertEqual(result, {**ref, "events": []})
