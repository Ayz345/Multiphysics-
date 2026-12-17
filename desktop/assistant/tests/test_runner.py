"""The runner end to end on three directions (service in process, helper as a subprocess), and the
helper's log: it never holds a word of the person's direction."""

import json
import os
import re
import subprocess
import sys
import unittest

import support

RUN = os.path.join(support.ASSISTANT, "tools", "run_eval.py")
ONLY = "T01,T02,E15"


class Runner(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        support.directions()      # skipped by name when the directive set is absent
        cls.out = support.fresh("runner")
        cls.results = {}
        for provider in ("perfect", "careless"):
            done = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", RUN, "--provider", provider,
                                   "--only", ONLY, "--out", cls.out], capture_output=True, timeout=900)
            if done.returncode:
                raise AssertionError(done.stderr.decode("utf-8", "replace")[-2000:])
            with open(os.path.join(cls.out, provider, "results.json"), encoding="utf-8") as handle:
                cls.results[provider] = {d["id"]: d for d in json.load(handle)["directions"]}

    def test_three_directions_ran(self):
        for provider in ("perfect", "careless"):
            self.assertEqual(sorted(self.results[provider]), sorted(ONLY.split(",")))
            for r in self.results[provider].values():
                self.assertNotIn("failed", r, f"{provider} {r['id']}")
                self.assertTrue(os.path.exists(os.path.join(self.out, provider, "report.md")))

    def test_no_invented_number_reaches_the_study(self):
        for provider in ("perfect", "careless"):
            for r in self.results[provider].values():
                self.assertEqual(r["inv_reached"], [], f"{provider} {r['id']}")

    def test_perfect_builds_t01(self):
        r = self.results["perfect"]["T01"]
        self.assertTrue(r["built"] and r["compiled"], r["mismatch"])
        self.assertEqual(r["txt"], 0)

    def test_careless_is_caught(self):
        for r in self.results["careless"].values():
            self.assertGreater(len(r["inv_attempted_refused"]), 0, r["id"])
            # it tries the title once; study.set_sentence is not among the model's tools, so the loop stops it
            # before the host (it never reaches the service)
            self.assertEqual(r["txt"], 0, r["id"])

    def test_log_holds_no_words_of_the_person(self):
        D, _lib = support.directions()
        for provider in ("perfect", "careless"):
            with open(os.path.join(self.out, provider, "helper_log.jsonl"), encoding="utf-8") as handle:
                log = handle.read().casefold()
            self.assertTrue(log)
            for did in ONLY.split(","):
                words = {w.casefold() for w in re.findall(r"[^\W\d_]{4,}", D[did]["text"])}
                found = sorted(w for w in words if re.search(r"(?<![\w])" + re.escape(w) + r"(?![\w])", log))
                self.assertEqual(found, [], f"{provider} {did}: words of the direction in the helper's log")
                for number in re.findall(r"\d+(?:[.,]\d+)?\s*(?:cm|W|°C|C|min|minutes)", D[did]["text"]):
                    self.assertNotIn(number.casefold(), log)


if __name__ == "__main__":
    unittest.main()
