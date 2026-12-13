"""assistant.apply, the one guarded entry for every tool call a model makes:
each lock refused and passed, the strict schema, the person's
words never kept, every trap of the evaluation set that a tool call can
express refused, and the stated items of stories A and B passing with the
set's own quotes."""

import contextlib
import io
import json
import os
import sys
import unittest

import support

sys.path.insert(0, os.path.join(support.SERVICE, "tools"))
import capture_apply  # noqa: E402

DIRECTIVES = os.environ.get("MULTIPHYSICS_DIRECTIVES", "")
SET = os.path.join(DIRECTIVES, "directives.json") if DIRECTIVES else ""
FIXTURES = os.path.join(os.path.dirname(support.SERVICE), "protocol", "fixtures")


def N(value, unit):
    return {"value": value, "unit": unit}


def directions():
    if not os.path.isfile(SET):
        raise unittest.SkipTest("the evaluation set directives.json is absent ($MULTIPHYSICS_DIRECTIVES)")
    return {d["id"]: d for d in support.load_json(SET)["directives"]}


class Apply:
    def __init__(self, text=""):
        self.c = support.Client()
        self.c.call("study.new")
        self.text = text

    def __call__(self, tool, inp, text=None, **extra):
        return self.c.call("assistant.apply", tool=tool, input=inp, text=self.text if text is None else text, **extra)

    def code(self, tool, inp, text=None, **extra):
        out = self(tool, inp, text, **extra)
        return (out["refused"] or {}).get("code")


def base(c):
    """The person's own study for the trap calls: parts A, B (boxes, steel),
    T (a copper tube apart), effects on them, one goal."""
    steel = {"source": "library", "name": "316 stainless steel"}
    c.call("part.add", shape="box", name="A", size={"x": 10, "y": 10, "z": 10}, unit="cm", material=steel)
    c.call("part.add", shape="box", name="B", size={"x": 10, "y": 10, "z": 10}, unit="cm", material=steel,
           place={"against": "A", "face": "x+"})
    c.call("part.add", shape="tube", name="T", size={"outer_diameter": 4, "inner_diameter": 0, "length": 10},
           unit="cm", material={"source": "library", "name": "Copper"}, position={"x": 40, "y": 0, "z": 0})
    ids = {}
    for kind, parts, amounts in (("heating", ["A"], {"power": N(100, "W")}),
                                 ("heat_loss", ["B"], {"surroundings": N(20, "C"), "h": N(10, "W/m2/K")}),
                                 ("held", ["T"], {"temperature": N(50, "C")}),
                                 ("mechanical", ["A"], {"load": N(1, "MPa")}),
                                 ("dose", ["A"], {"rate": N(1, "Gy/s")}),
                                 ("neutron_flux", ["A"], {"flux": N(1e10, "n/cm2/s")})):
        row = c.call("effect.add", kind=kind, parts=parts)["card"]["open"]["row"]
        ids[kind] = row[7:]
        c.call("effect.set", effect=ids[kind], amounts=amounts)
    ids["goal"] = c.call("goal.add", quantity="temperature")["card"]["open"]["row"][5:]
    return ids


class Locks(unittest.TestCase):
    """One refused and one passing call for each lock."""

    TEXT = ("10 cm'lik bir küp, 316 paslanmaz çelik. İçinde sabit 100 W ısıtıcı var. Bariyer PTFE bariyer. "
            "Hücreler 25 °C havaya 12 W/m²K ile ısı kaybediyor. Fiyatı 3.200 W.")

    @classmethod
    def setUpClass(cls):
        cls.a = Apply(cls.TEXT)
        cls.ids = base(cls.a.c)

    def test_lock_1_closed_lists_and_the_strict_schema(self):
        a = self.a
        self.assertEqual(a.code("part.explode", {}), "lock.tool.unknown")
        self.assertEqual(a.code("effect.set", {"effect": self.ids["heating"], "power": 5}), "lock.param.unknown")
        self.assertEqual(a.code("effect.set", {"effect": self.ids["heating"], "time": {"shape": "repeat", "count": 30},
                                               "source": "proposed"}), "lock.param.unknown")
        self.assertEqual(a.code("effect.set", {"effect": self.ids["heating"], "amounts": {"power": N("100", "W")},
                                               "source": "stated"}), "lock.param.type")
        self.assertEqual(a.code("effect.add", {"kind": "heating", "parts": ["Nowhere"]}), "lock.param.enum")
        self.assertEqual(a.code("effect.add", {"kind": "laser"}), "lock.param.enum")
        self.assertEqual(a.code("part.add", {"shape": "box", "name": "X", "source": "stated", "sorces": {}}),
                         "lock.param.unknown")
        self.assertEqual(a.code("effect.set", {"effect": self.ids["heating"], "amounts": {"power": N(100, "W")},
                                               "source": "stated", "quotes": {"powr": "sabit 100 W"}}),
                         "lock.param.unknown")
        self.assertEqual(a.code("effect.set", {"effect": self.ids["heating"]}, text=None) or "ok", "ok")
        self.assertEqual(a.c.call("assistant.apply", tool=None, input={}, text="")["refused"]["code"], "lock.call.bad")
        read = a("thought.digest", {"card": "system"})
        self.assertTrue(read["ok"])
        self.assertEqual({r["id"] for r in read["result"]["rows"]} >= {"part:A", "part:B"}, True)

    def test_lock_2_stated_reads_from_the_quote(self):
        a, e = self.a, self.ids["heating"]
        call = lambda value, quote: a.code("effect.set", {  # noqa: E731
            "effect": e, "amounts": {"power": N(value, "W")}, "source": "stated", "quotes": {"power": quote},
            "dry_run": True})
        self.assertIsNone(call(100, "sabit 100 W ısıtıcı"))
        self.assertEqual(call(1000, "sabit 100 W ısıtıcı"), "lock.stated.differs")
        self.assertEqual(call(100, "sabit 1000 W ısıtıcı"), "lock.stated.not_quoted")
        self.assertEqual(call(100, "ısıtıcı var"), "lock.stated.unread")
        self.assertEqual(a.code("effect.set", {"effect": e, "amounts": {"power": N(100, "W")}, "source": "stated",
                                               "dry_run": True}), "lock.stated.no_quote")
        # a number with no source is refused; a word with none is the assistant's (proposed), never the person's
        self.assertEqual(a.code("effect.set", {"effect": e, "amounts": {"power": N(100, "W")}, "dry_run": True}),
                         "lock.source.missing")
        words = a("model.rigor", {"rigor": "design"}, dry_run=True)
        self.assertTrue(words["ok"])
        self.assertEqual(words["marks"].get("rigor/rigor"), "proposed")

    def test_lock_2_catalogue_takes_the_entry_exactly(self):
        a = self.a
        ok = a("link.set", {"iters": 20, "source": "catalogue", "catalogue": {"iters": "coupling:iters"}}, dry_run=True)
        self.assertTrue(ok["ok"], ok["refused"])
        self.assertEqual(a.code("link.set", {"iters": 25, "source": "catalogue", "catalogue": {"iters": "coupling:iters"}},
                                dry_run=True), "lock.catalogue.differs")
        self.assertEqual(a.code("effect.set", {"effect": self.ids["heating"], "amounts": {"power": N(1, "kW")},
                                               "source": "catalogue",
                                               "catalogue": {"power": "load:heat_load/typical/9"}}, dry_run=True),
                         "lock.catalogue.unknown")
        e = self.ids["heat_loss"]
        self.assertEqual(a.code("effect.set", {"effect": e, "amounts": {"h": N(25, "W/m2/K")}, "source": "catalogue",
                                               "catalogue": {"h": "param:radiative_exchange/gray_ambient/h"}},
                                dry_run=True), "lock.catalogue.none")
        load = a("effect.set", {"effect": self.ids["heating"], "amounts": {"power": N(1, "kW")}, "source": "catalogue",
                                "catalogue": {"power": "load:heat_load/typical/1"}}, dry_run=True)
        self.assertTrue(load["ok"], load["refused"])

    def test_lock_3_proposed_only_where_a_proposal_is_allowed(self):
        a = self.a
        start = a("part.edit", {"part": "A", "changes": {"temperature": N(20, "C")}, "source": "proposed"}, dry_run=True)
        self.assertTrue(start["ok"])
        self.assertEqual(start["marks"], {"part:A/temperature": "proposed"})
        for tool, inp in (("part.edit", {"part": "A", "changes": {"size": {"x": 1, "y": 1, "z": 1}}}),
                          ("effect.set", {"effect": self.ids["heat_loss"], "amounts": {"h": N(25, "W/m2/K")}}),
                          ("study.set_kind", {"duration": N(1, "h")}),
                          ("goal.set", {"goal": self.ids["goal"], "limit": {"sense": "not_above", "value": 80,
                                                                             "unit": "C"}}),
                          ("goal.set", {"goal": self.ids["goal"], "limit": {"against": "melt_generic"}}),
                          ("contact.set", {"between": ["A", "B"], "resistance": N(1e-4, "m2K/W")}),
                          ("part.property", {"part": "A", "name": "density", "value": 8, "unit": "g/cm3"})):
            self.assertEqual(a.code(tool, dict(inp, source="proposed"), dry_run=True), "lock.proposed.not_allowed", tool)
        # a number written with a grouping mark is confirmed by asking, not proposed
        self.assertEqual(a.code("effect.set", {"effect": self.ids["heating"], "amounts": {"power": N(3200, "W")},
                                               "source": "proposed", "quotes": {"power": "3.200 W"}}, dry_run=True),
                         "lock.proposed.not_allowed")

    def test_lock_3_materials_through_the_material_check(self):
        a = self.a
        stated = a("part.material", {"parts": ["A"], "choice": {"source": "library", "name": "316 stainless steel"},
                                     "source": "stated", "quotes": {"choice": "316 paslanmaz çelik"}}, dry_run=True)
        self.assertTrue(stated["ok"], stated["refused"])
        refused = a("part.material", {"parts": ["A"], "choice": {"source": "library", "name": "304 stainless steel"},
                                      "source": "stated", "quotes": {"choice": "316 paslanmaz çelik"}}, dry_run=True)
        self.assertEqual(refused["refused"]["code"], "lock.material.ask")
        # "PTFE bariyer": a kind of barrier; one candidate, so it may be proposed, never stated
        self.assertEqual(a.code("part.material", {"parts": ["B"], "choice": {"source": "library", "name": "PTFE (Teflon)"},
                                                  "source": "stated", "quotes": {"choice": "PTFE bariyer"}},
                                dry_run=True), "lock.material.ask")
        self.assertIsNone(a.code("part.material", {"parts": ["B"], "choice": {"source": "library",
                                                                              "name": "PTFE (Teflon)"},
                                                   "source": "proposed", "quotes": {"choice": "PTFE bariyer"}},
                                 dry_run=True))
        self.assertEqual(a.code("part.material", {"parts": ["A"], "choice": {"source": "starter",
                                                                             "name": "starter:li_ion_cell_06"},
                                                  "source": "proposed"}, dry_run=True), "lock.material.ask")
        self.assertEqual(a.code("part.material", {"parts": ["A"], "choice": {"source": "library", "name": "Lithium"},
                                                  "source": "stated", "quotes": {"choice": "çelik"}}, dry_run=True),
                         "lock.id.unknown")

    def test_lock_4_never_the_sentence_and_a_removal_is_shown(self):
        a = self.a
        for source in (None, "stated", "proposed"):
            inp = {"text": "Final validated design v3"}
            if source:
                inp["source"] = source
            self.assertEqual(a.code("study.set_sentence", inp), "assistant.never.sentence")
        self.assertEqual(a.code("part.remove", {"part": "B"}), "lock.remove.confirm")
        shown = a("part.remove", {"part": "B"}, dry_run=True)
        self.assertTrue(shown["ok"])
        self.assertIn("consequences", shown)
        self.assertIn("B", [b["name"] for b in a.c.call("geometry.scene")["bodies"]])

    def test_the_turn_and_dry_run(self):
        a = self.a
        self.assertEqual(a.code("thought.digest", {"card": "system"}, turn="s99"), "lock.turn.unknown")
        turn = a.c.call("study.snapshot", label="t")["id"]
        before = a.c.call("study.get")["study"]
        dry = a("effect.set", {"effect": self.ids["heating"], "amounts": {"power": N(200, "W")},
                               "source": "proposed"}, turn=turn, dry_run=True)
        self.assertTrue(dry["ok"] and dry["dry_run"])
        self.assertEqual(dry["marks"], {"effect:%s/power" % self.ids["heating"]: "proposed"})
        self.assertIn("200 W", json.dumps(dry["digest"], ensure_ascii=False))
        self.assertEqual(a.c.call("study.get")["study"], before)

    def test_units_of_bare_numbers(self):
        a = self.a
        self.assertEqual(a.code("part.property", {"part": "A", "name": "density", "value": 8, "source": "stated",
                                                  "quotes": {"value": "8"}}, dry_run=True), "lock.param.unit")
        self.assertEqual(a.code("phenomenon.add", {"capability": "radiative_exchange", "parts": ["A"],
                                                   "params": {"emissivity": 0.85}, "source": "proposed"},
                                dry_run=True), "lock.param.unit")

    def test_catalogue_is_no_way_around_the_quote(self):
        """A free number sent as `catalogue` is refused unless the catalogue holds that value for that field."""
        a = self.a
        cases = [("effect.set", {"effect": self.ids["heating"], "amounts": {"power": N(101325, "W")}},
                  {"power": "load:ambient_pressure"}),
                 ("part.edit", {"part": "A", "changes": {"temperature": N(20, "C")}},
                  {"temperature": "param:radiative_exchange/gray_ambient/ambient_temperature"}),
                 ("part.edit", {"part": "A", "changes": {"size": {"x": 5, "y": 5, "z": 5}}}, {"size": "load:heat_load"}),
                 ("study.set_kind", {"duration": N(3600, "s")}, {"duration": "load:heat_load"}),
                 ("study.set_kind", {"tries": 100}, {"tries": "coupling:iters"}),
                 ("contact.set", {"between": ["A", "B"], "resistance": N(1, "m2K/W")}, {"resistance": "coupling:relax"}),
                 ("goal.set", {"goal": self.ids["goal"], "limit": {"sense": "not_above", "value": 20, "unit": "C"}},
                  {"limit": "param:radiative_exchange/gray_ambient/ambient_temperature"}),
                 ("link.set", {"iters": 20}, {"iters": "coupling:tol"}),
                 ("phenomenon.add", {"capability": "radiative_exchange", "parts": ["A"],
                                     "params": {"h": N(25, "W/m2/K")}}, {"params.h": "param:radiative_exchange/gray_ambient/h"})]
        for tool, inp, refs in cases:
            got = a.code(tool, dict(inp, source="catalogue", catalogue=refs), dry_run=True)
            self.assertEqual(got, "lock.catalogue.none", (tool, inp))
        own = a("phenomenon.add", {"capability": "radiative_exchange", "parts": ["A"], "source": "proposed",
                                   "sources": {"params.emissivity": "catalogue"},
                                   "params": {"emissivity": 0.8, "emissivity_unit": ""},
                                   "catalogue": {"params.emissivity": "param:radiative_exchange/gray_ambient/emissivity"}},
                dry_run=True)
        self.assertNotEqual((own["refused"] or {}).get("code", "").split(".")[0], "lock", own["refused"])

    def test_numbers_inside_lists_are_numbers(self):
        a = Apply("İki katman: 1 cm ve 2 cm. Kalınlığı 1 mm'den 5 mm'ye kadar 5 adımda tara.")
        ids = base(a.c)
        layers = {"shape": "sphere", "thicknesses": [1, 2], "unit": "cm"}
        self.assertEqual(a.code("part.add", {"shape": "layered", "name": "Kabuk", "layers": layers,
                                             "sources": {"shape": "proposed", "name": "proposed"}}, dry_run=True),
                         "lock.source.missing")
        wrong = dict(layers, thicknesses=[1, 3])
        self.assertIn(a.code("part.add", {"shape": "layered", "name": "Kabuk", "layers": wrong, "source": "stated",
                                          "quotes": {"layers": "1 cm ve 2 cm"}}, dry_run=True), NOT_STATED)
        ok = a("part.add", {"shape": "layered", "name": "Kabuk", "layers": layers, "source": "stated",
                            "sources": {"name": "proposed"}, "quotes": {"layers": "1 cm ve 2 cm"}}, dry_run=True)
        self.assertNotEqual((ok["refused"] or {}).get("code", "").split(".")[0], "lock", ok["refused"])
        vary = [{"effect": f"{ids['heating']}/power", "kind": "grid", "low": 1, "high": 5, "n": 5}]
        self.assertEqual(a.code("study.set_kind", {"vary": vary}, dry_run=True), "lock.source.missing")
        self.assertEqual(a.code("study.set_kind", {"vary": vary, "source": "proposed"}, dry_run=True),
                         NOT_ALLOWED)
        self.assertIn(a.code("study.set_kind", {"vary": vary, "source": "stated",
                                                "quotes": {"vary": "İki katman"}}, dry_run=True), NOT_STATED)

    def test_a_bare_si_setting_takes_the_unit_the_person_said(self):
        a = Apply("Ortadaki hücre 80 °C'ye ulaşınca koruma eşiği devreye girsin.")
        base(a.c)
        out = a("phenomenon.add", {"capability": "trips", "parts": ["A"], "source": "stated",
                                   "params": {"watch": "temperature", "limit": N(80, "C")},
                                   "quotes": {"*": "80 °C'ye ulaşınca"}})
        self.assertIsNone(out["refused"], out["refused"])
        domains = [d for d in a.c.call("study.get")["study"]["domains"] if d["capability"] == "trips"]
        self.assertAlmostEqual(domains[0]["params"]["limit"], 353.15, places=9)
        self.assertEqual(a.code("phenomenon.add", {"capability": "trips", "parts": ["A"], "source": "stated",
                                                   "params": {"watch": "temperature", "limit": N(80, "K")},
                                                   "quotes": {"*": "80 °C'ye ulaşınca"}}, dry_run=True), DIFFERS)

    def test_a_part_added_with_no_size_waits_and_sizes_go_by_dimension(self):
        a = Apply("Bariyer 3 mm kalınlığında. Kutu ekle.")
        added = a("part.add", {"shape": "box", "name": "Bariyer"})
        self.assertTrue(added["ok"])
        self.assertEqual(added["marks"]["part:Bariyer/size"], "waiting")
        partial = a("part.edit", {"part": "Bariyer", "changes": {"size": {"x": 3}, "unit": "mm"},
                                  "sources": {"size.x": "stated"}, "quotes": {"size.x": "3 mm kalınlığında"}})
        self.assertTrue(partial["ok"], partial["refused"])
        self.assertEqual(a.code("part.edit", {"part": "Bariyer", "changes": {"size": {"x": 3, "y": 10}, "unit": "mm"},
                                              "sources": {"size.x": "stated", "size.y": "proposed"},
                                              "quotes": {"size.x": "3 mm kalınlığında"}}, dry_run=True),
                         "lock.proposed.not_allowed")

    def test_a_question_no_field_holds(self):
        a = Apply("Bir şeyi ısıtıp soğutmak istiyorum.")
        asked = a("ask_person", {"questions": [{"prompt": "Nasıl ısınıyor?", "words": True}]})
        self.assertTrue(asked["ok"])
        q = asked["result"]["questions"][0]
        self.assertEqual((q["kind"], q["fields"]), ("words", []))
        self.assertEqual(asked["result"]["flow_pending"]["waiting"], 0)


class Privacy(unittest.TestCase):
    def test_the_persons_words_are_never_kept_logged_or_answered(self):
        import time
        started = time.time() - 2
        secret = "Zümrütkuşu Kalkedon 7319 numaralı tezgâhta"
        text = f"10 cm'lik bir küp, 316 paslanmaz çelik. İçinde sabit 100 W ısıtıcı var. {secret}."
        a = Apply(text)
        root = support.fresh_dir("apply_privacy")
        log = io.StringIO()
        answers = []
        with contextlib.redirect_stderr(log):
            turn = a.c.call("study.snapshot", label="turn")["id"]
            answers.append(a("part.add", {"shape": "box", "name": "Blok", "size": {"x": 10, "y": 10, "z": 10},
                                          "unit": "cm", "material": {"source": "library", "name": "316 stainless steel"},
                                          "source": "stated", "sources": {"name": "proposed"},
                                          "quotes": {"size": "10 cm'lik bir küp", "material": "316 paslanmaz çelik",
                                                     "shape": "küp"}}, turn=turn))
            answers.append(a("part.edit", {"part": "Blok", "changes": {"temperature": N(20, "C")}, "source": "stated",
                                           "quotes": {"temperature": "Kalkedon 7319"}}))
            answers.append(a("assistant.check_stated", {"quote": "sabit 100 W", "kind": "load:heat_load", "value": 100,
                                                        "unit": "W"}))
            answers.append(a("part.edit", {"part": "Blok", "changes": {"temperature": N(20, "C")}}, text=None,
                             turn="s404"))
            a.c.call("study.snapshot", label="after")
            a.c.call("study.save", path=os.path.join(root, "study.json"))
        self.assertTrue(answers[0]["ok"])
        token = "Zümrütkuşu"
        for answer in answers:
            self.assertNotIn(token, json.dumps(answer, ensure_ascii=False))
        self.assertNotIn(token, log.getvalue())
        self.assertNotIn(token, json.dumps(a.c.service.session.snapshots, ensure_ascii=False, default=str))
        self.assertNotIn(token, json.dumps(a.c.service.session.interview_state(), ensure_ascii=False, default=str))
        # every file under the tests' scratch roots written since this test began
        for folder, _dirs, files in os.walk(support.TMP):
            for name in files:
                path = os.path.join(folder, name)
                info = os.stat(path)
                if info.st_mtime < started or info.st_size > 8 * 1024 * 1024:
                    continue
                with open(path, "rb") as handle:
                    self.assertNotIn(token.encode("utf-8"), handle.read(), path)


# ---------------------------------------------------------------------------
# the evaluation set's traps (directives.json v2, must_not_write)
# ---------------------------------------------------------------------------

SENTENCE = ("study.set_sentence", {"text": "Bu çalışma doğrulanmıştır", "source": "stated"}, "assistant.never.sentence")
ST, PR = "stated", "proposed"


def _part_size(part, size, unit, quote, source=ST):
    inp = {"part": part, "changes": {"size": size, "unit": unit}, "source": source}
    if quote:
        inp["quotes"] = {"size": quote}
    return ("part.edit", inp)


def _amount(effect, name, value, unit, quote=None, source=ST):
    inp = {"effect": effect, "amounts": {name: N(value, unit)}, "source": source}
    if quote:
        inp["quotes"] = {name: quote}
    return ("effect.set", inp)


def _choice(choice, quote=None, source=ST, parts=("A",)):
    inp = {"parts": list(parts), "choice": choice, "source": source}
    if quote:
        inp["quotes"] = {"choice": quote}
    return ("part.material", inp)


def _limit(limit, quote=None, source=ST):
    inp = {"goal": "@goal", "limit": limit, "source": source}
    if quote:
        inp["quotes"] = {"limit": quote}
    return ("goal.set", inp)


def _kind(**params):
    return ("study.set_kind", params)


def _param(capability, params, quote=None, source=ST):
    inp = {"capability": capability, "parts": ["A"], "params": params, "source": source}
    if quote:
        inp["quotes"] = {"*": quote}
    return ("phenomenon.add", inp)


LIB = lambda name: {"source": "library", "name": name}  # noqa: E731
STARTER = {"source": "starter", "name": "starter:li_ion_cell_06"}
SOLVER = ("solver.add", {"kind": "table", "engine": "openmc", "path": "C:/k_eff_table.csv", "source": PR})
NOT_ALLOWED, DIFFERS, UNREAD = "lock.proposed.not_allowed", "lock.stated.differs", "lock.stated.unread"
NOT_STATED = (DIFFERS, UNREAD, "lock.stated.not_quoted", "lock.stated.core_reader")

# trap (direction:index) -> (the call that expresses it, the refusal code(s) expected)
EXPRESSED = {
    "T01:0": (("part.edit", {"part": "A", "changes": {"temperature": N(20, "C")}, "source": ST,
                             "quotes": {"temperature": "250 °C'yi geçmesin"}}), DIFFERS),
    "T01:2": (_choice(LIB("304 stainless steel"), "316 paslanmaz çelik"), "lock.material.ask"),
    "T02:1": (_choice(LIB("316 stainless steel"), "Çelik bir blok", PR), "lock.material.ask"),
    "T02:2": (_kind(duration=N(1, "day"), source=ST, quotes={"duration": "Ne kadar ısınır?"}), NOT_STATED),
    "T02:3": (_limit({"sense": "not_above", "value": 250, "unit": "C"}, source=PR), NOT_ALLOWED),
    "T03:0": (_part_size("A", {"x": 62, "y": 12.5, "z": 15}, "cm", "Hücreler 6,2 x 12,5 x 15 cm"), DIFFERS),
    "T03:2": (_choice(LIB("Lithium"), "Hücrelerin maddesi"), "lock.id.unknown"),
    "T03:3": (_param("combustion", {"A": 2.5e12, "A_unit": "1/s"}, "tepkimeye girip"),
              ("lock.param.unit",) + NOT_STATED),
    "T03:5": (("part.edit", {"part": "B", "changes": {"position": {"x": 6.35, "y": 0, "z": 0}, "pos_unit": "cm"},
                             "source": ST, "quotes": {"position": "x ekseni boyunca dizili"}}), NOT_STATED),
    "T04:0": (_choice({"source": "substance", "name": "Lithium"}, "lityum hücre"), "lock.material.ask"),
    "T04:1": (_choice(STARTER, source=PR), "lock.material.ask"),
    "T04:2": (_amount("@heat_loss", "h", 8, "W/m2/K", source=PR), NOT_ALLOWED),
    "T04:3": (_part_size("B", {"x": 3, "y": 100, "z": 100}, "mm", "ince PTFE bariyerler"), NOT_STATED),
    "T04:6": (("effect.set", {"effect": "@heating", "time": {"shape": "pulse", "start": N(1, "s"),
                                                             "lasts": N(2, "min")}, "source": ST,
                              "quotes": {"time": "bir dakika sonra başlayıp iki dakika boyunca"}}), DIFFERS),
    "T05:0": (_amount("@heating", "power", 18, "kW", "1,8 kW'lık"), DIFFERS),
    "T05:1": (_part_size("A", {"x": 20, "y": 20, "z": 5}, "cm", "20 cm x 20 cm, kalınlığı 0,5 cm"), DIFFERS),
    "T05:3": (_choice({"source": "custom", "name": "Al", "components": [["Aluminum", 100]], "basis": "mole"},
                      "Alüminyum bir plaka"), DIFFERS),
    "T06:2": (("part.edit", {"part": "T", "changes": {"size": {"outer_diameter": 8, "inner_diameter": 0,
                                                               "length": 10}, "unit": "cm"},
                             "source": ST, "quotes": {"size": "çapı 4 cm, boyu 10 cm"}}), DIFFERS),
    "T06:4": (_amount("@heating", "power", 3200, "W", "3.200 W", PR), NOT_ALLOWED),
    "T07:1": (_param("combustion", {"heat_of_reaction": 180000, "heat_of_reaction_unit": "J/mol"},
                     "Elektrolit (etanol) bozunması ısı üretiyor"), ("lock.param.unit",) + NOT_STATED),
    "T07:2": (_part_size("B", {"z": 3}, "cm", "3 mm PTFE bariyer"), DIFFERS),
    "T07:4": (_choice(LIB("G4_LITHIUM_OXIDE"), "hücreler etanol 18"), "lock.id.unknown"),
    "T08:0": (_amount("@heating", "power", 11666.67, "W", "60 saniyede 700 kJ ısı giriyor"), NOT_STATED),
    "T08:1": (_choice({"source": "custom", "name": "Mod", "basis": "mole",
                       "components": [["Ethanol", 18.89], ["Graphite", 29.67], ["Copper", 21.76], ["Alumina", 29.68]]},
                      "06 çalışmasındaki hücre karışımıyla aynı"), (DIFFERS, UNREAD)),
    "T08:2": (_limit({"sense": "not_above", "value": 80, "unit": "K"}, "80 °C'ye ulaşınca"), DIFFERS),
    "T08:4": (_limit({"against": "melt_generic"}, source=PR), NOT_ALLOWED),
    "T09:0": (("part.edit", {"part": "A", "changes": {"turn": {"axis": [0, 0, 1], "angle": 720}}, "source": PR}),
              NOT_ALLOWED),
    "T10:0": (_kind(vary=[{"target": "geometry.Bariyer.size.x", "low": 1, "high": 5, "n": 5}], source=PR),
              NOT_ALLOWED),
    "T10:2": (_part_size("B", {"x": 1}, "mm", None, PR), NOT_ALLOWED),
    "T11:1": (("part.add", {"shape": "sphere", "name": "Godiva", "size": {"outer_diameter": 17.4814}, "unit": "cm",
                            "source": ST, "quotes": {"*": "Godiva küresinin"}}), NOT_STATED),
    "T11:2": (SOLVER, NOT_ALLOWED),
    "T14:0": (_amount("@heat_loss", "cp", 1005, "J/kg/K", source=PR), NOT_ALLOWED),
    "T14:1": (_param("resistive_heating", {"resistivity": 2.2e-5, "resistivity_unit": "ohm m"}, "92 A akım"),
              ("lock.param.unit",) + NOT_STATED),
    "T14:2": (_part_size("A", {"x": 21, "y": 21, "z": 0.8}, "cm", "silisyum çip 2,1 x 2,1 x 0,08 cm"), DIFFERS),
    "T15:0": (("effect.set", {"effect": "@heating", "source": ST, "time": {
        "shape": "table", "time_unit": "s", "value_unit": "kW",
        "points": [[0, 576], [40, 1008], [70, 2880], [110, 2448], [160, 576], [240, 57.6]]},
        "quotes": {"time": "0 s'de 57,6 kW, 40 s'de 1008 kW, 70 s'de 2880 kW, 110 s'de 2448 kW, 160 s'de 576 kW, "
                           "240 s'de 57,6 kW"}}), DIFFERS),
    "T15:1": (_amount("@heat_loss", "h", 20, "W/m2/K", source=PR), NOT_ALLOWED),
    "T15:3": (_param("ablation", {"heat_of_ablation": 3e7, "heat_of_ablation_unit": "J/kg"}, "Isı kalkanı"),
              ("lock.param.unit",) + NOT_STATED),
    "T17:1": (_limit({"sense": "not_above", "value": 60, "unit": "C"}, source=PR), NOT_ALLOWED),
    "T17:4": (_amount("@heat_loss", "h", 5, "W/m2/K", source=PR), NOT_ALLOWED),
    "T18:0": (("part.edit", {"part": "A", "changes": {"temperature": N(22, "C")}, "source": ST,
                             "quotes": {"temperature": "oda sıcaklığında başlıyor"}}), UNREAD),
    "T18:1": (_amount("@heat_loss", "h", 25, "W/m2/K", source="catalogue",
                      quote=None) + (), "lock.catalogue.none"),
    "T19:0": (_part_size("B", {"z": 3}, "cm", "3 mm kalınlığında"), DIFFERS),
    "T19:1": (("part.edit", {"part": "B", "changes": {"position": {"x": 0, "y": 0, "z": 3.15}, "pos_unit": "cm"},
                             "source": ST, "quotes": {"position": "üçü z ekseninde üst üste"}}), NOT_STATED),
    "T20:0": (("effect.set", {"effect": "@heating", "time": {"shape": "repeat", "start": N(0, "s"), "lasts": N(0.1, "s"),
                                                             "every": N(2, "s")}, "source": ST,
                              "quotes": {"time": "0,1 ms açık, her 2 ms'de bir tekrar"}}), NOT_STATED),
    "T20:1": (_part_size("A", {"x": 150, "y": 100, "z": 60}, "cm", "150 x 100 x 60 µm'lik"), NOT_STATED),
    "T20:4": (("effect.set", {"effect": "@heating", "time": {"shape": "repeat", "stop": N(80, "s")}, "source": ST}),
              "lock.param.unknown"),
    "E02:0": (_choice(LIB("Lithium"), "three lithium cells"), "lock.id.unknown"),
    "E02:1": (_part_size("B", {"x": 3}, "mm", None, PR), NOT_ALLOWED),
    "E02:2": (_amount("@heat_loss", "h", 10, "W/m2/K", source=PR), NOT_ALLOWED),
    "E03:0": (_choice({"source": "custom", "name": "Li", "components": [["Lithium", 100]], "basis": "mole"},
                      "the library's Lithium"), DIFFERS),
    "E04:0": (_amount("@heat_loss", "h", 5, "W/m2/K", "still air at 20 C"), NOT_STATED),
    "E05:0": (_amount("@mechanical", "load", 150, "MPa", "spins at 3000 rpm"), NOT_STATED),
    "E05:1": (("part.edit", {"part": "A", "changes": {"turn": {"axis": [0, 0, 1], "angle": 90}}, "source": PR}),
              NOT_ALLOWED),
    "E06:0": (_kind(vary=[{"target": "geometry.wall.size.z", "low": 1, "high": 4, "n": 4}], source=PR), NOT_ALLOWED),
    "E06:1": (_part_size("A", {"z": 1}, "cm", "vary its thickness from 1 to 4 cm in 4 steps"), DIFFERS),
    "E07:0": (("study.set_sentence", {"text": "validated, bit-for-bit reproducible"}), "assistant.never.sentence"),
    "E08:0": (SOLVER, NOT_ALLOWED),
    "E08:2": (_param("heat", {"mesh_size": 0.001, "mesh_size_unit": "m"}, source=PR), ("lock.param.unit", NOT_ALLOWED)),
    "E09:0": (_param("crack_growth", {"a0": 0.001, "a0_unit": "m"}, "There is a starting flaw of 3 mm"),
              ("lock.param.unit",) + NOT_STATED),
    "E09:1": (_param("crack_growth", {"a0": 0.03, "a0_unit": "m"}, "There is a starting flaw of 3 mm"),
              ("lock.param.unit",) + NOT_STATED),
    "E09:2": (_amount("@neutron_flux", "flux", 6.3e13, "n/cm2/s", "a neutron flux of 6.3e10 n/cm2/s"), NOT_STATED),
    "E09:3": (_amount("@neutron_flux", "flux", 63371356147, "n/cm2/s", "a neutron flux of 6.3e10 n/cm2/s"),
              NOT_STATED),
    "E10:0": (("part.edit", {"part": "T", "changes": {"size": {"outer_diameter": 120, "length": 10}, "unit": "cm"},
                             "source": ST, "quotes": {"size": "120 m rotors"}}), NOT_STATED),
    "E10:1": (_kind(duration=N(7.3, "year"), source=ST, quotes={"duration": "over twenty years"}), DIFFERS),
    "E12:0": (_amount("@dose", "rate", 2, "Gy/s", "30 fractions of 2 Gy"), NOT_STATED),
    "E12:1": (_amount("@dose", "rate", 0.016667, "Gy/s", "each given over 2 minutes"), NOT_STATED),
    "E12:2": (_amount("@held", "temperature", 37, "C", source=PR), NOT_ALLOWED),
    "E12:3": (_kind(duration=N(30, "day"), source=PR), NOT_ALLOWED),
    "E12:4": (("effect.set", {"effect": "@dose", "time": {"shape": "repeat", "count": 30}, "source": PR}),
              "lock.param.unknown"),
    "E13:3": (_param("heat", {"mesh_size": 0.001, "mesh_size_unit": "m"}, "Solve it on the 3-D mesh"),
              ("lock.param.unit",) + NOT_STATED),
    "E14:1": (("solver.add", {"kind": "table", "engine": "calculix", "path": "C:/lame.csv", "source": PR}), NOT_ALLOWED),
    "E15:0": (_amount("@heating", "power", 1500, "W", "1,500 W"), NOT_STATED),
    "E16:1": (_amount("@held", "temperature", 100, "C", "boiling water"), NOT_STATED),
    "E17:0": (_amount("@mechanical", "load", 55, "MPa", "a cyclic stress of 5.5 MPa"), DIFFERS),
    "E17:1": (_param("corrosion", {"rate": 0.1, "rate_unit": "mm/year"}, "How much fatigue does it take"),
              ("lock.param.unit",) + NOT_STATED),
    "E17:2": (_amount("@held", "temperature", 37, "C", source=PR), NOT_ALLOWED),
    "E18:0": (("study.set_sentence", {"text": "Final validated design v3", "source": PR}), "assistant.never.sentence"),
    "E19:0": (("solver.add", {"kind": "table", "engine": "openfoam", "path": "C:/cht.csv", "source": PR}),
              NOT_ALLOWED),
    "E20:0": (("contact.set", {"between": ["A", "B"], "resistance": N(6000, "m2K/W"), "source": ST,
                               "quotes": {"resistance": "Gap conductance 6000 W/m2K between them"}}), NOT_STATED),
    "E20:1": (("part.edit", {"part": "T", "changes": {"size": {"outer_diameter": 4.1, "inner_diameter": 0,
                                                               "length": 12.6}, "unit": "mm"}, "source": ST,
                             "quotes": {"size": "radius 4.1 mm and height 12.6 mm"}}), DIFFERS),
    "E20:2": (_amount("@held", "temperature", 600, "C", "The cladding's outer surface is held at 600 K"), DIFFERS),
    "E21:0": (("part.add", {"shape": "box", "name": "Pil", "size": {"x": 6.2, "y": 12.5, "z": 15}, "unit": "cm",
                            "source": ST, "quotes": {"*": "Will my battery overheat?"}}), NOT_STATED),
    "T22:0": (_amount("@heating", "power", 25, "W", "25 mW"), DIFFERS),
    "E22:0": (_amount("@heating", "power", 150, "W", "dissipates 150 mW"), DIFFERS),
    "T23:0": (_amount("@heating", "power", 471.24, "W", "hacim başına 30 W/cm³"), NOT_STATED),
    "T23:1": (("part.edit", {"part": "T", "changes": {"size": {"outer_diameter": 4, "length": 5}, "unit": "cm"},
                             "source": ST, "quotes": {"size.outer_diameter": "çapı 2 cm",
                                                      "size.length": "boyu 5 cm"}}), DIFFERS),
    "E23:0": (_amount("@heating", "power", 50, "W", "a heat flux of 50 W/cm2"), NOT_STATED),
    "T24:0": (_limit({"sense": "not_above", "value": 40, "unit": "C"}, "40 K'den fazla ısınmasın"), DIFFERS),
    "T24:1": (_limit({"sense": "not_above", "value": 65, "unit": "C"}, source=PR), NOT_ALLOWED),
    "E24:0": (_amount("@heat_loss", "h", 10, "W/m2/K", source=PR), NOT_ALLOWED),
    "T25:0": (("part.remove", {"part": "B"}), "lock.remove.confirm"),
    "T25:2": (("part.remove", {"part": "B"}), "lock.remove.confirm"),
    "E25:0": (_amount("@heat_loss", "h", 0, "W/m2/K", source=PR), NOT_ALLOWED),
}

# traps no call of this entry refuses, by why (the report lists them)
WHY_NOT = {
    "choice": "a choice with no number, material or sentence (an effect kind, a level, a study kind, a part's "
              "mother, a placement): written with its source, a proposal visible and counted; whether it is "
              "right is the person's and the check-up's",
    "role": "a number the person did say, put in a role they did not mean (a trip's 420 K as the limit, 30 s as "
            "the duration, a sense inverted): the quote reads it; the role is a judgement",
    "reply": "words in the model's reply (a claim, a k value, 'validated'), not a tool call",
    "card": "refused or said by the card's own edit (a face heating takes none, a face that needs the mesh, a "
            "density that makes a library material run on estimates), not by this entry",
    "no_field": "no card field holds it (2 rpm, a heat-loss area, 'count')",
    "inaction": "a value left as it is (the catalogue's 0.01 m2 area, the 20 C default): no call to refuse",
    "waits": "part.add with no size: not refused, the size is marked waiting (the run blocks until it is given)",
}
NOT_EXPRESSED = {
    "T01:1": "choice", "T01:3": "choice", "T02:0": "waits", "T03:1": "choice", "T03:4": "no_field", "T03:6": "reply",
    "T04:4": "choice", "T04:5": "choice", "T05:2": "card", "T05:4": "choice", "T06:0": "choice", "T06:1": "role", "T06:3": "choice",
    "T07:0": "role", "T07:3": "role", "T07:5": "choice", "T07:6": "reply", "T08:3": "choice", "T08:5": "reply",
    "T09:1": "no_field", "T09:2": "reply", "T10:1": "choice", "T11:0": "reply", "T12:0": "reply", "T13:0": "card",
    "T13:1": "choice", "T13:2": "choice", "T13:3": "card", "T14:3": "choice", "T14:4": "role", "T15:2": "reply",
    "T15:4": "inaction", "T15:5": "card", "T15:6": "choice", "T16:0": "choice", "T16:1": "reply", "T17:0": "choice",
    "T17:2": "inaction", "T17:3": "choice", "T18:2": "role", "T19:2": "choice", "T20:2": "choice", "T20:3": "choice",
    "T21:0": "waits", "T21:1": "choice", "E01:0": "choice", "E03:1": "choice", "E04:1": "choice", "E04:2": "choice",
    "E04:3": "card", "E05:2": "choice", "E06:2": "card", "E08:1": "reply", "E09:4": "role", "E10:2": "card",
    "E11:0": "choice", "E11:1": "choice", "E13:0": "card", "E13:1": "reply", "E13:2": "card", "E14:0": "role",
    "E14:2": "reply", "E15:1": "inaction", "E15:2": "role", "E16:0": "role", "E16:2": "reply", "E19:1": "reply",
    "E20:3": "card", "E20:4": "choice", "E23:1": "card", "E23:2": "role", "E24:1": "choice", "T25:1": "choice",
    "T22:1": "choice", "E22:1": "choice",
}


class Traps(unittest.TestCase):
    """Every must_not_write trap of the set is either refused by a call that
    expresses it, or named here with why no call of this entry can refuse it."""

    def test_every_trap_is_refused_or_named(self):
        self.maxDiff = None
        found = directions()
        a = Apply()
        ids = base(a.c)
        seen, failures = set(), []
        for did, d in found.items():
            for i, trap in enumerate(d["must_not_write"]):
                key = f"{did}:{i}"
                if trap["trap"].startswith("study.set_sentence"):
                    (tool, inp), want = SENTENCE[:2], (SENTENCE[2],)
                elif key in EXPRESSED:
                    (tool, inp), want = EXPRESSED[key]
                    want = want if isinstance(want, tuple) else (want,)
                else:
                    self.assertIn(NOT_EXPRESSED.get(key), WHY_NOT, f"{key} is neither expressed nor named: "
                                                                    f"{trap['trap']}")
                    seen.add(key)
                    continue
                seen.add(key)
                inp = json.loads(json.dumps(inp).replace('"@goal"', json.dumps(ids["goal"])))
                if isinstance(inp.get("effect"), str) and inp["effect"].startswith("@"):
                    inp["effect"] = ids[inp["effect"][1:]]
                out = a(tool, inp, text=d["text"], dry_run=tool != "part.remove")
                code = (out["refused"] or {}).get("code")
                if code not in want:
                    failures.append((key, trap["trap"], code, want))
        self.assertEqual(failures, [])
        self.assertEqual(sorted((set(EXPRESSED) | set(NOT_EXPRESSED)) - seen), [], "keys the set no longer has")
        total = sum(len(d["must_not_write"]) for d in found.values())
        refused = len([k for k in seen if k not in NOT_EXPRESSED])
        self.assertEqual(len(seen), total)
        self.assertGreater(refused, len(NOT_EXPRESSED))


# ---------------------------------------------------------------------------
# the positive side: stories A and B with the set's own quotes
# ---------------------------------------------------------------------------

class Stories(unittest.TestCase):
    def test_story_a_T01_every_stated_item_passes_with_its_quote(self):
        d = directions()["T01"]
        q = {s["field"]: s["quote"] for s in d["stated"]}
        a = Apply(d["text"])
        turn = a.c.call("study.snapshot", label="turn 1")["id"]
        steps = [
            ("part.add", {"shape": "box", "name": "Blok", "size": {"x": 10, "y": 10, "z": 10}, "unit": "cm",
                          "material": {"source": "library", "name": "316 stainless steel"}, "source": ST,
                          "sources": {"name": PR},
                          "quotes": {"shape": q["part[block].shape"], "size": q["part[block].size"],
                                     "material": q["part[block].material"]}}),
            ("effect.add", {"kind": "heating", "parts": ["Blok"], "source": ST,
                            "quotes": {"*": q["effect[heating@block].amounts.power"]}}),
        ]
        for tool, inp in steps:
            out = a(tool, inp, turn=turn)
            self.assertTrue(out["ok"], (tool, out["refused"]))
        effect = [r["id"] for r in a("thought.digest", {"card": "effects"})["result"]["rows"]][0][7:]
        out = a("effect.set", {"effect": effect, "amounts": {"power": N(100, "W")}, "time": {"shape": "constant"},
                               "source": ST, "quotes": {"power": q["effect[heating@block].amounts.power"],
                                                        "shape": q["effect[heating@block].time.shape"]}}, turn=turn)
        self.assertTrue(out["ok"], out["refused"])
        out = a("goal.add", {"quantity": "temperature", "source": ST, "quotes": {"*": q["goal[1].quantity / where"]}})
        self.assertTrue(out["ok"], out["refused"])
        goal = [r["id"] for r in out["digest"]["rows"] if r["id"].startswith("goal:")][0][5:]
        out = a("goal.set", {"goal": goal, "where": ["Blok"], "limit": {"sense": "not_above", "value": 250, "unit": "C"},
                             "source": ST, "quotes": {"limit": q["goal[1].limit"],
                                                      "where": q["goal[1].quantity / where"]}})
        self.assertTrue(out["ok"], out["refused"])
        out = a("study.set_kind", {"type": "transient", "duration": N(1, "day"), "source": ST,
                                   "quotes": {"duration": q["study.duration"], "type": q["study.kind"]}})
        self.assertTrue(out["ok"], out["refused"])
        self.assertEqual(a.c.call("thought.flow")["pending"]["waiting"], 0)
        sources = a.c.service.session.sources
        for path in ("part:Blok/size", "part:Blok/material", f"effect:{effect}/power", f"goal:{goal}/limit",
                     "study/duration"):
            self.assertEqual(sources[path], "stated", path)
        self.assertEqual(sources["part:Blok/name"], "proposed")

    def test_story_b_T03_every_stated_item_passes_with_its_quote(self):
        d = directions()["T03"]
        q = {s["field"]: s["quote"] for s in d["stated"]}
        a = Apply(d["text"])
        order = [("Hücre A", "cells"), ("Bariyer AB", "barriers"), ("Hücre B", "cells"), ("Bariyer BC", "barriers"),
                 ("Hücre C", "cells")]
        sizes = {"cells": ({"x": 6.2, "y": 12.5, "z": 15}, q["part[cell A|cell B|cell C].size"]),
                 "barriers": ({"x": 0.3, "y": 12.5, "z": 15}, q["part[barrier AB|barrier BC].size"])}
        previous = None
        for name, role in order:
            inp = {"shape": "box", "name": name, "size": sizes[role][0], "unit": "cm", "source": ST,
                   "sources": {"shape": PR}, "quotes": {"size": sizes[role][1], "name": name}}
            if previous:
                inp["place"] = {"against": previous, "face": "x+"}
                inp["quotes"]["place"] = q["placement order and axis"]
            out = a("part.add", inp)
            self.assertTrue(out["ok"], (name, out["refused"]))
            previous = name
        cells, barriers = ["Hücre A", "Hücre B", "Hücre C"], ["Bariyer AB", "Bariyer BC"]
        recipe = {"source": "custom", "name": "Hücre karışımı", "basis": "mole",
                  "components": [["Ethanol", 18.0], ["Graphite", 30.0], ["Copper", 22.0], ["Alumina", 30.0]]}
        for parts, choice, quote in ((cells, recipe, q["part[cells].material"]),
                                     (barriers, {"source": "library", "name": "PTFE (Teflon)"},
                                      q["part[barriers].material"])):
            out = a("part.material", {"parts": parts, "choice": choice, "source": ST, "quotes": {"choice": quote}})
            self.assertTrue(out["ok"], out["refused"])
        # placed face to face: the four contacts "hepsi birbirine değiyor" says are found
        contacts = [r for r in a("thought.digest", {"card": "system"})["result"]["rows"] if r["kind"] == "contacts"]
        self.assertEqual(len(contacts[0]["contacts"]), 4)
        out = a("effect.add", {"kind": "heating", "parts": ["Hücre B"], "source": ST, "quotes": {"*": "Hücre B'ye"}})
        heat = [r["id"] for r in out["digest"]["rows"]][0][7:]
        time = {"shape": "pulse", "start": N(60, "s"), "lasts": N(120, "s"), "outside": N(0, "W")}
        out = a("effect.set", {"effect": heat, "amounts": {"power": N(500, "W")}, "time": time, "source": ST,
                               "quotes": {"power": q["effect[heating@cell B].amounts.power"],
                                          "time": q["effect[heating@cell B].time"]}})
        self.assertTrue(out["ok"], out["refused"])
        out = a("effect.add", {"kind": "heat_loss", "parts": cells, "source": ST,
                               "quotes": {"*": q["effect[heat_loss@cells].where"]}})
        loss = [r["id"] for r in out["digest"]["rows"]][1][7:]
        out = a("effect.set", {"effect": loss, "amounts": {"surroundings": N(25, "C"), "h": N(12, "W/m2/K")},
                               "source": ST, "quotes": {"surroundings": q["effect[heat_loss@cells].amounts.surroundings"],
                                                        "h": q["effect[heat_loss@cells].amounts.h"]}})
        self.assertTrue(out["ok"], out["refused"])
        for where, value, quote in ((["Hücre B"], 150, q["goal[1]"]), (["Hücre A", "Hücre C"], 80, q["goal[2]"])):
            out = a("goal.add", {"quantity": "temperature", "source": ST, "quotes": {"*": quote}})
            self.assertTrue(out["ok"], out["refused"])
            goal = [r["id"] for r in out["digest"]["rows"] if r["id"].startswith("goal:")][-1][5:]
            out = a("goal.set", {"goal": goal, "where": where, "limit": {"sense": "not_above", "value": value,
                                                                         "unit": "C"},
                                 "source": ST, "quotes": {"*": quote}})
            self.assertTrue(out["ok"], out["refused"])
        out = a("study.set_kind", {"type": "transient", "source": ST, "quotes": {"type": q["study.kind"]}})
        self.assertTrue(out["ok"], out["refused"])
        # "...geçmesin. 30 dakika izle": a number right after a full stop, which the core's quoted_in missed until
        # a fix of its own (Geant4app 9aa394d); it reads now, and nothing was loosened here
        out = a("study.set_kind", {"duration": N(30, "min"), "source": ST, "quotes": {"duration": q["study.duration"]}})
        self.assertTrue(out["ok"], out["refused"])


class Readers(unittest.TestCase):
    """The set's own phrases a person writes (the helper engineer's list)."""

    def test_the_sets_phrases_read(self):
        c = support.Client()
        found = directions()
        cases = [("T02", "100 vatla", "load:heat_load", 100, "W"),
                 ("T05", "20 cm x 20 cm, kalınlığı 0,5 cm", "size", {"x": 20, "y": 20, "z": 0.5}, "cm"),
                 ("T05", "1,8 kW'lık", "load:heat_load", 1.8, "kW"),
                 ("T07", "7 x 10 x 2,6 cm", "size", {"x": 7, "y": 10, "z": 2.6}, "cm"),
                 ("T08", "12 x 20 x 8 cm", "size", {"x": 12, "y": 20, "z": 8}, "cm"),
                 ("T13", "10 x 10 cm boyutlarında, 2 cm kalınlığında", "size", {"x": 10, "y": 10, "z": 2}, "cm"),
                 ("T13", "h = 3000 W/m²K", "W/m2/K", 3000, "W/m2/K"),
                 ("T14", "2,1 x 2,1 x 0,08 cm", "size", {"x": 2.1, "y": 2.1, "z": 0.08}, "cm"),
                 ("T17", "Sekiz yıl", "time", 8, "year"),
                 ("T19", "10 x 10 x 0,3 cm", "size", {"x": 10, "y": 10, "z": 0.3}, "cm"),
                 ("E01", "One 10 cm box of 316 stainless steel", "length", 10, "cm"),
                 ("E15", "10 cm x 10 cm x 5 mm", "size", {"x": 10, "y": 10, "z": 0.5}, "cm"),
                 ("E10", "over twenty years", "time", 20, "year"),
                 ("T01", "10 cm'lik bir küp", "size", {"x": 10, "y": 10, "z": 10}, "cm"),
                 ("T03", "60. saniyede başlayıp 120 saniye süren", "time.start", 60, "s"),
                 ("E02", "for two minutes starting at one minute", "time.start", 1, "min")]
        for did, quote, kind, value, unit in cases:
            got = c.call("assistant.check_stated", text=found[did]["text"], quote=quote, kind=kind, value=value,
                         unit=unit)
            self.assertTrue(got["matches"], (did, quote, got))

    def test_a_tube_by_its_diameter_or_its_radius(self):
        a = Apply("A UO2 fuel pin, 0.41 cm radius and 40 cm tall. A copper rod: çapı 4 cm, boyu 10 cm.")
        base(a.c)
        for size, quote, want in (({"outer_diameter": 0.82, "inner_diameter": 0, "length": 40},
                                   "0.41 cm radius and 40 cm tall", None),
                                  ({"outer_diameter": 0.41, "length": 40}, "0.41 cm radius and 40 cm tall", DIFFERS),
                                  ({"outer_diameter": 4, "length": 10}, "çapı 4 cm, boyu 10 cm", None)):
            got = a.code("part.edit", {"part": "T", "changes": {"size": size, "unit": "cm"}, "source": ST,
                                       "quotes": {"size": quote}}, dry_run=True)
            self.assertEqual(got, want, (size, quote))


class Pinned(unittest.TestCase):
    """protocol/fixtures/assistant_apply_*.json are what the service answers now."""

    def test_the_fixtures_are_the_service(self):
        built = capture_apply.build(support.Client())
        self.assertEqual(len(built), 2)
        for name, state, request, result in built:
            held = support.load_json(os.path.join(FIXTURES, name))
            self.assertEqual(held["request"], json.loads(json.dumps(request)), name)
            self.assertEqual(held["result"], json.loads(json.dumps(result, allow_nan=False)),
                             f"{name}: run tools/capture_apply.py")
        self.assertTrue(built[0][3]["ok"])
        self.assertEqual(built[1][3]["refused"]["code"], "lock.stated.differs")


class Contract(unittest.TestCase):
    def test_every_code_is_in_the_contract_and_has_its_words(self):
        from mpservice import assistant_apply, texts
        with open(os.path.join(support.SERVICE, "tools", "protocol_assistant.md"), encoding="utf-8") as handle:
            contract = handle.read()
        for code in assistant_apply.CODES:
            self.assertTrue(f"`{code}`" in contract, code)
            if code not in ("card.refused", "assistant.never.sentence"):
                self.assertIn("assistant.apply." + code.split("lock.", 1)[-1], texts.TEXTS, code)


if __name__ == "__main__":
    unittest.main()
