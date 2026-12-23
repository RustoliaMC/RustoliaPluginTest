from copy import deepcopy
import json
import unittest
from unittest.mock import Mock

from lab import scheduled_slot as timing
from servers.run import observe_scheduled_slot


def samples(count=timing.SAMPLES):
    rows = []
    for n in range(1, count + 1):
        previous, slot = 1 - n % 2, n % 2
        before, item = timing.ITEMS[previous], timing.ITEMS[slot]
        rows.append((dict(number=n, before=previous, before_hand=before, first=slot, first_hand=item,
                          second=slot, second_hand=item, owned=True), dict(actor=item, observer=item)))
    return rows


def snapshots():
    return [(dict(row, again=row["first"]), view) for row, view in samples(timing.SNAPSHOT_SAMPLES)]


class ScheduledSlot(unittest.TestCase):
    def test_read_twice_inside_one_task(self):
        rows = snapshots()
        ref = timing.summarize_snapshot(rows)
        self.assertEqual(timing.validate(dict(canvas=ref, rustolia=ref), "snapshot"), "match")
        rows[1][0]["first"] = 1
        changed = timing.summarize_snapshot(rows)
        self.assertEqual(changed, dict(ref, first_all_requested=False, slot_changed_within_task=True))
        pair = dict(canvas=ref, rustolia=changed)
        self.assertEqual(timing.validate(pair, "snapshot"), "difference")
        report = timing.report_fields(dict(mode="snapshot", observations=pair))
        self.assertIn("getHeldItemSlot", report["title"])
        self.assertIn("slot_changed_within_task", report["rows"])
        with self.assertRaisesRegex(ValueError, "control"):
            timing.validate(dict(canvas=changed, rustolia=ref), "snapshot")
        rows[1][0].update(first_hand="diamond", again=1)
        stale = timing.summarize_snapshot(rows)
        self.assertEqual(stale, dict(ref, first_all_requested=False))
        rows[1][0].update(second=1, second_hand="diamond")
        self.assertEqual(timing.summarize_snapshot(rows), dict(stale, second_all_requested=False))

    def test_snapshot_requires_complete_ordered_owned_observations(self):
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            timing.summarize_snapshot(snapshots()[:-1])
        for key, value in (("number", 2), ("first", True), ("before", 1), ("before_hand", "diamond"),
                           ("again", 2), ("first_hand", "air"), ("owned", False)):
            rows = snapshots()
            rows[0][0][key] = value
            with self.assertRaisesRegex(ValueError, "Invalid slot snapshot"):
                timing.summarize_snapshot(rows)
        rows = snapshots()
        rows[0][1]["observer"] = "stick"
        with self.assertRaisesRegex(ValueError, "delivery"):
            timing.summarize_snapshot(rows)
        ref = timing.snapshot_expected()
        for key, value in (("selections", float(timing.SNAPSHOT_SAMPLES)), ("selections", 240),
                           ("first_all_requested", 1), ("details", "private"),
                           ("slot_changed_within_task", True), ("actor", "previous")):
            with self.assertRaisesRegex(ValueError, "Invalid"):
                timing.validate(dict(canvas=ref, rustolia={**ref, key: value}), "snapshot")

    def test_snapshot_workflow_requires_second_task_before_next_input(self):
        server, bots = Mock(), Mock()
        rows = snapshots()
        steps = []
        lines = [dict(type="scheduled_slots", run="a", **row) for row, _ in rows]
        lines.append(dict(type="scheduled_count", run="a", total=len(rows)))

        def receive(deadline):
            steps.append("read")
            return "RPT " + json.dumps(lines.pop(0))

        def request(action, timeout, **kwargs):
            self.assertEqual(action, "snapshot-slot")
            self.assertEqual(kwargs["sample"], len(steps) // 2 + 1)
            self.assertEqual(kwargs["slot"], (len(steps) // 2 + 1) % 2)
            steps.append("input")
            return rows[len(steps) // 2][1]

        server.receive.side_effect = receive
        bots.request.side_effect = request
        self.assertEqual(observe_scheduled_slot(server, bots, "a", {}, snapshot=True), timing.snapshot_expected())
        self.assertEqual(steps, ["input", "read"] * len(rows) + ["read"])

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
