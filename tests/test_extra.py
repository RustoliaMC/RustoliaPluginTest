from copy import deepcopy
import json
import unittest
from unittest.mock import Mock

from lab import extra
from servers.run import EXTRA_MODES, observe_storage


class ExtraTest(unittest.TestCase):
    def test_pairs(self):
        self.assertEqual(set(EXTRA_MODES), {"extra_" + mode for mode in extra.MODES})
        for mode in extra.MODES:
            ref = extra.expected(mode)
            self.assertEqual(extra.validate(dict(canvas=ref, rustolia=ref), mode), "match")
            self.assertEqual(ref["result"]["value"], ref["readback"])
            self.assertEqual(ref["actor_off"], ref["observer_off"])
            self.assertEqual(ref["later"]["off"], ref["observer_off"])
            wrong = deepcopy(ref)
            wrong["readback"]["indexed" if mode in extra.FOCUSED else "equipment"][2] = "missing"
            pair = dict(canvas=ref, rustolia=wrong)
            self.assertEqual(extra.validate(pair, mode), "difference")
            self.assertIn("readback", extra.report_fields(dict(mode=mode, observations=pair))["rows"])
            with self.assertRaisesRegex(ValueError, "control"):
                extra.validate(dict(canvas=wrong, rustolia=ref), mode)

    def test_indexed_confirmation_is_separate_from_slot_getters(self):
        for mode in extra.FOCUSED:
            ref = extra.expected(mode)
            self.assertEqual(ref["result"]["action"], "invalid" if mode == "overlong" else "accepted")
            self.assertEqual(set(ref["readback"]), {"indexed", "extra"})
            if mode == "overlong":
                self.assertEqual(ref["before"], extra.initial("padfull"))
                self.assertEqual(ref["readback"]["extra"], ["diamond x4", "null", "null"])
                self.assertEqual(ref["actor_off"], "diamond x4")
                self.assertEqual(extra.expected("padfull")["actor_off"], "stick x5")
            elif mode.endswith("_off"):
                self.assertEqual(ref["observer_off"], "diamond x2")
            elif mode.startswith("pad") or mode == "emptyfull":
                self.assertEqual(ref["before"]["off"], "diamond x4")
                self.assertEqual(ref["actor_off"], "air" if mode == "emptyfull" else "stick x5")
            else:
                self.assertEqual(ref["readback"]["extra"], extra.expected(mode.split("_")[1])["readback"]["extra"])
            for wrong in ({"indexed": [], "extra": []}, {"indexed": ["null"] * 3},
                          extra.expected("blank")["readback"], {"indexed": ["null"] * 3, "extra": ["trace"]}):
                with self.assertRaises(ValueError):
                    extra.validate(dict(canvas=ref, rustolia=dict(ref, readback=wrong)), mode)
        broad = extra.expected("blank")
        with self.assertRaises(ValueError):
            extra.validate(dict(canvas=broad, rustolia=dict(broad, readback=extra.expected("emptyfull")["readback"])),
                           "blank")

    def test_single_occupied_extra_array_entries(self):
        for mode, index, item in (("array_body", 1, "diamond x2"), ("array_saddle", 2, "stick x3")):
            ref = extra.expected(mode)
            slots = ["null"] * 3
            slots[index] = item
            self.assertEqual(ref["readback"], dict(indexed=slots, extra=slots))
            self.assertEqual(ref["before"], extra.initial("blank"))
            self.assertEqual(ref["immediate"], ref["before"])
            rejected = deepcopy(ref)
            rejected["result"]["action"] = "invalid"
            self.assertEqual(extra.validate(dict(canvas=ref, rustolia=rejected), mode), "difference")

    def test_slot_order_and_rejection(self):
        self.assertEqual(extra.expected("blank")["readback"]["indexed"], ["null"] * 3)
        self.assertEqual(extra.expected("blank")["readback"]["inventory"], ["air"] * 3)
        self.assertEqual(extra.expected("read")["readback"]["extra"], ["diamond x4", "null", "null"])
        self.assertEqual(extra.expected("full")["readback"]["extra"], ["stick x5", "diamond x2", "stick x3"])
        self.assertEqual(extra.expected("body")["readback"]["indexed"], ["null", "diamond x2", "null"])
        self.assertEqual(extra.expected("saddle")["readback"]["equipment"], ["air", "air", "stick x3"])
        self.assertEqual(extra.expected("reset")["actor_off"], "air")
        self.assertEqual(extra.expected("single")["actor_off"], "stick x5")
        for mode in ("lower", "upper", "long"):
            ref = extra.expected(mode)
            self.assertEqual(ref["result"]["action"], "invalid" if mode == "long" else "array_bounds")
            self.assertEqual(ref["immediate"], ref["before"])
            side = deepcopy(ref)
            side["result"]["action"] = "bounds"
            self.assertEqual(extra.validate(dict(canvas=ref, rustolia=side), mode), "difference")

    def test_reject_private_data(self):
        ref = extra.expected("read")
        for key, value in (("extra", ["private"]), ("inventory", []), ("offhand", [True]),
                           ("equipment", ["null", False, "null"]), ("indexed", [1, 2, 3])):
            bad = deepcopy(ref)
            bad["readback"][key] = value
            with self.assertRaisesRegex(ValueError, "readback"):
                extra.validate(dict(canvas=ref, rustolia=bad), "read")
        for bad in (dict(ref, actor_off="null"), dict(ref, observer_off="private"),
                    dict(ref, before=extra.initial("blank"))):
            with self.assertRaisesRegex(ValueError, "setup"):
                extra.validate(dict(canvas=ref, rustolia=bad), "read")

    def test_hidden_indices_are_not_window_indices(self):
        ref = extra.expected("full")
        server, bots = Mock(), Mock()
        bots.request.return_value = dict(actor=dict(storage={"5": "diamond x2", "6": "stick x3"}, off="stick x5"),
                                         actor_hand="air", observer="air", observer_off="stick x5")
        server.receive.side_effect = [
            "RPT " + json.dumps(dict(type="storage_action", run="a", before=ref["before"],
                                     result=ref["result"], after=ref["immediate"])),
            "RPT " + json.dumps(dict(type="storage_inspected", run="a", state=ref["later"], readback=ref["readback"]))
        ]
        self.assertEqual(observe_storage(server, bots, "a", {}, "extra_full"), ref)
        bots.request.assert_called_once_with("storage", 30, before=ref["before"])
        server.send.assert_called_once_with("rpt inspect a")
