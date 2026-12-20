from copy import deepcopy
import json
import unittest
from unittest.mock import Mock

from lab import storage_write as writes
from servers.run import INDEX_WRITE_MODES, observe_storage


def observations(mode, n=None):
    plan = writes.plan(mode)
    if n is None:
        n = len(plan)
    values = {i: item for i, item in plan[:n] if item is not None}
    state = dict(storage=values, off="air")
    main = values.get("1", "air")
    result = dict(completed=n, status="complete" if n == len(plan) else "invalid")
    return dict(before=writes.initial(), result=result, immediate=state, later=deepcopy(state),
                actor=deepcopy(state), actor_hand=main, observer=main, observer_off="air")


class StorageWrite(unittest.TestCase):
    def test_every_sequence(self):
        self.assertEqual(set(INDEX_WRITE_MODES), {"writes_" + m for m in writes.MODES})
        self.assertEqual(writes.plan("single"), [("17", "stick x64")])
        self.assertEqual(writes.plan("reverse"), list(reversed(writes.plan("forward"))))
        self.assertEqual(writes.plan("forward"), writes.plan("split"))
        self.assertEqual(writes.plan("forward"), writes.plan("paced"))
        self.assertEqual(observations("empty")["actor"], writes.initial())
        self.assertEqual(writes.plan("light"), [(str(i), "stick x1") for i in range(36)])
        self.assertEqual(observations("repeat")["actor"]["storage"], {"1": "stick x36"})
        for mode in writes.MODES:
            ref = writes.summarize(observations(mode), mode)
            self.assertEqual(writes.validate(dict(canvas=ref, rustolia=ref), mode), "match")
            side = writes.summarize(observations(mode, 0), mode)
            pair = dict(canvas=ref, rustolia=side)
            self.assertEqual(writes.validate(pair, mode), "difference")
            self.assertIn("progress", writes.report_fields(dict(mode=mode, observations=pair))["rows"])
            with self.assertRaisesRegex(ValueError, "control"):
                writes.validate(dict(canvas=side, rustolia=ref), mode)

    def test_prefix_and_missing_client_update(self):
        short = observations("forward", 16)
        actual = writes.summarize(short, "forward")
        self.assertEqual(actual, dict(writes.expected("forward"), result="invalid", progress="partial"))
        self.assertEqual(actual, writes.summarize(observations("forward", 17), "forward"))
        del short["actor"]["storage"]["12"]
        short["observer"] = "air"
        actual = writes.summarize(short, "forward")
        self.assertFalse(actual["actor_agrees"])
        self.assertFalse(actual["observer_agrees"])
        self.assertTrue(actual["later_agrees"])

    def test_invalid_inputs(self):
        for bad in (0, True, -1, 37):
            raw = observations("forward")
            raw["result"]["completed"] = bad
            with self.assertRaises(ValueError):
                writes.summarize(raw, "forward")
        ref = writes.expected("single")
        for k, v in (("result", "private"), ("actor_agrees", 1), ("progress", "partial"), ("requested", True)):
            with self.assertRaises(ValueError):
                writes.validate(dict(canvas=ref, rustolia=dict(ref, **{k: v})), "single")

    def test_one_player_action(self):
        self.check_action("reverse", {})
        self.check_action("paced", {"paced": True})

    def check_action(self, mode, options):
        raw = observations(mode, 18)
        server, bots = Mock(), Mock()
        bots.request.return_value = raw
        server.receive.side_effect = [
            "RPT " + json.dumps(dict(type="storage_action", run="a", before=raw["before"],
                                     result=raw["result"], after=raw["immediate"])),
            "RPT " + json.dumps(dict(type="storage_inspected", run="a", state=raw["later"])),
        ]
        self.assertEqual(observe_storage(server, bots, "a", {}, "writes_" + mode), writes.summarize(raw, mode))
        bots.request.assert_called_once_with("storage", 30, before=writes.initial(), **options)
