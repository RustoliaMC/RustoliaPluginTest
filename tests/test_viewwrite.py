from copy import deepcopy
import unittest

from lab import viewwrite
from servers.run import INVENTORY_MODES, READBACK_MODES, VIEW_WRITE_MODES


class ViewWriteTest(unittest.TestCase):
    def test_slots_and_controls(self):
        self.assertEqual(set(VIEW_WRITE_MODES), {"viewwrite_" + m for m in viewwrite.MODES})
        self.assertTrue(set(VIEW_WRITE_MODES) <= set(INVENTORY_MODES))
        self.assertFalse(set(VIEW_WRITE_MODES) & set(READBACK_MODES))
        for mode in viewwrite.MODES:
            ref = viewwrite.expected(mode)
            pair = dict(canvas=ref, rustolia=deepcopy(ref))
            self.assertEqual(viewwrite.validate(pair, mode), "match")
            self.assertEqual(ref["immediate"], ref["later"])
            self.assertEqual(ref["actor"], ref["later"])
            self.assertEqual(ref["before"]["storage"]["1"], "diamond x3")
            self.assertEqual(ref["before"]["off"], "diamond x4")
        for mode, slot in (("selected", "1"), ("inactive", "8"), ("storage", "9")):
            self.assertEqual(viewwrite.expected(mode)["actor"]["storage"][slot], "stick x5")
        self.assertEqual(viewwrite.expected("selected")["observer"], "stick x5")
        self.assertEqual(viewwrite.expected("inactive")["observer"], "diamond x3")
        self.assertEqual(viewwrite.expected("offhand")["observer_off"], "stick x5")
        self.assertEqual(viewwrite.expected("clear")["actor_hand"], "air")
        self.assertNotIn("1", viewwrite.expected("clear")["actor"]["storage"])
        self.assertNotIn("9", viewwrite.expected("empty")["actor"]["storage"])
        for mode in ("rename", "open", "opendirect"):
            self.assertEqual(viewwrite.expected(mode)["result"], "invalid")
        for mode in ("property", "direct"):
            self.assertIs(viewwrite.expected(mode)["result"], False)

    def test_partial_change_or_exception(self):
        for mode, field, value, invalid in [
            ("selected", "result", "unsupported", False),
            ("clear", "observer", "diamond x3", "logs"),
            ("offhand", "observer_off", "air", "null"),
            ("open", "result", "accepted", True),
            ("property", "result", True, 0),
            ("direct", "result", "missing", "accepted")
        ]:
            ref = viewwrite.expected(mode)
            other = deepcopy(ref)
            other[field] = value
            pair = dict(canvas=ref, rustolia=other)
            self.assertEqual(viewwrite.validate(pair, mode), "difference")
            self.assertIn(field, viewwrite.report_fields(dict(mode=mode, observations=pair))["rows"])
            with self.assertRaises(ValueError):
                viewwrite.validate(dict(canvas=other, rustolia=ref), mode)
            other[field] = invalid
            with self.assertRaises(ValueError):
                viewwrite.validate(pair, mode)

    def test_no_invalid_or_incomplete_storage(self):
        ref = viewwrite.expected("empty")
        for field in ("before", "immediate", "later", "actor"):
            other = deepcopy(ref)
            other[field]["storage"]["36"] = "stick x5"
            with self.assertRaises(ValueError):
                viewwrite.validate(dict(canvas=ref, rustolia=other), "empty")
            del other[field]
            with self.assertRaises(ValueError):
                viewwrite.validate(dict(canvas=ref, rustolia=other), "empty")
