from copy import deepcopy
import json
import unittest
from unittest.mock import Mock

from lab import potion
from servers.run import observe_potion


class Potion(unittest.TestCase):
    def test_add_change_remove_and_cancel(self):
        for mode in potion.MODES:
            ref = potion.expected(mode)
            self.assertEqual(potion.validate(dict(canvas=ref, rustolia=deepcopy(ref)), mode), "match")
            end = ref["steps"][-1]
            self.assertEqual(end["later"]["has"], mode not in ("cancel", "remove"))
            if mode in ("weaker", "prevent", "force", "stronger"):
                self.assertEqual(end["later"]["effect"]["amplifier"], int(mode in ("weaker", "stronger")))
                self.assertEqual(ref["events"][-1]["override"], mode in ("force", "stronger"))
            for k, v in (("observer_clear", False), ("actor_flag", not end["actor_flag"]),
                         ("result", "unsupported"), ("later", dict(end["later"], count=13))):
                side = deepcopy(ref)
                side["steps"][-1][k] = v
                pair = dict(canvas=ref, rustolia=side)
                self.assertEqual(potion.validate(pair, mode), "difference")
                self.assertIn(k, potion.report_fields(dict(mode=mode, observations=pair))["rows"])

    def test_flag_is_distinct_from_the_immediate_effect_collection(self):
        ref = potion.expected("remove")
        for step, present in zip(ref["steps"], (True, False)):
            self.assertEqual(step["immediate"]["has"], present)
            self.assertEqual(step["immediate"]["invisible"], not present)
            self.assertEqual(step["later"]["invisible"], present)
        early = deepcopy(ref)
        for step in early["steps"]:
            step["immediate"]["invisible"] = step["later"]["invisible"]
        pair = dict(canvas=ref, rustolia=early)
        self.assertEqual(potion.validate(pair, "remove"), "difference")
        with self.assertRaisesRegex(ValueError, "control"):
            potion.validate(dict(canvas=early, rustolia=ref), "remove")

    def test_invalid_stream(self):
        ref = potion.expected("add")
        missing = dict(ref, events=[])
        self.assertEqual(potion.validate(dict(canvas=ref, rustolia=missing), "add"), "difference")
        with self.assertRaisesRegex(ValueError, "control"):
            potion.validate(dict(canvas=missing, rustolia=ref), "add")
        for key, k, v in (("events", "step", True), ("events", "override", 0), ("events", "new", {"raw": 1}),
                          ("steps", "result", "unsafe"), ("steps", "actor", {"duration": 0, "amplifier": False})):
            side = deepcopy(ref)
            side[key][0][k] = v
            with self.assertRaises(ValueError):
                potion.validate(dict(canvas=ref, rustolia=side), "add")

    def test_collect_multiple_steps(self):
        for mode in potion.MODES:
            server, bots = Mock(), Mock()
            ref = potion.expected(mode)
            responses, lines = [], []
            for n, step in enumerate(ref["steps"], 1):
                responses.append({k: step[k] for k in ("actor", "observer", "actor_flag", "observer_flag", "observer_clear")})
                for event in ref["events"]:
                    if event["step"] == n:
                        lines.append("RPT " + json.dumps(dict(type="potion_event", run="a", **event)))
                lines.append("RPT " + json.dumps(dict(type="potion_action", run="a", step=n,
                                                      result=step["result"], state=step["immediate"])))
                lines.append("RPT " + json.dumps(dict(type="potion_inspected", run="a", step=n,
                                                      state=step["later"])))
            server.receive.side_effect = lines
            bots.request.side_effect = responses
            self.assertEqual(observe_potion(server, bots, "a", {}, "potion_" + mode), ref)
            self.assertEqual(server.send.call_count, len(responses))
            server.receive.side_effect = lines[-1:]
            bots.request.side_effect = responses
            with self.assertRaises(RuntimeError):
                observe_potion(server, bots, "a", {}, "potion_" + mode)
