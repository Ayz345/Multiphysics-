"""Open -> build the flow (contract included) -> save, for every shipped study:
the file the service writes is the file the core's own load -> save writes.

The core's own round trip is the old app's: `Study.load`, `study.spec()`,
`study.save(path, spec)` (g4interview._open_study / _save_study). Where that
differs from the file on disk it is the core's behaviour, recorded in
mpservice_tests/roundtrip_report.json in the system temp folder, not a failure of the service.
"""

import json
import os
import unittest

import support
from mpservice import core


def _differences(a, b, path=""):
    """Dotted paths where two JSON values differ."""
    if isinstance(a, dict) and isinstance(b, dict):
        out = []
        for key in list(a) + [k for k in b if k not in a]:
            out += _differences(a.get(key, "<absent>"), b.get(key, "<absent>"), f"{path}.{key}" if path else key)
        return out
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        out = []
        for i, (x, y) in enumerate(zip(a, b)):
            out += _differences(x, y, f"{path}[{i}]")
        return out
    return [] if a == b else [path]


class RoundTrip(unittest.TestCase):
    report = {"service_vs_core": {}, "core_vs_disk": {}, "core_without_spec_vs_disk": {}}

    @classmethod
    def setUpClass(cls):
        cls.client = support.Client()
        cls.ours = support.fresh_dir("roundtrip", "service")
        cls.core = support.fresh_dir("roundtrip", "core")
        cls.plain = support.fresh_dir("roundtrip", "core_without_spec")

    @classmethod
    def tearDownClass(cls):
        with open(os.path.join(support.TMP, "roundtrip_report.json"), "w", encoding="utf-8") as handle:
            json.dump(cls.report, handle, indent=1)

    def _check(self, path):
        import g4study
        name = os.path.basename(path)
        self.client.call("study.open", path=path)
        flow = self.client.call("flow.get")
        self.assertTrue(flow["cards"])
        ours = os.path.join(self.ours, name)
        self.client.call("study.save", path=ours)
        reference = os.path.join(self.core, name)
        plain = os.path.join(self.plain, name)
        with core.core_call():
            study = g4study.Study.load(path)
            study.save(reference, study.spec())
            g4study.Study.load(path).save(plain)
        written, wanted = support.load_json(ours), support.load_json(reference)
        disk = support.load_json(path)
        diff = _differences(written, wanted)
        if diff:
            self.report["service_vs_core"][name] = diff[:20]
        core_diff = _differences(wanted, disk)
        if core_diff:
            self.report["core_vs_disk"][name] = core_diff[:20]
        plain_diff = _differences(support.load_json(plain), disk)
        if plain_diff:
            self.report["core_without_spec_vs_disk"][name] = plain_diff[:20]
        self.assertEqual(written, wanted, f"{name}: the service wrote {diff[:5]} otherwise")
        # and the old app's reader opens what was written
        with core.core_call():
            reopened = g4study.Study.load(ours)
            self.assertIsNotNone(reopened.spec())

    def test_shipped_studies(self):
        studies, _examples = support.shipped()
        self.assertEqual(len(studies), 29)
        for path in studies:
            with self.subTest(study=os.path.basename(path)):
                self._check(path)

    def test_engine_example_studies(self):
        _studies, examples = support.shipped()
        self.assertTrue(examples)
        for path in examples:
            with self.subTest(study=os.path.basename(path)):
                self._check(path)


if __name__ == "__main__":
    unittest.main()
