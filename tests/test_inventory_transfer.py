from copy import deepcopy
import json
import unittest
from unittest.mock import Mock

from lab import inventory_transfer as moves
from servers.run import observe_transfer


class Transfer(unittest.TestCase):
    def test_cursor_and_event_observations_are_independent(self):
        for mode in moves.MODES:
            ref = moves.expected(mode)
            self.assertEqual(moves.validate(dict(canvas=ref, rustolia=deepcopy(ref)), mode), "match")
            wrong = deepcopy(ref)
            if mode == "transfer":
                wrong["states"][0]["cursor"] = moves.stack(0)
            else:
                wrong["events"].clear()
            pair = dict(canvas=ref, rustolia=wrong)
            self.assertEqual(moves.validate(pair, mode), "difference")
            self.assertTrue(moves.report_fields(dict(mode=mode, observations=pair))["rows"])
            with self.assertRaisesRegex(ValueError, "control"):
                moves.validate(dict(canvas=wrong, rustolia=ref), mode)
            for bad in (dict(step="private", raw=36), dict(step="pickup", raw=True), dict(step="pickup", raw=1000)):
                with self.assertRaises(ValueError):
                    moves.validate(dict(canvas=ref, rustolia={**ref, "events": [bad]}), mode)
            bad = deepcopy(ref)
            bad["states"][1]["next_slot"]["item"] = "private"
            with self.assertRaises(ValueError):
                moves.validate(dict(canvas=ref, rustolia=bad), mode)

    def test_inspection_between_clicks(self):
        for mode in moves.MODES:
            server, bots = Mock(), Mock()
            ref = moves.expected(mode)
            replies, lines = [], []
            for i, state in enumerate(ref["states"]):
                replies.append({k: state[k] for k in ("actor", "observer", "carried", "second") if k in state})
                if mode == "watch":
                    lines.append("RPT " + json.dumps(dict(run="a", type="observed_click", raw=36+i)))
                lines.append("RPT " + json.dumps(dict(type="transfer_inspected", run="a", **state)))
            bots.request.side_effect = replies
            server.receive.side_effect = lines
            self.assertEqual(observe_transfer(server, bots, "a", dict(x=2), "click_" + mode), ref)
            self.assertEqual([c.args[0] for c in bots.request.call_args_list], ["inventory-click", "inventory-deposit"])
            self.assertEqual(server.send.call_count, 2)
