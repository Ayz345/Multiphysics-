"""
Stage 8, M3-5 (Gate's rulings of 20 Oct 09:05 and its answer to the amended shape): following in the run path - the
fuel's mesh cut where its siblings cut it, one mesh for the heat and its expansion, and the followed dimensions handed
to point kinetics as numbers on the one clock.

- A body another names in its `cuts` is meshed CUT - its volume the exact cut's (g4regions), its slot walls named
  `cut:<cutter>` - or refused by name where the cut cannot be made. Never meshed whole without a word: until M3-5 the
  mesher read no `cuts` at all (the latent finding).
- g4follow on the cut tube: exact for a uniform dilatation; the cut walls are not read (the cutters stay fixed).
- The worker's followed dimensions are numbers in g4follow.FOLLOWED_UNIT, and pass the real Response.validate; a zero
  displacement gives the start's dimensions.
- A transient connection asks the expansion only with follow, expand_every and expansion_reference stated, or is
  refused by name; its carried temperatures are stamped with the mesh's fingerprint and refused on another mesh.
- On the one clock, PointKinetics with route (C)'s block by params and followed dimensions handed through the real
  engine-block door: rho is the external at the start, and moves by S x change when the dimensions change.

    python tests/test_follow_in_the_run.py
"""
import hashlib
import math
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
os.chdir(ROOT)

import g4domain  # noqa: E402
import g4engine  # noqa: E402
import g4fem  # noqa: E402
import g4follow  # noqa: E402
import g4gen  # noqa: E402
import g4native  # noqa: E402
import g4regions  # noqa: E402
import g4volmesh  # noqa: E402
from test_meshfem_transient import request, transient_options  # noqa: E402

CM = 0.01
TUBE = {"name": "Tube", "shape": "tube", "unit": "cm", "mother": "World", "material": "G4_WATER",
        "params": {"rmin": 2.0, "rmax": 5.5, "half_z": 2.0}, "pos": {"x": 0.0, "y": 0.0, "z": 0.0}, "pos_unit": "cm"}


def cutter(name, x, r=0.635, half_z=4.0):
    return {"name": name, "shape": "tube", "unit": "cm", "mother": "World", "material": "G4_WATER",
            "params": {"rmin": 0.0, "rmax": r, "half_z": half_z}, "pos": {"x": x, "y": 0.0, "z": 0.0},
            "pos_unit": "cm", "cuts": ["Tube"]}


VOLUMES = [TUBE, cutter("Pipe0", 5.169258), cutter("Pipe1", -5.169258)]
SIZE = 0.004                                    # m


def exact_volume(volumes):
    cfg = g4gen.default_config()
    cfg["volumes"] = [dict(v) for v in volumes]
    return g4regions.SystemSpec.from_config(cfg).regions["Tube"].volume_m3()


def cut_mesh(volumes=VOLUMES, size=SIZE):
    body = g4volmesh.meshed_alone(dict(volumes[0]), volumes, [])
    body.mesh(size)
    return body.to_mesh()


def polygon_deficit(radius, size):
    """The fraction of a circle's area an inscribed polygon misses, its edges at most `size` long: each chord of length
    at most h subtends at most theta = 2 asin(h / 2R), and since (theta - sin theta) / theta grows with theta, chords
    all at theta lose the most - the regular n-gon, n = 2 pi / theta: 1 - sin(theta) / theta (~ 2 pi^2 / (3 n^2)).
    The mesher's characteristic length is taken as the longest edge on the circle, said."""
    theta = 2 * math.asin(min(1.0, size / (2 * radius)))
    return 1 - math.sin(theta) / theta


def faceting_bound(size):
    """The cut tube's linear mesh against its exact volume: each of its circles faceted, along the tube's length -
    the outer loses its deficit, the bore and each slot's circle are cut short by theirs (the mesh then too large);
    each slot counted as its whole circle, more than the lens it cuts, so the sum bounds the difference (Gate's
    condition 7). With h = 0.4 cm: n ~ 86 for the outer, 31 for the bore, 9.97 for each slot."""
    length = 2 * TUBE["params"]["half_z"] * CM
    circles = [TUBE["params"]["rmax"] * CM, TUBE["params"]["rmin"] * CM] + [0.635 * CM] * 2
    return math.fsum(polygon_deficit(r, size) * math.pi * r * r * length for r in circles)


class ASiblingsCutIsMeshed(unittest.TestCase):

    def test_the_mesh_is_the_exact_cut_and_its_walls_are_named(self):
        mesh = cut_mesh()
        exact = exact_volume(VOLUMES)
        solid = g4fem.Solid(mesh)
        self.assertLessEqual(abs(solid.volume - exact), faceting_bound(SIZE),
                             f"mesh {solid.volume:.9e} m3 against the exact cut {exact:.9e} m3")
        whole = math.pi * (0.055 ** 2 - 0.02 ** 2) * 0.04
        self.assertGreater(whole - solid.volume, 0.5 * (whole - exact), "the slots are not cut")
        for name in ("outer", "inner", "z-", "z+", "cut:Pipe0", "cut:Pipe1"):
            self.assertIn(name, mesh.faces, name)
        # The rule, by geometry and never by gmsh tag (condition 7): `outer` at rmax about the body's axis; a cutter's
        # wall at its radius about its own axis. A node on an edge two faces share sits on both, so each is judged on
        # its own circle to 1e-9 of the radius.
        points = mesh.points
        for name, centre, radius in (("outer", (0.0, 0.0), 0.055), ("inner", (0.0, 0.0), 0.02),
                                     ("cut:Pipe0", (0.05169258, 0.0), 0.00635),
                                     ("cut:Pipe1", (-0.05169258, 0.0), 0.00635)):
            worst = max(abs(math.hypot(points[i][0] - centre[0], points[i][1] - centre[1]) - radius)
                        for i in mesh.faces[name])
            self.assertLessEqual(worst, 1e-9 * radius, name)

    def test_a_cut_the_mesher_cannot_make_is_refused_by_name(self):
        square = {"name": "Key", "shape": "box", "unit": "cm", "mother": "World", "material": "G4_WATER",
                  "params": {"half_x": 0.3, "half_y": 0.3, "half_z": 4.0}, "pos": {"x": 5.5, "y": 0.0, "z": 0.0},
                  "pos_unit": "cm", "cuts": ["Tube"]}
        # the CUT refusal, naming the cutter - not the touching rule's overlap, which names it too (Gate, 09:18)
        with self.assertRaisesRegex(Exception, r"Key[\s\S]*cut|cut[\s\S]*Key"):
            cut_mesh([TUBE, square])

    def test_an_overlap_with_an_interface_stated_and_no_cuts_is_refused_naming_it(self):
        """The hole Gate's re-read found (g4volmesh 1279-1281): a stated interface dropped the pair before its kind
        was looked at, so an overlapping sibling with an interface stated was meshed into the body's whole solid. An
        interface is a face; it never silences a volume."""
        lump = {"name": "Lump", "shape": "box", "unit": "cm", "mother": "World", "material": "G4_WATER",
                "params": {"half_x": 0.5, "half_y": 0.5, "half_z": 1.0}, "pos": {"x": 5.3, "y": 0.0, "z": 0.0},
                "pos_unit": "cm"}
        interfaces = [{"name": "shared", "between": ["Tube", "Lump"], "faces": []}]
        with self.assertRaisesRegex(Exception, "overlap"):
            body = g4volmesh.meshed_alone(dict(TUBE), [TUBE, lump], interfaces)
            body.mesh(SIZE)


def inside(name, mother, r, half_z, z=0.0):
    return {"name": name, "shape": "tube", "unit": "cm", "mother": mother, "material": "G4_WATER",
            "params": {"rmin": 0.0, "rmax": r, "half_z": half_z}, "pos": {"x": 0.0, "y": 0.0, "z": z},
            "pos_unit": "cm"}


class AChildOfACutterIsTheCuttersSpace(unittest.TestCase):
    """Stage 8, M3-6 (Gate's finding of 17:45; ruling (i) of 17:44): KRUSTY's PoolN and VapourN sit inside HeatPipeN,
    which cuts the fuel. The touching rule places the UNCUT body, so a cutter's child overlapped it and was refused -
    though its space is the cutter's, which the cut removes. What is inside a cutter is related as the cutter is."""

    def test_a_cutters_child_and_grandchild_leave_the_mesh_as_it_was(self):
        pool = inside("Pool0", "Pipe0", 0.546, 3.0)
        wick = inside("Wick0", "Pool0", 0.3, 2.0)
        with_them = cut_mesh(VOLUMES + [pool, wick])
        self.assertEqual(with_them.fingerprint(), cut_mesh().fingerprint())

    def test_an_overlap_in_no_cutter_is_still_refused(self):
        lump = inside("Lump", "World", 0.5, 1.0)
        lump["pos"] = {"x": 5.3, "y": 0.0, "z": 0.0}
        with self.assertRaisesRegex(Exception, "Lump[\\s\\S]*overlap"):
            cut_mesh(VOLUMES + [lump])

    def test_a_child_reaching_outside_its_cutter_is_refused_where_the_model_is_built(self):
        wide = inside("Pool0", "Pipe0", 0.7, 3.0)               # wider than its pipe's 0.635 cm
        cfg = g4gen.default_config()
        cfg["volumes"] = [dict(v) for v in VOLUMES + [wide]]
        refused = g4regions.SystemSpec.from_config(cfg).nesting_refusals()
        self.assertTrue(any("Pool0" in str(r) for r in refused), refused)


class FollowOnTheCutTube(unittest.TestCase):

    def test_a_uniform_dilatation_is_followed_exactly_and_the_walls_are_not_read(self):
        mesh = cut_mesh()
        eps = 1e-3
        values = [c for p in mesh.points for c in (eps * p[0], eps * p[1], eps * p[2])]
        field = SimpleNamespace(mesh=mesh, values=values, components=3, location="point")
        moved, record = g4follow.follow(dict(TUBE), field)
        for key in ("rmax", "rmin", "half_z"):
            self.assertAlmostEqual(moved["params"][key], TUBE["params"][key] * (1 + eps),
                                   delta=1e-9 * TUBE["params"][key], msg=key)
        self.assertFalse(any("cut:" in str(line) for line in record), record)


class TheWorkerHandsNumbers(unittest.TestCase):

    def zero_field(self):
        mesh = cut_mesh()
        return SimpleNamespace(mesh=mesh, values=[0.0] * (3 * len(mesh.points)), components=3, location="point")

    def test_a_zero_displacement_hands_the_start_dimensions(self):
        """A zero field is exact arithmetic: each dimension is its start plus a sum over the face's nodes of zeros,
        so at most n_nodes x eps x the dimension can enter by rounding in the fit's normal equations (eps 2.22e-16;
        Gate's condition 4) - and with exact zeros nothing does."""
        field = self.zero_field()
        coefficients, said = g4native.followed_coefficients(dict(TUBE), field)
        dims = coefficients["followed_dimensions"]["Tube"]
        n = len(field.mesh.points)
        for key in ("rmax", "rmin", "half_z"):
            bound = n * 2.220446049250313e-16 * TUBE["params"][key]
            self.assertLessEqual(abs(dims[key] - TUBE["params"][key]), bound, msg=key)
        self.assertTrue(any(g4follow.FOLLOWED_UNIT in line for line in said), said)

    def test_the_answer_passes_the_real_door(self):
        coefficients, _said = g4native.followed_coefficients(dict(TUBE), self.zero_field())
        self.assertEqual(g4engine.Response(coefficients=coefficients).validate(), [])


EXPANDING = {"follow": ["Slab"], "expand_every": 4, "expansion_reference": 293.25, "expansion": 1.5e-5,
             "youngs_modulus": 8.5e10, "poisson_ratio": 0.35, "executable": "ccx"}


def asking_expansion(t0, t1, state=None):
    req = request(t0, t1, 500.0, state)
    req["wants"] = list(req["wants"]) + [{"quantity": "displacement_vector", "region": "Slab"}]
    return req


class TheExpansionInATransientIsStated(unittest.TestCase):

    def test_everything_stated_is_admitted(self):
        asked = g4native.transient_expansion(transient_options(**EXPANDING))
        self.assertEqual((asked["every"], asked["reference"], asked["follow"]), (4, 293.25, ["Slab"]))

    def test_each_missing_is_refused_by_name(self):
        for missing in ("follow", "expand_every", "expansion_reference", "expansion", "youngs_modulus",
                        "poisson_ratio", "executable"):
            given = dict(EXPANDING)
            given.pop(missing)
            with self.assertRaisesRegex(Exception, missing):
                g4native.transient_expansion(transient_options(**given))

    def test_none_asked_is_none(self):
        self.assertIsNone(g4native.transient_expansion(transient_options()))

    def test_pin_a_transient_asking_the_expansion_unstated_is_refused_as_today(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(Exception, "conduction only"):     # 3121-3127 refuses first, as today
                g4native.solve_meshfem(asking_expansion(0.0, 5.0), transient_options(), Path(folder))

    def test_pin_a_steady_g4fem_asking_the_expansion_is_refused_as_today(self):
        steady = {"mesh_size": 0.005, "conductivity": 11.3, "backend": "g4fem",
                  "boundary": {"Slab": {"z-": 293.25}}}
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(Exception, "calculix|CalculiX"):
                g4native.solve_meshfem(asking_expansion(0.0, 5.0), steady, Path(folder))


class TheCarriedTemperaturesKnowTheirMesh(unittest.TestCase):

    def first(self):
        with tempfile.TemporaryDirectory() as folder:
            return g4native.solve_meshfem(request(0.0, 5.0, 500.0), transient_options(), Path(folder))

    def test_the_state_is_stamped_with_the_meshs_fingerprint_as_numbers(self):
        """F4 (the follow_cut_fuel row's first launch, 09:46): the engine door admits a carried state of numbers only,
        so the 24-hex fingerprint is carried as three 32-bit integers."""
        stamp = (self.first()["state"].get("fingerprints") or {}).get("Slab")
        self.assertIsInstance(stamp, list, stamp)
        self.assertEqual(len(stamp), 3, stamp)
        self.assertTrue(all(isinstance(v, int) and 0 <= v < 2 ** 32 for v in stamp), stamp)

    def test_a_real_transient_state_passes_the_engine_door(self):
        answer = self.first()
        self.assertEqual(g4engine.Response(state=answer["state"]).validate(), [])

    def test_a_state_from_another_mesh_is_refused_by_name(self):
        state = self.first()["state"]
        state["fingerprints"] = {"Slab": [0, 0, 0]}
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(Exception, "fingerprint"):
                g4native.solve_meshfem(request(5.0, 10.0, 500.0, state), transient_options(), Path(folder))


class HandedDimensions(g4engine.AnalyticAdapter):
    """Stands in for the expansion worker: hands followed_dimensions, numbers only, as a call's coefficients."""

    def __init__(self, dims_by_call):
        super().__init__("follow", produces=[], needs=[])
        self.dims_by_call, self.calls = dims_by_call, 0

    def evaluate(self, request, ctx=None):
        dims = self.dims_by_call[min(self.calls, len(self.dims_by_call) - 1)]
        self.calls += 1
        if dims is None:                                  # a following step that hands nothing at all
            return g4engine.Response(values={}, coefficients={}, log=["nothing handed"])
        return g4engine.Response(values={}, coefficients={"followed_dimensions": {"Fuel": dict(dims)}},
                                 log=["dimensions handed"])


class OnTheOneClock(unittest.TestCase):
    """A tiny study: point kinetics with route (C)'s block by params, the dimensions through the real block door."""

    FEEDBACK = "examples/engines/krusty/reactivity_feedback.json"

    def run_study(self, dims_by_call, t_end=4.0, resume=None):
        import json
        import g4molecule
        import g4system
        sha = hashlib.sha256((ROOT / self.FEEDBACK).read_bytes()).hexdigest()
        block = json.loads((ROOT / self.FEEDBACK).read_text(encoding="utf-8"))
        cfg = g4gen.default_config()
        cfg["volumes"] = [{"name": "Fuel", "shape": "tube", "params": {"rmin": 2.0, "rmax": 5.5, "half_z": 12.5},
                           "unit": "cm", "material": "G4_WATER", "mother": "World",
                           "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm", "color": "0.2 0.5 1 0.5",
                           "sensitive": True}]
        spec = g4regions.SystemSpec.from_config(cfg)
        spec.regions["Fuel"].mixture = g4molecule.material("UO2, 4.95% enriched").mixture()
        spec.regions["Fuel"].temperature = block["start"]["temperature"]
        spec.regions["Fuel"].fixed_temperature = True        # the Doppler term stays zero: only the dims move rho
        model = g4system.System("follow")
        model.solver.update({"integrator": "ros2", "t_end": t_end, "dt": 1.0})
        kinetics = g4domain.PointKinetics(where=["Fuel"], params={
            "rated_power": 0.0, "reactivity_external": 0.0,
            "reactivity_feedback": {"path": self.FEEDBACK, "sha256": sha}})
        coupled = g4domain.CoupledModel("model", spec, [g4domain.HeatLumped(), kinetics])
        coupled.use_temperature_curves = False
        model.add(coupled)
        coupled.configure()
        engine = g4engine.EngineBlock("follow", HandedDimensions(dims_by_call), "per_step", regions=["Fuel"], wants=[])
        engine.coefficient_sink = coupled
        engine.snapshot_at = lambda t, u: [g4engine.RegionSnapshot.from_region(r) for r in coupled.regions]
        engine.geometry_at = lambda t: spec.config
        model.add(engine)
        return (model.run() if resume is None else model.run(resume=resume)), block

    def test_at_the_start_the_reactivity_is_the_external(self):
        start = {"rmax": 5.5, "rmin": 2.0, "half_z": 12.5}
        result, _block = self.run_study([start])
        rho = result.series("model.reactivity@Fuel")
        self.assertEqual(rho[0], 0.0)

    def test_a_dimension_handed_moves_the_reactivity_by_its_sensitivity(self):
        """The block's term is S x (rmax - rmax0) in doubles, the other three exact zeros, the external 0.0, then x 1e5
        to pcm: the test's own S x ((5.5 + 0.05) - 5.5) x 1e5 is the same operations in the same order, so the two
        agree to the last place - two ulps allowed for an fsum of one term and three zeros, derived (condition 8)."""
        start = {"rmax": 5.5, "rmin": 2.0, "half_z": 12.5}
        grown = dict(start, rmax=5.5 + 0.05)
        result, block = self.run_study([start, grown])
        rho = result.series("model.reactivity@Fuel")
        expected = block["sensitivities"]["rmax"][0] * (grown["rmax"] - start["rmax"]) * 1e5
        self.assertLessEqual(abs((rho[-1] - rho[0]) - expected), 2 * 2.220446049250313e-16 * abs(expected),
                             msg=f"{rho}")


class AResumedRunReadsItsFeedback(unittest.TestCase):
    """Gate's F2 (09:31): a run resumed from its restart record rebuilds point kinetics and never calls
    rebalance_start (first = index == 0 and resume is None, g4system 4103) - the flag must still be set after the
    resumed sitting's first exchange, or the whole resumed run has no feedback, silently. And the precursors are NOT
    rebalanced on a resume: M3-1's once per study holds."""

    START = {"rmax": 5.5, "rmin": 2.0, "half_z": 12.5}

    def two_sittings(self):
        import json
        grown = dict(self.START, rmax=5.5 + 0.05)
        first, block = OnTheOneClock().run_study([grown], t_end=2.0)
        record = json.loads(json.dumps(first.restart))
        second, _block = OnTheOneClock().run_study([grown], t_end=4.0, resume=record)
        return first, second, block, grown

    def test_the_resumed_run_carries_its_feedback(self):
        _first, second, block, grown = self.two_sittings()
        expected = block["sensitivities"]["rmax"][0] * (grown["rmax"] - self.START["rmax"]) * 1e5
        rho = second.series("model.reactivity@Fuel")
        self.assertTrue(rho, rho)
        for value in rho:
            self.assertLessEqual(abs(value - expected), 2 * 2.220446049250313e-16 * abs(expected), msg=f"{rho}")

    def test_the_resumed_run_does_not_rebalance_the_precursors(self):
        first, second, _block, _grown = self.two_sittings()
        self.assertEqual(second.series("model:Fuel:C1")[0], first.series("model:Fuel:C1")[-1])


class TheCadenceExpandsFirst(unittest.TestCase):
    """Gate's F3 (09:31): with expand_every k > 1 the first step must expand, or the first exchange hands no dims and
    every run is refused at its first step - expands on step 1 and every k-th after: (steps - 1) % k == 0."""

    def test_every_two(self):
        self.assertEqual([g4native.expands_at(n, 2) for n in (1, 2, 3, 4, 5)], [True, False, True, False, True])

    def test_every_one(self):
        self.assertEqual([g4native.expands_at(n, 1) for n in (1, 2, 3)], [True, True, True])


class BeforeTheFirstExchange(unittest.TestCase):
    """Gate's ruling of 09:18 (3): the kinetics publish runs inside the first exchange, before any engine answers
    (g4system 3218), and rebalance_start runs after it (3016). Before rebalance_start the block is the start's own -
    every change zero, the Doppler part too - exactly; after it, no followed_dimensions ever handed is refused."""

    def kinetics_and_model(self, temperature):
        from test_reactivity_feedback import Model, stated

        class Started(Model):
            def find(self, what, region):
                return None

        kinetics = g4domain.PointKinetics(where=["Fuel"], params={"reactivity_external": 0.0015,
                                                                  "reactivity_feedback": stated()})
        return kinetics, Started({}, temperature)

    def test_before_rebalance_the_whole_block_is_zero(self):
        kinetics, model = self.kinetics_and_model(500.0)
        self.assertEqual(kinetics.reactivity(model, [0.0], model.regions[0], 0.0), 0.0015)

    def test_after_rebalance_nothing_handed_is_refused(self):
        kinetics, model = self.kinetics_and_model(294.0)
        kinetics.rebalance_start(model, [0.0])
        with self.assertRaisesRegex(Exception, "followed_dimensions"):
            kinetics.reactivity(model, [0.0], model.regions[0], 0.0)

    def test_on_the_clock_nothing_handed_is_refused(self):
        with self.assertRaisesRegex(Exception, "followed_dimensions"):
            OnTheOneClock().run_study([None])


if __name__ == "__main__":
    print("A BODY'S DIMENSIONS FOLLOW IN THE RUN: CUT WHERE IT IS CUT, ONE MESH, NUMBERS ON THE ONE CLOCK")
    unittest.main(verbosity=1)
