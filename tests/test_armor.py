from copy import deepcopy
import json
import unittest
from unittest.mock import Mock

from lab import armor
from servers.run import ARMOR_MODES, observe_storage


class ArmorTest(unittest.TestCase):
    def test_controls_and_reports(self):
        self.assertEqual(set(ARMOR_MODES), {"armor_" + mode for mode in armor.MODES})
        for mode in armor.MODES:
            ref = armor.expected(mode)
            self.assertEqual(armor.validate(dict(canvas=ref, rustolia=ref), mode), "match")
            self.assertEqual(ref["result"]["worn"], ref["readback"])
            self.assertEqual(ref["armor"], ref["observer_armor"])
            wrong = deepcopy(ref)
            wrong["observer_armor"][1] = "helmet"
            pair = dict(canvas=ref, rustolia=wrong)
            self.assertEqual(armor.validate(pair, mode), "difference")
            self.assertIn("observer_armor", armor.report_fields(dict(observations=pair, mode=mode))["rows"])
            with self.assertRaisesRegex(ValueError, "control"):
                armor.validate(dict(canvas=wrong, rustolia=ref), mode)
        self.assertEqual(armor.expected("outfit")["result"]["actions"], ["accepted"])
        self.assertEqual(armor.expected("index")["result"]["actions"], ["accepted"] * 4)

    def test_empty_and_partial(self):
        self.assertEqual(armor.expected("wear"), armor.expected("namedfalse"))
        self.assertEqual(armor.expected("quiet"), armor.expected("namedfalse"))
        self.assertEqual(armor.expected("silent"), armor.expected("slotfalse"))
        ref = armor.expected("empty")
        for key in ("indices", "array", "outfit"):
            self.assertEqual(ref["readback"][key], ["null"] * 4)
        for key in ("inventory", "equipment", "slots", "equip_slots"):
            self.assertEqual(ref["readback"][key], ["air"] * 4)
            side = deepcopy(ref)
            side["readback"][key][3] = "null"
            self.assertEqual(armor.validate(dict(canvas=ref, rustolia=side), "empty"), "difference")
        ref = armor.expected("quiet")
        partial = deepcopy(ref)
        partial["result"]["actions"][0] = "unsupported"
        self.assertEqual(armor.validate(dict(canvas=ref, rustolia=partial), "quiet"), "difference")
        for key, wrong in (("array", "missing"), ("indices", ["unsupported"] * 4), ("holder", False),
                           ("outfit", []), ("slots", list(reversed(armor.GEAR)))):
            side = deepcopy(ref)
            side["readback"][key] = wrong
            self.assertEqual(armor.validate(dict(canvas=ref, rustolia=side), "quiet"), "difference")

    def test_reject_invalid_evidence(self):
        ref = armor.expected("slots")
        for section, key, wrong in (("result", "actions", []), ("result", "actions", ["private"] * 4),
                                    ("readback", "indices", ["air"]), ("readback", "holder", 1),
                                    ("readback", "array", ["private"]), ("before", "off", "diamond x4"),
                                    ("readback", "outfit", [None] * 4), ("actor", "extra", False)):
            side = deepcopy(ref)
            side[section][key] = wrong
            with self.assertRaises(ValueError):
                armor.validate(dict(canvas=ref, rustolia=side), "slots")
        for wrong in (["null"] * 4, ["boots"] * 3, ["private"] * 4, 0):
            with self.assertRaises(ValueError):
                armor.validate(dict(canvas=ref, rustolia=dict(ref, armor=wrong)), "slots")

    def test_two_player_observation(self):
        ref = armor.expected("array")
        server, bots = Mock(), Mock()
        bots.request.return_value = ref
        server.receive.side_effect = [
            "RPT " + json.dumps(dict(type="storage_action", run="a", before=ref["before"],
                                     result=ref["result"], after=ref["immediate"])),
            "RPT " + json.dumps(dict(type="storage_inspected", run="a", state=ref["later"], readback=ref["readback"]))
        ]
        self.assertEqual(observe_storage(server, bots, "a", {}, "armor_array"), ref)
        bots.request.assert_called_once_with("storage", 30, before=ref["before"], armor=True)
        server.send.assert_called_once_with("rpt inspect a")
