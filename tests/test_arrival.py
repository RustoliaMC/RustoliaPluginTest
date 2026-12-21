import json
import unittest
from copy import deepcopy
from unittest.mock import Mock

from lab import arrival
from servers.run import observe_command


class ArrivalTests(unittest.TestCase):
    def test_complete_delivery_and_missing_middle_command(self):
        for mode in arrival.MODES:
            ref = arrival.expected(mode)
            self.assertEqual(arrival.validate(dict(canvas=ref, rustolia=deepcopy(ref)), mode), "match")
            dropped = deepcopy(ref)
            del dropped["events"][4:8]
            del dropped["calls"][1]
            dropped["calls"][-1]["after"] = 8
            dropped["actor"].remove("green")
            pair = dict(canvas=ref, rustolia=dropped)
            self.assertEqual(arrival.validate(pair, mode), "difference")
            fields = arrival.report_fields(dict(mode=mode, observations=pair))
            for key in ("events", "calls", "actor"):
                self.assertIn("| " + key + " |", fields["rows"])
            with self.assertRaisesRegex(ValueError, "Canvas"):
                arrival.validate(dict(canvas=dropped, rustolia=ref), mode)

    def test_controls_and_private_values(self):
        ref = arrival.expected("pending")
        for key, value in (("order", arrival.expected("allow")["order"]), ("order", ["move", "green", "blue"]),
                           ("actor", ["green", "blue"]), ("actor", ["move", "green"]),
                           ("calls", ref["calls"][:-1]), ("events", ref["events"][1:]),
                           ("observer", ["private"]), ("unknown", True)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                arrival.validate(dict(canvas=ref, rustolia={**ref, key: value}), "pending")
        for field, index, key, value in (("events", 5, "message", "private"), ("calls", 1, "args", "private"),
                                         ("calls", 1, "after", True), ("events", 3, "extra", False)):
            bad = deepcopy(ref)
            bad[field][index][key] = value
            with self.assertRaises(ValueError):
                arrival.validate(dict(canvas=ref, rustolia=bad), "pending")
        for key, change in (("actor", ["move", "blue"]), ("observer", ["green"])):
            self.assertEqual(arrival.validate(dict(canvas=ref, rustolia={**ref, key: change}), "pending"), "difference")

    def test_runner_records_delivery_order_and_requires_completion(self):
        for mode in arrival.MODES:
            ref = arrival.expected(mode)
            lines = []
            for i, call in enumerate(ref["calls"]):
                for event in ref["events"][4 * i:4 * i + 4]:
                    lines.append(dict(type="command_event", **event))
                lines.append(dict(type="command_call", **{k: v for k, v in call.items() if k != "after"}))
            for count in (0, 1, 2):
                bots, server = Mock(), Mock()
                bots.request.return_value = {k: ref[k] for k in ("order", "actor", "observer")}
                markers = lines + [dict(type="arrival_done")] * count + [dict(type="inspected", material="stone")]
                server.receive.side_effect = ["RPT " + json.dumps(dict(run="a", **r)) for r in markers]
                args = (server, bots, "a", dict(material="stone"), "arrival_" + mode)
                if count == 1:
                    self.assertEqual(observe_command(*args), ref)
                    bots.request.assert_called_once_with("arrival", 40, material="stone", pending=mode == "pending")
                else:
                    with self.assertRaisesRegex(RuntimeError, "successful teleport"):
                        observe_command(*args)
