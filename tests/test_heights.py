from copy import deepcopy
import unittest

from lab import block_break, heights


class ColumnHeights(unittest.TestCase):
    def setUp(self):
        self.ref = dict(block_break.expected("allow"), before=[heights.expected(201)], after=heights.expected(199))
        self.pair = dict(canvas=self.ref, rustolia=deepcopy(self.ref))

    def test_stale_column_is_a_difference_even_if_both_clients_see_air(self):
        self.assertEqual(heights.validate(self.pair, "height"), "match")
        self.pair["rustolia"]["after"]["MOTION_BLOCKING"]["block_loc"] = 201
        self.assertEqual(heights.validate(self.pair, "height"), "difference")
        record = dict(case="block-break.height", mode="height", observations=self.pair)
        self.assertIn("MOTION_BLOCKING / block_loc", heights.report_fields(record)["rows"])
        self.ref["after"] = heights.expected(201)
        with self.assertRaisesRegex(ValueError, "control"):
            heights.validate(self.pair, "height")

    def test_tie_reads_to_lowest_and_validate_every_field(self):
        self.pair["rustolia"]["before"] = []
        with self.assertRaisesRegex(ValueError, "LOWEST"):
            heights.validate(self.pair, "height")
        self.pair["rustolia"]["events"] = []
        self.assertEqual(heights.validate(self.pair, "height"), "difference")
        for value in ({"column": 1}, {"y_xz": True}, {"extra": True}, {"block_loc": 9999}):
            table = heights.expected(199)
            table["default"].update(value)
            with self.assertRaises(ValueError):
                heights.validate_table(table)
