from copy import deepcopy
import json
import unittest
from unittest.mock import Mock

from lab import game_mode
from servers.run import observe_mode


class GameMode(unittest.TestCase):
    def test_server_and_player_list_are_independent(self):
        for mode in game_mode.MODES:
            ref = game_mode.expected(mode)
            self.assertEqual(game_mode.validate(dict(canvas=ref, rustolia=deepcopy(ref)), mode), "match")
            self.assertEqual(ref["actor"], ref["later"].lower())
            self.assertEqual(ref["flight"], mode in ("same", "cancel"))
            self.assertEqual(len(ref["events"]), {"cancel": 3, "same": 0}.get(mode, 4))
            for field in ("actor", "observer", "bob", "later", "applied", "flight"):
                value = "spectator" if field in ("actor", "observer", "bob") else "SPECTATOR"
                side = {**ref, field: not ref["flight"] if field == "flight" else value}
                pair = dict(canvas=ref, rustolia=side)
                self.assertEqual(game_mode.validate(pair, mode), "difference")
                self.assertIn(field, game_mode.report_fields(dict(mode=mode, observations=pair))["rows"])

    def test_unexpected_events_and_invalid_reference(self):
        ref = game_mode.expected("same")
        changed = game_mode.expected("allow")
        wrong = {**ref, "events": changed["events"]}
        self.assertEqual(game_mode.validate(dict(canvas=ref, rustolia=wrong), "same"), "difference")
        with self.assertRaisesRegex(ValueError, "control"):
            game_mode.validate(dict(canvas=wrong, rustolia=ref), "same")
        delayed = deepcopy(changed)
        delayed["events"][0]["during_call"] = False
        self.assertEqual(game_mode.validate(dict(canvas=changed, rustolia=delayed), "allow"), "difference")
        for k, v in (("cause", "private"), ("priority", "x"), ("owned", 1), ("unexpected", "path")):
            candidate = deepcopy(changed)
            candidate["events"][0][k] = v
            with self.assertRaises(ValueError):
                game_mode.validate(dict(canvas=changed, rustolia=candidate), "allow")

    def test_requires_exactly_one_request_and_the_selected_slot(self):
        for mode in game_mode.MODES:
            ref = game_mode.expected(mode)
            server, bots = Mock(), Mock()
            bots.request.return_value = {k: ref[k] for k in ("actor", "observer", "bob")}
            lines = ["RPT " + json.dumps(dict(type="mode_event", run="a", **e)) for e in ref["events"]]
            request = "RPT " + json.dumps(dict(type="mode_applied", run="a", current=ref["applied"]))
            final = dict(type="mode_inspected", run="a", current=ref["later"], flight=ref["flight"], flying=False)
            for n, slot in ((1, 1), (0, 1), (2, 1), (1, 0)):
                server.receive.side_effect = lines + [request] * n + ["RPT " + json.dumps(dict(**final, slot=slot))]
                if n == 1 and slot == 1:
                    self.assertEqual(observe_mode(server, bots, "a", dict(x=1)), ref)
                    bots.request.assert_called_with("change-mode", 30, x=1)
                else:
                    with self.assertRaises(RuntimeError):
                        observe_mode(server, bots, "a", dict(x=1))
