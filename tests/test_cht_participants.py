"""
Two OpenFOAM participants coupled by preCICE, the pieces that need no solver
(stage 7b, M2). The real run is tests/check_cht_published.py's.

1. **A mesh of hexahedra is read as cells** - each cell's eight corners in
   VTK's order from OpenFOAM's faces, owners and neighbours, its volume from
   its corners; a cell that is no hexahedron is refused by name.
2. **What preCICE and the solvers wrote is read as written** - the iterations
   and convergence logs, an export, a function object's file (the last row of
   each time, because a window is repeated), the window size.
3. **The history, window by window** - each window's iterations, convergence
   and residuals, the heat each side computed and their balance, the
   interface's values every so many windows and at the last.
4. **The two run together, and a failure is named** - one participant that
   fails stops the other and is named, with its log's tail.
5. **The connection says what it needs, and the study what it may** - each
   participant its folder and commands; outputs body by body; a fluid's cells
   fill its body and a plate's face is a face; per_step is refused by name.

    python tests/test_cht_participants.py
"""
import json
import math
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import g4engine  # noqa: E402
import g4native  # noqa: E402

TEMP = tempfile.mkdtemp(prefix="cht_participants_")
HEADER = 'FoamFile\n{\n    version 2.0;\n    format ascii;\n    class %s;\n    object %s;\n}\n'


def write_poly(case, cells, patch_faces=None):
    """A polyMesh of unit boxes side by side along x, as blockMesh writes one:
    internal faces first (owner below neighbour), then each patch's faces.
    `cells` = number of boxes; `patch_faces` = {name: (cell, side)}."""
    points = [(float(i), float(j), float(k)) for k in (0, 1) for j in (0, 1)
              for i in range(cells + 1)]
    at = {p: n for n, p in enumerate(points)}

    def p(i, j, k):
        return at[(float(i), float(j), float(k))]

    def outward(c, side):
        """The face of box c on `side`, turning about the normal out of it."""
        x0, x1 = c, c + 1
        return {"-x": [p(x0, 0, 0), p(x0, 0, 1), p(x0, 1, 1), p(x0, 1, 0)],
                "+x": [p(x1, 0, 0), p(x1, 1, 0), p(x1, 1, 1), p(x1, 0, 1)],
                "-y": [p(x0, 0, 0), p(x1, 0, 0), p(x1, 0, 1), p(x0, 0, 1)],
                "+y": [p(x0, 1, 0), p(x0, 1, 1), p(x1, 1, 1), p(x1, 1, 0)],
                "-z": [p(x0, 0, 0), p(x0, 1, 0), p(x1, 1, 0), p(x1, 0, 0)],
                "+z": [p(x0, 0, 1), p(x1, 0, 1), p(x1, 1, 1), p(x0, 1, 1)]}[side]
    faces, owner, neighbour = [], [], []
    for c in range(cells - 1):
        faces.append(outward(c, "+x"))
        owner.append(c)
        neighbour.append(c + 1)
    patches = {}
    named = dict(patch_faces or {})
    sides = [(c, s) for c in range(cells) for s in ("-x", "+x", "-y", "+y", "-z", "+z")
             if not (s == "+x" and c < cells - 1) and not (s == "-x" and c > 0)]
    for name, wanted in list(named.items()) + [("walls", None)]:
        start = len(faces)
        for c, s in sides:
            if (wanted is None and (c, s) not in named.values()) or (c, s) == wanted:
                faces.append(outward(c, s))
                owner.append(c)
        patches[name] = (start, len(faces) - start)
    poly = Path(case) / "constant" / "polyMesh"
    poly.mkdir(parents=True, exist_ok=True)
    (poly / "points").write_text(HEADER % ("vectorField", "points") + f"{len(points)}\n(\n"
                                 + "\n".join("(%g %g %g)" % q for q in points) + "\n)\n")
    (poly / "faces").write_text(HEADER % ("faceList", "faces") + f"{len(faces)}\n(\n"
                                + "\n".join("4(%d %d %d %d)" % tuple(f) for f in faces) + "\n)\n")
    (poly / "owner").write_text(HEADER % ("labelList", "owner") + f"{len(owner)}\n(\n"
                                + "\n".join(map(str, owner)) + "\n)\n")
    (poly / "neighbour").write_text(HEADER % ("labelList", "neighbour") + f"{len(neighbour)}\n(\n"
                                    + "\n".join(map(str, neighbour)) + "\n)\n")
    (poly / "boundary").write_text(HEADER % ("polyBoundaryMesh", "boundary") + f"{len(patches)}\n(\n"
                                   + "\n".join(f"    {n}\n    {{\n        type wall;\n        nFaces {s};\n"
                                               f"        startFace {a};\n    }}"
                                               for n, (a, s) in patches.items()) + "\n)\n")


def case(name):
    folder = Path(TEMP) / name
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    return folder


# 1 ---------------------------------------------------------------------------
class AMeshOfHexahedraIsReadAsCells(unittest.TestCase):
    def test_three_boxes(self):
        folder = case("boxes")
        write_poly(folder, 3)
        foam = g4native.read_foam_mesh(folder)
        hexes = g4native.foam_hexahedra(foam, g4native.read_foam_neighbour(folder))
        self.assertEqual(len(hexes), 3)
        for corners in hexes:
            self.assertEqual(len(set(corners)), 8)
            self.assertAlmostEqual(g4native._hexahedron_volume(foam["points"], corners), 1.0,
                                   places=12)
        import g4meshfield
        mesh = g4meshfield.Mesh("Channel", "body", foam["points"], "hexahedron", hexes,
                                measures=[1.0, 1.0, 1.0])
        self.assertEqual(mesh.problems(), [])

    def test_a_cell_that_is_no_hexahedron_is_refused(self):
        folder = case("prism")
        write_poly(folder, 2)
        foam = g4native.read_foam_mesh(folder)
        neighbour = g4native.read_foam_neighbour(folder)
        foam["faces"][-1] = foam["faces"][-1][:3]          # a triangle, as a prism has
        with self.assertRaises(ValueError) as caught:
            g4native.foam_hexahedra(foam, neighbour)
        self.assertIn("only a mesh of hexahedra (six faces of four corners) is read as cells",
                      str(caught.exception))

    def test_a_fixed_gradient_face_is_its_cell_plus_the_gradient_over_the_reach(self):
        # OpenFOAM v2506 writes a fixedGradient patch's gradient and no value;
        # the face holds its cell's value + gradient x (n . (Cf - C)), with the
        # centres OpenFOAM computes (writeCellCentres). Two unit boxes: the
        # top face of the first, 0.5 m above its centre.
        folder = case("gradient")
        write_poly(folder, 2, {"top": (0, "+y")})
        foam = g4native.read_foam_mesh(folder)
        (folder / "1").mkdir()
        (folder / "1" / "T").write_text(
            HEADER % ("volScalarField", "T") + "internalField nonuniform List<scalar> 2(300 302);\n"
            "boundaryField\n{\n    top\n    {\n        type fixedGradient;\n"
            "        gradient nonuniform List<scalar> 1(4);\n    }\n}\n")
        with self.assertRaises(ValueError) as caught:
            g4native.read_foam_patch(folder, "1", "T", "top", foam)
        self.assertIn("read only with the cell centres OpenFOAM computes", str(caught.exception))
        (folder / "1" / "C").write_text(
            HEADER % ("volVectorField", "C") + "internalField nonuniform List<vector> "
            "2((0.5 0.5 0.5) (1.5 0.5 0.5));\nboundaryField\n{\n}\n")
        self.assertEqual(g4native.read_foam_patch(folder, "1", "T", "top", foam), [302.0])

    def test_cell_values_are_its_internal_field(self):
        folder = case("values")
        (folder / "1").mkdir()
        (folder / "1" / "T").write_text(
            HEADER % ("volScalarField", "T") + "internalField nonuniform List<scalar> 2(300.5 301.25);\n"
            "boundaryField\n{\n}\n")
        self.assertEqual(g4native.read_foam_cells(folder, "1", "T", 2), [300.5, 301.25])
        with self.assertRaises(ValueError):
            g4native.read_foam_cells(folder, "1", "T", 3)


# 2 ---------------------------------------------------------------------------
ITERATIONS = """  TimeWindow  TotalIterations  Iterations  Convergence
     1       4       4       1
     2       5       1       0
"""
CONVERGENCE = """  TimeWindow  Iteration  ResRel(Fluid-Mesh:Temperature)
     1       1   1.00000000e+00
     1       2   2.36081356e-03
     1       4   8.24999350e-06
     2       1   2.01805322e-03
"""


def export(points, **data):
    lines = ["# vtk DataFile Version 2.0", "", "ASCII", "", "DATASET UNSTRUCTURED_GRID", "",
             f"POINTS {len(points)} double ", ""]
    lines += ["%.17e  %.17e  %.17e" % q for q in points]
    lines += ["", "CELLS 0 0", "", "CELL_TYPES 0", "", f"POINT_DATA {len(points)}", "",
              "SCALARS Rank unsigned_int", "LOOKUP_TABLE default"] + ["0"] * len(points)
    for name, values in data.items():
        lines += ["", f"SCALARS {name.replace('_', '-')} double", "LOOKUP_TABLE default"]
        lines += ["%.17e" % v for v in values]
    return "\n".join(lines) + "\n"


SURFACE = """# Region type : patch interface
# Faces       : 2
# Area        : 2.000000e+00
# Scale factor: 1.000000e+00
# Time        \tareaIntegrate(wallHeatFlux)
0.01          \t1.000000e+02
0.01          \t1.900000e+02
0.02          \t1.800000e+02
"""


class WhatTheyWroteIsReadAsWritten(unittest.TestCase):
    def test_the_logs(self):
        folder = case("logs")
        (folder / "it.log").write_text(ITERATIONS)
        (folder / "conv.log").write_text(CONVERGENCE)
        rows = g4native.read_precice_iterations(folder / "it.log")
        self.assertEqual([(r["TimeWindow"], r["Iterations"], r["Convergence"]) for r in rows],
                         [(1, 4, 1), (2, 1, 0)])
        conv = g4native.read_precice_convergence(folder / "conv.log")
        self.assertEqual(len(conv[1]), 3)
        self.assertEqual(list(conv[2][0].values()), [2.01805322e-03])
        (folder / "bad.log").write_text("  TimeWindow  Iterations\n 1 4\n")
        with self.assertRaises(ValueError) as caught:
            g4native.read_precice_iterations(folder / "bad.log")
        self.assertIn("has no column Convergence", str(caught.exception))

    def test_an_export(self):
        folder = case("export")
        (folder / "S.dt7.vtk").write_text(export([(0.25, 0, 0), (0.75, 0, 0)],
                                                 Temperature=[304.0, 305.5],
                                                 Heat_Flux=[3000.0, 2000.0]))
        points, data = g4native.read_vtk_export(folder / "S.dt7.vtk")
        self.assertEqual(points, [(0.25, 0.0, 0.0), (0.75, 0.0, 0.0)])
        self.assertEqual(data["Heat-Flux"], [3000.0, 2000.0])
        self.assertEqual(data["Temperature"], [304.0, 305.5])
        self.assertEqual(g4native._export_series(folder, "S"), {7: folder / "S.dt7.vtk"})

    def test_a_function_objects_file_keeps_each_times_last_row(self):
        folder = case("surface")
        (folder / "s.dat").write_text(SURFACE)
        self.assertEqual(g4native._function_rows(folder / "s.dat", "areaIntegrate(wallHeatFlux)"),
                         {0.01: 190.0, 0.02: 180.0})
        with self.assertRaises(ValueError) as caught:
            g4native._function_rows(folder / "s.dat", "areaAverage(T)")
        self.assertIn("has no column areaAverage(T)", str(caught.exception))

    def test_the_window_size(self):
        folder = case("config")
        (folder / "p.xml").write_text('<x><time-window-size value="0.01" /></x>')
        self.assertEqual(g4native.precice_window(folder / "p.xml"), 0.01)
        (folder / "q.xml").write_text('<time-window-size value="0.01" /><time-window-size value="1" />')
        with self.assertRaises(ValueError):
            g4native.precice_window(folder / "q.xml")


# 3 ---------------------------------------------------------------------------
def coupled_run(name, windows=2):
    """A run folder as two participants leave it, two windows of 0.01 s."""
    run = case(name)
    (run / "precice-config.xml").write_text('<time-window-size value="0.01" />')
    fluid, solid = run / "fluid-openfoam", run / "solid-openfoam"
    write_poly(solid, 2, {"interface": (0, "+y")})
    # the solid's interface: one face, centre (0.5, 1, 0.5), area 1
    (solid / "0.02").mkdir()
    (fluid / "postProcessing" / "heatIntegral" / "0").mkdir(parents=True)
    (fluid / "postProcessing" / "heatIntegral" / "0" / "surfaceFieldValue.dat").write_text(SURFACE)
    (fluid / "precice-Fluid-iterations.log").write_text(ITERATIONS)
    (solid / "precice-Solid-convergence.log").write_text(CONVERGENCE)
    exports = solid / "precice-exports"
    exports.mkdir()
    for window, flux in ((1, 190.0), (2, 200.0)):
        (exports / f"Solid-Mesh-Solid.dt{window}.vtk").write_text(
            export([(0.5, 1.0, 0.0)], Temperature=[305.0], Heat_Flux=[flux]))
        (exports / f"Fluid-Mesh-Solid.dt{window}.vtk").write_text(
            export([(0.25, 1.0, 0.0), (0.75, 1.0, 0.0)], Temperature=[304.9, 305.1]))
    options = {"participants": {"Fluid": "fluid-openfoam", "Solid": "solid-openfoam"},
               "precice_config": "precice-config.xml", "end_time": 0.02,
               "interface": {"exports": "solid-openfoam/precice-exports", "sample_every": 100,
                             "solid": {"participant": "Solid", "export": "Solid-Mesh-Solid",
                                       "patch": "interface", "heat_flux": "Heat-Flux",
                                       "temperature": "Temperature"},
                             "fluid": {"participant": "Fluid", "export": "Fluid-Mesh-Solid",
                                       "temperature": "Temperature",
                                       "heat_file": "postProcessing/heatIntegral/0/surfaceFieldValue.dat",
                                       "heat_column": "areaIntegrate(wallHeatFlux)"}}}
    return run, options


class TheHistoryWindowByWindow(unittest.TestCase):
    def test_each_window(self):
        run, options = coupled_run("history")
        history = g4native.coupling_history(options, run, {}, [])
        self.assertEqual([(h["window"], h["iterations"], h["converged"]) for h in history],
                         [(1, 4, True), (2, 1, False)])
        self.assertEqual([h["t"] for h in history], [0.01, 0.02])
        self.assertEqual(history[0]["residuals"], [[1.0], [2.36081356e-03], [8.24999350e-06]])
        # window 1: 190 W/m2 on 1 m2 out of the solid; 190 W into the fluid (the
        # last of the two rows at 0.01 s, the window's converged attempt)
        self.assertEqual((history[0]["heat_out_of_solid"], history[0]["heat_into_fluid"]),
                         (190.0, 190.0))
        self.assertEqual(history[0]["balance"], 0.0)
        self.assertAlmostEqual(history[1]["balance"], (200.0 - 180.0) / 200.0, places=15)
        self.assertNotIn("interface", history[0])
        self.assertEqual(history[1]["interface"]["solid"],
                         {"temperature": [305.0], "heat_flux": [200.0]})
        self.assertEqual(history[1]["interface"]["fluid"], {"temperature": [304.9, 305.1]})
        self.assertEqual(g4engine._windows_from(json.loads(json.dumps(history))), history)

    def test_a_row_is_read_as_written_never_converted(self):
        # M2's review 1, Z2: "false" had read as converged, 1.7 as window 1,
        # "3" as three iterations.
        base = {"window": 1, "t": 0.01, "iterations": 2, "converged": True,
                "residuals": [[1e-3]], "balance": 0.0,
                "interface": {"solid": {"temperature": [300.0]}}}
        self.assertEqual(len(g4engine._windows_from([base])), 1)
        cases = [({"converged": "false"}, "converged is 'false', not true or false"),
                 ({"converged": 0}, "converged is 0, not true or false"),
                 ({"window": 1.7}, "window is 1.7, not a whole number"),
                 ({"window": True}, "window is True, not a whole number"),
                 ({"iterations": "3"}, "iterations is '3', not a whole number"),
                 ({"t": "0.01"}, "windows[0].t holds '0.01', which is not a number"),
                 ({"balance": True}, "windows[0].balance holds True, which is not a number"),
                 ({"residuals": [["1e-3"]]}, "residuals holds '1e-3', which is not a number"),
                 ({"residuals": [1e-3]}, "residuals is not a list of lists"),
                 ({"interface": {"solid": {"temperature": ["300"]}}},
                  "interface holds '300', which is not a number"),
                 ({"interface": {"solid": [300.0]}}, "interface is not sides of named lists"),
                 # M2's review 2: AB1, an integer too large for a float raised a
                 # bare OverflowError; AB2, residuals written falsy read as none
                 ({"t": 10 ** 400}, "windows[0].t holds an integer of 401 digits, too large"),
                 ({"balance": -10 ** 400}, "balance holds an integer of 401 digits"),
                 ({"residuals": [[10 ** 400]]}, "residuals holds an integer of 401 digits"),
                 ({"residuals": False}, "residuals is not a list of lists"),
                 ({"residuals": {}}, "residuals is not a list of lists"),
                 ({"residuals": 0}, "residuals is not a list of lists"),
                 ({"residuals": ""}, "residuals is not a list of lists"),
                 ({"residuals": None}, "residuals is not a list of lists")]
        for change, words in cases:
            with self.subTest(words=words):
                with self.assertRaises(ValueError) as caught:
                    g4engine._windows_from([dict(base, **change)])
                self.assertIn(words, str(caught.exception))
        no_residuals = dict(base)
        no_residuals.pop("residuals")
        self.assertEqual(g4engine._windows_from([no_residuals])[0]["residuals"], [])
        response = g4engine.Response.from_dict({"values": {},
                                                "windows": [dict(base, t=10 ** 400)]})
        self.assertTrue(any("too large for a number" in e for e in response.errors),
                        response.errors)

    def test_a_window_preCICE_did_not_export_is_said(self):
        run, options = coupled_run("missing")
        os.remove(run / "solid-openfoam" / "precice-exports" / "Solid-Mesh-Solid.dt2.vtk")
        with self.assertRaises(ValueError) as caught:
            g4native.coupling_history(options, run, {}, [])
        self.assertIn("exported nothing of Solid-Mesh-Solid at window 2", str(caught.exception))

    def test_an_export_that_is_not_the_patch_is_refused(self):
        run, options = coupled_run("moved")
        (run / "solid-openfoam" / "precice-exports" / "Solid-Mesh-Solid.dt1.vtk").write_text(
            export([(0.4, 1.0, 0.0)], Temperature=[305.0], Heat_Flux=[190.0]))
        with self.assertRaises(ValueError) as caught:
            g4native.coupling_history(options, run, {}, [])
        self.assertIn("is not the face centre in that place", str(caught.exception))


# 4 ---------------------------------------------------------------------------
class TheTwoRunTogether(unittest.TestCase):
    def options(self, fluid_exit, solid_sleep):
        run = case("together")
        for sub in ("a", "b"):
            (run / sub).mkdir()
        py = sys.executable
        return run, {"participants": {"Fluid": "a", "Solid": "b"}, "grace": 1.0,
                     "commands": {
                         "Fluid": [[py, "-c", "open('made', 'w').write('x')"],
                                   [py, "-c", f"import sys; print('fluid says'); sys.exit({fluid_exit})"]],
                         "Solid": [[py, "-c", f"import time; time.sleep({solid_sleep})"]]}}

    def test_both_end_and_each_prepares_first(self):
        run, options = self.options(0, 0)
        g4native.run_participants(options, run)
        self.assertTrue((run / "a" / "made").exists())
        self.assertIn("fluid says", (run / "a" / "solver.log").read_text())

    def test_one_that_fails_stops_the_other_and_is_named(self):
        run, options = self.options(3, 60)
        with self.assertRaises(RuntimeError) as caught:
            g4native.run_participants(options, run)
        said = str(caught.exception)
        self.assertIn("participant Fluid", said)
        self.assertIn("exited 3", said)
        self.assertIn("Solid stopped with it", said)
        self.assertIn("fluid says", said)

    def test_a_run_past_its_budget_is_stopped_and_said(self):
        run, options = self.options(0, 60)
        options["coupled_timeout"] = 1.0
        with self.assertRaises(TimeoutError) as caught:
            g4native.run_participants(options, run)
        self.assertIn("did not end within 1 s; Solid stopped", str(caught.exception))


# 5 ---------------------------------------------------------------------------
def connection(**changes):
    with open(os.path.join(ROOT, "examples", "engines", "cht.json"), encoding="utf-8") as fh:
        spec = json.load(fh)
    spec.update(changes)
    spec["case"] = os.path.join(ROOT, "examples", "engines", "cht")
    path = Path(TEMP) / "cht.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    return g4native.OpenFOAMAdapter("cfd", {"config": str(path)})


class WhatTheConnectionAndTheStudySay(unittest.TestCase):
    def test_the_shipped_connection_checks(self):
        adapter = connection()
        self.assertEqual(adapter.check(adapter.options(), True), (True, ""))
        self.assertTrue(adapter.carries_mesh())
        self.assertEqual(adapter.mesh_outputs(), ("heat_flux", "temperature", "velocity"))

    def test_body_by_body(self):
        adapter = connection()
        self.assertTrue(adapter.answers("temperature", "Channel"))
        self.assertTrue(adapter.answers("temperature", "Plate"))
        self.assertFalse(adapter.answers("velocity", "Plate"))
        self.assertFalse(adapter.answers("heat_flux", "Channel"))
        self.assertEqual(adapter.mesh_support("temperature", "Channel"), "body")
        self.assertEqual(adapter.mesh_support("temperature", "Plate"), "face")
        self.assertEqual(adapter.mesh_support("heat_flux"), "face")
        self.assertEqual(adapter.mesh_kind("velocity"), "local")

    def test_what_it_needs_is_said(self):
        cases = [
            ({"participants": {"Fluid": "f"}}, "participants names each coupled case's folder"),
            ({"commands": [["blockMesh"]]}, "commands is keyed by participant"),
            ({"commands": {"Fluid": [["blockMesh"]], "Solid": []}},
             "commands.Solid: supply available OpenFOAM executable argument arrays"),
            ({"precice_config": ""}, "name the case's preCICE configuration"),
            ({"interface": {}}, "interface_balance needs the interface's two sides"),
        ]
        for change, words in cases:
            with self.subTest(words=words):
                adapter = connection(**change)
                usable, why = adapter.check(adapter.options(), True)
                self.assertFalse(usable)
                self.assertIn(words, why)
        spec = connection().options()
        spec["outputs"]["temperature"]["Plate"]["participant"] = "Air"
        usable, why = connection(outputs=spec["outputs"]).check(spec, True)
        self.assertIn("say which participant it is read from - one of Fluid, Solid", why)

    def test_one_case_answers_as_before(self):
        import g4native as native
        adapter = native.OpenFOAMAdapter("cfd", {"config": os.path.join(
            ROOT, "examples", "engines", "couette.json")})
        self.assertTrue(adapter.answers("pressure", "Anywhere"))
        self.assertEqual(adapter.mesh_support("mass_flow", "Body"), "face")

    def test_per_step_is_refused_by_name(self):
        import g4compile
        import g4study
        study = g4study.Study.load(os.path.join(ROOT, "examples", "engines", "cht_study.json"))
        self.assertTrue(g4compile.compile_study(study, study.spec()).wired())
        study.engine_uses[0].usage = "per_step"
        plan = g4compile.compile_study(study, study.spec())
        self.assertTrue(any(
            "two OpenFOAM participants coupled by preCICE run in precompute only, not "
            "per_step: a window preCICE has converged cannot be undone; a study step that "
            "may be rejected cannot carry one" in p for p in plan.problems), plan.problems)

    def test_the_study_asks_only_what_each_body_answers(self):
        import g4compile
        import g4study
        study = g4study.Study.load(os.path.join(ROOT, "examples", "engines", "cht_study.json"))
        plan = g4compile.compile_study(study, study.spec())
        block = next(iter(plan.engines.values()))
        self.assertEqual(sorted(block.wants),
                         [("heat_flux", "Plate"), ("interface_balance", "Plate"),
                          ("temperature", "Channel"), ("temperature", "Plate"),
                          ("velocity", "Channel")])
        supports = {(p.quantity, p.name): p.support for p in block.output_specs()
                    if p.rank == "mesh_field"}
        self.assertEqual(sorted(supports.values()), ["body", "body", "face", "face"])


if __name__ == "__main__":
    outcome = unittest.main(verbosity=1, exit=False)
    if not outcome.result.wasSuccessful():
        sys.exit(1)
    print("TWO PARTICIPANTS: WHAT THEY WRITE IS READ AS WRITTEN, AND A FAILURE IS NAMED")
