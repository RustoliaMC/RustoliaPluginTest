from copy import deepcopy
import unittest

from lab import place_snapshot


class PlaceSnapshot(unittest.TestCase):
    def test_association_is_independent_of_material_and_client_success(self):
        ref = place_snapshot.expected()
        pair = dict(canvas=ref, rustolia=deepcopy(ref))
        self.assertEqual(place_snapshot.validate(pair, "snapshot"), "match")
        pair["rustolia"]["events"][0].update(anchored=False, state_world="illegal_state")
        self.assertEqual(place_snapshot.validate(pair, "snapshot"), "difference")
        self.assertIn("illegal_state", place_snapshot.report_fields(dict(observations=pair))["rows"])
        pair["canvas"] = deepcopy(pair["rustolia"])
        with self.assertRaisesRegex(ValueError, "control"):
            place_snapshot.validate(pair, "snapshot")

    def test_missing_callback_differs_but_malformed_results_are_inconclusive(self):
        ref = place_snapshot.expected()
        pair = dict(canvas=ref, rustolia={**ref, "events": []})
        self.assertEqual(place_snapshot.validate(pair, "snapshot"), "difference")
        for change in ({"anchored": 0}, {"state_world": "private"}, {"extra": "field"}):
            pair["rustolia"]["events"] = [{**ref["events"][0], **change}]
            with self.assertRaises(ValueError):
                place_snapshot.validate(pair, "snapshot")
