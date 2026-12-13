"""The mockups' two stories, driven through the thought-card methods
the way the app drives them: each `story_*` yields
(fixture name, story, state, request, reply). `capture_thought.py` writes
them to protocol/fixtures/thought_*.json; tests/test_thought.py builds them
again and holds the service to the files.

Story A (novice): one 10 cm box of 316 stainless steel, 100 W constant,
insulated, "How much does the block heat up in a day?", temperature in the
box with a 250 C limit, one day.
Story B (expert): a five-part pack along x (cells 6.2 x 12.5 x 15 cm,
barriers 0.3 cm), the cells of shipped 06_battery_runaway's own recipe, the
barriers PTFE; 500 W on Hücre B as a pulse 60-180 s; heat loss to 25 C at
12 W/m2K on the three cells; two goals; 30 minutes.
"""

CELL_RECIPE = {"source": "custom", "name": "Li-ion cell mix",
               "components": [["Ethanol", 18.0], ["Graphite", 30.0], ["Copper", 22.0], ["Alumina", 30.0]],
               "basis": "mole"}
PARTS_B = [("Hücre A", 6.2), ("Bariyer AB", 0.3), ("Hücre B", 6.2), ("Bariyer BC", 0.3), ("Hücre C", 6.2)]


FIXED_DISK = {"path": "runs", "free_bytes": 120500000000, "total_bytes": 512000000000, "drive": "C:"}


class Recorder:
    def __init__(self, client):
        self.client = client

    def call(self, method, **params):
        return self.client.call(method, **params)

    def state(self, name, story, state, method, **params):
        # the free space where runs are written changes from one minute to the
        # next: a fixture holds a fixed one (the model card's folder chip)
        from unittest import mock
        from mpservice import runs
        with mock.patch.object(runs, "free_disk", lambda path: dict(FIXED_DISK)):
            reply = self.client.call(method, **params)
        return (name, story, state, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, reply)


def _effect(reply, kind, last=False):
    rows = [r for r in reply["card"]["rows"] if r.get("effect", {}).get("kind") == kind]
    return (rows[-1] if last else rows[0])["effect"]["id"]


def story_a(client):
    r = Recorder(client)
    r.call("study.new")
    r.call("part.add", shape="box", name="Kutu 1", size={"x": 10, "y": 10, "z": 10}, unit="cm",
           material={"source": "library", "name": "316 stainless steel"})
    yield r.state("thought_A_1_system.json", "A", "System, the part closed to one line (the novice's view)",
                  "thought.card", card="system")
    yield r.state("thought_A_1_system_open_part.json", "A", "System, the part row open in place",
                  "thought.card", card="system", open={"row": "part:Kutu 1"})
    e1 = _effect(r.call("effect.add", kind="heating"), "heating")
    r.call("effect.set", effect=e1, amounts={"power": {"value": 100, "unit": "W"}})
    r.call("study.set_sentence", text="How much does the block heat up in a day?")
    g1 = [row for row in r.call("goal.add", quantity="temperature")["card"]["rows"] if row["kind"] == "goal"][0]["goal"]["id"]
    r.call("goal.set", goal=g1, limit={"sense": "not_above", "value": 250, "unit": "C"}, forms=["number", "over_time"])
    r.call("study.set_kind", duration={"value": 1, "unit": "day"})
    yield r.state("thought_A_2_effects.json", "A", "Effects, one heating, every row closed", "thought.card",
                  card="effects")
    yield r.state("thought_A_2_effects_open_time.json", "A", "Effects, 'how in time' open on the heating: constant, "
                  "its totals over the day", "thought.card", card="effects",
                  open={"row": f"effect:{e1}", "section": "time"})
    yield r.state("thought_A_3_question.json", "A", "Question, every row closed", "thought.card", card="question")
    yield r.state("thought_A_3_question_open_type.json", "A", "Question, the study row open: the 15 kinds in plain "
                  "words", "thought.card", card="question", open={"row": "study", "section": "kind"})
    reply = r.call("thought.card", card="model")
    heat = [row for row in reply["card"]["rows"] if row["kind"] == "solver"][0]["id"]
    yield r.state("thought_A_4_model.json", "A", "Model, one solver: one temperature per part (heat.lumped), "
                  "every row closed", "thought.card", card="model")
    yield r.state("thought_A_4_model_open_level.json", "A", "Model, the heat row open on how it is solved: one "
                  "temperature (chosen), through the thickness (no axis), on a 3-D mesh (not started here, the "
                  "switch), CalculiX (a hand-made case)", "thought.card", card="model",
                  open={"row": heat, "section": "level"})


def story_b(client):
    r = Recorder(client)
    r.call("study.new")
    x = 0.0
    for name, w in PARTS_B:
        r.call("part.add", shape="box", name=name, size={"x": w, "y": 12.5, "z": 15}, unit="cm",
               position={"x": round(x + w / 2, 6), "y": 0, "z": 0}, pos_unit="cm")
        x += w
    r.call("part.material", parts=["Hücre A", "Hücre B", "Hücre C"], choice=CELL_RECIPE)
    r.call("part.material", parts=["Bariyer AB", "Bariyer BC"], choice={"source": "library", "name": "PTFE (Teflon)"})
    yield r.state("thought_B_1_system.json", "B", "System, five parts and the contacts row, every row closed",
                  "thought.card", card="system")
    yield r.state("thought_B_1_system_open_part.json", "B", "System, Hücre B open in place (a shared named material)",
                  "thought.card", card="system", open={"row": "part:Hücre B"})
    yield r.state("thought_B_1_system_open_contacts.json", "B", "System, the contacts row open: one entry per "
                  "contact with its parts, shared area and resistance field", "thought.card", card="system",
                  open={"row": "contacts"})
    e1 = _effect(r.call("effect.add", kind="heating", parts=["Hücre B"]), "heating")
    r.call("effect.set", effect=e1, amounts={"power": {"value": 500, "unit": "W"}},
           time={"shape": "pulse", "start": {"value": 60, "unit": "s"}, "lasts": {"value": 120, "unit": "s"},
                 "outside": {"value": 0, "unit": "W"}})
    e2 = _effect(r.call("effect.add", kind="heat_loss", parts=["Hücre A", "Hücre B", "Hücre C"]), "heat_loss")
    r.call("effect.set", effect=e2, amounts={"surroundings": {"value": 25, "unit": "C"},
                                             "h": {"value": 12, "unit": "W/m2/K"}})
    r.call("study.set_sentence", text="Does cell B run away, and does it drag its neighbours with it?")
    reply = r.call("goal.add", quantity="temperature")
    g1 = [row for row in reply["card"]["rows"] if row["kind"] == "goal"][0]["goal"]["id"]
    r.call("goal.set", goal=g1, where=["Hücre B"], limit={"sense": "not_above", "value": 150, "unit": "C"},
           forms=["number", "over_time"])
    reply = r.call("goal.add", quantity="temperature")
    g2 = [row for row in reply["card"]["rows"] if row["kind"] == "goal"][-1]["goal"]["id"]
    r.call("goal.set", goal=g2, where=["Hücre A", "Hücre C"], limit={"sense": "not_above", "value": 80, "unit": "C"},
           forms=["number", "over_time"])
    r.call("study.set_kind", duration={"value": 30, "unit": "min"})
    yield r.state("thought_B_2_effects.json", "B", "Effects, a pulse heater and a heat loss, every row closed",
                  "thought.card", card="effects")
    yield r.state("thought_B_2_effects_open_time.json", "B", "Effects, 'how in time' open on the pulse: its curve and "
                  "totals", "thought.card", card="effects", open={"row": f"effect:{e1}", "section": "time"})
    yield r.state("thought_B_2_effects_open_face.json", "B", "Effects, a fluid cooling asked on Hücre C beside the "
                  "heat loss on its free faces: refused, the heat would leave twice; the add offer "
                  "already leaves Hücre C out of applies_to", "effect.add", kind="fluid_cooling", parts=["Hücre C"])
    yield r.state("thought_B_1_system_remove_dry_run.json", "B", "System, what removing Hücre C would change, "
                  "asked before it is done (dry_run): nothing is written", "part.remove", part="Hücre C", dry_run=True)
    yield r.state("thought_B_3_question.json", "B", "Question, two goals and the study row, every row closed",
                  "thought.card", card="question")
    yield r.state("thought_B_3_question_open_goal.json", "B", "Question, the second goal open", "thought.card",
                  card="question", open={"row": f"goal:{g2}"})
    r.call("phenomenon.add", capability="combustion", parts=["Hücre A", "Hücre B", "Hücre C"],
           params={"fuel": "Ethanol"})
    reply = r.call("thought.card", card="model")
    reaction = [row for row in reply["card"]["rows"] if row.get("capability") == "combustion"][0]["id"]
    yield r.state("thought_B_4_model.json", "B", "Model, two solvers in one model (heat on every part, the "
                  "reaction in the cells), the chain and what passes between them, every row closed",
                  "thought.card", card="model")
    yield r.state("thought_B_4_model_open_phenomenon.json", "B", "Model, the reaction open: its level, its parts "
                  "and its lead inputs", "thought.card", card="model", open={"row": reaction})
    yield r.state("thought_B_3_question_open_type.json", "B", "Question, 'scan a range' chosen with what varies asked "
                  "in place (the ?tara mockup): heating power of Hücre B, 200 to 800 W, 4 steps", "study.set_kind",
                  type="map", vary=[{"effect": f"{e1}/power", "kind": "range", "low": {"value": 200, "unit": "W"},
                                     "high": {"value": 800, "unit": "W"}, "steps": 4}],
                  open={"row": "study", "section": "vary"})


def story_layered(client):
    r = Recorder(client)
    r.call("study.new")
    made = r.call("part.add", shape="layered", name="Pelet",
                  layers={"shape": "sphere", "thicknesses": [0.5, 0.2, 0.1], "unit": "cm"})
    layers = [row for row in made["card"]["rows"] if row["kind"] == "part"][0]["layers"]
    for name, material in zip(layers, ("UO2, 4.95% enriched", "Aluminium 6061", "316 stainless steel")):
        r.call("part.material", parts=[name], choice={"source": "library", "name": material})
    yield r.state("thought_L_1_system_open_layered.json", "L", "System, a layered sphere open: its layers from the "
                  "inside out, each with thickness and material", "thought.card", card="system",
                  open={"row": "part:Pelet"})





def story_shipped(client):
    """Three shipped coupled studies, opened as copies (nothing is written
    back): KRUSTY's free run, two formula stand-ins in a loop, the proven
    OpenMC and meshfem loop of study 28."""
    import os
    from mpservice import core
    root = core.core_path()
    r = Recorder(client)
    r.call("study.open", path=os.path.join(root, "examples", "engines", "krusty_free_run_study.json"), copy=True)
    yield r.state("thought_K_4_model_krusty.json", "K", "Model of shipped krusty_free_run_study: point kinetics, "
                  "OpenMC as a stored table, meshfem on the fuel; the chain; not run here, the switch",
                  "thought.card", card="model")
    r.call("study.open", path=os.path.join(root, "examples", "engines", "coupled_study.json"), copy=True)
    yield r.state("thought_C_4_model_coupled.json", "C", "Model of shipped coupled_study: two formula stand-ins "
                  "feeding each other", "thought.card", card="model")
    yield r.state("thought_C_4_model_coupled_open_links.json", "C", "Model of shipped coupled_study, what passes "
                  "between them open: the links and the loop's settings", "thought.card", card="model",
                  open={"row": "links"})
    r.call("study.open", path=os.path.join(root, "studies", "28_coupled_pin.json"), copy=True)
    yield r.state("thought_P_4_model_pin.json", "P", "Model of shipped 28_coupled_pin: the proven OpenMC and "
                  "meshfem Picard loop, not run here (OpenMC lives in WSL)", "thought.card", card="model")


def story_question(client):
    """A question the model leaves open: the largest stress in a heated box,
    where nothing in the model works stress out (the resolver's own blocking
    field question, C1)."""
    r = Recorder(client)
    r.call("study.new")
    r.call("part.add", shape="box", name="Kutu", material={"source": "library", "name": "316 stainless steel"})
    e1 = _effect(r.call("effect.add", kind="heating"), "heating")
    r.call("effect.set", effect=e1, amounts={"power": {"value": 100, "unit": "W"}})
    r.call("study.set_sentence", text="Does the block crack when it heats up?")
    r.call("goal.add", quantity="stress")
    yield r.state("thought_Q_4_model_question.json", "Q", "Model with a question it leaves open: the largest stress "
                  "in the box, which nothing in the model works out (the resolver's blocking question, open)",
                  "thought.card", card="model", open={"row": "question:field:stress@Kutu"})


STORIES = (story_a, story_b, story_layered, story_shipped, story_question)
