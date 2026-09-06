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


CCX = '''
 stresses (elem, integ.pnt.,sxx,syy,szz,sxy,sxz,syz) for set BODY and time 1.000000E+00

 1 1 100 0 0 0 0 0
 1 2 0 0 0 10 0 0

 displacements (vx,vy,vz) for set ALL and time 1.000000E+00

 1 0 0 0
 2 3D-3 4D-3 0
'''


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
            self.assertIn('source "$1" || exit; exec python3 "$2" "$3"', argv)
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
        blocks = n.parse_ccx(CCX)
        self.assertAlmostEqual(n.von_mises(blocks[("stresses", "BODY")][0][2:]), 100)
        self.assertAlmostEqual(n.von_mises(blocks[("stresses", "BODY")][1][2:]), 10*3**.5)
        self.assertAlmostEqual(n.equivalent_strain([.001, -.0005, -.0005, 0, 0, 0]), .001)
        newer = CCX + '\n stresses (s) for set BODY and time 2.0\n 1 1 200 0 0 0 0 0\n'
        self.assertEqual(len(n.parse_ccx(newer)[("stresses", "BODY")]), 1)

    def test_ccx_native_deck_and_output_contract(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            deck = folder / "source.inp"
            deck.write_text("T={{temperature:Body}}")
            options = {"case": str(deck), "outputs": {
                "stress_vm": {"Body": {"set": "BODY", "scale": 1e6}},
                "displacement": {"Body": {"set": "ALL", "scale": 1}}}}
            def fake(argv, cwd, timeout):
                self.assertEqual(argv, ["ccx", "-i", "job"])
                (cwd / "job.dat").write_text(CCX)
                return "Job finished"
            with patch.object(n, "run_command", fake):
                out = n.solve_calculix(request((("stress_vm", "Body"), ("displacement", "Body"))), options, folder)
            self.assertEqual((folder / "job.inp").read_text(), "T=300")
            self.assertEqual(out["values"]["stress_vm"]["Body"], 1e8)
            self.assertAlmostEqual(out["values"]["displacement"]["Body"], .005)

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


if __name__ == "__main__":
    unittest.main()
