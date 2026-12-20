from copy import deepcopy
import json
import unittest
from unittest.mock import Mock

from lab import player_storage as storage
from servers.run import observe_storage, STORAGE_MODES


class PlayerStorage(unittest.TestCase):
    def test_reference_shapes_and_delayed_client(self):
        self.assertEqual(set(STORAGE_MODES), {"storage_" + k for k in storage.MODES})
        for mode in storage.MODES:
            ref = storage.expected(mode)
            self.assertEqual(storage.validate(dict(canvas=ref, rustolia=ref), mode), "match")
            self.assertEqual(ref["before"], storage.initial(mode))
            side = dict(ref, observer="other")
            pair = dict(canvas=ref, rustolia=side)
            self.assertEqual(storage.validate(pair, mode), "difference")
            self.assertIn("observer", storage.report_fields(dict(mode=mode, observations=pair))["rows"])
            with self.assertRaisesRegex(ValueError, "control"):
                storage.validate(dict(canvas=side, rustolia=ref), mode)

    def test_leftovers_and_storage_boundaries(self):
        merge = storage.expected("merge")
        self.assertEqual(merge["result"], {})
        self.assertEqual(merge["actor"]["storage"]["0"], "diamond x2")
        full = storage.expected("full")
        self.assertEqual(len(full["before"]["storage"]), 36)
        self.assertEqual(full["result"], {"0": "diamond x2", "1": "stick x2"})
        self.assertEqual(full["before"]["storage"]["1"], "diamond x61")
        self.assertEqual(full["actor"]["storage"]["1"], "diamond x64")
        self.assertEqual(full["actor"]["off"], "diamond x4")
        incomplete = deepcopy(full)
        del incomplete["before"]["storage"]["17"]
        with self.assertRaisesRegex(ValueError, "setup"):
            storage.validate(dict(canvas=full, rustolia=incomplete), "full")
        remove, any_slot = (storage.expected(k) for k in ("remove", "any"))
        self.assertEqual(remove["before"], any_slot["before"])
        self.assertEqual(remove["actor"]["storage"], any_slot["actor"]["storage"])
        self.assertEqual(remove["observer_off"], "diamond x4")
        self.assertEqual(any_slot["observer_off"], "diamond x2")
        self.assertEqual(remove["result"], {"0": "diamond x2"})
        self.assertEqual(any_slot["result"], {})
        self.assertIn("5", storage.expected("exact")["actor"]["storage"])
        self.assertNotIn("5", storage.expected("material")["actor"]["storage"])

    def test_clear_on_sparse_inventories(self):
        empty = dict(storage={}, off="air")
        self.assertEqual(storage.initial("blank"), empty)
        self.assertEqual(storage.initial("one"), dict(storage={"1": "stick x1"}, off="air"))
        for mode in ("clear", "one", "blank"):
            ref = storage.expected(mode)
            self.assertEqual(ref["result"], "void")
            self.assertEqual(ref["actor"], empty)
            self.assertEqual(ref["observer"], "air")
            pair = dict(canvas=ref, rustolia=dict(ref, result="unsupported"))
            self.assertEqual(storage.validate(pair, mode), "difference")
            self.assertIn("clear with no arguments", storage.report_fields(dict(observations=pair, mode=mode))["steps"])

    def test_storage_limit_and_invalid_entries(self):
        for mode in ("invalid", "nullfirst", "nullarray", "limit"):
            failure = "bounds" if mode == "limit" else "null_pointer"
            ref = storage.expected(mode)
            self.assertEqual(ref["result"], "invalid")
            after = deepcopy(ref["before"])
            if mode == "invalid":
                after["storage"]["2"] = "stick x4"
            for field in ("immediate", "later", "actor"):
                self.assertEqual(ref[field], after)
            self.assertEqual(storage.validate(dict(canvas=ref, rustolia=dict(ref, result=failure)), mode), "difference")
        second = storage.expected("invalid")
        first = storage.expected("nullfirst")
        with self.assertRaisesRegex(ValueError, "control"):
            storage.validate(dict(canvas=first, rustolia=second), "invalid")
        with self.assertRaisesRegex(ValueError, "control"):
            storage.validate(dict(canvas=second, rustolia=first), "nullfirst")
        ref = storage.expected("contents")
        self.assertEqual(ref["result"]["length"], 36)
        self.assertEqual(ref["result"]["occupied"], ref["before"]["storage"])
        side = deepcopy(ref)
        side["result"]["length"] = True
        with self.assertRaisesRegex(ValueError, "Invalid"):
            storage.validate(dict(canvas=ref, rustolia=side), "contents")
        ref = storage.expected("assign")
        self.assertEqual(ref["actor"]["storage"], {"1": "stick x5", "2": "diamond x1"})
        self.assertEqual(ref["observer_off"], "diamond x4")

    def test_reject_bad_inputs_and_setup_drift(self):
        ref = storage.expected("lookup")
        for field, bad in (("first", True), ("pair", 1), ("short", "private"),
                           ("all", {"1": "private"}), ("exact", {"96": "air"})):
            side = deepcopy(ref)
            side["result"][field] = bad
            with self.assertRaisesRegex(ValueError, "Invalid"):
                storage.validate(dict(canvas=ref, rustolia=side), "lookup")
        for key in ("actor", "immediate", "later"):
            side = deepcopy(ref)
            side[key]["storage"]["1"] = "private"
            with self.assertRaisesRegex(ValueError, "Invalid"):
                storage.validate(dict(canvas=ref, rustolia=side), "lookup")
        with self.assertRaisesRegex(ValueError, "setup"):
            storage.validate(dict(canvas=ref, rustolia=dict(ref, before=storage.initial("merge"))), "lookup")

    def test_server_response(self):
        ref = storage.expected("remove")
        server, bots = Mock(), Mock()
        bots.request.return_value = {k: ref[k] for k in ("actor", "actor_hand", "observer", "observer_off")}
        lines = [dict(type="storage_action", before=ref["before"], result=ref["result"], after=ref["immediate"]),
                 dict(type="storage_inspected", state=ref["later"])]
        server.receive.side_effect = ["RPT " + json.dumps(dict(run="a", **row)) for row in lines]
        self.assertEqual(observe_storage(server, bots, "a", {}, "storage_remove"), ref)
        bots.request.assert_called_once_with("storage", 30, before=ref["before"])
        server.send.assert_called_once_with("rpt inspect a")
