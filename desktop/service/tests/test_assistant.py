"""The assistant's ground: privacy of fault logs, every
thought edit's `source`/`sources`/`dry_run` and parameter refusals, stable
solver ids, source marks, placement against a face, the turn's snapshots,
the check-up, the digest, search, the stated and material checks, the tools
generated from the edits' own table, and the review's three findings."""

import json
import os
import unittest
from unittest import mock

import support


def box(c, name="Kutu", **extra):
    params = dict(shape="box", name=name, size={"x": 10, "y": 10, "z": 10}, unit="cm",
                  material={"source": "library", "name": "316 stainless steel"})
    params.update(extra)
    return c.call("part.add", **params)


def row(reply, rid):
    return [r for r in reply["card"]["rows"] if r["id"] == rid][0]


class Privacy(unittest.TestCase):
    def test_a_fault_is_said_without_its_message(self):
        from mpservice import core, geometry, rpc
        try:
            raise ValueError("Hücre karışımı 1,5 kW secret words")
        except ValueError as error:
            said = core.fault(error)
            line = core.fault_line(error)
        self.assertEqual(said["type"], "ValueError")
        self.assertNotIn("secret", json.dumps(said) + line)
        service = rpc.Service()
        with mock.patch.object(geometry, "scene", side_effect=RuntimeError("Gizli cümle")):
            response = rpc.handle(service, {"jsonrpc": "2.0", "id": 1, "method": "geometry.scene", "params": {}})
        self.assertEqual(response["error"]["code"], -32603)
        self.assertNotIn("Gizli", json.dumps(response))


class EveryEdit(unittest.TestCase):
    def test_wrong_and_missing_names_are_refusals_and_dry_run_is_everywhere(self):
        c = support.Client()
        c.call("study.new")
        box(c)
        wrong = c.raw("effect.add", kind="heating", part=["Kutu"])
        self.assertNotIn("error", wrong)
        self.assertEqual(wrong["result"]["refused"]["text"]["key"], "thought.param.unknown")
        missing = c.raw("effect.set")
        self.assertEqual(missing["result"]["refused"]["text"]["key"], "thought.param.missing")
        dry = c.call("effect.add", kind="heating", parts=["Kutu"], dry_run=True)
        self.assertTrue(dry["dry_run"])
        self.assertEqual(c.call("thought.card", card="effects")["card"]["rows"], [])
        never = c.call("study.set_sentence", text="Uydurma", source="stated")
        self.assertEqual(never["refused"]["code"], "assistant_never")
        bad = c.call("part.edit", part="Kutu", changes={"size": {"x": 5}}, source="guessed")
        self.assertEqual(bad["refused"]["text"]["key"], "assistant.source.unknown")

    def test_solver_rows_have_stable_ids_and_old_ids_still_open(self):
        c = support.Client()
        c.call("study.new")
        box(c)
        e = c.call("effect.add", kind="heating")["card"]["open"]["row"][7:]
        c.call("effect.set", effect=e, amounts={"power": {"value": 100, "unit": "W"}})
        c.call("goal.add", quantity="temperature")
        card = c.call("thought.card", card="model")["card"]
        heat = [r for r in card["rows"] if r["kind"] == "solver"][0]
        self.assertEqual(heat["id"], "solver:heat")
        old = f"solver:heat#{heat['domain']}"
        opened = c.call("thought.card", card="model", open={"row": old})
        self.assertIsNotNone(row(opened, "solver:heat")["form"])


class Marks(unittest.TestCase):
    def test_person_assistant_proposal_confirm_and_the_file(self):
        c = support.Client()
        c.call("study.new")
        box(c, temperature={"value": 20, "unit": "C"}, source="stated", sources={"temperature": "proposed"})
        opened = c.call("thought.card", card="system", open={"row": "part:Kutu"})
        fields = {f["id"]: f for s in row(opened, "part:Kutu")["form"]["sections"] for f in s["fields"]}
        self.assertEqual((fields["size"]["source"], fields["temperature"]["source"]), ("stated", "proposed"))
        self.assertEqual(row(opened, "part:Kutu")["marks"]["action"], "proposed")
        self.assertEqual(opened["flow"]["pending"], {"confirm": 1, "confirm_fields": 1, "waiting": 0})
        confirmed = c.call("study.confirm", all=True)
        self.assertEqual(confirmed["confirmed"], ["part:Kutu/temperature"])
        typed = c.call("part.edit", part="Kutu", changes={"temperature": {"value": 20, "unit": "C"}},
                       open={"row": "part:Kutu"})
        fields = {f["id"]: f for s in row(typed, "part:Kutu")["form"]["sections"] for f in s["fields"]}
        self.assertEqual(fields["temperature"]["source"], "stated")
        self.assertFalse(fields["temperature"]["assumed"], "a stated 20 C is not 'assumed' (review b)")
        path = os.path.join(support.fresh_dir("assistant_marks"), "s.json")
        c.call("part.edit", part="Kutu", changes={"name": "Blok"})
        c.call("study.save", path=path)
        with open(path, encoding="utf-8") as handle:
            held = json.load(handle)["multiphysics_desktop"]["sources"]
        self.assertEqual(held["part:Blok/temperature"], "stated")
        self.assertTrue(all(v in ("stated", "catalogue", "proposed", "confirmed", "default", "waiting")
                            for v in held.values()))

    def test_waiting_blocks_the_run_and_hangs_on_contacts(self):
        c = support.Client()
        c.call("study.new")
        box(c, name="A")
        c.call("part.add", shape="box", name="B", place={"against": "A", "face": "x+"},
               material={"source": "library", "name": "316 stainless steel"}, source="stated")
        asked = c.call("assistant.ask", questions=[{"fields": ["part:B/size"], "prompt": "B?"}])
        self.assertEqual((asked["questions"][0]["kind"], asked["questions"][0]["unit"]), ("size", "cm"))
        system = c.call("thought.card", card="system")["card"]
        self.assertEqual(row({"card": system}, "part:B")["line"]["key"], "part.line.waiting")
        contacts = row({"card": system}, "contacts")
        self.assertTrue(all(x["waiting"] for x in contacts["contacts"]))
        e = c.call("effect.add", kind="heating", parts=["A"])["card"]["open"]["row"][7:]
        c.call("effect.set", effect=e, amounts={"power": {"value": 10, "unit": "W"}})
        c.call("goal.add", quantity="temperature")
        verdict = c.call("thought.card", card="model")["card"]["verdict"]
        self.assertFalse(verdict["can_run"])
        self.assertEqual(verdict["reasons"][0]["kind"], "waiting")
        c.call("part.edit", part="B", changes={"size": {"x": 2, "y": 10, "z": 10}})
        self.assertEqual(c.call("thought.flow")["pending"]["waiting"], 0)


class Placement(unittest.TestCase):
    def test_lean_on_a_face_and_follow_the_neighbour(self):
        c = support.Client()
        c.call("study.new")
        box(c, name="A")
        placed = c.call("part.add", shape="box", name="B", size={"x": 0.3, "y": 10, "z": 10}, unit="cm",
                        material={"source": "library", "name": "PTFE (Teflon)"}, place={"against": "A", "face": "x+"})
        self.assertNotIn("refused", placed)
        contacts = row(c.call("thought.card", card="system"), "contacts")["contacts"]
        self.assertIn(["A", "B"], [sorted(x["between"]) for x in contacts])
        c.call("part.edit", part="A", changes={"size": {"x": 20, "y": 10, "z": 10}})
        bodies = {b["name"]: b for b in c.call("geometry.scene")["bodies"]}
        self.assertAlmostEqual(bodies["B"]["centre_m"][0], 0.1 + 0.0015, places=12)
        c.call("part.add", shape="sphere", name="S", place={"against": "A", "face": "x-"})
        refused = c.call("part.add", shape="sphere", name="T", place={"against": "A", "face": "x-"})
        self.assertEqual(refused["refused"]["text"]["key"], "part.place.not_flat")


class Turn(unittest.TestCase):
    def test_snapshot_summary_restore(self):
        c = support.Client()
        c.call("study.new")
        s = c.call("study.snapshot", label="turn 1")
        box(c, name="A", source="stated")
        summary = c.call("study.snapshot_summary", id=s["id"])
        self.assertEqual(summary["cards"]["system"]["added"], ["part:A"])
        self.assertEqual(summary["rail"]["system"], 1)
        c.call("study.restore", id=s["id"])
        self.assertEqual(c.call("geometry.scene")["bodies"], [])


class Checkup(unittest.TestCase):
    def test_findings_blocks_first(self):
        c = support.Client()
        c.call("study.new")
        box(c, name="A")
        box(c, name="B", position={"x": 10.03, "y": 0, "z": 0})
        c.call("part.add", shape="box", name="C", position={"x": 40, "y": 0, "z": 0})
        found = c.call("study.checkup")
        ids = [f["id"] for f in found["findings"]]
        self.assertTrue(any(i.startswith("near:A") for i in ids), ids)
        self.assertIn("default:size:C", ids)
        severities = [f["severity"] for f in found["findings"]]
        self.assertEqual(severities, sorted(severities, key=["blocks", "confirm", "attention"].index))
        self.assertEqual(found["findings"][0]["row"], "part:C", "a part with no material blocks, said first")


class Reads(unittest.TestCase):
    def test_digest_search_tools(self):
        c = support.Client()
        c.call("study.new")
        box(c)
        digest = c.call("thought.digest", card="system")
        self.assertLess(len(json.dumps(digest)), 2500)
        self.assertEqual([r["id"] for r in digest["rows"]], ["part:Kutu"])
        self.assertEqual(c.call("catalog.search", kind="material", query="teflon")["results"][0]["id"], "PTFE (Teflon)")
        self.assertIn("transient", [r["id"] for r in c.call("catalog.search", kind="study_kind", query="")["results"]])
        tools = c.call("assistant.tools")
        from mpservice import assistant, rpc
        for tool in tools["tools"]:
            if tool["name"] in assistant.EDIT_PARAMS:
                fn = getattr(rpc.Service, rpc.METHODS[tool["name"]])
                import inspect
                params = inspect.signature(fn).parameters
                names = {k for k, p in params.items() if p.kind is not p.VAR_KEYWORD} - {"self"}
                if any(p.kind is p.VAR_KEYWORD for p in params.values()):
                    # a Python keyword taken through **: part.add_combined's `with` (rpc._edit_params lets it in)
                    names |= {"with"} if tool["name"] == "part.add_combined" else set()
                # what only assistant.apply reads (quotes, catalogue...): the edit never sees it
                apply_only = set(assistant.APPLY_ONLY["*"]) | set(assistant.APPLY_ONLY.get(tool["name"], ()))
                declared = set(tool["input_schema"]["properties"]) - {"source", "sources", "dry_run", "open"} - apply_only
                self.assertTrue(declared <= names, (tool["name"], declared - names))
                self.assertFalse(tool["input_schema"]["additionalProperties"])

    def test_the_stated_reader(self):
        c = support.Client()
        tr = "Ortadaki bir dakika sonra iki dakika boyunca 500 W ısınıyor. Yarım saatte geçer mi? 6,2 x 12,5 x 15 cm."
        en = "It gets 3.200 W for half an hour."
        check = lambda text, quote, kind, value, unit: c.call(  # noqa: E731
            "assistant.check_stated", text=text, quote=quote, kind=kind, value=value, unit=unit)
        self.assertTrue(check(tr, "bir dakika sonra", "time.start", 60, "s")["matches"])
        self.assertTrue(check(tr, "iki dakika boyunca", "time.lasts", 2, "min")["matches"])
        self.assertTrue(check(tr, "Yarım saatte", "time", 30, "min")["matches"])
        self.assertTrue(check(en, "half an hour", "time", 1800, "s")["matches"])
        self.assertIsNone(check(en, "3.200 W", "load:heat_load", 3200, "W")["read"], "ambiguous: refused")
        self.assertTrue(check(tr, "6,2 x 12,5 x 15 cm", "size", {"x": 6.2, "y": 12.5, "z": 15}, "cm")["matches"])
        self.assertFalse(check(tr, "15 bar", "load:ambient_pressure", 15, "bar")["quoted"])

    def test_the_material_check(self):
        c = support.Client()
        text = "üç lityum hücre, ince PTFE bariyer, PTFE'den bir kapak, çelik bir blok, 316 paslanmaz çelik bir boru"
        get = lambda quote: c.call("assistant.check_material", text=text, quote=quote)  # noqa: E731
        # no library material; the desktop's starter is offered first, never stated (decision on item 13)
        cell = get("lityum hücre")
        self.assertEqual((cell["status"], cell["why"], cell["candidates"]),
                         ("ask", "starter_offered", ["starter:li_ion_cell_06"]))
        self.assertEqual(get("PTFE bariyer")["why"], "modifier")
        self.assertEqual(get("PTFE'den")["status"], "stated")
        self.assertEqual(get("çelik")["why"], "several")
        self.assertEqual(get("316 paslanmaz çelik")["why"], "modifier", "'... çelik bir boru': a kind of pipe")
        alone = c.call("assistant.check_material", text="Boru: 316 paslanmaz çelik.", quote="316 paslanmaz çelik")
        self.assertEqual((alone["status"], alone["material_id"]), ("stated", "316 stainless steel"))


class Review(unittest.TestCase):
    def test_water_cp_is_a_default_and_the_loss_area_is_one_rule(self):
        from mpservice import effects as fx
        c = support.Client()
        c.call("study.new")
        box(c, name="A")
        box(c, name="B", place={"against": "A", "face": "x+"})
        box(c, name="C", place={"against": "B", "face": "x+"})
        e = c.call("effect.add", kind="fluid_cooling", parts=["A"])["card"]["open"]["row"]
        opened = c.call("thought.card", card="effects", open={"row": e})
        cp = [f for s in row(opened, e)["form"]["sections"] for f in s["fields"] if f["id"] == "cp"][0]
        self.assertEqual((cp["source"], cp["help"]["key"]), ("default", "effect.amount.cp.water"))
        session = c.service.session
        side = 0.1 * 0.1
        self.assertAlmostEqual(fx.free_area(session, "B"), 6 * side - 2 * side, places=9)
        self.assertAlmostEqual(fx.face_area(session, "A", "x-"), side, places=9)
        loss = c.call("effect.add", kind="heat_loss", parts=["B"])["card"]["open"]["row"][7:]
        c.call("effect.set", effect=loss, amounts={"surroundings": {"value": 25, "unit": "C"},
                                                   "h": {"value": 10, "unit": "W/m2/K"}})
        domains = [d for d in c.call("study.get")["study"]["domains"] if d["capability"] == "radiative_exchange"]
        self.assertAlmostEqual(domains[0]["params"]["area"], 4 * side, places=9)


if __name__ == "__main__":
    unittest.main()
