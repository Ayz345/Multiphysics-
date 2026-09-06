"""Real CalculiX elastic/thermal analytical comparison on the supplied cube."""
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import g4engine
import g4compile
import g4gen
import g4molecule
import g4regions
import g4study


def main():
    executable = str(Path(sys.argv[1]).resolve()) if len(sys.argv) > 1 else str(ROOT / "tools/solvers/calculix/ccx_static.exe")
    adapter = g4engine.make_adapter("fem", "mechanics", {
        "config": str(ROOT / "examples/engines/calculix.json"), "executable": executable,
        "python": sys.executable, "workdir": str(ROOT / "tests/calculix_validation")})
    assert adapter.available()[0], adapter.available()
    adapter.prepare()
    for temperature in (293.15, 300):
        body = g4engine.RegionSnapshot("Body", 1, 7850, 7.85, temperature)
        request = g4engine.Request([("stress_vm", "Body"), ("strain", "Body"), ("displacement", "Body")], [body])
        response = adapter.evaluate(request)
        assert not response.errors, response.errors
        strain = .001 - 1.2e-5*(temperature-293.15)
        expected = 210e9 * strain
        stress = response.values[("stress_vm", "Body")]
        error = abs(stress/expected-1)
        assert error < 2e-5, (stress, expected)
        eq = response.values[("strain", "Body")]
        assert abs(eq/((2/3)*1.3*strain)-1) < 2e-5, eq
        print(f"PASS: CalculiX T={temperature} K; stress={stress:g} Pa; relative error={error:.3g}; strain={eq:.9g}")

    config = g4gen.default_config()
    config["volumes"] = [{"name": "Body", "shape": "box", "unit": "m",
                          "params": {"half_x": .5, "half_y": .5, "half_z": .5},
                          "material": "G4_Fe", "mother": "World",
                          "pos": {"x": .5, "y": .5, "z": .5}, "pos_unit": "m"}]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions["Body"].mixture = g4molecule.Mixture([(g4molecule.lookup("Iron"), 1)], density=7.85)
    spec.regions["Body"].temperature = 300
    study = g4study.Study("CalculiX elastic thermal cube verification")
    study.engine_uses = [g4study.EngineUse("fem", produces=["stress_vm", "strain", "displacement"],
                        params={"config": "examples/engines/calculix.json", "workdir": "tests/calculix_validation"})]
    study.goals = [g4study.Goal(quantity="stress_vm", where=["Body"])]
    study.schedule.update(t_end=1, dt=1)
    path = ROOT / "examples/engines/calculix_study.json"
    study.save(path, spec)
    opened = g4study.Study.load(path)
    plan = g4compile.compile_study(opened, opened.spec())
    assert plan.ready(), plan.problems
    result = plan.run()
    block = next(iter(plan.engines.values()))
    stress = result.final(block.name + ".stress_vm@Body")
    assert abs(stress/192738000-1) < 2e-5, stress
    print("PASS: saved CalculiX study reopened, compiled, wired and ran through the app path")


if __name__ == "__main__":
    main()
