from copy import deepcopy
import unittest

from lab import personal
from servers.run import (CURSOR_MODES, INVENTORY_MODES, PERSONAL_MODES, READBACK_MODES, SEEDED_MODES,
                         QUANTITY_MODES, STACK_MODES, VIEW_WRITE_MODES, personal_game_mode)


class PersonalViewTest(unittest.TestCase):
    def test_group_and_inputs(self):
        self.assertEqual(set(PERSONAL_MODES), {"personal_" + m for m in personal.MODES})
        self.assertEqual(len(INVENTORY_MODES), len(set(INVENTORY_MODES)))
        self.assertTrue(set(PERSONAL_MODES) <= set(SEEDED_MODES) <= set(READBACK_MODES) <= set(INVENTORY_MODES))
        for mode in personal.MODES:
            ref = personal.expected(mode)
            self.assertEqual(personal.validate(dict(canvas=ref, rustolia=deepcopy(ref)), mode), "match")
            self.assertEqual(ref["readback"], ref["result"])
            self.assertEqual(ref["actor"], ref["before"])

    def test_mode_is_explicit_for_personal_views(self):
        self.assertEqual(personal.expected("creative")["result"], {"type": "creative"})
        modes = set(PERSONAL_MODES + VIEW_WRITE_MODES + CURSOR_MODES + STACK_MODES + QUANTITY_MODES)
        for mode in INVENTORY_MODES:
            expected = "creative" if mode == "personal_creative" else "survival" if mode in modes else None
            self.assertEqual(personal_game_mode(mode), expected)

    def test_raw_slots(self):
        populated = personal.expected("occupied")["result"]
        empty = personal.expected("empty")["result"]
        self.assertEqual(set(populated) | set(empty), {str(i) for i in range(46)})
        self.assertFalse(set(populated) & set(empty))
        self.assertEqual(populated["37"], "diamond x3")
        self.assertEqual(populated["45"], "diamond x4")
        converted = personal.expected("convert")["result"]
        types = personal.expected("types")["result"]
        for raw, index, kind in [(0, 0, "RESULT"), (4, 4, "CRAFTING"), (5, 39, "ARMOR"), (8, 36, "ARMOR"),
                                 (9, 9, "CONTAINER"), (35, 35, "CONTAINER"), (36, 0, "QUICKBAR"),
                                 (44, 8, "QUICKBAR"), (45, 40, "QUICKBAR")]:
            self.assertEqual((converted[str(raw)], types[str(raw)]), (index, kind))
        self.assertEqual(types["outside"], "OUTSIDE")
        self.assertEqual(personal.expected("inventory")["result"]["outside"], "null")

    def test_personal_titles_and_defaults(self):
        self.assertEqual(personal.expected("defaults")["result"],
                         dict(size=5, creatable=False, menu="null", legacy="Crafting", component="text_crafting"))
        titles = personal.expected("titles")["readback"]
        self.assertEqual(titles["current"], titles["original"])
        self.assertNotEqual(personal.expected("component")["result"]["component"], "other")

    def test_bad_reference_candidate_difference_and_malformed_data(self):
        for mode, key, value, invalid in [
            ("creative", "type", "crafting", "private"),
            ("titles", "current", "other", "private message"), ("titles", "original", "null", 4),
            ("component", "component", "missing", "Crafting"), ("defaults", "size", 0, False),
            ("defaults", "menu", "present", "private"), ("defaults", "creatable", True, 0),
            ("defaults", "component", "key_crafting", "debug"), ("defaults", "legacy", "empty", "other text"),
            ("inventory", "outside", "bottom", "trace"), ("types", "5", "CONTAINER", "private"),
            ("sizes", "count", 46, True), ("convert", "45", 45, "40"), ("menu", "menu", "present", 0),
            ("identity", "player", "other", 1), ("occupied", "37", "unsupported", ["log"]),
            ("empty", "0", "null", "private")
        ]:
            ref = personal.expected(mode)
            other = deepcopy(ref)
            other["readback"][key] = value
            pair = dict(canvas=ref, rustolia=other)
            self.assertEqual(personal.validate(pair, mode), "difference")
            self.assertIn("readback", personal.report_fields(dict(mode=mode, observations=pair))["rows"])
            with self.assertRaises(ValueError):
                personal.validate(dict(canvas=other, rustolia=ref), mode)
            other["readback"][key] = invalid
            with self.assertRaises(ValueError):
                personal.validate(pair, mode)
            del other["readback"][key]
            with self.assertRaises(ValueError):
                personal.validate(pair, mode)
