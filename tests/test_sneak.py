from copy import deepcopy
import unittest
from unittest.mock import Mock

from lab import sneak
from servers.run import observe_sneak


class Sneak(unittest.TestCase):
    def test_input_and_crouching_are_separate(self):
        for mode in ("allow", "cancel"):
            ref = sneak.expected(mode)
            self.assertEqual(ref["flags"], 32)
            self.assertEqual(ref["observer"], mode == "allow")
            self.assertEqual(ref["server"], mode == "allow")
            pair = dict(canvas=ref, rustolia=deepcopy(ref))
            self.assertEqual(sneak.validate(pair, mode), "match")
            for field, value in (("inputs", []), ("events", []), ("flags", 0),
                                 ("observer", not ref["observer"]), ("server", not ref["server"])):
                pair["rustolia"] = {**ref, field: value}
                self.assertEqual(sneak.validate(pair, mode), "difference")
                self.assertTrue(sneak.report_fields(dict(observations=pair, mode=mode))["impact"])
        self.assertEqual([e["priority"] for e in ref["events"]], ["LOWEST", "NORMAL", "MONITOR"])

    def test_invalid_inputs_and_failed_reference_never_verify(self):
        ref = sneak.expected("allow")
        for change in ({"actor_input": False}, {"flags": True}, {"flags": 128}, {"observer": 1},
                       {"inputs": [None]}, {"events": [{**ref["events"][0], "extra": "private"}]}):
            with self.assertRaises(ValueError):
                sneak.validate(dict(canvas=ref, rustolia={**ref, **change}), "allow")
        with self.assertRaisesRegex(ValueError, "control"):
            sneak.validate(dict(canvas={**ref, "events": []}, rustolia=ref), "allow")

    def test_inspect_without_events_is_still_observed(self):
        server, bots = Mock(), Mock()
        bots.request.return_value = dict(actor_input=True, observer=True)
        server.receive.side_effect = [
            'RPT {"type":"sneak_event","run":"other"}',
            'RPT {"type":"sneak_inspected","run":"a","sneaking":false,"flags":32}',
        ]
        result = observe_sneak(server, bots, "a", {})
        self.assertEqual(result, dict(inputs=[], events=[], actor_input=True, observer=True, server=False, flags=32))
