from copy import deepcopy
import json
import unittest
from unittest.mock import Mock

from lab import empty_hand
from servers.run import observe_empty_hands


class EmptyHands(unittest.TestCase):
    def test_distinguishes_storage_and_hand_accessors(self):
        ref = empty_hand.expected()
        self.assertEqual(ref["event"]["storage"], "null")
        self.assertEqual(empty_hand.validate(dict(canvas=ref, rustolia=ref), "hands"), "match")
        for phase in ("event", "later"):
            for name in empty_hand.HANDS:
                actual = deepcopy(ref)
                actual[phase][name] = "null"
                pair = dict(canvas=ref, rustolia=actual)
                self.assertEqual(empty_hand.validate(pair, "hands"), "difference")
                self.assertIn(f"{phase} / {name}", empty_hand.report_fields(dict(observations=pair))["rows"])
                with self.assertRaisesRegex(ValueError, "control"):
                    empty_hand.validate(dict(canvas=actual, rustolia=ref), "hands")

    def test_private_data_and_incomplete_reads(self):
        ref = empty_hand.expected()
        for key, bad in (("same", 1), ("main", None), ("storage", "private")):
            side = deepcopy(ref)
            side["event"][key] = bad
            with self.assertRaises(ValueError):
                empty_hand.validate(dict(canvas=ref, rustolia=side), "hands")
        for key in ref:
            side = ref.copy()
            del side[key]
            with self.assertRaises(ValueError):
                empty_hand.validate(dict(canvas=ref, rustolia=side), "hands")

    def test_one_selection_followed_by_inspection(self):
        server, bots = Mock(), Mock()
        ref = empty_hand.expected()
        bots.request.return_value = dict(actor="air", observer="private")
        lines = ["RPT " + json.dumps(dict(type="empty_hands", run="a", phase=p, **ref[p]))
                 for p in ("event", "later")]
        server.receive.side_effect = lines
        self.assertEqual(observe_empty_hands(server, bots, "a", {}), dict(ref, observer="other"))
        bots.request.assert_called_once_with("alternate-slot", 30, first=True, slot=1, empty=True)
        server.send.assert_called_once_with("rpt inspect a")
        server.receive.side_effect = reversed(lines)
        with self.assertRaisesRegex(RuntimeError, "Unexpected"):
            observe_empty_hands(server, bots, "a", {})
