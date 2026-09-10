"""A heated, cooled component predicting temperature and deformation together.

Roadmap stage 6. Three things had to exist before that sentence could be said
at all, and each is a section here.

**A stress that comes from the gradient.** `constrained_1d` computes what a
body's *mean* temperature does against an outside restraint, and its own
limits note said the other case was missing: "a gradient inside the body is
the load, and a lumped body has no thickness to have a gradient across". A
free body with a temperature that varies through it is stressed by nothing
outside it at all - the hot part wants to be bigger than the cold part and
they are the same piece of metal. That stress is self-equilibrating, and it
is the one that cracks a fuel pellet and a quenched vessel.

**A gap that follows the metal.** A contact conductance used to be a number
somebody stated once. A fuel pellet expands into its cladding, the gap
narrows, the conductance rises, the pellet runs cooler, and it expands less -
a loop a fixed number cannot represent in either direction.

**An interface both sides agree about.** A stream took heat off a body's
*mean* temperature and removed it by volume, which is the one thing convection
does not do. It now drives the wall's cooled face, and the power the wall
loses equals the power the stream gains identically rather than approximately
- see `TheInterfaceBalancesExactly` for why that is a construction and not a
coincidence.

Two defects turned up while building it, both pinned below. The convective
boundary treated the outermost cell *centre* as the surface, leaving out the
half-cell conduction resistance that the held boundary beside it correctly
included - worth 27 K on a ten-cell plate carrying 4 kW, and indistinguishable
from a converged answer. And there was no way to read the wetted surface
temperature at all: the nearest number to hand was the last cell centre, which
is not it.
"""

import math
import unittest

import g4blocks           # noqa: F401  (registers the block types)
import g4catalog
import g4compile
import g4domain
import g4engine
import g4gen
import g4mech
import g4molecule
import g4regions
import g4study
import g4system


# ---------------------------------------------------------------------------
# Building the two models these tests share
# ---------------------------------------------------------------------------

def use(study, capability, method, where=(), **params):
    study.domains.append(g4study.Domain(
        capability=capability, method=method, where=list(where),
        params=params, why="asked for"))


def wall_study(power=4000.0, flow=0.02, h=3000.0, nodes=20, side=0.10,
               half=0.01, t_in=300.0, cp=4182.0, k=15.0, stress=True):
    """A square plate, insulated on one face and cooled on the other."""
    area = side * side
    config = g4gen.default_config()
    config["volumes"] = [
        {"name": "Wall", "shape": "box", "mother": "World", "unit": "cm",
         "params": {"half_x": side * 50, "half_y": side * 50,
                    "half_z": half * 100},
         "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
         "material": "G4_STAINLESS-STEEL", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions["Wall"].mixture = g4molecule.Mixture(
        [(g4molecule.lookup("Fe"), 1)], density=7.9)
    spec.regions["Wall"].temperature = t_in

    study = g4study.Study("a cooled wall")
    study.goals = [g4study.Goal(quantity="temperature_max", where=["Wall"])]
    use(study, "heat", "stack_1d", ["Wall"], nodes=nodes, geometry="planar",
        k=k, cooled_face="back", length=2 * half, area=area)
    use(study, "convection", "wall_film", ["Wall"],
        T_in=t_in, mass_flow=flow, cp=cp, h=h, area=area)
    if stress:
        use(study, "thermal_stress", "gradient_1d", ["Wall"],
            expansion=1.7e-5, youngs_modulus=193e9, poisson_ratio=0.3,
            stress_free_temperature=t_in)
    study.loads.append(g4study.Applied(load="heat_load", value=power,
                                       where=["Wall"]))
    study.schedule.update(t_end=4000, dt=100)
    plan = g4compile.compile_study(study, spec)
    if not plan.wired():
        raise AssertionError("; ".join(plan.problems + plan.unavailable))
    return plan


def wall_hand_solve(power=4000.0, flow=0.02, h=3000.0, side=0.10, half=0.01,
                    t_in=300.0, cp=4182.0, k=15.0):
    """The steady state, worked out without the model.

    Everything generated ends up in the stream, so its rise is fixed. The
    surface sits above the effective fluid temperature by q/(hA), and the
    insulated face of a slab with uniform generation sits above the surface by
    qL/(2kA) - the peak of the parabola.
    """
    area = side * side
    ntu = h * area / (flow * cp)
    effectiveness = 1.0 - math.exp(-ntu)
    surface = t_in + power / (flow * cp * effectiveness)
    thickness = 2 * half
    return {"surface": surface,
            "fluid": surface - power / (h * area),
            "outlet": t_in + effectiveness * (surface - t_in),
            "peak": surface + power * thickness / (2 * k * area)}


def pellet_study(power=300.0, gap_width=80e-6, gap_conductance=None,
                 nodes=12, alpha=1.0e-5, stress=True):
    """A UO2 pellet inside zirconium cladding held at coolant temperature."""
    config = g4gen.default_config()
    config["volumes"] = [
        {"name": "Fuel", "shape": "tube", "mother": "World", "unit": "cm",
         "params": {"rmax": 0.41, "half_z": 0.63},
         "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
         "material": "G4_WATER", "sensitive": True},
        {"name": "Clad", "shape": "tube", "mother": "World", "unit": "cm",
         "params": {"rmin": 0.41, "rmax": 0.475, "half_z": 0.63},
         "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
         "material": "G4_WATER", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions["Fuel"].mixture = g4molecule.Mixture(
        [(g4molecule.lookup("UO2"), 1)], density=10.4)
    spec.regions["Clad"].mixture = g4molecule.Mixture(
        [(g4molecule.lookup("Zr"), 1)], density=6.5)
    for name in ("Fuel", "Clad"):
        spec.regions[name].temperature = 560.0
    spec.regions["Clad"].fixed_temperature = True

    study = g4study.Study("a pellet in its cladding")
    study.goals = [g4study.Goal(quantity="temperature_max", where=["Fuel"])]
    heat = {"nodes": nodes, "geometry": "cylindrical", "expansion": alpha,
            "gap_reference_temperature": 560.0}
    if gap_width is not None:
        heat.update(gap_width=gap_width, gap_gas_conductivity=0.15,
                    gap_min_width=2e-6)
    if gap_conductance is not None:
        heat.update(gap_conductance=gap_conductance)
    use(study, "heat", "stack_1d", ["Fuel"], **heat)
    use(study, "heat", "lumped", ["Clad"])
    if stress:
        use(study, "thermal_stress", "gradient_1d", ["Fuel"],
            expansion=alpha, youngs_modulus=200e9, poisson_ratio=0.32,
            stress_free_temperature=560.0)
    study.loads.append(g4study.Applied(load="heat_load", value=power,
                                       where=["Fuel"]))
    study.schedule.update(t_end=400, dt=20)
    plan = g4compile.compile_study(study, spec)
    if not plan.wired():
        raise AssertionError("; ".join(plan.problems + plan.unavailable))
    return plan


# ---------------------------------------------------------------------------
# 1. Stress from the gradient, against the closed form
# ---------------------------------------------------------------------------

class AGradientStressesABodyOnItsOwn(unittest.TestCase):
    """Timoshenko and Goodier, checked term by term.

    A solid cylinder with uniform generation and a held surface has
    `T(r) = T_s + dT(1 - r^2/R^2)`, for which the thermal stresses integrate
    exactly. With `C = E*alpha/(1-nu)`:

        sigma_r(r)     = C*dT/4 * (r^2/R^2 - 1)
        sigma_theta(r) = C*dT/4 * (3r^2/R^2 - 1)
        sigma_z(r)     = C*dT   * (r^2/R^2 - 1/2)
    """

    E, ALPHA, NU = 200e9, 1.2e-5, 0.3
    R, T_S, D_T = 0.005, 600.0, 400.0

    def setUp(self):
        self.C = self.E * self.ALPHA / (1.0 - self.NU)
        self.domain = g4mech.ThermalStressGradient()

    def cylinder(self, cells, shape="cylindrical"):
        faces = [self.R * i / cells for i in range(cells + 1)]
        centres = [(a + b) / 2 for a, b in zip(faces, faces[1:])]
        if shape == "cylindrical":
            volumes = [math.pi * (b * b - a * a)
                       for a, b in zip(faces, faces[1:])]
        elif shape == "spherical":
            volumes = [(4.0 / 3.0) * math.pi * (b ** 3 - a ** 3)
                       for a, b in zip(faces, faces[1:])]
        else:
            volumes = [b - a for a, b in zip(faces, faces[1:])]
        temperatures = [self.T_S + self.D_T * (1.0 - (r / self.R) ** 2)
                        for r in centres]
        return ({"shape": shape, "faces": faces, "centres": centres,
                 "volumes": volumes}, temperatures)

    def exact(self, r):
        x = (r / self.R) ** 2
        return (self.C * self.D_T * (x - 1.0) / 4.0,
                self.C * self.D_T * (3.0 * x - 1.0) / 4.0,
                self.C * self.D_T * (x - 0.5))

    def worst(self, cells):
        geometry, temperatures = self.cylinder(cells)
        got = self.domain._stress_cells(geometry, temperatures, self.C)
        return max(max(abs(a - b) for a, b in zip(cell, self.exact(r)))
                   for cell, r in zip(got, geometry["centres"])) \
            / (self.C * self.D_T)

    def test_it_matches_the_closed_form(self):
        self.assertLess(self.worst(40), 2e-4)

    def test_and_converges_on_it_at_second_order(self):
        errors = [self.worst(n) for n in (10, 20, 40, 80)]
        for coarse, fine in zip(errors, errors[1:]):
            self.assertGreater(coarse / fine, 3.5)
            self.assertLess(coarse / fine, 4.5)

    def test_a_free_surface_carries_no_radial_traction(self):
        """Approached from inside: the outermost centre is half a cell in."""
        shares = []
        for cells in (25, 50, 100, 200):
            geometry, temperatures = self.cylinder(cells)
            surface = self.domain._stress_cells(
                geometry, temperatures, self.C)[-1][0]
            shares.append(abs(surface) / (self.C * self.D_T))
        for coarse, fine in zip(shares, shares[1:]):
            self.assertGreater(coarse / fine, 1.8)
        self.assertLess(shares[-1], 2e-3)

    def test_radial_and_hoop_are_equal_at_the_centre(self):
        geometry, temperatures = self.cylinder(200)
        cells = self.domain._stress_cells(geometry, temperatures, self.C)
        self.assertAlmostEqual(cells[0][0] / (self.C * self.D_T),
                               cells[0][1] / (self.C * self.D_T), places=4)

    def test_a_uniform_body_is_unstressed_however_hot_it_is(self):
        geometry, _ = self.cylinder(50)
        for temperature in (300.0, 1500.0, 3000.0):
            cells = self.domain._stress_cells(
                geometry, [temperature] * 50, self.C)
            worst = max(max(abs(v) for v in cell) for cell in cells)
            # Relative to what a gradient of this size would produce, because
            # the stresses in play are gigapascals and what is left here is
            # the last bit of a subtraction between them.
            self.assertLess(worst, 1e-9 * self.C * self.D_T, temperature)

    def test_every_shape_releases_its_own_free_surface(self):
        for shape in ("planar", "cylindrical", "spherical"):
            geometry, temperatures = self.cylinder(200, shape)
            cells = self.domain._stress_cells(geometry, temperatures, self.C)
            self.assertLess(abs(cells[-1][0]), 5e-3 * self.C * self.D_T, shape)

    def test_a_slab_carries_nothing_through_its_thickness(self):
        geometry, temperatures = self.cylinder(20, "planar")
        cells = self.domain._stress_cells(geometry, temperatures, self.C)
        self.assertEqual([c[0] for c in cells], [0.0] * 20)


class TheGradientStressIsSelfEquilibrating(unittest.TestCase):
    """A free body carries no net force, whatever shape its profile is."""

    def net(self, field):
        return (math.fsum(v * m for v, m in zip(field.values, field.measures)),
                math.fsum(abs(v) * m
                          for v, m in zip(field.values, field.measures)))

    def test_a_cooled_plate_carries_no_net_in_plane_force(self):
        result = wall_study().run()
        field = result.field_at("model.stress_axial@Wall", result.t[-1])
        net, scale = self.net(field)
        self.assertLess(abs(net), 1e-9 * scale)

    def test_a_parabolic_profile_is_tensile_at_both_faces(self):
        """The bending term removes the linear part, so what is left is even.

        Worth pinning because the intuition from a *linear* profile - hot side
        compressive, cold side tensile - is the opposite of what a plate
        heated through its volume actually does.
        """
        result = wall_study().run()
        field = result.field_at("model.stress_axial@Wall", result.t[-1])
        middle = field.values[len(field.values) // 2]
        self.assertGreater(field.values[0], 0.0)
        self.assertGreater(field.values[-1], 0.0)
        self.assertLess(middle, 0.0)

    def test_a_pellet_is_compressed_at_its_centre_and_pulled_at_its_rim(self):
        """Which is why fuel cracks radially, from the outside in."""
        result = pellet_study().run()
        hoop = result.field_at("model.stress_hoop@Fuel", result.t[-1])
        self.assertLess(hoop.values[0], 0.0)
        self.assertGreater(hoop.values[-1], 0.0)

    def test_it_refuses_a_body_that_has_no_gradient(self):
        config = g4gen.default_config()
        config["volumes"] = [
            {"name": "Lump", "shape": "box", "mother": "World", "unit": "cm",
             "params": {"half_x": 5, "half_y": 5, "half_z": 1},
             "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
             "material": "G4_STAINLESS-STEEL", "sensitive": True}]
        spec = g4regions.SystemSpec.from_config(config)
        spec.regions["Lump"].mixture = g4molecule.Mixture(
            [(g4molecule.lookup("Fe"), 1)], density=7.9)
        study = g4study.Study("a lumped body")
        study.goals = [g4study.Goal(quantity="stress_vm", where=["Lump"])]
        use(study, "heat", "lumped", ["Lump"])
        use(study, "thermal_stress", "gradient_1d", ["Lump"])
        study.schedule.update(t_end=10, dt=1)
        plan = g4compile.compile_study(study, spec)
        with self.assertRaises(g4system.SystemError) as caught:
            plan.run()
        message = str(caught.exception)
        self.assertIn("no gradient", message)
        self.assertIn("constrained_1d", message)


# ---------------------------------------------------------------------------
# 2. A gap that follows the metal
# ---------------------------------------------------------------------------

class AGapFollowsTheMetal(unittest.TestCase):

    def test_the_gap_narrows_as_the_pellet_heats(self):
        widths = [pellet_study(power=power).run().final("model.gap_width@Fuel")
                  for power in (50.0, 200.0, 400.0)]
        for wide, narrow in zip(widths, widths[1:]):
            self.assertLess(narrow, wide)
        self.assertLess(widths[0], 80e-6)

    def test_and_the_conductance_rises_as_it_does(self):
        for power in (50.0, 200.0, 400.0):
            result = pellet_study(power=power).run()
            width = result.final("model.gap_width@Fuel")
            conductance = result.final("model.gap_conductance@Fuel")
            self.assertAlmostEqual(conductance, 0.15 / width, places=6)

    def test_a_narrowing_gap_makes_the_pellet_cooler_than_a_frozen_one(self):
        """The loop, and the size of it.

        A conductance held at its cold value cannot narrow, so the pellet it
        describes runs hotter and hotter than the real one as the power rises.
        """
        gaps = []
        for power in (100.0, 250.0, 400.0):
            live = pellet_study(power=power).run().final(
                "model.temperature_max@Fuel")
            frozen = pellet_study(power=power, gap_width=None,
                                  gap_conductance=0.15 / 80e-6).run().final(
                "model.temperature_max@Fuel")
            self.assertLess(live, frozen)
            gaps.append(frozen - live)
        for small, large in zip(gaps, gaps[1:]):
            self.assertGreater(large, small)
        self.assertGreater(gaps[-1], 100.0)

    def test_the_gap_and_the_growth_are_the_same_expansion(self):
        result = pellet_study(power=300.0).run()
        growth = result.final("model.displacement@Fuel")
        width = result.final("model.gap_width@Fuel")
        # The pellet grows outward, the clad's inner surface grows outward
        # too, and the gap is what is left. Both movements come from the one
        # `face_movement`, so the arithmetic has to close.
        self.assertGreater(growth, 0.0)
        self.assertLess(width, 80e-6)
        self.assertGreater(80e-6 - width, 0.5 * growth)

    def test_it_stops_at_the_roughness_rather_than_closing_to_nothing(self):
        result = pellet_study(power=3000.0).run()
        self.assertGreaterEqual(result.final("model.gap_width@Fuel"), 2e-6)
        self.assertLessEqual(result.final("model.gap_conductance@Fuel"),
                             0.15 / 2e-6 + 1.0)

    def test_stating_both_a_width_and_a_conductance_is_refused(self):
        plan = pellet_study(gap_width=80e-6, gap_conductance=5000.0)
        with self.assertRaises(g4system.SystemError) as caught:
            plan.run()
        self.assertIn("two answers to one question", str(caught.exception))

    def test_a_width_with_nothing_in_the_gap_is_refused(self):
        config = pellet_study(power=100.0)
        owner = None
        for domain in config.model.blocks["model"].domains:
            if getattr(domain, "ID", "") == "heat.stack_1d":
                owner = domain
        owner.params["gap_gas_conductivity"] = 0.0
        with self.assertRaises(g4system.SystemError) as caught:
            config.run()
        self.assertIn("conductivity of whatever is in the gap",
                      str(caught.exception))

    def test_a_cold_pellet_leaves_the_gap_where_it_was_measured(self):
        result = pellet_study(power=0.0).run()
        self.assertAlmostEqual(result.final("model.gap_width@Fuel"), 80e-6,
                               places=9)


class WhatAFaceMovesBy(unittest.TestCase):
    """The one function a gap and a displacement both read."""

    def geometry(self, shape, inner=0.0, outer=0.01, cells=4):
        faces = [inner + (outer - inner) * i / cells for i in range(cells + 1)]
        return {"shape": shape, "faces": faces,
                "centres": [(a + b) / 2 for a, b in zip(faces, faces[1:])],
                "volumes": [1.0] * cells}

    def test_a_curved_body_scales_about_its_own_axis(self):
        geometry = self.geometry("cylindrical", 0.0, 0.01)
        moved = g4domain.face_movement(geometry, 100.0, 1e-5, "outer")
        self.assertAlmostEqual(moved, 1e-5 * 0.01 * 100.0, places=15)

    def test_an_inner_radius_moves_outward_too(self):
        geometry = self.geometry("cylindrical", 0.004, 0.01)
        moved = g4domain.face_movement(geometry, 100.0, 1e-5, "inner")
        self.assertAlmostEqual(moved, 1e-5 * 0.004 * 100.0, places=15)

    def test_a_slab_grows_by_its_thickness_and_its_inner_face_stays(self):
        geometry = self.geometry("planar", 0.0, 0.02)
        self.assertAlmostEqual(
            g4domain.face_movement(geometry, 100.0, 1e-5, "outer"),
            1e-5 * 0.02 * 100.0, places=15)
        self.assertEqual(
            g4domain.face_movement(geometry, 100.0, 1e-5, "inner"), 0.0)

    def test_nothing_moves_without_a_temperature_change(self):
        geometry = self.geometry("cylindrical")
        self.assertEqual(g4domain.face_movement(geometry, 0.0, 1e-5, "outer"),
                         0.0)
        self.assertEqual(g4domain.face_movement(geometry, 100.0, 0.0, "outer"),
                         0.0)


# ---------------------------------------------------------------------------
# 3. An interface both sides agree about
# ---------------------------------------------------------------------------

class TheInterfaceBalancesExactly(unittest.TestCase):
    """Not to a tolerance - by construction.

    A stream that warms as it passes is at neither its inlet nor its outlet
    temperature, so using either at the wall puts the interface power out by
    roughly the amount the fluid rose. What the wall is given instead is the
    temperature that makes the two sides equal identically:

        q   = m_dot*cp*(1 - exp(-1/(R*m_dot*cp)))*(T_node - T_in)
        T_f = T_node - q*R

    and `(T_node - T_f)/R` is `q` again. So the residual below should be zero
    to rounding, and if it is ever not, something has changed that should not
    have.
    """

    CASES = ((0.002, 3000.0), (0.02, 3000.0), (0.2, 3000.0),
             (0.02, 500.0), (0.02, 20000.0))

    def test_the_two_sides_agree_to_rounding(self):
        for flow, h in self.CASES:
            result = wall_study(flow=flow, h=h).run()
            residual = result.final("model.interface_balance@Wall")
            self.assertLess(abs(residual), 1e-12, f"flow={flow} h={h}")

    def test_all_the_power_generated_reaches_the_stream(self):
        for flow, h in self.CASES:
            result = wall_study(power=4000.0, flow=flow, h=h).run()
            self.assertAlmostEqual(
                result.final("model.interface_power@Wall"), 4000.0, places=3)

    def test_a_stream_that_is_not_moving_carries_nothing(self):
        """And does not remove heat forever from a fluid going nowhere."""
        result = wall_study(flow=0.0).run()
        self.assertEqual(result.final("model.interface_power@Wall"), 0.0)
        self.assertEqual(result.final("model.coolant_outlet@Wall"), 300.0)

    def test_the_steady_state_matches_a_hand_solve(self):
        result = wall_study().run()
        want = wall_hand_solve()
        for signal, expected in (
                ("model.temperature_max@Wall", want["peak"]),
                ("model.wall_surface@Wall", want["surface"]),
                ("model.coolant_temperature@Wall", want["fluid"]),
                ("model.coolant_outlet@Wall", want["outlet"])):
            self.assertAlmostEqual(result.final(signal), expected, delta=0.5,
                                   msg=signal)

    def test_and_converges_on_it_as_the_wall_is_refined(self):
        """First order, and small - which is worth stating rather than hoping.

        The outermost cell's resistance to its own surface is the linear
        conduction across that half cell, and the heat generated *inside* the
        half cell is not in it. That leaves a first-order term: 0.41 K at five
        cells and 0.035 K at eighty, against a 425 K rise. It converges, it
        converges monotonically, and it is not second order.
        """
        want = wall_hand_solve()["peak"]
        errors = [abs(wall_study(nodes=n).run().final(
            "model.temperature_max@Wall") - want) for n in (10, 20, 40, 80)]
        for coarse, fine in zip(errors, errors[1:]):
            self.assertGreater(coarse / fine, 1.6)
        self.assertLess(errors[-1], 0.05)


class ACooledFaceIsNotTheOutermostNode(unittest.TestCase):
    """The half-cell the convective boundary used to leave out.

    A held face has always used the exact conductance of the half shell
    between the outermost node and the surface. A convective face did not: it
    applied `h*A*(T_fluid - T_node)` as though the node were the surface,
    which puts every temperature in the body low by `q*dx/(2*k*A)`. On a
    ten-cell steel plate carrying 4 kW that is 27 K, and nothing about the
    answer looks wrong.
    """

    def bar(self, nodes=10):
        made = g4system.make_block("thermal_bar", "P", {
            "n_nodes": nodes, "length": 0.02, "geometry": "planar",
            "area": 0.01, "k": 15.0, "right_bc": "convective",
            "left_bc": "insulated", "h": 3000.0})
        made.configure()
        return made

    def test_the_half_cell_is_in_series_with_the_film(self):
        bar = self.bar()
        node = 500.0
        resistance = bar.face_resistance("right", node)
        self.assertAlmostEqual(resistance, (0.02 / 10 / 2) / (15.0 * 0.01),
                               places=12)
        flux = bar._boundary_flux("right", node, 300.0)
        expected = (300.0 - node) / (1.0 / (3000.0 * 0.01) + resistance)
        self.assertAlmostEqual(flux, expected, places=9)

    def test_leaving_it_out_would_be_worth_tens_of_kelvin(self):
        """The size of the error, so the fix is not mistaken for a detail."""
        bar = self.bar(nodes=10)
        resistance = bar.face_resistance("right", 500.0)
        self.assertGreater(4000.0 * resistance, 25.0)

    def test_a_live_film_coefficient_overrides_the_stated_one(self):
        bar = self.bar()
        held = bar._boundary_flux("right", 500.0, 300.0, 0.0)
        driven = bar._boundary_flux("right", 500.0, 300.0, 30000.0)
        self.assertGreater(abs(driven), abs(held))

    def test_the_wetted_surface_is_reported_separately(self):
        result = wall_study().run()
        node = result.final("model.temperature_back@Wall")
        surface = result.final("model.wall_surface@Wall")
        power = result.final("model.interface_power@Wall")
        self.assertGreater(node, surface)
        # And the difference is exactly the half-cell drop.
        bar = self.bar(nodes=20)
        self.assertAlmostEqual(node - surface,
                               power * bar.face_resistance("right", node),
                               delta=0.05)


class ACooledFaceIsSaidNotGuessed(unittest.TestCase):

    def test_a_face_cannot_be_both_cooled_and_held(self):
        plan = wall_study()
        for domain in plan.model.blocks["model"].domains:
            if getattr(domain, "ID", "") == "heat.stack_1d":
                domain.params["right_temperature"] = 400.0
        with self.assertRaises(g4system.SystemError) as caught:
            plan.run()
        self.assertIn("one boundary condition", str(caught.exception))

    def test_a_profile_with_no_cooled_face_named_is_refused(self):
        plan = wall_study()
        for domain in plan.model.blocks["model"].domains:
            if getattr(domain, "ID", "") == "heat.stack_1d":
                domain.params["cooled_face"] = "none"
        with self.assertRaises(g4system.SystemError) as caught:
            plan.run()
        self.assertIn("which face it flows over", str(caught.exception))

    def test_an_unknown_face_says_what_the_choices_are(self):
        plan = wall_study()
        for domain in plan.model.blocks["model"].domains:
            if getattr(domain, "ID", "") == "heat.stack_1d":
                domain.params["cooled_face"] = "sideways"
        with self.assertRaises(g4system.SystemError) as caught:
            plan.run()
        self.assertIn("'front'", str(caught.exception))


# ---------------------------------------------------------------------------
# 4. All of it reachable from a study
# ---------------------------------------------------------------------------

class TheCatalogOffersAllOfIt(unittest.TestCase):

    def setUp(self):
        g4catalog._ensure_registered()

    def test_the_three_new_methods_are_buildable(self):
        for capability, method in (("thermal_stress", "gradient_1d"),
                                   ("convection", "wall_film")):
            found = g4catalog.CAPABILITY_BY_ID[capability].method(method)
            self.assertIsNotNone(found, f"{capability}.{method}")
            self.assertTrue(found.ready(), f"{capability}.{method}")

    def test_every_quantity_they_advertise_has_a_method_behind_it(self):
        for capability in ("thermal_stress", "convection"):
            cap = g4catalog.CAPABILITY_BY_ID[capability]
            produced = set()
            for method in cap.methods:
                produced.update(method.provides)
            self.assertEqual(sorted(set(cap.provides) - produced), [])

    def test_the_new_quantities_are_defined_with_units(self):
        for quantity, unit in (("stress_hoop", "Pa"), ("stress_radial", "Pa"),
                               ("stress_axial", "Pa"), ("gap_width", "m"),
                               ("gap_conductance", "W/m2/K"),
                               ("coolant_temperature", "K"),
                               ("coolant_outlet", "K"),
                               ("wall_surface", "K"),
                               ("interface_power", "W")):
            spec = g4catalog.quantity(quantity)
            self.assertIsNotNone(spec, quantity)
            self.assertEqual(spec.unit, unit, quantity)

    def test_the_settings_are_on_their_method_pages(self):
        stack = [p.name for p in g4catalog.METHOD_PARAMS["heat.stack_1d"]]
        for name in ("cooled_face", "gap_width", "gap_gas_conductivity",
                     "gap_min_width", "gap_reference_temperature"):
            self.assertIn(name, stack)
        film = [p.name for p in g4catalog.METHOD_PARAMS["convection.wall_film"]]
        for name in ("T_in", "cp", "h", "hydraulic_diameter", "viscosity"):
            self.assertIn(name, film)

    def test_the_gap_ports_exist_only_where_there_is_a_gap(self):
        with_gap = pellet_study(gap_width=80e-6).run()
        self.assertIn("model.gap_width@Fuel", with_gap.data)
        without = wall_study().run()
        self.assertNotIn("model.gap_width@Wall", without.data)


class TheFilmCoefficientCanBeWorkedOut(unittest.TestCase):
    """Dittus-Boelter where the flow says turbulent, the laminar constant below."""

    def domain(self, **params):
        settings = {"hydraulic_diameter": 0.012, "flow_area": 8.8e-5,
                    "fluid_conductivity": 0.56, "viscosity": 9e-5,
                    "cp": 5300.0}
        settings.update(params)
        return g4domain.ConvectionWallFilm(where=["Wall"], params=settings)

    def film(self, flow, **params):
        made = self.domain(**params)
        region = type("R", (), {"name": "Wall"})()
        return made._film(None, 0.0, [], {}, region, 600.0, flow)

    def test_a_stated_coefficient_skips_the_correlation(self):
        self.assertAlmostEqual(self.film(0.3, h=4500.0), 4500.0)

    def test_turbulent_flow_uses_dittus_boelter(self):
        flow = 0.3
        reynolds = flow * 0.012 / (8.8e-5 * 9e-5)
        prandtl = 5300.0 * 9e-5 / 0.56
        want = 0.023 * reynolds ** 0.8 * prandtl ** 0.4 * 0.56 / 0.012
        self.assertGreater(reynolds, 2300.0)
        self.assertAlmostEqual(self.film(flow), want, places=6)

    def test_it_rises_with_the_flow(self):
        values = [self.film(f) for f in (0.05, 0.1, 0.3, 1.0)]
        for slow, fast in zip(values, values[1:]):
            self.assertGreater(fast, slow)

    def test_below_the_transition_it_uses_the_laminar_constant(self):
        self.assertAlmostEqual(self.film(1e-5), 4.36 * 0.56 / 0.012, places=9)

    def test_with_neither_a_coefficient_nor_a_geometry_it_says_so(self):
        made = g4domain.ConvectionWallFilm(where=["Wall"], params={})
        region = type("R", (), {"name": "Wall"})()
        with self.assertRaises(g4system.SystemError) as caught:
            made._film(None, 0.0, [], {}, region, 600.0, 0.3)
        self.assertIn("State h", str(caught.exception))


if __name__ == "__main__":
    unittest.main(verbosity=2)
