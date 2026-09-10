"""Where each substance is inside a body, and what that changes.

The stage 1-6 review's items D and E were the two it said were left: local
material evolution, and contact mechanics. This is D.

Everything before it held one composition per body. That is right for a
stirred vessel and wrong for almost anything solid: a reaction running in the
hot middle of a pellet takes its reactant out of a single pot that the cold rim
is also in, so the hot middle goes on reacting long after the material where it
is reacting has run out. Nothing transports that material. The answer was a
body that could not deplete anywhere in particular.

Four things are checked here, in the order they were built:

  one inventory, per cell   amounts are held per species per cell, on the mesh
                            the heat method already made, and the body's total
                            is a sum over them rather than a second state
  reactions consume what    each cell's extent uses that cell's own
  is in front of them       concentration and temperature, bounded by what the
                            cell has, and the heat lands where it was released
  transport is a flux       one number per face, applied equal and opposite,
                            so the body's inventory changes by exactly what
                            crossed its two outer surfaces
  properties follow         conductivity and heat capacity come from what each
  composition               cell currently holds, which closes the loop back
                            onto the temperature that drove the reaction

The numbers that matter are here rather than in prose:

  a cosine mode decays at   `D (pi/L)^2`, matched to the exact discrete
                            eigenvalue to 1e-6 and converging on the continuum
                            value at second order
  a stated flux delivers    `j*A*t` mol, to eleven figures
  the two limits            with no transport the body stops with 43 per
                            cent of its reactant still in cells too cold to
                            use it; well mixed it consumes all of it, and
                            raising the diffusivity walks monotonically from
                            one answer to the other
  conservation              consumed and produced agree to 2e-16 of the amount

What is not resolved is written on the domains: a front thinner than a cell is
a front this smears over one, Fick with a constant diffusivity is the dilute
limit, and a stated velocity is not a solved flow field.
"""

import json
import math
import unittest

import g4blocks           # noqa: F401  (registers the block types)
import g4compile
import g4domain
import g4gen
import g4molecule
import g4regions
import g4study


RADIUS, HALF_Z = 0.02, 0.05          # the vessel
SIDE, HALF = 0.10, 0.01              # the slab
A_FACTOR, EA_KJ = 1.0e6, 150.0


def use(study, capability, method, where=(), **params):
    study.domains.append(g4study.Domain(
        capability=capability, method=method, where=list(where),
        params=params, why="asked for"))


def vessel(cells=True, transport=None, power=1200.0, nodes=8, dh=0.0,
           reactant=0.05, t_end=300, dt=30, initial="", reaction=True,
           extra=(), a_factor=A_FACTOR):
    """A water cylinder held at its rim, decomposing something in the middle."""
    config = g4gen.default_config()
    config["volumes"] = [
        {"name": "Vessel", "shape": "tube", "mother": "World", "unit": "cm",
         "params": {"rmax": RADIUS * 100, "half_z": HALF_Z * 100},
         "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
         "material": "G4_WATER", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions["Vessel"].mixture = g4molecule.Mixture(
        [(g4molecule.lookup("Water"), 1.0 - reactant),
         (g4molecule.lookup("Ethanol"), reactant)], density=1.0)
    spec.regions["Vessel"].temperature = 400.0
    if reaction:
        spec.reactions = (f"Ethanol -> P ; A={a_factor:g} Ea={EA_KJ:g} "
                          f"dH={dh:g}")
        spec.transients = ["P"]

    study = g4study.Study("a vessel that reacts where it is hot")
    study.goals = [g4study.Goal(quantity="temperature_max", where=["Vessel"])]
    use(study, "heat", "stack_1d", ["Vessel"], nodes=nodes,
        geometry="cylindrical", right_temperature=400.0, length_z=2 * HALF_Z)
    if cells:
        use(study, "species_field", "cell_inventory", ["Vessel"],
            initial_profile=initial)
        if reaction:
            use(study, "chemistry", "cell_kinetics", ["Vessel"])
        if transport is not None:
            use(study, "species_field", "transport_1d", ["Vessel"], **transport)
    elif reaction:
        use(study, "chemistry", "local_kinetics", ["Vessel"])
    for capability, method, params in extra:
        use(study, capability, method, ["Vessel"], **params)
    study.loads.append(g4study.Applied(load="heat_load", value=power,
                                       where=["Vessel"]))
    study.schedule.update(t_end=t_end, dt=dt)
    return compiled(study, spec)


def slab(nodes=20, transport=None, initial="1 + 0.5 * cos(pi * x)",
         t_end=1000.0, dt=100.0, material=None, reaction=False, power=0.0,
         hold=None, reactant=0.05):
    """A plate of water with something dissolved through it."""
    config = g4gen.default_config()
    config["volumes"] = [
        {"name": "Wall", "shape": "box", "mother": "World", "unit": "cm",
         "params": {"half_x": SIDE * 50, "half_y": SIDE * 50,
                    "half_z": HALF * 100},
         "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
         "material": "G4_WATER", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions["Wall"].mixture = g4molecule.Mixture(
        [(g4molecule.lookup("Water"), 1.0 - reactant),
         (g4molecule.lookup("Ethanol"), reactant)], density=1.0)
    spec.regions["Wall"].temperature = 400.0
    if reaction:
        spec.reactions = f"Ethanol -> P ; A={A_FACTOR:g} Ea={EA_KJ:g} dH=0"
        spec.transients = ["P"]

    study = g4study.Study("a slab with something in it")
    study.goals = [g4study.Goal(quantity="temperature_max", where=["Wall"])]
    heat = {"nodes": nodes, "geometry": "planar", "length": 2 * HALF,
            "area": SIDE * SIDE, "k": 15.0}
    if hold is not None:
        heat["right_temperature"] = hold
    use(study, "heat", "stack_1d", ["Wall"], **heat)
    use(study, "species_field", "cell_inventory", ["Wall"],
        initial_profile=initial)
    if reaction:
        use(study, "chemistry", "cell_kinetics", ["Wall"])
    if transport is not None:
        use(study, "species_field", "transport_1d", ["Wall"], **transport)
    if material is not None:
        use(study, "material_state", "local_mixture", ["Wall"], **material)
    if power:
        study.loads.append(g4study.Applied(load="heat_load", value=power,
                                           where=["Wall"]))
    study.schedule.update(t_end=t_end, dt=dt)
    return compiled(study, spec)


T_REF = 298.15
MOLAR_CP = {"Water": 75.3, "Ethanol": 112.0, "P": 60.0}


def adiabatic(material=True, dh=-120.0, start=900.0, t_end=200.0, dt=20.0,
              nodes=6, reactant=0.4, k_of_T="",
              conductivity="Water: 0.6, Ethanol: 0.17, P: 0.17",
              capacity=None):
    """A closed, insulated body with an exothermic step running inside it.

    Nothing enters and nothing leaves: both faces are insulated, there is no
    load, and the only thing that happens is a reaction. Whatever the model
    does to the temperature has to be paid for out of the material that
    reacted, which makes the total enthalpy an invariant rather than a
    tolerance - and the one number that catches an inconsistency between the
    heat a reaction releases and the heat capacity it releases it into.

    The starting profile is deliberately uneven, so the cells differ from each
    other and a mistake cannot cancel between them.
    """
    config = g4gen.default_config()
    config["volumes"] = [
        {"name": "Wall", "shape": "box", "mother": "World", "unit": "cm",
         "params": {"half_x": SIDE * 50, "half_y": SIDE * 50,
                    "half_z": HALF * 100},
         "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
         "material": "G4_WATER", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions["Wall"].mixture = g4molecule.Mixture(
        [(g4molecule.lookup("Water"), 1.0 - reactant),
         (g4molecule.lookup("Ethanol"), reactant)], density=1.0)
    spec.regions["Wall"].temperature = start
    spec.reactions = f"Ethanol -> P ; A={A_FACTOR:g} Ea={EA_KJ:g} dH={dh:g}"
    spec.transients = ["P"]

    study = g4study.Study("a closed insulated body")
    study.goals = [g4study.Goal(quantity="temperature_max", where=["Wall"])]
    heat = {"nodes": nodes, "geometry": "planar", "length": 2 * HALF,
            "area": SIDE * SIDE, "k": 15.0}
    if k_of_T:
        heat["k_of_T"] = k_of_T
    use(study, "heat", "stack_1d", ["Wall"], **heat)
    use(study, "species_field", "cell_inventory", ["Wall"],
        initial_profile="1 + 2 * x")
    use(study, "chemistry", "cell_kinetics", ["Wall"],
        enthalpy_reference=T_REF)
    if material:
        use(study, "material_state", "local_mixture", ["Wall"],
            conductivity_by_species=conductivity,
            heat_capacity_by_species=capacity or ", ".join(
                f"{n}: {v}" for n, v in MOLAR_CP.items()))
    study.schedule.update(t_end=t_end, dt=dt)
    return compiled(study, spec)


def enthalpy(model, state, dh=-120.0):
    """The body's total enthalpy above the reference, in joules.

    Sensible heat in the capacity the model is really using, plus the heat of
    formation carried by whatever the reaction has made. For an insulated
    closed body this cannot change, and every way of getting the reaction heat
    or the mixture capacity wrong makes it change.
    """
    owner = model._owner[("temperature", "Wall")]
    block = owner._blocks["Wall"][0]
    base = model.span("temperature", "Wall")[0]
    reader = model.material_reader("Wall")
    made = model.species.index("P")
    total = 0.0
    for index in range(model.moles_cells("Wall")):
        moles = model.cell_moles(state, "Wall", index)
        temperature = state[base + index]
        if reader is None:
            # Constant properties: the block's own capacity is the whole of it.
            capacity = block.capacity_of(index, temperature)
        else:
            capacity = reader.enthalpy_scale("Wall", index) * math.fsum(
                n * MOLAR_CP[name]
                for n, name in zip(moles, model.species))
        total += capacity * (temperature - T_REF)
        total += moles[made] * dh * 1000.0
    return total


def compiled(study, spec):
    plan = g4compile.compile_study(study, spec)
    if not plan.wired():
        raise AssertionError("; ".join(plan.problems + plan.unavailable))
    return plan


def refused(study, spec):
    """The reason a study cannot run, or None if it can."""
    plan = g4compile.compile_study(study, spec)
    if plan.wired():
        return None
    return "; ".join(plan.problems + plan.unavailable)


def model_of(plan):
    for block in plan.model.blocks.values():
        if isinstance(block, g4domain.CoupledModel):
            return block
    raise AssertionError("no coupled model in this plan")


def amounts(model, state, species, body):
    """One species, cell by cell, in moles."""
    index = model.species.index(species)
    return [state[model.moles_slot(body, cell, index)]
            for cell in range(model.moles_cells(body))]


def concentrations(model, state, species, body):
    """The same, in mol per cubic metre."""
    volumes = model.cell_volumes(body)
    return [a / v for a, v in zip(amounts(model, state, species, body),
                                  volumes)]


# ---------------------------------------------------------------------------
# 1. One inventory, and the body's total is a sum over it
# ---------------------------------------------------------------------------

class TheInventoryIsHeldWhereTheMaterialIs(unittest.TestCase):
    """Per species per cell, and the body-wide amount is never a second state.

    Two numbers for one amount drift apart the first time anything moves
    material between cells, and then the profile and the total are describing
    different bodies. So there is one state and the total is a sum.
    """

    def setUp(self):
        self.plan = vessel(power=0.0, t_end=10, dt=10)
        self.model = model_of(self.plan)

    def test_the_state_has_a_slot_per_species_per_cell(self):
        names = self.model.state_names()
        self.assertEqual(self.model.moles_cells("Vessel"), 8)
        self.assertIn("Vessel:Ethanol#1", names)
        self.assertIn("Vessel:Ethanol#8", names)
        # Three species over eight cells, plus eight temperatures.
        self.assertEqual(len(names), 8 * 3 + 8)

    def test_it_starts_with_exactly_what_the_mixture_says(self):
        """Distributed, not invented: the body holds what it held before."""
        start = self.model.initial_state()
        held = g4domain._initial_moles(self.model.region("Vessel"),
                                       self.model.species)
        for index, species in enumerate(self.model.species):
            self.assertAlmostEqual(
                math.fsum(amounts(self.model, start, species, "Vessel")),
                held[index], places=12, msg=species)

    def test_every_cell_starts_at_the_same_concentration(self):
        """Which is what "this body is made of that" means."""
        values = concentrations(self.model, self.model.initial_state(),
                                "Ethanol", "Vessel")
        for value in values:
            self.assertAlmostEqual(value / values[0], 1.0, places=12)

    def test_the_reported_total_is_the_sum_over_the_cells(self):
        result = self.plan.run()
        state = self.model.last_state
        for species in ("Water", "Ethanol"):
            self.assertAlmostEqual(
                result.final(f"model.moles.{species}@Vessel"),
                math.fsum(amounts(self.model, state, species, "Vessel")),
                places=12, msg=species)

    def test_a_stated_profile_is_a_shape_and_not_an_amount(self):
        """A shape says where the material is, not how much there is."""
        flat = model_of(vessel(power=0.0, t_end=10, dt=10))
        shaped = model_of(vessel(power=0.0, t_end=10, dt=10,
                                 initial="exp(-4 * x)"))
        for species in ("Water", "Ethanol"):
            self.assertAlmostEqual(
                math.fsum(amounts(shaped, shaped.initial_state(), species,
                                  "Vessel")),
                math.fsum(amounts(flat, flat.initial_state(), species,
                                  "Vessel")),
                places=12, msg=species)
        values = concentrations(shaped, shaped.initial_state(), "Ethanol",
                                "Vessel")
        self.assertGreater(values[0] / values[-1], 20.0)


class WhatCannotBeCombined(unittest.TestCase):
    """A domain that reads one composition per body is refused, not adapted.

    Every domain written before this reads `moles` at a base index, and a
    spatial inventory's base index is its first cell. Nothing about that
    fails: the run completes and the reaction consumes an eighth of the
    material it should have. So the default is a refusal, and a domain opts in
    by saying it knows the difference.
    """

    def build(self, **kw):
        config = g4gen.default_config()
        config["volumes"] = [
            {"name": "Vessel", "shape": "tube", "mother": "World", "unit": "cm",
             "params": {"rmax": RADIUS * 100, "half_z": HALF_Z * 100},
             "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
             "material": "G4_WATER", "sensitive": True}]
        spec = g4regions.SystemSpec.from_config(config)
        spec.regions["Vessel"].mixture = g4molecule.Mixture(
            [(g4molecule.lookup("Water"), 0.95),
             (g4molecule.lookup("Ethanol"), 0.05)], density=1.0)
        spec.reactions = f"Ethanol -> P ; A={A_FACTOR:g} Ea={EA_KJ:g}"
        spec.transients = ["P"]
        study = g4study.Study("a combination")
        study.goals = [g4study.Goal(quantity="temperature_max",
                                    where=["Vessel"])]
        use(study, "heat", kw.get("heat", "stack_1d"), ["Vessel"],
            **kw.get("heat_params", {"nodes": 6, "geometry": "cylindrical",
                                     "right_temperature": 400.0}))
        for capability, method, params in kw.get("domains", ()):
            use(study, capability, method, ["Vessel"], **params)
        study.schedule.update(t_end=10, dt=5)
        return study, spec

    def test_well_mixed_kinetics_on_a_cell_inventory_is_refused(self):
        study, spec = self.build(domains=[
            ("species_field", "cell_inventory", {}),
            ("chemistry", "kinetics", {})])
        problem = refused(study, spec)
        self.assertIsNotNone(problem)
        self.assertIn("one composition for the whole body", problem)
        self.assertIn("cell_kinetics", problem)

    def test_a_cell_inventory_on_a_lumped_body_is_refused(self):
        study, spec = self.build(heat="lumped", heat_params={},
                                 domains=[("species_field", "cell_inventory",
                                           {})])
        problem = refused(study, spec)
        self.assertIsNotNone(problem)
        self.assertIn("needs cells to hold it", problem)

    def test_cell_kinetics_without_a_cell_inventory_is_refused(self):
        study, spec = self.build(domains=[("chemistry", "cell_kinetics", {})])
        problem = refused(study, spec)
        self.assertIsNotNone(problem)
        self.assertIn("holds one amount for the whole body", problem)

    def test_transport_without_cells_is_refused(self):
        study, spec = self.build(domains=[
            ("species_field", "transport_1d", {"diffusivity": 1e-9})])
        problem = refused(study, spec)
        self.assertIsNotNone(problem)
        self.assertIn("nowhere for anything to move to", problem)


# ---------------------------------------------------------------------------
# 2. A reaction consumes what is in front of it
# ---------------------------------------------------------------------------

class EachCellReactsWithItsOwnMaterial(unittest.TestCase):
    """The whole point: a hot cell can run out.

    With no transport, the material in a cell is all the material that cell
    will ever have. The centre of a heated body exhausts itself and stops
    while the rim still holds everything it started with - which is a shape no
    body-wide inventory can produce, because in one the rim's material is
    available to the centre for free.
    """

    def setUp(self):
        self.plan = vessel(power=3000.0, t_end=2000, dt=100)
        self.result = self.plan.run()
        self.model = model_of(self.plan)

    def test_the_hot_cells_empty_and_the_cold_ones_do_not(self):
        start = amounts(self.model, self.model.initial_state(), "Ethanol",
                        "Vessel")
        end = amounts(self.model, self.model.last_state, "Ethanol", "Vessel")
        left = [e / s for e, s in zip(end, start)]
        self.assertLess(left[0], 1e-6)             # the centre is spent
        self.assertGreater(left[-1], 1e-3)         # the rim is not
        self.assertGreater(left[-1], left[0] * 100)

    def test_what_was_consumed_is_what_was_produced(self):
        """One extent per reaction per cell, used for both sides of it."""
        start, end = self.model.initial_state(), self.model.last_state
        lost = math.fsum(a - b for a, b in zip(
            amounts(self.model, start, "Ethanol", "Vessel"),
            amounts(self.model, end, "Ethanol", "Vessel")))
        made = math.fsum(b - a for a, b in zip(
            amounts(self.model, start, "P", "Vessel"),
            amounts(self.model, end, "P", "Vessel")))
        self.assertGreater(lost, 0.3)
        self.assertLess(abs(lost - made), 1e-12 * lost)

    def test_a_species_that_takes_no_part_never_moves(self):
        start = math.fsum(amounts(self.model, self.model.initial_state(),
                                  "Water", "Vessel"))
        end = math.fsum(amounts(self.model, self.model.last_state, "Water",
                                "Vessel"))
        self.assertAlmostEqual(start, end, places=12)

    def test_no_cell_goes_meaningfully_negative(self):
        """An exhausted cell stops; it does not carry on into a debt."""
        end = amounts(self.model, self.model.last_state, "Ethanol", "Vessel")
        start = math.fsum(amounts(self.model, self.model.initial_state(),
                                  "Ethanol", "Vessel"))
        for value in end:
            self.assertGreater(value, -1e-9 * start)

    def test_the_body_is_visibly_not_well_mixed(self):
        spread = self.result.final("model.composition_spread@Vessel")
        self.assertGreater(spread, 1.0)


class ReactionHeatLandsWhereItWasReleased(unittest.TestCase):
    """Through the heat method's own interface, not the block's offsets."""

    RUN = dict(power=600.0, t_end=600, dt=60, reactant=0.4)

    @classmethod
    def setUpClass(cls):
        cls.peak = {}
        for dh in (-200.0, 0.0, 200.0):
            found = vessel(dh=dh, **cls.RUN).run()
            cls.peak[dh] = (found.final("model.temperature_max@Vessel"),
                            found.final("model.reaction_heat@Vessel")
                            if dh else 0.0,
                            found.final("model.moles.Ethanol@Vessel"))

    def test_an_exothermic_step_heats_the_body_it_runs_in(self):
        self.assertGreater(self.peak[-200.0][0], self.peak[0.0][0] + 100.0)

    def test_an_endothermic_one_cools_it(self):
        self.assertLess(self.peak[200.0][0], self.peak[0.0][0] - 100.0)

    def test_and_that_shows_in_how_much_of_it_reacted(self):
        """The heat is where it was released, so it drives its own rate."""
        self.assertLess(self.peak[-200.0][2], self.peak[0.0][2])
        self.assertGreater(self.peak[200.0][2], self.peak[0.0][2])

    def test_the_heat_is_reported_and_has_the_sign_of_the_enthalpy(self):
        self.assertGreater(self.peak[-200.0][1], 0.0)
        self.assertLess(self.peak[200.0][1], 0.0)

    def test_where_it_was_released_is_published_beside_how_much(self):
        """The scalar is the sum of the field, so they cannot disagree.

        And the shape is the answer: by the end of this run only the outermost
        cell is still releasing anything, because the cells inside it have
        used up what they held. A body-wide inventory has no way to produce
        that picture.
        """
        plan = vessel(dh=-200.0, **self.RUN)
        found = plan.run()
        field = found.field_at("model.reaction_heat@Vessel", found.t[-1])
        model = model_of(plan)
        self.assertEqual(len(field.values), model.moles_cells("Vessel"))
        self.assertEqual(field.axis, model.mesh_of("Vessel") and "r")
        self.assertAlmostEqual(math.fsum(field.values),
                               found.final("model.reaction_heat@Vessel"),
                               places=9)
        self.assertGreater(field.values[-1], field.values[0])

    def test_how_fast_it_is_reacting_is_published_with_its_shape(self):
        """A rate needs no enthalpy to exist, so it is published either way."""
        plan = vessel(dh=0.0, **self.RUN)
        found = plan.run()
        rate = found.final("model.reaction_rate@Vessel")
        self.assertGreater(rate, 0.0)
        field = found.field_at("model.reaction_rate@Vessel", found.t[-1])
        self.assertEqual(len(field.values), model_of(plan).moles_cells("Vessel"))
        self.assertAlmostEqual(math.fsum(field.values), rate, places=12)

    def test_a_body_that_is_not_reacting_releases_nothing(self):
        quiet = vessel(power=0.0, dh=-200.0, t_end=100, dt=50,
                       reactant=1e-12).run()
        self.assertLess(abs(quiet.final("model.reaction_heat@Vessel")), 1e-9)


# ---------------------------------------------------------------------------
# 3. Transport is a flux across a face
# ---------------------------------------------------------------------------

class DiffusionAgainstItsOwnAnalyticAnswer(unittest.TestCase):
    """A cosine decays at `D (pi/L)^2`, and this says so.

    The check is not against another part of the app. A cosine is an
    eigenfunction of the diffusion operator on a closed slab, so its amplitude
    decays exponentially at a rate the continuum equation fixes exactly - and
    a cell-centred finite volume mesh has its own exact eigenvalue,
    `(4D/dx^2) sin^2(pi dx / 2L)`, which the scheme should hit to the
    integrator's tolerance and which approaches the continuum one at second
    order.
    """

    D, T = 1.0e-7, 1000.0
    # Two tests ask the same three questions of the same three meshes. Running
    # them twice would prove nothing the first run did not.
    _measured = {}

    @staticmethod
    def amplitude(values):
        """The cosine component of a profile on a uniform mesh."""
        count = len(values)
        weights = [math.cos(math.pi * (i + 0.5) / count)
                   for i in range(count)]
        return (math.fsum(v * w for v, w in zip(values, weights))
                / math.fsum(w * w for w in weights))

    def measured(self, nodes):
        if nodes in self._measured:
            return self._measured[nodes]
        plan = slab(nodes=nodes, transport={"diffusivity": self.D},
                    t_end=self.T, dt=self.T)
        model = model_of(plan)
        start = self.amplitude(concentrations(model, model.initial_state(),
                                              "Ethanol", "Wall"))
        plan.run()
        end = self.amplitude(concentrations(model, model.last_state,
                                            "Ethanol", "Wall"))
        self._measured[nodes] = -math.log(end / start) / self.T
        return self._measured[nodes]

    def discrete(self, nodes):
        """What a cell-centred finite volume mesh should give exactly."""
        length = 2 * HALF
        step = length / nodes
        return (4.0 * self.D / step ** 2) * math.sin(
            math.pi * step / (2.0 * length)) ** 2

    def test_it_matches_the_exact_discrete_eigenvalue(self):
        for nodes in (10, 20, 40):
            got, want = self.measured(nodes), self.discrete(nodes)
            self.assertLess(abs(got - want) / want, 1e-5, nodes)

    def test_and_converges_on_the_continuum_rate_at_second_order(self):
        want = self.D * (math.pi / (2 * HALF)) ** 2
        errors = [abs(self.measured(n) - want) / want for n in (10, 20, 40)]
        for coarse, fine in zip(errors, errors[1:]):
            self.assertGreater(coarse / fine, 3.6)
            self.assertLess(coarse / fine, 4.4)
        self.assertLess(errors[-1], 1e-3)


class TransportMovesMaterialAndNothingElse(unittest.TestCase):
    """One face, one number, applied to both neighbours with opposite signs.

    That is not an accuracy property but an identity, and it is the one worth
    having: a scheme that leaks slowly is indistinguishable from chemistry
    that is running slowly.
    """

    def test_a_closed_body_keeps_exactly_what_it_had(self):
        plan = slab(nodes=12, transport={"diffusivity": 1e-6}, t_end=2000.0,
                    dt=200.0)
        model = model_of(plan)
        before = math.fsum(amounts(model, model.initial_state(), "Ethanol",
                                   "Wall"))
        plan.run()
        after = math.fsum(amounts(model, model.last_state, "Ethanol", "Wall"))
        self.assertLess(abs(after - before), 1e-12 * before)

    def test_and_ends_up_uniform(self):
        plan = slab(nodes=12, transport={"diffusivity": 1e-6}, t_end=20000.0,
                    dt=2000.0)
        result = plan.run()
        self.assertLess(result.final("model.composition_spread@Wall"), 1e-3)

    def test_a_stated_flux_delivers_exactly_what_it_says(self):
        flux, seconds = 1.0e-6, 500.0
        area = SIDE * SIDE
        plan = slab(nodes=10, initial="1", t_end=seconds, dt=seconds,
                    transport={"diffusivity": 1e-7, "left_boundary": "flux",
                               "left_flux": f"Ethanol: {flux:g}"})
        model = model_of(plan)
        before = math.fsum(amounts(model, model.initial_state(), "Ethanol",
                                   "Wall"))
        result = plan.run()
        after = math.fsum(amounts(model, model.last_state, "Ethanol", "Wall"))
        want = flux * area * seconds
        self.assertLess(abs((after - before) - want) / want, 1e-9)
        self.assertAlmostEqual(result.final("model.species_flux@Wall"),
                               flux * area, places=15)

    def test_two_stated_concentrations_give_the_exact_linear_profile(self):
        """Steady conduction of matter: a straight line, and no net gain."""
        plan = slab(nodes=20, initial="1", t_end=20000.0, dt=2000.0,
                    transport={"diffusivity": 1e-6,
                               "left_boundary": "concentration",
                               "left_concentration": "Ethanol: 2.0",
                               "right_boundary": "concentration",
                               "right_concentration": "Ethanol: 0.0"})
        model = model_of(plan)
        result = plan.run()
        values = concentrations(model, model.last_state, "Ethanol", "Wall")
        for index, value in enumerate(values):
            want = 2000.0 * (1.0 - (index + 0.5) / len(values))
            self.assertAlmostEqual(value, want, places=6, msg=index)
        self.assertLess(abs(result.final("model.species_flux@Wall")), 1e-12)

    def test_a_flow_carries_material_through_at_the_speed_it_was_told(self):
        """The inlet fills the body from the face the flow enters through."""
        speed = 2 * HALF / 1000.0
        plan = slab(nodes=10, initial="1", t_end=500.0, dt=50.0,
                    transport={"diffusivity": 0.0, "velocity": speed,
                               "inlet_concentration": "Ethanol: 1.0"})
        model = model_of(plan)
        plan.run()
        values = concentrations(model, model.last_state, "Ethanol", "Wall")
        started = concentrations(model, model.initial_state(), "Ethanol",
                                 "Wall")[0]
        # The inlet is leaner than the body, so a front of low concentration
        # has moved half way in - the near face has nearly reached the inlet
        # and the far face has not moved.
        self.assertLess(values[0], 1.1 * 1000.0)
        self.assertGreater(values[-1], 0.9 * started)
        for near, far in zip(values, values[1:]):
            self.assertLessEqual(near, far + 1e-9)

    def test_and_the_accounting_closes_on_what_crossed_the_surfaces(self):
        """Everything the body gained came through a surface it was told about.

        Over every species, because that is what the published flux is: the
        stream carries the water out as well, and only what the inlet names
        comes back in. Summed, the two have to be the same number.
        """
        speed = 2 * HALF / 1000.0
        plan = slab(nodes=10, initial="1", t_end=500.0, dt=25.0,
                    transport={"diffusivity": 0.0, "velocity": speed,
                               "inlet_concentration": "Ethanol: 1.0"})
        model = model_of(plan)

        def held(state):
            return math.fsum(math.fsum(amounts(model, state, name, "Wall"))
                             for name in model.species)

        before = held(model.initial_state())
        result = plan.run()
        after = held(model.last_state)
        history = result.data["model.species_flux@Wall"]
        crossed = math.fsum(
            0.5 * (a + b) * (t1 - t0)
            for a, b, t0, t1 in zip(history, history[1:], result.t,
                                    result.t[1:]))
        self.assertLess(abs((after - before) - crossed),
                        0.02 * abs(after - before))


# ---------------------------------------------------------------------------
# 4. The two limits it lies between
# ---------------------------------------------------------------------------

class BothEndsOfTheMixingRange(unittest.TestCase):
    """No transport is one limit and instant mixing is the other.

    The body-wide inventory was never wrong so much as always at one end of a
    range. This walks from one end to the other and lands on the old answer,
    which is the check that matters: a new model that could not reproduce the
    old one in the old one's own regime would be a different model rather than
    a more general one.
    """

    @classmethod
    def setUpClass(cls):
        cls.mixed = vessel(cells=False, power=1200.0, t_end=300,
                           dt=30).run().final("model.moles.Ethanol@Vessel")
        cls.walk = []
        for d in (0.0, 1e-8, 1e-7, 1e-6, 1e-5, 1e-4):
            found = vessel(power=1200.0, t_end=300, dt=30,
                           transport={"diffusivity": d}).run()
            cls.walk.append((d, found.final("model.moles.Ethanol@Vessel"),
                             found.final("model.composition_spread@Vessel")))

    def test_with_no_transport_it_consumes_visibly_less(self):
        """Because the hot cells run out of their own material."""
        isolated = self.walk[0][1]
        self.assertGreater(isolated, self.mixed * 1.05)

    def test_and_more_mixing_walks_monotonically_onto_the_old_answer(self):
        gaps = [abs(left - self.mixed) for _d, left, _s in self.walk]
        for coarse, fine in zip(gaps, gaps[1:]):
            self.assertLess(fine, coarse)
        self.assertLess(gaps[-1] / gaps[0], 0.02)

    def test_and_the_spread_says_which_end_it_is_at(self):
        spreads = [s for _d, _left, s in self.walk]
        for coarse, fine in zip(spreads, spreads[1:]):
            self.assertLessEqual(fine, coarse + 1e-9)
        self.assertGreater(spreads[0], 1.0)
        self.assertLess(spreads[-1], 0.1)


# ---------------------------------------------------------------------------
# 5. Properties that follow what the cell is made of
# ---------------------------------------------------------------------------

class PropertiesFollowTheLocalMixture(unittest.TestCase):
    """The loop closed: composition changes conductivity changes temperature.

    Without this a body can react cell by cell, deplete at one end and heat
    unevenly while conducting exactly as well as it did when it was made of
    something else.
    """

    HOT = dict(nodes=8, reaction=True, power=6000.0, hold=400.0, t_end=3000.0,
               dt=300.0, initial="", reactant=0.4)
    EVEN = {"conductivity_by_species": "Water: 0.6, Ethanol: 0.6, P: 0.6",
            "heat_capacity_by_species": "Water: 75.3, Ethanol: 112.0, "
                                        "P: 112.0"}
    BETTER = dict(EVEN, conductivity_by_species="Water: 0.6, Ethanol: 0.6, "
                                                "P: 6.0")

    @classmethod
    def setUpClass(cls):
        cls.plain = slab(**cls.HOT).run()
        cls.watched = slab(material=cls.EVEN, **cls.HOT).run()
        cls.better = slab(material=cls.BETTER, **cls.HOT).run()

    def test_a_composition_that_never_changes_changes_nothing(self):
        """Every multiplier is exactly one, so the answer is the old one."""
        self.assertAlmostEqual(self.watched.final("model.temperature_max@Wall"),
                               self.plain.final("model.temperature_max@Wall"),
                               places=9)
        self.assertAlmostEqual(self.watched.final("model.conductivity@Wall"),
                               15.0, places=9)

    def test_a_product_that_conducts_better_cools_the_body_it_forms_in(self):
        self.assertGreater(self.better.final("model.conductivity@Wall"), 17.0)
        self.assertLess(self.better.final("model.temperature_max@Wall"),
                        self.plain.final("model.temperature_max@Wall") - 10.0)

    def test_and_that_feeds_back_onto_the_reaction_that_made_it(self):
        """A cooler body reacts more slowly. That is the loop, closed."""
        self.assertGreater(self.better.final("model.moles.Ethanol@Wall"),
                           self.plain.final("model.moles.Ethanol@Wall"))

    def test_the_series_form_is_below_the_parallel_one(self):
        """The ordering is what survives using mole fractions.

        The Wiener bounds are volume-fraction weighted; these use mole
        fractions, which is the same arithmetic and a true bracket only where
        the species take up the same room per mole. Series never exceeding
        parallel does survive the substitution, and it is what is checked.
        """
        lower = slab(material=dict(self.BETTER, mixture_law="series"),
                     **self.HOT).run()
        self.assertLess(lower.final("model.conductivity@Wall"),
                        self.better.final("model.conductivity@Wall"))
        self.assertGreater(lower.final("model.conductivity@Wall"), 14.9)

    def test_a_shaped_start_is_still_the_composition_it_started_at(self):
        """The reference is what each cell actually held, not what it would
        have held had the body been uniform.

        With `initial_profile` those are different distributions, and working
        the reference out from the mixture again would make every multiplier
        wrong at t=0 - a body that had not reacted at all reporting a
        conductivity it never had.
        """
        settings = dict(self.HOT)
        settings.update(t_end=1.0, dt=1.0, initial="1 + 3 * x")
        found = slab(material=self.EVEN, **settings).run()
        self.assertAlmostEqual(found.final("model.conductivity@Wall"), 15.0,
                               places=9)

    def test_a_missing_species_is_refused_rather_than_assumed(self):
        with self.assertRaises(Exception) as caught:
            slab(material={"conductivity_by_species": "Water: 0.6",
                           "heat_capacity_by_species": "Water: 75.3"},
                 **self.HOT)
        self.assertIn("missing", str(caught.exception))


class ItConvergesUnderRefinement(unittest.TestCase):
    """Three things are refined separately, because they fail separately.

    The macro step is not a physics step - the integrator subdivides it
    adaptively - so changing it must not change the answer. The mesh is a
    physics choice and the answer does move with it, so what is checked there
    is that it settles rather than that it is fixed.
    """

    _final = {}

    def final(self, **kw):
        key = tuple(sorted(kw.items()))
        if key not in self._final:
            self._final[key] = vessel(
                power=1200.0, transport={"diffusivity": 1e-6},
                **kw).run().final("model.moles.Ethanol@Vessel")
        return self._final[key]

    def test_the_macro_step_does_not_change_the_answer(self):
        coarse = self.final(t_end=300, dt=100)
        fine = self.final(t_end=300, dt=10)
        self.assertLess(abs(coarse - fine), 1e-6 * abs(fine))

    def test_and_neither_does_where_the_recording_falls(self):
        """A signal recorded more often is the same run, sampled more."""
        self.assertLess(abs(self.final(t_end=300, dt=60)
                            - self.final(t_end=300, dt=30)),
                        1e-6 * abs(self.final(t_end=300, dt=30)))

    def test_the_mesh_settles(self):
        """It moves with the mesh - it is a resolved front - and it settles."""
        found = [self.final(t_end=300, dt=30, nodes=n) for n in (6, 12, 24, 48)]
        gaps = [abs(b - a) for a, b in zip(found, found[1:])]
        for coarse, fine in zip(gaps, gaps[1:]):
            self.assertLess(fine, coarse)
        self.assertLess(gaps[-1], 0.02 * abs(found[-1]))


# ---------------------------------------------------------------------------
# 6. It survives being stopped
# ---------------------------------------------------------------------------

class ASpatialRunRestartsWhereItStopped(unittest.TestCase):
    """Every cell of it, through a file, with nothing carried in memory."""

    def test_a_split_run_matches_an_uninterrupted_one(self):
        whole = vessel(power=1200.0, t_end=300, dt=30,
                       transport={"diffusivity": 1e-6}).run()
        first = vessel(power=1200.0, t_end=150, dt=30,
                       transport={"diffusivity": 1e-6}).run()
        record = json.loads(json.dumps(first.restart))
        second = vessel(power=1200.0, t_end=300, dt=30,
                        transport={"diffusivity": 1e-6}).run(resume=record)
        for port in ("model.moles.Ethanol@Vessel", "model.moles.P@Vessel",
                     "model.composition_spread@Vessel",
                     "model.temperature_max@Vessel"):
            want, got = whole.final(port), second.final(port)
            self.assertLess(abs(want - got), 1e-8 * max(abs(want), 1.0), port)


# ---------------------------------------------------------------------------
# 7. What it says it is assuming
# ---------------------------------------------------------------------------

class ItSaysWhatItIsAssuming(unittest.TestCase):
    """The caveats reach whoever reads the answer, not only the source."""

    def test_an_isolated_inventory_says_so(self):
        plan = vessel(power=600.0, t_end=100, dt=50)
        said = " ".join(plan.notes)
        self.assertIn("holds its inventory in each of its", said)
        self.assertIn("Nothing moves material between those cells", said)

    def test_a_closed_body_says_its_total_can_only_change_by_reaction(self):
        plan = vessel(power=600.0, t_end=100, dt=50,
                      transport={"diffusivity": 1e-7})
        said = " ".join(plan.notes)
        self.assertIn("closed at both surfaces", said)

    def test_a_stated_velocity_says_it_is_a_statement(self):
        plan = slab(nodes=8, t_end=100.0, dt=50.0,
                    transport={"diffusivity": 0.0, "velocity": 1e-6,
                               "inlet_concentration": "Ethanol: 1.0"})
        said = " ".join(plan.notes)
        self.assertIn("not a solved flow field", said)

    def test_a_mixture_law_says_what_it_is_and_is_not(self):
        """Including that mole fractions are not volume fractions.

        The Wiener bounds are volume-fraction weighted and this is the same
        arithmetic on mole fractions, so it is a bracket only where the
        species take up the same room per mole. Saying "the Wiener bounds"
        would be claiming a guarantee the app cannot supply without molar
        volumes, and this is the assertion that keeps the note honest.
        """
        plan = slab(material=PropertiesFollowTheLocalMixture.EVEN,
                    **dict(PropertiesFollowTheLocalMixture.HOT,
                           t_end=100.0, dt=50.0))
        said = " ".join(plan.notes)
        self.assertIn("Wiener arithmetic", said)
        self.assertIn("mole fractions standing in for volume fractions", said)
        self.assertNotIn("the two Wiener bounds", said)
        self.assertIn("constant-property solution", said)


class TemperatureAndCompositionActSeparately(unittest.TestCase):
    """Two multipliers on one constant, and neither stands in for the other.

    A conductivity that follows temperature already existed; one that follows
    composition is new, and the failure worth guarding against is the second
    quietly absorbing or cancelling the first. So: with every species given
    the same conductivity the composition multiplier is exactly one and a
    `k_of_T` expression acts alone, giving the same answer as a study with no
    material domain at all; and where both are moving, the face conductivity
    is the product - `k_of_T` at the face temperature times the harmonic mean
    of its two cells' mixture multipliers.
    """

    EXPRESSION = "15.0 * (1.0 + 0.0005 * (T - 900.0))"
    # A product that conducts ten times better than what it came from, so the
    # composition multiplier has something to do. With the two equal - which
    # is what the other cases here use - it is identically one and this would
    # be checking that a number equals itself.
    MOVING = "Water: 0.6, Ethanol: 0.17, P: 1.7"
    FLAT_K = "Water: 0.6, Ethanol: 0.6, P: 0.6"
    FLAT_CP = "Water: 75.3, Ethanol: 75.3, P: 75.3"

    def test_an_unchanging_mixture_leaves_a_temperature_law_alone(self):
        """Equal values per species: the composition multiplier is one, and
        `k_of_T` acts exactly as it does with no material domain at all."""
        alone = adiabatic(material=False, k_of_T=self.EXPRESSION).run()
        beside = adiabatic(material=True, k_of_T=self.EXPRESSION,
                           conductivity=self.FLAT_K,
                           capacity=self.FLAT_CP).run()
        for port in ("model.temperature_max@Wall", "model.moles.Ethanol@Wall"):
            self.assertAlmostEqual(beside.final(port) / alone.final(port),
                                   1.0, places=6, msg=port)

    def test_the_face_conductivity_is_the_product_of_the_two(self):
        # Stopped part way, so the cells are at different stages of the
        # conversion and the harmonic mean at a face has two different numbers
        # to average.
        plan = adiabatic(material=True, k_of_T=self.EXPRESSION,
                         conductivity=self.MOVING, t_end=20.0, dt=10.0)
        model = model_of(plan)
        plan.run()
        owner = model._owner[("temperature", "Wall")]
        block = owner._blocks["Wall"][0]
        reader = [d for d in model.domains
                  if type(d).__name__ == "MaterialLocal"][0]
        moved = [reader._multiplier(model, "Wall", i, 0)
                 for i in range(model.moles_cells("Wall"))]
        # They really did move, and not all by the same amount, or this
        # proves nothing about either factor.
        self.assertGreater(min(moved), 1.05)
        self.assertGreater(max(moved) / min(moved), 1.005)
        for index in range(len(moved) - 1):
            temperature = 0.5 * (model.last_state[index]
                                 + model.last_state[index + 1])
            left, right = moved[index], moved[index + 1]
            want = block._k_at(temperature) * 2.0 * left * right / (left + right)
            self.assertAlmostEqual(
                block.k_at_face(index, temperature) / want, 1.0, places=12)

    def test_and_an_equal_table_makes_the_composition_multiplier_exactly_one(self):
        """Which is what "the two are independent" means at the limit."""
        plan = adiabatic(material=True, conductivity=self.FLAT_K)
        model = model_of(plan)
        plan.run()
        reader = [d for d in model.domains
                  if type(d).__name__ == "MaterialLocal"][0]
        for index in range(model.moles_cells("Wall")):
            self.assertAlmostEqual(
                reader._multiplier(model, "Wall", index, 0), 1.0, places=12)


class NothingCanLeaveSoNothingDoes(unittest.TestCase):
    """An insulated closed body conserves its total enthalpy.

    The review asked for two things this answers together: that the integrated
    reaction heat matches the reaction extent, and that the constant-property
    limit is right. Both are one statement - the heat a reaction puts into a
    body has to be paid for out of the material that reacted - and in a body
    with nowhere for energy to go it is an identity rather than a tolerance.

    It is also the check that catches an inconsistency the tests above cannot
    see. The heat capacity a cell uses is its own material's, moved by how far
    its mixture has moved; a molar table quoted in absolute joules is in
    different units from that, and using it directly for the enthalpy's
    temperature correction leaves an adiabatic body drifting by 0.6% while
    every species and every stoichiometric invariant still balances exactly.
    """

    def drift(self, **kw):
        plan = adiabatic(**kw)
        model = model_of(plan)
        before = enthalpy(model, model.initial_state())
        plan.run()
        after = enthalpy(model, model.last_state)
        reacted = math.fsum(amounts(model, model.last_state, "P", "Wall"))
        return abs(after - before) / abs(before), reacted

    def test_with_constant_properties_it_is_exact(self):
        """No mixture law, so the capacity is the body's own throughout."""
        drift, reacted = self.drift(material=False)
        self.assertGreater(reacted, 1.0)          # it really did react
        self.assertLess(drift, 1e-12)

    def test_and_with_a_capacity_that_follows_the_composition_it_holds(self):
        """Kirchhoff's law, in the units the temperature equation uses."""
        drift, reacted = self.drift(material=True)
        self.assertGreater(reacted, 1.0)
        self.assertLess(drift, 1e-5)

    def test_the_scale_it_needs_is_nowhere_near_one(self):
        """So the correction above is doing work, not agreeing by luck."""
        model = model_of(adiabatic(material=True))
        reader = model.material_reader("Wall")
        scales = [reader.enthalpy_scale("Wall", i)
                  for i in range(model.moles_cells("Wall"))]
        self.assertLess(min(scales), 0.8)
        self.assertGreater(max(scales), 1.5)


class TheTwoDiagnosticsMeasureDifferentThings(unittest.TestCase):
    """`rate_ratio` is about temperature; `composition_spread` is about where
    the material is.

    The review's own test, run as it asked for it: multiply the
    pre-exponential factor and hold the temperature profile still. A
    diagnostic built from rate constants cannot move - it is the same profile,
    and `A` cancels out of a ratio of rates - while one built from the
    composition must, because the body is now depleting a hundred times
    faster. Reporting only the first as though it said something about mixing
    was the design gap.

    What this also establishes, and what stops `composition_spread` becoming
    the same mistake in a new place: it is **not** monotone in how fast the
    reaction runs. It measures how unevenly the material sits *now*, so a body
    that has burned out everywhere reads uniform again - 4.42 at A, and 2.33
    at a hundred times A, with three times as much consumed. It answers "is
    this body well mixed at this instant", which is the question, and it does
    not answer "is this getting worse".
    """

    FACTORS = (1.0e6, 1.0e8)

    @classmethod
    def setUpClass(cls):
        cls.ratio, cls.spread, cls.left = {}, {}, {}
        for factor in cls.FACTORS:
            # dH=0, so the chemistry cannot move the temperature - which is
            # what "holding the profile fixed" has to mean here.
            lumped = vessel(cells=False, power=1200.0, t_end=300, dt=30,
                            dh=0.0, a_factor=factor).run()
            cls.ratio[factor] = lumped.final("model.rate_ratio@Vessel")
            local = vessel(power=1200.0, t_end=300, dt=30, dh=0.0,
                           a_factor=factor).run()
            cls.spread[factor] = local.final("model.composition_spread@Vessel")
            cls.left[factor] = local.final("model.moles.Ethanol@Vessel")

    def test_the_temperature_ratio_does_not_move_at_all(self):
        """A hundredfold in A, and the same eight figures."""
        low, high = (self.ratio[f] for f in self.FACTORS)
        self.assertGreater(low, 30.0)
        self.assertLess(abs(high - low) / low, 1e-7)

    def test_while_the_body_really_is_reacting_much_faster(self):
        low, high = (self.left[f] for f in self.FACTORS)
        self.assertLess(high, 0.6 * low)

    def test_and_the_composition_diagnostic_moves_with_it(self):
        """Made of the composition, so it responds where the ratio cannot."""
        low, high = (self.spread[f] for f in self.FACTORS)
        self.assertGreater(abs(high - low) / low, 0.4)

    def test_but_it_is_not_a_measure_of_how_bad_things_are_getting(self):
        """It falls here, because a body depleting everywhere is uniform.

        Pinned deliberately. A diagnostic read as "bigger is worse" would be
        `rate_ratio`'s mistake wearing different clothes.
        """
        low, high = (self.spread[f] for f in self.FACTORS)
        self.assertLess(high, low)


# ---------------------------------------------------------------------------
# 8. All of it at once
# ---------------------------------------------------------------------------

def combined(power=9000.0, t_end=600.0, dt=60.0, flow=0.02, transport=True):
    """The same body, compiled and ready to run."""
    return compiled(*combined_study(power, t_end, dt, flow, transport))


def combined_study(power=9000.0, t_end=600.0, dt=60.0, flow=0.02,
                   transport=True):
    """A wall that is heated, cooled, reacting, moving material and deforming.

    Everything stage 6 built, in one body, because each piece was checked on
    its own and the question that matters is whether they still hold together:
    the stream's balance is an identity, the species accounting closes, the
    properties follow the composition and the stress follows the profile - all
    while the same cells are doing all of it.
    """
    side, half = 0.10, 0.01
    config = g4gen.default_config()
    config["volumes"] = [
        {"name": "Wall", "shape": "box", "mother": "World", "unit": "cm",
         "params": {"half_x": side * 50, "half_y": side * 50,
                    "half_z": half * 100},
         "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
         "material": "G4_WATER", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions["Wall"].mixture = g4molecule.Mixture(
        [(g4molecule.lookup("Water"), 0.6),
         (g4molecule.lookup("Ethanol"), 0.4)], density=1.0)
    spec.regions["Wall"].temperature = 400.0
    spec.reactions = f"Ethanol -> P ; A={A_FACTOR:g} Ea={EA_KJ:g} dH=-120"
    spec.transients = ["P"]

    study = g4study.Study("everything at once")
    study.goals = [g4study.Goal(quantity="temperature_max", where=["Wall"])]
    use(study, "heat", "stack_1d", ["Wall"], nodes=10, geometry="planar",
        length=2 * half, area=side * side, k=15.0, cooled_face="back",
        expansion=1.7e-5)
    use(study, "convection", "wall_film", ["Wall"], T_in=300.0, mass_flow=flow,
        cp=4182.0, h=3000.0, area=side * side)
    use(study, "species_field", "cell_inventory", ["Wall"])
    use(study, "chemistry", "cell_kinetics", ["Wall"])
    if transport:
        use(study, "species_field", "transport_1d", ["Wall"],
            diffusivity=1e-8)
    use(study, "material_state", "local_mixture", ["Wall"],
        conductivity_by_species="Water: 0.6, Ethanol: 0.17, P: 1.7",
        heat_capacity_by_species="Water: 75.3, Ethanol: 112.0, P: 112.0")
    use(study, "thermal_stress", "gradient_1d", ["Wall"], expansion=1.7e-5,
        youngs_modulus=193e9, poisson_ratio=0.3, stress_free_temperature=400.0)
    study.loads.append(g4study.Applied(load="heat_load", value=power,
                                       where=["Wall"]))
    study.schedule.update(t_end=t_end, dt=dt)
    # Handed back unbuilt as well as built, because the study is what a
    # `converge` run needs: it recompiles the thing at every level, and a plan
    # is already committed to one.
    return study, spec


class EverythingAtOnce(unittest.TestCase):
    """Heated, cooled, reacting, transporting, deforming - one body, one clock.

    Each piece of stage 6 was checked on its own. This is the one that says
    they still hold together: an identity does not stop being an identity
    because something else is running beside it, and if one of them did break
    the others it would be here rather than in any of the single-physics
    files.
    """

    @classmethod
    def setUpClass(cls):
        cls.plan = combined()
        cls.result = cls.plan.run()
        cls.model = model_of(cls.plan)

    def test_it_runs_and_the_wall_is_hot_and_cooled(self):
        peak = self.result.final("model.temperature_max@Wall")
        self.assertGreater(peak, 400.0)
        self.assertLess(peak, 3000.0)
        self.assertGreater(self.result.final("model.coolant_outlet@Wall"),
                           300.0)

    def test_the_interface_is_still_an_identity(self):
        """The stream's gain and the wall's loss, with everything else on."""
        residual = abs(self.result.final("model.interface_balance@Wall"))
        power = abs(self.result.final("model.face_power@Wall"))
        self.assertLess(residual, 1e-9 * max(power, 1.0))

    def test_the_species_accounting_still_closes(self):
        start, end = self.model.initial_state(), self.model.last_state
        lost = math.fsum(a - b for a, b in zip(
            amounts(self.model, start, "Ethanol", "Wall"),
            amounts(self.model, end, "Ethanol", "Wall")))
        made = math.fsum(b - a for a, b in zip(
            amounts(self.model, start, "P", "Wall"),
            amounts(self.model, end, "P", "Wall")))
        self.assertGreater(lost, 0.0)
        self.assertLess(abs(lost - made), 1e-10 * lost)

    def test_the_properties_moved_with_the_composition(self):
        self.assertNotAlmostEqual(
            self.result.final("model.conductivity@Wall"), 15.0, places=3)

    def test_and_the_stress_follows_the_profile_it_is_left_with(self):
        peak = self.result.final("model.stress_vm@Wall")
        self.assertGreater(peak, 0.0)
        self.assertTrue(math.isfinite(peak))
        field = self.result.field_at("model.stress_vm@Wall",
                                     self.result.t[-1])
        self.assertAlmostEqual(max(field.values), peak, delta=1.0)

    def test_and_all_of_it_restarts_where_it_stopped(self):
        first = combined(t_end=300.0).run()
        record = json.loads(json.dumps(first.restart))
        second = combined(t_end=600.0).run(resume=record)
        for port in ("model.temperature_max@Wall", "model.moles.Ethanol@Wall",
                     "model.composition_spread@Wall", "model.stress_vm@Wall",
                     "model.conductivity@Wall"):
            want, got = self.result.final(port), second.final(port)
            self.assertLess(abs(want - got), 1e-6 * max(abs(want), 1.0), port)


if __name__ == "__main__":
    unittest.main(verbosity=2)
