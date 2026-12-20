from copy import deepcopy
import unittest

from lab import quantity, stack
from servers.run import INVENTORY_MODES, QUANTITY_MODES, READBACK_MODES, personal_game_mode


class StackQuantityTest(unittest.TestCase):
    def test_copy_and_mutation_controls(self):
        self.assertEqual(set(QUANTITY_MODES), {"quantity_" + m for m in quantity.MODES})
        self.assertTrue(set(QUANTITY_MODES) <= set(INVENTORY_MODES))
        self.assertFalse(set(QUANTITY_MODES) & set(READBACK_MODES))
        for mode in quantity.MODES:
            with self.subTest(mode=mode):
                self.assertEqual(personal_game_mode("quantity_" + mode), "survival")
                ref = quantity.expected(mode)
                self.assertEqual(quantity.validate(dict(canvas=ref, rustolia=deepcopy(ref)), mode), "match")
                result = ref["result"]
                op = result["operation"]
                self.assertIs(op["same"], mode not in quantity.COPIES)
                self.assertEqual(result["after"], result["before"] if mode in quantity.COPIES else op["value"])
                self.assertEqual(op["source"], result["after"])
                if mode in quantity.EDIT:
                    self.assertEqual(op["edited"]["amount"], 7)
                else:
                    self.assertEqual(op["edited"], "skipped")

    def test_bounds(self):
        for mode, item, count in [
            ("last", "air", 0), ("under", "air", 0), ("limit", "diamond", 64), ("more", "diamond", 65),
            ("sword", "diamond_sword", 1), ("full", "snowball", 16), ("type", "stick", 5), ("three", "diamond", 3)
        ]:
            self.assertEqual(quantity.expected(mode)["result"]["operation"]["value"], stack.describe(item, count))

    def test_independence_and_malformed_results(self):
        for key, value in [("same", True), ("value", "null"), ("source", stack.describe("diamond", 1)),
                           ("edited", "unsupported"), ("after", stack.describe("diamond", 7))]:
            ref = quantity.expected("clone")
            other = deepcopy(ref)
            target = other["result"] if key == "after" else other["result"]["operation"]
            target[key] = value
            pair = dict(canvas=ref, rustolia=other)
            self.assertEqual(quantity.validate(pair, "clone"), "difference")
            with self.assertRaises(ValueError):
                quantity.validate(dict(canvas=other, rustolia=ref), "clone")
            target[key] = 1 if key == "same" else "exception text"
            with self.assertRaises(ValueError):
                quantity.validate(pair, "clone")
            del target[key]
            with self.assertRaises(ValueError):
                quantity.validate(pair, "clone")

    def test_invalid_setup_and_exceptions(self):
        ref = quantity.expected("add")
        other = deepcopy(ref)
        pair = dict(canvas=ref, rustolia=other)
        other["result"]["operation"] = "unsupported"
        self.assertEqual(quantity.validate(pair, "add"), "difference")
        report = quantity.report_fields(dict(mode="add", observations=pair))
        self.assertIn("source.add()", report["steps"])
        self.assertIn("unsupported", report["rows"])
        for setup in (stack.describe("stick", 5), stack.describe("diamond", 4),
                      {**stack.describe("diamond", 5), "empty": 0}):
            other["result"]["before"] = setup
            with self.assertRaises(ValueError):
                quantity.validate(pair, "add")
