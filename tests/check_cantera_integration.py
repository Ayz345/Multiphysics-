"""Real Cantera verification: analytical isothermal kinetics and ReactorNet reference."""
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import cantera as ct
import g4cantera
import g4compile
import g4engine
import g4gen
import g4molecule
import g4regions
import g4study

MECHANISM = str(ROOT / "examples/engines/cantera.yaml")


def build(fixed=True):
    config = g4gen.default_config()
    config["volumes"] = [{"name": "Gas", "shape": "box", "unit": "cm",
                           "params": {"half_x": 5, "half_y": 5, "half_z": 5},
                           "material": "G4_H", "mother": "World",
                           "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm"}]
    spec = g4regions.SystemSpec.from_config(config)
    molecule = g4molecule.Molecule("H2", "H2", density=.000024, phase="gas")
    spec.molecules = {"H2": molecule, "H": g4molecule.Molecule("H", "H", phase="gas")}
    region = spec.regions["Gas"]
    region.mixture = g4molecule.Mixture([(molecule, 1)], density=.000024)
    region.temperature, region.fixed_temperature = 1000, fixed
    spec.transients = ["H"]
    spec.conduction = False
    study = g4study.Study("Cantera closed gas reactor verification")
    study.domains = [g4study.Domain("chemistry", "cantera", ["Gas"], {"mechanism": MECHANISM})]
    study.schedule.update(t_end=.2 if fixed else .001, dt=.01 if fixed else .0001,
                          integrator="ros2", rtol=1e-7, atol=1e-12)
    return study, spec


def main():
    study, spec = build()
    plan = g4compile.compile_study(study, spec)
    assert plan.ready(), plan.problems
    result = plan.run()
    n0 = result.series("model:Gas:H2")[0]
    actual = result.final("model:Gas:H2")
    error = abs(actual / (n0 * math.exp(-.4)) - 1)
    assert error < 2e-6, error
    for h2, h in zip(result.series("model:Gas:H2"), result.series("model:Gas:H")):
        assert abs((2*h2+h)/(2*n0)-1) < 1e-10

    study, spec = build(False)
    plan = g4compile.compile_study(study, spec)
    assert plan.ready(), plan.problems
    result = plan.run()
    reference = ct.Solution(MECHANISM)
    reference.TDX = 1000, .024, {"H2": 1}
    reactor = ct.IdealGasReactor(reference, energy="on", volume=.001, clone=True)
    network = ct.ReactorNet([reactor])
    network.rtol, network.atol = 1e-11, 1e-20
    network.advance(.001)
    t_error = abs(result.final("model:Gas:T")-reactor.T)
    assert t_error < .002, (result.final("model:Gas:T"), reactor.T)

    body = g4engine.RegionSnapshot("Gas", .001, .000024, .000024, 1000,
                                    composition={"H2": 1}, phase="gas")
    adapter = g4engine.make_adapter("cantera", "cantera", {
        "python": sys.executable, "mechanism": MECHANISM,
        "workdir": str(ROOT / "tests/native_validation")})
    assert adapter.available()[0], adapter.available()
    adapter.prepare()
    answer = adapter.evaluate(g4engine.Request([("heat_source", "Gas"), ("mole_rate.H2", "Gas")], [body]))
    assert not answer.errors, answer.errors
    assert abs(answer.values[("mole_rate.H2", "Gas")]/(-2*n0)-1) < 1e-10
    print(f"PASS: Cantera {ct.__version__}; analytical relative error {error:.3g}; "
          f"hydrogen conserved; ReactorNet temperature difference {t_error:.3g} K; real worker passed")


if __name__ == "__main__":
    main()
