"""Real CalculiX elastic/thermal analytical comparison on the supplied cube.

The cube is held to a prescribed axial strain and warmed, so its stress is
uniform and known: E (0.001 - alpha dT). Since roadmap stage 4 the bridge hands
back fields at the cube's eight nodes rather than one number, so what is held to
the formula is every node, and the study at the end names the number it asks
for - the largest - on its goal.

CalculiX's nodal stresses are extrapolated from its integration points, and for
a linear brick that extrapolation reads a uniform stress 4e-5 low: 192730000 Pa
at the nodes against 192738000 at every integration point, which is the
formula to the last printed digit. So the nodes are held to 1e-4, and the gap is
printed rather than hidden.
"""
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
import g4studytypes

TOLERANCE = 1e-4        # CalculiX's nodal extrapolation on a brick; see above


def main():
    executable = str(Path(sys.argv[1]).resolve()) if len(sys.argv) > 1 else str(ROOT / "tools/solvers/calculix/ccx_static.exe")
    adapter = g4engine.make_adapter("fem", "mechanics", {
        "config": str(ROOT / "examples/engines/calculix.json"), "executable": executable,
        "python": sys.executable, "workdir": str(ROOT / "tests/calculix_validation")})
    assert adapter.available()[0], adapter.available()
    adapter.prepare()
    wants = [("stress_vm", "Body"), ("stress", "Body"), ("strain", "Body"),
             ("displacement", "Body")]
    for temperature in (293.15, 300):
        body = g4engine.RegionSnapshot("Body", 1, 7850, 7.85, temperature)
        response = adapter.evaluate(g4engine.Request(wants, [body]))
        assert not response.errors, response.errors
        strain = .001 - 1.2e-5*(temperature-293.15)
        expected = 210e9 * strain
        field = response.mesh_fields[("stress_vm", "Body")]
        assert len(field.values) == 8 and field.mesh.cell_type == "hexahedron", field
        worst = max(abs(v / expected - 1) for v in field.values)
        assert worst < TOLERANCE, (field.values, expected)
        tensor = response.mesh_fields[("stress", "Body")]
        assert tensor.components == 6 and all(
            abs(tensor.values[6 * i] / expected - 1) < TOLERANCE for i in range(8)), tensor.values[:6]
        equivalent = response.mesh_fields[("strain", "Body")]
        assert all(abs(v / ((2/3)*1.3*strain) - 1) < TOLERANCE for v in equivalent.values), equivalent.values
        stress = response.values[("stress_vm", "Body")]
        assert abs(stress - field.reduce()) <= 1e-12 * stress
        print(f"PASS: CalculiX T={temperature} K; von Mises {stress:g} Pa at all 8 nodes "
              f"against {expected:g}, {worst:.2g} low (nodal extrapolation); sxx the "
              f"same; equivalent strain {equivalent.values[0]:.9g}")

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
    # Which number of the field the study is about, said where it is kept.
    study.goals = [g4study.Goal(quantity="stress_vm", where=["Body"], reduce="max")]
    study.schedule.update(t_end=1, dt=1)
    path = ROOT / "examples/engines/calculix_study.json"
    study.save(path, spec)
    assert '"reduce": "max"' in path.read_text(encoding="utf-8")
    opened = g4study.Study.load(path)
    plan = g4compile.compile_study(opened, opened.spec())
    assert plan.ready(), plan.problems
    result = plan.run()
    stress = g4studytypes.goal_value(result, opened.goals[0])
    assert abs(stress/192738000-1) < TOLERANCE, stress
    print(f"PASS: saved CalculiX study reopened, compiled, wired and ran through the "
          f"app path; its goal names the largest value, {stress:g} Pa")


if __name__ == "__main__":
    main()
