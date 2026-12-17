"""Saving is invisible: a save after every answer (the app's autosave) leaves
the same cards, answers, defaults, open questions and final file as the same
walk without saves - for a new study, for the wall-loss sequence whose
answer is taken back, for a file from the old app, and for a draft reopened
from its own autosave."""

import json
import os
import unittest

import support


def _snapshot(flow):
    return [(c["id"], c["answered"], json.dumps(c["default"], sort_keys=True),
             json.dumps(c["value"], sort_keys=True), c["required"])
            for c in flow["cards"] if c["id"] not in ("C3.model", "C4.contract")]


def _items(flow):
    """Every card id, with the zeros card's items."""
    out = []
    for card in flow["cards"]:
        out.append(card["id"])
        if card["id"] == "C1.zeros":
            out.extend(item["card"] for item in card["value"])
    return out


STEPS = [
    ("geometry.add_body", {"shape": "box", "size": {"x": 10, "y": 10, "z": 10}}),
    ("flow.answer", {"card": "A1.sentence", "value": "How hot does it get?"}),
    ("flow.answer", {"card": "A3.matter:Body 1", "value": {"source": "library", "name": "316 stainless steel"}}),
    ("flow.answer", {"card": "B2.quantity:new", "value": "temperature"}),
    ("flow.answer", {"card": "B4.duration", "value": {"value": 2, "unit": "h"}}),
]
REST = [
    ("flow.answer", {"card": "B5.loads", "accept": True}),
    ("flow.answer", {"card": "B7.rigor", "accept": True}),
]
WALL = "C1.open:choice:wall_loss@Body 1"
HEAT = "C1.open:choice:heat_source@Body 1"
WALL_LOSS = [
    ("geometry.add_body", {"shape": "box", "size": {"x": 10, "y": 10, "z": 10}}),
    ("flow.answer", {"card": "A3.matter:Body 1", "value": {"source": "library", "name": "316 stainless steel"}}),
    ("flow.answer", {"card": "B2.quantity:new", "value": "wall_loss"}),
    ("model.resolve", {}),
    ("flow.answer", {"card": WALL, "value": "corrosion/parabolic"}),
    ("flow.answer", {"card": WALL, "value": "none"}),
]


def walk(steps, save_to=None):
    client = support.Client()
    seen = []
    for method, params in steps:
        client.call(method, **params)
        if save_to:
            client.call("study.save", path=save_to)
        flow = client.call("flow.get")
        seen.append((_snapshot(flow), _items(flow)))
    return client, seen


def held_clock():
    """One clock for both walks: a saved file holds when each card was
    reached (flow.now), and two walks a second apart differed only in that.
    The files are still compared whole."""
    from unittest import mock
    from mpservice import flow
    return mock.patch.object(flow, "now", lambda: "2026-12-01T12:00:00+03:00")


class SaveIsNotAnAnswer(unittest.TestCase):
    def test_the_same_walk_with_and_without_autosaves(self):
        with held_clock():
            self._same_walk()

    def _same_walk(self):
        folder = support.fresh_dir("autosave")
        draft = os.path.join(folder, "draft.json")
        plain, seen_plain = walk(STEPS + REST)
        _saved, seen_saved = walk(STEPS + REST, save_to=draft)
        self.assertEqual(seen_plain, seen_saved, "the same cards, answers, defaults and values")
        end = os.path.join(folder, "plain.json")
        plain.call("study.save", path=end)
        self.assertEqual(support.load_json(end), support.load_json(draft), "the same final file")
        study = support.load_json(end)
        self.assertEqual([a["load"] for a in study["loads"]], ["ambient_pressure"],
                         "B5's default (ambient pressure on) was offered and taken")

    def test_b5_still_offers_its_default_after_a_save(self):
        folder = support.fresh_dir("autosave_b5")
        client, _seen = walk(STEPS, save_to=os.path.join(folder, "d.json"))
        b5 = support.cards(client.call("flow.get"))["B5.loads"]
        self.assertFalse(b5["answered"])
        self.assertEqual([d["load"] for d in b5["default"]], ["ambient_pressure"])

    def test_a_half_finished_draft_reopens_half_finished(self):
        folder = support.fresh_dir("draft_reopen")
        path = os.path.join(folder, "d.json")
        _client, seen = walk(STEPS, save_to=path)
        again = support.Client()
        reopened = _snapshot(again.call("study.open", path=path)["flow"])
        self.assertEqual(reopened, seen[-1][0])
        cards = support.cards(again.call("flow.get"))
        for card in ("B5.loads", "B7.rigor", "B1.type", "B6.have"):
            self.assertFalse(cards[card]["answered"], card)
        self.assertTrue(cards["B4.duration"]["answered"])

    def test_a_file_from_the_old_app_stays_stated_through_a_save(self):
        folder = support.fresh_dir("from_file_save")
        client = support.Client()
        source = os.path.join(support.CORE, "studies", "17_pressure_vessel.json")
        before = _snapshot(client.call("study.open", path=source)["flow"])
        out = os.path.join(folder, "17.json")
        client.call("study.save", path=out)
        self.assertEqual(_snapshot(client.call("flow.get")), before)
        self.assertNotIn("multiphysics_desktop", support.load_json(out))
        after = _snapshot(support.Client().call("study.open", path=out)["flow"])
        self.assertTrue(all(answered for _i, answered, *_r in after))


class TakingAnAnswerBack(unittest.TestCase):
    def test_wall_loss_with_and_without_autosaves(self):
        with held_clock():
            self._wall_loss()

    def _wall_loss(self):
        folder = support.fresh_dir("autosave_wall")
        draft = os.path.join(folder, "draft.json")
        plain, seen_plain = walk(WALL_LOSS)
        _saved, seen_saved = walk(WALL_LOSS, save_to=draft)
        self.assertEqual(seen_plain, seen_saved)
        after_corrosion, after_none = seen_saved[-2][1], seen_saved[-1][1]
        self.assertIn(HEAT, after_corrosion)
        self.assertNotIn(HEAT, after_none, "taking it back takes away what heats it, saves or not")
        end = os.path.join(folder, "plain.json")
        plain.call("study.save", path=end)
        self.assertEqual(support.load_json(end), support.load_json(draft))
        self.assertFalse([d for d in support.load_json(end)["domains"] if d["capability"] == "heat_load"],
                         "no assumed heating power stays behind")

    def test_a_save_leaves_the_study_in_memory_unchanged(self):
        client, _seen = walk(WALL_LOSS[:5])
        before = json.dumps(client.call("study.get")["study"], sort_keys=True)
        client.call("study.save", path=os.path.join(support.fresh_dir("autosave_same"), "s.json"))
        self.assertEqual(json.dumps(client.call("study.get")["study"], sort_keys=True), before)


if __name__ == "__main__":
    unittest.main()
