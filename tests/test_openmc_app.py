"""
Stage 8, M1b (Gate's ruling 3): an OpenMC model built from the app's own bodies - the CSG, the placement, the cut of a
child out of its mother, the vacuum-bounded void, the tallies - and what is refused by name. No transport runs here:
the model is built under .venv-engines (which has OpenMC's Python API) and read back. The k comparison is the solver
tier's `openmc_app` (tests/check_openmc_app.py).

    python tests/test_openmc_app.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import g4native  # noqa: E402
import g4openmc_app  # noqa: E402

ENGINES = ROOT / ".venv-engines" / "Scripts" / "python.exe"
CORE = {"name": "Core", "shape": "sphere", "unit": "cm", "params": {"rmin": 0.0, "rmax": 8.7407}}
REGIONS = {"Core": {"material_id": 1, "nuclides": {"U234": 0.0102, "U235": 0.9371, "U238": 0.0527},
                    "tallies": {"neutron_flux": 1, "heat_source": 2, "power_density": 2}}}


def engines_have_openmc():
    if not ENGINES.exists():
        return False
    return subprocess.run([str(ENGINES), "-I", "-B", "-c", "import openmc"], capture_output=True).returncode == 0


HAVE = engines_have_openmc()

BUILD = """
import json, sys
sys.path.insert(0, sys.argv[1])
import openmc, g4openmc_app
geometry, options = json.loads(open(sys.argv[2]).read())
try:
    model = g4openmc_app.build_model(openmc, geometry, options)
except g4openmc_app.AppGeometryError as error:
    print(json.dumps({"refused": str(error)})); raise SystemExit
cells = model.geometry.get_all_cells()
out = {"cells": {}, "tallies": [], "source": list(model.settings.source[0].space.xyz)}
for cid, cell in sorted(cells.items()):
    surfaces = sorted({(type(s).__name__, s.boundary_type, tuple(round(float(c), 9) for c in s.coefficients.values()))
                       for s in cell.region.get_surfaces().values()}) if cell.region is not None else []
    out["cells"][cell.name] = {"id": cid, "fill": cell.fill.id if cell.fill is not None else None,
                               "surfaces": surfaces}
for t in model.tallies:
    out["tallies"].append([t.id, t.scores, [f.bins.tolist() for f in t.filters]])
print(json.dumps(out))
"""


HELD = """
import json, sys
sys.path.insert(0, sys.argv[1])
import openmc, g4openmc_app
geometry, options, points = json.loads(open(sys.argv[2]).read())
model = g4openmc_app.build_model(openmc, geometry, options)
cells = list(model.geometry.get_all_cells().values())
print(json.dumps([sorted(c.name for c in cells if c.region is not None and tuple(p) in c.region) for p in points]))
"""


def held(volumes, points):
    """For each point, the names of the built cells whose region holds it - one, where the geometry is whole."""
    regions = {v["name"]: {"material_id": i + 1, "cell_id": i + 1, "nuclides": {"U238": 1.0}}
               for i, v in enumerate(volumes)}
    folder = Path(tempfile.mkdtemp(prefix="test_openmc_app_held_"))
    job = folder / "job.json"
    job.write_text(json.dumps([{"volumes": volumes}, {"regions": regions, "where": [volumes[0]["name"]]}, points]))
    done = subprocess.run([str(ENGINES), "-I", "-B", "-c", HELD, str(ROOT), str(job)], capture_output=True, text=True,
                          timeout=120)
    if done.returncode:
        raise AssertionError(done.stderr[-800:])
    return json.loads(done.stdout.strip().splitlines()[-1])


def placed(name, shape, params, mother="World", pos=(0.0, 0.0, 0.0)):
    return {"name": name, "shape": shape, "mother": mother, "unit": "cm", "params": params,
            "pos": {"x": pos[0], "y": pos[1], "z": pos[2]}, "pos_unit": "cm"}


def built(volumes, regions=REGIONS):
    folder = Path(tempfile.mkdtemp(prefix="test_openmc_app_"))
    job = folder / "job.json"
    job.write_text(json.dumps([{"volumes": volumes}, {"regions": regions, "where": [volumes[0]["name"]]}]))
    done = subprocess.run([str(ENGINES), "-I", "-B", "-c", BUILD, str(ROOT), str(job)], capture_output=True, text=True,
                          timeout=120)
    if done.returncode:
        raise AssertionError(done.stderr[-800:])
    return json.loads(done.stdout.strip().splitlines()[-1])


class TheBodiesAsCsg(unittest.TestCase):
    """g4openmc_app.bodies: the standard library alone, so tested in the app's own Python."""

    def test_a_sphere_in_cm_at_its_place(self):
        moved = dict(CORE, pos={"x": 1.0, "y": -2.0, "z": 3.0}, pos_unit="cm")
        ((name, shape, centre, dims, mother),) = g4openmc_app.bodies({"volumes": [moved]})
        self.assertEqual((name, shape, mother), ("Core", "sphere", None))
        self.assertEqual([round(c, 12) for c in centre], [1.0, -2.0, 3.0])
        self.assertEqual(dims, (8.7407, 0.0))

    def test_units_and_a_tube_and_a_box(self):
        tube = {"name": "Pin", "shape": "tube", "unit": "mm", "params": {"rmin": 1.0, "rmax": 5.0, "half_z": 20.0},
                "pos": {"x": 50.0}, "pos_unit": "cm"}     # beside the box: two bodies of one mother do not share space
        box = {"name": "Can", "shape": "box", "unit": "m", "params": {"half_x": 0.1, "half_y": 0.2, "half_z": 0.3}}
        found = {b[0]: b for b in g4openmc_app.bodies({"volumes": [tube, box]})}
        self.assertEqual(found["Pin"][3], (0.5, 0.1, 2.0))
        self.assertEqual([round(v, 12) for v in found["Can"][3]], [10.0, 20.0, 30.0])

    def test_a_turned_body_is_refused_by_name(self):
        turned = dict(CORE, rotation={"axis": [0, 0, 1], "angle": 30})
        with self.assertRaises(g4openmc_app.AppGeometryError) as caught:
            g4openmc_app.bodies({"volumes": [turned]})
        self.assertIn("Core is turned", str(caught.exception))

    def test_a_part_or_a_mesh_is_refused_by_name(self):
        for shape in ("cad", "mesh"):
            with self.assertRaises(g4openmc_app.AppGeometryError) as caught:
                g4openmc_app.bodies({"volumes": [{"name": "Part", "shape": shape, "params": {}}]})
            self.assertIn(f"Part is a {shape}", str(caught.exception))

    def test_a_nuclide_the_library_lacks_is_named(self):
        folder = Path(tempfile.mkdtemp(prefix="test_openmc_app_xs_"))
        xs = folder / "cross_sections.xml"
        xs.write_text('<?xml version="1.0"?><cross_sections>'
                      '<library materials="U235" path="U235.h5" type="neutron"/>'
                      '<library materials="U238" path="U238.h5" type="neutron"/></cross_sections>')
        self.assertEqual(g4openmc_app.lacking(["U235", "Mo92", "U238", "Be9"], str(xs)), ["Be9", "Mo92"])


class TheConnection(unittest.TestCase):

    def adapter(self, **options):
        folder = Path(tempfile.mkdtemp(prefix="test_openmc_app_conn_"))
        config = folder / "openmc.json"
        config.write_text(json.dumps(options))
        return g4native.OpenMCAdapter("openmc", {"config": str(config), "workdir": str(folder)})

    def test_an_app_geometry_names_no_model_and_is_no_reference_case(self):
        app = self.adapter(geometry="app", regions=REGIONS, source_rate=1e12, batches=10, inactive=2, particles=100)
        options = app.options()
        self.assertNotIn("model", app.required_keys(options))
        self.assertEqual(app.unstated(), [])
        self.assertFalse(app.is_reference_case(options))
        filed = self.adapter(model="godiva_model.xml", regions=REGIONS, source_rate=1e12)
        self.assertIn("model", filed.required_keys(filed.options()))
        self.assertTrue(filed.is_reference_case(filed.options()))

    def test_a_moved_body_is_followed_and_a_turned_one_refused(self):
        app = self.adapter(geometry="app", regions=REGIONS, source_rate=1e12, batches=10, inactive=2, particles=100)
        moved = dict(CORE, pos={"x": 4.0})
        self.assertEqual(app.refuses(["Core"], {"volumes": [moved]}), "")
        turned = dict(CORE, rotation={"axis": [0, 0, 1], "angle": 30})
        self.assertIn("Core is turned", app.refuses(["Core"], {"volumes": [turned]}))

    def test_a_model_file_under_a_placed_body_is_still_refused(self):
        filed = self.adapter(model="godiva_model.xml", regions=REGIONS, source_rate=1e12, fixed_geometry=True)
        said = filed.refuses(["Core"], {"volumes": [dict(CORE, pos={"x": 4.0})]})
        self.assertIn("Core", said)
        self.assertTrue(said)


@unittest.skipUnless(HAVE, f"OpenMC's Python API is not in {ENGINES}")
class TheModelBuilt(unittest.TestCase):

    def test_godiva_from_an_app_sphere(self):
        out = built([CORE])
        core = out["cells"]["Core"]
        self.assertEqual((core["id"], core["fill"]), (1, 1))
        self.assertEqual(core["surfaces"], [["Sphere", "transmission", [0.0, 0.0, 0.0, 8.7407]]])
        void = out["cells"]["void"]
        self.assertIsNone(void["fill"])
        self.assertEqual({s[1] for s in void["surfaces"] if s[0] != "Sphere"}, {"vacuum"})
        self.assertEqual(sorted((t[0], t[1]) for t in out["tallies"]), [(1, ["flux"]), (2, ["heating-local"])])
        self.assertEqual(out["source"], [0.0, 0.0, 0.0])

    def test_a_child_is_cut_out_of_its_mother(self):
        mother = {"name": "Can", "shape": "box", "unit": "cm", "params": {"half_x": 20, "half_y": 20, "half_z": 20}}
        child = dict(CORE, mother="Can", pos={"x": 2.0})
        regions = {"Can": {"material_id": 2, "nuclides": {"U238": 1.0}}, "Core": REGIONS["Core"]}
        out = built([mother, child], regions)
        can = out["cells"]["Can"]
        self.assertIn(["Sphere", "transmission", [2.0, 0.0, 0.0, 8.7407]], can["surfaces"])

    def test_a_body_without_a_material_is_refused(self):
        other = {"name": "Reflector", "shape": "sphere", "unit": "cm", "params": {"rmin": 9.0, "rmax": 12.0}}
        out = built([CORE, other])
        self.assertIn("Reflector: a body of the geometry the connection gives no material", out["refused"])


MODEL = """
import json, sys
sys.path.insert(0, sys.argv[1])
from pathlib import Path
import g4native
request, options, folder = json.loads(open(sys.argv[2]).read())
try:
    model = g4native.openmc_model(request, options, Path(folder))
except ValueError as error:
    print(json.dumps({"refused": str(error)})); raise SystemExit
print(json.dumps({"notes": list(g4native._model_notes), "temperature": model.settings.temperature,
                  "cells": {c.name: c.temperature for c in model.geometry.get_all_cells().values() if c.fill is not None},
                  "sab": {m.name: [s[0] for s in m._sab] for m in model.materials}}))
"""


def worker_model(volumes, regions, bodies, cross_sections=None, **stated):
    """g4native.openmc_model for an app geometry, run under .venv-engines (no transport): its notes, its settings'
    temperature and each filled cell's temperature - or the refusal's words."""
    folder = Path(tempfile.mkdtemp(prefix="test_openmc_app_model_"))
    options = dict({"geometry": "app", "regions": regions, "where": [volumes[0]["name"]]}, **stated)
    if cross_sections:
        options["cross_sections"] = str(cross_sections)
    request = {"geometry": {"volumes": volumes}, "regions": bodies}
    job = folder / "job.json"
    job.write_text(json.dumps([request, options, str(folder / "run")]))
    done = subprocess.run([str(ENGINES), "-I", "-B", "-c", MODEL, str(ROOT), str(job)], capture_output=True, text=True,
                          timeout=300)
    if done.returncode:
        raise AssertionError(done.stderr[-1200:])
    return json.loads(done.stdout.strip().splitlines()[-1])


LIBRARY = r"""
import sys, h5py
from pathlib import Path
folder = Path(sys.argv[1]); entries = []
for spec in sys.argv[2:]:
    nuclide, kelvins = spec.split("=")
    path = folder / f"{nuclide}.h5"
    with h5py.File(path, "w") as h:
        group = h.create_group(nuclide).create_group("kTs")
        for k in kelvins.split(","):
            group.create_dataset(f"{k}K", data=float(k) * 8.617333262e-5)
    entries.append(f'  <library materials="{nuclide}" path="{path.name}" type="neutron"/>')
(folder / "cross_sections.xml").write_text("<?xml version='1.0'?>\n<cross_sections>\n" + "\n".join(entries)
                                           + "\n</cross_sections>\n")
"""


THERMAL = r"""
import sys, h5py
from pathlib import Path
xml, table, nuclides, kelvins = Path(sys.argv[1]), sys.argv[2], sys.argv[3].split(","), sys.argv[4].split(",")
path = xml.parent / f"{table}.h5"
with h5py.File(path, "w") as h:
    group = h.create_group(table)
    group.attrs["nuclides"] = [n.encode() for n in nuclides]
    kts = group.create_group("kTs")
    for k in kelvins:
        kts.create_dataset(f"{k}K", data=float(k) * 8.617333262e-5)
text = xml.read_text()
entry = f'  <library materials="{table}" path="{path.name}" type="thermal"/>'
xml.write_text(text.replace("</cross_sections>", entry + "\n</cross_sections>"))
"""


def with_thermal(xml, table, nuclides, kelvins):
    """Add a stand-in S(alpha,beta) table to a stand-in library: the nuclides it is for, the temperatures it holds."""
    done = subprocess.run([str(ENGINES), "-I", "-B", "-c", THERMAL, str(xml), table, ",".join(nuclides),
                           ",".join(str(k) for k in kelvins)], capture_output=True, text=True, timeout=120)
    if done.returncode:
        raise AssertionError(done.stderr[-800:])
    return xml


def library(*specs):
    """A cross_sections.xml beside stand-in files that hold only the temperature points named, e.g. U235=294,600."""
    folder = Path(tempfile.mkdtemp(prefix="test_openmc_app_lib_"))
    done = subprocess.run([str(ENGINES), "-I", "-B", "-c", LIBRARY, str(folder), *specs], capture_output=True, text=True,
                          timeout=120)
    if done.returncode:
        raise AssertionError(done.stderr[-800:])
    return folder / "cross_sections.xml"


def snapshot(name, temperature, density=18.74):
    return {"name": name, "density": density, "temperature": temperature, "mass_kg": 1.0, "volume_m3": 1.0}


@unittest.skipUnless(HAVE, f"OpenMC's Python API is not in {ENGINES}")
class TheTemperaturesAreTheLibrarysOwn(unittest.TestCase):
    """M2-6 (c): OpenMC's default takes the NEAREST library point and stops beyond a 10 K tolerance, so a body at
    1093 K - between the library's 900 and 1200 - needs a connection that states "temperature_method":
    "interpolation"; the method is named in the record. A temperature outside the points the library holds for a
    body's nuclides is refused by name, and so is one the stated method cannot serve. A connection that states no
    method keeps OpenMC's default untouched, as every connection before stage 8's M2 did."""

    def test_a_temperature_between_the_points_is_interpolated_and_said(self):
        xs = library("U234=294,600,900", "U235=250,294,600,900", "U238=294,600,900")
        out = worker_model([CORE], REGIONS, [snapshot("Core", 450.0)], cross_sections=xs,
                           temperature_method="interpolation")
        self.assertEqual(out["temperature"].get("method"), "interpolation")
        self.assertEqual(out["cells"]["Core"], 450.0)
        said = [n for n in out["notes"] if "interpolat" in n]
        self.assertEqual(len(said), 1, out["notes"])
        self.assertIn("294-900 K", said[0])

    def test_a_temperature_outside_the_points_is_refused_by_name(self):
        xs = library("U234=294,600", "U235=294,600,900", "U238=294,600")
        for kelvin in (1093.0, 200.0):
            with self.subTest(kelvin=kelvin):
                out = worker_model([CORE], REGIONS, [snapshot("Core", kelvin)], cross_sections=xs,
                                   temperature_method="interpolation")
                self.assertIn("Core", out["refused"])
                self.assertIn(f"{kelvin:g} K", out["refused"])
                self.assertIn("294-600 K", out["refused"])

    def test_no_method_stated_keeps_openmcs_nearest_and_refuses_what_it_cannot_serve(self):
        xs = library("U234=294,600", "U235=294,600", "U238=294,600")
        near = worker_model([CORE], REGIONS, [snapshot("Core", 293.6)], cross_sections=xs)
        self.assertEqual(near["temperature"], {})
        self.assertEqual(near["cells"]["Core"], 293.6)
        far = worker_model([CORE], REGIONS, [snapshot("Core", 450.0)], cross_sections=xs)
        self.assertIn("Core is at 450 K", far["refused"])
        self.assertIn("temperature_method", far["refused"])

    def test_a_method_openmc_does_not_have_is_refused(self):
        out = worker_model([CORE], REGIONS, [snapshot("Core", 293.6)], temperature_method="cubic")
        self.assertIn("temperature_method 'cubic'", out["refused"])


KRUSTY_GRID = "250,294,600,900,1200,2500"        # every Fuel nuclide of KRUSTY's library (stage 9, M1-2d-2's read)


def handed_model(handed, start=293.25, **stated):
    """openmc_model on KRUSTY's grid, the snapshot at `start` and the temperature HANDED as the body's input, as an
    engine block hands it (the temperature@Core port)."""
    folder = Path(tempfile.mkdtemp(prefix="test_openmc_app_handed_"))
    xs = library(*(f"{n}={KRUSTY_GRID}" for n in ("U234", "U235", "U238")))
    options = dict({"geometry": "app", "regions": REGIONS, "where": ["Core"], "cross_sections": str(xs)}, **stated)
    request = {"geometry": {"volumes": [CORE]}, "regions": [snapshot("Core", start)],
               "inputs": {"temperature": {"Core": handed}}}
    job = folder / "job.json"
    job.write_text(json.dumps([request, options, str(folder / "run")]))
    done = subprocess.run([str(ENGINES), "-I", "-B", "-c", MODEL, str(ROOT), str(job)], capture_output=True, text=True,
                          timeout=300)
    if done.returncode:
        raise AssertionError(done.stderr[-1200:])
    return json.loads(done.stdout.strip().splitlines()[-1])


@unittest.skipUnless(HAVE, f"OpenMC's Python API is not in {ENGINES}")
class TheFreeRunsGridIsInterpolated(unittest.TestCase):
    """Stage 9, M1-2d-2 (Gate's ruling GATE_M1_2D2_PINS_WORD_MSG.txt): PINS. On KRUSTY's own grid (250, 294, 600, 900,
    1200, 2500 K for every Fuel nuclide) the temperature OpenMC is HANDED - meshfem's volume mean on the clock - is the
    cell's, interpolation is said with the points, and what the points or the nearest method cannot serve is refused
    by name. Each held before stage 9 (M2-6 (c) above; region_value reads the input before the snapshot), so these pin
    it on the free run's grid, with the temperature as an input."""

    def test_the_cell_is_at_the_handed_temperature_not_the_start(self):
        out = handed_model(421.7, temperature_method="interpolation")
        self.assertNotIn("refused", out, out)
        self.assertEqual(out["cells"]["Core"], 421.7)

    def test_interpolation_reaches_the_settings_and_the_points_are_said(self):
        out = handed_model(421.7, temperature_method="interpolation")
        self.assertEqual(out["temperature"].get("method"), "interpolation")
        said = [n for n in out["notes"] if "interpolat" in n]
        self.assertEqual(len(said), 1, out["notes"])
        self.assertIn("250-2500 K", said[0])

    def test_outside_the_grids_points_is_refused_by_name(self):
        for kelvin in (240.0, 2600.0):
            with self.subTest(kelvin=kelvin):
                out = handed_model(kelvin, temperature_method="interpolation")
                self.assertIn(f"{kelvin:g} K", out["refused"])
                self.assertIn("250-2500 K", out["refused"])

    def test_the_nearest_method_refuses_the_free_runs_548_k(self):
        out = handed_model(548.0)
        self.assertIn("548 K", out["refused"])
        self.assertIn("temperature_method", out["refused"])


@unittest.skipUnless(HAVE, f"OpenMC's Python API is not in {ENGINES}")
class AnElementBodyIsRecordedAsItsNuclides(unittest.TestCase):
    """M2-6 (e), the M1 word's carry (C2(d)): a material given as elements keeps, in its record, the nuclides OpenMC
    expanded it into AND their atom fractions, and names the built model beside it."""

    def test_the_nuclides_and_their_fractions_and_the_model(self):
        regions = {"Core": {"material_id": 1, "elements": {"Mo": 1.0}}}
        out = worker_model([CORE], regions, [snapshot("Core", 293.6, density=10.2)])
        (said,) = [n for n in out["notes"] if n.startswith("Core: elements expanded")]
        pairs = dict((p.split()[0], float(p.split()[1])) for p in said.split(" - ")[1].split(";")[0].split(", "))
        self.assertEqual(sorted(pairs), ["Mo100", "Mo92", "Mo94", "Mo95", "Mo96", "Mo97", "Mo98"])
        self.assertAlmostEqual(sum(pairs.values()), 1.0, places=9)
        self.assertIn("atom fractions", said)
        self.assertIn("model.xml", said)


KINETICS = """
import json, sys
sys.path.insert(0, sys.argv[1])
from pathlib import Path
import g4native
request, options, folder = json.loads(open(sys.argv[2]).read())
try:
    model = g4native.openmc_model(request, options, Path(folder))
except ValueError as error:
    print(json.dumps({"refused": str(error)})); raise SystemExit
print(json.dumps({"notes": list(g4native._model_notes), "ifp": model.settings.ifp_n_generation,
                  "delayed": model.settings.create_delayed_neutrons,
                  "tallies": [sorted(t.scores) for t in model.tallies]}))
"""


def kinetics_model(wants, **stated):
    folder = Path(tempfile.mkdtemp(prefix="test_openmc_app_kin_"))
    options = dict({"geometry": "app", "regions": REGIONS, "where": ["Core"], "batches": 60, "inactive": 20,
                    "particles": 1000}, **stated)
    request = {"geometry": {"volumes": [CORE]}, "regions": [snapshot("Core", 293.6)],
               "wants": [{"quantity": q, "region": None} for q in wants]}
    job = folder / "job.json"
    job.write_text(json.dumps([request, options, str(folder / "run")]))
    done = subprocess.run([str(ENGINES), "-I", "-B", "-c", KINETICS, str(ROOT), str(job)], capture_output=True, text=True,
                          timeout=300)
    if done.returncode:
        raise AssertionError(done.stderr[-1200:])
    return json.loads(done.stdout.strip().splitlines()[-1])


IFP = ["ifp-beta-numerator", "ifp-denominator", "ifp-time-numerator"]


class TheKineticsParametersAreQuantities(unittest.TestCase):
    """M2-6 (d): beta_eff and the generation time, computed by OpenMC for the core it transports - never typed."""

    def test_the_catalogue_has_them_and_openmc_offers_them(self):
        import g4catalog
        beta, time = g4catalog.QUANTITIES["beta_eff"], g4catalog.QUANTITIES["generation_time"]
        self.assertEqual((beta.unit, beta.scope), ("", "global"))
        self.assertEqual((time.unit, time.scope), ("s", "global"))
        self.assertIn("beta_eff", g4native.OpenMCAdapter.PRODUCES)
        self.assertIn("generation_time", g4native.OpenMCAdapter.PRODUCES)
        openmc = next(e for e in g4catalog.ENGINES if e.id == "openmc")
        for mode in ("precompute", "post"):
            self.assertIn("beta_eff", openmc.modes[mode])
            self.assertIn("generation_time", openmc.modes[mode])


@unittest.skipUnless(HAVE, f"OpenMC's Python API is not in {ENGINES}")
class TheIfpTallyIsAskedWhereTheyAre(unittest.TestCase):

    def test_asked_the_model_carries_the_method_and_its_tally(self):
        out = kinetics_model(["k_eff", "beta_eff", "generation_time"])
        self.assertEqual(out["ifp"], 10)
        self.assertIn(IFP, out["tallies"])
        self.assertTrue(any("iterated fission probability" in n for n in out["notes"]), out["notes"])

    def test_not_asked_nothing_changes(self):
        out = kinetics_model(["k_eff"])
        self.assertIsNone(out["ifp"])
        self.assertNotIn(IFP, out["tallies"])

    def test_the_generations_stated_and_too_few_inactive_batches_refused(self):
        self.assertEqual(kinetics_model(["beta_eff"], ifp_generations=5)["ifp"], 5)
        out = kinetics_model(["beta_eff"], ifp_generations=25)
        self.assertIn("25 generations", out["refused"])
        self.assertIn("20 inactive batches", out["refused"])

    def test_delayed_neutrons_off_where_the_connection_says_so(self):
        # The prompt k of the second method beside IFP (1 - k_prompt / k): stated on the connection, said in the record.
        out = kinetics_model(["k_eff"], delayed_neutrons=False)
        self.assertIs(out["delayed"], False)
        self.assertTrue(any("without delayed neutrons" in n for n in out["notes"]), out["notes"])


BEO = {"Core": {"material_id": 1, "nuclides": {"Be9": 0.5, "O16": 0.5}}}


def beo(**connection):
    return {"Core": dict(BEO["Core"], **connection)}


@unittest.skipUnless(HAVE, f"OpenMC's Python API is not in {ENGINES}")
class ThermalScatteringIsNamedPerBody(unittest.TestCase):
    """M2-6 (f) (ruling 5b): S(alpha,beta) is named per body on the connection and put on its material; a table the
    library lacks, one for no nuclide the body holds, one asked with no library stated, and one on a model-file
    connection are each refused by name. The table's own temperature points join the body's."""

    def xs(self):
        xs = library("Be9=294,600,900", "O16=294,600,900")
        return with_thermal(xs, "c_Be_in_BeO", ["Be9"], [294, 400, 600])

    def test_the_table_is_on_the_material_and_said(self):
        out = worker_model([CORE], beo(thermal_scattering=["c_Be_in_BeO"]), [snapshot("Core", 293.6, density=2.85)],
                           cross_sections=self.xs())
        self.assertEqual(out["sab"], {"Core": ["c_Be_in_BeO"]})
        said = [n for n in out["notes"] if "S(alpha,beta)" in n]
        self.assertEqual(len(said), 1, out["notes"])
        self.assertIn("c_Be_in_BeO for Be9", said[0])

    def test_a_table_the_library_lacks_is_refused(self):
        out = worker_model([CORE], beo(thermal_scattering=["c_O_in_BeO"]), [snapshot("Core", 293.6, density=2.85)],
                           cross_sections=self.xs())
        self.assertIn("c_O_in_BeO", out["refused"])
        self.assertIn("does not hold", out["refused"])

    def test_a_table_for_no_nuclide_the_body_holds_is_refused(self):
        regions = {"Core": {"material_id": 1, "nuclides": {"O16": 1.0}, "thermal_scattering": ["c_Be_in_BeO"]}}
        out = worker_model([CORE], regions, [snapshot("Core", 293.6, density=1.0)], cross_sections=self.xs())
        self.assertIn("c_Be_in_BeO is for Be9, and Core holds none of it", out["refused"])

    def test_no_library_stated_is_refused(self):
        out = worker_model([CORE], beo(thermal_scattering=["c_Be_in_BeO"]), [snapshot("Core", 293.6, density=2.85)])
        self.assertIn("state cross_sections", out["refused"])

    def test_the_tables_temperatures_join_the_bodys(self):
        out = worker_model([CORE], beo(thermal_scattering=["c_Be_in_BeO"]), [snapshot("Core", 800.0, density=2.85)],
                           cross_sections=self.xs(), temperature_method="interpolation")
        self.assertIn("Core is at 800 K", out["refused"])
        self.assertIn("294-600 K", out["refused"])


VOIDED = """
import json, sys
sys.path.insert(0, sys.argv[1])
import openmc, g4openmc_app
volumes, regions, points = json.loads(open(sys.argv[2]).read())
try:
    model = g4openmc_app.build_model(openmc, {"volumes": volumes}, {"regions": regions, "where": [volumes[0]["name"]]})
except g4openmc_app.AppGeometryError as error:
    print(json.dumps({"refused": str(error)})); raise SystemExit
cells = {c.name: c for c in model.geometry.get_all_cells().values()}
print(json.dumps({"fill": {n: (c.fill.id if c.fill is not None else None) for n, c in cells.items()},
                  "materials": sorted(m.id for m in model.materials),
                  "held": [sorted(n for n, c in cells.items() if tuple(p) in c.region) for p in points]}))
"""


def voided(volumes, regions, points=()):
    folder = Path(tempfile.mkdtemp(prefix="test_openmc_app_void_"))
    job = folder / "job.json"
    job.write_text(json.dumps([volumes, regions, list(points)]))
    done = subprocess.run([str(ENGINES), "-I", "-B", "-c", VOIDED, str(ROOT), str(job)], capture_output=True, text=True,
                          timeout=120)
    if done.returncode:
        raise AssertionError(done.stderr[-800:])
    return json.loads(done.stdout.strip().splitlines()[-1])


@unittest.skipUnless(HAVE, f"OpenMC's Python API is not in {ENGINES}")
class AVoidBodyIsACellWithNoMaterial(unittest.TestCase):
    """M2-6 (g): a heat pipe's vapour space is a body inside the pipe that holds nothing. The connection states it
    {"void": true}: its cell has no fill, the model holds no material for it, and it is still cut out of its mother."""

    def test_the_vapour_space_is_its_own_empty_cell(self):
        pipe = placed("Pipe", "tube", {"rmax": 0.635, "half_z": 10.0})
        vapour = placed("Vapour", "tube", {"rmax": 0.546, "half_z": 9.9}, "Pipe")
        regions = {"Pipe": {"material_id": 1, "cell_id": 1, "nuclides": {"U238": 1.0}},
                   "Vapour": {"void": True, "cell_id": 2}}
        out = voided([pipe, vapour], regions, [(0, 0, 0), (0.6, 0, 0)])
        self.assertIsNone(out["fill"]["Vapour"])
        self.assertEqual(out["fill"]["Pipe"], 1)
        self.assertEqual(out["materials"], [1])
        self.assertEqual(out["held"], [["Vapour"], ["Pipe"]])

    def test_void_beside_a_material_is_refused_by_name(self):
        pipe = placed("Pipe", "tube", {"rmax": 0.635, "half_z": 10.0})
        regions = {"Pipe": {"void": True, "cell_id": 1, "material_id": 1, "nuclides": {"U238": 1.0}}}
        self.assertIn("Pipe is stated void and given matter", voided([pipe], regions)["refused"])


class BodiesInOneMotherDoNotShareSpace(unittest.TestCase):
    """M2-6 (h): two bodies in one mother - the top level included - that overlap were built as two cells over one
    region; only OpenMC's plot found it (the KRUSTY base raised 2.54 cm: the platen's B4C plate through the can's
    bottom). Refused by name; exact for rings, shells and boxes; a pair no rule judges whose extents meet is refused as
    not checked; a pair a cut joins is the cut's."""

    def refused(self, volumes):
        with self.assertRaises(g4openmc_app.AppGeometryError) as caught:
            g4openmc_app.bodies({"volumes": volumes})
        return str(caught.exception)

    def built(self, volumes):
        self.assertEqual(len(g4openmc_app.bodies({"volumes": volumes})), len(volumes))

    def test_krustys_raised_base_is_refused(self):
        can = {"name": "CanBottom", "shape": "tube", "unit": "cm", "mother": "World",
               "params": {"rmin": 0.0, "rmax": 6.65, "half_z": 1.9}, "pos": {"x": 0.0, "y": 0.0, "z": -24.6108},
               "pos_unit": "cm"}
        plate = {"name": "PlatenB4C", "shape": "tube", "unit": "cm", "mother": "World",
                 "params": {"rmin": 0.0, "rmax": 19.85, "half_z": 2.54}, "pos": {"x": 0.0, "y": 0.0, "z": -26.5108},
                 "pos_unit": "cm"}
        self.assertIn("CanBottom and PlatenB4C share space", self.refused([can, plate]))
        # lowered by its 2.54 cm overlap, the plate touches the can's bottom and is built
        self.built([can, dict(plate, pos={"x": 0.0, "y": 0.0, "z": -29.0508})])

    def test_rings_exactly(self):
        ring = placed("Ring", "tube", {"rmin": 5.0, "rmax": 6.0, "half_z": 5.0})
        self.built([ring, placed("InTheBore", "tube", {"rmax": 4.9, "half_z": 5.0})])
        self.built([ring, placed("Tangent", "tube", {"rmax": 0.5, "half_z": 5.0}, pos=(6.5, 0, 0))])
        self.built([ring, placed("Beside", "tube", {"rmax": 1.0, "half_z": 5.0}, pos=(0, 0, 10.0))])
        self.assertIn("Ring and Across share space",
                      self.refused([ring, placed("Across", "tube", {"rmax": 0.5, "half_z": 5.0}, pos=(5.5, 0, 0))]))
        self.assertIn("Ring and Coaxial share space",
                      self.refused([ring, placed("Coaxial", "tube", {"rmin": 5.5, "rmax": 7.0, "half_z": 1.0})]))

    def test_shells_and_boxes(self):
        shell = placed("Shell", "sphere", {"rmin": 4.0, "rmax": 6.0})
        self.built([shell, placed("Ball", "sphere", {"rmax": 3.0})])
        self.assertIn("Shell and Big share space", self.refused([shell, placed("Big", "sphere", {"rmax": 4.5})]))
        a = placed("A", "box", {"half_x": 1.0, "half_y": 1.0, "half_z": 1.0})
        self.built([a, placed("B", "box", {"half_x": 1.0, "half_y": 1.0, "half_z": 1.0}, pos=(2.0, 0, 0))])
        self.assertIn("A and C share space",
                      self.refused([a, placed("C", "box", {"half_x": 1.0, "half_y": 1.0, "half_z": 1.0}, pos=(1.5, 0, 0))]))

    def test_a_pair_no_rule_judges_is_refused_as_not_checked_unless_apart(self):
        tube = placed("Tube", "tube", {"rmax": 1.0, "half_z": 1.0})
        self.assertIn("Tube and Ball were not checked",
                      self.refused([tube, placed("Ball", "sphere", {"rmax": 0.5}, pos=(1.2, 0, 0))]))
        self.built([tube, placed("Far", "sphere", {"rmax": 0.5}, pos=(5.0, 0, 0))])

    def test_a_box_with_a_ring_or_a_shell_exactly(self):
        box = placed("Box", "box", {"half_x": 1.0, "half_y": 1.0, "half_z": 1.0})
        self.assertIn("Box and Tube share space",
                      self.refused([box, placed("Tube", "tube", {"rmax": 0.5, "half_z": 1.0}, pos=(1.2, 0, 0))]))
        self.built([box, placed("Ring", "tube", {"rmin": 1.5, "rmax": 2.0, "half_z": 1.0})])     # the box in its bore
        self.built([box, placed("Corner", "tube", {"rmax": 0.4, "half_z": 1.0}, pos=(1.4, 1.4, 0))])
        self.assertIn("Box and Shell share space",
                      self.refused([box, placed("Shell", "sphere", {"rmin": 1.0, "rmax": 3.0})]))
        self.built([box, placed("Hollow", "sphere", {"rmin": 1.8, "rmax": 3.0})])           # sqrt(3) < 1.8

    def test_a_cut_pair_is_the_cuts(self):
        fuel = placed("Fuel", "tube", {"rmin": 2.0, "rmax": 5.5, "half_z": 12.5})
        pipe = dict(placed("Pipe", "tube", {"rmax": 0.635, "half_z": 12.5}, pos=(5.135, 0, 0)), cuts=["Fuel"])
        self.built([fuel, pipe])

    def test_children_of_one_mother_too(self):
        box = placed("Box", "box", {"half_x": 10.0, "half_y": 10.0, "half_z": 10.0})
        a = placed("A", "tube", {"rmax": 2.0, "half_z": 2.0}, mother="Box")
        b = placed("B", "tube", {"rmax": 2.0, "half_z": 2.0}, mother="Box", pos=(1.0, 0, 0))
        self.assertIn("A and B share space", self.refused([box, a, b]))


class AChildMustLieWithinItsMother(unittest.TestCase):
    """Review 33, AI2: a child sticking out of its mother - which the compile cuts by its part inside and says, and a
    Geant4 engine refuses - was built whole, its outside part held by its own cell and the void. Refused by name,
    measured against the mother's outer surface (a child in a bore lies within it)."""

    def refused(self, volumes):
        with self.assertRaises(g4openmc_app.AppGeometryError) as caught:
            g4openmc_app.bodies({"volumes": volumes})
        return str(caught.exception)

    def test_each_shape_sticking_out_of_each_is_refused_by_name(self):
        box = placed("Mother", "box", {"half_x": 5.0, "half_y": 5.0, "half_z": 5.0})
        tube = placed("Mother", "tube", {"rmin": 0.0, "rmax": 5.0, "half_z": 5.0})
        ball = placed("Mother", "sphere", {"rmin": 0.0, "rmax": 5.0})
        cases = [
            (box, placed("Sticks", "box", {"half_x": 2.0, "half_y": 2.0, "half_z": 2.0}, "Mother", (4.0, 0, 0))),
            (box, placed("Sticks", "tube", {"rmax": 1.0, "half_z": 6.0}, "Mother")),
            (box, placed("Sticks", "sphere", {"rmax": 2.0}, "Mother", (0, 0, 3.5))),
            # within the tube's bounding box, its corner outside the cylinder
            (tube, placed("Sticks", "box", {"half_x": 3.8, "half_y": 3.8, "half_z": 1.0}, "Mother")),
            (tube, placed("Sticks", "tube", {"rmax": 1.0, "half_z": 1.0}, "Mother", (4.5, 0, 0))),
            (tube, placed("Sticks", "sphere", {"rmax": 1.0}, "Mother", (0, 0, 4.5))),
            (ball, placed("Sticks", "box", {"half_x": 3.0, "half_y": 3.0, "half_z": 3.0}, "Mother")),
            # its rim outside the sphere, though its axis and its ends' centres are inside
            (ball, placed("Sticks", "tube", {"rmax": 3.0, "half_z": 4.5}, "Mother")),
            (ball, placed("Sticks", "sphere", {"rmax": 2.0}, "Mother", (3.5, 0, 0))),
        ]
        for mother, child in cases:
            with self.subTest(mother=mother["shape"], child=child["shape"]):
                said = self.refused([mother, child])
                self.assertIn("Sticks sticks out of Mother", said)

    def test_within_and_flush_and_in_a_bore_are_built(self):
        box = placed("Mother", "box", {"half_x": 5.0, "half_y": 5.0, "half_z": 5.0})
        bored = placed("Mother", "tube", {"rmin": 2.0, "rmax": 5.0, "half_z": 5.0})
        hollow = placed("Mother", "sphere", {"rmin": 3.0, "rmax": 5.0})
        for mother, child in (
                (box, placed("Inside", "box", {"half_x": 2.0, "half_y": 2.0, "half_z": 2.0}, "Mother", (3.0, 0, 0))),
                (box, placed("Inside", "tube", {"rmax": 5.0, "half_z": 5.0}, "Mother")),
                (bored, placed("Inside", "tube", {"rmax": 1.0, "half_z": 5.0}, "Mother")),
                (bored, placed("Inside", "box", {"half_x": 1.0, "half_y": 1.0, "half_z": 5.0}, "Mother")),
                (hollow, placed("Inside", "sphere", {"rmax": 2.5}, "Mother")),
                (hollow, placed("Inside", "tube", {"rmax": 3.0, "half_z": 4.0}, "Mother"))):
            with self.subTest(mother=mother["shape"], child=child["shape"]):
                self.assertEqual(len(g4openmc_app.bodies({"volumes": [mother, child]})), 2)


@unittest.skipUnless(HAVE, f"OpenMC's Python API is not in {ENGINES}")
class OneCellHoldsEachPoint(unittest.TestCase):
    """Review 33, AI1: a child in its hollow mother's bore was held by its own cell AND the void (the void was cut by
    the top-level bodies only); OpenMC's overlap check stopped on it, and an HEU rod in a can's bore lost 1933 pcm.
    Every built point is one cell's: a body's cell is cut by every body below it, the void by every body."""

    def test_a_rod_in_a_tube_bore(self):
        fuel = placed("Fuel", "tube", {"rmin": 1.0, "rmax": 5.0, "half_z": 10.0})
        rod = placed("Rod", "tube", {"rmin": 0.0, "rmax": 0.8, "half_z": 10.0}, "Fuel")
        self.assertEqual(held([fuel, rod], [(0, 0, 0), (0.9, 0, 0), (3, 0, 0), (6.5, 0, 0)]),
                         [["Rod"], ["void"], ["Fuel"], ["void"]])

    def test_a_ball_in_a_hollow_sphere(self):
        shell = placed("Shell", "sphere", {"rmin": 4.0, "rmax": 6.0})
        ball = placed("Ball", "sphere", {"rmin": 0.0, "rmax": 3.0}, "Shell")
        self.assertEqual(held([shell, ball], [(0, 0, 0), (3.5, 0, 0), (5, 0, 0)]), [["Ball"], ["void"], ["Shell"]])

    def test_a_rod_in_the_bore_of_a_pipe_inside_a_block(self):
        # The pipe's bore is the block's matter; the rod in it is cut out of the block too, not only out of the pipe.
        block = placed("Block", "box", {"half_x": 8.0, "half_y": 8.0, "half_z": 12.0})
        pipe = placed("Pipe", "tube", {"rmin": 2.0, "rmax": 4.0, "half_z": 10.0}, "Block")
        rod = placed("Rod", "tube", {"rmin": 0.0, "rmax": 1.0, "half_z": 10.0}, "Pipe")
        self.assertEqual(held([block, pipe, rod], [(0, 0, 0), (1.5, 0, 0), (3, 0, 0), (6, 0, 0), (0, 0, 11)]),
                         [["Rod"], ["Block"], ["Pipe"], ["Block"], ["Block"]])


def study_with(shell_entry, **more):
    """A Core with matter inside a Shell with none, and one OpenMC use whose connection gives the Shell `shell_entry`
    (and any further entries `more` names)."""
    import g4gen
    import g4molecule
    import g4regions
    import g4study
    config = g4gen.default_config()
    config["volumes"] = [
        {"name": "Core", "shape": "sphere", "mother": "World", "unit": "cm", "params": {"rmin": 0.0, "rmax": 5.0},
         "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm", "material": "G4_WATER", "sensitive": True},
        {"name": "Shell", "shape": "sphere", "mother": "World", "unit": "cm", "params": {"rmin": 5.0, "rmax": 6.0},
         "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm", "material": "G4_WATER", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions["Core"].mixture = g4molecule.Mixture([(g4molecule.lookup("U"), 1)], density=18.74)
    spec.regions["Shell"].mixture = None
    folder = Path(tempfile.mkdtemp(prefix="test_openmc_app_void_study_"))
    connection = folder / "connection.json"
    connection.write_text(json.dumps({"geometry": "app", "regions": dict({"Core": dict(REGIONS["Core"], cell_id=1),
                                                                          "Shell": shell_entry}, **more),
                                      "cross_sections": "cross_sections.xml", "source_rate": 1.0, "where": ["Core"]}))
    study = g4study.Study("a void body in a study")
    study.goals = [g4study.Goal(quantity="k_eff", where=["Core"])]
    study.engine_uses = [g4study.EngineUse("openmc", usage="precompute", produces=["k_eff"],
                                           params={"config": str(connection), "workdir": str(folder)})]
    return study, spec


class AVoidBodyIsNotOneTheEngineSolves(unittest.TestCase):
    """M2-14a: the study route carries M2-6 (g)'s void body. The connection's {"void": true} is its own word that the
    body holds nothing, so the study is not refused for a body with no matter that the engine was never to solve. On
    411cafc the KRUSTY study was refused eight times, once per Vapour body."""

    def test_a_void_entry_names_no_body_without_matter(self):
        import g4study
        study, spec = study_with({"void": True, "cell_id": 2})
        self.assertEqual(g4study.engine_bodies_without_matter(study, spec), "")

    def test_a_body_with_no_matter_and_an_entry_not_void_is_still_refused(self):
        import g4study
        study, spec = study_with({"material_id": 2, "cell_id": 2, "nuclides": {"U238": 1.0}})
        self.assertEqual(g4study.engine_bodies_without_matter(study, spec),
                         "Shell is in engine:openmc:precompute's regions, and nothing gives it matter. An engine "
                         "solves only a body that holds some, so Shell would be left out of that solve without a "
                         "word. Give it a mixture - on the Regions page - or take it out of regions.")

    def test_a_void_entry_for_a_name_the_geometry_does_not_place_is_refused_as_any_entry_is(self):
        # M2-14a r2 (Gate 21:55): the names a study states are every key of regions; only the matter check leaves a
        # void entry out. On 1814a51 a misspelt "Vapor0" stated void passed the compile and left its body unmapped.
        import g4compile
        void = g4compile.compile_study(*study_with({"void": True, "cell_id": 2},
                                                   Vapor0={"void": True, "cell_id": 3})).problems
        given = g4compile.compile_study(*study_with({"void": True, "cell_id": 2},
                                                    Vapor0={"material_id": 3, "cell_id": 3,
                                                            "nuclides": {"U238": 1.0}})).problems
        named = [p for p in given if "Vapor0" in p]
        self.assertTrue(named, given)
        self.assertEqual([p for p in void if "Vapor0" in p], named)


def handed_study(where):
    """A Core of uranium inside a Shell of iron, both holding matter, and one OpenMC use in the app's own geometry
    whose connection's `where` is `where` (M2-14b)."""
    import g4molecule
    study, spec = study_with({"material_id": 2, "cell_id": 2, "nuclides": {"Fe56": 1.0}})
    spec.regions["Shell"].mixture = g4molecule.Mixture([(g4molecule.lookup("Fe"), 1)], density=7.8)
    path = Path(study.engine_uses[0].params["config"])
    connection = json.loads(path.read_text())
    connection.update(where=where, batches=20, inactive=5, particles=1000, seed=1)
    path.write_text(json.dumps(connection))
    return study, spec


def handed(where):
    """The snapshots the compiled OpenMC block hands its bridge, and the bodies it answers for."""
    import g4compile
    plan = g4compile.compile_study(*handed_study(where))
    (block,) = plan.engines.values()
    return [s.to_dict() for s in block.snapshot_at(0.0, {})], list(block.regions)


class TheAppsGeometryIsHandedEveryBodyWithMatter(unittest.TestCase):
    """M2-14b (2), Gate 22:53: under "geometry": "app" the transport is built of every body the connection gives
    matter, so every one is handed to the bridge at its own density - not only the bodies `where` names, which is
    what the engine answers for. On 26fc43f the KRUSTY study handed the Fuel alone, and the other forty bodies ran at
    the builder's 1 g/cm3 stand-in: k 0.72173 against 1.02567."""

    def test_where_naming_one_body_still_hands_both_each_at_its_density(self):
        snapshots, _answers = handed(["Core"])
        self.assertEqual([(s["name"], s["density"]) for s in snapshots], [("Core", 18.74), ("Shell", 7.8)])

    def test_what_it_answers_for_stays_where_where_says(self):
        self.assertEqual(handed(["Core"])[1], ["Core"])

    def test_where_naming_every_body_hands_the_same_request_as_before(self):
        # the same on 26fc43f and on the mend, byte for byte
        snapshots, answers = handed(["Core", "Shell"])
        self.assertEqual(json.dumps(snapshots, sort_keys=True), json.dumps(HANDED_BOTH, sort_keys=True))
        self.assertEqual(answers, ["Core", "Shell"])


HANDED_BOTH = [
    {"name": "Core", "volume_m3": 0.0005235987755982989, "mass_kg": 9.812241054712121, "density": 18.74,
     "temperature": 293.15, "composition": {"Uranium": 1.0}, "elements": {"U": 1.0},
     "material": {"name": "Core", "density": 18.74, "elements": [{"symbol": "U", "natoms": 1, "isotopes": []}]},
     "phase": "solid"},
    {"name": "Shell", "volume_m3": 0.00038117990863556126, "mass_kg": 2.9732032873573777, "density": 7.8,
     "temperature": 293.15, "composition": {"Iron": 1.0}, "elements": {"Fe": 1.0},
     "material": {"name": "Shell", "density": 7.8, "elements": [{"symbol": "Fe", "natoms": 1, "isotopes": []}]},
     "phase": "solid"}]

STOOD_IN = """
import json, sys
sys.path.insert(0, sys.argv[1])
import g4native
from pathlib import Path
request, options, folder = json.loads(open(sys.argv[2]).read())
try:
    g4native.openmc_model(request, options, Path(folder))
except ValueError as error:
    print(json.dumps({"refused": str(error)})); raise SystemExit
print(json.dumps({"refused": None}))
"""


@unittest.skipUnless(HAVE, f"OpenMC's Python API is not in {ENGINES}")
class ABodyNotHandedIsRefusedNotStoodIn(unittest.TestCase):
    """M2-14b (1), Gate 22:53: under "geometry": "app", a body of the built model that holds a material and that the
    request does not hand over is refused by name - never transported at the builder's 1 g/cm3 stand-in. On 26fc43f it
    was built, and ran, silently."""

    def test_a_body_with_matter_the_request_leaves_out_is_refused_by_name(self):
        self.assertEqual(stood_in({"material_id": 2, "cell_id": 2, "nuclides": {"Fe56": 1.0}}),
                         "Shell holds matter in the transport, and the app handed it no body, so its density would be "
                         "the builder's stand-in. Hand every body the connection gives matter (stage 8, M2-14b).")

    def test_a_body_left_out_that_shares_its_material_with_a_handed_one_is_refused_too(self):
        # the builder names a material after the first body that made it, so the check is by body, not by material
        self.assertEqual(stood_in({"material_id": 1, "cell_id": 2, "nuclides": {"U238": 1.0}}),
                         "Shell holds matter in the transport, and the app handed it no body, so its density would be "
                         "the builder's stand-in. Hand every body the connection gives matter (stage 8, M2-14b).")


def stood_in(shell_entry):
    """openmc_model's answer for a Core it is handed inside a Shell it is not, the Shell's entry `shell_entry`."""
    core = placed("Core", "sphere", {"rmin": 0.0, "rmax": 5.0})
    shell = placed("Shell", "sphere", {"rmin": 5.0, "rmax": 6.0})
    regions = {"Core": dict(REGIONS["Core"], cell_id=1), "Shell": shell_entry}
    request = {"regions": [{"name": "Core", "volume_m3": 5.236e-4, "mass_kg": 9.81, "density": 18.74,
                            "temperature": 293.15}],
               "geometry": {"volumes": [core, shell]}, "inputs": {}}
    folder = Path(tempfile.mkdtemp(prefix="test_openmc_app_stood_in_"))
    job = folder / "job.json"
    job.write_text(json.dumps([request, {"geometry": "app", "regions": regions, "where": ["Core"]},
                               str(folder / "model")]))
    done = subprocess.run([str(ENGINES), "-I", "-B", "-c", STOOD_IN, str(ROOT), str(job)], capture_output=True,
                          text=True, timeout=120)
    if done.returncode:
        raise AssertionError(done.stderr[-800:])
    return json.loads(done.stdout.strip().splitlines()[-1])["refused"]


KINETICS_GROUPED = """
import json, sys
sys.path.insert(0, sys.argv[1])
from pathlib import Path
import openmc
import g4native
request, options, folder = json.loads(open(sys.argv[2]).read())
try:
    model = g4native.openmc_model(request, options, Path(folder))
except ValueError as error:
    print(json.dumps({"refused": str(error)})); raise SystemExit
tallies = []
for t in model.tallies:
    filters = []
    for f in t.filters:
        bins = [int(b) for b in f.bins] if isinstance(f, openmc.DelayedGroupFilter) else [str(b) for b in f.bins]
        filters.append([type(f).__name__, bins])
    tallies.append({"name": t.name, "scores": sorted(t.scores), "filters": filters})
print(json.dumps({"notes": list(g4native._model_notes), "ifp": model.settings.ifp_n_generation,
                  "tallies": tallies}))
"""


def grouped_model(wants, **stated):
    folder = Path(tempfile.mkdtemp(prefix="test_openmc_app_kgroups_"))
    options = dict({"geometry": "app", "regions": REGIONS, "where": ["Core"], "batches": 60, "inactive": 20,
                    "particles": 1000}, **stated)
    request = {"geometry": {"volumes": [CORE]}, "regions": [snapshot("Core", 293.6)],
               "wants": [{"quantity": q, "region": None} for q in wants]}
    job = folder / "job.json"
    job.write_text(json.dumps([request, options, str(folder / "run")]))
    done = subprocess.run([str(ENGINES), "-I", "-B", "-c", KINETICS_GROUPED, str(ROOT), str(job)], capture_output=True,
                          text=True, timeout=300)
    if done.returncode:
        raise AssertionError(done.stderr[-1200:])
    return json.loads(done.stdout.strip().splitlines()[-1])


# A statepoint stood in for: the three tallies the grouped switch asks for, read back by g4native.kinetics_groups.
# No transport runs; the numbers are invented and only their shape is asserted.
READ_BACK = """
import json, sys
sys.path.insert(0, sys.argv[1])
import numpy
from uncertainties import ufloat, unumpy
from collections import namedtuple
import g4native

KP = namedtuple("KineticsParameters", ["generation_time", "beta_effective"])


class Tally:
    def __init__(self, means, sds):
        self.means, self.sds = means, sds

    def get_values(self, scores=None, value="mean"):
        return numpy.array((self.means if value == "mean" else self.sds)[scores[0]])


class StatePoint:
    keff = ufloat(1.0, 0.0005)

    def get_kinetics_parameters(self):
        return KP(ufloat(6.0e-6, 1.0e-8), unumpy.uarray([2e-4, 1.1e-3, 1.1e-3, 3.1e-3, 9e-4, 2.5e-4], [1e-5] * 6))

    def get_tally(self, name=None, **_):
        if name != g4native.KINETICS_GROUPS_DECAY:
            raise LookupError(name)
        return Tally({"decay-rate": [1.3e-3, 3.3e-2, 1.2e-1, 3.0e-1, 8.5e-1, 2.85],
                      "delayed-nu-fission": [0.1, 1.0, 1.0, 1.0, 1.0, 1.0]},
                     {"decay-rate": [1e-5] * 6, "delayed-nu-fission": [1e-3] * 6})


print(json.dumps(g4native.kinetics_groups(StatePoint())))
"""


@unittest.skipUnless(HAVE, f"OpenMC's Python API is not in {ENGINES}")
class TheKineticsConstantsAreHandedByGroup(unittest.TestCase):
    """M3-1 (Gate's answer, 20 Oct 00:20): on the connection's word `"kinetics": "groups"` the request carries IFP's
    beta numerator by delayed group (1-6) and, on the fuel, delayed-nu-fission and decay-rate by the same groups; the
    answer hands beta_groups, lambda_groups and generation_time as COEFFICIENTS PointKinetics reads, each with its
    sigma under `<name>_std_dev`. Any other value of the switch is refused by name; absent, nothing changes."""

    def test_groups_builds_the_grouped_ifp_and_the_two_fuel_tallies(self):
        out = grouped_model(["k_eff"], kinetics="groups")
        self.assertEqual(out["ifp"], 10)
        groups = [["DelayedGroupFilter", [1, 2, 3, 4, 5, 6]]]
        ifp = [t for t in out["tallies"] if "ifp-beta-numerator" in t["scores"]]
        self.assertEqual(len(ifp), 1, out["tallies"])
        self.assertEqual([f for f in ifp[0]["filters"] if f[0] == "DelayedGroupFilter"], groups)
        decay = [t for t in out["tallies"] if t["scores"] == ["decay-rate", "delayed-nu-fission"]]
        self.assertEqual(len(decay), 1, out["tallies"])
        self.assertEqual([f for f in decay[0]["filters"] if f[0] == "DelayedGroupFilter"], groups)
        self.assertTrue(any(f[0] == "CellFilter" for f in decay[0]["filters"]), decay[0]["filters"])
        self.assertTrue(any("delayed group" in n for n in out["notes"]), out["notes"])

    def test_another_value_is_refused_by_name(self):
        out = grouped_model(["k_eff"], kinetics="all")
        self.assertIn("kinetics", out["refused"])
        self.assertIn("groups", out["refused"])

    def test_absent_nothing_changes(self):
        out = grouped_model(["k_eff"])
        self.assertIsNone(out["ifp"])
        self.assertFalse(any("decay-rate" in t["scores"] for t in out["tallies"]))

    def test_the_answer_hands_six_of_each_as_coefficients_with_their_sigmas(self):
        done = subprocess.run([str(ENGINES), "-I", "-B", "-c", READ_BACK, str(ROOT)], capture_output=True, text=True,
                              timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr[-1200:])
        got = json.loads(done.stdout.strip().splitlines()[-1])
        for name in ("beta_groups", "lambda_groups"):
            self.assertEqual(len(got[name]), 6, got)
            self.assertEqual(len(got[name + "_std_dev"]), 6, got)
        self.assertAlmostEqual(got["lambda_groups"][0], 1.3e-2, places=12)
        self.assertAlmostEqual(got["generation_time"], 6.0e-6, places=15)
        self.assertGreater(got["generation_time_std_dev"], 0.0)


if __name__ == "__main__":
    print("AN OPENMC MODEL IS BUILT FROM THE APP'S OWN BODIES, OR REFUSED BY NAME")
    unittest.main(verbosity=1)
