from copy import deepcopy
import unittest
from unittest.mock import Mock

from lab import item_data, swap_hands
from servers.run import observe_inventory


class ItemData(unittest.TestCase):
    def setUp(self):
        self.ref = dict(swap_hands.expected("allow"), checks=dict.fromkeys(item_data.CHECKS, True))
        self.pair = dict(canvas=self.ref, rustolia=deepcopy(self.ref))

    def test_no_unchecked_assertions_or_ignored_amounts(self):
        self.assertEqual(item_data.validate(self.pair, "data"), "match")
        for key in item_data.CHECKS:
            self.pair["rustolia"] = deepcopy(self.ref)
            self.pair["rustolia"]["checks"][key] = False
            self.assertEqual(item_data.validate(self.pair, "data"), "difference")
            self.assertIn(key, item_data.report_fields(dict(observations=self.pair))["rows"])

    def test_missing_event_and_its_check(self):
        side = self.pair["rustolia"]
        side["events"] = []
        with self.assertRaises(ValueError):
            item_data.validate(self.pair, "data")
        del side["checks"]["event_item"]
        self.assertEqual(item_data.validate(self.pair, "data"), "difference")

    def test_invalid_or_failed_reference_is_inconclusive(self):
        for change in ({"checks": {}}, {"events": [None]},
                       {"checks": {**self.ref["checks"], "extra": True}},
                       {"checks": {**self.ref["checks"], "typed": 1}}):
            with self.assertRaises(ValueError):
                item_data.validate({**self.pair, "rustolia": {**self.ref, **change}}, "data")
        self.ref["checks"]["merge"] = False
        with self.assertRaisesRegex(ValueError, "control"):
            item_data.validate(self.pair, "data")

    def test_collector_keeps_independent_observations(self):
        server, bots = Mock(), Mock()
        bots.request.return_value = dict(actor=["diamond", "stick"], observer=["diamond", "stick"],
                                         actor_amounts=True, observer_amounts=False)
        server.receive.return_value = ('RPT {"type":"swap_inspected","run":"a","main":"diamond",'
                                       '"off":"stick","checks":{"typed":true}}')
        result = observe_inventory(server, bots, "a", swap=True, tagged=True)
        bots.request.assert_called_once_with("swap-tagged", 30)
        self.assertEqual(result["checks"], dict(typed=True, actor_amounts=True, observer_amounts=False))
