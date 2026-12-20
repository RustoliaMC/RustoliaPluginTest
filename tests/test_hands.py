import unittest
from copy import deepcopy

from lab import hands


class HandTests(unittest.TestCase):
    def test_all_modes(self):
        for mode in hands.MODES:
            with self.subTest(mode=mode):
                ref = hands.expected(mode)
                self.assertEqual(ref["before"]["storage"]["1"], "diamond x3")
                self.assertEqual(ref["actor_hand"], "diamond x3" if mode == "watch" else "stick x5")
                self.assertEqual(ref["actor"]["off"], "diamond x4" if mode in ("watch", "legacy", "old") else "stick x7")
                self.assertEqual("match", hands.validate(dict(canvas=ref, rustolia=deepcopy(ref)), mode))

    def test_independent_actions_and_views(self):
        ref = hands.expected("quiet")
        for path, new in [(("result", "actions", 1), "unsupported"), (("readback", "slot"), "diamond x3"),
                          (("immediate", "storage", "2"), "stick x1"), (("observer_off",), "air"),
                          (("result", "value", "off"), "missing"), (("actor_hand",), "diamond x3")]:
            with self.subTest(path=path):
                other = deepcopy(ref)
                target = other
                for key in path[:-1]:
                    target = target[key]
                target[path[-1]] = new
                self.assertEqual("difference", hands.validate(dict(canvas=ref, rustolia=other), "quiet"))
                with self.assertRaises(ValueError):
                    hands.validate(dict(canvas=other, rustolia=other), "quiet")

    def test_reject_incomplete_or_unsafe(self):
        ref = hands.expected("old")
        for bad in ({"result": {"actions": [], "value": ref["readback"]}},
                    {"readback": dict(ref["readback"], legacy="trace")},
                    {"before": ref["immediate"]}, {"observer": None},
                    {"result": {"actions": ["log"], "value": ref["readback"]}}):
            with self.assertRaises(ValueError):
                hands.validate(dict(canvas=ref, rustolia={**ref, **bad}), "old")
        with self.assertRaises(ValueError):
            hands.validate(dict(canvas=ref), "old")
