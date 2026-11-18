"""
Stage 8, M3-3 (Gate's answer to M3-3's piece line, 20 Oct 2026, 00:43): heat through a meshed body over time, with the
clock the app's. g4fem's operator takes ONE implicit (backward Euler) step when it is asked, with the capacity on its
diagonal; meshfem asks it once per macro step and hands the nodal temperatures back as the state the app carries
(`carry_state`), so nothing inside g4fem holds anything between calls.

What this holds, none of it running CalculiX:
- the step is exact for a uniform source in an insulated body: T0 + P t / (m c) at every node;
- a capacity or a step that is not positive is refused by name;
- a transient body with a capacity needs no held face; a steady body without one is refused as before;
- a transient asked without carry_state is refused by name: it would start over every call;
- a stated property - specific heat, conductivity - is one number or a table of (K, value) pairs, linear between them,
  refused outside them;
- the CalculiX deck writes a film face (it accepted `film=` and wrote nothing until M3-3); the steady film balance is
  pinned by g4fem's own solve, which has always done films;
- g4volmesh.extremes is folded into g4meshfield.extreme (C5 (e)).

    python tests/test_meshfem_transient.py
"""
import json
import math
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
os.chdir(ROOT)

import numpy as np  # noqa: E402

import g4engine  # noqa: E402
import g4fem  # noqa: E402
import g4native  # noqa: E402
import g4volmesh  # noqa: E402
from test_fem_backend import box  # noqa: E402

RHO_C = 17340.0 * 142.0          # J/m3/K, KRUSTY's fuel at 100 C (INL Table 1 x the design's density)
K = 11.3                         # W/m/K, INL Table 4 at 20 C
SLAB = {"name": "Slab", "shape": "box", "unit": "m", "params": {"half_x": 0.02, "half_y": 0.02, "half_z": 0.005}}
SLAB_VOLUME = 0.04 * 0.04 * 0.01


class OneStepIsTheClosedForm(unittest.TestCase):

    def test_a_uniform_source_in_an_insulated_body(self):
        solid = g4fem.Solid(box(3, 3, 3, 0.03, 0.03, 0.03))
        op = solid.operator()
        q, dt, t0 = 2.0e6, 5.0, 293.25                       # W/m3
        values = np.full(op.states, t0)
        for _ in range(4):
            values = op.step(K, RHO_C, values, dt, source=q * op.measures)[:op.states]
        expected = t0 + q * 4 * dt / RHO_C
        self.assertLess(float(np.max(np.abs(values - expected))) / expected, 1e-9)

    def test_a_capacity_or_a_step_that_is_not_positive_is_refused(self):
        op = g4fem.Solid(box(2, 2, 2, 0.02, 0.02, 0.02)).operator()
        values = np.full(op.states, 300.0)
        with self.assertRaisesRegex(g4fem.FemError, "capacity"):
            op.step(K, 0.0, values, 5.0)
        with self.assertRaisesRegex(g4fem.FemError, "step"):
            op.step(K, RHO_C, values, 0.0)


class TheCapacityLumpedOrConsistent(unittest.TestCase):
    """M3-3's pair (Gate, 01:14): the step's capacity lumped - the run of record's - or consistent, the linear
    tetrahedron's own V_e / 20 (1 + delta_ij), so lumped against consistent can be measured. The two hold the same
    total capacity, so a consistent row sums to the lumped diagonal; a uniform field is exact for both."""

    def op(self):
        return g4fem.Solid(box(3, 3, 3, 0.03, 0.03, 0.03)).operator()

    def test_each_consistent_row_sums_to_the_lumped_diagonal(self):
        op = self.op()
        lumped = op.capacity_matrix(RHO_C, mass="lumped").toarray()
        consistent = op.capacity_matrix(RHO_C, mass="consistent").toarray()
        self.assertTrue(np.allclose(np.diag(np.diag(lumped)), lumped, rtol=0.0, atol=0.0))
        self.assertLess(float(np.max(np.abs(consistent.sum(axis=1) - np.diag(lumped)))) / float(np.max(lumped)),
                        1e-12)
        self.assertGreater(float(np.max(np.abs(consistent - np.diag(np.diag(consistent))))), 0.0)

    def test_a_uniform_source_is_exact_for_the_consistent_mass_too(self):
        op = self.op()
        q, dt, t0 = 2.0e6, 5.0, 293.25
        values = np.full(op.states, t0)
        for _ in range(4):
            values = op.step(K, RHO_C, values, dt, source=q * op.measures, mass="consistent")[:op.states]
        expected = t0 + q * 4 * dt / RHO_C
        self.assertLess(float(np.max(np.abs(values - expected))) / expected, 1e-9)

    def test_a_stack_and_an_unknown_mass_are_refused_by_name(self):
        stack = g4fem.Stack("planar", [0.0, 0.005, 0.01], 1.0).operator()
        with self.assertRaisesRegex(g4fem.FemError, "consistent"):
            stack.step(K, RHO_C, np.full(stack.states, 300.0), 5.0, mass="consistent")
        with self.assertRaisesRegex(g4fem.FemError, "lumped or consistent"):
            self.op().step(K, RHO_C, np.full(self.op().states, 300.0), 5.0, mass="diagonal")


class AStatedPropertyIsANumberOrATable(unittest.TestCase):

    def test_a_number_and_a_table(self):
        self.assertEqual(g4native.stated_property(142.0, 500.0, "specific_heat"), 142.0)
        table = [[373.15, 142.0], [473.15, 147.0]]
        self.assertAlmostEqual(g4native.stated_property(table, 423.15, "specific_heat"), 144.5, places=12)

    def test_outside_the_table_is_refused_by_name(self):
        table = [[373.15, 142.0], [473.15, 147.0]]
        with self.assertRaisesRegex(ValueError, "specific_heat"):
            g4native.stated_property(table, 600.0, "specific_heat")


def transient_options(**extra):
    return dict({"mesh_size": 0.005, "conductivity": K, "backend": "g4fem", "transient": True,
                 "carry_state": True, "specific_heat": 142.0}, **extra)


def request(t0, t1, watts, state=None):
    mass = 17340.0 * SLAB_VOLUME
    # The request's density is g/cm3 (stage 8, M3-6's F8): 17.34, which the worker reads as 17,340 kg/m3.
    req = g4engine.Request([("temperature", "Slab")], [g4engine.RegionSnapshot("Slab", SLAB_VOLUME, mass, 17.34,
                                                                               293.25)],
                           geometry={"volumes": [dict(SLAB)]}).to_dict()
    req.update({"t0": t0, "t1": t1, "state": state, "inputs": {"heat_source": {"Slab": watts}}})
    return req


class AHeldFaceIsAskedOnlyOfASteadyBody(unittest.TestCase):

    def test_a_steady_body_without_a_held_face_is_refused_as_before(self):
        options = {"mesh_size": 0.005, "conductivity": K, "backend": "g4fem", "boundary": {}}
        adapter = g4engine.make_adapter("meshfem", "probe", options)
        ok, why = adapter.check(options, None)
        self.assertFalse(ok)
        self.assertIn("held at a temperature", why)

    def test_a_transient_body_with_a_capacity_is_admitted_without_one(self):
        options = transient_options()
        adapter = g4engine.make_adapter("meshfem", "probe", options)
        ok, why = adapter.check(options, None)
        self.assertTrue(ok, why)

    def test_a_transient_without_carry_state_is_refused(self):
        options = transient_options(carry_state=False)
        adapter = g4engine.make_adapter("meshfem", "probe", options)
        ok, why = adapter.check(options, None)
        self.assertFalse(ok)
        self.assertIn("carry_state", why)


class ATransientBodyIsAvailableWithNoHeldFace(unittest.TestCase):
    """M3-3/M3-4's tier row, its second launch (20 Oct 01:58): check() admitted a transient body with no held face, but
    available() refused it first - `boundary` stayed among the required keys, asked before check() runs. The narrowing
    is asked here through available(), the door a study's connection comes in by; a steady body still needs one."""

    def available(self, **options):
        folder = Path(tempfile.mkdtemp(prefix="meshfem_available_"))
        config = folder / "meshfem.json"
        config.write_text(json.dumps(options), encoding="utf-8")
        return g4engine.make_adapter("meshfem", "meshfem", {"config": str(config), "workdir": str(folder)}).available()

    def test_a_transient_body_with_a_capacity_and_no_boundary_is_available(self):
        ok, why = self.available(**transient_options())
        self.assertTrue(ok, why)

    def test_a_steady_body_with_no_boundary_is_still_refused_naming_it(self):
        ok, why = self.available(mesh_size=0.005, conductivity=K, backend="g4fem")
        self.assertFalse(ok)
        self.assertIn("boundary", why)


class TheStepCarriesItsTemperatures(unittest.TestCase):
    """Two macro steps through the bridge in process: the second starts where the first left off."""

    def test_two_steps_of_an_insulated_slab(self):
        watts, dt = 500.0, 5.0
        rise = watts * dt / (RHO_C * SLAB_VOLUME)
        with tempfile.TemporaryDirectory() as folder:
            first = g4native.solve_meshfem(request(0.0, dt, watts), transient_options(), Path(folder))
        nodes = first["state"]["regions"]["Slab"]
        self.assertLess(max(abs(v - (293.25 + rise)) for v in nodes) / (293.25 + rise), 1e-9)
        with tempfile.TemporaryDirectory() as folder:
            second = g4native.solve_meshfem(request(dt, 2 * dt, watts, first["state"]), transient_options(),
                                            Path(folder))
        nodes = second["state"]["regions"]["Slab"]
        self.assertLess(max(abs(v - (293.25 + 2 * rise)) for v in nodes) / (293.25 + 2 * rise), 1e-9)
        self.assertAlmostEqual(second["state"]["at"], 2 * dt, places=12)
        # The carried state passes the engine door: numbers only (M3-5's F4, Response.validate).
        self.assertEqual(g4engine.Response(state=second["state"]).validate(), [])


class AFilmIsWrittenAndBalanced(unittest.TestCase):

    def body(self):
        body = g4volmesh.meshed_alone(dict(SLAB), [dict(SLAB)], [])
        body.mesh(size=0.005, min_quality=0.05)
        return body

    def test_the_deck_writes_a_film_face(self):
        deck = self.body().heat_deck(conductivity=K, boundary={"z-": 300.0}, film={"z+": (5.0, 293.25)})
        self.assertIn("*FILM", deck.upper())

    def test_the_steady_film_balance_by_g4fem(self):
        # A pin: g4fem's steady solve has always done films. With one face under a film and every other insulated,
        # what the source puts in leaves through the film, so the film face's area-weighted mean temperature is
        # T_out + P / (h A) exactly.
        solid = g4fem.Solid(box(3, 3, 3, 0.03, 0.03, 0.03))
        op = solid.operator(exchanging=("z+",))
        h, outside, q = 50.0, 293.25, 1.0e5
        u = op.solve(K, film={"z+": (h, outside)}, source=q * op.measures)
        nodes, areas, _ = solid.face("z+")
        mean = float(np.sum(u[nodes] * areas[nodes]) / np.sum(areas[nodes]))
        power = q * 0.03 ** 3
        self.assertAlmostEqual(mean, outside + power / (h * 0.03 ** 2), places=9)


class AFilmIsStatedByItsLoss(unittest.TestCase):
    """M3-4 (Gate's answer, 01:07): the loss the paper gives - ~30 W at ~200 C - is what the connection carries, and
    the bridge states the film from it on the mesh's own faces, h = watts / (A (at - surroundings)), so the faceting
    cannot change the watts. A linearised radiative loss, exact at `at` by construction."""

    LOSS = {"watts": 30.0, "at": 473.15, "surroundings": 293.25, "faces": ["z+", "x-"]}

    def solid(self):
        return g4fem.Solid(box(3, 3, 3, 0.04, 0.04, 0.01))

    def area(self, solid, faces):
        total = 0.0
        for face in faces:
            nodes, areas, _ = solid.face(face)
            total += float(np.sum(areas[nodes]))
        return total

    def test_h_is_the_watts_over_the_mesh_faces_and_the_rise(self):
        solid = self.solid()
        films, _said = g4native.films_for({"loss": dict(self.LOSS)}, "Slab", solid)
        h = 30.0 / (self.area(solid, ["z+", "x-"]) * (473.15 - 293.25))
        self.assertEqual(sorted(films), ["x-", "z+"])
        for face in films:
            self.assertAlmostEqual(films[face][0], h, places=12)
            self.assertEqual(films[face][1], 293.25)

    def test_a_body_uniformly_at_its_temperature_loses_exactly_the_watts(self):
        solid = self.solid()
        films, _said = g4native.films_for({"loss": dict(self.LOSS)}, "Slab", solid)
        op = solid.operator(exchanging=tuple(films))
        flows = op.face_flows(K, np.full(op.states, 473.15), film=films)
        self.assertLess(abs(sum(flows.values()) + 30.0), 1e-9)

    def test_no_watts_is_an_insulated_body(self):
        solid = self.solid()
        films, said = g4native.films_for({"loss": dict(self.LOSS, watts=0.0)}, "Slab", solid)
        self.assertTrue(all(h == 0.0 for h, _out in films.values()))
        self.assertTrue(any("insulated" in s for s in said), said)
        op = solid.operator(exchanging=tuple(films))
        q, dt = 2.0e6, 5.0
        after = op.step(K, RHO_C, np.full(op.states, 293.25), dt, film=films, source=q * op.measures)[:op.states]
        expected = 293.25 + q * dt / RHO_C
        self.assertLess(float(np.max(np.abs(after - expected))) / expected, 1e-9)

    def test_the_transient_balance_note_names_the_films(self):
        """Review 37's AK6(7): the transient step's balance note said '... W out through the held faces by g4fem's
        reactions' in every call; no face is held there - what leaves is the stated films'."""
        options = transient_options(loss=dict(self.LOSS, faces=["z+"]))
        with tempfile.TemporaryDirectory() as folder:
            answer = g4native.solve_meshfem(request(0.0, 5.0, 500.0), options, Path(folder))
        said = [line for line in answer["log"] if "W put in" in line]
        self.assertEqual(len(said), 1, answer["log"])
        self.assertNotIn("held faces", said[0])
        self.assertIn("film", said[0])

    def test_a_face_listed_twice_is_refused(self):
        """Review 37's AK5(2): a loss face listed twice counted its area twice and halved h."""
        with self.assertRaisesRegex(ValueError, "z\\+.*twice"):
            g4native.films_for({"loss": dict(self.LOSS, faces=["z+", "z+"])}, "Slab", self.solid())

    def test_each_refusal_by_name(self):
        solid = self.solid()
        for bad, words in ((dict(self.LOSS, at=293.25), "above"), (dict(self.LOSS, watts=-1.0), "watts"),
                           (dict(self.LOSS, faces=["nowhere"]), "nowhere")):
            with self.assertRaisesRegex(ValueError, words):
                g4native.films_for({"loss": bad}, "Slab", solid)
        with self.assertRaisesRegex(ValueError, "z\\+"):
            g4native.films_for({"loss": dict(self.LOSS), "film": {"z+": [5.0, 293.25]}}, "Slab", solid)

    def test_one_bodys_loss_on_two_bodies_is_refused_naming_both(self):
        """Review 37's AK3: watts are a body's, not shared - one body's loss (a map with `watts`) on a connection
        whose `where` names two bodies gave each the whole watts (57.65 W lost for 30 W). Refused in the worker and
        in check(), naming both; a loss stated by body, or one body's loss on one body, stands."""
        solid = self.solid()
        with self.assertRaises(ValueError) as refused:
            g4native.films_for({"loss": dict(self.LOSS), "where": ["A", "B"]}, "A", solid)
        for word in ("A, B", "by body"):
            self.assertIn(word, str(refused.exception))
        options = transient_options(where=["A", "B"], loss=dict(self.LOSS))
        ok, why = g4engine.make_adapter("meshfem", "two bodies", options).check(options, None)
        self.assertFalse(ok)
        for word in ("A, B", "by body"):
            self.assertIn(word, why)
        films, _said = g4native.films_for({"loss": {"A": dict(self.LOSS), "B": dict(self.LOSS)},
                                            "where": ["A", "B"]}, "A", solid)
        self.assertEqual(sorted(films), ["x-", "z+"])
        films, _said = g4native.films_for({"loss": dict(self.LOSS), "where": ["A"]}, "A", solid)
        self.assertEqual(sorted(films), ["x-", "z+"])


def ledger_request(watts, t0=0.0, t1=5.0):
    """The slab's step with its ledger asked: what it stored and what left it."""
    mass = 17340.0 * SLAB_VOLUME
    req = g4engine.Request([("temperature", "Slab"), ("energy_stored", "Slab"), ("energy_lost", "Slab")],
                           [g4engine.RegionSnapshot("Slab", SLAB_VOLUME, mass, 17.34, 293.25)],
                           geometry={"volumes": [dict(SLAB)]}).to_dict()
    req.update({"t0": t0, "t1": t1, "state": None, "inputs": {"heat_source": {"Slab": watts}}})
    return req


class ADrawTakesItsWattsOut(unittest.TestCase):
    """Stage 9, M3, piece 2 (plan P4-3; GATE_M3_PIECE1_COMMIT_WORD's step 6): a stated DRAW, {face: watts}, takes its
    watts out through that face whatever the face's temperature - g4fem's stated flux, -watts / A on this mesh's own
    face area, as a loss's area is taken. W in = W out at steady; the step's ledger closes with the draw in it; a draw
    on a face the mesh has not is refused; a draw and a film on one face are both applied, and said."""

    def solid(self):
        return g4fem.Solid(box(3, 3, 3, 0.04, 0.04, 0.01))

    def area(self, solid, face):
        nodes, areas, _ = solid.face(face)
        return float(np.sum(areas[nodes]))

    def test_the_flux_is_minus_the_watts_over_this_meshs_face(self):
        solid = self.solid()
        fluxes, said = g4native.draws_for({"draw": {"z+": 120.0, "x-": 0.0}}, "Slab", solid)
        self.assertEqual(sorted(fluxes), ["x-", "z+"])
        self.assertAlmostEqual(fluxes["z+"], -120.0 / self.area(solid, "z+"), places=9)
        self.assertEqual(fluxes["x-"], 0.0)
        self.assertEqual(len(said), 2)
        self.assertTrue(all("whatever the face's temperature" in s for s in said), said)
        self.assertEqual(g4native.draws_for({}, "Slab", solid), ({}, []))
        by_body, _said = g4native.draws_for({"draw": {"Slab": {"z+": 120.0}, "Other": {"z-": 5.0}}}, "Slab", solid)
        self.assertEqual(sorted(by_body), ["z+"])

    def test_each_refusal_by_name(self):
        solid = self.solid()
        for draw, words in (({"z+": -1.0}, "zero or more"), ({"nowhere": 10.0}, "nowhere")):
            with self.assertRaisesRegex(ValueError, words):
                g4native.draws_for({"draw": draw}, "Slab", solid)

    def test_at_steady_the_watts_in_leave_by_the_draw_and_the_film(self):
        # One face under a draw and a film both, every other insulated: at steady what the source puts in leaves
        # there; the draw takes its watts exactly, the film the rest, so the film face's area-weighted mean is
        # T_out + (P - D) / (h A).
        solid = g4fem.Solid(box(3, 3, 3, 0.03, 0.03, 0.03))
        op = solid.operator(exchanging=("z+",))
        h, outside, q, drawn = 50.0, 293.25, 1.0e5, 1.0
        power = q * 0.03 ** 3
        nodes, areas, _ = solid.face("z+")
        area = float(np.sum(areas[nodes]))
        flux = {"z+": -drawn / area}
        u = op.solve(K, film={"z+": (h, outside)}, flux=flux, source=q * op.measures)
        mean = float(np.sum(u[nodes] * areas[nodes]) / area)
        self.assertAlmostEqual(mean, outside + (power - drawn) / (h * 0.03 ** 2), places=9)
        flows = op.face_flows(K, u, film={"z+": (h, outside)}, flux=flux)
        self.assertLess(abs(flows["z+"] + power), 1e-9 * power)

    def test_the_steps_ledger_closes_with_the_draw_in_it(self):
        watts, drawn = 500.0, 200.0
        options = transient_options(draw={"z+": drawn})
        with tempfile.TemporaryDirectory() as folder:
            answer = g4native.solve_meshfem(ledger_request(watts), options, Path(folder))
        stored, lost = answer["values"]["energy_stored"]["Slab"], answer["values"]["energy_lost"]["Slab"]
        print(f"\n     a draw of {drawn} W on z+ under {watts} W: lost {lost!r} W, stored {stored!r} W")
        self.assertLess(abs(lost - drawn), 1e-9 * drawn)
        self.assertLess(abs(stored + lost - watts), 1e-9 * watts)
        self.assertTrue(any("a draw of 200 W out through z+" in line for line in answer["log"]), answer["log"])

    def test_a_draw_and_a_film_on_one_face_are_both_applied_and_said(self):
        watts, drawn, h, outside = 500.0, 100.0, 10.0, 193.25
        options = transient_options(draw={"z+": drawn}, film={"z+": [h, outside]})
        with tempfile.TemporaryDirectory() as folder:
            answer = g4native.solve_meshfem(ledger_request(watts), options, Path(folder))
        stored, lost = answer["values"]["energy_stored"]["Slab"], answer["values"]["energy_lost"]["Slab"]
        film_only = transient_options(film={"z+": [h, outside]})
        with tempfile.TemporaryDirectory() as folder:
            alone = g4native.solve_meshfem(ledger_request(watts), film_only, Path(folder))
        self.assertGreater(lost, drawn)
        self.assertLess(abs(stored + lost - watts), 1e-9 * watts)
        self.assertAlmostEqual(lost - drawn, alone["values"]["energy_lost"]["Slab"], delta=0.01 * drawn)
        self.assertTrue(any("a draw of 100 W out through z+" in line for line in answer["log"]), answer["log"])

    def test_a_draw_on_a_face_the_mesh_has_not_is_refused(self):
        options = transient_options(draw={"nowhere": 10.0})
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError, "nowhere"):
                g4native.solve_meshfem(ledger_request(500.0), options, Path(folder))

    def test_a_draw_beside_calculixs_transient_cross_check_is_refused(self):
        options = transient_options(draw={"z+": 10.0}, backend="calculix", specific_heat=142.0)
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError, "transient cross-check takes none"):
                g4native.solve_meshfem(request(0.0, 5.0, 500.0), options, Path(folder))

    def test_a_draw_on_the_steady_path_is_refused(self):
        options = transient_options(draw={"z+": 10.0}, transient=False, boundary={"z-": 300.0})
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError, "a draw is stated"):
                g4native.solve_meshfem(request(0.0, 5.0, 500.0), options, Path(folder))


class ALossPerFaceGroup(unittest.TestCase):
    """Stage 9, M3, piece 3 (ruling C-1 (ii); GATE_M3_PIECE2_COMMIT_WORD's step 6): a connection's loss may be a LIST
    of one body's losses, each {watts, at, surroundings, faces} over its own faces and each exact at its own "at" on
    this mesh's area of ITS faces. A face in two losses, or under a film and a loss, is refused; one loss as a map is
    untouched (a list of that one loss reads the same)."""

    HOT = {"watts": 30.0, "at": 473.15, "surroundings": 293.25, "faces": ["z+", "x-"]}
    WARM = {"watts": 10.0, "at": 400.0, "surroundings": 300.0, "faces": ["z-"]}

    def solid(self):
        return g4fem.Solid(box(3, 3, 3, 0.04, 0.04, 0.01))

    def area(self, solid, faces):
        total = 0.0
        for face in faces:
            nodes, areas, _ = solid.face(face)
            total += float(np.sum(areas[nodes]))
        return total

    def test_each_loss_has_its_own_h_on_its_own_faces(self):
        solid = self.solid()
        films, said = g4native.films_for({"loss": [dict(self.HOT), dict(self.WARM)]}, "Slab", solid)
        self.assertEqual(sorted(films), ["x-", "z+", "z-"])
        for loss in (self.HOT, self.WARM):
            h = loss["watts"] / (self.area(solid, loss["faces"]) * (loss["at"] - loss["surroundings"]))
            for face in loss["faces"]:
                self.assertAlmostEqual(films[face][0], h, places=12)
                self.assertEqual(films[face][1], loss["surroundings"])
        self.assertEqual(len(said), 2)

    def test_each_loss_is_exact_at_its_own_at_and_the_sum_is_theirs(self):
        solid = self.solid()
        films, _said = g4native.films_for({"loss": [dict(self.HOT), dict(self.WARM)]}, "Slab", solid)
        op = solid.operator(exchanging=tuple(films))
        for loss in (self.HOT, self.WARM):
            flows = op.face_flows(K, np.full(op.states, loss["at"]), film=films)
            self.assertLess(abs(sum(flows[face] for face in loss["faces"]) + loss["watts"]), 1e-9, loss["faces"])
        kelvin = 450.0
        flows = op.face_flows(K, np.full(op.states, kelvin), film=films)
        expected = sum(loss["watts"] * (kelvin - loss["surroundings"]) / (loss["at"] - loss["surroundings"])
                       for loss in (self.HOT, self.WARM))
        self.assertLess(abs(sum(flows.values()) + expected), 1e-9)

    def test_one_loss_as_a_list_reads_as_the_map_does(self):
        solid = self.solid()
        self.assertEqual(g4native.films_for({"loss": [dict(self.HOT)]}, "Slab", solid),
                         g4native.films_for({"loss": dict(self.HOT)}, "Slab", solid))
        self.assertEqual(g4native.films_for({"loss": []}, "Slab", solid), ({}, []))

    def test_each_refusal_by_name(self):
        solid = self.solid()
        for loss, words in (([dict(self.HOT), dict(self.WARM, faces=["z-", "x-"])], "x-.*two of the stated losses"),
                            ([dict(self.HOT), dict(self.WARM, watts=-1.0)], "zero or more"),
                            ([dict(self.HOT), "z-"], "each loss of a list"),
                            ([dict(self.HOT, faces=["z+", "z+"])], "twice")):
            with self.assertRaisesRegex(ValueError, words):
                g4native.films_for({"loss": loss}, "Slab", solid)
        with self.assertRaisesRegex(ValueError, "z\\+ is under a stated film and a stated loss"):
            g4native.films_for({"loss": [dict(self.WARM), dict(self.HOT)], "film": {"z+": [5.0, 293.25]}}, "Slab",
                               solid)

    def test_a_list_on_two_bodies_is_refused_and_a_list_by_body_stands(self):
        solid = self.solid()
        losses = [dict(self.HOT), dict(self.WARM)]
        with self.assertRaises(ValueError) as refused:
            g4native.films_for({"loss": losses, "where": ["A", "B"]}, "A", solid)
        for word in ("A, B", "by body"):
            self.assertIn(word, str(refused.exception))
        options = transient_options(where=["A", "B"], loss=losses)
        ok, why = g4engine.make_adapter("meshfem", "two bodies", options).check(options, None)
        self.assertFalse(ok)
        self.assertIn("A, B", why)
        films, _said = g4native.films_for({"loss": {"A": losses, "B": dict(self.HOT)}, "where": ["A", "B"]}, "A",
                                          solid)
        self.assertEqual(sorted(films), ["x-", "z+", "z-"])
        self.assertEqual(g4native._loss_bodies({"A": losses, "B": dict(self.HOT)}), ["A", "B"])
        self.assertEqual(g4native._loss_bodies(losses), [])

    def test_a_step_under_two_losses_balances(self):
        options = transient_options(loss=[dict(self.HOT, faces=["z+"]), dict(self.WARM)])
        with tempfile.TemporaryDirectory() as folder:
            answer = g4native.solve_meshfem(ledger_request(500.0), options, Path(folder))
        stored, lost = answer["values"]["energy_stored"]["Slab"], answer["values"]["energy_lost"]["Slab"]
        self.assertLess(abs(stored + lost - 500.0), 1e-9 * 500.0)
        self.assertEqual(sum("a film stated by its loss" in line for line in answer["log"]), 2, answer["log"])


class AnInterfaceFaceUnderADrawOrALossIsSaidSo(unittest.TestCase):
    """Piece 2's W-1, with piece 3: the note on a face shared with a body not solved reads a draw's faces and every
    loss's faces, so no drawn or lost face is said insulated. The interface here is named as the slab's own z+ face,
    so the note's three branches are reached."""

    def solve(self, **stated):
        lid = {"name": "Lid", "shape": "box", "unit": "m", "mother": "World",
               "params": {"half_x": 0.02, "half_y": 0.02, "half_z": 0.005}, "pos": {"x": 0.0, "y": 0.0, "z": 0.01},
               "pos_unit": "m"}
        shared = {"name": "z+", "between": ["Slab", "Lid"],
                  "faces": [{"type": "Plane", "area": 0.0016, "centre": [0.0, 0.0, 0.005],
                             "box": [-0.0200001, -0.0200001, 0.0049999, 0.0200001, 0.0200001, 0.0050001]}]}
        asked = ledger_request(500.0)
        asked["geometry"] = {"volumes": [dict(SLAB), lid], "interfaces": [shared]}
        with tempfile.TemporaryDirectory() as folder:
            answer = g4native.solve_meshfem(asked, transient_options(**stated), Path(folder))
        return [line for line in answer["log"] if "the face it shares with Lid" in line]

    def test_drawn_lost_and_bare(self):
        drawn = self.solve(draw={"z+": 50.0})
        self.assertTrue(drawn and all("carries its stated draw" in line for line in drawn), drawn)
        lost = self.solve(loss=[dict(ALossPerFaceGroup.WARM), dict(ALossPerFaceGroup.HOT, faces=["z+"])])
        self.assertTrue(lost and all("exchanges through its stated film or loss" in line for line in lost), lost)
        bare = self.solve()
        self.assertTrue(bare and all("is insulated in this solve" in line for line in bare), bare)


class ADrawOnAHeldFace(unittest.TestCase):
    """Piece 2's W-3: a draw on a held face meets g4fem's own refusal, in its words."""

    def test_is_refused_by_g4fem_held_or_exchanging(self):
        options = transient_options(draw={"z-": 10.0}, boundary={"z-": 300.0})
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError, "a face is held or exchanging, not both"):
                g4native.solve_meshfem(ledger_request(500.0), options, Path(folder))


def stepped(options, steps, watts=500.0, first_state=None):
    """Consecutive slab steps of 5 s with the ledger asked, each carrying the last one's state: [(t0, answer), ...]."""
    out, state = [], first_state
    for t0 in steps:
        asked = ledger_request(watts, t0, t0 + 5.0)
        asked["state"] = state
        with tempfile.TemporaryDirectory() as folder:
            answer = g4native.solve_meshfem(asked, options, Path(folder))
        out.append((t0, answer))
        state = answer["state"]
    return out


class ATimedChange(unittest.TestCase):
    """Stage 9, M3, piece 4 (ruling Q7 / E-1; GATE_M3_PIECE3_COMMIT_WORD's step 6): ONE change keyed to model time,
    "after": {"t", "draw", "loss"}. From the call whose t0 >= t its stated keys take the place of the connection's own
    (a key it does not state keeps the connection's; "draw": {} is no draw); a STEP at a call's start; a change inside
    a step refused; the set not in force checked at every call; which set was in force said and carried."""

    def test_the_sink_steps_at_the_call_whose_t0_reaches_t_and_not_before(self):
        options = transient_options(draw={"z+": 200.0}, after={"t": 10.0, "draw": {"x-": 50.0}})
        run = stepped(options, (0.0, 5.0, 10.0, 15.0))
        lost = [answer["values"]["energy_lost"]["Slab"] for _t0, answer in run]
        force = [answer["provenance"]["sink_in_force"] for _t0, answer in run]
        print(f"\n     a draw of 200 W on z+ to t = 10 s, then 50 W on x-: lost {lost} W")
        for value, drawn in zip(lost, (200.0, 200.0, 50.0, 50.0)):
            self.assertLess(abs(value - drawn), 1e-9 * drawn)
        self.assertEqual([f.split(" ")[0] for f in force], ["before", "before", "after", "after"])
        self.assertTrue(all("t = 10 s" in f for f in force), force)
        logs = [answer["log"] for _t0, answer in run]
        self.assertTrue(any("a change keyed to model time is stated" in line for line in logs[0]), logs[0])
        self.assertFalse(any("a change keyed to model time is stated" in line for line in logs[1]), logs[1])
        self.assertEqual([sum("starts at this call" in line for line in log) for log in logs], [0, 0, 1, 0])

    def test_a_key_the_change_does_not_state_keeps_the_connections_own_and_an_empty_draw_is_none(self):
        kept = transient_options(draw={"z+": 200.0}, after={"t": 5.0, "loss": dict(ALossPerFaceGroup.WARM)})
        lost = [a["values"]["energy_lost"]["Slab"] for _t0, a in stepped(kept, (0.0, 5.0))]
        self.assertLess(abs(lost[0] - 200.0), 1e-9 * 200.0)
        self.assertGreater(lost[1], 200.0)                     # the draw kept, the loss added
        gone = transient_options(draw={"z+": 200.0}, after={"t": 5.0, "draw": {}})
        lost = [a["values"]["energy_lost"]["Slab"] for _t0, a in stepped(gone, (0.0, 5.0))]
        self.assertLess(abs(lost[0] - 200.0), 1e-9 * 200.0)
        self.assertEqual(lost[1], 0.0)

    def test_a_change_at_t_0_is_in_force_from_the_first_call(self):
        options = transient_options(draw={"z+": 200.0}, after={"t": 0.0, "draw": {"x-": 50.0}})
        (_t0, answer), = stepped(options, (0.0,))
        self.assertLess(abs(answer["values"]["energy_lost"]["Slab"] - 50.0), 1e-9 * 50.0)
        self.assertTrue(answer["provenance"]["sink_in_force"].startswith("after"))
        self.assertTrue(any("starts at this call" in line for line in answer["log"]), answer["log"])

    def test_a_change_inside_a_step_is_refused(self):
        options = transient_options(draw={"z+": 200.0}, after={"t": 7.5, "draw": {}})
        run = stepped(options, (0.0,))
        with self.assertRaisesRegex(ValueError, "falls inside this call's step from 5 to 10 s"):
            stepped(options, (5.0,), first_state=run[0][1]["state"])

    def test_t0_and_t_are_compared_with_a_relative_slack(self):
        options = {"after": {"t": 7200.0, "draw": {}}, "draw": {"z+": 1.0}}
        for t0, t1, which in ((7200.0 - 1e-7, 7205.0 - 1e-7, "after"), (7195.0, 7200.0, "before"),
                              (7195.0, 7200.0 + 1e-7, "before"), (7200.0, 7205.0, "after")):
            _o, _s, force, _other = g4native.sink_in_force(options, {"t0": t0, "t1": t1, "state": {}}, True)
            self.assertEqual(force, (which, 7200.0), (t0, t1))
        with self.assertRaisesRegex(ValueError, "falls inside"):
            g4native.sink_in_force(options, {"t0": 7195.0, "t1": 7205.0, "state": {}}, True)

    def test_a_mis_stated_after_set_stops_the_first_call(self):
        for after, words in (({"t": 100.0, "draw": {"nowhere": 5.0}}, "nowhere"),
                             ({"t": 100.0, "loss": [dict(ALossPerFaceGroup.HOT), dict(ALossPerFaceGroup.HOT)]},
                              "two of the stated losses"),
                             ({"t": 100.0, "film": {}}, "nothing but draw and loss"),
                             ({"draw": {}}, "it states t")):
            with self.assertRaisesRegex(ValueError, words):
                stepped(transient_options(after=after), (0.0,))
        options = transient_options(after={"t": 100.0, "film": {}})
        ok, why = g4engine.make_adapter("meshfem", "after", options).check(options, None)
        self.assertFalse(ok)
        self.assertIn("nothing but draw and loss", why)
        steady = transient_options(after={"t": 1.0, "draw": {}}, transient=False, boundary={"z-": 300.0})
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError, "a transient connection's"):
                g4native.solve_meshfem(request(0.0, 5.0, 500.0), steady, Path(folder))

    def test_a_resume_across_the_change_as_the_worker_sees_it(self):
        # A resumed run hands the worker the whole clock's t0 and the carried state (g4system l.4047, l.4159): the
        # call from 10 s on, after two steps carried, is the after-set's whichever process makes it.
        options = transient_options(draw={"z+": 200.0}, after={"t": 10.0, "draw": {"x-": 50.0}})
        first = stepped(options, (0.0, 5.0))
        resumed = stepped(options, (10.0,), first_state=first[-1][1]["state"])
        self.assertLess(abs(resumed[0][1]["values"]["energy_lost"]["Slab"] - 50.0), 1e-9 * 50.0)
        self.assertTrue(resumed[0][1]["provenance"]["sink_in_force"].startswith("after"))


class TheExtremesAreFolded(unittest.TestCase):

    def test_g4volmesh_keeps_no_extremes_of_its_own(self):
        self.assertFalse(hasattr(g4volmesh, "extremes"))


if __name__ == "__main__":
    print("A MESHED BODY HEATS OVER TIME ON THE APP'S CLOCK")
    unittest.main(verbosity=1)
