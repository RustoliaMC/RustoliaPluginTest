from copy import deepcopy
import unittest

from lab import chance
from servers.run import CHANCE_MODES


class ChanceTests(unittest.TestCase):
    def test_groups(self):
        self.assertEqual(set(CHANCE_MODES), {"chance_" + m for m in chance.MODES})
        for mode in chance.MODES:
            with self.subTest(mode=mode):
                ref = chance.expected(mode)
                count = 1 if mode.endswith("legacy") else 8 if mode.endswith("slots") else 6
                self.assertEqual(ref["readback"], [1.0] * count)
                self.assertEqual(ref["result"]["actions"], ["unsupported"] * count if mode.startswith("set") else [])
                self.assertEqual(chance.validate(dict(canvas=ref, rustolia=deepcopy(ref)), mode), "match")
                self.assertEqual(ref["before"], ref["actor"])

    def test_exceptions_values_and_readback(self):
        ref = chance.expected("setslots")
        for field, value in [("before", "missing"), ("after", 0.25), ("actions", "accepted"),
                             ("readback", "unsupported"), ("readback", 0)]:
            other = deepcopy(ref)
            target = other if field == "readback" else other["result"]
            target[field][7] = value
            pair = dict(canvas=ref, rustolia=other)
            self.assertEqual(chance.validate(pair, "setslots"), "difference")
            self.assertTrue(chance.report_fields(dict(mode="setslots", observations=pair))["rows"])
            with self.assertRaises(ValueError):
                chance.validate(dict(canvas=other, rustolia=ref), "setslots")

    def test_invalid_evidence(self):
        ref = chance.expected("legacy")
        for bad in ({"readback": [True]}, {"readback": []}, {"readback": [float("inf")]},
                    {"readback": ["trace"]}, {"result": dict(ref["result"], actions=["unsupported"])},
                    {"before": {}}, {"observer": "private"}):
            with self.assertRaises(ValueError):
                chance.validate(dict(canvas=ref, rustolia={**ref, **bad}), "legacy")
        with self.assertRaises(ValueError):
            chance.validate(dict(canvas=ref), "legacy")
