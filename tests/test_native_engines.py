"""Native file formats and failure semantics; fake solver output is labelled as such."""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import g4native as n
import g4engine as e
import g4compile
import g4study
import g4domain
from test_domain_accuracy import specimen


def request(wants=(("stress_vm", "Body"),)):
    return e.Request(wants, [e.RegionSnapshot("Body", 1, 1000, 1, 300)],
                     geometry={"volumes": [{"name": "Body"}]}).to_dict()


def frd_block(name, rows):
    """A nodal result block as CalculiX writes it: fixed width, long format."""
    lines = ["  100CL  101 1.000000000           4                     0    1           1",
             f" -4  {name:<8}{len(next(iter(rows.values()))):>4}    1"]
    lines += [" -1" + f"{node:10d}" + "".join(f"{v:12.5E}" for v in values)
              for node, values in rows.items()]
    return "\n".join(lines + [" -3"])


# Fake solver output, labelled as such: one tetrahedron, its stresses written
# twice, and only the second is the state the solve ended in.
FRD = "\n".join([
    "    1C", "    2C                             4                                     1",
    " -1         1 0.00000E+00 0.00000E+00 0.00000E+00", " -3",
    frd_block("STRESS", {n: [1.0, 0, 0, 0, 0, 0] for n in (1, 2, 3, 4)}),
    frd_block("STRESS", {1: [100.0, 0, 0, 0, 0, 0], 2: [0, 0, 0, 10.0, 0, 0],
                         3: [-100.0, -100.0, -100.0, 0, 0, 0], 4: [0, 0, 0, 0, 0, 0]}),
    frd_block("DISP", {1: [0, 0, 0], 2: [3e-3, 4e-3, 0], 3: [0, 0, 0], 4: [0, 0, 0]}),
    " 9999"])

DECK = """*NODE, NSET=NALL
1, 0, 0, 0
2, 1, 0, 0
3, 0, 1, 0
4, 0, 0, 1
*ELEMENT, TYPE=C3D4, ELSET=BODY
1, 1, 2, 3, 4
*STEP
*STATIC
*TEMPERATURE
NALL, {{temperature:Body}}
*END STEP
"""


class NativeContracts(unittest.TestCase):
    def test_docker_mounts_only_run_directory_writable(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source, output = root / "reference", root / "run"
            source.mkdir()
            output.mkdir()
            adapter = n.OpenFOAMAdapter("foam")
            options = {"docker": "docker", "image": "official-test-image:version", "case": str(source),
                       "foam_bashrc": "/opt/openfoam/etc/bashrc"}
            argv, mapped = adapter.docker_command(options, output, "test-invocation")
            mounts = [argv[i+1] for i, v in enumerate(argv) if v == "--mount"]
            self.assertEqual(sum(not m.endswith(",readonly") for m in mounts), 1)
            self.assertIn("--network", argv)
            self.assertEqual(argv[argv.index("--network")+1], "none")
            self.assertEqual(mapped["case"], "/reference_case")
            script = argv[-1]
            self.assertIn("/opt/openfoam/etc/bashrc", script)
            self.assertIn("/app/g4native.py", script)
            self.assertEqual(options["case"], str(source))

    def test_method_ownership_does_not_leak_between_chemistry_backends(self):
        study = g4study.Study()
        owners = {}
        study._claim(owners, g4study.Domain("chemistry", "kinetics", ["Body"]))
        self.assertIn(("moles", "Body"), owners)
        self.assertNotIn(("temperature", "Body"), owners)
        owners = {}
        study._claim(owners, g4study.Domain("chemistry", "cantera", ["Body"]))
        self.assertIn(("temperature", "Body"), owners)

    def test_engine_only_study_and_reference_method_compile(self):
        study = g4study.Study("external heat")
        study.engine_uses = [g4study.EngineUse("fem", produces=["temperature"],
                                              params={"formulas": {"temperature": "300"}})]
        study.schedule.update(t_end=1, dt=.5)
        for domains in ([], [g4study.Domain("heat", "fem", ["Body"])]):
            study.domains = domains
            plan = g4compile.compile_study(study, specimen())
            self.assertTrue(plan.ready(), plan.problems)
            result = plan.run()
            block = next(iter(plan.engines.values()))
            self.assertEqual(result.final(block.name + ".temperature@Body"), 300)

    def test_reference_engine_temperature_drives_internal_domain(self):
        class Probe(g4domain.Domain):
            CAPABILITY, METHOD = "test", "probe"
            PROVIDES = ("integral",)
            REQUIRES = ("temperature",)
            def claim(self, model):
                model.claim(self, "integral", "Body", ["integral"], [0])
            def derivatives(self, model, t, y, dy, u):
                dy[model.find("integral", "Body")] += model.temperature(y, "Body")
        study = g4study.Study("external temperature coupling")
        study.domains = [g4study.Domain("heat", "fem", ["Body"]), g4study.Domain("test", "probe", ["Body"])]
        study.engine_uses = [g4study.EngineUse("fem", produces=["temperature"],
                                              params={"formulas": {"temperature": "350"}})]
        study.couplings = [g4study.Coupling("temperature", "domain:heat", "domain:test", "Body", "macro")]
        study.schedule.update(t_end=1, dt=.5)
        with patch.dict(g4domain.DOMAINS, {"test.probe": Probe}):
            plan = g4compile.compile_study(study, specimen())
            self.assertTrue(plan.ready(), plan.problems)
            self.assertAlmostEqual(plan.run().final("model:Body:integral"), 350, delta=1e-5)

    def test_openmc_native_normalization_and_temperature_feedback(self):
        class Array(list):
            def flatten(self):
                return self
        class Tally:
            def get_values(self, scores, value):
                return Array([10 if value == "mean" else 2])
        class Material:
            def get_nuclides(self): return ["H1"]
            def remove_nuclide(self, name): pass
            def add_nuclide(self, *args): pass
            def set_density(self, units, density): self.density = (units, density)
        material = Material()
        cell = SimpleNamespace(fill=material, temperature=100)
        model = SimpleNamespace(
            materials=SimpleNamespace(), settings=SimpleNamespace(batches=20),
            geometry=SimpleNamespace(get_all_materials=lambda: {1: material},
                                     get_all_cells=lambda: {1: cell}),
            export_to_model_xml=lambda path: path.write_text("mock OpenMC model"))
        class StatePoint:
            run_mode = "eigenvalue"
            keff = SimpleNamespace(nominal_value=1.01, std_dev=.001)
            def __init__(self, path): pass
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def get_tally(self, id): return Tally()
        fake = SimpleNamespace(Model=SimpleNamespace(from_model_xml=lambda path: model), StatePoint=StatePoint)
        wanted = (("k_eff", None), ("neutron_flux", "Body"), ("heat_source", "Body"), ("power_density", "Body"))
        options = {"model": "case.xml", "source_rate": 1e6, "regions": {"Body": {
            "material_id": 1, "nuclides": {"H1": 1},
            "tallies": {"neutron_flux": 1, "heat_source": 2, "power_density": 2}}}}
        with tempfile.TemporaryDirectory() as d:
            with patch.dict(sys.modules, {"openmc": fake}), patch.object(n, "run_command", lambda argv, cwd, timeout: (cwd / "statepoint.20.h5").touch()):
                out = n.solve_openmc(request(wanted), options, Path(d))
        self.assertEqual(out["values"]["k_eff"], 1.01)
        self.assertEqual(out["values"]["neutron_flux"]["Body"], 10)
        self.assertAlmostEqual(out["values"]["heat_source"]["Body"], 1.602176634e-12, delta=1e-25)
        self.assertEqual(out["values"]["power_density"]["Body"], out["values"]["heat_source"]["Body"])
        self.assertEqual(out["coefficients"]["monte_carlo_std_dev"]["neutron_flux"]["Body"], 2)
        self.assertEqual(cell.temperature, 300)
        self.assertEqual(material.density, ("g/cm3", 1))

    def test_registry_and_compiler_keep_explicit_overrides(self):
        for kind in ("cantera", "openmc", "fem", "cfd"):
            adapter, error = g4compile._adapter_for(g4study.EngineUse(kind), None, None)
            self.assertIsNone(error)
            self.assertIsInstance(adapter, n.NativeAdapter)
            use = g4study.EngineUse(kind, params={"command": "existing-command"})
            self.assertIsInstance(g4compile._adapter_for(use, None, None)[0], e.CommandAdapter)

    def test_config_paths_and_explicit_overrides(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d, "connection.json")
            path.write_text(json.dumps({"case": "body.inp", "python": "custom-python", "timeout": 42}))
            adapter = n.CalculixAdapter("ccx", {"config": str(path), "timeout": 20})
            options = adapter.options()
            self.assertEqual(options["python"], "custom-python")
            self.assertEqual(options["timeout"], 20)
            self.assertEqual(options["case"], str(Path(d, "body.inp")))

    def test_template_missing_input_and_nonfinite_fail(self):
        self.assertEqual(n.render("T={{temperature:Body}} t={{t1}}", request()), "T=300 t=0")
        with self.assertRaisesRegex(ValueError, "missing input"):
            n.render("{{pressure:Body}}", request())
        bad = request()
        bad["regions"][0]["temperature"] = float("nan")
        with self.assertRaises(ValueError):
            n.render("{{temperature:Body}}", bad)

    def test_case_paths_cannot_escape(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                n.inside(d, "../outside")

    def test_ccx_tensor_conversion_and_latest_step(self):
        blocks = n.read_frd(FRD)
        stress = blocks["STRESS"]
        self.assertAlmostEqual(n.von_mises(stress[1]), 100)
        self.assertAlmostEqual(n.von_mises(stress[2]), 10*3**.5)
        self.assertAlmostEqual(n.von_mises(stress[3]), 0)      # hydrostatic, and negative
        self.assertAlmostEqual(n.equivalent_strain([.001, -.0005, -.0005, 0, 0, 0]), .001)
        self.assertEqual(stress[4], [0.0] * 6, "an older block of the same name was kept")

    def test_ccx_native_deck_and_output_contract(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            deck = folder / "source.inp"
            deck.write_text(DECK)
            options = {"case": str(deck), "origin": {"Body": [0, 0, 0]}, "outputs": {
                "stress_vm": {"Body": {"set": "BODY", "scale": 1e6}},
                "displacement": {"Body": {"set": "BODY", "scale": 1}}}}
            def fake(argv, cwd, timeout):
                self.assertEqual(argv, ["ccx", "-i", "job"])
                (cwd / "job.frd").write_text(FRD)
                return "Job finished"
            with patch.object(n, "run_command", fake):
                out = n.solve_calculix(request((("stress_vm", "Body"), ("displacement", "Body"))), options, folder)
            ran = (folder / "job.inp").read_text()
            self.assertIn("NALL, 300", ran)
            self.assertLess(ran.index("*NODE FILE\nU"), ran.index("*END STEP"))
            self.assertLess(ran.index("*EL FILE\nS"), ran.index("*END STEP"))
            self.assertEqual(out["values"], {}, "a bridge that reduces is what stage 4 removed")
            stress = out["mesh_fields"]["stress_vm"]["Body"]["values"]
            self.assertEqual(stress[0], 1e8)
            self.assertAlmostEqual(max(out["mesh_fields"]["displacement"]["Body"]["values"]), .005)
            answer = e.Response.from_dict(dict(out, protocol="g4exchange/1"))
            self.assertFalse(answer.errors, answer.errors)
            # The number beside the field is the field's mean, made on arrival.
            self.assertAlmostEqual(answer.values[("stress_vm", "Body")],
                                   sum(stress) / 4)

    def test_openfoam_final_sample_units_and_no_stale_output(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source, dest = root / "case", root / "run"
            dest.mkdir()
            for name in ("0", "constant", "system"):
                (source / name).mkdir(parents=True)
            (source / "0" / "T").write_text("{{temperature:Body}}")
            (source / "postProcessing").mkdir()
            (source / "postProcessing" / "p.dat").write_text("10 999999")
            options = {"case": str(source), "templates": ["0/T"], "end_time": 2,
                       "commands": [["simpleFoam"]], "outputs": {
                           "pressure": {"Body": {"file": "postProcessing/p.dat", "column": 1, "scale": 1000}}}}
            def fake(argv, cwd, timeout):
                self.assertFalse((cwd / "postProcessing").exists())
                (cwd / "postProcessing").mkdir()
                (cwd / "postProcessing" / "p.dat").write_text("# time pressure\n1 3\n2 4\n")
            with patch.object(n, "run_command", fake):
                out = n.solve_openfoam(request((("pressure", "Body"),)), options, dest)
            self.assertEqual(out["values"]["pressure"]["Body"], 4000)
            self.assertEqual((dest / "0" / "T").read_text(), "300")

    def test_geometry_and_composition_drift_rejected(self):
        adapter = n.OpenMCAdapter("mc", {"fixed_geometry": True})
        adapter._geometry = json.dumps({"old": 1}, sort_keys=True)
        answer = adapter.evaluate(e.Request([], [], geometry={"new": 1}))
        self.assertIn("geometry changed", answer.errors[0])

    def test_worker_reports_errors_as_protocol_response(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d, "request.json")
            path.write_text(json.dumps({"engine": "calculix", "options": {}, "request": request()}))
            n.main(path)
            result = e.Response.from_dict(json.loads(Path(d, "response.json").read_text()))
            self.assertTrue(result.errors)


class WSLRuntime(unittest.TestCase):
    """
    The third place a worker can run, checked without needing a distribution.

    Everything here is about the command that would be issued and the paths
    inside it. Whether Linux answers is a property of the machine; whether the
    right question is asked is a property of this code.
    """

    def test_a_windows_path_becomes_a_mount_path(self):
        self.assertEqual(n.wsl_path(r"C:\Users\x\model.xml"), "/mnt/c/Users/x/model.xml")
        self.assertEqual(n.wsl_path(r"D:\a\b"), "/mnt/d/a/b")

    def test_a_path_wsl_cannot_reach_is_refused_not_guessed(self):
        for path in (r"\\server\share\model.xml", r"\\?\C:\x"):
            with self.assertRaises(ValueError):
                n.wsl_path(path)

    def test_the_worker_runs_the_same_script_on_the_other_side(self):
        with tempfile.TemporaryDirectory() as d:
            argv, mapped = n.OpenMCAdapter("x").wsl_command(
                {"runtime": "wsl", "distribution": "Ubuntu-24.04"}, Path(d))
            self.assertIn("-d", argv)
            self.assertEqual(argv[argv.index("-d") + 1], "Ubuntu-24.04")
            self.assertEqual(argv[-2], n.wsl_path(Path(n.__file__).resolve()))
            self.assertEqual(argv[-1], n.wsl_path(Path(d) / "request.json"))
            self.assertEqual(mapped["workdir"], n.wsl_path(Path(d)))
            self.assertTrue(argv[-1].startswith("/mnt/"))

    def test_reference_paths_are_translated_not_mounted(self):
        """WSL sees the same disk, so a reference is a path, not a bind."""
        with tempfile.TemporaryDirectory() as d:
            model = Path(d, "model.xml")
            model.write_text("<model/>", encoding="utf-8")
            _argv, mapped = n.OpenMCAdapter("x").wsl_command(
                {"runtime": "wsl", "model": str(model)}, Path(d))
            self.assertEqual(mapped["model"], n.wsl_path(model))
            self.assertNotIn("/reference_model", mapped["model"])

    def test_a_missing_reference_is_refused_before_anything_runs(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                n.OpenMCAdapter("x").wsl_command(
                    {"runtime": "wsl", "model": str(Path(d, "absent.xml"))}, Path(d))

    def test_the_module_probe_asks_the_distribution_the_worker_will_use(self):
        options = {"runtime": "wsl", "distribution": "Ubuntu-24.04",
                   "container_python": "python3.12"}
        probe = n.OpenMCAdapter("x").wsl_command(options, run=["-c", "import openmc"])[0]
        worker = n.OpenMCAdapter("x").wsl_command(options, Path("."))[0]
        self.assertEqual(probe[:probe.index("python3.12")],
                         worker[:worker.index("python3.12")])
        self.assertEqual(probe[-2:], ["-c", "import openmc"])

    def test_an_environment_script_is_sourced_before_any_interpreter(self):
        argv = n.OpenFOAMAdapter("f").wsl_command(
            {"runtime": "wsl", "foam_bashrc": "/opt/openfoam/etc/bashrc"},
            run=["-c", "import x"])[0]
        script = argv[-1]
        self.assertLess(script.index("/opt/openfoam/etc/bashrc"),
                        script.index("python3"))
        self.assertIn("import x", script)

    def test_a_reference_inside_the_distribution_is_left_alone(self):
        """
        The gap a real OpenMC run found.

        A connection under a Linux runtime mixes two kinds of path. The model
        is this app's, on this disk, and has to be translated. A nuclear data
        library is not: it lives in the distribution, it is far too large to
        keep here, and there is nothing on this disk to point at. Resolved
        against the connection file it became `C:\\opt\\...` and no run could
        find it.
        """
        with tempfile.TemporaryDirectory() as d:
            model = Path(d, "model.xml")
            model.write_text("<model/>", encoding="utf-8")
            config = Path(d, "openmc.json")
            config.write_text(json.dumps({
                "runtime": "wsl", "distribution": "Ubuntu-24.04",
                "model": "model.xml", "regions": {}, "source_rate": 1.0,
                "fixed_geometry": True,
                "cross_sections": "/opt/nucdata/hdf5/cross_sections.xml",
            }), encoding="utf-8")
            adapter = n.OpenMCAdapter("x", {"config": str(config)})
            options = adapter.options()
            self.assertEqual(options["cross_sections"],
                             "/opt/nucdata/hdf5/cross_sections.xml")
            self.assertEqual(Path(options["model"]), model.resolve())
            _argv, mapped = adapter.wsl_command(options, Path(d))
            self.assertEqual(mapped["cross_sections"],
                             "/opt/nucdata/hdf5/cross_sections.xml")
            self.assertEqual(mapped["model"], n.wsl_path(model))

    def test_docker_leaves_a_path_inside_the_image_alone_too(self):
        """The official OpenMC image carries its own nuclear data."""
        with tempfile.TemporaryDirectory() as d:
            model = Path(d, "model.xml")
            model.write_text("<model/>", encoding="utf-8")
            adapter = n.OpenMCAdapter("x")
            options = {"docker": "docker", "image": "openmc/openmc:latest",
                       "model": str(model),
                       "cross_sections": "/opt/openmc/data/cross_sections.xml"}
            argv, mapped = adapter.docker_command(options, Path(d), "one-run")
            self.assertEqual(mapped["cross_sections"],
                             "/opt/openmc/data/cross_sections.xml")
            self.assertEqual(mapped["model"], "/reference_model/model.xml")
            mounts = [argv[i + 1] for i, v in enumerate(argv) if v == "--mount"]
            self.assertFalse(any("openmc/data" in m for m in mounts))

    def test_a_native_runtime_still_resolves_every_reference_here(self):
        """The rule must not leak into the runtime that has no other side."""
        with tempfile.TemporaryDirectory() as d:
            config = Path(d, "openmc.json")
            config.write_text(json.dumps({"cross_sections": "/data/lib.xml"}),
                              encoding="utf-8")
            options = n.OpenMCAdapter("x", {"config": str(config)}).options()
            self.assertTrue(Path(options["cross_sections"]).drive)

    def test_only_the_three_runtimes_are_accepted(self):
        adapter = n.CanteraAdapter("c", {"runtime": "podman", "mechanism": "gri30.yaml"})
        usable, why = adapter.available()
        self.assertFalse(usable)
        for name in n.RUNTIMES:
            self.assertIn(name, why)

    def test_a_linux_runtime_does_not_resolve_its_solver_against_windows(self):
        """`openmc` in a distribution is a name on its PATH, not a file here."""
        with tempfile.TemporaryDirectory() as d:
            config = Path(d, "openmc.json")
            config.write_text(json.dumps({
                "runtime": "wsl", "executable": "bin/openmc",
                "python": "bin/python3"}), encoding="utf-8")
            options = n.OpenMCAdapter("x", {"config": str(config)}).options()
            self.assertEqual(options["executable"], "bin/openmc")
            self.assertEqual(options["python"], "bin/python3")


class Coefficients(unittest.TestCase):
    """
    What an engine measures once, so a domain can integrate it continuously.

    Invariant 4: a transport code cannot join the state vector, but a
    coefficient it reports can, and point kinetics follows an excursion in
    milliseconds having run OpenMC twice. These check the arithmetic and the
    name, both without a solver - the physics is in
    `check_openmc_criticality.py`, where it is measured on a real lattice.
    """

    def test_the_name_is_the_one_point_kinetics_reads(self):
        """
        The bridge writes `alpha_fuel`; the domain reads `alpha_fuel`.

        Two ends of a string with nothing in between to catch a typo: a
        coefficient published under any other spelling is not an error
        anywhere, it is simply never read, and the reactor runs with no
        Doppler feedback while every other sign of life looks correct.
        """
        import inspect as _inspect
        import g4domain
        read = _inspect.getsource(g4domain.PointKinetics.reactivity)
        written = _inspect.getsource(n.solve_openmc)
        for name in ("alpha_fuel",):
            self.assertIn(f'"{name}"', read, f"{name} is not read by PointKinetics")
            self.assertIn(f'"{name}"', written, f"{name} is not written by the bridge")

    def test_reactivity_difference_is_signed_the_way_doppler_is(self):
        """k falling as the fuel heats has to come back negative."""
        for cold, warm, expected_sign in ((1.0, 0.99, -1), (0.99, 1.0, +1)):
            alpha = (1.0 / cold - 1.0 / warm) / 100.0
            self.assertEqual(math_sign(alpha), expected_sign, (cold, warm))

    def test_a_zero_step_is_refused_rather_than_dividing_by_it(self):
        with self.assertRaises((ValueError, ZeroDivisionError)):
            n.doppler_coefficient(
                {"regions": []},
                {"coefficients": {"alpha_fuel": {"delta_temperature": 0.0}},
                 "regions": {}}, Path("."), 1.0, 0.001)

    def test_a_fixed_source_run_cannot_report_a_coefficient(self):
        """Reactivity has no meaning without an eigenvalue."""
        with tempfile.TemporaryDirectory() as d:
            payload = {"engine": "openmc",
                       "options": {"model": "absent.xml", "regions": {},
                                   "source_rate": 1.0,
                                   "coefficients": {"alpha_fuel": 300.0}},
                       "request": request((("k_eff", None),))}
            path = Path(d, "request.json")
            path.write_text(json.dumps(payload))
            n.main(path)
            answer = e.Response.from_dict(json.loads(Path(d, "response.json").read_text()))
            self.assertTrue(answer.errors)

    def test_coefficients_reach_the_model_that_integrates_them(self):
        """Driven through the block, not asserted about a dictionary."""

        class Reporting(e.Adapter):
            ID, PRODUCES = "reporting", ("k_eff",)

            def evaluate(self, request, ctx=None):
                return e.Response({("k_eff", None): 1.002},
                                  coefficients={"alpha_fuel": -1.9e-5})

        block = e.EngineBlock("engine", Reporting("engine"), "per_step",
                              regions=["Fuel"], wants=[("k_eff", None)])
        sink = SimpleNamespace(coefficients={})
        block.coefficient_sink = sink
        block.configure()
        block.advance(0.0, 1.0, {}, None)
        self.assertEqual(sink.coefficients["alpha_fuel"], -1.9e-5)
        self.assertEqual(block.outputs(1.0, None, {})["k_eff"], 1.002)


def math_sign(value):
    return (value > 0) - (value < 0)


class Depletion(unittest.TestCase):
    """
    The burnup path's contracts, without a chain or a solver.

    The physics is measured in `check_openmc_depletion.py`. What is checked
    here is the shape of the request, because a depletion is the one thing
    this bridge does that is not a snapshot and the ways it can be asked for
    wrongly are all quiet ones.
    """

    def worker(self, depletion, wants=(("activity", "Fuel"),)):
        with tempfile.TemporaryDirectory() as d:
            payload = {"engine": "openmc",
                       "options": {"model": "absent.xml", "source_rate": 1.0,
                                   "regions": {"Fuel": {"material_id": 1,
                                                        "nuclides": {"U235": 1.0},
                                                        "tallies": {}}},
                                   "depletion": depletion},
                       "request": e.Request(
                           wants, [e.RegionSnapshot("Fuel", 1e-6, 1, 10.4, 900)],
                           geometry={"volumes": [{"name": "Fuel"}]}).to_dict()}
            path = Path(d, "request.json")
            path.write_text(json.dumps(payload))
            n.main(path)
            answer = e.Response.from_dict(json.loads(
                Path(d, "response.json").read_text()))
            return " ".join(answer.errors)

    def test_a_schedule_needs_a_chain_that_exists(self):
        self.assertIn("chain", self.worker({"timesteps": [1], "power": 1.0}))
        complaint = self.worker({"chain": "/no/such/chain.xml",
                                 "timesteps": [1], "power": 1.0})
        self.assertIn("/no/such/chain.xml", complaint)

    def test_a_schedule_needs_timesteps(self):
        self.assertIn("timestep", self.worker(
            {"chain": __file__, "timesteps": [], "power": 1.0}))

    def test_exactly_one_thing_drives_the_burn(self):
        """Power and source rate together is two answers to one question."""
        for driving in ({}, {"power": 1.0, "source_rate": 1.0},
                        {"power": 1.0, "power_density": 2.0}):
            setting = dict({"chain": __file__, "timesteps": [1]}, **driving)
            self.assertIn("exactly one", self.worker(setting))

    def test_zero_is_accepted_where_nothing_else_nonpositive_is(self):
        """A zero source rate is decay; a zero timestep is a mistake."""
        self.assertNotIn("exactly one", self.worker(
            {"chain": __file__, "timesteps": [1], "source_rate": 0.0}))
        self.assertIn("positive", self.worker(
            {"chain": __file__, "timesteps": [0], "source_rate": 0.0}))

    def test_depletion_answers_are_offered_by_the_catalogue(self):
        """The guard that caught decay_heat when this was written."""
        import g4catalog
        offered = {q for quantities in g4catalog.engine("openmc").modes.values()
                   for q in quantities}
        for quantity in ("activity", "decay_heat"):
            self.assertIn(quantity, offered)
            self.assertTrue(n.OpenMCAdapter("x").supplies(quantity))


class Registry(unittest.TestCase):
    """A bridge is known by existing. Nothing keeps a second list of them."""

    def test_every_bridge_has_a_solver_and_a_catalogue_entry(self):
        import g4catalog
        self.assertTrue(n.NATIVE)
        for engine_id, bridge in n.NATIVE.items():
            self.assertIsNotNone(bridge.SOLVE, f"{engine_id} has no worker function")
            # The catalogue names a bridge by whichever id its users know it as,
            # which for CalculiX and OpenFOAM is the discipline rather than the
            # program: `fem` and `cfd`. Any of a bridge's names will do.
            names = (bridge.ID,) + tuple(bridge.ALIASES)
            self.assertTrue(any(g4catalog.engine(name) for name in names),
                            f"no catalogue entry for {engine_id} under {names}")

    def test_make_adapter_reaches_every_registered_id(self):
        for engine_id, bridge in n.NATIVE.items():
            self.assertIsInstance(e.make_adapter(engine_id, "x"), bridge)

    def test_a_bridge_declares_its_own_requirements(self):
        """`available` reads the class, so a bridge cannot forget to be checked."""
        for engine_id, bridge in n.NATIVE.items():
            if not bridge.REQUIRED:
                continue
            usable, why = bridge(engine_id).available()
            self.assertFalse(usable)
            self.assertIn(bridge.REQUIRED[0], why)


class Calphad(unittest.TestCase):
    """
    The CALPHAD bridge's own contracts, without needing pycalphad installed.

    Composition is the part worth testing here. Everything else it does is
    pycalphad's arithmetic, checked against pycalphad itself in
    `check_calphad_integration.py`; the conversion from what a body holds to
    what a database is asked about is this app's, and is where a wrong answer
    would look entirely reasonable.
    """

    def database(self):
        return SimpleNamespace(refstates={
            "AL": {"mass": 26.982}, "ZN": {"mass": 65.38},
            "VA": {"mass": 0.0}, "/-": {"mass": 0.0}})

    def body(self, elements=None):
        return {"name": "Body", "elements": elements or {}}

    def test_mass_fractions_become_mole_fractions(self):
        fractions, source = n.thermo_composition(
            self.database(), {"follow_composition": True},
            self.body({"Al": 0.5, "Zn": 0.5}))
        moles = {"AL": 0.5 / 26.982, "ZN": 0.5 / 65.38}
        total = sum(moles.values())
        for element, expected in moles.items():
            self.assertAlmostEqual(fractions[element], expected / total, places=12)
        self.assertIn("body", source)

    def test_a_stated_alloy_that_does_not_add_up_is_refused(self):
        with self.assertRaises(ValueError) as raised:
            n.thermo_composition(self.database(),
                                 {"components": {"AL": 0.7, "ZN": 0.2}}, self.body())
        self.assertIn("sum to one", str(raised.exception))

    def test_composition_must_come_from_somewhere(self):
        with self.assertRaises(ValueError) as raised:
            n.thermo_composition(self.database(), {}, self.body())
        self.assertIn("follow_composition", str(raised.exception))

    def test_an_element_the_database_does_not_know_is_refused(self):
        with self.assertRaises(ValueError) as raised:
            n.thermo_composition(self.database(), {"follow_composition": True},
                                 self.body({"Al": 0.5, "U": 0.5}))
        self.assertIn("molar mass", str(raised.exception))

    def test_vacancies_are_not_a_component(self):
        fractions, _ = n.thermo_composition(
            self.database(), {"follow_composition": True},
            self.body({"Al": 0.5, "Zn": 0.5, "VA": 0.9}))
        self.assertEqual(sorted(fractions), ["AL", "ZN"])

    def misspelled(self, entry, quantity="melt_fraction"):
        """Run the worker against a real database with one name wrong."""
        try:
            import pycalphad
        except ImportError:
            self.skipTest("pycalphad is not installed")
        database = Path(pycalphad.__file__).parent / "tests/databases/alzn_mey.tdb"
        if not database.is_file():
            self.skipTest("no bundled database to test against")
        with tempfile.TemporaryDirectory() as d:
            payload = {"engine": "thermo",
                       "options": {"database": str(database),
                                   "regions": {"Body": entry}},
                       "request": e.Request(
                           [(quantity, "Body")],
                           [e.RegionSnapshot("Body", 1, 1000, 3, 800)]).to_dict()}
            path = Path(d, "request.json")
            path.write_text(json.dumps(payload))
            n.main(path)
            answer = e.Response.from_dict(json.loads(Path(d, "response.json").read_text()))
            return " ".join(answer.errors)

    def test_a_phase_that_was_never_equilibrated_is_refused_not_zeroed(self):
        """A misspelled phase must not come back as 'none of it is present'."""
        alloy = {"components": {"AL": 0.7, "ZN": 0.3},
                 "phases": ["FCC_A1", "HCP_A3", "LIQUID"]}
        complaint = self.misspelled(dict(alloy, liquid_phases=["LIQUD"]))
        self.assertIn("LIQUD", complaint)
        complaint = self.misspelled(dict(alloy, phase="FCC_A2"),
                                    quantity="phase_fraction")
        self.assertIn("FCC_A2", complaint)
        complaint = self.misspelled(dict(alloy),
                                    quantity="phase_fraction.FCC_A2")
        self.assertIn("FCC_A2", complaint)

    def test_a_phase_absent_at_this_temperature_still_answers_zero(self):
        """Refusing a misspelling must not refuse a legitimate absence."""
        answer = self.misspelled({"components": {"AL": 0.7, "ZN": 0.3},
                                  "phases": ["FCC_A1", "HCP_A3", "LIQUID"]},
                                 quantity="phase_fraction.HCP_A3")
        self.assertEqual(answer, "")

    def test_a_body_the_connection_does_not_map_is_named(self):
        complaint = self.misspelled({"components": {"AL": 1.0}})
        self.assertTrue(complaint)

    def test_a_database_is_not_a_mesh(self):
        """The distinction the class declarations exist to carry.

        A reference case is tied to geometry that must not move under it; a
        thermodynamic database describes substances and does not care where
        they are. Testing the id would have made these the same thing.
        """
        self.assertFalse(n.ThermoAdapter.REFERENCE_CASE)
        for mesh in (n.OpenMCAdapter, n.CalculixAdapter, n.OpenFOAMAdapter):
            self.assertTrue(mesh.REFERENCE_CASE, mesh.ID)
        adapter = n.ThermoAdapter("t", {"config": "", "database": "x.tdb",
                                        "regions": {}})
        self.assertNotIn("fixed_geometry", adapter.available()[1])

    def test_geometry_may_move_under_a_database_but_not_under_a_mesh(self):
        moved = e.Request([("melt_fraction", "Body")],
                          [e.RegionSnapshot("Body", 2, 2000, 1, 300)],
                          geometry={"volumes": [{"name": "Body", "half_x": 2}]})
        for bridge, quantity, drifts in ((n.ThermoAdapter, "melt_fraction", False),
                                         (n.CalculixAdapter, "stress_vm", True)):
            adapter = bridge("x", {"fixed_geometry": True})
            adapter._geometry = json.dumps({"volumes": [{"name": "Body", "half_x": 1}]},
                                           sort_keys=True)
            request = e.Request([(quantity, "Body")], moved.regions,
                                geometry=moved.geometry)
            complaint = " ".join(adapter.evaluate(request).errors)
            self.assertEqual("geometry changed" in complaint, drifts, bridge.ID)


class CatalogueMatchesAdapters(unittest.TestCase):
    """
    The catalogue's copy of what an engine produces, against the adapter's.

    Both copies exist for a reason - the catalogue offers a quantity before any
    bridge computes it, which is how breadth stays visible - so this does not
    demand they be equal. It demands the half that is never aspirational:

      * Anything an adapter really produces must be offered somewhere, or it is
        unreachable from the app. That is what went wrong: OpenFOAM has read a
        mean gauge pressure since the bridge was written, its own example
        connection file demonstrates it, and no usage mode offered `pressure`,
        so no study could ever ask for it.
      * A quantity the catalogue offers and the adapter cannot supply is
        allowed only while nothing ready asks that engine for it. The moment a
        method that wants it is buildable, the gap stops being breadth and
        starts being a promise that resolves and then fails at run.
    """

    def adapters(self):
        import g4catalog
        for entry in g4catalog.ENGINES:
            native = e.native_adapters()
            if entry.id in native:
                yield entry, native[entry.id](entry.id)
            elif entry.id == "geant4":
                yield entry, e.Geant4Adapter(entry.id)

    def test_everything_an_adapter_produces_is_offered(self):
        for entry, adapter in self.adapters():
            offered = {q for quantities in entry.modes.values() for q in quantities}
            unreachable = sorted(set(adapter.produces()) - offered)
            self.assertEqual(unreachable, [], f"{entry.id} computes {unreachable} "
                                              "and no usage mode offers it")

    def test_nothing_ready_asks_for_what_no_adapter_supplies(self):
        import g4catalog
        for entry, adapter in self.adapters():
            unsupplied = {q for quantities in entry.modes.values()
                          for q in quantities if not adapter.supplies(q)}
            for capability in g4catalog.CAPABILITIES:
                for method in capability.methods:
                    if method.engine != entry.id or not method.ready():
                        continue
                    wanted = unsupplied.intersection(capability.provides)
                    self.assertEqual(sorted(wanted), [],
                                     f"{capability.id}.{method.id} is buildable and "
                                     f"asks {entry.id} for {sorted(wanted)}, which "
                                     "its adapter cannot produce")



class ProfileTallyGeometry(unittest.TestCase):
    """A flattened tally is a list of numbers; reading it as cells is a claim.

    Eight energy groups flatten to eight numbers exactly as an eight-bin axial
    mesh does. Drawn along the pin, an energy spectrum would look like a power
    shape and nobody would question it, so the filter that produced the bins
    has to be the one that was assumed.
    """

    def openmc(self):
        """Just enough of the API for the shapes being told apart."""
        class MeshFilter:
            def __init__(self, mesh):
                self.mesh = mesh

        class EnergyFilter:
            pass

        class RegularMesh:
            def __init__(self, dimension):
                self.dimension = dimension

        class UnstructuredMesh:
            def __init__(self, dimension):
                self.dimension = dimension

        return SimpleNamespace(MeshFilter=MeshFilter, EnergyFilter=EnergyFilter,
                               RegularMesh=RegularMesh,
                               UnstructuredMesh=UnstructuredMesh)

    def setUp(self):
        # One module for the whole test: `isinstance` is the check under test,
        # so the classes a filter is built from must be the classes the code
        # imports, not a fresh set that merely looks the same.
        self.fake = self.openmc()

    def cells(self, filters):
        with patch.dict(sys.modules, {"openmc": self.fake}):
            return n.profile_cells(SimpleNamespace(filters=filters),
                                   "heat_source", "Fuel")

    def mesh_filter(self, dimension, regular=True):
        mesh = (self.fake.RegularMesh if regular
                else self.fake.UnstructuredMesh)(dimension)
        return self.fake.MeshFilter(mesh)

    def test_one_axis_of_a_regular_mesh_is_the_supported_shape(self):
        for dimension in ((1, 1, 8), (8, 1, 1), (1, 5, 1)):
            with self.subTest(dimension=dimension):
                self.assertEqual(self.cells([self.mesh_filter(dimension)]),
                                 max(dimension))

    def test_a_second_filter_is_refused_because_it_multiplies_the_bins(self):
        with self.assertRaises(ValueError) as caught:
            self.cells([self.mesh_filter((1, 1, 8)), self.fake.EnergyFilter()])
        self.assertIn("2 filters", str(caught.exception))

    def test_a_filter_that_is_not_a_mesh_is_refused_by_its_own_name(self):
        with self.assertRaises(ValueError) as caught:
            self.cells([self.fake.EnergyFilter()])
        self.assertIn("EnergyFilter", str(caught.exception))

    def test_an_irregular_mesh_is_refused_because_cells_are_read_as_equal(self):
        with self.assertRaises(ValueError) as caught:
            self.cells([self.mesh_filter((1, 1, 8), regular=False)])
        self.assertIn("regular mesh", str(caught.exception))

    def test_two_divided_axes_are_not_one_direction_through_a_body(self):
        with self.assertRaises(ValueError) as caught:
            self.cells([self.mesh_filter((2, 1, 4))])
        self.assertIn("exactly one axis", str(caught.exception))

    def test_a_single_cell_is_not_a_distribution(self):
        with self.assertRaises(ValueError) as caught:
            self.cells([self.mesh_filter((1, 1, 1))])
        self.assertIn("at least two", str(caught.exception))


class Geant4NotFoundSaysWhereToSetIt(unittest.TestCase):
    """C4 section 7 (stage 7's split): a missing Geant4 names what can be set
    in either program - the method's own install, or Geant4_DIR - and no page
    only Radiation Tools has."""

    def test_the_sentence_names_the_methods_install_and_geant4_dir(self):
        import g4build
        with patch.object(g4build, "find_geant4_cmake_dir",
                          side_effect=g4build.Geant4NotFound("none here")):
            ok, why = e.Geant4Adapter("geant4").available()
        self.assertFalse(ok)
        self.assertNotIn("Generate page", why)
        self.assertIn("Geant4 install", why)
        self.assertIn("Geant4_DIR", why)


class WorkerBytecode(unittest.TestCase):
    """Every python a run starts is given -B, right after its interpreter, and
    nothing else of its argv moves (ruling H-1, piece 8): a run writes no
    bytecode beside the code it runs."""

    def without_b(self, argv, at):
        """The argv with its one "-B" taken out, after checking it sits at `at`."""
        self.assertEqual(argv.count("-B"), 1, argv)
        self.assertEqual(argv[at], "-B", argv)
        return argv[:at] + argv[at + 1:]

    def test_the_native_worker(self):
        script = str(Path(n.__file__).resolve())
        with tempfile.TemporaryDirectory() as d:
            for options, python in (({}, sys.executable),
                                    ({"python": "C:/x/python.exe"}, "C:/x/python.exe")):
                argv, mapped = n.OpenMCAdapter("x").worker_argv(options, Path(d))
                self.assertEqual(self.without_b(argv, 1),
                                 [python, script, str(Path(d) / "request.json")])
                self.assertIs(mapped, options)

    def test_the_wsl_worker_and_its_probe(self):
        options = {"runtime": "wsl", "wsl": "wsl.exe", "distribution": "Ubuntu-24.04",
                   "container_python": "python3.12"}
        head = ["wsl.exe", "-d", "Ubuntu-24.04", "--", "python3.12"]
        with tempfile.TemporaryDirectory() as d:
            for argv in (n.OpenMCAdapter("x").wsl_command(options, Path(d))[0],
                         n.OpenMCAdapter("x").worker_argv(options, Path(d))[0]):
                self.assertEqual(self.without_b(argv, len(head)),
                                 head + [n.wsl_path(Path(n.__file__).resolve()),
                                         n.wsl_path(Path(d) / "request.json")])
        probe = n.OpenMCAdapter("x").wsl_command(options, run=["-c", "import openmc"])[0]
        self.assertEqual(self.without_b(probe, len(head)), head + ["-c", "import openmc"])

    def test_the_wsl_worker_under_an_environment_script(self):
        argv = n.OpenFOAMAdapter("f").wsl_command(
            {"runtime": "wsl", "wsl": "wsl.exe", "foam_bashrc": "/opt/openfoam/etc/bashrc"},
            run=["/app/w.py", "/work/request.json"])[0]
        self.assertEqual(argv[:4], ["wsl.exe", "--", "/bin/bash", "-c"])
        self.assertEqual(argv[4], ". /opt/openfoam/etc/bashrc || exit; "
                                  "exec python3 -B /app/w.py /work/request.json")

    def test_the_docker_worker(self):
        with tempfile.TemporaryDirectory() as d:
            options = {"docker": "docker", "image": "img:1"}
            for argv in (n.OpenMCAdapter("x").docker_command(options, Path(d), "one")[0],
                         n.OpenMCAdapter("x").worker_argv(dict(options, runtime="docker"),
                                                          Path(d), "one")[0]):
                at = argv.index("img:1") + 1            # the entrypoint's first argument
                self.assertEqual(argv[argv.index("--entrypoint") + 1], "python3")
                self.assertEqual(self.without_b(argv, at)[at - 1:],
                                 ["img:1", "/app/g4native.py", "/work/request.json"])
            argv = n.OpenFOAMAdapter("f").docker_command(
                dict(options, foam_bashrc="/opt/openfoam/etc/bashrc"), Path(d), "one")[0]
            self.assertEqual(argv[-5:-1], ["--entrypoint", "/bin/bash", "img:1", "-c"])
            self.assertEqual(argv[-1], ". /opt/openfoam/etc/bashrc || exit; "
                                       "exec python3 -B /app/g4native.py /work/request.json")


if __name__ == "__main__":
    unittest.main()
