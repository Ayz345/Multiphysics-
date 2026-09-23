"""
One finite-element backend under three domains, and the same code in 3-D.

    python tests/test_fem_backend.py

Roadmap stage 5. Heat through a body, matter diffusing through it and a current
crossing it are one equation with different coefficients, and the app kept three
hand-written copies of it: the conduction bar's shell conductances, the species
transport's face areas over centre distances, and the Joule method's series
resistances. `g4fem` is the one copy, on scikit-fem, and nothing in it is an
element matrix or a shape function written here.

1. **The stack is the conduction bar it replaced.** Every shell conductance,
   cell volume and face the bar computed by hand is scikit-fem's integral now,
   equal to the closed forms to rounding; a film is in series with the half
   cell, a stated flux arrives whole, and one conductivity is one per element
   to the bit. `tests/domain_snapshot.py` holds every case of the three domains
   against the code before the change.
2. **Three domains, one operator.** The heat, the matter and the current in a
   body are assembled on the one stack the temperature is solved on, and the
   three copies are gone. Two of them disagreed about a curved body, and the
   collapse settled it both times on the closed form: a current through a
   tube's wall used a height taken at each shell's own radius, which put this
   tube's resistance 28 % low, and matter crossing a curved body took each
   face's area over the distance between centres rather than the shell between
   them.
3. **The same code at ndim = 3.** A solid of linear tetrahedra through the same
   operator: a held slab is a straight line at every vertex and its resistance
   the formula, to rounding; a tube's radial conduction converges on the
   logarithm at second order; and a heated, cooled solid run on the app's own
   integrator settles on the analytical profile with the heat balanced.
4. **What it will not assemble, it says.**
5. **What a review of this stage found**, pinned shut: a face reports
   everything that crosses it, including the heat that runs straight from one
   held face to another through a body one element thick; and two faces
   meeting at a node hold it at one value or are refused, whichever order they
   were named in.
6. **What a second review found**, pinned shut: both of meshfem's backends
   keep one contract where two held faces meet - refused, or settled by a
   stated precedence, never by how the names sort; a steady problem with no
   answer, or one singular to rounding, is refused in words rather than
   answered with 1e16 K; a point no element uses is refused by the mesh and
   left out by the mesher; the heat at an edge two held faces share is split
   by their areas there, not given to whichever was named first; and a
   coefficient that is negative or not a number is refused.
"""

import inspect
import math
import os
import sys
import unittest
from unittest.mock import patch

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for path in (ROOT, HERE):
    if path not in sys.path:
        sys.path.insert(0, path)

import g4blocks  # noqa: F401  (registers the block types)
import g4compile
import g4domain
import g4elec
import g4fem
import g4gen
import g4molecule
import g4regions
import g4study
import g4system
from g4meshfield import Mesh
from g4system import Block, Port


def has_gmsh():
    try:
        import gmsh                                       # noqa: F401
    except ImportError:
        return False
    return True


# ---------------------------------------------------------------------------
# Meshes for the solid, made without a mesher: a box of tetrahedra, and the
# same box bent into a quarter of a tube. Straight-edged, so a curved face is
# approximated by its chords - which is part of what refining one measures.
# ---------------------------------------------------------------------------

def _mesh_from(skmesh, faces_at, geometry):
    points = skmesh.p.T
    boundary = skmesh.facets[:, skmesh.boundary_facets()]
    faces, facets = {}, {}
    for name, test in faces_at.items():
        on = test(points)
        chosen = [tuple(int(i) for i in column) for column in boundary.T
                  if on[column].all()]
        facets[name] = chosen
        faces[name] = sorted({i for facet in chosen for i in facet})
    return Mesh(geometry, "body", points.tolist(), "tetra",
                skmesh.t.T.tolist(), faces=faces, face_cells=facets)


def box(nx, ny, nz, lx, ly, lz):
    from skfem import MeshTet
    skmesh = MeshTet.init_tensor(np.linspace(0.0, lx, nx + 1),
                                 np.linspace(0.0, ly, ny + 1),
                                 np.linspace(0.0, lz, nz + 1))
    tol = 1e-12
    return _mesh_from(skmesh, {
        "x-": lambda p: np.abs(p[:, 0]) < tol,
        "x+": lambda p: np.abs(p[:, 0] - lx) < tol,
        "y-": lambda p: np.abs(p[:, 1]) < tol,
        "y+": lambda p: np.abs(p[:, 1] - ly) < tol,
        "z-": lambda p: np.abs(p[:, 2]) < tol,
        "z+": lambda p: np.abs(p[:, 2] - lz) < tol}, "Box")


def quarter_tube(nr, nt, nz, inner, outer, height):
    from skfem import MeshTet
    skmesh = MeshTet.init_tensor(np.linspace(inner, outer, nr + 1),
                                 np.linspace(0.0, math.pi / 2, nt + 1),
                                 np.linspace(0.0, height, nz + 1))
    r, theta, z = skmesh.p
    bent = MeshTet(np.array([r * np.cos(theta), r * np.sin(theta), z]),
                   skmesh.t)
    tol = 1e-9

    def radius(p):
        return np.hypot(p[:, 0], p[:, 1])

    return _mesh_from(bent, {
        "inner": lambda p: np.abs(radius(p) - inner) < tol,
        "outer": lambda p: np.abs(radius(p) - outer) < tol,
        "bottom": lambda p: np.abs(p[:, 2]) < tol,
        "top": lambda p: np.abs(p[:, 2] - height) < tol}, "Tube")


# ---------------------------------------------------------------------------
# 1. The stack is the conduction bar it replaced
# ---------------------------------------------------------------------------

class TheStackIsTheBarItReplaced(unittest.TestCase):
    """Each number the bar wrote by hand, now integrated, against its formula."""

    CASES = (("planar", 0.0, 3e-4), ("cylindrical", 0.0, 0.02),
             ("cylindrical", 0.004, 0.02), ("spherical", 0.0, None),
             ("spherical", 0.002, None))

    def stack(self, shape, inner, extent, n=9, length=0.006):
        faces = [inner + i * length / n for i in range(n + 1)]
        return g4fem.Stack(shape, faces, extent if extent else 1.0)

    @staticmethod
    def shell(shape, a, b, extent):
        """The exact steady conductance between two depths, per unit k."""
        if shape == "planar":
            return extent / (b - a)
        if shape == "cylindrical":
            return 2.0 * math.pi * extent / math.log(b / a)
        return 4.0 * math.pi / (1.0 / a - 1.0 / b)

    @staticmethod
    def volume(shape, a, b, extent):
        if shape == "planar":
            return extent * (b - a)
        if shape == "cylindrical":
            return math.pi * (b * b - a * a) * extent
        return 4.0 / 3.0 * math.pi * (b ** 3 - a ** 3)

    def test_every_shell_conductance_is_the_closed_form(self):
        for shape, inner, extent in self.CASES:
            with self.subTest(shape=shape, inner=inner):
                stack = self.stack(shape, inner, extent)
                operator = stack.operator()
                c = stack.centres
                got = operator.conductances(1.0)
                for i, (a, b) in enumerate(zip(c, c[1:])):
                    want = self.shell(shape, a, b, extent)
                    self.assertLess(abs(got[i] - want) / want, 1e-13)
                right = self.shell(shape, c[-1], stack.faces[-1], extent)
                self.assertLess(abs(stack.surface_conductance("right") - right)
                                / right, 1e-13)
                if inner > 0 or shape == "planar":
                    left = self.shell(shape, stack.faces[0], c[0], extent)
                    self.assertLess(abs(stack.surface_conductance("left")
                                        - left) / left, 1e-13)
                else:
                    # The centre of a solid body: no area, no conduction.
                    self.assertEqual(stack.surface_conductance("left"), 0.0)

    def test_every_cell_holds_the_shell_it_is(self):
        for shape, inner, extent in self.CASES:
            with self.subTest(shape=shape, inner=inner):
                stack = self.stack(shape, inner, extent)
                f = stack.faces
                for i, got in enumerate(stack.volumes):
                    want = self.volume(shape, f[i], f[i + 1], extent)
                    self.assertLess(abs(got - want) / want, 1e-14)

    def test_a_film_is_in_series_with_the_half_cell(self):
        stack = self.stack("cylindrical", 0.004, 0.02)
        operator = stack.operator(exchanging=("right",))
        k, h, outside = 15.0, 3000.0, 300.0
        values = np.linspace(700.0, 500.0, len(stack.centres))
        half = k * stack.surface_conductance("right")
        film = h * stack.areas[-1]
        want = (outside - values[-1]) / (1.0 / half + 1.0 / film)
        got = operator.face_flows(k, values, film={"right": (h, outside)})
        self.assertLess(abs(got["right"] - want) / abs(want), 1e-13)
        self.assertEqual(operator.surface_flow("right", k, values[-1],
                                               outside, h=h), got["right"])

    def test_a_stated_flux_arrives_whole_and_silence_is_zero(self):
        stack = self.stack("planar", 0.0, 3e-4)
        operator = stack.operator(exchanging=("left", "right"))
        values = np.linspace(2.0, 1.0, len(stack.centres))
        got = operator.face_flows(1e-9, values, flux={"left": 1e-6})
        self.assertEqual(got["left"], 1e-6 * 3e-4)
        # Nothing exchanged through the right face: exactly nothing, not a
        # difference between two equal numbers.
        self.assertEqual(got["right"], 0.0)
        # And with no diffusivity at all, a stated flux still arrives: there
        # is nowhere else for it to go.
        self.assertEqual(operator.face_flows(0.0, values,
                                             flux={"left": 1e-6})["left"],
                         1e-6 * 3e-4)

    def test_one_number_is_one_per_element_to_the_bit(self):
        stack = self.stack("spherical", 0.002, None)
        operator = stack.operator(held=("left",), exchanging=("right",))
        values = np.linspace(900.0, 400.0, len(stack.centres))
        conditions = dict(held={"left": 950.0}, film={"right": (80.0, 300.0)})
        once = operator.flows(4.0, values, **conditions)
        every = operator.flows([4.0] * operator.elements, values, **conditions)
        self.assertEqual(once.tolist(), every.tolist())

    def test_what_the_cells_gain_is_what_crossed_the_faces(self):
        """Every face between cells takes from one and gives to the other."""
        stack = self.stack("cylindrical", 0.0, 0.02)
        operator = stack.operator(held=("right",))
        values = np.array([900.0, 880.0, 845.0, 800.0, 760.0, 700.0, 650.0,
                           610.0, 580.0])
        gained = math.fsum(operator.flows(3.0, values, held={"right": 550.0}))
        crossed = operator.face_flows(3.0, values, held={"right": 550.0})
        self.assertLess(abs(gained - crossed["right"]) / abs(gained), 1e-14)


# ---------------------------------------------------------------------------
# 2. Three domains, one operator
# ---------------------------------------------------------------------------

def tube_spec(name="Wall", inner=0.004, outer=0.009, half_z=0.02,
              material="Water", density=1.0, temperature=400.0, species=None):
    config = g4gen.default_config()
    config["volumes"] = [
        {"name": name, "shape": "tube", "mother": "World", "unit": "m",
         "params": {"rmin": inner, "rmax": outer, "half_z": half_z},
         "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "m",
         "material": "G4_WATER", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(config)
    parts = species or [(material, 1.0)]
    spec.regions[name].mixture = g4molecule.Mixture(
        [(g4molecule.lookup(m), share) for m, share in parts], density=density)
    spec.regions[name].temperature = temperature
    return spec


def domain(capability, method, where, **params):
    return g4study.Domain(capability=capability, method=method,
                          where=list(where), params=params, why="test")


def coupled(plan):
    return next(b for b in plan.model.blocks.values()
                if isinstance(b, g4domain.CoupledModel))


class ThreeDomainsOneOperator(unittest.TestCase):
    """The heat, the matter and the current, on the one stack."""

    def plan(self):
        spec = tube_spec(species=[("Water", 0.95), ("Ethanol", 0.05)])
        s = g4study.Study("one body, three fields")
        s.goals = [g4study.Goal(quantity="temperature_max", where=["Wall"])]
        s.domains = [
            domain("heat", "stack_1d", ["Wall"], nodes=6, k=0.6,
                   right_temperature=400.0),
            domain("species_field", "cell_inventory", ["Wall"]),
            domain("species_field", "transport_1d", ["Wall"],
                   diffusivity=1e-8, left_boundary="concentration",
                   left_concentration="Water: 50.0, Ethanol: 3.0"),
            domain("joule_heating", "spatial_1d", ["Wall"], resistivity=10.0,
                   direction="through", drive="voltage", voltage=2.0)]
        s.open.append(g4study.Open(quantity="current", where="Wall", answer=0.0))
        s.schedule.update(t_end=10.0, dt=10.0)
        plan = g4compile.compile_study(s, spec)
        self.assertTrue(plan.wired(), plan.problems + plan.unavailable)
        return plan

    def test_all_three_are_assembled_on_the_stack_the_heat_is_solved_on(self):
        """Every stack is made by a conduction bar, and every operator - the
        matter's and the current's too - is built on one of those."""
        made, built = [], []
        make, build = g4fem.Stack.__init__, g4fem.Stack.operator

        def record_made(stack, *args, **kw):
            caller = inspect.stack()[1]
            made.append((stack, caller.frame.f_locals.get("self")))
            return make(stack, *args, **kw)

        def record_built(stack, held=(), exchanging=(), on="cells"):
            built.append((stack, on))
            return build(stack, held=held, exchanging=exchanging, on=on)

        with patch.object(g4fem.Stack, "__init__", record_made),                 patch.object(g4fem.Stack, "operator", record_built):
            self.plan().run()
        self.assertTrue(made)
        self.assertTrue(all(isinstance(owner, g4blocks.ThermalBar)
                            for _stack, owner in made),
                        "something other than the heat made a mesh")
        stacks = [stack for stack, _owner in made]
        self.assertTrue(all(any(stack is s for s in stacks)
                            for stack, _on in built))
        self.assertIn("cells", [on for _stack, on in built])
        self.assertIn("faces", [on for _stack, on in built])

    def test_and_each_is_evaluated_by_the_backend(self):
        """The path, not only the result: count the calls a derivative makes."""
        plan = self.plan()
        calls = {"flows": 0, "pair_flows": 0, "face_flows": 0, "solve": 0}
        wrapped = {}
        for name in calls:
            original = getattr(g4fem.Operator, name)

            def counting(self, *args, _name=name, _original=original, **kw):
                calls[_name] += 1
                return _original(self, *args, **kw)
            wrapped[name] = counting
        with patch.multiple(g4fem.Operator, **wrapped):
            plan.run()
        self.assertGreater(calls["flows"], 0, "the heat did not use it")
        self.assertGreater(calls["pair_flows"], 0, "the matter did not use it")
        self.assertGreater(calls["solve"], 0, "the current did not use it")

    def test_the_three_hand_written_copies_are_gone(self):
        bar = g4blocks.ThermalBar
        for gone in ("_conductance", "_shell", "_face_area", "_surface_area",
                     "_derivatives_by_face"):
            self.assertFalse(hasattr(bar, gone), gone)
        self.assertFalse(hasattr(g4elec.JouleSpatial, "_series_resistance"))
        source = inspect.getsource(g4domain.SpeciesCellTransport._flows)
        self.assertNotIn("distance", source)


class ACurrentThroughATubeWall(unittest.TestCase):
    """The closed form, where the old series sum took each shell's height at
    its own outer radius and put this tube's resistance 28 % low."""

    INNER, OUTER, HALF, RHO = 0.004, 0.009, 0.02, 0.05

    def test_the_resistance_is_the_logarithm(self):
        spec = tube_spec(material="C", density=2.2, temperature=300.0,
                         inner=self.INNER, outer=self.OUTER, half_z=self.HALF)
        s = g4study.Study("radial heater")
        s.goals = [g4study.Goal(quantity="temperature_max", where=["Wall"])]
        s.domains = [
            domain("heat", "stack_1d", ["Wall"], nodes=8, k=2.0,
                   right_temperature=300.0),
            domain("joule_heating", "spatial_1d", ["Wall"],
                   resistivity=self.RHO, direction="through", drive="voltage",
                   voltage=0.5)]
        s.open.append(g4study.Open(quantity="current", where="Wall", answer=0.0))
        s.schedule.update(t_end=1.0, dt=1.0)
        result = g4compile.compile_study(s, spec).run()
        want = (self.RHO * math.log(self.OUTER / self.INNER)
                / (2.0 * math.pi * 2.0 * self.HALF))
        got = result.final("model.resistance@Wall")
        self.assertLess(abs(got - want) / want, 1e-12)
        self.assertLess(abs(result.final("model.joule_heat@Wall")
                            - 0.25 / want) / (0.25 / want), 1e-12)


class MatterThroughATubeWall(unittest.TestCase):
    """Steady diffusion across a curved wall is the shell's conductance.

    With the face's area over the distance between centres, which is what
    the species transport used, it is a second-order approximation to it;
    with the operator the heat has always used, it is the formula.
    """

    INNER, OUTER, HALF, D = 0.004, 0.009, 0.02, 1e-6

    def test_the_flux_across_it_is_the_logarithm(self):
        spec = tube_spec(inner=self.INNER, outer=self.OUTER, half_z=self.HALF,
                         species=[("Water", 0.95), ("Ethanol", 0.05)])
        s = g4study.Study("permeation")
        s.goals = [g4study.Goal(quantity="temperature_max", where=["Wall"])]
        s.domains = [
            domain("heat", "stack_1d", ["Wall"], nodes=8, k=0.6,
                   right_temperature=400.0),
            domain("species_field", "cell_inventory", ["Wall"]),
            domain("species_field", "transport_1d", ["Wall"],
                   diffusivity=self.D, left_boundary="concentration",
                   left_concentration="Water: 50.0, Ethanol: 4.0",
                   right_boundary="concentration",
                   right_concentration="Water: 50.0, Ethanol: 1.0")]
        s.schedule.update(t_end=400.0, dt=100.0, rtol=1e-10, atol=1e-12)
        plan = g4compile.compile_study(s, spec)
        self.assertTrue(plan.wired(), plan.problems)
        plan.run()
        model = coupled(plan)
        transport = next(d for d in model.domains
                         if d.ID == "species_field.transport_1d")
        _interior, left, right = transport._flows(model, model.last_state,
                                                  model.region("Wall"))
        ethanol = model.species.index("Ethanol")
        want = (self.D * 2.0 * math.pi * 2.0 * self.HALF * (4.0 - 1.0) * 1000.0
                / math.log(self.OUTER / self.INNER))
        self.assertLess(abs(left[ethanol] - want) / want, 1e-6)
        self.assertLess(abs(-right[ethanol] - want) / want, 1e-6)


# ---------------------------------------------------------------------------
# 3. The same code at ndim = 3
# ---------------------------------------------------------------------------

class AHeldSlabInThreeDimensions(unittest.TestCase):
    """A linear field is in the element space, so it is exact to rounding."""

    L, W, H = 0.02, 0.01, 0.005

    def setUp(self):
        self.solid = g4fem.Solid(box(6, 3, 2, self.L, self.W, self.H))
        self.operator = self.solid.operator(held=("x-", "x+"))
        self.x = np.array([self.solid.mesh.points[i][0]
                           for i in self.operator.places])

    def test_every_vertex_is_on_the_straight_line(self):
        held = {"x-": 600.0, "x+": 300.0}
        u = self.operator.solve(15.0, held=held)
        want = 600.0 - 300.0 * self.x / self.L
        self.assertLess(np.max(np.abs(u - want)), 1e-10)

    def test_the_heat_through_it_is_k_a_delta_t_over_l(self):
        held = {"x-": 600.0, "x+": 300.0}
        u = self.operator.solve(15.0, held=held)
        crossing = self.operator.face_flows(15.0, u[:self.operator.states],
                                            held=held)
        want = 15.0 * self.W * self.H * 300.0 / self.L
        self.assertLess(abs(crossing["x-"] - want) / want, 1e-12)
        self.assertLess(abs(crossing["x+"] + want) / want, 1e-12)

    def test_matter_is_the_same_operator_with_a_diffusivity(self):
        held = {"x-": 4000.0, "x+": 1000.0}
        u = self.operator.solve(1e-9, held=held)
        crossing = self.operator.face_flows(1e-9, u[:self.operator.states],
                                            held=held)
        want = 1e-9 * self.W * self.H * 3000.0 / self.L
        self.assertLess(abs(crossing["x-"] - want) / want, 1e-12)

    def test_and_a_current_is_the_same_operator_with_a_conductivity(self):
        rho, volts = 1.7e-8, 1e-3
        held = {"x-": 0.0, "x+": volts}
        u = self.operator.solve(1.0 / rho, held=held)
        current = self.operator.face_flows(1.0 / rho, u[:self.operator.states],
                                           held=held)["x+"]
        want = rho * self.L / (self.W * self.H)
        self.assertLess(abs(volts / current - want) / want, 1e-12)
        heat = math.fsum(self.operator.dissipation(1.0 / rho, u))
        self.assertLess(abs(heat - volts * current) / heat, 1e-12)


class ATubeInThreeDimensions(unittest.TestCase):
    """Radial conduction through a quarter tube, on straight-edged tetrahedra."""

    INNER, OUTER, HEIGHT, K = 0.004, 0.009, 0.004, 15.0

    def error(self, nr):
        solid = g4fem.Solid(quarter_tube(nr, 2 * nr, nr, self.INNER, self.OUTER,
                                         self.HEIGHT))
        operator = solid.operator(held=("inner", "outer"))
        held = {"inner": 700.0, "outer": 300.0}
        u = operator.solve(self.K, held=held)
        points = np.array(solid.mesh.points)[list(operator.places)]
        r = np.hypot(points[:, 0], points[:, 1])
        want = 700.0 - 400.0 * np.log(r / self.INNER) / math.log(
            self.OUTER / self.INNER)
        heat = operator.face_flows(self.K, u[:operator.states],
                                   held=held)["inner"]
        exact = (self.K * (math.pi / 2) * self.HEIGHT * 400.0
                 / math.log(self.OUTER / self.INNER))
        return (math.sqrt(np.mean((u - want) ** 2)),
                abs(heat - exact) / exact)

    def test_it_converges_on_the_logarithm_at_second_order(self):
        """Halving every element's size quarters the error.

        Every direction, because a solution that does not vary along the axis
        still needs tetrahedra that are not needles: holding the axial count
        while refining the rest stretched them, and the largest error then
        fell by less than two per halving.
        """
        coarse, fine = self.error(4), self.error(8)
        self.assertGreater(coarse[0] / fine[0], 3.5)
        self.assertLess(fine[0], 0.2)            # K rms, across 400
        self.assertGreater(coarse[1] / fine[1], 3.5)
        self.assertLess(fine[1], 0.003)


class SolidHeat(Block):
    """A solid's conduction as a block, so the app's own integrator runs it."""

    TYPE = "test_solid_heat"
    FEEDTHROUGH = "none"
    OUTPUTS = (Port("T_max", "temperature", "K"),
               Port("q_film", "power", "W"))

    def __init__(self, name, operator, k, rho_cp, source, h, outside, start):
        super().__init__(name, {})
        self.operator, self.k, self.h, self.outside = operator, k, h, outside
        self.capacity = rho_cp * operator.measures
        self.heating = source * operator.measures
        self.start = start

    def state_names(self):
        return [f"T{i + 1}" for i in range(self.operator.states)]

    def initial_state(self):
        return [self.start] * self.operator.states

    def derivatives(self, t, y, u):
        flow = self.operator.flows(self.k, y,
                                   film={"x+": (self.h, self.outside)})
        return ((flow + self.heating) / self.capacity).tolist()

    def jacobian_pattern(self):
        return self.operator.pattern()

    def outputs(self, t, y, u):
        crossing = self.operator.face_flows(self.k, y,
                                            film={"x+": (self.h, self.outside)})
        return {"T_max": max(y), "q_film": -crossing["x+"]}


class AHeatedCooledSolidOnTheAppsClock(unittest.TestCase):
    """Heated through, insulated but for one face cooled by a film.

    The steady profile is `T = T_f + qL/h + q(L^2 - x^2)/(2k)`, whatever the
    other two directions do, and every watt made has to leave by the film.
    """

    L, W, H = 0.02, 0.006, 0.006
    K, RHO_CP, Q, FILM, FLUID = 15.0, 4.0e6, 1.0e6, 500.0, 300.0

    def run_solid(self, nx):
        solid = g4fem.Solid(box(nx, 2, 2, self.L, self.W, self.H))
        operator = solid.operator(exchanging=("x+",))
        system = g4system.System("solid")
        block = SolidHeat("slab", operator, self.K, self.RHO_CP, self.Q,
                          self.FILM, self.FLUID, self.FLUID)
        system.add(block)
        # Forty diffusion times, so what is left of the slowest mode is far
        # below what the balance is held to.
        t_end = 40.0 * self.L ** 2 * self.RHO_CP / self.K
        system.solver.update(t_end=t_end, dt=t_end / 4, integrator="ros2",
                             rtol=1e-8, atol=1e-6)
        result = system.run()
        y = np.array([result.final(f"slab:T{i + 1}")
                      for i in range(operator.states)])
        x = np.array([solid.mesh.points[i][0] for i in operator.places])
        want = (self.FLUID + self.Q * self.L / self.FILM
                + self.Q * (self.L ** 2 - x ** 2) / (2.0 * self.K))
        rise = self.Q * self.L / self.FILM + self.Q * self.L ** 2 / (2 * self.K)
        return (np.max(np.abs(y - want)) / rise, result.final("slab.q_film"),
                result)

    def test_it_settles_on_the_profile_and_the_heat_leaves_by_the_film(self):
        coarse, _q, _r = self.run_solid(4)
        fine, leaving, result = self.run_solid(8)
        self.assertLess(fine, 5e-3)
        self.assertLessEqual(fine, coarse)
        made = self.Q * self.L * self.W * self.H
        self.assertLess(abs(leaving - made) / made, 1e-5)
        # The structure the operator declared is the one the solver used.
        self.assertEqual(result.jacobian["structure"], "sparse")
        self.assertEqual(result.jacobian["declared_by"], ["slab"])


@unittest.skipUnless(has_gmsh(), "gmsh is not installed in this interpreter")
class AMeshFromTheAppsOwnGeometry(unittest.TestCase):
    """A tube meshed by gmsh through g4volmesh, conducting radially."""

    def test_the_backend_solves_on_what_g4volmesh_builds(self):
        import g4volmesh
        inner, outer, half = 0.01, 0.02, 0.005
        body = g4volmesh.Body("Tube", "tube", {"rmin": inner, "rmax": outer,
                                               "half_z": half}, 1.0)
        body.mesh(0.002)
        solid = g4fem.Solid(body.to_mesh())
        operator = solid.operator(held=("inner", "outer"))
        held = {"inner": 500.0, "outer": 300.0}
        u = operator.solve(20.0, held=held)
        points = np.array(solid.mesh.points)[list(operator.places)]
        r = np.hypot(points[:, 0], points[:, 1])
        want = 500.0 - 200.0 * np.log(r / inner) / math.log(outer / inner)
        self.assertLess(math.sqrt(np.mean((u - want) ** 2)), 1.0)
        heat = operator.face_flows(20.0, u[:operator.states], held=held)
        exact = 20.0 * 2 * math.pi * 2 * half * 200.0 / math.log(outer / inner)
        self.assertLess(abs(heat["inner"] - exact) / exact, 0.02)
        self.assertLess(abs(heat["inner"] + heat["outer"]) / exact, 1e-10)


# ---------------------------------------------------------------------------
# 4. What it will not assemble, it says
# ---------------------------------------------------------------------------

class WhatItWillNotAssemble(unittest.TestCase):

    def test_faces_that_do_not_increase(self):
        with self.assertRaises(g4fem.FemError):
            g4fem.Stack("planar", [0.0, 0.01, 0.005], 1.0)

    def test_a_potential_across_a_solid_cylinder(self):
        stack = g4fem.Stack("cylindrical", [0.0, 0.001, 0.002], 0.01)
        with self.assertRaises(g4fem.FemError) as caught:
            stack.operator(held=("left",), on="faces")
        self.assertIn("axis", str(caught.exception))

    def test_a_face_held_and_exchanging_at_once(self):
        stack = g4fem.Stack("planar", [0.0, 0.01, 0.02], 1.0)
        with self.assertRaises(g4fem.FemError):
            stack.operator(held=("left",), exchanging=("left",))

    def test_a_held_face_given_no_value(self):
        operator = g4fem.Stack("planar", [0.0, 0.01, 0.02], 1.0).operator(
            held=("right",))
        with self.assertRaises(g4fem.FemError) as caught:
            operator.flows(1.0, [300.0, 300.0])
        self.assertIn("right", str(caught.exception))

    def test_a_coefficient_of_the_wrong_length(self):
        operator = g4fem.Stack("planar", [0.0, 0.01, 0.02, 0.03], 1.0).operator()
        with self.assertRaises(g4fem.FemError):
            operator.flows([1.0, 2.0, 3.0], [300.0, 310.0, 320.0])

    def test_a_face_known_only_by_its_points(self):
        mesh = box(2, 1, 1, 0.01, 0.01, 0.01)
        bare = Mesh(mesh.geometry, mesh.frame, mesh.points, "tetra", mesh.cells,
                    faces=dict(mesh.faces))
        with self.assertRaises(g4fem.FemError) as caught:
            g4fem.Solid(bare).operator(held=("x-",))
        self.assertIn("triangles", str(caught.exception))

    def test_a_surface_mesh_is_not_a_solid(self):
        with self.assertRaises(g4fem.FemError):
            g4fem.Solid(Mesh("Skin", "body", [(0, 0, 0), (1, 0, 0), (0, 1, 0)],
                             "triangle", [(0, 1, 2)], support="face"))


# ---------------------------------------------------------------------------
# 5. What a review of this stage found (problems_stage5.md)
#
# Both findings are about the boundary of a solid, which is what stage 6's
# painted faces will stand on: what a face reports crossing it, and what
# happens where two faces meet.
# ---------------------------------------------------------------------------

class AFaceReportsEverythingThatCrossesIt(unittest.TestCase):
    """F1: a held face's flow is its reaction, not only its edges to states.

    A body one element thick has every vertex on a face, so every edge that
    carries heat runs from one held face to the other. Counting only the edges
    that reach a free state reported nothing crossing either face - and a net
    balance of zero cannot tell that apart from two equal and opposite flows
    that were both dropped.
    """

    def cube(self, held=("x-", "x+")):
        return g4fem.Solid(box(1, 1, 1, 1.0, 1.0, 1.0)).operator(held=held)

    def test_a_body_one_element_thick_reports_both_its_faces(self):
        operator = self.cube()
        held = {"x-": 600.0, "x+": 300.0}
        values = operator.solve(1.0, held=held)
        self.assertEqual(operator.states, 0, "every vertex should be held")
        crossing = operator.face_flows(1.0, values[:operator.states], held=held)
        # k A dT / L, with A = L = 1: the field is linear, so it is exact.
        self.assertAlmostEqual(crossing["x-"], 300.0, places=9)
        self.assertAlmostEqual(crossing["x+"], -300.0, places=9)

    def test_and_what_crosses_agrees_with_the_element_integral(self):
        """`int k |grad T|^2` is the flow times the drop across the body."""
        operator = self.cube()
        held = {"x-": 600.0, "x+": 300.0}
        values = operator.solve(1.0, held=held)
        crossing = operator.face_flows(1.0, values[:operator.states], held=held)
        heat = math.fsum(operator.dissipation(1.0, values))
        self.assertAlmostEqual(heat, crossing["x-"] * 300.0, places=6)

    def test_a_current_across_it_dissipates_what_it_carries(self):
        rho, volts = 1.7e-8, 1e-3
        operator = self.cube()
        held = {"x-": 0.0, "x+": volts}
        values = operator.solve(1.0 / rho, held=held)
        current = operator.face_flows(1.0 / rho, values[:operator.states],
                                      held=held)["x+"]
        self.assertAlmostEqual(volts / current, rho, places=15)
        heat = math.fsum(operator.dissipation(1.0 / rho, values))
        self.assertLess(abs(heat - volts * current) / heat, 1e-12)

    def test_and_matter_crossing_it_is_the_same_number(self):
        operator = self.cube()
        held = {"x-": 4000.0, "x+": 1000.0}
        values = operator.solve(1e-9, held=held)
        crossing = operator.face_flows(1e-9, values[:operator.states],
                                       held=held)
        self.assertAlmostEqual(crossing["x-"], 1e-9 * 3000.0, places=15)

    def test_a_film_face_that_shares_a_held_face_s_nodes_still_balances(self):
        """Where a face's node is held, its exchange is that face's reaction.

        The two together are what crossed the boundary, so a body whose faces
        are all named or insulated still closes.
        """
        solid = g4fem.Solid(box(2, 2, 2, 0.02, 0.01, 0.01))
        operator = solid.operator(held=("x-", "x+"), exchanging=("y+",))
        held = {"x-": 600.0, "x+": 300.0}
        film = {"y+": (250.0, 290.0)}
        values = operator.solve(15.0, held=held, film=film)
        crossing = operator.face_flows(15.0, values[:operator.states],
                                       held=held, film=film)
        self.assertLess(abs(math.fsum(crossing.values()))
                        / abs(crossing["x-"]), 1e-12)
        self.assertGreater(abs(crossing["y+"]), 1.0, "the film must be doing "
                                                     "something to be checked")

    def test_the_rates_of_a_stack_are_unchanged_by_all_of_this(self):
        """A stack's surface reaches one cell, and still reports what it did."""
        stack = g4fem.Stack("cylindrical", [0.004 + 0.0005 * i
                                            for i in range(7)], 0.02)
        operator = stack.operator(held=("right",))
        values = np.linspace(900.0, 700.0, 6)
        gained = math.fsum(operator.flows(3.0, values, held={"right": 650.0}))
        crossing = operator.face_flows(3.0, values, held={"right": 650.0})
        self.assertLess(abs(gained - crossing["right"]) / abs(gained), 1e-14)


@unittest.skipUnless(has_gmsh(), "gmsh is not installed in this interpreter")
class AMeshThatIsBothAtOnce(unittest.TestCase):
    """F1 again, on a real mesh: some elements span the body, some do not."""

    def test_a_thin_plate_from_gmsh_reports_its_faces_exactly(self):
        import g4volmesh
        thickness, side = 0.002, 0.02
        body = g4volmesh.Body("Plate", "box",
                              {"half_x": thickness / 2, "half_y": side / 2,
                               "half_z": side / 2}, 1.0)
        body.mesh(0.002)
        solid = g4fem.Solid(body.to_mesh())
        operator = solid.operator(held=("x-", "x+"))
        # The mesh has to be the mixed case to be the test: free vertices,
        # and edges running straight from one held face to the other.
        self.assertGreater(operator.states, 0)
        first = set(int(i) for i in operator.surfaces["x-"].nodes)
        second = set(int(i) for i in operator.surfaces["x+"].nodes)
        across = sum(1 for a, b in zip(operator._a, operator._b)
                     if (int(a) in first and int(b) in second)
                     or (int(a) in second and int(b) in first))
        self.assertGreater(across, 0, "no element spans the plate")
        held = {"x-": 500.0, "x+": 300.0}
        values = operator.solve(20.0, held=held)
        crossing = operator.face_flows(20.0, values[:operator.states],
                                       held=held)
        want = 20.0 * side * side * 200.0 / thickness
        self.assertLess(abs(crossing["x-"] - want) / want, 1e-9)
        self.assertLess(abs(crossing["x+"] + want) / want, 1e-9)


class TwoFacesMeetingAtANodeHoldItAtOneValue(unittest.TestCase):
    """F2: a shared node took whichever face was named last.

    Named faces share their edges - and on a part someone paints, adjacent
    faces always do. Holding one at 600 K and the other at 300 K used to
    depend on the order the faces were listed in, and moved a vertex in the
    middle of the body by 21 K.
    """

    def sheared(self, divisions=3):
        described = box(divisions, divisions, divisions, 1.0, 1.0, 1.0).to_dict()
        described["points"] = [[x + 0.2 * y, y, z]
                               for x, y, z in described["points"]]
        return g4fem.Solid(Mesh.from_dict(described))

    def test_faces_that_disagree_are_refused_whichever_way_round(self):
        solid = self.sheared()
        for order in (("x-", "y-"), ("y-", "x-")):
            operator = solid.operator(held=order)
            with self.assertRaises(g4fem.FemError) as caught:
                operator.solve(1.0, held={"x-": 600.0, "y-": 300.0})
            said = str(caught.exception)
            self.assertIn("x-", said)
            self.assertIn("y-", said)
            self.assertIn("600", said)

    def test_faces_that_agree_give_the_same_answer_either_way_round(self):
        solid = self.sheared()
        held = {"x-": 600.0, "y-": 600.0}
        answers = []
        for order in (("x-", "y-"), ("y-", "x-")):
            operator = solid.operator(held=order, exchanging=("x+",))
            values = operator.solve(1.0, held=held, film={"x+": (5.0, 300.0)})
            answers.append({place: float(value) for place, value
                            in zip(operator.places, values)})
        self.assertEqual(answers[0], answers[1])

    def test_a_disagreement_that_only_appears_later_is_caught(self):
        """A held value may be a number the model is producing."""
        operator = self.sheared().operator(held=("x-", "y-"))
        operator.solve(1.0, held={"x-": 600.0, "y-": 600.0})
        with self.assertRaises(g4fem.FemError):
            operator.solve(1.0, held={"x-": 600.0, "y-": 599.0})
        # And the rates path is held to it too, not only the steady solve.
        with self.assertRaises(g4fem.FemError):
            operator.flows(1.0, np.full(operator.states, 500.0),
                           held={"x-": 600.0, "y-": 599.0})

    def test_a_held_face_may_share_its_nodes_with_a_film_face(self):
        """That is not a conflict: one states a value, the other exchanges."""
        solid = self.sheared()
        operator = solid.operator(held=("x-",), exchanging=("y-",))
        values = operator.solve(1.0, held={"x-": 600.0},
                                film={"y-": (10.0, 300.0)})
        crossing = operator.face_flows(1.0, values[:operator.states],
                                       held={"x-": 600.0},
                                       film={"y-": (10.0, 300.0)})
        self.assertLess(abs(math.fsum(crossing.values()))
                        / abs(crossing["x-"]), 1e-10)


# ---------------------------------------------------------------------------
# 6. What a second review of this stage found (problems_stage5_review2.md)
#
# Each of these failed, or could not be written, against the code the review
# read (a9cc8a1).
# ---------------------------------------------------------------------------

def gmsh_box(half=0.05, size=0.02, name="Block"):
    import g4volmesh
    body = g4volmesh.Body.from_volume(
        {"name": name, "shape": "box", "unit": "m",
         "params": {"half_x": half, "half_y": half, "half_z": half}})
    return body.mesh(size=size)


def deck_boundary(deck):
    """{node: value} from a deck's *BOUNDARY block, and how often each node."""
    lines = deck.splitlines()
    start = lines.index("*BOUNDARY") + 1
    found, counts = {}, {}
    for line in lines[start:]:
        if line.startswith("*"):
            break
        node, _first, _last, value = [part.strip() for part in line.split(",")]
        counts[int(node)] = counts.get(int(node), 0) + 1
        found[int(node)] = float(value)
    return found, counts


@unittest.skipUnless(has_gmsh(), "gmsh is not installed here")
class OneContractWhereTwoHeldFacesMeet(unittest.TestCase):
    """F1: meshfem's two backends disagreed about an edge two held faces share.

    The app's backend refused it; the CalculiX deck wrote one `*BOUNDARY` line
    per face in the order the names sort, and CalculiX let the last line win -
    so renaming a face moved the edge's temperature. Now both refuse it, or
    both hold each shared node at the face a stated precedence puts first.
    """

    @classmethod
    def setUpClass(cls):
        cls.body = gmsh_box()
        cls.shared = sorted(set(cls.body.face_nodes["x-"])
                            & set(cls.body.face_nodes["y-"]))

    def test_the_deck_refuses_two_faces_meeting_at_two_values(self):
        import g4volmesh
        with self.assertRaises(g4volmesh.MeshError) as caught:
            self.body.heat_deck(conductivity=10.0,
                                boundary={"x-": 600.0, "y-": 300.0})
        said = str(caught.exception)
        for words in ("x-", "y-", "600", "300", "edge_precedence"):
            self.assertIn(words, said)

    def test_a_precedence_writes_each_held_node_once_as_its_owner_says(self):
        deck = self.body.heat_deck(conductivity=10.0,
                                   boundary={"x-": 600.0, "y-": 300.0},
                                   precedence=("y-",))
        found, counts = deck_boundary(deck)
        self.assertEqual(set(counts.values()), {1})
        self.assertEqual(set(found), set(self.body.face_nodes["x-"])
                         | set(self.body.face_nodes["y-"]))
        self.assertTrue(self.shared)
        self.assertEqual({found[n] for n in self.shared}, {300.0})
        only_x = set(self.body.face_nodes["x-"]) - set(self.shared)
        self.assertEqual({found[n] for n in only_x}, {600.0})

    def test_renaming_a_face_does_not_move_its_edge(self):
        """The review's probe: y- renamed to sort before x- in the deck."""
        import copy
        renamed = copy.copy(self.body)
        renamed.face_nodes = dict(self.body.face_nodes)
        renamed.face_nodes["a-cold"] = renamed.face_nodes.pop("y-")
        before = self.body.heat_deck(conductivity=10.0,
                                     boundary={"x-": 600.0, "y-": 300.0},
                                     precedence=("y-",))
        after = renamed.heat_deck(conductivity=10.0,
                                  boundary={"x-": 600.0, "a-cold": 300.0},
                                  precedence=("a-cold",))
        self.assertEqual(deck_boundary(before)[0], deck_boundary(after)[0])

    def test_the_app_s_backend_holds_the_same_nodes_the_same_way(self):
        import g4volmesh
        held = {"x-": 600.0, "y-": 300.0}
        wanted = g4volmesh.resolve_held(self.body.face_nodes, held, ("y-",))
        operator = g4fem.Solid(self.body.to_mesh()).operator(
            held=("x-", "y-"), precedence=("y-",))
        values = operator._values(np.zeros(operator.states), held)
        tags = sorted(self.body.nodes)
        got = {tags[place]: float(values[i])
               for i, place in enumerate(operator.places)
               if i >= operator.states}
        self.assertEqual(got, wanted)
        # And without the precedence it refuses, as the deck does.
        with self.assertRaises(g4fem.FemError):
            g4fem.Solid(self.body.to_mesh()).operator(
                held=("x-", "y-")).solve(1.0, held=held)

    def test_a_precedence_naming_a_face_nobody_holds_is_refused(self):
        import g4volmesh
        with self.assertRaises(g4volmesh.MeshError):
            self.body.heat_deck(conductivity=10.0, boundary={"x-": 600.0},
                                precedence=("y-",))
        with self.assertRaises(g4fem.FemError):
            g4fem.Solid(self.body.to_mesh()).operator(held=("x-",),
                                                      precedence=("y-",))

    def meshfem(self, **params):
        import g4engine
        settings = {"mesh_size": 0.02, "conductivity": 10.0}
        settings.update(params)
        adapter = g4engine.make_adapter("meshfem", "probe", settings)
        return adapter.check(adapter.options(), None)

    def test_check_refuses_stated_values_before_anything_is_meshed(self):
        ok, why = self.meshfem(boundary={"x-": 600.0, "y-": 300.0})
        self.assertFalse(ok)
        self.assertIn("x-", why)
        self.assertIn("y-", why)
        # Opposite faces never meet; a precedence settles faces that do.
        self.assertTrue(self.meshfem(boundary={"x-": 600.0, "x+": 300.0})[0])
        self.assertTrue(self.meshfem(boundary={"x-": 600.0, "y-": 300.0},
                                     edge_precedence=["x-"])[0])
        self.assertFalse(self.meshfem(boundary={"x-": 600.0},
                                      edge_precedence=["y-"])[0])

    def test_the_bridge_refuses_a_conflict_that_appears_at_run_time(self):
        """A held face at a quantity the model produces: checked each solve,
        on the mesh's own nodes, before either backend runs."""
        import tempfile
        from pathlib import Path
        import g4native
        request = {
            "wants": [{"quantity": "temperature", "region": "Block"}],
            "geometry": {"volumes": [{
                "name": "Block", "shape": "box", "unit": "m",
                "params": {"half_x": 0.05, "half_y": 0.05, "half_z": 0.05}}]},
            "inputs": {"coolant_temperature": {"Block": 300.0}},
            "regions": []}
        for backend in ("g4fem", "calculix"):
            options = {"mesh_size": 0.02, "conductivity": 10.0,
                       "backend": backend, "executable": "no-such-solver",
                       "boundary": {"x-": 600.0,
                                    "y-": {"input": "coolant_temperature"}}}
            with tempfile.TemporaryDirectory() as folder:
                with self.assertRaises(ValueError) as caught:
                    g4native.solve_meshfem(request, options, Path(folder))
            said = str(caught.exception)
            self.assertIn("x-", said, backend)
            self.assertIn("y-", said, backend)
            self.assertIn("edge_precedence", said, backend)


class ASteadyProblemWithNoAnswerSaysSo(unittest.TestCase):
    """F2: a steady solve with nothing fixing its level returned 1e16 K."""

    def cases(self):
        for label, solid in (("dense", g4fem.Solid(box(2, 2, 2, 1, 1, 1))),
                             ("sparse", g4fem.Solid(box(5, 5, 5, 1, 1, 1)))):
            operator = solid.operator(exchanging=("x-",))
            yield (f"{label}, a flux in and nothing held",
                   lambda op=operator: op.solve(1.0, flux={"x-": 10.0}))
            yield (f"{label}, a source and a film whose h is 0",
                   lambda op=operator: op.solve(
                       1.0, film={"x-": (0.0, 300.0)},
                       source=np.full(op.states, 1.0)))
        stack = g4fem.Stack("planar", [0.0, 1.0, 2.0, 3.0], 1.0)
        operator = stack.operator(exchanging=("right",), on="faces")
        yield ("a stack's potential with neither face held",
               lambda op=operator: op.solve(1.0, flux={"right": 1.0}))

    def test_each_is_refused_in_words(self):
        for label, call in self.cases():
            with self.subTest(label):
                with self.assertRaises(g4fem.FemError) as caught:
                    call()
                said = str(caught.exception)
                self.assertIn("nothing fixing its level", said)
                self.assertTrue("held" in said)

    def test_a_system_singular_only_to_rounding_is_refused_too(self):
        """A film of 1e-300 passes the structure check and fixes nothing."""
        solid = g4fem.Solid(box(3, 3, 3, 1, 1, 1))
        operator = solid.operator(exchanging=("x-",))
        source = solid.measures[np.array(operator.places[:operator.states])]
        with self.assertRaises(g4fem.FemError) as caught:
            operator.solve(1.0, film={"x-": (1e-300, 300.0)}, source=source)
        self.assertIn("misses its own equations", str(caught.exception))

    def test_a_film_that_does_exchange_is_enough(self):
        solid = g4fem.Solid(box(3, 3, 3, 1, 1, 1))
        operator = solid.operator(exchanging=("x-",))
        values = operator.solve(1.0, film={"x-": (10.0, 300.0)})
        self.assertTrue(np.allclose(values, 300.0, rtol=0, atol=1e-9))


class AMeshPointNoElementUses(unittest.TestCase):
    """F3: a spare point crashed the backend, or made every value NaN."""

    def spare(self, first):
        described = box(5, 5, 5, 1, 1, 1).to_dict()
        described.pop("identity", None)
        if not first:
            return Mesh.from_dict(dict(
                described, points=described["points"] + [[5.0, 5.0, 5.0]]))

        def shifted(ids):
            return [i + 1 for i in ids]
        return Mesh.from_dict(dict(
            described, points=[[5.0, 5.0, 5.0]] + described["points"],
            cells=[shifted(c) for c in described["cells"]],
            faces={k: shifted(v) for k, v in described["faces"].items()},
            face_cells={k: [shifted(f) for f in v]
                        for k, v in described["face_cells"].items()}))

    def test_the_mesh_refuses_it_by_name(self):
        from g4meshfield import MeshFieldError
        for first, number in ((False, 216), (True, 0)):
            with self.subTest(first=first):
                mesh = self.spare(first)
                with self.assertRaises(MeshFieldError) as caught:
                    mesh.usable("probe")
                self.assertIn(f"point {number} ", str(caught.exception))
                self.assertIn("belongs to no cell", str(caught.exception))
                with self.assertRaises(g4fem.FemError):
                    g4fem.Solid(mesh)

    @unittest.skipUnless(has_gmsh(), "gmsh is not installed here")
    def test_a_stray_point_of_a_model_is_left_out_and_the_part_solves(self):
        """A vertex no volume uses - as an imported part brings - and an
        embedded one the tetrahedra use."""
        import g4volmesh
        body = g4volmesh.Body.from_volume(
            {"name": "Block", "shape": "box", "unit": "m",
             "params": {"half_x": 0.05, "half_y": 0.05, "half_z": 0.05}})
        gmsh = g4volmesh._gmsh()
        gmsh.initialize()
        try:
            gmsh.option.setNumber("General.Terminal", 0)
            gmsh.model.add("stray")
            volume = body._build(gmsh)
            gmsh.model.occ.addPoint(0.2, 0.2, 0.2)
            inside = gmsh.model.occ.addPoint(0.01, 0.01, 0.01)
            gmsh.model.occ.synchronize()
            gmsh.model.mesh.embed(0, [inside], 3, volume)
            named = body._name_faces(gmsh)
            gmsh.option.setNumber("Mesh.MeshSizeMax", 0.03)
            gmsh.model.mesh.generate(3)
            everything = len(gmsh.model.mesh.getNodes()[0])
            body._read(gmsh, named, volume)
        finally:
            gmsh.finalize()
        self.assertEqual(len(body.nodes), everything - 1)
        self.assertEqual(sorted(body.nodes), list(range(1, len(body.nodes) + 1)))
        self.assertTrue(any(all(abs(c - 0.01) < 1e-12 for c in point)
                            for point in body.nodes.values()))
        operator = g4fem.Solid(body.to_mesh()).operator(held=("x-", "x+"))
        values = operator.solve(1.0, held={"x-": 300.0, "x+": 400.0})
        self.assertTrue(np.isfinite(values).all())
        self.assertAlmostEqual(float(values.min()), 300.0, places=9)
        self.assertAlmostEqual(float(values.max()), 400.0, places=9)
        # And the deck it writes numbers its nodes as the run it states.
        deck = body.heat_deck(conductivity=10.0,
                              boundary={"x-": 300.0, "x+": 400.0})
        self.assertIn(f"1, {len(body.nodes)}, 1", deck)


@unittest.skipUnless(has_gmsh(), "gmsh is not installed here")
class WhoCarriesTheHeatAtASharedEdge(unittest.TestCase):
    """F4: a node two held faces share went whole to the face named first."""

    @classmethod
    def setUpClass(cls):
        cls.mesh = gmsh_box(half=0.5, size=0.25).to_mesh()

    @staticmethod
    def flows(mesh, order):
        solid = g4fem.Solid(mesh)
        operator = solid.operator(held=order)
        places = np.array(operator.places[:operator.states])
        held = {name: 300.0 for name in order}
        values = operator.solve(1.0, held=held,
                                source=solid.measures[places] * 1000.0)
        return operator.face_flows(1.0, values[:operator.states], held=held)

    def test_the_order_the_faces_are_named_in_changes_nothing(self):
        first = self.flows(self.mesh, ("x-", "y-"))
        second = self.flows(self.mesh, ("y-", "x-"))
        for face in ("x-", "y-"):
            self.assertAlmostEqual(first[face], second[face], delta=1e-12
                                   * abs(first[face]))

    def test_a_mirror_image_reports_the_mirror_image(self):
        """Swap x and y: the x- face of one mesh is the y- face of the other.

        Exact whatever the mesh, because the split follows the geometry. The
        first-named rule failed it: whichever face came first took the edge in
        both meshes, so one mesh's x- was not the other's y-.
        """
        described = self.mesh.to_dict()
        described.pop("identity", None)
        swap = {"x-": "y-", "y-": "x-", "x+": "y+", "y+": "x+"}
        mirrored = Mesh.from_dict(dict(
            described,
            points=[[y, x, z] for x, y, z in described["points"]],
            # Two corners exchanged, so each tetrahedron keeps its handedness.
            cells=[[c[1], c[0], c[2], c[3]] for c in described["cells"]],
            faces={swap.get(k, k): v for k, v in described["faces"].items()},
            face_cells={swap.get(k, k): v
                        for k, v in described["face_cells"].items()},
            face_areas={swap.get(k, k): v
                        for k, v in (described.get("face_areas") or {}).items()}))
        here = self.flows(self.mesh, ("x-", "y-"))
        there = self.flows(mirrored, ("x-", "y-"))
        self.assertAlmostEqual(here["x-"], there["y-"], delta=1e-9
                               * abs(here["x-"]))
        self.assertAlmostEqual(here["y-"], there["x-"], delta=1e-9
                               * abs(here["y-"]))

    def test_the_faces_still_add_up_to_what_crossed(self):
        flows = self.flows(self.mesh, ("x-", "y-"))
        solid = g4fem.Solid(self.mesh)
        operator = solid.operator(held=("x-", "y-"))
        places = np.array(operator.places[:operator.states])
        made = float(np.sum(solid.measures[places])) * 1000.0
        self.assertAlmostEqual(-math.fsum(flows.values()), made,
                               delta=1e-9 * made)


class ACoefficientThatIsNotAConductivity(unittest.TestCase):
    """F5: a negative or non-finite coefficient was used as given."""

    def setUp(self):
        self.solid = g4fem.Solid(box(3, 3, 3, 1, 1, 1))
        self.operator = self.solid.operator(held=("x-",), exchanging=("x+",))
        places = np.array(self.operator.places[:self.operator.states])
        self.source = self.solid.measures[places] * 1000.0

    def solve(self, k):
        return self.operator.solve(k, held={"x-": 300.0},
                                   film={"x+": (10.0, 300.0)},
                                   source=self.source)

    def test_negative_and_not_a_number_are_refused_by_name(self):
        for k in (-1.0, float("nan"), float("inf")):
            with self.subTest(k=k):
                with self.assertRaises(g4fem.FemError) as caught:
                    self.solve(k)
                self.assertIn(repr(k), str(caught.exception))

    def test_one_bad_element_is_named(self):
        c = np.ones(self.operator.elements)
        c[7] = -2.0
        with self.assertRaises(g4fem.FemError) as caught:
            self.solve(c)
        self.assertIn("element 7", str(caught.exception))

    def test_zero_is_refused_by_a_steady_solve(self):
        with self.assertRaises(g4fem.FemError) as caught:
            self.solve(0.0)
        self.assertIn("zero", str(caught.exception))

    def test_zero_is_still_a_rate(self):
        """A species that does not diffuse takes a stated flux."""
        flow = self.operator.flows(0.0, np.full(self.operator.states, 400.0),
                                   held={"x-": 300.0})
        self.assertTrue(np.allclose(flow, 0.0))


@unittest.skipUnless(has_gmsh(), "gmsh is not installed here")
class ABalanceIsScaledByTheHeatThatFlows(unittest.TestCase):
    """Gate's ruling in stage 6b, milestone 3c: meshfem's `energy_balance` is
    scaled by the GROSS flow - max(what brings heat in, what takes it out) -
    by one function, `g4native.energy_balance`, for a body and for bodies
    solved as one. It had been scaled by the NET flow over the boundary, which
    is zero for a body with nothing released in it and two faces held: a lone
    tube with its bore and skin held published a balance of 1.0 - rounding
    over rounding - and three tubes in a plate -0.82, 0.91 and 0.26."""

    SLAB = {"name": "Slab", "shape": "box", "unit": "m",
            "params": {"half_x": 0.02, "half_y": 0.02, "half_z": 0.005}}

    def published(self, boundary, watts):
        import tempfile
        from pathlib import Path
        import g4native
        request = {
            "wants": [{"quantity": "energy_balance", "region": "Slab"},
                      {"quantity": "temperature", "region": "Slab"}],
            "geometry": {"volumes": [dict(self.SLAB)]},
            "inputs": {"heat_source": {"Slab": watts}},
            "regions": []}
        options = {"mesh_size": 0.004, "conductivity": 15.0, "backend": "g4fem",
                   "boundary": boundary}
        with tempfile.TemporaryDirectory() as folder:
            answer = g4native.solve_meshfem(request, options, Path(folder))
        return answer["values"]["energy_balance"]["Slab"]

    def flows(self, boundary, watts):
        """The worker's own steps, to set the old scale beside the new."""
        import g4native
        import g4volmesh
        body = g4volmesh.meshed_alone(dict(self.SLAB), [dict(self.SLAB)], [])
        body.mesh(size=0.004, min_quality=0.05)
        meshed = math.fsum(g4volmesh._tetra_volume(
            [body.nodes[n] for n in connectivity[:4]])
            for _i, connectivity in body.elements)
        _field, crossing, on_held, _who = g4native.fem_conduction(
            body, body.to_mesh(), boundary, None, watts / meshed, 15.0, "Slab")
        return crossing, on_held

    def test_a_body_heat_runs_through_publishes_its_balance_not_noise(self):
        import g4native
        boundary = {"z-": 300.0, "z+": 400.0}
        balance = self.published(boundary, 0.0)
        self.assertLess(abs(balance), 1e-9)
        # and what the net would have made of the same solve
        crossing, on_held = self.flows(boundary, 0.0)
        net = -math.fsum(crossing.values()) + on_held
        self.assertGreater(abs(crossing["z-"]), 100.0)       # it carries heat
        self.assertEqual(g4native.energy_balance(
            0.0, list(crossing.values()), on_held)[1],
            max(abs(v) for v in crossing.values()))
        self.assertLess(abs(net), 1e-9)                      # the old scale

    def test_a_source_and_outflows_only_keep_the_number_they_had(self):
        import g4native
        boundary = {"z-": 300.0}
        crossing, on_held = self.flows(boundary, 50.0)
        self.assertLess(crossing["z-"], 0.0)                 # all of it out
        taken_out = -math.fsum(crossing.values()) + on_held
        old_scale = max(abs(50.0), abs(taken_out))
        old = (50.0 - taken_out) / old_scale
        new, scale = g4native.energy_balance(50.0, list(crossing.values()),
                                             on_held)
        self.assertEqual(scale, old_scale)
        self.assertEqual(new, old)
        self.assertEqual(self.published(boundary, 50.0), new)

    def test_the_function_counts_each_flow_by_its_own_sign(self):
        import g4native
        # through a body: 546 W in at one face and out at the other
        self.assertEqual(g4native.energy_balance(0.0, [546.0, -546.0]),
                         (0.0, 546.0))
        # a source whose heat leaves by two faces and by its held nodes
        self.assertEqual(g4native.energy_balance(10.0, [-6.0, -3.0], 1.0),
                         (0.0, 10.0))
        # heat in at a face and a source, all out at another: scaled by both
        balance, scale = g4native.energy_balance(20.0, [30.0, -50.0])
        self.assertEqual((balance, scale), (0.0, 50.0))
        # what does not balance says by how much of what flows
        self.assertAlmostEqual(g4native.energy_balance(0.0, [100.0, -99.0])[0],
                               0.01, delta=1e-15)
        self.assertEqual(g4native.energy_balance(0.0, []), (0.0, 0.0))


if __name__ == "__main__":
    loaded = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    outcome = unittest.TextTestRunner(verbosity=1).run(loaded)
    if outcome.wasSuccessful():
        print("\nONE ASSEMBLY, ANY DIMENSION")
    sys.exit(0 if outcome.wasSuccessful() else 1)
