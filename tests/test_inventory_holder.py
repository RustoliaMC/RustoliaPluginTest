from copy import deepcopy
import unittest

from lab import inventory_info as info
from lab import player_storage as storage


class HolderTest(unittest.TestCase):
    def test_identity_and_iteration(self):
        for mode in ("roundtrip", "iterable"):
            ref = info.expected(mode)
            self.assertEqual(info.validate(dict(canvas=ref, rustolia=deepcopy(ref)), mode), "match")
            value = ref["result"]["value"]
            if mode == "roundtrip":
                self.assertEqual(value, dict(player="same", base="same", actor="same"))
                change, bad = dict(base="other"), dict(player="trace")
            else:
                self.assertEqual(value["length"], 43)
                self.assertEqual(value["occupied"]["40"], "diamond x4")
                change, bad = dict(length=41), dict(occupied={"43": "diamond x1"})
            other = deepcopy(ref)
            other["readback"]["value"].update(change)
            self.assertEqual(info.validate(dict(canvas=ref, rustolia=other), mode), "difference")
            with self.assertRaises(ValueError):
                info.validate(dict(canvas=other, rustolia=ref), mode)
            other["readback"]["value"].update(bad)
            with self.assertRaises(ValueError):
                info.validate(dict(canvas=ref, rustolia=other), mode)

    def test_player_equipment_clear(self):
        ref = storage.expected("equipment")
        self.assertEqual(ref["before"]["off"], "diamond x4")
        self.assertEqual(ref["actor"], dict(storage={}, off="air"))
        self.assertEqual(storage.validate(dict(canvas=ref, rustolia=deepcopy(ref)), "equipment"), "match")
        other = deepcopy(ref)
        other["immediate"]["storage"]["5"] = "diamond x2"
        self.assertEqual(storage.validate(dict(canvas=ref, rustolia=other), "equipment"), "difference")
        with self.assertRaises(ValueError):
            storage.validate(dict(canvas=other, rustolia=ref), "equipment")
