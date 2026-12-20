from copy import deepcopy
import unittest

from lab import block_break, block_write


class BlockWrites(unittest.TestCase):
    def setUp(self):
        self.control = dict(block_break.expected("allow"), samples=block_write.expected())
        self.pair = dict(canvas=self.control, rustolia=deepcopy(self.control))

    def test_unsupported_write_and_failed_broadcast(self):
        for mode in ("quiet", "default", "physics"):
            self.control["samples"] = block_write.expected(mode)
            for key in ("writes", "alice", "bob", "later"):
                self.pair["rustolia"] = deepcopy(self.control)
                self.assertEqual(block_write.validate(self.pair, mode), "match")
                row = self.pair["rustolia"]["samples"][key]
                row[1] = "air" if key != "writes" else dict(unsupported=True, immediate="air")
                self.assertEqual(block_write.validate(self.pair, mode), "difference")
                record = dict(mode=mode, observations=self.pair)
                self.assertIn("ENDER_CHEST", block_write.report_fields(record)["title"])

    def test_physics_off_control_is_independent_of_first_write(self):
        for mode in ("default", "physics"):
            with self.assertRaisesRegex(ValueError, "sample count"):
                block_write.validate(self.pair, mode)
            ref = dict(block_break.expected("allow"), samples=block_write.expected(mode))
            pair = dict(canvas=ref, rustolia=deepcopy(ref))
            samples = pair["rustolia"]["samples"]
            samples["writes"][0] = dict(unsupported=True, immediate="air")
            for key in block_write.CHANNELS:
                samples[key][0] = "air"
            self.assertEqual(block_write.validate(pair, mode), "difference")
            samples["later"][-1] = "air"
            with self.assertRaisesRegex(ValueError, "Stone"):
                block_write.validate(pair, mode)

    def test_stone_and_break_controls_are_required(self):
        self.pair["rustolia"]["world"] = "stone"
        with self.assertRaisesRegex(ValueError, "break control"):
            block_write.validate(self.pair, "quiet")
        self.pair["rustolia"]["samples"]["bob"][0] = "air"
        with self.assertRaisesRegex(ValueError, "Stone"):
            block_write.validate(self.pair, "quiet")

    def test_invalid_sample_and_failed_canvas(self):
        self.control["samples"]["alice"][1] = "air"
        with self.assertRaisesRegex(ValueError, "Canvas"):
            block_write.validate(self.pair, "quiet")
        for change in ({"unsupported": 0}, {"extra": "private"}, {"immediate": "path"}):
            row = self.pair["rustolia"]["samples"]["writes"][2]
            row.update(change)
            with self.assertRaisesRegex(ValueError, "setter"):
                block_write.validate(self.pair, "quiet")
            self.pair["rustolia"]["samples"] = block_write.expected()
