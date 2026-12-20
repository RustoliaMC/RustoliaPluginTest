from copy import deepcopy
import unittest
from unittest.mock import Mock

from lab import held_slot
from servers.run import observe_inventory


class HeldSlot(unittest.TestCase):
    def test_reference_and_observer_disagreement(self):
        for mode in ("allow", "cancel"):
            control = held_slot.expected(mode)
            pair = {"canvas": control, "rustolia": deepcopy(control)}
            self.assertEqual(held_slot.validate(pair, mode), "match")
            pair["rustolia"]["observer"] = "air"
            self.assertEqual(held_slot.validate(pair, mode), "difference")
            fields = held_slot.report_fields(dict(observations=pair, mode=mode))
            self.assertIn("Bob's view", fields["impact"])
            pair["canvas"]["observer"] = "air"
            with self.assertRaisesRegex(ValueError, "control"):
                held_slot.validate(pair, mode)

    def test_ignored_listener_and_slot_correction(self):
        cancel = held_slot.expected("cancel")
        self.assertEqual([e["priority"] for e in cancel["events"]], ["LOWEST", "NORMAL", "MONITOR"])
        self.assertEqual([e["cancelled"] for e in cancel["events"]], [False, True, True])
        for change in ({"corrections": []}, {"actor_slot": 1}, {"events": []}):
            self.assertEqual(held_slot.validate(dict(canvas=cancel, rustolia={**cancel, **change}), "cancel"),
                             "difference")

    def test_strict_public_fields_and_types(self):
        control = held_slot.expected("allow")
        for change in ({"actor_slot": True}, {"server_slot": 9}, {"corrections": [False]},
                       {"actor": "path/to/private/data"}, {"events": [{"error": "private"}]}, {"extra": 5}):
            with self.assertRaises(ValueError):
                held_slot.validate(dict(canvas=control, rustolia={**control, **change}), "allow")

    def test_inspect_even_if_no_events(self):
        server, bots = Mock(), Mock()
        bots.request.return_value = dict(selected=1, actor="diamond", observer="stick", corrections=[])
        server.receive.side_effect = [
            'INFO RPT {"run":"other","type":"slot_inspected","selected":0,"hand":"stick"}',
            'INFO RPT {"run":"mine","type":"slot_inspected","selected":1,"hand":"diamond"}',
        ]
        result = observe_inventory(server, bots, "mine", swap=False)
        server.send.assert_called_once_with("rpt inspect mine")
        self.assertEqual(result["events"], [])
        self.assertEqual(result["server_slot"], 1)
        self.assertEqual(result["observer"], "stick")
