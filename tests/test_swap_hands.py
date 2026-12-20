from copy import deepcopy
import unittest
from unittest.mock import Mock

from lab import swap_hands
from servers.run import observe_inventory


class SwapHands(unittest.TestCase):
    def test_cancelled_proposal_and_effect_are_different(self):
        side = swap_hands.expected("cancel")
        self.assertEqual(side["server"], ["stick", "diamond"])
        self.assertEqual([event["priority"] for event in side["events"]], ["LOWEST", "NORMAL", "MONITOR"])
        self.assertEqual(side["events"][-1]["main"], "diamond")
        self.assertTrue(side["events"][-1]["cancelled"])

    def test_replacement_preserves_first_proposal(self):
        side = swap_hands.expected("replace")
        self.assertEqual(side["actor"], ["emerald", "air"])
        self.assertEqual([e["off"] for e in side["events"]], ["stick", "air", "air", "air"])

    def test_reference_required_and_each_replica_matters(self):
        for mode in ("allow", "cancel", "replace"):
            control = swap_hands.expected(mode)
            pair = dict(canvas=control, rustolia=deepcopy(control))
            self.assertEqual(swap_hands.validate(pair, mode), "match")
            for key in ("actor", "observer", "server"):
                pair["rustolia"] = {**control, key: ["air", "air"]}
                self.assertEqual(swap_hands.validate(pair, mode), "difference")
                self.assertIn("air / air", swap_hands.report_fields(dict(observations=pair, mode=mode))["rows"])
            pair["rustolia"] = {**control, "events": []}
            self.assertEqual(swap_hands.validate(pair, mode), "difference")
            pair["canvas"]["events"] = []
            with self.assertRaisesRegex(ValueError, "control"):
                swap_hands.validate(pair, mode)

    def test_malformed_evidence_fails_closed(self):
        control = swap_hands.expected("allow")
        for changes in ({"extra": True}, {"actor": ["stick"]}, {"observer": ["air", "/path"]},
                        {"events": [{**control["events"][0], "cancelled": 1}]}):
            with self.assertRaises(ValueError):
                swap_hands.validate(dict(canvas=control, rustolia={**control, **changes}), "allow")

    def test_swap_does_not_consume_slot_observations(self):
        server, bots = Mock(), Mock()
        bots.request.return_value = dict(actor=["emerald", "air"], observer=["diamond", "stick"])
        server.receive.side_effect = [
            'RPT {"run":"test","type":"slot_inspected","hand":"stick"}',
            'RPT {"run":"test","type":"swap_inspected","main":"emerald","off":"air"}',
        ]
        result = observe_inventory(server, bots, "test", swap=True)
        self.assertEqual(result["server"], ["emerald", "air"])
        self.assertEqual(result["observer"], ["diamond", "stick"])
        self.assertEqual(result["events"], [])
