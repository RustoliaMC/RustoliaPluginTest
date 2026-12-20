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
    def test_long_slot_index_check_does_not_read_hands(self):
        rows = []
        for n in range(1, timing.INDEX_SAMPLES + 1):
            rows.append((dict(number=n, before=(n - 1) % 3, before_hand="unread", first=n % 3,
                              first_hand="unread", second=n % 3, second_hand="unread", owned=True),
                         dict(actor="air", observer="air")))
        ref = timing.summarize(rows, True, True)
        self.assertNotIn("event_hand", ref)
        self.assertEqual(timing.validate(dict(canvas=ref, rustolia=ref), "index"), "match")
        rows[51][0]["first"] = rows[51][0]["before"]
        side = timing.summarize(rows, True, True)
        self.assertEqual(side, dict(ref, first_slot="mixed"))
        pair = dict(canvas=ref, rustolia=side)
        self.assertEqual(timing.validate(pair, "index"), "difference")
        self.assertIn("first_slot", timing.report_fields(dict(observations=pair, mode="index"))["rows"])
        with self.assertRaisesRegex(ValueError, "control"):
            timing.validate(dict(canvas=side, rustolia=ref), "index")
        with self.assertRaisesRegex(ValueError, "Invalid"):
            timing.validate(dict(canvas=ref, rustolia=dict(ref, first_hand="null")), "index")
        rows[0][0]["before_hand"] = "air"
        with self.assertRaisesRegex(ValueError, "Unexpected hand"):
            timing.summarize(rows, True, True)

    def test_empty_slots_still_change_index(self):
        rows = []
        for n in range(1, timing.SAMPLES + 1):
            rows.append((dict(number=n, before=(n - 1) % 3, before_hand="air", first=n % 3, first_hand="air",
                              second=n % 3, second_hand="air", owned=True), dict(actor="air", observer="air")))
        ref = timing.summarize(rows, True)
        self.assertEqual(ref, timing.expected(True))
        self.assertEqual(timing.validate(dict(canvas=ref, rustolia=ref), "empty"), "match")
        missing = deepcopy(rows)
        for row, _ in missing:
            row["before_hand"] = "null"
        missing[0][0]["first_hand"] = "null"
        side = timing.summarize(missing, True)
        self.assertEqual(side, dict(ref, event_hand="null", first_hand="mixed"))
        self.assertEqual(timing.validate(dict(canvas=ref, rustolia=side), "empty"), "difference")
        with self.assertRaisesRegex(ValueError, "control"):
            timing.validate(dict(canvas=side, rustolia=ref), "empty")
        with self.assertRaisesRegex(ValueError, "Invalid"):
            timing.validate(dict(canvas=ref, rustolia=dict(ref, actor="null")), "empty")
        rows[1][0]["first"] = 1
        actual = timing.summarize(rows, True)
        self.assertEqual(actual, dict(ref, first_slot="mixed"))
        self.assertEqual(timing.validate(dict(canvas=ref, rustolia=actual), "empty"), "difference")
        with self.assertRaisesRegex(ValueError, "Invalid"):
            timing.validate(dict(canvas=ref, rustolia=dict(ref, first_slot="air")), "empty")
        with self.assertRaisesRegex(ValueError, "Invalid"):
            timing.validate(dict(canvas=ref, rustolia=ref), "scheduled")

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
