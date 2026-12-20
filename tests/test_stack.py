from copy import deepcopy
import unittest

from lab import stack
from servers.run import INVENTORY_MODES, READBACK_MODES, STACK_MODES, personal_game_mode


class StackCreationTest(unittest.TestCase):
    def test_creation_cases_keep_storage_unchanged(self):
        self.assertEqual(set(STACK_MODES), {"stack_" + m for m in stack.MODES})
        self.assertTrue(set(STACK_MODES) <= set(INVENTORY_MODES))
        self.assertFalse(set(STACK_MODES) & set(READBACK_MODES))
        for mode in stack.MODES:
            with self.subTest(mode=mode):
                self.assertEqual(personal_game_mode("stack_" + mode), "survival")
                ref = stack.expected(mode)
                self.assertEqual(stack.validate(dict(canvas=ref, rustolia=deepcopy(ref)), mode), "match")
                for name in ("immediate", "later", "actor"):
                    self.assertEqual(ref[name], ref["before"])

    def test_limits_and_invalid_inputs(self):
        for mode, item, count, limit in [
            ("single", "diamond", 1, 64), ("amount", "diamond", 5, 64), ("over", "diamond", 65, 64),
            ("sword", "diamond_sword", 1, 1), ("snowball", "snowball", 16, 16),
            ("empty", "air", 0, 64), ("air", "air", 0, 64)
        ]:
            self.assertEqual(stack.expected(mode)["result"],
                             dict(type=item, amount=count, limit=limit, empty=count == 0))
        for mode in ("negative", "zero", "noitems", "water", "copyofnull", "nullmaterial"):
            self.assertEqual(stack.expected(mode)["result"], "invalid")
            other = stack.expected(mode)
            other["result"] = stack.describe("air", 0)
            pair = dict(canvas=stack.expected(mode), rustolia=other)
            self.assertEqual(stack.validate(pair, mode), "difference")
            self.assertIn(stack.STEPS[mode], stack.report_fields(dict(mode=mode, observations=pair))["steps"])

    def test_distinguish_invalid_reference_and_candidate(self):
        mode = "count"
        ref = stack.expected(mode)
        for key, change, malformed in [
            ("type", "air", "unknown_block"), ("amount", 0, True), ("limit", "missing", 5000),
            ("empty", True, 0), ("empty", "unsupported", "false")
        ]:
            other = deepcopy(ref)
            pair = dict(canvas=ref, rustolia=other)
            other["result"][key] = change
            self.assertEqual(stack.validate(pair, mode), "difference")
            self.assertIn("result", stack.report_fields(dict(mode=mode, observations=pair))["rows"])
            with self.assertRaises(ValueError):
                stack.validate(dict(canvas=other, rustolia=ref), mode)
            other["result"][key] = malformed
            with self.assertRaises(ValueError):
                stack.validate(pair, mode)
            del other["result"][key]
            with self.assertRaises(ValueError):
                stack.validate(pair, mode)

    def test_reject_incomplete_or_unbounded_inputs(self):
        ref = stack.expected("single")
        for field, bad in [
            ("result", None), ("result", ["message"]), ("result", "stack trace"),
            ("result", {**ref["result"], "extra": "raw"}), ("actor", {}),
            ("before", dict(storage={}, off="air")), ("observer", "null"), ("observer_off", 0)
        ]:
            with self.assertRaises(ValueError):
                stack.validate(dict(canvas=ref, rustolia={**ref, field: bad}), "single")
        with self.assertRaises(ValueError):
            stack.validate(dict(canvas=ref), "single")
        with self.assertRaises(ValueError):
            stack.expected("unknown")
