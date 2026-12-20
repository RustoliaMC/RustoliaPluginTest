from copy import deepcopy
import json
import unittest
from unittest.mock import Mock

from lab import inventory_info as info
from servers.run import INFO_MODES, observe_storage


class InventoryInfoTest(unittest.TestCase):
    def test_pairs(self):
        self.assertEqual(set(INFO_MODES), {"info_" + m for m in info.MODES})
        for mode in info.MODES:
            ref = info.expected(mode)
            self.assertEqual(info.validate(dict(canvas=ref, rustolia=ref), mode), "match")
            side = deepcopy(ref)
            side["readback"]["value"] = "unsupported"
            pair = dict(canvas=ref, rustolia=side)
            self.assertEqual(info.validate(pair, mode), "difference")
            self.assertIn("readback", info.report_fields(dict(observations=pair, mode=mode))["rows"])
            with self.assertRaisesRegex(ValueError, "control"):
                info.validate(dict(canvas=side, rustolia=ref), mode)

    def test_shape_and_position(self):
        contents = info.expected("contents")["result"]["value"]
        self.assertEqual(contents["size"], 43)
        self.assertEqual(contents["contents"]["occupied"]["40"], "diamond x4")
        fwd = info.expected("iterator")["result"]["value"]
        self.assertEqual(fwd, info.expected("reverse")["result"]["value"])
        self.assertEqual(fwd, dict(visited=43, indices=True, occupied=contents["contents"]["occupied"]))
        self.assertEqual(info.expected("offset")["result"]["value"], dict(fwd, visited=42))
        ref = info.expected("edit")
        self.assertEqual(ref["before"]["storage"]["1"], "diamond x3")
        self.assertEqual(ref["result"]["value"]["occupied"]["1"], "stick x5")
        self.assertEqual((ref["actor_hand"], ref["observer"]), ("stick x5", "stick x5"))
        self.assertEqual(info.validate(dict(canvas=ref, rustolia=dict(ref, observer="diamond x3")), "edit"),
                         "difference")

    def test_iterator_mutations(self):
        ref = info.expected("iter_first")
        self.assertEqual(ref["before"], dict(storage={}, off="air"))
        self.assertEqual(ref["actor"], dict(storage={"0": "stick x1"}, off="air"))
        self.assertEqual((ref["observer"], ref["actor_hand"]), ("air", "air"))
        self.assertEqual(ref["readback"]["value"], dict(indices=True, visited=43, occupied={"0": "stick x1"}))
        wrong = dict(ref, before=info.initial())
        with self.assertRaisesRegex(ValueError, "setup"):
            info.validate(dict(canvas=ref, rustolia=wrong), "iter_first")
        for mode in ("iter_add", "iter_remove", "iter_start"):
            ref = info.expected(mode)
            self.assertEqual(ref["before"], ref["actor"])
            self.assertEqual(ref["result"]["action"], "illegal_state" if mode == "iter_start" else "unsupported")
        back = info.expected("iter_back")
        self.assertEqual(back["actor"], info.expected("edit")["actor"])
        self.assertEqual(back["result"]["value"]["visited"], 43)
        side = info.expected("iter_add")
        self.assertEqual(info.validate(dict(canvas=back, rustolia=side), "iter_back"), "difference")

    def test_metadata(self):
        self.assertEqual(info.expected("lower")["result"], dict(action="accepted", value=16))
        self.assertEqual(info.expected("negative")["result"], dict(action="invalid", value=99))
        self.assertEqual(info.expected("zero")["result"], dict(action="accepted", value=0))
        self.assertEqual(info.expected("previous")["result"], dict(action="invalid", value=16))
        previous = info.expected("previous")
        side = dict(previous, result=dict(action="accepted", value=-2), readback=dict(action="read", value=-2))
        self.assertEqual(info.validate(dict(canvas=previous, rustolia=side), "previous"), "difference")
        for invalid in (-2.0, -3, "private"):
            side["result"]["value"] = invalid
            with self.assertRaisesRegex(ValueError, "evidence"):
                info.validate(dict(canvas=previous, rustolia=side), "previous")
        ref = info.expected("owners")
        partial = deepcopy(ref)
        partial["result"]["value"]["live"] = "unsupported"
        self.assertEqual(info.validate(dict(canvas=ref, rustolia=partial), "owners"), "difference")
        for mode, value in (("limit", True), ("location", "private"), ("owners", {"base": "actor"}),
                            ("iterator", dict(visited=43, indices=1, occupied={})),
                            ("contents", dict(size=False, contents="null")), ("viewers", dict(count=True, actor=True))):
            ref = info.expected(mode)
            side = deepcopy(ref)
            side["result"]["value"] = value
            with self.assertRaisesRegex(ValueError, "evidence"):
                info.validate(dict(canvas=ref, rustolia=side), mode)

    def test_full_and_storage_replacements(self):
        for mode in info.REPLACE:
            ref = info.expected(mode)
            self.assertEqual(ref["before"], info.initial())
            self.assertEqual(ref["result"]["action"], "accepted")
            self.assertEqual(ref["result"]["value"], ref["readback"]["value"])
            self.assertEqual(ref["later"], ref["actor"])
            self.assertEqual(ref["actor"]["off"], ref["observer_off"])
            unchanged = info.expected("contents")
            unchanged["result"]["action"] = "unsupported"
            self.assertEqual(info.validate(dict(canvas=ref, rustolia=unchanged), mode), "difference")
            with self.assertRaisesRegex(ValueError, "control"):
                info.validate(dict(canvas=unchanged, rustolia=ref), mode)
        self.assertEqual(info.expected("replace_empty")["actor"], dict(storage={}, off="air"))
        self.assertEqual(info.expected("replace_trim")["actor"], dict(storage={}, off="diamond x4"))
        full = info.expected("replace_full")
        self.assertEqual(info.expected("replace_over"), full)
        self.assertEqual(full["actor"]["storage"], {"1": "stick x5", "35": "diamond x1"})
        self.assertEqual(full["result"]["value"]["contents"]["occupied"]["40"], "stick x7")
        self.assertEqual(info.expected("replace_short")["observer_off"], "air")
        storage = info.expected("replace_storage")
        self.assertEqual(len(storage["actor"]["storage"]), 36)
        self.assertEqual(storage["observer"], "diamond x61")
        self.assertEqual(storage["observer_off"], "diamond x4")

    def test_later_read_after_client(self):
        server, bots = Mock(), Mock()
        ref = info.expected("edit")
        bots.request.return_value = {k: ref[k] for k in ("actor", "actor_hand", "observer", "observer_off")}
        server.receive.side_effect = [
            "RPT " + json.dumps(dict(type="storage_action", run="a", before=ref["before"],
                                     result=ref["result"], after=ref["immediate"])),
            "RPT " + json.dumps(dict(type="storage_inspected", run="a", state=ref["later"],
                                     readback=ref["readback"])),
        ]
        self.assertEqual(observe_storage(server, bots, "a", {}, "info_edit"), ref)
        bots.request.assert_called_once_with("storage", 30, before=info.initial())
        server.send.assert_called_once_with("rpt inspect a")
