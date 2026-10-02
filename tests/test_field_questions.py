"""
Where, how much and how long, asked of a field (roadmap stage 7, milestone 2).

A study could see where a field peaked - `g4viz` draws it - and could not ask.
`Result.hottest` refused a mesh field; `fraction_above` answered one, wrongly
(a 6-component stress read 0.25 where von Mises says 1.0, an amount per cell
1.0 where g4viz said 0.5); `time_above` counted each interval by its first
sample and judged a tensor by its largest component; and the tree held two
rules for how much of a body is over a limit that disagreed outright - 1/6
against 0 on two cells, the exact answer 1/12. Those were older than the stage
and are fixed here, each pinned below.

  - One copy of the arithmetic, in `g4meshfield`: `over` (a cell counted whole
    by its value, the mean of its corners for a field at points - the rule
    g4viz drew by - with the bracket [cells wholly over, cells partly over]
    beside it, which holds the exact share of a linear field), `extreme` (a
    point or a cell of the field's own, the tie count and box, a named face
    whose points are exactly the tied ones), and `numbers_only`: a field
    holding a NaN is refused, naming how many and where, before any question
    reads it. `g4reduce`, `g4viz` and `Result` all ask these.
  - The grammar gains max(face), min(face), fraction_above(v unit) and
    volume_above(v unit) - bare, the limit of the goal's criterion - and a
    Reduction block publishes where its extreme is and the bracket around its
    share beside its number.
  - Time above a limit is the line between samples (`g4system.time_above`),
    its crossings by the one interpolation `crossing()` uses too.
  - converge's level is as big as the meshes the run solved on.

No solver, no display.
"""

import math
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for folder in (ROOT, HERE):
    if folder not in sys.path:
        sys.path.insert(0, folder)
os.chdir(ROOT)

import g4blocks             # noqa: E402
import g4catalog            # noqa: E402
import g4compile            # noqa: E402
import g4meshfield          # noqa: E402
import g4reduce             # noqa: E402
import g4study              # noqa: E402
import g4studytypes         # noqa: E402
import g4system             # noqa: E402
import g4viz                # noqa: E402
from g4meshfield import Mesh, MeshField, MeshFieldError  # noqa: E402
from test_mesh_fields import cube  # noqa: E402
from test_reductions import Thermometer, pellet_on_a_mesh  # noqa: E402


def linear(n, faced=False):
    """T = 350 + 1e4 x on the 1 cm cube (x from -0.5 cm to 0.5 cm), n a side:
    300 K to 400 K, Gate's field."""
    mesh = cube(n)
    if faced:
        hot = [i for i, p in enumerate(mesh.points) if p[0] == max(q[0] for q in mesh.points)]
        mesh = Mesh(mesh.geometry, mesh.frame, mesh.points, "tetra", mesh.cells,
                    faces={"HOT": hot})
    return MeshField(mesh, [350.0 + 1e4 * p[0] for p in mesh.points], "local", "point")


def two_cells():
    points = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1), (1, 1, 1)]
    return Mesh("Cube", "body", points, "tetra", [(0, 1, 2, 3), (1, 2, 3, 4)])


def recorded(name, series):
    result = g4system.Result([])
    for t, field in series:
        result.record_fields(t, {name: field})
    return result


class OneCopyOfHowMuchIsOver(unittest.TestCase):

    def test_the_bracket_holds_the_exact_share_and_halves(self):
        # Gate's field and the plan's measurement: 370 K is x > 0.2 cm, the
        # exact share 0.3; 8 of 8 inside, the width 1/n.
        for limit, exact in ((370.0, 0.3), (375.0, 0.25)):
            widths = []
            for n in (4, 8, 16):
                measure, low, high, whole = g4meshfield.over(linear(n), limit)
                self.assertLessEqual(low / whole, exact + 1e-12, (n, limit))
                self.assertGreaterEqual(high / whole, exact - 1e-12, (n, limit))
                self.assertLessEqual(low, measure)
                self.assertLessEqual(measure, high)
                widths.append((high - low) / whole)
            for n, width in zip((4, 8, 16), widths):
                self.assertAlmostEqual(width, 1.0 / n, places=12)

    def test_equal_to_the_limit_is_not_over_it(self):
        # n = 4: nodes sit at 375 K exactly; a cell whose highest corner is
        # 375 is not even partly over.
        measure, low, high, whole = g4meshfield.over(linear(4), 375.0)
        self.assertEqual((low / whole, high / whole), (0.0, 0.25))

    def test_on_cells_the_bracket_is_the_share(self):
        mesh = two_cells()
        field = MeshField(mesh, [10.0, 30.0], "local", "cell")
        measure, low, high, whole = g4meshfield.over(field, 20.0)
        self.assertEqual((measure, low, high), (mesh.measures[1],) * 3)

    def test_every_reader_asks_the_one_copy(self):
        field = linear(8)
        measure, _low, _high, whole = g4meshfield.over(field, 370.0)
        self.assertEqual(g4viz.volume_above(field, 370.0), measure)
        self.assertEqual(g4reduce.reduce(field, "fraction_above(370)"),
                         measure / whole)
        self.assertEqual(recorded("T", [(0.0, field)]).fraction_above("T", 370.0),
                         measure / whole)

    # Where a cell's corner values are averaged: the one copy, and the OpenMC
    # bridge handing its transport cells a temperature by volume - a solver's
    # input, not a question of the field, and in the solver's worker.
    KNOWN = ["g4meshfield.py", "g4native.py"]

    @staticmethod
    def averaging_corners(sources):
        """The names among `sources` ({name: text}) that average a cell's
        corner values - read as the text is, a value of the field summed over
        a cell's points and divided by how many."""
        pattern = "values[i] for i in cell) / len(cell)"
        return sorted(name for name, text in sources.items() if pattern in text)

    def test_nowhere_else_averages_a_cells_corners(self):
        # The rule is written once; a second copy is what disagreed before.
        sources = {}
        for name in sorted(os.listdir(ROOT)):
            if name.startswith("g4") and name.endswith(".py"):
                with open(os.path.join(ROOT, name), encoding="utf-8") as handle:
                    sources[name] = handle.read()
        self.assertEqual(self.averaging_corners(sources), self.KNOWN)
        # A planted copy is found the same way.
        planted = dict(sources, **{"g4planted.py": (
            "def mean(field, cell):\n"
            "    return sum(field.values[i] for i in cell) / len(cell)\n")})
        self.assertEqual(self.averaging_corners(planted),
                         sorted(self.KNOWN + ["g4planted.py"]))

    def test_the_old_answers_are_refused_or_mended(self):
        # Found by the plan's probe (result_queries_on_mesh.py) on 22a420b.
        mesh = two_cells()
        stress = MeshField(mesh, [0, 0, 0, 1, 0, 0] * 4 + [300, 0, 0, 0, 0, 0],
                           "local", "point", components=6)
        amount = MeshField(mesh, [10.0, 10.0], "total", "cell")
        for field in (stress, amount):
            result = recorded("F", [(0.0, field), (1.0, field)])
            for ask in (lambda: result.fraction_above("F", 0.5),
                        lambda: result.time_above("F", 0.5),
                        lambda: result.hottest("F")):
                with self.assertRaises(MeshFieldError):
                    ask()
        scalar = MeshField(mesh, [0, 0, 0, 0, 100], "local", "point")
        # was 1/6 (lumped shares) beside 0 (cell means); one answer now
        self.assertEqual(recorded("T", [(0.0, scalar)]).fraction_above("T", 50.0), 0.0)
        self.assertEqual(g4meshfield.over(scalar, 50.0)[2], mesh.measures[1])


class ANaNIsRefusedBeforeAnyQuestion(unittest.TestCase):

    def test_where_it_sits_changes_nothing(self):
        field = linear(4)
        for where in (0, len(field.values) - 1):
            values = list(field.values)
            values[where] = float("nan")
            broken = field.with_values(values)
            for ask in (lambda: g4meshfield.extreme(broken),
                        lambda: g4meshfield.over(broken, 350.0),
                        lambda: g4reduce.reduce(broken, "max"),
                        lambda: g4reduce.reduce(broken, "volume_mean"),
                        lambda: recorded("T", [(0.0, broken)]).time_above("T", 350.0)):
                with self.assertRaises(ValueError) as caught:
                    ask()
                self.assertIn("1 of the 125 values of the field are not numbers",
                              str(caught.exception))
                self.assertIn(f"point {where}", str(caught.exception))


class WhereItIs(unittest.TestCase):

    def test_a_place_of_its_own_never_between(self):
        mesh = two_cells()
        at_points = g4meshfield.extreme(MeshField(mesh, [0, 0, 0, 0, 100], "local", "point"))
        self.assertEqual((at_points.index, at_points.at, at_points.ties), (4, (1.0, 1.0, 1.0), 1))
        on_cells = g4meshfield.extreme(MeshField(mesh, [5.0, 7.0], "local", "cell"))
        self.assertEqual(on_cells.location, "cell")
        self.assertEqual(on_cells.at, (0.5, 0.5, 0.5))          # the centroid of cell 1

    def test_a_plateau_is_counted_boxed_and_named(self):
        place = g4meshfield.extreme(linear(4, faced=True))
        self.assertEqual((place.value, place.ties, place.faces), (400.0, 25, ["HOT"]))
        self.assertEqual(place.box[0][0], place.box[1][0])      # all on x = +0.5 cm
        self.assertEqual(place.index, min(i for i, v in enumerate(linear(4).values)
                                          if v == 400.0))
        self.assertEqual(g4meshfield.extreme(linear(4, faced=True), face="HOT").ties, 25)

    def test_over_a_run_the_first_sample_that_reached_it(self):
        field = linear(2)
        hotter = field.with_values([v + 10.0 for v in field.values])
        when, place, value = recorded("T", [(0.0, field), (1.0, hotter),
                                            (2.0, hotter)]).hottest("T")
        self.assertEqual((when, value, place.ties), (1.0, 410.0, 9))

    def test_a_face_is_its_points_so_a_field_on_cells_is_refused(self):
        mesh = Mesh("C", "body", two_cells().points, "tetra", two_cells().cells,
                    faces={"TOP": [1, 2, 4]})
        with self.assertRaises(MeshFieldError) as caught:
            g4meshfield.extreme(MeshField(mesh, [1.0, 2.0], "local", "cell"), face="TOP")
        self.assertIn("read by its points", str(caught.exception))
        with self.assertRaises(MeshFieldError):
            g4meshfield.extreme(MeshField(mesh, [0, 0, 0, 0, 1], "local", "point"),
                                face="BOTTOM")


class HowLongItStoodOver(unittest.TestCase):

    def test_crossings_lie_between_samples(self):
        # The probe's case: 100, 100, 10, 10 against 50 at t = 0, 10, 20, 30.
        # The line crosses 50 at t = 10 + 50/90 * 10; the first-sample rule said 20.
        self.assertAlmostEqual(g4system.time_above([0, 10, 20, 30], [100, 100, 10, 10], 50),
                               10 + 500 / 90, places=12)
        # Over only at the last sample: from the crossing to it, nothing after.
        self.assertAlmostEqual(g4system.time_above([0, 10], [10, 100], 50), 10 - 400 / 90,
                               places=12)
        # Equal to the limit is not above it.
        self.assertEqual(g4system.time_above([0, 10], [50, 50], 50), 0.0)

    def test_a_field_is_read_by_its_largest_value_at_each_sample(self):
        low = linear(2).with_values([290.0] * 27)
        high = linear(2)                       # its largest value is 400 K
        result = recorded("T", [(0.0, low), (10.0, high), (20.0, high)])
        self.assertAlmostEqual(result.time_above("T", 320.0),
                               10 - 300 / 110 + 10, places=12)

    def test_the_first_crossing_uses_the_same_line(self):
        self.assertEqual(g4system.crossing_time(0.0, 100.0, 10.0, 10.0, 50.0),
                         10.0 * 50.0 / 90.0)


class TheGrammar(unittest.TestCase):

    def test_new_rules_read_one_way(self):
        for written, text in (("max( HOT )", "max(HOT)"), ("min(side)", "min(side)"),
                              ("fraction_above( 1700  K )", "fraction_above(1700 K)"),
                              ("volume_above(2.5e8 Pa)", "volume_above(250000000 Pa)"),
                              ("fraction_above", "fraction_above")):
            self.assertEqual(g4reduce.parse(written).text(), text)

    def test_a_bare_share_takes_the_limit_of_its_criterion(self):
        goal = g4study.Goal(quantity="temperature", where=["Fuel"],
                            reduce="fraction_above", against="melt_generic")
        self.assertEqual(g4reduce.of_goal(goal), "fraction_above(1700 K)")
        goal.against = "yield_ss316"            # a criterion on another quantity
        self.assertEqual(g4reduce.of_goal(goal), "fraction_above")

    def test_a_bare_share_against_a_minimum_is_refused_by_name(self):
        # chf_margin: chf_ratio must stay above 1.3. The share over it is the
        # share that meets it, so no limit is taken from it, and the compile
        # says why (stage 7, milestone 2's review, H2).
        goal = g4study.Goal(quantity="chf_ratio", where=["Fuel"],
                            reduce="fraction_above", against="chf_margin")
        self.assertEqual(g4reduce.of_goal(goal), "fraction_above")
        said = g4compile._limit_refused(goal, g4reduce.parse("fraction_above"), "")
        self.assertIn("its criterion chf_margin is a minimum - chf_ratio must "
                      "stay above 1.3 - so the share over it is the share "
                      "that meets it", said)
        plan = pellet_on_a_mesh(goal)
        self.assertTrue(any("chf_margin is a minimum" in p for p in plan.problems),
                        plan.problems[:3])
        # a limit written is the study's own, and stands
        goal.reduce = "fraction_above(1.3)"
        self.assertEqual(g4reduce.of_goal(goal), "fraction_above(1.3)")
        self.assertEqual(g4compile._limit_refused(
            goal, g4reduce.parse("fraction_above(1.3)"), ""), "")

    def test_the_compile_refuses_a_limit_it_cannot_read(self):
        for reduce, against, words in (
                ("fraction_above(1700)", "", "with no unit"),
                ("fraction_above(1700 C)", "", "is in C"),
                ("fraction_above", "yield_ss316", "is on stress_vm"),
                ("fraction_above", "", "names no limit")):
            goal = g4study.Goal(quantity="temperature", where=["Fuel"],
                                reduce=reduce, against=against)
            plan = pellet_on_a_mesh(goal)
            self.assertTrue(any(words in p for p in plan.problems),
                            (reduce, plan.problems[:2]))

    def test_a_share_on_the_mesh_is_wired_with_its_bracket(self):
        goal = g4study.Goal(quantity="temperature", where=["Fuel"],
                            reduce="fraction_above", against="melt_generic")
        plan = pellet_on_a_mesh(goal)
        self.assertFalse([p for p in plan.problems if "limit" in p], plan.problems)
        name = g4reduce.block_name("temperature", "Fuel", "fraction_above(1700 K)")
        self.assertIn(name, plan.model.blocks)
        ports = [p.name for p in plan.model.blocks[name].output_specs()]
        self.assertEqual(ports, ["out", "low", "high"])

    def test_a_block_publishes_where_beside_its_number(self):
        model = g4system.System("where")
        source = Thermometer("source")
        source.value = linear(2)
        model.add(source)
        model.add(g4blocks.Reduction("peak", {"how": "max", "rank": "mesh_field",
                                              "quantity": "temperature"}))
        model.connect("source", "t", "peak", "in")
        model.solver.update(t_end=1, dt=1)
        result = model.run()
        self.assertEqual(result.final("peak.out"), 400.0)
        self.assertEqual(result.final("peak.at_x"), 0.005)
        self.assertEqual(result.final("peak.ties"), 9.0)

    def test_the_account_says_how_far_the_field_stays_near_its_extreme(self):
        # T = 350 + 1e4 x + 50 z on the cube, 2 a side: the largest, 400.25 K,
        # at the three points of x = z = +5 mm; within 1 % of the field's
        # spread (100.5 K) of it, every point of x = +5 mm - a stretch of z
        # the ties alone do not show (stage 7, milestone 2's review, H3).
        # Said in words from the recorded field the reduction read, off its
        # wire; no signal is added.
        field = linear(2)
        field = field.with_values([350.0 + 1e4 * p[0] + 50.0 * p[2]
                                   for p in field.mesh.points])
        place = g4meshfield.extreme(field, "max")
        self.assertEqual((place.value, place.ties, place.near), (400.25, 3, 9))
        self.assertAlmostEqual(place.band, 0.01 * 100.5)
        self.assertEqual(place.near_box, ((0.005, -0.005, -0.005),
                                          (0.005, 0.005, 0.005)))
        name = g4reduce.block_name("temperature", "Box", "max")
        model = g4system.System("near")
        source = Thermometer("source")
        source.value = field
        model.add(source)
        model.add(g4blocks.Reduction(name, {"how": "max", "rank": "mesh_field",
                                            "quantity": "temperature"}))
        model.connect("source", "t", name, "in")
        model.solver.update(t_end=1, dt=1)
        result = model.run()
        self.assertEqual(result.read_from, {f"{name}.out": "source.t"})
        before = set(result.data)
        goal = g4study.Goal(quantity="temperature", where=["Box"], reduce="max")
        said = dict(g4studytypes.goal_account(result, goal, "Box"))["where"]
        self.assertIn("400.25 K at (0.005, -0.005, 0.005) m", said)
        self.assertIn("held there at 3 places of the mesh; within 1.01 K of it (1% "
                      "of the field's spread) at 9 places, from (0.005, -0.005, "
                      "-0.005) to (0.005, 0.005, 0.005) m", said)
        self.assertEqual(set(result.data), before)
        self.assertNotIn(f"{name}.near", result.data)


class TheAnswerSaysIt(unittest.TestCase):

    def test_a_share_is_not_judged_against_its_limit(self):
        share = g4study.Goal(quantity="temperature", reduce="fraction_above",
                             against="melt_generic")
        peak = g4study.Goal(quantity="temperature", reduce="max",
                            against="melt_generic")
        self.assertIsNone(g4studytypes.goal_criterion(share))
        self.assertEqual(g4studytypes.goal_criterion(peak).id, "melt_generic")
        self.assertEqual(g4studytypes.goal_unit(share), "")
        self.assertEqual(g4studytypes.goal_unit(peak), "K")

    def test_the_account_says_where_and_how_long(self):
        name = g4reduce.signal_name("temperature", "Box", "max")
        base = name[:-4]
        result = g4system.Result([name, base + ".at_x", base + ".at_y",
                                  base + ".at_z", base + ".ties"])
        for t, peak in ((0.0, 1600.0), (10.0, 1800.0), (20.0, 1650.0)):
            result.record(t, {name: peak, base + ".at_x": 0.005, base + ".at_y": 0.0,
                              base + ".at_z": 0.0, base + ".ties": 3.0})
        goal = g4study.Goal(quantity="temperature", where=["Box"], reduce="max",
                            against="melt_generic")
        said = dict(g4studytypes.goal_account(result, goal, "Box"))
        self.assertIn("1800 K at (0.005, 0, 0) m, first at t = 10 s", said["where"])
        self.assertIn("held there at 3 places", said["where"])
        above = next(v for k, v in said.items() if k.startswith("above"))
        # up through 1700 K at t = 5 s, down through it at 10 + 100/150 * 10
        self.assertTrue(above.startswith(f"{10 + 1000 / 150 - 5:.6g} s of the 20 s"),
                        above)


class ConvergeSeesTheMesh(unittest.TestCase):
    """A converge level's size is what the run divided, read off its own
    structured record (Gate on milestone 2: the first version read a sentence,
    and its test built the structure it read - a reader is tested on what a
    real run produces)."""

    MESH_KNOB = "engines.meshfem.params.mesh_size"

    def test_a_level_is_as_big_as_the_mesh_its_run_recorded(self):
        # A real run of the converge example's pellet at 0.9 mm, through the
        # meshfem worker: the mesh field comes back across the worker's
        # boundary with its own Mesh, and the level's size is its points -
        # the same count the engine's provenance says in words.
        import g4compile
        import g4qualify
        import re
        study = g4study.Study.load(os.path.join(
            ROOT, "examples", "engines", "meshfem_converge_study.json"))
        study.study_type = "transient"
        for use in study.engine_uses:
            if use.engine == "meshfem":
                use.params["mesh_size"] = 0.0009
        plan = g4compile.compile_study(study, study.spec())
        if not plan.ready():
            self.skipTest("meshfem is not here: " + "; ".join(plan.unavailable))
        result = plan.run()
        knob = g4qualify.knob_for(self.MESH_KNOB, [0.0018, 0.0009, 0.00045])
        size = g4studytypes._size_of(result, knob, study)
        meshes = [snaps[-1][1].mesh for snaps in result.fields.values()
                  if hasattr(snaps[-1][1], "mesh")]
        self.assertTrue(meshes)
        said = [int(m.group(1)) for entry in result.provenance.values()
                if isinstance(entry, dict)
                for what, text in entry.items() if what.startswith("mesh of ")
                for m in [re.search(r", (\d+) nodes, ", str(text))] if m]
        self.assertEqual(size, len(meshes[0].points))
        self.assertEqual([size], said)
        # And its h is the mesh made's volume per cell, to the third - not
        # the 0.9 mm asked (stage 7, milestone 2's review, H1).
        h = g4studytypes._h_of(result, knob, study)
        made = (math.fsum(meshes[0].measures) / len(meshes[0].cells)) ** (1 / 3)
        self.assertAlmostEqual(h, made, delta=1e-15 * made)
        self.assertNotAlmostEqual(h, 0.0009, delta=1e-5)

    def test_a_space_knob_with_nothing_divided_has_no_size(self):
        import g4qualify
        study = g4study.Study.load(os.path.join(
            ROOT, "examples", "engines", "meshfem_converge_study.json"))
        knob = g4qualify.knob_for(self.MESH_KNOB, [0.004, 0.002, 0.001])
        # no field recorded, many signals: no size, not their count
        self.assertIsNone(g4studytypes._size_of(
            g4system.Result(["a", "b", "model:Fuel:T"]), knob, study))
        self.assertIsNone(g4studytypes._h_of(
            g4system.Result(["a", "b", "model:Fuel:T"]), knob, study))
        # the app's own nodes: the unknowns the model solved
        nodes = g4qualify.knob_for("domains.heat.params.nodes", [5, 10, 20])
        self.assertEqual(g4studytypes._size_of(g4system.Result(
            ["model:Wall:T0", "model:Wall:T1", "model.q@Wall"]), nodes, None), 2)
        # a knob that is not space keeps its count of signals
        step = g4qualify.knob_for("schedule.dt", [1.0, 0.5, 0.25])
        if step is not None:
            self.assertEqual(g4studytypes._size_of(
                g4system.Result(["a", "b"]), step, None), 2)

    def test_only_the_meshes_of_the_engine_the_knob_names_count(self):
        # A field of another block on another mesh beside the knob's engine's
        # own: it is not refined by the knob, and neither its points nor its
        # cells enter the level's size (H1).
        import g4qualify
        study = g4study.Study.load(os.path.join(
            ROOT, "examples", "engines", "meshfem_converge_study.json"))
        block = g4compile._ident(study.engine_uses[0].id)
        own, other = cube(2), cube(3)
        result = g4system.Result(["a"])
        result.record_fields(0.0, {
            f"{block}.temperature": MeshField(own, [1.0] * len(own.points),
                                              "local", "point"),
            "engine_openmc.heat_source": MeshField(
                other, [1.0] * len(other.cells), "local", "cell")})
        knob = g4qualify.knob_for(self.MESH_KNOB, [0.004, 0.002, 0.001])
        self.assertEqual(g4studytypes._size_of(result, knob, study),
                         len(own.points))
        self.assertAlmostEqual(
            g4studytypes._h_of(result, knob, study),
            (math.fsum(own.measures) / len(own.cells)) ** (1 / 3))

    def test_the_order_is_computed_on_the_mesh_made(self):
        # A stand-in ladder: the answers are 1 + h^2 exactly, on meshes made
        # 1.73 and 1.94 times finer where 2 and 2 were asked - the pellet's
        # (H1). On the h made the order is the 2 the answers hold; on the h
        # asked it is not, and the extrapolation and the cost follow h.
        import g4qualify
        knob = g4qualify.knob_for(self.MESH_KNOB, [0.0018, 0.0009, 0.00045])
        made = [0.9004e-3, 0.5215e-3, 0.2684e-3]
        scale = 1 / made[0]
        values = [1.0 + (h * scale) ** 2 for h in made]
        asked = g4qualify.Ladder(knob, values)
        measured = g4qualify.Ladder(knob, values, h=made,
                                    costs=[1.0, 4.0, 25.0])
        self.assertAlmostEqual(measured.order, 2.0, places=6)
        self.assertGreater(abs(asked.order - 2.0), 0.1)
        self.assertAlmostEqual(measured.extrapolated, 1.0, places=6)
        self.assertEqual(measured.ratios,
                         [made[0] / made[1], made[1] / made[2]])
        # time ~ h^-c fitted on the h made
        xs = [-math.log(h) for h in made]
        ys = [math.log(c) for c in (1.0, 4.0, 25.0)]
        mx, my = sum(xs) / 3, sum(ys) / 3
        slope = (sum((x - mx) * (y - my) for x, y in zip(xs, ys))
                 / sum((x - mx) ** 2 for x in xs))
        self.assertAlmostEqual(measured.cost_exponent(), slope, places=9)
        said = measured.describe()
        self.assertIn("observed order 2.00 against a formal 2 on h from the "
                      "meshes made", said)
        self.assertIn("0.9004, 0.5215, 0.2684 mm, where 0.0018, 0.0009, "
                      "0.00045 were asked", said)
        self.assertNotIn("meshes made", asked.describe())
        with self.assertRaises(ValueError):
            g4qualify.Ladder(knob, values, h=made[:2])

    def test_a_band_not_asymptotic_carries_the_distance_to_the_finest(self):
        # The pellet's ladder on the meshes made: order 2.98 against a formal
        # 2, so not asymptotic and no correction - the study's own value, at
        # 0.9 mm, one level coarser than the finest, is quoted as it is. The
        # finest's band is a band on the finest value; on the study's value it
        # must also carry the distance between them, or it misses the closed
        # form (1426.31 K). Older than the stage: found by doing H1, Gate's
        # option (i).
        import g4qualify
        knob = g4qualify.knob_for(self.MESH_KNOB, [0.0018, 0.0009, 0.00045])
        knob.baseline = 0.0009
        values = [1459.5837, 1433.9608, 1428.5720]
        made = [0.9004e-3, 0.5215e-3, 0.2684e-3]
        ladder = g4qualify.Ladder(knob, values, "temperature", h=made)
        self.assertFalse(ladder.asymptotic())
        fine = ladder.finest_band()
        ladder.unit = "K"
        ladder.carry_to(values[1])
        self.assertAlmostEqual(ladder.absolute_band(),
                               abs(values[1] - values[2]) + fine, places=9)
        estimate = g4qualify.Estimate("temperature", values[1], "Fuel")
        estimate.add_ladder(ladder)
        for inside in (values[2], 1426.31):
            self.assertLessEqual(abs(values[1] - inside), estimate.discretisation)
        self.assertIn(f"on the study's own setting +/- {ladder.absolute_band():.4g} "
                      f"K: 5.389 from this setting to the finest level tried, "
                      f"and the finest's {fine:.4g} on an assumed order",
                      ladder.describe())
        # at the finest level, or asymptotic: nothing carried
        ladder.carry_to(values[2])
        self.assertEqual(ladder.absolute_band(), fine)
        clean = g4qualify.Ladder(knob, [1.0 + h ** 2 / made[0] ** 2 for h in made],
                                 h=made)
        self.assertTrue(clean.asymptotic())
        clean.carry_to(clean.values[1])
        self.assertEqual(clean.distance, 0.0)
        self.assertNotIn("own setting", clean.describe())

    def test_a_study_not_at_its_finest_level_states_a_band_that_reaches_it(self):
        # The same defect, run whole and with only what 22a420b already had:
        # 27's plate with its nodes refined 2, 4, 40 and the study at 4. The
        # ladder is not asymptotic (order 0.47 against 2), no correction is
        # made, and 22a420b stated 724.864 +/- 0.0123 K - a band of the
        # finest level's, which misses the finest value, 725.271, by 0.39 K
        # (C1: fails on 22a420b; found by doing H1, Gate's option (i)).
        study = g4study.Study.load(os.path.join(
            ROOT, "studies", "27_converge_plate.json"))
        study.vary = [v for v in study.vary
                      if v.target == "domains.heat.params.nodes"]
        study.vary[0].values = [2, 4, 40]
        g4studytypes.apply_assignment(study, "domains.heat.params.nodes", 4)
        out = g4studytypes.run_study(study, study.spec())
        estimate = out.estimates[0]
        ladder = estimate.ladders[0]
        self.assertFalse(ladder.asymptotic())
        self.assertEqual(estimate.value, ladder.values[1])
        self.assertLessEqual(abs(estimate.value - ladder.values[-1]),
                             estimate.discretisation)

    def test_the_apps_own_nodes_make_the_count_asked(self):
        # Measured, not assumed: 27's heat stack at each level of its ladder
        # solves exactly the nodes asked, so its h is the level's own and the
        # ladder is computed on it as before.
        import g4studytypes as st
        for nodes in (5, 10, 20, 40):
            study = g4study.Study.load(os.path.join(
                ROOT, "studies", "27_converge_plate.json"))
            study.study_type = "transient"
            st.apply_assignment(study, "domains.heat.params.nodes", nodes)
            plan = g4compile.compile_study(study, study.spec())
            states = sum(len(block.state_names())
                         for block in plan.model.blocks.values())
            self.assertEqual(states, nodes)

    def test_a_ladder_with_no_sizes_does_not_call_space_refined(self):
        import g4qualify
        knob = g4qualify.knob_for(self.MESH_KNOB, [0.0018, 0.0009, 0.00045])
        sized = g4qualify.Ladder(knob, [3.0, 2.2, 2.05])
        blind = g4qualify.Ladder(knob, [3.0, 2.2, 2.05])
        blind.sized = False
        for ladder, word in ((sized, "refined"), (blind, None)):
            estimate = g4qualify.Estimate("temperature", None, "Fuel")
            estimate.add_ladder(ladder)
            self.assertEqual(estimate.space(), word)


def gradient_with(rule, usage):
    """gradient_study's formula engine at `usage`, with a goal on `rule` of
    the temperature in Fuel - its shape's smallest cell is 577, its largest
    607, its mean 592 - run."""
    path = os.path.join(ROOT, "examples", "engines", "gradient_study.json")
    study = g4study.Study.load(path)
    spec = study.spec()
    for use in study.engine_uses:
        if use.engine == "cfd":
            use.usage, use.pinned = usage, True
    goal = g4study.Goal(ask=f"{rule} T", quantity="temperature",
                        where=["Fuel"], reduce=rule)
    study.goals.append(goal)
    study.resolve(g4catalog.SystemView(spec))
    plan = g4compile.compile_study(study, spec)
    return goal, plan.run()


class NothingIsReadBeforeTheFirstAnswer(unittest.TestCase):
    """Gate's placement on milestone 1's review: a goal's samples recorded
    before its producer first answers are no number. An engine asked after
    the clock held 0.0 until then, and a goal's smallest value over time read
    it (measured: 0.0 where the shape's smallest cell is 577)."""

    def test_a_smallest_value_skips_what_was_not_answered_yet(self):
        goal, result = gradient_with("min", "post")
        name = g4studytypes.goal_signal(result, goal, "Fuel")
        # Recorded as it always was - the placeholder, never a NaN (Gate) -
        # and counted as not answered yet.
        self.assertEqual(result.series(name)[0], 0.0)
        self.assertEqual(result.waiting[name], len(result.t) - 1)
        self.assertNotIn(name, result.invalid_signals)
        for how in ("min", "max", "final"):
            self.assertEqual(g4studytypes.goal_value(result, goal, ["Fuel"], how),
                             577.0, how)

    def test_the_engines_own_number_waits_too(self):
        _goal, result = gradient_with("max", "post")
        own = "engine_cfd_post.temperature@Fuel"
        self.assertEqual(result.series(own)[0], 0.0)
        self.assertEqual(g4studytypes.answered(result, own)[1], [592.0])
        self.assertTrue(all(math.isfinite(v) for v in result.series(own)))

    def test_an_engine_that_answers_before_the_first_sample_waits_for_nothing(self):
        goal, result = gradient_with("min", "per_step")
        name = g4studytypes.goal_signal(result, goal, "Fuel")
        self.assertEqual(result.waiting.get(name, 0), 0)
        self.assertEqual(result.series(name)[0], 577.0)

    def test_a_per_step_engines_last_sample_is_said_to_be_held(self):
        # Gate on milestone 2: a per_step engine answers at the start of each
        # step, and nothing is called at the clock's end, so its last sample
        # holds the last step's answer (as on 22a420b - the loop is not
        # changed). The run says from when; a time above a limit counts up to
        # it and no further; an engine asked after the clock holds nothing.
        goal, result = gradient_with("max", "per_step")
        name = g4studytypes.goal_signal(result, goal, "Fuel")
        self.assertGreater(result.t[-1], result.t[0])
        self.assertEqual(result.held[name], result.t[-2])
        self.assertEqual(result.held["engine_cfd_per_step.temperature@Fuel"],
                         result.t[-2])
        times, _values = g4studytypes.answered_span(result, name)
        self.assertEqual(times, result.t[:-1])
        _goal, after = gradient_with("max", "post")
        self.assertFalse([held for held in after.held
                          if held.startswith(("engine_cfd_post.", "reduce_"))])

    def test_only_a_leading_wait_is_counted(self):
        # A value missing after one was answered is a failure, not a wait.
        result = g4system.Result(["s"])
        result.record(0.0, {}, pending={"s"})
        result.record(1.0, {"s": 2.0})
        result.record(2.0, {}, pending={"s"})
        self.assertEqual(result.waiting, {"s": 1})
        self.assertEqual(g4studytypes.answered(result, "s"),
                         ([1.0, 2.0], [2.0, result.series("s")[2]]))

if __name__ == "__main__":
    program = unittest.main(exit=False, verbosity=1)
    if program.result.wasSuccessful():
        print("\nWHERE, HOW MUCH AND HOW LONG, ASKED OF A FIELD")
    sys.exit(0 if program.result.wasSuccessful() else 1)
