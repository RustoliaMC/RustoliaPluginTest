from copy import deepcopy
import json
import unittest
from unittest.mock import Mock

from lab import hotbar
from servers.run import HOTBAR_MODES, observe_hotbar


class HotbarTest(unittest.TestCase):
    def test_selection_and_packets(self):
        self.assertEqual(set(HOTBAR_MODES), {"hotbar_" + mode for mode in hotbar.MODES})
        for mode, target in hotbar.TARGETS.items():
            ref = hotbar.expected(mode)
            self.assertEqual(hotbar.validate(dict(canvas=ref, rustolia=ref), mode), "match")
            self.assertEqual(ref["immediate"]["hand"], ref["client"]["observer"])
            self.assertEqual(ref["client"]["selected"], ref["later"]["selected"])
            self.assertEqual(ref["client"]["packets"], [target] if target in hotbar.ITEMS else [])
            wrong = deepcopy(ref)
            wrong["client"]["other"] = [1]
            pair = dict(canvas=ref, rustolia=wrong)
            self.assertEqual(hotbar.validate(pair, mode), "difference")
            self.assertIn("client", hotbar.report_fields(dict(mode=mode, observations=pair))["rows"])
            with self.assertRaisesRegex(ValueError, "control"):
                hotbar.validate(dict(canvas=wrong, rustolia=ref), mode)
        self.assertEqual(hotbar.expected("last")["later"]["hand"], "diamond x8")
        self.assertEqual(hotbar.expected("negative")["immediate"]["action"], "invalid")
        self.assertEqual(hotbar.expected("watch")["immediate"]["action"], "read")
        self.assertEqual(hotbar.expected("same")["immediate"]["action"], "accepted")

    def test_delayed_exchange(self):
        ref = hotbar.expected("delayed")
        server, bots = Mock(), Mock()
        bots.request.side_effect = [ref["before"], ref["waiting"]["client"], ref["client"]]
        records = [dict(type="slot_event", **e) for e in ref["events"]]
        records += [dict(type="hotbar_now", **ref["immediate"]), dict(type="hotbar_later", **ref["later"]),
                    dict(type="slot_event", **ref["events"][0]), dict(type="hotbar_later", **ref["later"])]
        del records[4]["callbacks"]
        server.receive.side_effect = ["RPT " + json.dumps(dict(run="a", **r)) for r in records]
        result = observe_hotbar(server, bots, "a", "hotbar_delayed")
        self.assertEqual(result["waiting"], ref["waiting"])
        self.assertEqual([c.args[0] for c in bots.request.call_args_list],
                         ["hotbar-start", "hotbar-wait", "hotbar-finish"])
        self.assertEqual(hotbar.validate(dict(canvas=ref, rustolia=result), "delayed"), "difference")
        other = deepcopy(ref)
        other["waiting"]["client"]["observer"] = "diamond x1"
        self.assertEqual(hotbar.validate(dict(canvas=ref, rustolia=other), "delayed"), "difference")
        with self.assertRaises(ValueError):
            hotbar.validate(dict(canvas=other, rustolia=ref), "delayed")
        for key, value in (("callbacks", 6), ("client", ref["client"]), ("server", {"private": "trace"})):
            bad = deepcopy(ref)
            bad["waiting"][key] = value
            with self.assertRaises(ValueError):
                hotbar.validate(dict(canvas=ref, rustolia=bad), "delayed")

    def test_selection_reply_controls(self):
        for mode, sent, withheld in [("reply", [0], []), ("noreply", [], [0]), ("repeat", [1], [])]:
            ref = hotbar.expected(mode)
            server, bots = Mock(), Mock()
            bots.request.side_effect = [ref["before"], ref["client"]]
            records = [dict(type="slot_event", **e) for e in ref["events"]]
            records += [dict(type="hotbar_now", **ref["immediate"]), dict(type="slot_event", **ref["events"][0]),
                        dict(type="hotbar_later", **ref["later"])]
            del records[4]["callbacks"]
            server.receive.side_effect = ["RPT " + json.dumps(dict(run="a", **r)) for r in records]
            side = observe_hotbar(server, bots, "a", "hotbar_" + mode)
            self.assertEqual(bots.request.call_args_list[0].kwargs, {"reply": mode})
            self.assertEqual((side["client"]["sent"], side["client"]["withheld"]), (sent, withheld))
            self.assertEqual((side["immediate"]["callbacks"], len(side["events"])), (4, 5))
            self.assertEqual(hotbar.validate(dict(canvas=ref, rustolia=side), mode), "difference")
            for key, field, invalid in [("client", "sent", [False]), ("client", "withheld", [9]),
                                        ("immediate", "callbacks", 6), ("client", "packets", [4])]:
                bad = deepcopy(side)
                bad[key][field] = invalid
                with self.assertRaises(ValueError):
                    hotbar.validate(dict(canvas=ref, rustolia=bad), mode)

    def test_events_and_settled_selection(self):
        ref = hotbar.expected("middle")
        side = deepcopy(ref)
        side["events"].append(dict(ref["events"][0], previous=1, next=4, selected=1))
        self.assertEqual(hotbar.validate(dict(canvas=ref, rustolia=side), "middle"), "difference")
        for section, key, wrong in (("client", "observer", "stick x1"), ("client", "packets", []),
                                    ("immediate", "action", "unsupported"), ("later", "selected", 1)):
            side = deepcopy(ref)
            side[section][key] = wrong
            self.assertEqual(hotbar.validate(dict(canvas=ref, rustolia=side), "middle"), "difference")
        for section, key, wrong in (("client", "selected", True), ("client", "packets", [False]),
                                    ("client", "actor", "private"), ("immediate", "action", "read"),
                                    ("later", "hand", "private"), ("before", "selected", True)):
            side = deepcopy(ref)
            side[section][key] = wrong
            with self.assertRaises(ValueError):
                hotbar.validate(dict(canvas=ref, rustolia=side), "middle")
        side = deepcopy(ref)
        side["events"][0]["previous"] = False
        with self.assertRaisesRegex(ValueError, "event"):
            hotbar.validate(dict(canvas=ref, rustolia=side), "middle")
        with self.assertRaisesRegex(ValueError, "natural"):
            hotbar.validate(dict(canvas=ref, rustolia=dict(ref, events=[])), "middle")

    def test_separate_player_tasks(self):
        ref = hotbar.expected("first")
        server, bots = Mock(), Mock()
        bots.request.side_effect = [ref["before"], ref["client"]]
        records = [dict(type="slot_event", **e) for e in ref["events"]]
        records += [dict(type="hotbar_now", **ref["immediate"]), dict(type="hotbar_later", **ref["later"])]
        server.receive.side_effect = ["RPT " + json.dumps(dict(run="a", **r)) for r in records]
        self.assertEqual(observe_hotbar(server, bots, "a"), ref)
        self.assertEqual([c.args[0] for c in bots.request.call_args_list], ["hotbar-start", "hotbar-finish"])
        self.assertEqual([c.args[0] for c in server.send.call_args_list], ["rpt inspect a", "rpt inspect a"])
