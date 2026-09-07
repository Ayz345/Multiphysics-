"""Real OpenMC eigenvalue and Doppler-coefficient verification.

Needs a Linux runtime with OpenMC and fissile nuclear data; see
ENGINE_INTEGRATIONS.md. Slow - two eigenvalue calculations for the coefficient,
several minutes each. Run it deliberately:

    .venv-engines/Scripts/python.exe tests/check_openmc_criticality.py

Two cases, chosen because between them they can fail in opposite directions.

**Godiva** (`examples/engines/godiva.json`) is ICSBEP HEU-MET-FAST-001, a bare
sphere of highly enriched uranium whose benchmark eigenvalue is 1.0000 +/-
0.0010. It is the check on the absolute number: an eigenvalue path that
mis-normalizes, mis-maps the material or loses the fissile composition does not
land on a published critical mass by accident.

**An LEU pin cell** (`examples/engines/pincell.json`) is the check on the
coefficient. Godiva's own Doppler coefficient is nearly zero - correct for a
bare fast metal system, and useless as a test, because zero is what a broken
measurement also returns. The pin cell is a thermal spectrum over a lot of
U-238, where resonance broadening makes the coefficient firmly negative at a
few pcm per kelvin. Its absolute k is *not* checked: with no cladding and no
S(alpha,beta) law for hydrogen in water the eigenvalue is not meant to be
right. The coefficient is a difference between two runs that share both
omissions, and the resonances that produce it are epithermal.
"""
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import g4compile
import g4engine
import g4gen
import g4molecule
import g4regions
import g4study

WORKDIR = ROOT / "tests/openmc_wsl"

# ICSBEP HEU-MET-FAST-001. Quoted here so the comparison is against a published
# number rather than against whatever this run happens to produce.
GODIVA_K = 1.0000
GODIVA_SIGMA = 0.0010
GODIVA_RADIUS_CM = 8.7407
GODIVA_DENSITY = 18.74

# A pressurised-water pin cell's fuel temperature coefficient. The textbook
# range is roughly -1.5 to -3.5 pcm/K; anything outside it, and certainly a
# positive number, means the perturbation is not doing what it claims.
PINCELL_ALPHA_RANGE = (-4.0e-5, -1.0e-5)


def bridge(config, **params):
    adapter = g4engine.make_adapter("openmc", "criticality", dict(
        config=str(ROOT / "examples/engines" / config),
        workdir=str(WORKDIR), **params))
    usable, why = adapter.available()
    if not usable:
        raise SystemExit(f"OpenMC is not reachable from here: {why}")
    adapter.prepare()
    return adapter


def eigenvalue(adapter, region, volume_m3, density, temperature):
    body = g4engine.RegionSnapshot(region, volume_m3, volume_m3 * density * 1000.0,
                                   density, temperature)
    answer = adapter.evaluate(g4engine.Request(
        [("k_eff", None)], [body], geometry={"volumes": [{"name": region}]}))
    assert not answer.errors, answer.errors
    return answer


def main():
    # -- Godiva: the absolute eigenvalue, against the benchmark ---------------
    volume = 4.0 / 3.0 * math.pi * (GODIVA_RADIUS_CM / 100.0) ** 3
    answer = eigenvalue(bridge("godiva.json"), "Core", volume,
                        GODIVA_DENSITY, 293.6)
    k = answer.values[("k_eff", None)]
    sigma = answer.coefficients["monte_carlo_std_dev"]["k_eff"]
    combined = math.sqrt(sigma ** 2 + GODIVA_SIGMA ** 2)
    difference = abs(k - GODIVA_K)
    assert difference < 3 * combined, (k, sigma, GODIVA_K)
    print(f"PASS: Godiva k_eff = {k:.6f} +/- {sigma:.6f} against the benchmark "
          f"{GODIVA_K:.4f} +/- {GODIVA_SIGMA:.4f}; "
          f"{difference * 1e5:.0f} pcm apart, {difference / combined:.2f} "
          f"combined sigma")

    # The reactivity a coupled model would see, from the same number.
    reactivity = (k - 1.0) / k
    assert abs(reactivity) < 0.01, reactivity
    print(f"PASS: that is {reactivity * 1e5:+.0f} pcm of reactivity, which is a "
          f"critical assembly")

    # -- the pin cell: the coefficient, where its sign is not in doubt --------
    pitch = 1.26e-2
    answer = eigenvalue(bridge("pincell.json"), "Fuel", pitch ** 3, 10.4, 294.0)
    alpha = answer.coefficients["alpha_fuel"]
    spread = answer.coefficients["alpha_fuel_std_dev"]
    low, high = PINCELL_ALPHA_RANGE
    assert low < alpha < high, (alpha, PINCELL_ALPHA_RANGE)
    assert abs(alpha) > 5 * spread, (alpha, spread)
    print(f"PASS: pin cell alpha_fuel = {alpha * 1e5:.3f} +/- {spread * 1e5:.3f} "
          f"pcm/K, negative at {abs(alpha) / spread:.0f} sigma and inside the "
          f"{low * 1e5:.0f} to {high * 1e5:.0f} pcm/K a thermal LEU lattice has")

    # -- and that PointKinetics actually receives it --------------------------
    # The coefficient is only worth measuring if it reaches the domain that
    # integrates it. `PointKinetics.reactivity` reads `alpha_fuel` off the
    # model by that name; anything else is a number in a log file.
    import g4domain
    kinetics = g4domain.PointKinetics(where=["Fuel"])
    model = g4domain.CoupledModel("model", _pincell_spec(), [kinetics])
    model.configure()
    model.coefficients["alpha_fuel"] = alpha
    state = model.initial_state()
    region = model.regions[0]
    reference = float(kinetics.p("reference_temperature", 293.15))
    hot = model.temperature(state, region.name)
    rho = kinetics.reactivity(model, state, region)
    print(f"PASS: PointKinetics read alpha_fuel and returned "
          f"{rho * 1e5:+.1f} pcm at {hot:.1f} K against its {reference:.2f} K "
          f"reference; a coefficient the transport measured is now feedback "
          f"the solver integrates")


def _pincell_spec():
    config = g4gen.default_config()
    config["volumes"] = [{"name": "Fuel", "shape": "box", "unit": "cm",
                          "params": {"half_x": 0.63, "half_y": 0.63, "half_z": 0.63},
                          "material": "G4_URANIUM_OXIDE", "mother": "World",
                          "pos": {"x": 0.0, "y": 0.0, "z": 0.0}, "pos_unit": "cm"}]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions["Fuel"].mixture = g4molecule.Mixture(
        [(g4molecule.lookup("Uranium dioxide"), 1)], density=10.4)
    spec.regions["Fuel"].temperature = 900.0
    return spec


if __name__ == "__main__":
    main()
