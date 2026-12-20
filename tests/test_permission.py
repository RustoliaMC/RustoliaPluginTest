from copy import deepcopy
import json
import unittest
from unittest.mock import Mock

from lab import permission
from servers.run import observe_permission, PERMISSION_MODES


class TemporaryPermission(unittest.TestCase):
    def test_grants_and_removals(self):
        self.assertEqual(set(PERMISSION_MODES), {"perm_" + m for m in permission.MODES})
        for mode in permission.MODES:
            ref = permission.expected(mode)
            self.assertEqual(permission.validate(dict(canvas=ref, rustolia=ref), mode), "match")
            initial, removed = [step["immediate"] for step in ref["steps"][:2]]
            self.assertTrue(initial["set"])
            self.assertEqual(initial["string"], mode not in ("deny", "stacked"))
            self.assertEqual(removed["string"], mode == "stacked")
            self.assertEqual(removed["attachment"], "prior" if mode == "stacked" else "none")
            self.assertEqual(len(ref["events"]), 0 if mode in ("string", "object") else 1)
            self.assertEqual(len(ref["steps"]), 3 if mode == "duplicate" else 2)
        self.assertEqual(permission.expected("duplicate")["steps"][-1]["result"], "false")
        with self.assertRaises(ValueError):
            permission.expected("other")

    def test_observable_differences_and_reference(self):
        ref = permission.expected("grant")
        for field in ("actor", "observer", "isolated", "effective", "events"):
            actual = deepcopy(ref)
            if field == "events":
                actual[field].clear()
            elif field in ("actor", "observer"):
                actual["steps"][0][field].append("yes")
            else:
                actual["steps"][0]["later"][field] = False
            pair = dict(canvas=ref, rustolia=actual)
            self.assertEqual(permission.validate(pair, "grant"), "difference")
            self.assertTrue(permission.report_fields(dict(mode="grant", observations=pair))["rows"])
            with self.assertRaisesRegex(ValueError, "control"):
                permission.validate(dict(canvas=actual, rustolia=ref), "grant")

    def test_invalid_shape_types_and_client_data(self):
        ref = permission.expected("grant")
        for bad in ("callback", "message", "count", "extra", "missing", "flag"):
            actual = deepcopy(ref)
            if bad == "callback":
                actual["events"][0]["same"] = 1
            if bad == "message":
                actual["steps"][0]["actor"] = ["private"]
            if bad == "count":
                actual["steps"][0]["immediate"]["count"] = True
            if bad == "extra":
                actual["steps"][0]["log"] = "private"
            if bad == "missing":
                actual["steps"].pop()
            if bad == "flag":
                actual["steps"][1]["later"]["effective"] = 0
            with self.assertRaises(ValueError):
                permission.validate(dict(canvas=ref, rustolia=actual), "grant")

    def test_directed_messages_second_player_and_callback(self):
        ref = permission.expected("duplicate")
        server, bots = Mock(), Mock()
        lines, views = [], []
        for i, state in enumerate(ref["steps"], 1):
            if i == 2:
                lines.append(dict(type="perm_event", **ref["events"][0]))
            lines.append(dict(type="perm_action", step=i, state=state["immediate"], result=state["result"]))
            lines.append(dict(type="perm_inspected", step=i, state=state["later"]))
            views.append(dict(actor=state["actor"], observer=state["observer"]))
        server.receive.side_effect = ["RPT " + json.dumps(dict(run="trial", **line)) for line in lines]
        bots.request.side_effect = views
        self.assertEqual(observe_permission(server, bots, "trial", {}, "perm_duplicate"), ref)
        self.assertEqual(server.send.call_count, 3)
        self.assertEqual([call.kwargs["step"] for call in bots.request.call_args_list], [1, 2, 3])
