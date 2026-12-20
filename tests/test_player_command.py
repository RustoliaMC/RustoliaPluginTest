from copy import deepcopy
import json
import unittest
from unittest.mock import Mock

from lab import player_command as cmd
from servers.run import observe_command


class PlayerCommands(unittest.TestCase):
    def test_independent_event_dispatch_and_client_evidence(self):
        for mode in cmd.MODES:
            ref = cmd.expected(mode)
            self.assertEqual(cmd.validate(dict(canvas=ref, rustolia=deepcopy(ref)), mode), "match")
            for field in ("events", "calls", "actor", "observer"):
                defaults = cmd.expected("allow")
                extra = defaults.get(field) or ["green"]
                if field == "calls" and ref[field]:
                    extra = ref[field]
                side = {**ref, field: ref[field] + extra}
                if field == "calls" and mode == "cancel":
                    side[field][0]["after"] = 3
                pair = dict(canvas=ref, rustolia=side)
                self.assertEqual(cmd.validate(pair, mode), "difference")
                self.assertTrue(cmd.report_fields(dict(mode=mode, observations=pair))["rows"])
        self.assertEqual(cmd.expected("cancel")["calls"], [])
        self.assertEqual(cmd.expected("usage")["actor"], ["usage"])
        self.assertEqual(cmd.expected("alias")["calls"][0]["route"], "alias")
        self.assertEqual([e["message"] for e in cmd.expected("replace")["events"]], ["green"] + ["blue"] * 3)

    def test_reject_unexpected_values_and_reference_failures(self):
        ref = cmd.expected("allow")
        for group, field, value in (("calls", "after", True), ("calls", "after", 5), ("calls", "args", "private"),
                                    ("events", "message", "text"), ("events", "extra", 4)):
            side = deepcopy(ref)
            side[group][0][field] = value
            with self.assertRaises(ValueError):
                cmd.validate(dict(canvas=ref, rustolia=side), "allow")
        with self.assertRaises(ValueError):
            cmd.validate(dict(canvas=ref, rustolia={**ref, "observer": ["private"]}), "allow")
        with self.assertRaisesRegex(ValueError, "control"):
            cmd.validate(dict(canvas={**ref, "actor": []}, rustolia=ref), "allow")

    def test_dispatch_position_and_alias_request(self):
        target = dict(x=4, y=201, z=-5, material="stone")
        for mode in cmd.MODES:
            ref = cmd.expected(mode)
            server, bots = Mock(), Mock()
            bots.request.return_value = {k: ref[k] for k in ("actor", "observer")}
            lines = []
            for key, kind in (("events", "command_event"), ("calls", "command_call")):
                for row in ref[key]:
                    item = {k: v for k, v in row.items() if k != "after"}
                    lines.append("RPT " + json.dumps(dict(run="a", type=kind, **item)))
            lines.append("RPT " + json.dumps(dict(run="a", type="inspected", material="stone")))
            server.receive.side_effect = lines
            self.assertEqual(observe_command(server, bots, "a", target, "command_" + mode), ref)
            bots.request.assert_called_once_with("player-command", 30, **target, alias=mode == "alias")
