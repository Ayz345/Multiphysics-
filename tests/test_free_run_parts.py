"""
Stage 8, M3-6 (Gate's rulings of 20 Oct 09:54 and 09:59): the parts of the free run's one clock that are not yet
measured - the fuel's stated properties, the temperature the kinetics reads, and the start's one temperature.

- A transient meshfem connection without its conductivity or its specific_heat is refused BY NAME at the adapter's door;
  nothing falls back to the region's null or the volume's placeholder material, and a step heats by the STATED c and
  the region's density.
- The kinetics' Doppler term reads the fuel's VOLUME MEAN: the engine hands the nodal field, the app reduces it
  (Response.from_dict -> MeshField.reduce: fsum(v w) / fsum(w), w the mesh's point measures), and a CoupledModel with
  no temperature of its own reads that held input - never a node's value.
- The mesh's point measures are g4fem's own lumped measures, to the rounding of their accumulation.

    python tests/test_free_run_parts.py
"""
import hashlib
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

import g4domain  # noqa: E402
import g4engine  # noqa: E402
import g4fem  # noqa: E402
import g4gen  # noqa: E402
import g4native  # noqa: E402
import g4regions  # noqa: E402
import g4system  # noqa: E402
from g4meshfield import MeshField  # noqa: E402
from test_fem_backend import box  # noqa: E402
from test_meshfem_transient import request, transient_options, RHO_C, SLAB_VOLUME  # noqa: E402

EPS = 2.220446049250313e-16
FEEDBACK = "examples/engines/krusty/reactivity_feedback.json"


def available(**options):
    folder = Path(tempfile.mkdtemp(prefix="free_run_parts_"))
    config = folder / "meshfem.json"
    config.write_text(json.dumps(options), encoding="utf-8")
    try:
        return g4engine.make_adapter("meshfem", "meshfem", {"config": str(config), "workdir": str(folder)}).available()
    finally:
        import shutil
        shutil.rmtree(folder, ignore_errors=True)


class ThePropertiesAreStated(unittest.TestCase):
    """Gate's 09:06 note and 09:54 Q1 (iii): k and c come from the connection, by name, or the connection is refused."""

    def test_no_specific_heat_is_refused_naming_it(self):
        given = transient_options()
        given.pop("specific_heat")
        ok, why = available(**given)
        self.assertFalse(ok)
        self.assertIn("specific_heat", why)

    def test_no_conductivity_is_refused_naming_it(self):
        given = transient_options()
        given.pop("conductivity")
        ok, why = available(**given)
        self.assertFalse(ok)
        self.assertIn("conductivity", why)

    def test_a_step_heats_by_the_stated_c_and_the_regions_density(self):
        """One insulated step of the slab at 500 W: T0 + P dt / (rho V c) with c the STATED 142 and rho the region's
        17,340 - not water's 4,186 and 1,000, which the slab's volume material names. Exact arithmetic of the step
        (M3-3's (i)): 1e-9 relative."""
        asked = request(0.0, 5.0, 500.0)
        for volume in asked["geometry"]["volumes"]:
            volume["material"] = "G4_WATER"             # the placeholder a study's volume carries; never read here
        with tempfile.TemporaryDirectory() as folder:
            answer = g4native.solve_meshfem(asked, transient_options(), Path(folder))
        expected = 293.25 + 500.0 * 5.0 / (RHO_C * SLAB_VOLUME)
        worst = max(abs(v - expected) for v in answer["state"]["regions"]["Slab"]) / expected
        self.assertLessEqual(worst, 1e-9)


def cell_counts(mesh):
    counts = [0] * len(mesh.points)
    for cell in mesh.cells:
        for node in cell:
            counts[node] += 1
    return counts


class TheMeasuresAreG4femsOwn(unittest.TestCase):
    """Gate's 09:59 ruling 6: mesh.point_measures (the reduction's weights) against g4fem's own lumped measures (the
    capacity the step conserves). Each is a sum of the same V/4 shares over a node's incident cells, accumulated by +=,
    so each errs by at most n_incident x eps relative; their difference by twice that - judged at
    2 x max(n_incident) x eps, the derivation printed."""

    def test_the_two_measures_agree_to_their_accumulation(self):
        mesh = box(4, 4, 4, 0.03, 0.03, 0.03)
        op = g4fem.Solid(mesh).operator()
        point = mesh.point_measures()
        places = list(op.places[:op.states])
        mine = {int(p): float(op.measures[s]) for s, p in enumerate(places)}
        bound = 2 * max(cell_counts(mesh)) * EPS
        worst = max(abs(point[p] - mine[p]) / mine[p] for p in mine)
        self.assertLessEqual(worst, bound, f"worst {worst:.2e} against 2 x {max(cell_counts(mesh))} x eps = {bound:.2e}")


class HandsAField(g4engine.AnalyticAdapter):
    """Stands in for the meshfem worker: hands the fuel's temperature as a nodal field and NO number beside it, through
    Response.from_dict - the real door, where the app reduces the field to its scalar (g4engine 841-847)."""

    def __init__(self, field):
        super().__init__("hot", produces=["temperature"], needs=[])
        self.field = field

    def evaluate(self, request, ctx=None):
        return g4engine.Response.from_dict({"values": {}, "log": ["a field handed"],
                                            "mesh_fields": {"temperature": {"Fuel": self.field.to_dict()}}})


class TheKineticsReadsTheVolumeMean(unittest.TestCase):

    def field(self):
        """A non-uniform field whose volume mean is none of its nodes' values: T = 400 + 2000 x (the node's x + 0.015),
        on a 3 cm box whose x runs 0 to 0.03 m, so 430-490 K, its mean 460 K by symmetry - inside route (C)'s range."""
        mesh = box(3, 3, 3, 0.03, 0.03, 0.03)
        values = [400.0 + 2000.0 * (p[0] + 0.015) for p in mesh.points]
        return MeshField(mesh, values, "local", "point", body="Fuel")

    def run_study(self, field, reader=None):
        import g4molecule
        sha = hashlib.sha256((ROOT / FEEDBACK).read_bytes()).hexdigest()
        cfg = g4gen.default_config()
        cfg["volumes"] = [{"name": "Fuel", "shape": "tube", "params": {"rmin": 2.0, "rmax": 5.5, "half_z": 12.5},
                           "unit": "cm", "material": "G4_WATER", "mother": "World",
                           "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm", "color": "0.2 0.5 1 0.5",
                           "sensitive": True}]
        spec = g4regions.SystemSpec.from_config(cfg)
        spec.regions["Fuel"].mixture = g4molecule.material("UO2, 4.95% enriched").mixture()
        spec.regions["Fuel"].temperature = 294.0
        model = g4system.System("volume mean")
        model.solver.update({"integrator": "ros2", "t_end": 2.0, "dt": 1.0})
        kinetics = g4domain.PointKinetics(where=["Fuel"], params={
            "rated_power": 0.0, "reactivity_external": 0.0, "follow": False,
            "reactivity_feedback": {"path": FEEDBACK, "sha256": sha}})
        coupled = g4domain.CoupledModel("model", spec, [kinetics])
        model.add(coupled)
        coupled.configure()
        model.add(g4engine.EngineBlock("hot", HandsAField(field), "per_step", regions=["Fuel"],
                                       wants=[("temperature", "Fuel")]))
        model.connect("hot", "temperature@Fuel", "model", "temperature@Fuel")
        if reader is not None:
            model.add(g4engine.EngineBlock("reader", reader, "per_step", regions=["Fuel"], wants=[]))
            model.connect("model", "reactivity@Fuel", "reader", "reactivity")      # the reader's one input
        block = json.loads((ROOT / FEEDBACK).read_text(encoding="utf-8"))
        return model.run(), block

    def test_the_doppler_term_reads_the_volume_mean(self):
        """The expected mean by the same rule as the app's (fsum of v w over fsum of w, w the point measures): two fsums
        and a quotient, each exactly rounded, so the scalar the app holds is within about 3 eps x T of it; the block's
        term S_T (T - T0) x 1e5 then adds two more roundings - judged at 5 eps x |term|, printed."""
        field = self.field()
        weights = field.mesh.point_measures()
        mean = math.fsum(v * w for v, w in zip(field.values, weights)) / math.fsum(weights)
        result, block = self.run_study(field)
        rho = result.series("model.reactivity@Fuel")
        expected = block["sensitivities"]["temperature"][0] * (mean - block["start"]["temperature"]) * 1e5
        bound = 5 * EPS * abs(expected) + 3 * EPS * mean * abs(block["sensitivities"]["temperature"][0]) * 1e5
        # Every recorded sample after the start's own: at t0 the block is the start's zero, before the first
        # exchange (M3-5's flag), by definition. F5 (Gate 10:10): the published port is a FEEDTHROUGH, so each later
        # sample carries the engine's temperature, not the default input's fallback.
        for value in rho[1:]:
            self.assertLessEqual(abs(value - expected), bound, f"rho {rho}; mean {mean}; expected {expected}")
        for node in (min(field.values), max(field.values), field.values[0]):
            wrong = block["sensitivities"]["temperature"][0] * (node - block["start"]["temperature"]) * 1e5
            self.assertGreater(abs(rho[-1] - wrong), 1e3 * bound, f"rho reads a node's value {node}")


class ReadsTheReactivity(g4engine.AnalyticAdapter):
    """A block wired to model.reactivity@Fuel, keeping what each call was handed - the wire's value, not the record's."""

    def __init__(self):
        super().__init__("reader", produces=[], needs=["reactivity"])
        self.seen = []

    def evaluate(self, request, ctx=None):
        handed = request.inputs.get("reactivity")
        if isinstance(handed, dict):                      # keyed by body, or a global value under None
            handed = handed.get("Fuel", handed.get(None, next(iter(handed.values()), None)))
        self.seen.append((request.t0, handed))
        return g4engine.Response(values={}, log=["read"])


class TheWireCarriesTheFeedback(unittest.TestCase):
    """F5 (Gate 10:10): the published reactivity is a FEEDTHROUGH port, so a block wired to it reads the Doppler term
    of the engine's temperature - every reader of the port, not only the record."""

    def test_a_reader_of_the_port_is_handed_the_engines_doppler_term(self):
        case = TheKineticsReadsTheVolumeMean()
        field = case.field()
        weights = field.mesh.point_measures()
        mean = math.fsum(v * w for v, w in zip(field.values, weights)) / math.fsum(weights)
        reader = ReadsTheReactivity()
        result, block = case.run_study(field, reader=reader)
        expected = block["sensitivities"]["temperature"][0] * (mean - block["start"]["temperature"]) * 1e5
        bound = 5 * EPS * abs(expected) + 3 * EPS * mean * abs(block["sensitivities"]["temperature"][0]) * 1e5
        later = [value for t0, value in reader.seen if t0 and t0 > 0]
        self.assertTrue(later, reader.seen)
        for value in later:
            self.assertLessEqual(abs(value - expected), bound, f"{reader.seen}; expected {expected}")


class AModelTemperatureIsReadAsBefore(unittest.TestCase):
    """F5's pin (Gate 10:10, test 3): with the fuel's temperature the model's OWN state (a lumped heat domain, no
    engine), the published reactivity carries S_T (T - T0) as it always did - unchanged by the FEEDTHROUGH."""

    def test_the_lumped_temperature_feeds_the_published_reactivity(self):
        sha = hashlib.sha256((ROOT / FEEDBACK).read_bytes()).hexdigest()
        block = json.loads((ROOT / FEEDBACK).read_text(encoding="utf-8"))
        model = g4system.System("model temperature")
        model.solver.update({"integrator": "ros2", "t_end": 2.0, "dt": 1.0})
        kinetics = g4domain.PointKinetics(where=["Fuel"], params={
            "rated_power": 0.0, "reactivity_external": 0.0, "follow": False,
            "reactivity_feedback": {"path": FEEDBACK, "sha256": sha}})
        spec = fuel_spec(400.0)
        spec.regions["Fuel"].fixed_temperature = True
        coupled = g4domain.CoupledModel("model", spec, [g4domain.HeatLumped(), kinetics])
        coupled.use_temperature_curves = False
        model.add(coupled)
        coupled.configure()
        rho = model.run().series("model.reactivity@Fuel")
        expected = block["sensitivities"]["temperature"][0] * (400.0 - block["start"]["temperature"]) * 1e5
        for value in rho[1:]:
            self.assertLessEqual(abs(value - expected), 5 * EPS * abs(expected), f"{rho}; expected {expected}")


P0 = 3750.0          # W at n = 1 here (a test's own number; M3-7's P0 is sealed from the paper's lines)


def fuel_spec(temperature=294.0):
    import g4molecule
    cfg = g4gen.default_config()
    cfg["volumes"] = [{"name": "Fuel", "shape": "tube", "params": {"rmin": 2.0, "rmax": 5.5, "half_z": 12.5},
                       "unit": "cm", "material": "G4_WATER", "mother": "World", "pos": {"x": 0, "y": 0, "z": 0},
                       "pos_unit": "cm", "color": "0.2 0.5 1 0.5", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(cfg)
    spec.regions["Fuel"].mixture = g4molecule.material("UO2, 4.95% enriched").mixture()
    spec.regions["Fuel"].temperature = temperature
    return spec


class ThePowerIsAPublishedPort(unittest.TestCase):
    """Gate's ruling (1), amended 10:05: point kinetics PUBLISHES heat_source@<region> = rated_power x max(n, 0) - the
    one number its sources() contributes - so a study wires it to an engine by name; rated_power is P0, the power at
    n = 1. Absent, not zero, when no rated_power is stated."""

    def coupled(self, params):
        kinetics = g4domain.PointKinetics(where=["Fuel"], params=params)
        coupled = g4domain.CoupledModel("model", fuel_spec(), [kinetics])
        coupled.configure()
        return coupled

    def test_the_port_is_there_only_with_a_rated_power(self):
        stated = {p.name for p in self.coupled({"rated_power": P0}).output_specs()}
        self.assertIn("heat_source@Fuel", stated)
        bare = {p.name for p in self.coupled({}).output_specs()}
        self.assertNotIn("heat_source@Fuel", bare)

    def test_it_publishes_p0_at_the_start_and_p0_n_after(self):
        model = g4system.System("power port")
        model.solver.update({"integrator": "ros2", "t_end": 2.0, "dt": 1.0})
        kinetics = g4domain.PointKinetics(where=["Fuel"], params={"rated_power": P0, "reactivity_external": 0.001})
        coupled = g4domain.CoupledModel("model", fuel_spec(), [kinetics])
        coupled.use_temperature_curves = False
        model.add(coupled)
        coupled.configure()
        result = model.run()
        power, n = result.series("model.heat_source@Fuel"), result.series("model:Fuel:n")
        self.assertEqual(power[0], P0 * n[0])
        self.assertEqual(n[0], 1.0)
        for p, m in zip(power, n):
            self.assertLessEqual(abs(p - P0 * m), 2 * EPS * P0 * m)
        self.assertGreater(n[-1], 1.0)


def connection_file(**options):
    folder = Path(tempfile.mkdtemp(prefix="free_run_parts_conn_"))
    path = folder / "meshfem.json"
    path.write_text(json.dumps(dict({"mesh_size": 0.01, "conductivity": 11.3, "specific_heat": 142.0,
                                     "backend": "g4fem", "transient": True, "carry_state": True,
                                     "where": ["Fuel"]}, **options)), encoding="utf-8")
    return path, folder


def study_of(domains, connection, workdir):
    import g4study
    study = g4study.Study("the free run's parts")
    study.goals = [g4study.Goal(quantity="temperature", where=["Fuel"], reduce="volume_mean")]
    study.domains = domains
    study.engine_uses = [g4study.EngineUse("meshfem", usage="per_step", produces=["temperature"],
                                           params={"config": str(connection), "workdir": str(workdir)})]
    study.schedule.update(t_start=0.0, t_end=10.0, dt=5.0)
    return study


def kinetics_domain(**params):
    import g4study
    return g4study.Domain(capability="neutronics", method="point_kinetics", where=["Fuel"],
                          params=dict({"rated_power": P0}, **params), why="x")


class TheCompileWiresThePower(unittest.TestCase):

    def test_model_heat_source_reaches_the_engine(self):
        import g4compile
        connection, folder = connection_file()
        plan = g4compile.compile_study(study_of([kinetics_domain()], connection, folder), fuel_spec())
        engine = next(iter(plan.engines.values()))
        into = {(c.src, c.src_port, c.dst_port) for c in plan.model.connections if c.dst == engine.name}
        self.assertIn(("model", "heat_source@Fuel", "heat_source@Fuel"), into, plan.problems)

    def test_two_solvers_of_one_bodys_heat_are_refused_naming_both(self):
        import g4compile
        import g4study
        connection, folder = connection_file()
        heat = g4study.Domain(capability="heat", method="lumped", where=["Fuel"], params={}, why="x")
        plan = g4compile.compile_study(study_of([kinetics_domain(), heat], connection, folder), fuel_spec())
        said = " ".join(str(p) for p in plan.problems)
        # M6's one-writer rule refuses it, in its own words (read at the failing first, 20 Oct 10:08)
        self.assertIn("temperature in Fuel would be written by", said, said)
        self.assertIn("It has one writer; keep one of them", said, said)
        self.assertIn("Conduction on a mesh", said, said)


class OneStartTemperature(unittest.TestCase):
    """Gate's 09:13 condition 4 and 10:04 ruling (4): the stated block's start, the followed body's
    expansion_reference and the region's temperature are one number, or the compile refuses naming all three."""

    def plan(self, reference, region_temperature):
        import g4compile
        sha = hashlib.sha256((ROOT / FEEDBACK).read_bytes()).hexdigest()
        connection, folder = connection_file(follow=["Fuel"], expand_every=1, expansion_reference=reference,
                                             expansion=1.5e-5, youngs_modulus=8.5e10, poisson_ratio=0.35,
                                             executable="ccx")
        domain = kinetics_domain(reactivity_feedback={"path": FEEDBACK, "sha256": sha})
        return g4compile.compile_study(study_of([domain], connection, folder), fuel_spec(region_temperature))

    def test_three_unequal_are_refused_naming_all_three(self):
        said = " ".join(str(p) for p in self.plan(300.0, 296.0).problems)
        for word in ("reactivity_feedback", "expansion_reference", "temperature", "294", "300", "296"):
            self.assertIn(word, said, said)

    def test_three_equal_compile_without_that_refusal(self):
        said = " ".join(str(p) for p in self.plan(294.0, 294.0).problems)
        self.assertNotIn("expansion_reference", said, said)


class ABlockReadsABodyOfTheStudy(unittest.TestCase):
    """Review 37's AK2: the one-start check (g4compile) compares nothing for a block's body that is no body of the
    study, and the run would read that body's temperature at the 293.15 K fallback. The compile refuses it by name,
    naming the body and the file; a block on the study's own Fuel compiles as before."""

    def plan(self, body):
        import g4compile
        folder = Path(tempfile.mkdtemp(prefix="free_run_parts_block_"))
        path = folder / f"reactivity_feedback_{body}.json"
        block = json.loads((ROOT / FEEDBACK).read_text(encoding="utf-8"))
        path.write_text(json.dumps(dict(block, body=body)), encoding="utf-8")
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        connection, work = connection_file()
        domain = kinetics_domain(follow=False, reactivity_feedback={"path": str(path), "sha256": sha})
        plan = g4compile.compile_study(study_of([domain], connection, work), fuel_spec())
        return " ".join(str(p) for p in plan.problems), path

    def test_a_block_naming_another_body_is_refused_at_compile(self):
        said, path = self.plan("Clad")
        self.assertIn("Clad", said, said)
        self.assertIn(path.name, said, said)

    def test_a_block_on_the_fuel_compiles_without_that_refusal(self):
        said, _path = self.plan("Fuel")
        self.assertNotIn("no body of", said, said)


def slab_fingerprint_and_points():
    from g4meshfield import Mesh
    with tempfile.TemporaryDirectory() as folder:
        answer = g4native.solve_meshfem(request(0.0, 5.0, 0.0), transient_options(), Path(folder))
    entry = answer["mesh_fields"]["temperature"]["Slab"]
    mesh = Mesh.from_dict(entry["mesh"])
    print_ = mesh.fingerprint()
    return mesh, [int(print_[i:i + 8], 16) for i in range(0, 24, 8)]


def shape_file(fractions, fingerprint):
    folder = Path(tempfile.mkdtemp(prefix="free_run_parts_shape_"))
    path = folder / "heat_shape.json"
    path.write_text(json.dumps({"fractions": list(fractions), "fingerprint": list(fingerprint),
                                "said": "a test's shape"}), encoding="utf-8")
    return {"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


class TheHeatShape(unittest.TestCase):
    """Gate's ruling (2): a stated per-node shape (path and sha256, carrying the mesh's fingerprint as three integers);
    each step node i is loaded with fraction_i x the scalar heat_source; a differing fingerprint or hash refused by
    name; the shape normalised by fsum of itself to within its derived bound."""

    def test_normalised_by_its_own_sum(self):
        """fraction_i = v_i / fsum(v): each quotient errs by at most eps/2 of itself, so fsum(fractions) - 1 is at most
        n x eps/2 x max_i f_i + the final rounding - judged at 2 eps for these few dozen values (printed)."""
        values = [1.0 + 0.37 * i for i in range(60)]
        fractions = g4native.normalised_shape(values)
        self.assertLessEqual(abs(math.fsum(fractions) - 1.0), 2 * EPS)

    def test_each_node_carries_its_fraction_of_the_power(self):
        mesh, fingerprint = slab_fingerprint_and_points()
        weights = mesh.point_measures()
        fractions = g4native.normalised_shape(weights)         # by volume: the uniform shape, by another door
        options = transient_options(heat_shape=shape_file(fractions, fingerprint))
        with tempfile.TemporaryDirectory() as folder:
            answer = g4native.solve_meshfem(request(0.0, 5.0, 500.0), options, Path(folder))
        expected = 293.25 + 500.0 * 5.0 / (RHO_C * SLAB_VOLUME)
        worst = max(abs(v - expected) for v in answer["state"]["regions"]["Slab"]) / expected
        self.assertLessEqual(worst, 1e-9)

    def test_a_shape_of_another_mesh_is_refused_by_name(self):
        mesh, fingerprint = slab_fingerprint_and_points()
        fractions = g4native.normalised_shape(mesh.point_measures())
        options = transient_options(heat_shape=shape_file(fractions, [0, 0, 0]))
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(Exception, "fingerprint"):
                g4native.solve_meshfem(request(0.0, 5.0, 500.0), options, Path(folder))

    def test_a_shape_of_another_hash_is_refused_by_name(self):
        mesh, fingerprint = slab_fingerprint_and_points()
        stated = shape_file(g4native.normalised_shape(mesh.point_measures()), fingerprint)
        stated["sha256"] = "0" * 64
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(Exception, "sha256"):
                g4native.solve_meshfem(request(0.0, 5.0, 500.0), transient_options(heat_shape=stated), Path(folder))

    def test_a_negative_fraction_is_refused_by_name(self):
        """Review 37's AK5(3): a stated shape was checked for its sum, not its sign; a negative fraction takes heat
        out of a node (one probe step reached -7245 K)."""
        mesh, fingerprint = slab_fingerprint_and_points()
        fractions = list(g4native.normalised_shape(mesh.point_measures()))
        moved = 2.0 * fractions[0]
        fractions[0] -= moved
        fractions[1] += moved
        options = transient_options(heat_shape=shape_file(fractions, fingerprint))
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(Exception, "negative"):
                g4native.solve_meshfem(request(0.0, 5.0, 500.0), options, Path(folder))

    def test_the_log_names_the_shape_it_loaded(self):
        """R5 of the one_clock row: the answer's log names the stated shape the call loaded - its path, its sha256 in
        full, its count and the mesh's fingerprint - one line, so a run's record says which shape heated it."""
        mesh, fingerprint = slab_fingerprint_and_points()
        stated = shape_file(g4native.normalised_shape(mesh.point_measures()), fingerprint)
        with tempfile.TemporaryDirectory() as folder:
            answer = g4native.solve_meshfem(request(0.0, 5.0, 500.0), transient_options(heat_shape=stated), Path(folder))
        said = [line for line in answer["log"] if stated["sha256"] in line]
        self.assertEqual(len(said), 1, answer["log"])
        self.assertIn(stated["path"], said[0])
        self.assertIn(f"{len(mesh.points)} fractions", said[0])
        self.assertIn(mesh.fingerprint(), said[0])


class TheLedgerIsHanded(unittest.TestCase):
    """Gate's ruling (3): the worker HANDS energy_stored@<body> (W averaged over the step) and energy_lost@<body> (W, by
    face_flows under the stated films) as values, through the engine door; and they close against the heat put in.
    A backward-Euler step's rows of K sum to zero, so the step's residual summed over the nodes IS stored + lost - put
    in; g4fem's solve refuses a residual above RESIDUAL_LIMIT (1e-6) x the drive per row, so the closure is bounded by
    n x 1e-6 x max|rhs| - judged there, the actual expected near rounding (printed)."""

    def answer(self):
        options = transient_options(film={"Slab": {"z+": [50.0, 293.25]}})
        req = request(0.0, 5.0, 500.0)
        req["wants"] = list(req["wants"]) + [{"quantity": "energy_stored", "region": "Slab"},
                                             {"quantity": "energy_lost", "region": "Slab"}]
        with tempfile.TemporaryDirectory() as folder:
            return g4native.solve_meshfem(req, options, Path(folder))

    def test_the_two_pass_the_engine_door(self):
        answer = self.answer()
        response = g4engine.Response.from_dict(dict(answer))
        self.assertEqual(response.errors, [], response.errors)
        for quantity in ("energy_stored", "energy_lost"):
            self.assertIn((quantity, "Slab"), response.values)

    def test_stored_and_lost_close_against_the_heat_put_in(self):
        from g4meshfield import Mesh
        answer = self.answer()
        stored = answer["values"]["energy_stored"]["Slab"]
        lost = answer["values"]["energy_lost"]["Slab"]
        mesh = Mesh.from_dict(answer["mesh_fields"]["temperature"]["Slab"]["mesh"])
        shares = mesh.point_measures()
        total = math.fsum(shares)
        # the largest row of the step's right-hand side: C_i T0 / dt + q_i, C_i = rho c m_i, q_i = P m_i / V
        largest = max(RHO_C * m * 293.25 / 5.0 + 500.0 * m / total for m in shares)
        bound = len(shares) * 1e-6 * largest
        print(f"\n     ledger: stored {stored!r} W + lost {lost!r} W - 500 W = {stored + lost - 500.0:.3e} W against "
              f"n x 1e-6 x max|rhs| = {len(shares)} x 1e-6 x {largest:.6g} = {bound:.3e} W")
        self.assertLessEqual(abs(stored + lost - 500.0), bound, f"stored {stored} + lost {lost} vs 500 W")


def run_compiled(study, spec):
    """A study through the REAL doors: resolved by the catalogue, compiled and run (g4studytypes.run_study)."""
    import g4catalog
    import g4studytypes
    study.resolve(g4catalog.SystemView(spec))
    outcome = g4studytypes.run_study(study, spec)
    best = outcome.best()
    if best is None:
        raise AssertionError(f"the study did not run: {outcome.describe()}")
    return best.result


class ACompiledStudyReadsTheEngineTemperature(unittest.TestCase):
    """F6 (the Reviewer's measurement of 20 Oct 10:16; Gate's ruling of 17:02): in a COMPILED study an engine's
    temperature reaches the model through its surrogate, never a wire (g4compile 1344-1352); model.input asks the
    surrogates, and model.temperature must too. Each case through compile_study and the run, the doors M3-7 uses.
    Every sample after the start's is judged (at t0 the first exchange has not answered yet, said)."""

    def kinetics_study(self, engine_use, goal):
        import g4study
        sha = hashlib.sha256((ROOT / FEEDBACK).read_bytes()).hexdigest()
        study = g4study.Study("F6 kinetics")
        study.goals = [goal]
        kinetics = g4study.Domain("neutronics", "point_kinetics", ["Fuel"], params={
            "rated_power": 0.0, "reactivity_external": 0.0, "follow": False,
            "reactivity_feedback": {"path": FEEDBACK, "sha256": sha}}, pinned=True)
        study.domains = [kinetics]
        engine_use.pinned = True
        study.engine_uses = [engine_use]
        study.schedule.update(t_start=0.0, t_end=3.0, dt=1.0)
        return study

    def test_a_an_analytic_engines_temperature_reaches_the_doppler_term(self):
        """The term is S_T (460 - 294) x 1e5 from the same doubles in the same order: 5 eps of it."""
        import g4study
        engine = g4study.EngineUse("analytic", usage="per_step", produces=["temperature"],
                                   params={"formulas": {"temperature": "460.0"}, "where": ["Fuel"]})
        study = self.kinetics_study(engine, g4study.Goal(quantity="neutron_power", where=["Fuel"]))
        result = run_compiled(study, fuel_spec())
        block = json.loads((ROOT / FEEDBACK).read_text(encoding="utf-8"))
        expected = block["sensitivities"]["temperature"][0] * (460.0 - block["start"]["temperature"]) * 1e5
        rho, n = result.series("model.reactivity@Fuel"), result.series("model:Fuel:n")
        for value in rho[1:]:
            self.assertLessEqual(abs(value - expected), 5 * EPS * abs(expected), f"{rho}; expected {expected}")
        self.assertLess(n[-1], n[0], f"n {n}")

    def test_c_a_mesh_field_engines_volume_mean_reaches_the_doppler_term(self):
        """The door M3-7 uses: the meshfem engine answers its temperature as a FIELD only; the app reduces it to its
        volume mean (Response.from_dict) into the surrogate. Heated by the kinetics' own power port (P0 x n), so the
        mean moves; at each sample the published term must be S_T (T_mean - T0) x 1e5 with T_mean the engine's own
        reduced number, recorded beside it - two readers of one number, 5 eps."""
        import g4study
        connection, folder = connection_file()
        engine = g4study.EngineUse("meshfem", usage="per_step", produces=["temperature"],
                                   params={"config": str(connection), "workdir": str(folder)})
        study = self.kinetics_study(engine, g4study.Goal(quantity="temperature", where=["Fuel"],
                                                         reduce="volume_mean"))
        study.domains[0].params["rated_power"] = P0
        result = run_compiled(study, fuel_spec())
        block = json.loads((ROOT / FEEDBACK).read_text(encoding="utf-8"))
        engine_key = next(k for k in result.data if k.endswith("temperature@Fuel") and k.startswith("engine"))
        means, rho = result.series(engine_key), result.series("model.reactivity@Fuel")
        self.assertGreater(max(means), 294.0 + 1e-6, f"{engine_key} {means}: the engine never heated")
        for mean, value in list(zip(means, rho))[1:]:
            expected = block["sensitivities"]["temperature"][0] * (mean - block["start"]["temperature"]) * 1e5
            self.assertLessEqual(abs(value - expected), 5 * EPS * abs(expected) + 1e-300,
                                 f"rho {rho}; means {means}")

    def test_b_corrosion_reads_the_engines_temperature(self):
        """The Reviewer's case in the tree: an iron box, an analytic engine at 800 K, corrosion.parabolic; the rate
        recorded at each sample against kp / (2x + kp/k_lin) at 800 K with x the recorded state, by the domain's own
        expression in the same order - 8 eps of it (two exps, two products, two quotients, a sum)."""
        import g4matter
        import g4molecule
        import g4study
        cfg = g4gen.default_config()
        cfg["volumes"] = [{"name": "Body", "shape": "box", "mother": "World", "unit": "cm",
                           "params": {"half_x": 1, "half_y": 1, "half_z": 1}, "pos": {"x": 0, "y": 0, "z": 0},
                           "pos_unit": "cm", "material": "G4_WATER", "sensitive": True}]
        spec = g4regions.SystemSpec.from_config(cfg)
        spec.regions["Body"].mixture = g4molecule.Mixture([(g4molecule.lookup("Fe"), 1)], density=7.8)
        study = g4study.Study("F6 corrosion")
        study.goals = [g4study.Goal(quantity="corrosion_rate", where=["Body"])]
        engine = g4study.EngineUse("analytic", usage="per_step", produces=["temperature"],
                                   params={"formulas": {"temperature": "800.0"}, "where": ["Body"]})
        engine.pinned = True
        study.engine_uses = [engine]
        study.domains = [g4study.Domain("corrosion", "parabolic", ["Body"], pinned=True)]
        study.schedule.update(t_end=100, dt=10)
        result = run_compiled(study, spec)
        rate = result.series("model.corrosion_rate@Body")
        x = result.series(next(k for k in result.data if "oxide_thickness" in k and "Body" in k))
        gas, temperature = g4matter.GAS_CONSTANT, 800.0
        kp = 1e-6 * math.exp(-140e3 / (gas * temperature))
        k_linear = 1e-3 * math.exp(-140e3 / (gas * temperature))
        for i in range(1, len(rate)):
            expected = kp / (2.0 * max(x[i], 0.0) + kp / k_linear)
            self.assertLessEqual(abs(rate[i] - expected), 8 * EPS * expected,
                                 f"sample {i}: {rate[i]!r} vs {expected!r}")


class AMeshFieldHeatSourceSteps(unittest.TestCase):
    """F7 (Gate's reading of 17:02): a transient g4fem call handed its heat as a MESH FIELD on its own mesh steps, its
    start read from the carried state - the field's sum no longer rebinding the carried regions' name."""

    def test_a_transient_step_takes_a_heat_field(self):
        from g4meshfield import Mesh
        with tempfile.TemporaryDirectory() as folder:
            first = g4native.solve_meshfem(request(0.0, 5.0, 0.0), transient_options(), Path(folder))
        mesh = Mesh.from_dict(first["mesh_fields"]["temperature"]["Slab"]["mesh"])
        shares = mesh.point_measures()
        total = math.fsum(shares)
        heat = MeshField(mesh, [500.0 * m / total for m in shares], "total", "point", body="Slab")
        asked = request(0.0, 5.0, 500.0)
        asked["meshes"] = {"Slab": mesh.to_dict()}
        asked["mesh_fields"] = {"heat_source": {"Slab": heat.to_dict()}}
        with tempfile.TemporaryDirectory() as folder:
            answer = g4native.solve_meshfem(asked, transient_options(), Path(folder))
        expected = 293.25 + 500.0 * 5.0 / (RHO_C * SLAB_VOLUME)
        worst = max(abs(v - expected) for v in answer["state"]["regions"]["Slab"]) / expected
        self.assertLessEqual(worst, 1e-9)


class TheDensityIsTheRequestsUnit(unittest.TestCase):
    """F8 (found by the compiled test (c), 20 Oct 17:04; Gate's ruling of 17:06): the request's density is g/cm3 (the
    mixture's effective_density; OpenMC's set_density("g/cm3", ...)), and the transient step's rho c is kg/m3 x J/kg/K.

    A compiled study's first answer - adiabatic, the kinetics' power P0 at n = 1 over the first second dt - rises in
    its volume mean by P0 dt / (rho c V) with rho = 1000 x the mixture's g/cm3 and V the mesh's own volume (the sum of
    its point measures, the weights the mean is taken with). DERIVED: backward Euler's rows are C (u1 - u0)/dt + K u1 =
    F; with no film and no held state K's columns sum to zero and C's (lumped or consistent) to rho c w_j, so summed
    over the rows rho c sum_j w_j (u1_j - u0_j) = dt (P0 + sum_i r_i), r the solve's residual. g4fem refuses a solve
    whose residual exceeds RESIDUAL_LIMIT x max|rhs| (_solved), so |sum r| <= n RESIDUAL_LIMIT max|rhs|, and
    max|rhs| <= rho c max(w) T0 / dt + P0 (no node's load exceeds the whole). The rounding beside it - the right-hand
    side's (4 eps of rho c V T0 / dt + P0) and the mean's subtraction (4 eps of T_mean / rise) - is added as it is."""

    def test_the_first_rise_is_p0_dt_over_rho_c_v(self):
        import g4study
        import g4wire
        from g4meshfield import Mesh
        connection, folder = connection_file()
        engine = g4study.EngineUse("meshfem", usage="per_step", produces=["temperature"],
                                   params={"config": str(connection), "workdir": str(folder)})
        case = ACompiledStudyReadsTheEngineTemperature()
        study = case.kinetics_study(engine, g4study.Goal(quantity="temperature", where=["Fuel"],
                                                         reduce="volume_mean"))
        study.domains[0].params["rated_power"] = P0
        spec = fuel_spec()
        density = spec.regions["Fuel"].mixture.effective_density()            # g/cm3
        result = run_compiled(study, spec)
        engine_key = next(k for k in result.data if k.endswith("temperature@Fuel") and k.startswith("engine"))
        first = result.series(engine_key)[0]
        answered = min(folder.glob("meshfem_*/response.json"), key=lambda p: p.stat().st_mtime)
        answer = g4wire.hydrate(json.loads(answered.read_text(encoding="utf-8")), answered.parent)
        field = answer["mesh_fields"]["temperature"]["Fuel"]
        weights = Mesh.from_dict(field["mesh"]).point_measures()
        volume = math.fsum(weights)
        mean = math.fsum(v * w for v, w in zip(field["values"], weights)) / volume
        self.assertEqual(mean, first, f"{answered}: not the first answer the study recorded")
        start, dt, rho_c = 294.0, 1.0, 1000.0 * density * 142.0
        rise, expected = first - start, P0 * dt / (rho_c * volume)
        rhs_max = rho_c * max(weights) * start / dt + P0
        bound = (len(weights) * g4fem.RESIDUAL_LIMIT * rhs_max / P0
                 + 4 * EPS * (1 + rho_c * volume * start / (P0 * dt)) + 4 * EPS * first / abs(expected))
        print(f"\n     F8: density {density!r} g/cm3, rho c {rho_c!r}; V {volume!r} m3 ({len(weights)} states); first rise "
              f"{rise!r} K against P0 dt / (rho c V) = {expected!r} K; bound {bound:.3e} relative (derived)")
        self.assertLessEqual(abs(rise - expected) / expected, bound)


class TheSavedRunSaysWhenItsTransientSamplesAre(unittest.TestCase):
    """Review 37's AK1 (Gate's ruling 175aad9f, route (a)): a per_step engine is called over [t, t + dt] and the run
    records its answer at the step's start (g4system's zero-order hold), which is right for an engine that answers a
    steady state for the step's inputs. A TRANSIENT engine answers its state at the step's END, so its sample at t
    holds its state at t + dt, and its last two samples are equal. The saved run says so in its own messages, naming
    the engine, so a reader of the saved file reads its times one step later. The times are not moved: recording at
    t1 is route (b), carried to stage 9."""

    def saved(self, coupling_time):
        import g4catalog
        import g4runfile
        import g4study
        import g4studytypes
        connection, folder = connection_file()
        engine = g4study.EngineUse("meshfem", usage="per_step", produces=["temperature"],
                                   params={"config": str(connection), "workdir": str(folder)})
        study = ACompiledStudyReadsTheEngineTemperature().kinetics_study(
            engine, g4study.Goal(quantity="temperature", where=["Fuel"], reduce="volume_mean"))
        study.domains[0].params["rated_power"] = P0
        study.schedule.update(coupling_time=coupling_time)
        spec = fuel_spec()
        study.resolve(g4catalog.SystemView(spec))
        run = g4studytypes.run_study(study, spec).best()
        self.assertIsNotNone(run)
        key = next(k for k in run.result.data if k.startswith("engine") and k.endswith("temperature@Fuel"))
        saved = Path(tempfile.mkdtemp(prefix="free_run_parts_saved_")) / "run"
        g4runfile.save(run.plan, run.result, str(saved))
        return key, g4runfile.load(str(saved))

    def test_a_saved_transient_run_names_the_offset(self):
        """Under coupling_time 'start' (the default) and 'end' alike - 'end' re-solves each step until its answer
        and the state it reaches agree, and still records that answer at the step's start (Gate's condition,
        probed in m3/review37/probe/PROBE_AK1_COUPLING.txt): the t 0 sample is the state after the first step, not
        the start's 294 K, the last two samples are equal, and the saved run says so, once."""
        for coupling_time in ("start", "end"):
            with self.subTest(coupling_time=coupling_time):
                key, reopened = self.saved(coupling_time)
                series = list(reopened.series(key))
                self.assertGreater(series[0], 294.0)
                self.assertEqual(series[-1], series[-2])
                said = [m for m in reopened.messages if key.split(".")[0] in m and "t + dt" in m]
                self.assertEqual(len(said), 1, reopened.messages)
                self.assertIn("last two samples", said[0])


LID = {"name": "Lid", "shape": "box", "unit": "m", "mother": "World",
       "params": {"half_x": 0.02, "half_y": 0.02, "half_z": 0.005}, "pos": {"x": 0.0, "y": 0.0, "z": 0.01},
       "pos_unit": "m"}
SLAB_LID = {"name": "Lid|Slab", "between": ["Lid", "Slab"],
            "faces": [{"type": "Plane", "area": 0.0016, "centre": [0.0, 0.0, 0.005],
                       "box": [-0.0200001, -0.0200001, 0.0049999, 0.0200001, 0.0200001, 0.0050001]}]}


class AFaceSharedWithABodyNotSolvedIsSaidAsItIs(unittest.TestCase):
    """Stage 8, M3-6 (Gate's ruling (A) of 17:48): a primitive's faces are named by its shape, so a stated interface's
    name is no face of its mesh; a condition on the body's OWN face there applies, and the log says what is true -
    never "insulated" for a face its own film covers."""

    def solve(self, film, loss=None):
        import g4engine
        from test_meshfem_transient import SLAB, SLAB_VOLUME
        asked = g4engine.Request([("temperature", "Slab"), ("energy_lost", "Slab")],
                                 [g4engine.RegionSnapshot("Slab", SLAB_VOLUME, 17340.0 * SLAB_VOLUME, 17.34, 293.25)],
                                 geometry={"volumes": [dict(SLAB), dict(LID)], "interfaces": [SLAB_LID]}).to_dict()
        asked.update({"t0": 0.0, "t1": 5.0, "state": None, "inputs": {"heat_source": {"Slab": 0.0}}})
        stated = {"film": {"z+": [film[0], film[1]]}} if film else {}
        if loss is not None:
            stated["loss"] = loss
        options = transient_options(**stated)
        with tempfile.TemporaryDirectory() as folder:
            return g4native.solve_meshfem(asked, options, Path(folder))

    def test_a_film_on_its_own_face_there_is_applied_and_said(self):
        h, outside, start, area = 10.0, 193.25, 293.25, 0.0016
        answer = self.solve((h, outside))
        lost = answer["values"]["energy_lost"]["Slab"]
        field = answer["state"]["regions"]["Slab"]
        departure = max(abs(v - start) for v in field)
        entries = 18 * len(field)                   # at most 9 film entries per triangle, at most 2 triangles a node
        bound = h * area * departure + entries * EPS * h * area * (abs(start - outside) + departure)
        expected = h * area * (start - outside)
        print(f"\n     the film on z+: lost {lost!r} W against h A (T0 - T_amb) = {expected!r} W; bound {bound:.3e} W "
              f"(h A x the field's departure {departure:.3e} K, measured, + the sums' rounding)")
        self.assertLessEqual(abs(lost - expected), bound)
        said = [line for line in answer["log"] if "Lid|Slab" in line]
        self.assertTrue(said, answer["log"])
        self.assertFalse(any("insulated" in line for line in said), said)

    def test_with_no_film_the_name_is_said_to_be_no_face(self):
        answer = self.solve(None)
        self.assertEqual(answer["values"]["energy_lost"]["Slab"], 0.0)
        said = [line for line in answer["log"] if "Lid|Slab" in line]
        self.assertTrue(any("is not a named face of Slab's mesh" in line
                            and "nothing is held or exchanged under that name" in line for line in said),
                        answer["log"])

    def test_a_mixed_loss_is_refused_on_the_notes_path_in_the_workers_words(self):
        # one stated key, one reading (Gate's ruling of 23:21, 4(b)): the note reads a loss by loss_by_body, as
        # films_for does - its refusal of a mixed map is films_for's to the letter, raised on the note's path, which
        # runs first, so the two readings cannot drift apart
        import traceback
        one = {"watts": 1.0, "at": 300.0, "surroundings": 200.0, "faces": ["z+"]}
        mixed = dict(one, Slab=dict(one))
        # caught by hand: assertRaises keeps the exception WITHOUT its traceback (unittest's _AssertRaisesContext)
        try:
            self.solve(None, loss=mixed)
        except ValueError as error:
            refused, frames = str(error), [frame.name for frame in traceback.extract_tb(error.__traceback__)]
        else:
            self.fail("a loss mixing per-body entries with one body's watts was not refused")
        with self.assertRaises(ValueError) as worker:
            g4native.films_for({"loss": mixed}, "Slab", None)
        self.assertEqual(refused, str(worker.exception))
        self.assertIn("solve_meshfem", frames)
        self.assertIn("loss_by_body", frames)
        self.assertNotIn("films_for", frames)


# -- M3-7: the shipped free run (M3_7_STATEMENT.md section 1; Gate's ruling of 22 Oct 01:40, QA) -----------------------
FREE_RUN = "examples/engines/krusty_free_run_study.json"
FREE_RUN_CONNECTION = "examples/engines/krusty/meshfem_free_run.json"
FREE_RUN_FEEDBACK = "examples/engines/krusty/reactivity_feedback_free_run.json"
FREE_RUN_KINETICS = "examples/engines/krusty/kinetics_groups.json"
SHIPPED_SHAPE = "examples/engines/krusty/heat_shape.json"
SHAPE_OF_RECORD = "ab181cadb4f70e08197868666bd23afa00d19766ca3010e7a090155a9084c454"
KINETICS_OF_RECORD = "f3e0f9a43225f7d6291ef8b5c7b7ee9e75aa3a360924cde01c1a9f3f107c48d2"   # run 0's table, c1c3c08
FEEDBACK_OF_RECORD = "426dc30d7e67aa0c661595fb9756029a90c815280f61d577de082beddd206862"
T0_FREE_RUN = 293.25                                            # M3-0 B, M3-A3 (Grove's 20.1 C)
# run_arithmetic_m3_7.txt sections 2-4: [K, J/kg/K], [K, W/m/K], /K
C_RECORD = [[288.15, 137.772477], [293.15, 138.03196], [323.15, 139.60975], [373.15, 142.0], [473.15, 147.0],
            [573.15, 154.0], [673.15, 161.0], [773.15, 169.0], [873.15, 175.0], [973.15, 181.0], [1073.15, 189.0],
            [1173.15, 201.0], [1273.15, 208.0]]
K_RECORD = [[288.15, 11.18125], [293.15, 11.3], [373.15, 13.2], [473.15, 17.1], [573.15, 20.3], [673.15, 23.7],
            [773.15, 27.6], [873.15, 31.9], [973.15, 35.4], [1073.15, 37.5]]
ALPHA_RECORD = 12.07e-6


def file_sha256(relative):
    return hashlib.sha256((ROOT / relative).read_bytes()).hexdigest()


class TheShippedFreeRun(unittest.TestCase):
    """M3-7: krusty_free_run_study.json IS the run of record - point kinetics on Fuel (P0 1 W, 15.7 cents in the
    paper's beta) fed KRUSTY's own six groups by a table of OpenMC's answer, and a transient meshfem engine on the cut
    fuel; one start at 293.25 K in the three places; the connection's tables the arithmetic's; the shape of record
    shipped byte for byte; the block of record re-referenced to T0 and nothing else changed."""

    def study(self):
        import g4study
        return g4study.Study.load(str(ROOT / FREE_RUN))

    def test_the_shape_of_record_ships_byte_for_byte(self):
        self.assertEqual(file_sha256(SHIPPED_SHAPE), SHAPE_OF_RECORD)

    def test_the_kinetics_table_of_record_ships_byte_for_byte(self):
        """Review 37's AK4: the table sets the period, and the study names it by path alone (its use takes no
        sha256 - the door is carried to stage 9), so the bytes of record are pinned here, as the shape's and the
        block's are."""
        self.assertEqual(file_sha256(FREE_RUN_KINETICS), KINETICS_OF_RECORD)

    def test_the_block_is_the_block_of_record_re_referenced_to_t0(self):
        self.assertEqual(file_sha256(FEEDBACK), FEEDBACK_OF_RECORD)
        parent = json.loads((ROOT / FEEDBACK).read_text(encoding="utf-8"))
        block = json.loads((ROOT / FREE_RUN_FEEDBACK).read_text(encoding="utf-8"))
        self.assertEqual(block["start"]["temperature"], T0_FREE_RUN)
        for key in ("rmax", "rmin", "half_z"):
            self.assertEqual(block["start"][key], parent["start"][key])
        for key in ("body", "unit", "sensitivities", "range", "units", "source"):
            self.assertEqual(block[key], parent[key], key)
        self.assertEqual(sorted(block), sorted(parent))
        self.assertIn(FEEDBACK_OF_RECORD, block["said"])

    def test_the_connection_states_the_arithmetic(self):
        stated = json.loads((ROOT / FREE_RUN_CONNECTION).read_text(encoding="utf-8"))
        expected = {"mesh_size": 0.005, "backend": "g4fem", "transient": True, "carry_state": True,
                    "where": ["Fuel"], "follow": ["Fuel"], "expand_every": 2, "expansion_reference": T0_FREE_RUN,
                    "expansion": ALPHA_RECORD, "youngs_modulus": 8.5e10, "poisson_ratio": 0.35,
                    "specific_heat": C_RECORD, "conductivity": K_RECORD,
                    "loss": {"watts": 30.0, "at": 473.15, "surroundings": T0_FREE_RUN,
                             "faces": ["outer", "z-", "z+"]},
                    "heat_shape": {"path": SHIPPED_SHAPE, "sha256": SHAPE_OF_RECORD}}
        for key, value in expected.items():
            self.assertEqual(stated.get(key), value, key)

    def test_the_study_states_the_run_of_record(self):
        study = self.study()
        self.assertEqual([(d.method, d.where) for d in study.domains], [("point_kinetics", ["Fuel"])])
        params = study.domains[0].params
        self.assertEqual(params["rated_power"], 1.0)
        self.assertEqual(params["reactivity_external"], 0.157 * 0.0065)
        self.assertEqual(params["reactivity_feedback"],
                         {"path": FREE_RUN_FEEDBACK, "sha256": file_sha256(FREE_RUN_FEEDBACK)})
        uses = {(u.engine, u.usage): u.params for u in study.engine_uses}
        self.assertEqual(uses[("openmc", "precompute")], {"path": FREE_RUN_KINETICS})
        self.assertEqual(uses[("meshfem", "per_step")]["config"], FREE_RUN_CONNECTION)
        self.assertEqual(len(uses), 2)
        self.assertEqual((study.schedule["t_start"], study.schedule["t_end"], study.schedule["dt"]),
                         (0.0, 3600.0, 5.0))
        self.assertEqual(study.spec().regions["Fuel"].temperature, T0_FREE_RUN)
        self.assertEqual({(g.quantity, tuple(g.where), g.reduce) for g in study.goals},
                         {("temperature", ("Fuel",), "max"), ("temperature", ("Fuel",), "volume_mean")})

    def test_it_compiles_to_one_kinetics_a_table_and_meshfem(self):
        import g4catalog
        import g4compile
        study = self.study()
        folder = Path(tempfile.mkdtemp(prefix="free_run_shipped_"))
        scratch = folder / "kinetics_groups.json"         # run 0's answer does not exist yet: a scratch table
        scratch.write_text(json.dumps({"values": {"beta_eff": {"Fuel": 0.0068}},
                                       "coefficients": {"beta_groups": [0.0002, 0.0011, 0.001, 0.0022, 0.001, 0.0003],
                                                        "lambda_groups": [0.013, 0.032, 0.12, 0.31, 0.86, 2.9],
                                                        "generation_time": 5.0e-6}}), encoding="utf-8")
        for use in study.engine_uses:
            if use.engine == "openmc":
                use.params["path"] = str(scratch)
            else:
                use.params["workdir"] = str(folder)
        spec = study.spec()
        study.resolve(g4catalog.SystemView(spec))
        plan = g4compile.compile_study(study, spec)
        self.assertEqual(plan.problems, [], plan.problems)
        coupled = plan.model.blocks["model"]
        coupled.configure()
        self.assertEqual([(type(d).__name__, [r.name for r in d.regions(coupled)]) for d in coupled.domains],
                         [("PointKinetics", ["Fuel"])])
        self.assertEqual(sorted(plan.engines), ["engine:meshfem:per_step", "engine:openmc:precompute"])


if __name__ == "__main__":
    print("THE FREE RUN'S PARTS: STATED PROPERTIES, THE VOLUME MEAN, ONE START TEMPERATURE")
    unittest.main(verbosity=1)
