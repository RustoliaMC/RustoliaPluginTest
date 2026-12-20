from copy import deepcopy
import unittest

from lab import block_place


class BlockPlace(unittest.TestCase):
    def test_veto_does_not_hide_callback(self):
        deny = block_place.expected("deny")
        cancel = block_place.expected("cancel")
        self.assertEqual(deny["world"], "air")
        self.assertEqual(cancel["world"], "air")
        self.assertEqual([e["can_build"] for e in deny["events"]], [True, False, False, False])
        self.assertTrue(all(not e["cancelled"] for e in deny["events"]))
        self.assertEqual([e["cancelled"] for e in cancel["events"]], [False, True, True])
        self.assertTrue(all(e["can_build"] for e in cancel["events"]))

    def test_reference_control_listener_and_world(self):
        for mode in ("allow", "deny", "cancel"):
            reference = block_place.expected(mode)
            pair = dict(canvas=reference, rustolia=deepcopy(reference))
            self.assertEqual(block_place.validate(pair, mode), "match")
            pair["rustolia"]["events"][0]["replaced"] = "dirt"
            self.assertEqual(block_place.validate(pair, mode), "difference")
            self.assertIn("replaced", block_place.report_fields(dict(observations=pair, mode=mode))["rows"])
            for key in ("actor", "observer", "world"):
                pair["rustolia"] = {**reference, key: "stone"}
                self.assertEqual(block_place.validate(pair, mode), "difference")
            pair["canvas"]["events"] = []
            with self.assertRaisesRegex(ValueError, "control"):
                block_place.validate(pair, mode)

    def test_reject_unreviewed_types_or_data(self):
        control = block_place.expected("allow")
        for change in ({"actor": 1}, {"hand": "private info"}, {"placed": "unrecognized"}):
            patched = {**control, "events": [{**control["events"][0], **change}]}
            with self.assertRaises(ValueError):
                block_place.validate(dict(canvas=control, rustolia=patched), "allow")
