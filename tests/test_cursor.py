from copy import deepcopy
import json
import unittest
from unittest.mock import Mock

from lab import cursor
from servers.run import CURSOR_MODES, SEEDED_MODES, observe_storage


class CursorTest(unittest.TestCase):
    def test_read_and_direct_writes(self):
        self.assertEqual(set(CURSOR_MODES), {"cursor_" + m for m in cursor.MODES})
        self.assertTrue(set(CURSOR_MODES) <= set(SEEDED_MODES))
        for mode in cursor.MODES:
            ref = cursor.expected(mode)
            expected = "stick x5" if mode in ("player", "view") else "air"
            self.assertEqual(ref["result"]["before"], dict(view="air", player="air"))
            self.assertEqual(ref["result"]["after"], dict(view=expected, player=expected))
            self.assertEqual(ref["readback"], ref["result"]["after"])
            self.assertEqual(ref["actor_cursor"], expected)
            self.assertEqual(ref["observer_cursor"], "air")
            self.assertEqual(ref["actor"], ref["before"])
            self.assertEqual(cursor.validate(dict(canvas=ref, rustolia=deepcopy(ref)), mode), "match")

    def test_no_op_exception_leak_and_stale_data(self):
        for path, value, malformed in [
            (("actor_cursor",), "air", "null"),
            (("observer_cursor",), "stick x5", "private"),
            (("readback", "view"), "air", 0),
            (("result", "action"), "unsupported", "read"),
            (("result", "after", "player"), "null", []),
            (("result", "before", "view"), "unsupported", False)
        ]:
            ref = cursor.expected("view")
            other = deepcopy(ref)
            entry = other
            for name in path[:-1]:
                entry = entry[name]
            entry[path[-1]] = value
            pair = dict(canvas=ref, rustolia=other)
            self.assertEqual(cursor.validate(pair, "view"), "difference")
            self.assertIn(path[0], cursor.report_fields(dict(mode="view", observations=pair))["rows"])
            with self.assertRaises(ValueError):
                cursor.validate(dict(canvas=other, rustolia=ref), "view")
            entry[path[-1]] = malformed
            with self.assertRaises(ValueError):
                cursor.validate(pair, "view")
            del entry[path[-1]]
            with self.assertRaises(ValueError):
                cursor.validate(pair, "view")

    def test_client_values_and_later_task_are_required(self):
        ref = cursor.expected("player")
        server, bots = Mock(), Mock()
        bots.request.return_value = {k: ref[k] for k in (
            "actor", "actor_hand", "observer", "observer_off", "actor_cursor", "observer_cursor")}
        server.receive.side_effect = [
            "RPT " + json.dumps(dict(type="storage_action", run="x", before=ref["before"],
                                     after=ref["immediate"], result=ref["result"])),
            "RPT " + json.dumps(dict(type="storage_inspected", run="x", state=ref["later"],
                                     readback=ref["readback"]))
        ]
        self.assertEqual(observe_storage(server, bots, "x", {}, "cursor_player"), ref)
        bots.request.assert_called_once_with("storage", 30, before=ref["before"], cursor=True, gameMode="survival")
        server.send.assert_called_once_with("rpt inspect x")
