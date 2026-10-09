"""
Stage 7b, M0c: a property a method needs is known, stated, or refused at
compile - and a default it computes on is said.

    python tests/test_property_reads.py
"""
import ast
import glob
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import g4blocks  # noqa: E402,F401
import g4compile  # noqa: E402
import g4domain  # noqa: E402
import g4gen  # noqa: E402
import g4molecule  # noqa: E402
import g4regions  # noqa: E402
import g4study  # noqa: E402
from g4domain import (BODY, OPTIONAL, REQUIRED, REQUIRED_FROM_M0B,  # noqa: E402
                      SETTING)


def tank(material="H2O", density=1.0, name="Tank"):
    """One box of one substance, which knows what that substance knows."""
    config = g4gen.default_config()
    config["volumes"] = [
        {"name": name, "shape": "box", "mother": "World", "unit": "cm",
         "params": {"half_x": 5.0, "half_y": 5.0, "half_z": 5.0},
         "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
         "material": "G4_WATER", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions[name].mixture = g4molecule.Mixture(
        [(g4molecule.lookup(material), 1)], density=density)
    return spec


def study(*uses, quantity="temperature_max", body="Tank", against=None):
    made = g4study.Study("M0c")
    made.goals = [g4study.Goal(quantity=quantity, where=[body], against=against)]
    for capability, method, params in uses:
        made.domains.append(g4study.Domain(
            capability=capability, method=method, where=[body],
            params=dict(params), why="asked for"))
    made.schedule.update(t_end=10, dt=1)
    return made


# What each method reads of a body's material and what it does where the
# material has none - measure 1 of the plan (probe/m0c/reads_scan_9531fd1.out),
# with Gate's condition: a zero is not a default.
MEASURED = {
    "heat.stack_1d": {"expansion": REQUIRED_FROM_M0B},
    "joule_heating.resistive": {"resistivity": 1e-7},
    "joule_heating.spatial_1d": {"resistivity": 1e-7},
    "flow_network.natural_circulation": {"expansion": 2e-4},
    "phase_change.enthalpy": {"melting_point": 1700.0},
    "ablation.surface_energy_balance": {"emissivity": 0.85},
    "thermal_stress.free_expansion": {"expansion": REQUIRED, "youngs_modulus": REQUIRED,
                                      "poisson_ratio": 0.3, "yield_strength": OPTIONAL},
    "thermal_stress.constrained_1d": {"expansion": REQUIRED, "youngs_modulus": REQUIRED,
                                      "poisson_ratio": 0.3, "yield_strength": OPTIONAL},
    "thermal_stress.gradient_1d": {"expansion": REQUIRED, "youngs_modulus": REQUIRED,
                                   "poisson_ratio": 0.3, "yield_strength": OPTIONAL},
    "contact.elastic_1d": {"youngs_modulus": REQUIRED, "poisson_ratio": 0.3},
    "creep.norton": {"youngs_modulus": REQUIRED_FROM_M0B},
    "fatigue.miner": {"yield_strength": 2e8},
    "lattice_damage.niel_dpa": {"displacement_energy": SETTING},
}

# A body's own conductivity, specific heat and density, read through the body
# (always answered - a mixing estimate at worst), by the call that reads them.
BODY_CALLS = {"conductivity": "conductivity", "thermal_conductivity": "conductivity",
              "heat_capacity": "specific_heat", "density": "density", "mass_kg": "density"}
READERS = ("material", "material_known", "material_found")


def method_classes():
    """(module, class node, class) for every domain class with an ID."""
    out = []
    for path in sorted(glob.glob(os.path.join(ROOT, "g4*.py"))):
        with open(path, encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
        module = os.path.basename(path)[:-3]
        for node in tree.body:
            if not isinstance(node, ast.ClassDef):
                continue
            if not any(isinstance(st, ast.Assign) and any(
                    getattr(t, "id", None) == "ID" for t in st.targets) for st in node.body):
                continue
            cls = getattr(__import__(module), node.name, None)
            if isinstance(cls, type) and issubclass(cls, g4domain.Domain) \
                    and cls is not g4domain.Domain:
                out.append((module, node, cls))
    return out


def reads_in(node):
    """(direct calls, {property: how}) a class's own code makes."""
    direct, read = [], {}
    for call in ast.walk(node):
        if not isinstance(call, ast.Call):
            continue
        f = call.func
        name = f.id if isinstance(f, ast.Name) else getattr(f, "attr", None)
        if name in ("material_value", "material_property") or (
                name == "material_known" and isinstance(f, ast.Name)):
            direct.append((name, call.lineno))
        elif name in READERS and isinstance(f, ast.Attribute) and len(call.args) >= 2 \
                and isinstance(call.args[1], ast.Constant):
            read.setdefault(call.args[1].value, set()).add(name)
        elif name in BODY_CALLS and isinstance(f, ast.Attribute) and not call.args:
            read.setdefault(BODY_CALLS[name], set()).add("body")
    return direct, read


class EachMethodReadsFromItsTable(unittest.TestCase):
    """(A): one READS table per method, and the code reads its defaults from
    it - so the table and the code cannot disagree."""

    def test_no_method_reads_a_material_past_its_table(self):
        for module, node, cls in method_classes():
            direct, _read = reads_in(node)
            with self.subTest(method=cls.__name__):
                self.assertEqual(direct, [], f"{module}.{cls.__name__} reads a material "
                                 "property past its READS table")

    def test_every_property_read_is_in_the_table_and_every_entry_is_read(self):
        nodes = {cls: node for _m, node, cls in method_classes()}
        for module, node, cls in method_classes():
            _direct, read = reads_in(node)
            table = cls.READS
            with self.subTest(method=cls.__name__):
                for name, how in read.items():
                    self.assertIn(name, table, f"{cls.__name__} reads {name}")
                    if how == {"body"}:
                        self.assertEqual(table[name], BODY, (cls.__name__, name))
                # an entry of its own, read by it or a method it inherits
                own = cls.__dict__.get("READS", {})
                seen = set()
                for klass in cls.__mro__:
                    if klass in nodes:
                        seen |= set(reads_in(nodes[klass])[1])
                        seen |= {c.value for c in ast.walk(nodes[klass])
                                 if isinstance(c, ast.Constant) and isinstance(c.value, str)}
                for name in own:
                    self.assertIn(name, seen, f"{cls.__name__}'s READS names {name}, "
                                  "which nothing in it reads")

    def test_each_rule_is_a_default_or_one_of_the_words(self):
        for _module, _node, cls in method_classes():
            for name, rule in cls.READS.items():
                with self.subTest(method=cls.__name__, property=name):
                    self.assertTrue(
                        rule in (REQUIRED, REQUIRED_FROM_M0B, OPTIONAL, BODY, SETTING)
                        or (isinstance(rule, float) and rule != 0.0), rule)

    def test_the_tables_hold_what_was_measured(self):
        by_id = {cls.ID: cls for _m, _n, cls in method_classes()}
        for ident, expected in MEASURED.items():
            with self.subTest(method=ident):
                table = {k: v for k, v in by_id[ident].READS.items() if v != BODY}
                self.assertEqual(table, expected)
        # and nothing else reads a material property but through its body
        others = {cls.ID: {k: v for k, v in cls.READS.items() if v != BODY}
                  for _m, _n, cls in method_classes() if cls.ID not in MEASURED}
        self.assertEqual({k: v for k, v in others.items() if v}, {})

    def test_the_code_reads_its_default_from_the_table(self):
        import g4elec
        spec = tank()
        region = spec.regions["Tank"]
        method = g4elec.JouleHeating(where=["Tank"])
        self.assertEqual(method.material(region, "resistivity", 300.0), 1e-7)
        kept = g4elec.JouleHeating.READS
        try:
            g4elec.JouleHeating.READS = dict(kept, resistivity=3e-7)
            self.assertEqual(method.material(region, "resistivity", 300.0), 3e-7)
        finally:
            g4elec.JouleHeating.READS = kept
        with self.assertRaises(KeyError):
            method.material(region, "viscosity", 300.0)


class AStudySaysWhatItUses(unittest.TestCase):
    """(B1): g4study.properties_used(study, spec) -> {body: {property:
    [PropertyUse(method, rule, stated)]}} - the one gathering the window reads,
    made of each method's own `property_uses`, which the compile check reads."""

    def test_a_stress_method_on_a_body_lists_what_it_reads_and_how(self):
        made = study(("heat", "stack_1d", {"nodes": 6}),
                     ("thermal_stress", "gradient_1d", {"youngs_modulus": 2e11}))
        used = g4study.properties_used(made, tank())["Tank"]
        self.assertEqual(used["expansion"],
                         [g4study.PropertyUse("thermal_stress.gradient_1d", REQUIRED, None)])
        self.assertEqual(used["youngs_modulus"],
                         [g4study.PropertyUse("thermal_stress.gradient_1d", REQUIRED, 2e11)])
        self.assertEqual(used["poisson_ratio"],
                         [g4study.PropertyUse("thermal_stress.gradient_1d", 0.3, None)])
        self.assertIn(g4study.PropertyUse("heat.stack_1d", BODY, None), used["conductivity"])

    def test_a_goal_judged_against_a_stand_in_names_the_property(self):
        made = study(("heat", "lumped", {}), quantity="temperature_max",
                     against="melt_generic")
        used = g4study.properties_used(made, tank())["Tank"]
        self.assertEqual(used["melting_point"],
                         [g4study.PropertyUse("goal temperature_max against melt_generic",
                                              g4study.STANDS_IN, None)])

    def test_only_the_bodies_a_method_acts_in(self):
        made = study(("heat", "lumped", {}))
        used = g4study.properties_used(made, tank())
        self.assertEqual(set(used), {"Tank"})
        self.assertNotIn("youngs_modulus", used["Tank"])


class TheCompileAsksForWhatAMethodNeeds(unittest.TestCase):
    """(B): REQUIRED and nothing gives it - refused at compile, by name,
    before the method's own run-time check; a default computed on - said."""

    def test_a_required_property_nothing_gives_is_refused_by_name(self):
        made = study(("heat", "stack_1d", {"nodes": 6}),
                     ("thermal_stress", "gradient_1d", {"expansion": 1e-5}))
        plan = g4compile.compile_study(made, tank())
        self.assertIn(
            "thermal_stress.gradient_1d in Tank: nothing gives Tank a Young's modulus - "
            "the method states none and its material has none, and read as zero it "
            "would compute a stress of nothing. State youngs_modulus on the method, "
            "or give the material one.", plan.problems)

    def test_the_compile_check_fires_before_the_methods_own(self):
        import g4mech
        calls = []
        kept = g4mech.ThermalStressFree._constants_known
        g4mech.ThermalStressFree._constants_known = lambda self, region: calls.append(region)
        try:
            made = study(("heat", "stack_1d", {"nodes": 6}),
                         ("thermal_stress", "gradient_1d", {"expansion": 1e-5}))
            plan = g4compile.compile_study(made, tank())
        finally:
            g4mech.ThermalStressFree._constants_known = kept
        self.assertEqual(calls, [])
        self.assertTrue(any("nothing gives Tank a Young's modulus" in p for p in plan.problems))

    def test_the_resolver_reads_it_as_an_input_nobody_gave(self):
        made = study(("heat", "stack_1d", {"nodes": 6}),
                     ("thermal_stress", "gradient_1d", {"expansion": 1e-5}))
        refused = g4compile.refusal(made, tank())
        self.assertEqual(refused.kind, "input")
        self.assertEqual((refused.record.capability, refused.record.method),
                         ("thermal_stress", "gradient_1d"))

    def test_contact_without_a_modulus_is_refused_at_compile_not_at_the_run(self):
        # a pellet in its cladding, both water - which has no modulus, and
        # contact read it only at the run (_properties) until M0c
        config = g4gen.default_config()
        config["volumes"] = [
            {"name": "Fuel", "shape": "tube", "mother": "World", "unit": "cm",
             "params": {"rmax": 0.41, "half_z": 1.0}, "pos": {"x": 0, "y": 0, "z": 0},
             "pos_unit": "cm", "material": "G4_WATER", "sensitive": True},
            {"name": "Clad", "shape": "tube", "mother": "World", "unit": "cm",
             "params": {"rmin": 0.41, "rmax": 0.475, "half_z": 1.0},
             "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
             "material": "G4_WATER", "sensitive": True}]
        spec = g4regions.SystemSpec.from_config(config)
        for name in ("Fuel", "Clad"):
            spec.regions[name].mixture = g4molecule.Mixture(
                [(g4molecule.lookup("H2O"), 1)], density=1.0)
        made = g4study.Study("M0c")
        made.goals = [g4study.Goal(quantity="temperature_max", where=["Fuel"])]
        for capability, method, where, params in (
                ("heat", "stack_1d", ["Fuel"], {"nodes": 6, "geometry": "cylindrical"}),
                ("heat", "stack_1d", ["Clad"], {"nodes": 3, "geometry": "cylindrical"}),
                ("contact", "elastic_1d", ["Fuel", "Clad"],
                 {"roughness": 2e-6, "asperity_slope": 0.1, "microhardness": 1.5e9})):
            made.domains.append(g4study.Domain(capability=capability, method=method,
                                               where=where, params=params, why="asked for"))
        made.schedule.update(t_end=10, dt=1)
        plan = g4compile.compile_study(made, spec)
        self.assertTrue(any(p.startswith("contact.elastic_1d in Fuel: nothing gives Fuel "
                                         "a Young's modulus") for p in plan.problems),
                        plan.problems)

    def test_a_default_computed_on_is_said_and_the_number_kept(self):
        made = study(("heat", "lumped", {}), ("joule_heating", "resistive", {}))
        plan = g4compile.compile_study(made, tank())
        self.assertIn("joule_heating.resistive in Tank computes on resistivity 1e-07, "
                      "the method's own default: Tank's material has none. State it on "
                      "the method, or give the material one.", plan.notes)

    def test_a_default_stated_or_known_is_not_said(self):
        made = study(("heat", "lumped", {}), ("joule_heating", "resistive",
                                              {"resistivity": 2e-7}))
        plan = g4compile.compile_study(made, tank())
        self.assertFalse(any("computes on resistivity" in n for n in plan.notes))
        made = study(("heat", "lumped", {}), ("joule_heating", "resistive", {}))
        plan = g4compile.compile_study(made, tank("Zr", 6.5))
        self.assertFalse(any("computes on resistivity" in n for n in plan.notes))

    def test_a_zero_that_is_no_default_is_refused_since_m0b(self):
        # Gate's condition on M0c: said as no default until M0b, refused since.
        made = study(("heat", "lumped", {}), ("creep", "norton", {}))
        plan = g4compile.compile_study(made, tank())
        self.assertTrue(any(p.startswith("creep.norton in Tank: nothing gives Tank a ")
                            for p in plan.problems), plan.problems)
        self.assertFalse([n for n in plan.notes if "refused from M0b" in n])


class ARefusalAndANoteLandAsAnUnfitDoes(unittest.TestCase):
    """Gate's condition on M0c's design: a REQUIRED-and-missing refusal and a
    default said reach the plan - and the review step, which prints
    plan.problems and plan.notes as they are (g4interview, "Can it run?") -
    the way a method's own Unfit does: in its place, by its record, of its
    kind. One refused row, one said row, beside an Unfit for comparison."""

    ROWS = (   # (row, the study, where it lands, the refusal's kind, words)
        ("an Unfit, for comparison",
         lambda: study(("heat", "lumped", {}), ("thermal_stress", "gradient_1d",
                                                 {"expansion": 1e-5, "youngs_modulus": 2e11})),
         "problems", "unfit", "thermal_stress.gradient_1d in Tank: this is the stress"),
        ("refused: a required property nothing gives",
         lambda: study(("heat", "stack_1d", {"nodes": 6}),
                       ("thermal_stress", "gradient_1d", {"expansion": 1e-5})),
         "problems", "input", "thermal_stress.gradient_1d in Tank: nothing gives Tank a "
                              "Young's modulus"),
        ("said: a default computed on",
         lambda: study(("heat", "lumped", {}), ("joule_heating", "resistive", {})),
         "notes", None, "joule_heating.resistive in Tank computes on resistivity 1e-07"),
    )

    def test_each_row_lands_where_its_kind_does(self):
        for row, made, where, kind, words in self.ROWS:
            with self.subTest(row=row):
                plan = g4compile.compile_study(made(), tank())
                landed = [line for line in getattr(plan, where) if line.startswith(words)]
                self.assertEqual(len(landed), 1, (row, plan.problems, plan.notes))
                refused = g4compile.refusal(made(), tank())
                if kind is None:
                    self.assertIsNone(refused, row)
                    continue
                self.assertEqual(refused.kind, kind, row)
                self.assertTrue(refused.words.startswith(words), row)
                self.assertEqual(refused.record.method, "gradient_1d", row)


def flibe():
    return g4molecule.material("FLiBe (Li-7)").mixture()


class ALiquidIsNotASolid(unittest.TestCase):
    """(1): each ready-made material states its phase; a mixture carries it
    by its label, and a solid's property on a liquid is n/a - not known."""

    def test_every_recipe_states_one(self):
        for recipe in g4molecule.MATERIALS:
            with self.subTest(recipe=recipe.name):
                self.assertIn(recipe.phase, ("solid", "liquid", "gas"))
        by = {r.name: r.phase for r in g4molecule.MATERIALS}
        self.assertEqual((by["Liquid sodium"], by["FLiBe (Li-7)"], by["Light water"],
                          by["Air"], by["316 stainless steel"]),
                         ("liquid", "liquid", "liquid", "gas", "solid"))

    def test_flibe_is_a_liquid_and_has_no_modulus(self):
        import g4props
        mixture = flibe()
        self.assertEqual(mixture.dominant_phase(), "liquid")
        modulus = g4props.mixture_property("youngs_modulus", mixture)
        self.assertEqual(modulus.tier, "n/a")
        self.assertFalse(modulus.known())

    def test_the_phase_goes_with_the_label_through_a_save(self):
        again = g4molecule.Mixture.from_dict(flibe().to_dict(measured=True))
        self.assertEqual((again.label, again.dominant_phase()), ("FLiBe (Li-7)", "liquid"))
        picked, note = g4molecule.picked_mixture(
            "FLiBe (Li-7)", [(m.name, x) for m, x in flibe().components], flibe().density)
        self.assertEqual((picked.dominant_phase(), note), ("liquid", None))

    def test_a_mixture_of_parts_reads_its_largest_part_as_before(self):
        parts = g4molecule.Mixture([(m, x) for m, x in flibe().components], density=1.94)
        self.assertIsNone(parts.phase)
        self.assertEqual(parts.dominant_phase(), "solid")

    def test_a_stress_method_on_flibe_is_refused_by_name(self):
        spec = tank()
        spec.regions["Tank"].mixture = flibe()
        made = study(("heat", "stack_1d", {"nodes": 6}),
                     ("thermal_stress", "gradient_1d", {"expansion": 1e-5}))
        plan = g4compile.compile_study(made, spec)
        self.assertTrue(any(p.startswith("thermal_stress.gradient_1d in Tank: nothing gives "
                                         "Tank a Young's modulus") for p in plan.problems),
                        plan.problems)


class AShippedLiquidReadsAsALiquid(unittest.TestCase):
    """Review 6, F1, inverted by M0b as it said it would be: the phase is
    carried by a label or a stated phase, and the re-made files carry them -
    01's Jacket and 02's Breeder by their materials' names, 01's Core (a fuel
    salt no ready-made material matches) by its stated phase. A mixture of
    parts with neither still reads as its largest part."""

    def test_liquid_sodium_and_flibe_by_their_parts(self):
        sodium = g4molecule.material("Liquid sodium").mixture()
        for made in (sodium, flibe()):
            parts = g4molecule.Mixture([(m, x) for m, x in made.components],
                                       density=made.density)
            with self.subTest(material=made.label):
                self.assertIsNone(parts.phase)
                self.assertEqual(parts.dominant_phase(), "solid")

    def test_the_shipped_liquids_read_liquid(self):
        for name, body, label in (("01_msr.json", "Jacket", "Liquid sodium"),
                                  ("01_msr.json", "Core", None),
                                  ("02_fusion.json", "Breeder", "FLiBe (Li-7)")):
            spec = g4study.Study.load(os.path.join(ROOT, "studies", name)).spec()
            with self.subTest(study=name, body=body):
                mixture = spec.regions[body].mixture
                self.assertEqual(mixture.label, label)
                self.assertEqual(mixture.dominant_phase(), "liquid")


class ANameThatIsNoPropertyIsRefused(unittest.TestCase):
    """(3): refused by name, never answered with zero."""

    def test_asked_of_a_mixture(self):
        import g4props
        with self.assertRaises(g4props.PropertyError) as caught:
            g4props.mixture_property("densty", flibe())
        self.assertIsInstance(caught.exception, ValueError)
        self.assertIn("'densty' is not a material property this app holds", str(caught.exception))
        self.assertIn("youngs_modulus", str(caught.exception))

    def test_stated_for_a_mixture(self):
        import g4props
        with self.assertRaises(g4props.PropertyError):
            flibe().state("densty", 1.0)


class NotApplicableIsNoValue(unittest.TestCase):
    """(4): n/a is neither known nor trustworthy, and is listed to give."""

    def test_n_a(self):
        import g4props
        value = g4props.Value("youngs_modulus", 0.0, "Pa", "n/a")
        self.assertFalse(value.known())
        self.assertFalse(value.trustworthy())
        self.assertIn("youngs_modulus", [v.name for v in g4props.unmeasured(flibe())])


class YoursIsStatedNotMeasured(unittest.TestCase):
    """(B2): a value a person states is tier "stated" - YOURS - beside the
    measured ones, kept through a save, never read back as measured."""

    def test_stated_beats_measured_and_says_whose(self):
        import g4props
        steel = g4molecule.material("316 stainless steel").mixture()
        before = g4props.mixture_property("yield_strength", steel)
        steel.state("yield_strength", 3.1e8, when="6 October 2026")
        after = g4props.mixture_property("yield_strength", steel)
        self.assertEqual((after.value, after.tier, after.source),
                         (3.1e8, "stated", "stated by you, 6 October 2026"))
        self.assertEqual(g4props.mixture_property("conductivity", steel).tier, "measured")
        steel.state("yield_strength", None)
        self.assertEqual(g4props.mixture_property("yield_strength", steel).value, before.value)

    def test_kept_through_a_save_as_stated(self):
        import g4props
        steel = g4molecule.material("316 stainless steel").mixture()
        steel.state("emissivity", 0.42)
        written = steel.to_dict(measured=True)
        self.assertEqual(written["stated"], {"emissivity": {
            "value": 0.42, "source": "stated by you", "when": None}})
        again = g4molecule.Mixture.from_dict(written)
        value = g4props.mixture_property("emissivity", again)
        self.assertEqual((value.value, value.tier), (0.42, "stated"))
        # the measured value stays the measured one, beside it
        self.assertEqual(again.properties["emissivity"], 0.35)

    def test_a_mixture_nobody_stated_for_writes_what_it_did(self):
        self.assertNotIn("stated", flibe().to_dict(measured=False))
        self.assertNotIn("stated", flibe().to_dict(measured=True))


class OneWordForATier(unittest.TestCase):
    """(B3): g4props.tier_word, the only word the window shows."""

    def test_each_tier(self):
        import g4props
        V = g4props.Value
        for value, word in ((V("k", 16.0, "", "measured"), "MEASURED"),
                            (V("k", 16.0, "", "derived"), "MEASURED"),
                            (V("k", 16.0, "", "mixed"), "ESTIMATE"),
                            (V("k", 16.0, "", "estimated"), "ESTIMATE"),
                            (V("k", 16.0, "", "class"), "ESTIMATE"),
                            (V("k", 0.0, "", "class"), "NOT KNOWN"),
                            (V("k", 0.0, "", "n/a"), "NOT KNOWN"),
                            (V("k", 3.0, "", "stated"), "YOURS"),
                            (None, "NOT KNOWN")):
            with self.subTest(tier=getattr(value, "tier", None)):
                self.assertEqual(g4props.tier_word(value), word)


class AWithheldSignalIsSaid(unittest.TestCase):
    """Gate's condition on 07: a margin withheld for want of a yield strength
    says so in the run's account, where the signal would be - which property
    of which material is not known."""

    def test_the_run_says_which_property_of_which_material(self):
        spec = tank("Al2O3", 3.9)
        made = study(("heat", "lumped", {}), ("thermal_stress", "constrained_1d", {}))
        made.schedule.update(t_end=2, dt=1)
        plan = g4compile.compile_study(made, spec)
        self.assertTrue(plan.ready(), plan.problems)
        result = plan.run()
        self.assertNotIn("model.yield_margin@Tank", result.data)
        what = spec.regions["Tank"].mixture.describe().split("   ")[0]
        self.assertEqual(result.withheld, {
            "model.yield_margin@Tank": f"no yield strength known for {what}"})
        self.assertIn(f"model.yield_margin@Tank withheld: no yield strength known for {what}",
                      result.summary())

    def test_a_margin_written_is_not_withheld(self):
        spec = tank("Al2O3", 3.9)
        made = study(("heat", "lumped", {}),
                     ("thermal_stress", "constrained_1d", {"yield_strength": 3e8}))
        made.schedule.update(t_end=2, dt=1)
        result = g4compile.compile_study(made, spec).run()
        self.assertEqual(result.withheld, {})
        self.assertIn("model.yield_margin@Tank", result.data)



class AValueNoMaterialHasIsRefused(unittest.TestCase):
    """Reviewer's H2 on piece 2's merge (problems_stage7b_review8.md), Gate's
    contract: each property states its range; a value outside it is refused
    by Mixture.state and by the compile, raising PropertyError in the words
    the window shows - never run to a meaningless number."""

    def refused(self, name, value):
        import g4props
        water = g4molecule.material("Light water").mixture()
        with self.assertRaises(g4props.PropertyError) as caught:
            water.state(name, value)
        self.assertNotIn(name, water.stated)
        return str(caught.exception)

    def test_every_property_states_a_range(self):
        import g4props
        self.assertEqual(sorted(g4props.RANGES), sorted(g4props.PROPERTIES))

    def test_state_refuses_in_the_words_the_window_shows(self):
        self.assertEqual(self.refused("conductivity", -5),
                         "conductivity -5 W/m/K is outside what any material has: above 0")
        self.assertEqual(self.refused("conductivity", 0),
                         "conductivity 0 W/m/K is outside what any material has: above 0")
        self.assertEqual(self.refused("poisson_ratio", 0.7),
                         "poisson_ratio 0.7 is outside what any material has: between -1 and 0.5")
        self.assertEqual(self.refused("displacement_energy", -5),
                         "displacement_energy -5 eV is outside what any material has: above 0")
        self.assertIn("is outside what any material has", self.refused("specific_heat", float("nan")))

    def test_a_value_inside_is_taken(self):
        water = g4molecule.material("Light water").mixture()
        for name, value in (("expansion", -5e-6), ("poisson_ratio", -1.0), ("poisson_ratio", 0.5),
                            ("emissivity", 0.0), ("emissivity", 1.0), ("conductivity", 1e-3)):
            water.state(name, value)
            self.assertEqual(water.stated[name][0], value)

    def test_the_library_holds_nothing_outside(self):
        import g4props
        for substance, values in g4props.SUBSTANCES.items():
            for name, value in values.items():
                self.assertIsNone(g4props.range_refusal(name, value), (substance, name))
        for recipe in g4molecule.MATERIALS:
            for name, value in (getattr(recipe, "properties", None) or {}).items():
                self.assertIsNone(g4props.range_refusal(name, value), (recipe.name, name))

    def test_a_file_that_states_one_opens_and_is_refused_at_compile(self):
        mixture = g4molecule.Mixture.from_dict({
            "components": [["H2O", 1]], "density": 1.0,
            "stated": {"conductivity": {"value": -5, "source": "stated by you"}}})
        self.assertEqual(mixture.stated["conductivity"][0], -5.0)
        spec = tank()
        spec.regions["Tank"].mixture = mixture
        plan = g4compile.compile_study(study(("heat", "stack_1d", {"nodes": 6})), spec)
        self.assertIn("Tank: conductivity -5 W/m/K is outside what any material has: above 0",
                      plan.problems)
        self.assertFalse(plan.ready())

    def test_a_name_that_is_no_property_is_refused_at_load(self):
        # Reviewer's J1 on the merge: only a range refusal is kept as written.
        import g4props
        with self.assertRaises(g4props.PropertyError) as caught:
            g4molecule.Mixture.from_dict({
                "components": [["H2O", 1]], "density": 1.0,
                "stated": {"conductivty": {"value": 30, "source": "stated by you"}}})
        self.assertIn("conductivty", str(caught.exception))

    def test_the_refusal_says_every_digit_the_value_has(self):
        # Reviewer's J3 on the merge: 0.5000001 is not refused as "0.5".
        self.assertEqual(self.refused("poisson_ratio", 0.5000001),
                         "poisson_ratio 0.5000001 is outside what any material has: "
                         "between -1 and 0.5")
        self.assertEqual(self.refused("emissivity", 1.0000001),
                         "emissivity 1.0000001 is outside what any material has: "
                         "between 0 and 1")
        # The nearest float above 0.5 is said as itself, never as "0.5".
        self.assertEqual(self.refused("poisson_ratio", 0.5000000000000001),
                         "poisson_ratio 0.5000000000000001 is outside what any "
                         "material has: between -1 and 0.5")

    def test_a_mixtures_own_value_is_refused_at_compile(self):
        spec = tank()
        spec.regions["Tank"].mixture.specific_heat = -1.0
        plan = g4compile.compile_study(study(("heat", "stack_1d", {"nodes": 6})), spec)
        self.assertIn("Tank: specific_heat -1 J/kg/K is outside what any material has: above 0",
                      plan.problems)

    def test_a_value_stated_on_a_method_is_refused_at_compile(self):
        made = study(("heat", "stack_1d", {"nodes": 6}),
                     ("thermal_stress", "gradient_1d", {"expansion": 1e-5,
                                                        "youngs_modulus": -2e11}))
        plan = g4compile.compile_study(made, tank())
        self.assertIn("thermal_stress.gradient_1d in Tank: youngs_modulus -2e+11 Pa is "
                      "outside what any material has: above 0", plan.problems)

    def test_the_shipped_files_are_inside(self):
        for path in sorted(glob.glob(os.path.join(ROOT, "studies", "*.json"))) + sorted(
                glob.glob(os.path.join(ROOT, "examples", "engines", "*study*.json"))):
            spec = g4study.Study.load(path).spec()
            self.assertEqual(g4study.properties_out_of_range(spec), "", path)

if __name__ == "__main__":
    print("A PROPERTY A METHOD NEEDS IS KNOWN, STATED, OR REFUSED AT COMPILE")
    unittest.main(verbosity=1)
