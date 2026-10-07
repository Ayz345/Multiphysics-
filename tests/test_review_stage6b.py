"""What the first review of stage 6b found in the stress methods, pinned shut.

N1 (problems_stage6b.md): the catalogue says a zero in a stress method's
expansion, Young's modulus, Poisson ratio or yield strength takes the
material's own value. The domains read it as the number zero - and every door
that makes a domain (the resolver, the chooser's answer, the method dialog,
Add phenomenon) writes the catalogue's defaults in. So a stress the resolver
picked computed 0 Pa on study 27's wall, where the same method stated with no
numbers computed 133 MPa, and nothing said so. And the stress-free
temperature was seeded as 293.15 K where the method stated with nothing takes
the body's own start: one default now, zero, meaning the body's own start
(kelvin everywhere, measured, so 0 is never a real one).

Each is read now with `Domain.stated_or`, which takes absent, blank and zero
alike; and a constant neither the method nor the material gives is asked for
by name (Gate's condition on N1), except the yield strength, whose absence is
no margin.

The scan behind the finding (`seeded_defaults.scan`) set every ready method's
catalogue defaults against what its domain reads when nothing is stated, and
found the same defect well beyond stress: fatigue, crack growth, corrosion,
both flow networks, every schedule's stop, Norton creep's activation energy
and a drive's start. By Gate's ruling those were not the resolution's: they
were `KNOWN_DEFECTIVE` here, each asserted still defective - visible, green,
and mended by removal from the list - until stage 6b's milestone M1b mended
them (`tests/test_seeded_defaults.py`), Norton creep's unit among them on
Gate's word. No shipped file states any of these at zero or blank, so no
shipped study moves. Every test here fails on 8029392 but
the lists' own.

No solver, no display.
"""

import json
import os
import re
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for folder in (ROOT, HERE):
    if folder not in sys.path:
        sys.path.insert(0, folder)
os.chdir(ROOT)

import g4catalog            # noqa: E402
import g4compile            # noqa: E402
import g4domain             # noqa: E402
import g4gen                # noqa: E402
import g4molecule           # noqa: E402
import g4regions            # noqa: E402
import g4study              # noqa: E402
import g4system             # noqa: E402

g4catalog._ensure_registered()
D = g4domain.DOMAINS


def seeded(ident, **base):
    """What every door writes: the catalogue's default for every parameter,
    and the numbers a case states over them."""
    capability, method = ident.split(".", 1)
    spec = g4catalog.capability(capability).method(method)
    params = {p.name: p.default for p in spec.params}
    params.update(base)
    return params


def body(material="316 stainless steel", temperature=800.0):
    cfg = g4gen.default_config()
    cfg["volumes"] = [{
        "name": "Part", "shape": "box",
        "params": {"half_x": 5.0, "half_y": 5.0, "half_z": 5.0},
        "unit": "cm", "material": "G4_Fe", "mother": "World",
        "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
        "color": "0.7 0.7 0.7 0.5", "sensitive": False}]
    spec = g4regions.SystemSpec.from_config(cfg)
    spec.regions["Part"].mixture = g4molecule.material(material).mixture()
    spec.regions["Part"].temperature = temperature
    return spec


def run(domains, sources=None, t_end=3600.0, dt=60.0):
    """The app's own integrator on one body, as tests/test_new_domains.py
    runs its smoke cases."""
    import g4blocks
    model = g4system.System("zero")
    model.solver.update({"integrator": "ros2", "t_end": t_end, "dt": dt})
    coupled = g4domain.CoupledModel("model", body(), domains)
    model.add(coupled)
    coupled.configure()
    for port, value in (sources or {}).items():
        tag = "src_" + port.replace("@", "_").replace(".", "_")
        model.add(g4blocks.Constant(tag, {"value": value}))
        model.connect(tag, "out", "model", port)
    return model.run()


def finals(result, names):
    return {name: result.final(name) for name in names}


class ASeededZeroIsNoNumber(unittest.TestCase):
    """A domain made by a door that seeds the catalogue computes what the same
    method computes with nothing stated."""

    def same(self, seeded_run, blank_run, names):
        got, want = finals(seeded_run, names), finals(blank_run, names)
        for name in names:
            self.assertAlmostEqual(got[name], want[name],
                                   delta=1e-9 * max(abs(want[name]), 1e-30),
                                   msg=f"{name}: seeded {got[name]!r}, "
                                       f"nothing stated {want[name]!r}")
        return want

    def test_a_held_stress_under_a_heated_lumped_body(self):
        def domains(seed):
            ident = "thermal_stress.constrained_1d"
            return [g4domain.HeatLumped(),
                    D[ident](params=seeded(ident) if seed else {})]
        names = ["model.stress_vm@Part", "model.thermal_strain@Part",
                 "model.yield_margin@Part"]
        sources = {"heat_source@Part": 200.0}
        want = self.same(run(domains(True), sources), run(domains(False), sources),
                         names)
        # And the blank run is not nothing: the stress the seeded zeros hid.
        self.assertGreater(want["model.stress_vm@Part"], 1e6)
        self.assertGreater(want["model.yield_margin@Part"], 0.0)

    def test_a_free_expansion_takes_the_table(self):
        def domains(seed):
            ident = "thermal_stress.free_expansion"
            return [g4domain.HeatLumped(),
                    D[ident](params=seeded(ident) if seed else {})]
        sources = {"heat_source@Part": 200.0}
        want = self.same(run(domains(True), sources), run(domains(False), sources),
                         ["model.thermal_strain@Part"])
        self.assertGreater(want["model.thermal_strain@Part"], 1e-4)


class AConstantNobodyGaveIsAskedFor(unittest.TestCase):
    """Gate's condition on N1: a zero that takes the material's own, where the
    material has none, is an input nobody gave - asked for by name, in the
    model step, and never a computed zero. The yield strength only makes the
    reported margin, and there a material with none reports no margin: 47 of
    the 117 shipped bodies have none, among them study 07's electrolyte,
    whose stated stress has always run."""

    VALUES = {"expansion": 1.7e-5, "youngs_modulus": 1.9e11,
              "poisson_ratio": 0.3}

    @staticmethod
    def without(name):
        """The material table with `name` taken out of every body."""
        from unittest.mock import patch
        real = g4domain.material_known

        def known(region, prop, temperature=None):
            return None if prop == name else real(region, prop, temperature)
        # every method reads a body's material through g4domain (stage 7b,
        # M0c: Domain.material, READS)
        return [patch.object(g4domain, "material_known", known)]

    def configured(self, domain):
        model = g4system.System("zero")
        coupled = g4domain.CoupledModel("model", body(),
                                        [g4domain.HeatLumped(), domain])
        model.add(coupled)
        coupled.configure()
        return model

    def test_a_held_stress_asks_for_each_constant_its_material_lacks(self):
        from g4system import NeedsInput
        ident = "thermal_stress.constrained_1d"
        for name, value in self.VALUES.items():
            patches = self.without(name)
            for each in patches:
                each.start()
            try:
                with self.assertRaises(NeedsInput, msg=name) as caught:
                    self.configured(D[ident](params=seeded(ident)))
                self.assertEqual(caught.exception.region, "Part")
                self.assertIn(f"State {name} on the method", str(caught.exception))
                # Stated on the method, it is not asked for.
                self.configured(D[ident](params=seeded(ident, **{name: value})))
            finally:
                for each in patches:
                    each.stop()

    def test_a_free_body_asks_only_for_its_expansion(self):
        from g4system import NeedsInput
        ident = "thermal_stress.free_expansion"
        for name in ("youngs_modulus", "poisson_ratio"):
            patches = self.without(name)
            for each in patches:
                each.start()
            try:
                self.configured(D[ident](params=seeded(ident)))   # not read
            finally:
                for each in patches:
                    each.stop()
        patches = self.without("expansion")
        for each in patches:
            each.start()
        try:
            with self.assertRaises(NeedsInput):
                self.configured(D[ident](params=seeded(ident)))
        finally:
            for each in patches:
                each.stop()

    def test_a_gradient_asks_too_after_saying_whether_it_fits(self):
        # Study 27's wall is a profile, so the gradient fits it; with the
        # modulus taken out of the table, the model step asks for it.
        with open(os.path.join(ROOT, "studies", "27_converge_plate.json"),
                  encoding="utf-8") as handle:
            data = json.load(handle)
        data["domains"].append({"capability": "thermal_stress",
                                "method": "gradient_1d", "where": ["Wall"],
                                "params": {}, "why": "stated by the test",
                                "pinned": False})
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "27_gradient.json")
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=1)
            study = g4study.Study.load(path)
        spec = study.spec()
        self.assertIsNone(g4compile.refusal(study, spec))
        patches = self.without("youngs_modulus")
        for each in patches:
            each.start()
        try:
            found = g4compile.refusal(study, spec)
        finally:
            for each in patches:
                each.stop()
        self.assertEqual((found.kind, found.region), ("input", "Wall"))
        self.assertIn("State youngs_modulus on the method", found.words)

    def test_no_yield_strength_is_no_margin_never_a_made_up_one(self):
        ident = "thermal_stress.constrained_1d"
        patches = self.without("yield_strength")
        for each in patches:
            each.start()
        try:
            result = run([g4domain.HeatLumped(), D[ident](params=seeded(ident))],
                         {"heat_source@Part": 200.0})
        finally:
            for each in patches:
                each.stop()
        self.assertGreater(result.final("model.stress_vm@Part"), 1e6)
        # Not a NaN recorded beside the stress: nothing at all (M1's second
        # review, R2).
        self.assertIn("model.stress_vm@Part", result.data)
        self.assertNotIn("model.yield_margin@Part", result.data)

    def test_study_07s_electrolyte_has_no_yield_strength_and_still_runs(self):
        study = g4study.Study.load(os.path.join(ROOT, "studies",
                                                "07_solid_state.json"))
        spec = study.spec()
        region = spec.regions["Electrolyte"]
        self.assertIsNone(g4domain.material_known(region, "yield_strength",
                                                  region.temperature))
        self.assertIsNone(g4compile.refusal(study, spec))


class AMarginNothingGivesIsNeverRead(unittest.TestCase):
    """M1's second review, R2. A body nothing gives a yield strength has no
    yield margin, and the stress methods do not publish one there: not a NaN
    recorded beside the stress but nothing at all, as `Domain.publishes`
    asks (Gate's preference). A goal that would read one - its own number, a
    reduction of it, or a criterion read from it - is refused at compile in
    words that name the input. Measured before: of every final signal the 27
    shipped studies record, one was a NaN, this margin in study 07's
    electrolyte; the 21 domain cases recorded none."""

    SAID = ("the goal asks for yield_margin in Electrolyte, and nothing gives "
            "Electrolyte a yield strength - thermal_stress.constrained_1d "
            "states none and its material has none, so its yield margin is no "
            "number at all. State yield_strength on "
            "thermal_stress.constrained_1d, or give the material one.")

    def study07(self, **goal):
        study = g4study.Study.load(os.path.join(ROOT, "studies",
                                                "07_solid_state.json"))
        if goal:
            study.goals.append(g4study.Goal(ask="the margin", **goal))
        return study, study.spec()

    @staticmethod
    def ports(plan):
        return {p.name for p in plan.coupled.output_specs()}

    def test_study_07_publishes_no_margin_for_its_electrolyte(self):
        study, spec = self.study07()
        plan = g4compile.compile_study(study, spec)
        self.assertTrue(plan.wired(), plan.problems)
        self.assertIn("stress_vm@Electrolyte", self.ports(plan))
        self.assertNotIn("yield_margin@Electrolyte", self.ports(plan))

    NOTED = ("No yield margin is reported for Electrolyte: Nothing gives "
             "Electrolyte a yield strength - thermal_stress.constrained_1d "
             "states none and its material has none, so its yield margin is no "
             "number at all. State yield_strength on "
             "thermal_stress.constrained_1d, or give the material one.")

    def test_and_says_so_where_nothing_asks(self):
        # Gate, on 2149458: a margin a reader would expect, absent with
        # nothing said, is the quiet cousin of the silent NaN.
        study, spec = self.study07()
        notes = g4compile.compile_study(study, spec).notes
        self.assertEqual([n for n in notes if "yield margin" in n], [self.NOTED])

    def test_stated_on_the_method_nothing_is_noted(self):
        study, spec = self.study07()
        stress = next(d for d in study.domains
                      if d.capability == "thermal_stress"
                      and "Electrolyte" in d.where)
        stress.params["yield_strength"] = 1.5e8
        notes = g4compile.compile_study(study, spec).notes
        self.assertEqual([n for n in notes if "yield margin" in n], [])

    def test_a_goal_on_it_is_refused_naming_the_input(self):
        # Reviewer's probe Q3: it ran to NaN, and nothing said why.
        study, spec = self.study07(quantity="yield_margin",
                                   where=["Electrolyte"])
        plan = g4compile.compile_study(study, spec)
        self.assertFalse(plan.wired())
        self.assertIn(self.SAID, plan.problems)

    def test_a_reduction_of_it_is_refused_the_same(self):
        study, spec = self.study07(quantity="yield_margin",
                                   where=["Electrolyte"], reduce="max")
        self.assertIn(self.SAID, g4compile.compile_study(study, spec).problems)

    def test_a_criterion_that_reads_it_is_refused_the_same(self):
        # No criterion in the catalogue reads a margin today; one that did
        # would be refused the same, whatever its goal's own quantity.
        from unittest.mock import patch
        criterion = g4catalog.Criterion("margin_by_test", "Margin", "yield_margin",
                                        "min", 1.5)
        with patch.dict(g4catalog.CRITERION_BY_ID,
                        {"margin_by_test": criterion}):
            study, spec = self.study07(quantity="stress_vm",
                                       where=["Electrolyte"],
                                       against="margin_by_test")
            plan = g4compile.compile_study(study, spec)
        self.assertIn(self.SAID.replace(
            "the goal asks for", "the goal's criterion margin_by_test reads"),
            plan.problems)
        self.assertFalse(plan.wired())

    def test_a_goal_on_every_body_is_refused_where_there_is_none(self):
        study, spec = self.study07(quantity="yield_margin")
        self.assertIn(self.SAID, g4compile.compile_study(study, spec).problems)

    def test_stated_on_the_method_it_is_published_and_read(self):
        study, spec = self.study07(quantity="yield_margin",
                                   where=["Electrolyte"])
        stress = next(d for d in study.domains
                      if d.capability == "thermal_stress"
                      and "Electrolyte" in d.where)
        stress.params["yield_strength"] = 1.5e8
        plan = g4compile.compile_study(study, spec)
        self.assertFalse([p for p in plan.problems if "yield" in p],
                         plan.problems)
        self.assertIn("yield_margin@Electrolyte", self.ports(plan))

    def test_where_a_gradient_writes_it_its_yield_decides(self):
        # constrained_1d stands aside for the gradient in a body both cover,
        # so the margin there is the gradient's to write: a yield strength
        # stated on constrained_1d alone publishes none.
        from unittest.mock import patch
        with open(os.path.join(ROOT, "studies", "27_converge_plate.json"),
                  encoding="utf-8") as handle:
            data = json.load(handle)
        for method, params in (("gradient_1d", {}),
                               ("constrained_1d", {"yield_strength": 2e8})):
            data["domains"].append({"capability": "thermal_stress",
                                    "method": method, "where": ["Wall"],
                                    "params": params, "why": "stated by the test",
                                    "pinned": False})
        real = g4domain.material_known

        def known(region, prop, temperature=None):
            return None if prop == "yield_strength" else \
                real(region, prop, temperature)
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "27_both.json")
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=1)
            study = g4study.Study.load(path)
        spec = study.spec()
        study.goals.append(g4study.Goal(ask="the margin", quantity="yield_margin",
                                        where=["Wall"]))
        with patch.object(g4domain, "material_known", known):
            plan = g4compile.compile_study(study, spec)
            self.assertNotIn("yield_margin@Wall", self.ports(plan))
            self.assertIn(
                "the goal asks for yield_margin in Wall, and nothing gives Wall a "
                "yield strength - thermal_stress.gradient_1d states none",
                " ".join(plan.problems))
            # Said once, by the method that would write it.
            (noted,) = [n for n in plan.notes if "yield margin" in n]
            self.assertTrue(noted.startswith(
                "No yield margin is reported for Wall: Nothing gives Wall a "
                "yield strength - thermal_stress.gradient_1d states none"), noted)
            gradient = next(d for d in study.domains if d.method == "gradient_1d")
            gradient.params["yield_strength"] = 2e8
            plan = g4compile.compile_study(study, spec)
            self.assertIn("yield_margin@Wall", self.ports(plan))
            self.assertFalse([p for p in plan.problems if "yield" in p],
                             plan.problems)


class TheScanSeesTheWrappedBlocks(unittest.TestCase):
    """M1b's first review, T1: `seeded_defaults.scan` read the domain classes'
    source, and a wrapped block's settings are resolved in `BlockDomain` -
    so the scan could not see a whole kind of method. It asks the domain
    now, and a wrapped block whose doors disagree is a finding."""

    def test_nothing_is_found_in_the_wrapped_blocks_now(self):
        import seeded_defaults
        self.assertEqual(sorted(seeded_defaults.scan_blocks()), [])

    def test_a_wrapped_block_whose_doors_differ_is_found(self):
        from unittest.mock import patch
        import seeded_defaults
        cls = D["radiative_exchange.gray_ambient"]
        with patch.object(cls, "FROM_CATALOGUE", False):
            found = seeded_defaults.scan_blocks()
        self.assertIn(("radiative_exchange.gray_ambient", "mode",
                       "the doors hand the block two settings"), found)
        self.assertIn(("radiative_exchange.gray_ambient", "ambient_temperature",
                       "the doors hand the block two constants"), found)

    def test_a_given_input_seeded_after_all_is_found(self):
        from unittest.mock import patch
        import seeded_defaults
        spec = g4catalog.capability("control_loop").method("pid")
        (param,) = [p for p in spec.params if p.name == "setpoint"]
        with patch.object(param, "default", 0.0):
            found = seeded_defaults.scan_blocks()
        self.assertIn(("control_loop.pid", "setpoint",
                       "a number nobody gave is seeded"), found)


class TheSnapshotNamesWhatWent(unittest.TestCase):
    """M1b's first review, T3: a study that lost or gained a recorded signal
    was counted identical - the head line the hard line is read by said 07
    had not moved when it had lost its margin."""

    @staticmethod
    def taken(**finals):
        return {"07_solid_state.json": {"finals": dict(finals), "fields": {},
                                        "samples": 3, "steps": 3,
                                        "rejected": 0}}

    def test_a_lost_signal_is_named_and_not_identical(self):
        import study_snapshot
        lines = study_snapshot.compare(self.taken(a=1.0, margin="nan"),
                                       self.taken(a=1.0))
        self.assertEqual(lines[0].split(" studies")[0], "0 of 1")
        self.assertIn("LOST     07_solid_state.json: signal margin", lines)

    def test_a_new_signal_is_named_and_not_identical(self):
        import study_snapshot
        lines = study_snapshot.compare(self.taken(a=1.0),
                                       self.taken(a=1.0, deficit=0.0164))
        self.assertEqual(lines[0].split(" studies")[0], "0 of 1")
        self.assertIn("NEW      07_solid_state.json: signal deficit", lines)

    def test_the_same_is_still_identical(self):
        import study_snapshot
        lines = study_snapshot.compare(self.taken(a=1.0), self.taken(a=1.0))
        self.assertEqual(lines, [lines[0]])
        self.assertTrue(lines[0].startswith("1 of 1"))

    def test_a_study_that_failed_alike_in_both_is_named_and_not_identical(self):
        # M1b's second review, V2: it produced no number at all, and was
        # counted identical "in every final number" with no line naming it.
        import study_snapshot
        failed = {"28_coupled_pin.json": {"error": "Unavailable: no OpenMC here"}}
        before = dict(self.taken(a=1.0), **failed)
        after = dict(self.taken(a=1.0), **failed)
        lines = study_snapshot.compare(before, after)
        self.assertEqual(lines[0].split(" studies")[0], "1 of 2")
        self.assertIn("FAILED   28_coupled_pin.json: in both, "
                      "'Unavailable: no OpenMC here'", lines)


class TheStudy27WallByEveryDoor(unittest.TestCase):
    """Review N1's numbers: study 27's wall, a profile with no engine, run
    with the app's own integrator."""

    WORDS = ("stress_vm@Wall", "thermal_strain@Wall", "yield_margin@Wall")

    @classmethod
    def setUpClass(cls):
        cls._folder = tempfile.TemporaryDirectory()

    @classmethod
    def tearDownClass(cls):
        cls._folder.cleanup()

    def path(self):
        return os.path.join(ROOT, "studies", "27_converge_plate.json")

    def stated(self, method):
        """The file, with `method` stated on the wall and no numbers."""
        with open(self.path(), encoding="utf-8") as handle:
            data = json.load(handle)
        data["domains"].append({"capability": "thermal_stress",
                                "method": method, "where": ["Wall"],
                                "params": {}, "why": "stated by the test",
                                "pinned": False})
        path = os.path.join(self._folder.name, f"27_{method}.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=1)
        return g4study.Study.load(path)

    def through_a_door(self, method=None):
        """A stress goal on the wall, resolved - answered with `method` in
        the chooser, or left to the resolver."""
        study = g4study.Study.load(self.path())
        study.goals.append(g4study.Goal(ask="stress_vm in Wall",
                                        quantity="stress_vm", where=["Wall"]))
        if method:
            study.open.append(g4study.Open(
                question="What produces stress_vm in Wall?",
                quantity="stress_vm", where="Wall", blocking=False,
                why="goal", kind="choice", answer=f"thermal_stress/{method}"))
        study.resolve(g4catalog.SystemView(study.spec()))
        return study

    def ran(self, study):
        plan = g4compile.compile_study(study, study.spec())
        self.assertTrue(plan.ready(), plan.problems + plan.unavailable)
        result = plan.run()
        out = {}
        for name in result.names:
            for word in self.WORDS:
                if name.endswith(word):
                    series = result.data[name]
                    out[word] = series[-1] if series else None
        return out

    def assertSameRun(self, got, want):
        self.assertEqual(sorted(got), sorted(want))
        for word in want:
            self.assertAlmostEqual(got[word], want[word],
                                   delta=1e-9 * abs(want[word]), msg=word)

    def test_the_resolvers_gradient_computes_what_the_method_stated_does(self):
        picked = self.through_a_door()
        (domain,) = [d for d in picked.domains if d.capability == "thermal_stress"]
        self.assertEqual(domain.method, "gradient_1d")
        self.assertEqual(domain.params["youngs_modulus"], 0.0)   # seeded
        got, want = self.ran(picked), self.ran(self.stated("gradient_1d"))
        self.assertSameRun(got, want)
        # 1.33257e8 Pa, measured by the review on the stated method.
        self.assertAlmostEqual(want["stress_vm@Wall"], 1.33257e8,
                               delta=1e-5 * 1.33257e8)
        self.assertAlmostEqual(want["thermal_strain@Wall"], 0.0039712,
                               delta=1e-6)

    def test_an_answered_free_expansion_computes_what_it_stated_does(self):
        got = self.ran(self.through_a_door("free_expansion"))
        want = self.ran(self.stated("free_expansion"))
        self.assertSameRun(got, want)
        self.assertAlmostEqual(want["thermal_strain@Wall"], 0.0039712, delta=1e-6)

    def test_an_answered_constrained_stress_computes_what_it_stated_does(self):
        got = self.ran(self.through_a_door("constrained_1d"))
        want = self.ran(self.stated("constrained_1d"))
        self.assertSameRun(got, want)
        self.assertGreater(want["yield_margin@Wall"], 0.0)


# Every parameter of a ready method whose catalogue words give its zero a
# meaning, and how the domain reads that zero. "stated_or": read with
# `Domain.stated_or` (the stress methods, review N1); "or": a zero falls
# through to the fallback the words name (`float(self.p(k, 0.0)) or
# fallback`); "compared": read, then used only where it is above zero;
# "zero": the zero is the meaning - no flow, no shield, no temperature
# dependence; "defective": read as a number, against its words - one of
# `KNOWN_DEFECTIVE`, which M1b mends.
ZERO_MEANS = {
    ("heat", "stack_1d", "left_temperature"): "compared",
    ("heat", "stack_1d", "right_temperature"): "compared",
    ("heat", "stack_1d", "gap_min_width"): "zero",
    ("heat", "stack_1d", "gap_conductance"): "compared",
    ("heat_load", "profile", "stop"): "stated_or",
    ("dose_schedule", "profile", "stop"): "stated_or",
    ("flux_schedule", "profile", "stop"): "stated_or",
    ("flow_schedule", "profile", "stop"): "stated_or",
    ("electrical_load", "profile", "stop"): "stated_or",
    ("convection", "wall_film", "mass_flow"): "zero",
    ("convection", "wall_film", "area"): "compared",
    ("convection", "wall_film", "h"): "compared",
    ("phase_change", "enthalpy", "melting_point"): "or",
    ("thermal_stress", "gradient_1d", "stress_free_temperature"): "stated_or",
    ("thermal_stress", "gradient_1d", "expansion"): "stated_or",
    ("thermal_stress", "gradient_1d", "youngs_modulus"): "stated_or",
    ("thermal_stress", "gradient_1d", "poisson_ratio"): "stated_or",
    ("thermal_stress", "gradient_1d", "yield_strength"): "stated_or",
    ("thermal_stress", "free_expansion", "stress_free_temperature"): "stated_or",
    ("thermal_stress", "free_expansion", "section_area"): "or",
    ("thermal_stress", "free_expansion", "wall_thickness"): "compared",
    ("thermal_stress", "free_expansion", "expansion"): "stated_or",
    ("thermal_stress", "free_expansion", "youngs_modulus"): "stated_or",
    ("thermal_stress", "constrained_1d", "stress_free_temperature"): "stated_or",
    ("thermal_stress", "constrained_1d", "yield_strength"): "stated_or",
    ("fatigue", "miner", "cycles_per_second"): "zero",
    ("fatigue", "miner", "stress_amplitude"): "stated_or",
    ("fatigue", "miner", "sigma_f"): "or",
    ("crack_growth", "paris", "stress_range"): "stated_or",
    ("crack_growth", "paris", "max_length"): "stated_or",
    ("flow_network", "resistance", "density"): "stated_or",
    ("flow_network", "resistance", "mass_flow"): "stated_or",
    ("flow_network", "natural_circulation", "height"): "or",
    ("flow_network", "natural_circulation", "beta"): "or",
    ("flow_network", "natural_circulation", "density"): "stated_or",
    ("two_phase", "correlation", "liquid_density"): "or",
    ("corrosion", "parabolic", "Q_linear"): "stated_or",
    ("corrosion", "electrochemical", "molar_mass"): "or",
    ("corrosion", "electrochemical", "area"): "or",
    ("species_transport", "profile_1d", "tau_trap"): "compared",
    ("species_field", "transport_1d", "diffusivity"): "zero",
    ("species_field", "transport_1d", "diffusion_Q"): "zero",
    ("species_field", "transport_1d", "inlet_temperature"): "or",
    ("gas_release", "booth", "free_volume"): "compared",
    ("gas_release", "booth", "gas_temperature"): "or",
    ("phase_transformation", "jmak", "start_temperature"): "compared",
    ("phase_transformation", "jmak", "stop_temperature"): "compared",
    ("grain_growth", "power_law", "d_limit"): "compared",
    ("shielding_dose", "line_of_sight", "mu"): "compared",
    ("joule_heating", "resistive", "resistivity"): "or",
    ("joule_heating", "spatial_1d", "resistivity"): "or",
    ("joule_heating", "spatial_1d", "conductor_length"): "compared",
    ("reliability", "degradation_linked", "corrosion_allowance"): "or",
    ("ablation", "surface_energy_balance", "emissivity"): "or",
    ("ablation", "surface_energy_balance", "thickness"): "or",
    ("ablation", "surface_energy_balance", "heat_flux"): "compared",
    ("biological_response", "linear_quadratic", "ntcp_d50"): "compared",
    ("electrophysiology", "mitchell_schaeffer", "beats"): "compared",
    ("population_dynamics", "monod", "Ea"): "compared",
    ("wake_field", "jensen", "rated_power"): "compared",
}


# What the scan behind N1 (`seeded_defaults.scan`) finds, each read by a
# person: {(capability.method, parameter): what was read}. KNOWN_DEFECTIVE is
# where a door's seeded default and nothing stated compute two different
# things, against the words - asserted still so, and mended in M1b by taking
# them off this list. LEFT_AS_FOUND differs and is a decision, not a defect.
# READ_THE_SAME is a finding that computes the same both ways.
KNOWN_DEFECTIVE = {
    # Empty since stage 6b's M1b mended them all (tests/test_seeded_defaults.py).
}
# Of those, the ones whose defect is the default itself, not how it is read.
BLANK_BY_ITS_WORDS = set()
LEFT_AS_FOUND = {
    ("heat.stack_1d", "nodes"):
        "declared once, 20 - what every door seeds and every shipped stack "
        "states (M1b, Gate's word); the code's fallback for a stack built "
        "with no settings stays 10: at 20 it left the 21 domain cases "
        "identical but moved seven held test numbers (test_physical_contract "
        "6, test_reductions 1), so by Gate's rule it is not moved",
}
READ_THE_SAME = {
    ("heat.stack_1d", "geometry"): "'auto' is taken for absent",
    ("thermal_stress.constrained_1d", "constraint"):
        "the class's own constraint is 1.0, the default",
    ("fatigue.miner", "amplitude_from"):
        "only 'turbulence' is asked for; blank and absent are alike",
}


class TheScanBehindN1(unittest.TestCase):
    """Gate's ruling on the review's N1: the scan is kept as a test. Every
    finding is one the lists above name, and every name there is still found
    - so a new defect cannot arrive unseen, and a mended one has to leave its
    list."""

    def test_every_finding_is_listed_and_every_listed_one_is_still_found(self):
        import seeded_defaults
        found = {(method, name) for method, name, _why in seeded_defaults.scan()}
        listed = set(KNOWN_DEFECTIVE) | set(LEFT_AS_FOUND) | set(READ_THE_SAME)
        self.assertEqual(sorted(found - listed), [],
                         "a seeded default computes otherwise than nothing "
                         "stated, and no list names it")
        self.assertEqual(sorted(listed - found), [],
                         "a listed finding is no longer found: mended ones "
                         "leave the list")
        # And none of the stress methods: they are what N1 mended.
        self.assertFalse([f for f in found if f[0].startswith("thermal_stress")
                          and f not in READ_THE_SAME])

    def test_the_tables_agree(self):
        defective = {(f"{c}.{m}", n) for (c, m, n), how in ZERO_MEANS.items()
                     if how == "defective"}
        self.assertTrue(defective <= set(KNOWN_DEFECTIVE),
                        sorted(defective - set(KNOWN_DEFECTIVE)))

# What the words say, found in a parameter's label and help.
SAYS_WHAT_ZERO_MEANS = re.compile(r"\bzero\b|nothing accumulates at", re.I)


class TheTableOfZeros(unittest.TestCase):
    """The scan behind N1, kept: every parameter of a ready method whose
    words say what its zero means is in `ZERO_MEANS`, with how it is read. A
    new one fails here until someone has read where it is used."""

    def test_every_zero_the_catalogue_describes_is_in_the_table(self):
        found = set()
        for cap in g4catalog.CAPABILITIES:
            for method in cap.methods:
                if not method.ready():
                    continue
                for param in method.params:
                    words = f"{param.label} {param.help}"
                    if param.default in (0, 0.0) and not isinstance(
                            param.default, bool) and \
                            SAYS_WHAT_ZERO_MEANS.search(words):
                        found.add((cap.id, method.id, param.name))
        self.assertEqual(sorted(found - set(ZERO_MEANS)), [],
                         "a parameter says what its zero means and nobody has "
                         "read how its domain reads it: add it to ZERO_MEANS")
        self.assertEqual(sorted(set(ZERO_MEANS) - found), [],
                         "ZERO_MEANS names what the catalogue no longer says")

    def test_the_ones_read_with_stated_or_are(self):
        import g4flow
        for (capability, method, name), how in ZERO_MEANS.items():
            if how != "stated_or":
                continue
            cls = D[f"{capability}.{method}"]
            sources = [__import__("inspect").getsource(k) for k in cls.__mro__
                       if issubclass(k, g4domain.Domain)
                       and k is not g4domain.Domain]
            if capability == "flow_network":
                sources.append(__import__("inspect").getsource(
                    g4flow._fluid_density))
            said = re.compile(r'stated_or\(\s*"%s"' % re.escape(name))
            self.assertTrue(any(said.search(s) for s in sources),
                            f"{capability}.{method} reads {name} otherwise")

    def test_a_parameter_whose_words_say_blank_defaults_to_blank(self):
        # motion.rate_limited's start said "Blank takes it from the geometry"
        # over a default of 0.0, which every door wrote in, until M1b.
        checked = 0
        for cap in g4catalog.CAPABILITIES:
            for method in cap.methods:
                if not method.ready():
                    continue
                for param in method.params:
                    if re.search(r"\b(blank|empty)\b", param.help or "", re.I):
                        known = (f"{cap.id}.{method.id}", param.name) in \
                            BLANK_BY_ITS_WORDS
                        self.assertEqual(param.default in (None, ""), not known,
                                         f"{cap.id}.{method.id} {param.name}")
                        checked += 1
        self.assertGreaterEqual(checked, 9)

    def test_the_stress_free_temperature_is_one_number(self):
        # Review N1: the catalogue's seeded 293.15 K and the method stated
        # with nothing (the body's own start) said two different things.
        for method in ("gradient_1d", "free_expansion", "constrained_1d"):
            param = next(p for p in g4catalog.capability("thermal_stress")
                         .method(method).params
                         if p.name == "stress_free_temperature")
            self.assertEqual(param.default, 0.0)
            self.assertIn("Zero takes the body's own starting temperature",
                          param.help)


class TheResultsPageReadsByTheStudysRule(unittest.TestCase):
    """M2's first review, X1: the results page kept its own copy of the rule a
    goal is read by, and the delimiting M2 gave the study types' did not reach
    it - the two differed in 15 of 12,635 (quantity, body) pairs, and the
    page's field tint coloured bodies by other quantities (01's Rod by its
    position, 07's electrodes by moles of zirconia)."""

    class Recorded:
        def __init__(self, *names):
            self.data = {name: [(0.0, 1.0)] for name in names}

    def test_the_page_has_no_matcher_of_its_own(self):
        # One rule, one place (M1's lesson: no second copy of a check).
        import inspect
        import g4interview
        self.assertFalse(hasattr(g4interview, "_series_for"))
        source = inspect.getsource(g4interview)
        self.assertNotIn('endswith(f"{quantity}@', source)
        # Three readings by the study types' rule: series_for, and since
        # stage 7 goal_signal, the one way a goal is read (a bare share
        # completed by its criterion).
        self.assertEqual(source.count("g4studytypes.series_for(")
                         + source.count("g4studytypes.goal_signal("), 3)

    def test_a_longer_quantity_ending_in_the_goals_is_no_answer(self):
        import g4studytypes
        for recorded, quantity, body in (
                (("x.some_mesh_deficit@Fuel",), "mesh_deficit", "Fuel"),
                (("model.reactivity@Core",), "activity", "Core"),
                (("model.current_density@Anode",), "density", "Anode"),
                (("model.conduction_velocity@Cell1",), "velocity", "Cell1")):
            with self.subTest(quantity=quantity):
                result = self.Recorded(*recorded)
                self.assertIsNone(g4studytypes.series_for(result, quantity, body))
        result = self.Recorded("model.reactivity@Core", "engine.activity@Core")
        self.assertEqual(g4studytypes.series_for(result, "activity", "Core"),
                         "engine.activity@Core")

    def test_a_body_s_own_states_are_still_offered_to_tint_by(self):
        # M2's second review, Y1: offering only what STATE_NAMES can map cost
        # 25 of the 27 studies their tint offers - a repository's nuclides, a
        # cell's C1..C6, a plate's T1..T20 - and bought nothing, since the
        # delimited series_for is what stops a short name being read on
        # another body.
        import g4interview
        import g4studytypes
        for state in ("C1", "Am241", "T20", "soc", "a", "usage"):
            with self.subTest(state=state):
                self.assertEqual(g4interview._quantity_of(f"model:Core:{state}"),
                                 (state, "Core"))
        self.assertEqual(g4interview._quantity_of("model.position@Rod"),
                         ("position", "Rod"))
        result = self.Recorded("model:Core:C1", "model.position@Rod",
                               "model.moles.Zirconia@Anode")
        self.assertEqual(g4studytypes.series_for(result, "C1", "Core"),
                         "model:Core:C1")
        self.assertIsNone(g4studytypes.series_for(result, "C1", "Rod"))
        self.assertIsNone(g4studytypes.series_for(result, "a", "Anode"))

    def test_a_state_is_offered_under_the_quantity_it_is(self):
        import g4interview
        import g4studytypes
        self.assertEqual(g4interview._quantity_of("model:Core:n"),
                         ("neutron_power", "Core"))
        self.assertEqual(g4interview._quantity_of("model:Fuel:T"),
                         ("temperature", "Fuel"))
        # 01_msr tinted by `n`: Rod was coloured by its position, and is not
        # now - the delimited match, not a shorter tint list (Y1)
        result = self.Recorded("model:Core:n", "model.position@Rod")
        self.assertEqual(g4studytypes.series_for(result, "neutron_power", "Core"),
                         "model:Core:n")
        self.assertIsNone(g4studytypes.series_for(result, "neutron_power", "Rod"))

    def test_the_ten_pairs_y1_counted_read_as_they_were_counted(self):
        """Y1's resolution counts ten (offer, body) pairs that read something
        else against `2a82afb`: four misfires closing, four the rename, two
        gains (review 8, B9; Gate: the test asserts the counts it is said to).
        Each is asserted here as it reads today, on the recorded names each
        study records for it - the page's own offers (`_quantity_of`, which
        `_tintable` reads) and reading (`series_for`)."""
        import g4interview
        import g4studytypes

        def offers(result):
            return {g4interview._quantity_of(name)[0] for name in result.data}
        msr = self.Recorded("model:Core:n", "model.neutron_power@Core",
                            "model.position@Rod",
                            "model.creep_life_fraction@Vessel")
        solid_state = self.Recorded("model.moles.Zirconia@Anode",
                                    "model.moles.Zirconia@Cathode")
        chip = self.Recorded("model:Die:n")
        satellite = self.Recorded("model:Avionics:n")
        closed = [(msr, "n", "Rod"), (msr, "n", "Vessel"),
                  (solid_state, "a", "Anode"), (solid_state, "a", "Cathode")]
        for result, quantity, body in closed:           # four misfires closing
            with self.subTest(pair=f"{quantity}@{body}"):
                self.assertIsNone(g4studytypes.series_for(result, quantity, body))
        for result in (msr, chip, satellite):           # the rename, three offers
            with self.subTest(offers=sorted(result.data)):
                self.assertNotIn("n", offers(result))
                self.assertIn("neutron_power", offers(result))
        self.assertEqual(g4studytypes.series_for(msr, "neutron_power", "Core"),
                         "model:Core:n")                # and the fourth
        self.assertEqual(g4studytypes.series_for(chip, "neutron_power", "Die"),
                         "model:Die:n")                 # the two gains
        self.assertEqual(g4studytypes.series_for(satellite, "neutron_power",
                                                 "Avionics"), "model:Avionics:n")

    def test_a_state_the_catalogue_names_is_offered_renamed_not_lost(self):
        """The offer `n` became the offer `neutron_power` - ONE RENAME.

        Counted against `2a82afb`, three studies (01, 15, 19) stop offering
        `n` and two start offering `neutron_power` - 01 offered it already,
        from its port. Three losses and two gains is what a count says; what
        HAPPENED is that a state is offered under the name of the quantity it
        is, once, instead of twice under two names. What this holds is the
        mapping that makes it so; the ten pairs the count found are each held
        in `test_the_ten_pairs_y1_counted_read_as_they_were_counted`."""
        import g4interview
        # the pair, on the one recorded name: `n` is gone AS AN OFFER and
        # `neutron_power` is what it is offered as - the same series either way
        quantity, body = g4interview._quantity_of("model:Core:n")
        self.assertEqual((quantity, body), ("neutron_power", "Core"))
        self.assertNotEqual(quantity, "n")
        # and a state the catalogue does NOT name keeps its own name, so the
        # rename is the catalogue's doing and not a rule about short names
        self.assertEqual(g4interview._quantity_of("model:Core:C1"),
                         ("C1", "Core"))


class ADeficitNothingMeshesBeforeTheClockIsRefused(unittest.TestCase):
    """M2's first review, X2: a meshing engine asked after the clock makes its
    mesh when first asked, so the record holds no deficit until then - the
    compile took a goal on it that the study then read as not recorded."""

    def test_a_goal_on_a_deficit_whose_mesh_comes_after_the_clock(self):
        path = os.path.join(ROOT, "examples", "engines", "wall_study.json")
        for usage, refused in (("per_step", False), ("precompute", False),
                               ("post", True), ("on_trigger", True)):
            with self.subTest(usage=usage):
                study = g4study.Study.load(path)
                study.goals = [g4study.Goal(quantity="mesh_deficit", where=["Lower"])]
                study.engine_uses[0].usage = usage
                if usage == "on_trigger":
                    study.engine_uses[0].params = dict(
                        study.engine_uses[0].params, trigger="t > 0")
                plan = g4compile.compile_study(study, study.spec())
                said = [p for p in plan.problems if "mesh_deficit" in p]
                if refused:
                    self.assertTrue(said, plan.problems)
                    self.assertIn(f"is asked '{usage}' - after the clock", said[0])
                else:
                    self.assertEqual(said, [])


if __name__ == "__main__":
    program = unittest.main(exit=False, verbosity=1)
    if program.result.wasSuccessful():
        print("\nWHAT EVERY DOOR SEEDS IS WHAT NOTHING STATED IS, OR IT IS LISTED")
    sys.exit(0 if program.result.wasSuccessful() else 1)
