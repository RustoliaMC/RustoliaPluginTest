from copy import deepcopy
import json
import unittest
from unittest.mock import Mock

from lab import sprint
from servers.run import observe_sprint


class Sprint(unittest.TestCase):
    def test_press_release_cancellation_and_restore(self):
        for mode in sprint.MODES:
            ref = sprint.expected(mode)
            self.assertEqual(sprint.validate(dict(canvas=ref, rustolia=deepcopy(ref)), mode), "match")
            self.assertEqual(len(ref["events"]), dict(allow=5, cancel=4, restore=4, stop=10, veto=9)[mode])
            self.assertEqual(ref["states"][-1]["server"], mode not in ("cancel", "stop"))
            self.assertEqual(ref["states"][-1]["actor_input"], mode not in ("stop", "veto"))
            for key in ("server", "observer"):
                side = deepcopy(ref)
                side["states"][-1][key] = not side["states"][-1][key]
                pair = dict(canvas=ref, rustolia=side)
                self.assertEqual(sprint.validate(pair, mode), "difference")
                self.assertIn(key, sprint.report_fields(dict(observations=pair, mode=mode))["rows"])

    def test_invalid_and_missing(self):
        ref = sprint.expected("allow")
        missed = dict(ref, events=[])
        self.assertEqual(sprint.validate(dict(canvas=ref, rustolia=missed), "allow"), "difference")
        with self.assertRaisesRegex(ValueError, "control"):
            sprint.validate(dict(canvas=missed, rustolia=ref), "allow")
        for key, k, v in (("states", "actor_input", False), ("states", "observer", 1),
                          ("events", "priority", "private"), ("events", "cancelled", 0)):
            side = deepcopy(ref)
            side[key][0][k] = v
            with self.assertRaises(ValueError):
                sprint.validate(dict(canvas=ref, rustolia=side), "allow")

    def test_observe_initial_and_final_sprint_separately(self):
        for mode in sprint.MODES:
            server, bots = Mock(), Mock()
            ref = sprint.expected(mode)
            responses, lines = [], []
            for state in ref["states"]:
                responses.append({k: state[k] for k in ("actor_input", "observer")})
                for event in ref["events"]:
                    if event["start"] == state["actor_input"]:
                        row = {k: v for k, v in event.items() if k != "start"}
                        lines.append("RPT " + json.dumps(dict(type="sprint_event", run="a", **row)))
                lines.append("RPT " + json.dumps(dict(type="sprint_inspected", run="a", sprinting=state["server"])))
            server.receive.side_effect = lines
            bots.request.side_effect = responses
            self.assertEqual(observe_sprint(server, bots, "a", {}, "sprint_" + mode), ref)
            self.assertEqual(server.send.call_count, len(responses))
