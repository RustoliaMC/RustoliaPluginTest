from copy import deepcopy
import json
import unittest
from unittest.mock import Mock

from lab import scheduled_slot as timing
from servers.run import observe_scheduled_slot


def samples():
    rows = []
    for n in range(1, timing.SAMPLES + 1):
        previous, slot = 1 - n % 2, n % 2
        before, item = timing.ITEMS[previous], timing.ITEMS[slot]
        rows.append((dict(number=n, before=previous, before_hand=before, first=slot, first_hand=item,
                          second=slot, second_hand=item, owned=True), dict(actor=item, observer=item)))
    return rows


class ScheduledSlot(unittest.TestCase):
    def test_observations(self):
        rows = samples()
        ref = timing.summarize(rows)
        self.assertEqual(ref, timing.expected())
        self.assertEqual(timing.validate(dict(canvas=ref, rustolia=ref), "scheduled"), "match")
        for name in ("first", "second"):
            delayed = deepcopy(rows)
            delayed[1][0][name] = 1
            delayed[1][0][name + "_hand"] = "diamond"
            side = timing.summarize(delayed)
            self.assertEqual(side[name + "_slot"], "mixed")
            self.assertEqual(side[name + "_hand"], "mixed")
            pair = dict(canvas=ref, rustolia=side)
            self.assertEqual(timing.validate(pair, "scheduled"), "difference")
            self.assertIn(name + "_slot", timing.report_fields(dict(observations=pair))["rows"])
            with self.assertRaisesRegex(ValueError, "control"):
                timing.validate(dict(canvas=side, rustolia=ref), "scheduled")

    def test_incomplete_unowned_or_malformed(self):
        for key, value in (("number", 2), ("owned", 1), ("first", True)):
            rows = samples()
            rows[0][0][key] = value
            with self.assertRaises(ValueError):
                timing.summarize(rows)
        with self.assertRaises(ValueError):
            timing.summarize(samples()[1:])
        ref = timing.expected()
        for key, value in (("first_hand", "private"), ("selections", 1)):
            with self.assertRaises(ValueError):
                timing.validate(dict(canvas=ref, rustolia={**ref, key: value}), "scheduled")

    def test_both_clients_and_scheduler(self):
        server, bots = Mock(), Mock()
        lines, views = [], []
        for row, view in samples():
            lines.append("RPT " + json.dumps(dict(type="scheduled_slots", run="a", **row)))
            views.append(view)
        views[-1]["observer"] = "unexpected item"
        bots.request.side_effect = views
        server.receive.side_effect = lines + ["RPT " + json.dumps(dict(type="scheduled_count", run="a", total=len(lines)))]
        self.assertEqual(observe_scheduled_slot(server, bots, "a", {}), dict(timing.expected(), observer="unexpected"))
        self.assertEqual(bots.request.call_count, len(lines))
        self.assertTrue(bots.request.call_args_list[0].kwargs["first"])
        self.assertFalse(bots.request.call_args_list[-1].kwargs["first"])
        server.send.assert_called_once_with("rpt inspect a")
