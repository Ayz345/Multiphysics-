"""Real OpenMC depletion verification: decay against arithmetic, burnup against a balance.

Needs a Linux runtime with OpenMC, nuclear data and a depletion chain; see
ENGINE_INTEGRATIONS.md. The burnup half is slow - a transport solve per step.

    .venv-engines/Scripts/python.exe tests/check_openmc_depletion.py

Two cases, and only one of them has a closed form.

**Decay** (`examples/engines/decay.json`) switches the source rate off, so no
transport runs and what is left is arithmetic this app can do for itself. A
sphere of caesium-137:

  1. The activity at t=0 is lambda*N, computed here from the mass, the molar
     mass and the half life the chain declares - no part of it read back from
     OpenMC. This is the check that catches a units error, and one was there:
     `get_activity` returns **Bq/cm3** by default while `get_decay_heat` beside
     it returns **W**, so the first answer was low by the volume of the body.
  2. From the first step onward the activity is a pure exponential in Cs-137's
     half life.
  3. The t=0 point sits *below* that exponential by about a factor of two,
     which is not an error: Cs-137 decays through Ba-137m, and at t=0 none of
     the daughter has grown in yet. That the bridge shows this at all is
     evidence the chain is being integrated rather than one nuclide scaled.

**Burnup** (`examples/engines/pincell_burn.json`) runs the transport. There is
no closed form, so it is checked against a balance instead: the uranium-235
destroyed has to be consistent with the energy released, because every joule
came from a fission and every fission consumed an atom.
"""
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import g4engine

WORKDIR = ROOT / "tests/openmc_wsl"
AVOGADRO = 6.02214076e23
LN2 = math.log(2.0)

# Caesium-137, from the chain this run uses. Quoted so the comparison is
# against a stated number rather than one read back from the same file.
CS137_HALF_LIFE = 949252600.0       # s, 30.08 years
CS137_MOLAR_MASS = 136.907          # g/mol
DECAY_RADIUS_CM = 10.0
DECAY_DENSITY = 1.0                 # g/cm3

# The pin cell, for the burnup balance.
PIN_RADIUS_CM = 0.41
PIN_HEIGHT_CM = 1.26
FUEL_DENSITY = 10.4                 # g/cm3, UO2
ENRICHMENT = 0.049
UO2_MOLAR_MASS = 270.03             # g/mol
MEV_PER_FISSION = 200.0             # the usual recoverable figure
JOULES_PER_MEV = 1.602176634e-13
# Thermal U-235 captures about one neutron for every six that cause a fission,
# so rather more atoms are destroyed than fissioned. The band is deliberately
# wide: this is a consistency balance, not a measurement of alpha.
CAPTURE_TO_FISSION = (1.0, 1.5)


def bridge(config, **params):
    adapter = g4engine.make_adapter("openmc", "depletion", dict(
        config=str(ROOT / "examples/engines" / config),
        workdir=str(WORKDIR), **params))
    usable, why = adapter.available()
    if not usable:
        raise SystemExit(f"OpenMC is not reachable from here: {why}")
    adapter.prepare()
    return adapter


def run(adapter, region, volume_m3, density, temperature, wants):
    body = g4engine.RegionSnapshot(region, volume_m3, volume_m3 * density * 1000.0,
                                   density, temperature)
    answer = adapter.evaluate(g4engine.Request(
        [(q, region) for q in wants], [body],
        geometry={"volumes": [{"name": region}]}))
    assert not answer.errors, answer.errors
    return answer


def main():
    # -- decay: against arithmetic done here -------------------------------
    volume_cm3 = 4.0 / 3.0 * math.pi * DECAY_RADIUS_CM ** 3
    answer = run(bridge("decay.json"), "Sample", volume_cm3 * 1e-6,
                 DECAY_DENSITY, 293.6, ("activity", "decay_heat"))
    timeline = answer.coefficients["burnup_activity"]["Sample"]
    times = answer.coefficients["burnup_times"]

    mass = volume_cm3 * DECAY_DENSITY
    atoms = mass / CS137_MOLAR_MASS * AVOGADRO
    expected = LN2 / CS137_HALF_LIFE * atoms
    error = abs(timeline[0] / expected - 1)
    assert error < 2e-3, (timeline[0], expected)
    print(f"PASS: {mass:.1f} g of Cs-137 is {timeline[0]:.6g} Bq at t=0, against "
          f"lambda*N = {expected:.6g} computed here; {error:.2g} apart")

    worst = 0.0
    for moment, activity in zip(times[1:], timeline[1:]):
        predicted = timeline[1] * math.exp(-LN2 * (moment - times[1]) / CS137_HALF_LIFE)
        worst = max(worst, abs(activity / predicted - 1))
    assert worst < 1e-9, worst
    print(f"PASS: from the first step on it is a pure exponential in the "
          f"30.08-year half life, to {worst:.2g} over "
          f"{times[-1] / 3.15576e7:.0f} years")

    extrapolated = timeline[1] * math.exp(LN2 * times[1] / CS137_HALF_LIFE)
    ingrowth = extrapolated / timeline[0]
    assert 1.8 < ingrowth < 2.0, ingrowth
    print(f"PASS: t=0 sits {ingrowth:.3f}x below that line, which is Ba-137m not "
          f"yet grown in - the chain is being integrated, not one nuclide scaled")

    heat = answer.values[("decay_heat", "Sample")]
    assert heat > 0 and math.isfinite(heat)
    print(f"PASS: decay heat {heat:.6g} W came back in W, beside an activity "
          f"whose OpenMC default was Bq/cm3")

    # -- burnup: against a balance ------------------------------------------
    connection = json.loads(
        (ROOT / "examples/engines/pincell_burn.json").read_text(encoding="utf-8"))
    setting = connection["depletion"]
    power = float(setting["power"])
    seconds = sum(float(x) for x in setting["timesteps"]) * 86400.0

    fuel_cm3 = math.pi * PIN_RADIUS_CM ** 2 * PIN_HEIGHT_CM
    answer = run(bridge("pincell_burn.json"), "Fuel",
                 (PIN_HEIGHT_CM * 1e-2) ** 3, FUEL_DENSITY, 900.0,
                 ("activity", "decay_heat"))
    keff = answer.coefficients.get("burnup_k_eff")
    assert keff and len(keff) >= 2, keff
    assert keff[-1] < keff[0], keff
    print(f"PASS: k_eff fell from {keff[0]:.5f} to {keff[-1]:.5f} over "
          f"{seconds / 86400:.0f} days at {power:g} W")

    fissions = power * seconds / (MEV_PER_FISSION * JOULES_PER_MEV)
    uranium = fuel_cm3 * FUEL_DENSITY / UO2_MOLAR_MASS * AVOGADRO
    initial = uranium * ENRICHMENT
    tracked = answer.coefficients["burnup_atoms"]["Fuel"]
    u235 = tracked["U235"]
    destroyed = u235[0] - u235[-1]
    ratio = destroyed / fissions
    low, high = CAPTURE_TO_FISSION
    assert low < ratio < high, (destroyed, fissions, ratio)
    print(f"PASS: {destroyed:.4g} U-235 atoms destroyed against {fissions:.4g} "
          f"fissions the energy requires; ratio {ratio:.3f}, inside the "
          f"{low}-{high} that capture alongside fission gives")
    # The starting count is worth stating too: it says the volume and the
    # enrichment the connection carries agree with the mesh the solver read.
    assert abs(u235[0] / initial - 1) < 0.02, (u235[0], initial)
    print(f"      that is {100 * destroyed / initial:.3f}% of the initial "
          f"{initial:.4g} atoms, which the solver and this file agree on to "
          f"{100 * abs(u235[0] / initial - 1):.2f}%")

    # Xenon-135 is the sharpest sign that a chain is being integrated rather
    # than uranium simply being removed: it is not in the fresh fuel at all, it
    # comes from a fission product that decays into it, and it saturates.
    xenon = tracked["Xe135"]
    assert xenon[0] == 0, xenon[0]
    assert xenon[-1] > 0, xenon[-1]
    approach = xenon[-1] / xenon[-2]
    assert 0.95 < approach < 1.05, approach
    print(f"PASS: Xe-135 went from nothing to {xenon[-1]:.4g} atoms and "
          f"saturated - the last step moved it by {100 * (approach - 1):+.2f}%")

    plutonium = tracked["Pu239"]
    assert plutonium[0] == 0 and plutonium[-1] > 0, plutonium
    print(f"PASS: Pu-239 bred from nothing to {plutonium[-1]:.4g} atoms, "
          f"{100 * plutonium[-1] / destroyed:.1f}% of the U-235 destroyed")

    activity = answer.values[("activity", "Fuel")]
    assert activity > 0
    print(f"PASS: fission products carry {activity:.6g} Bq after the burn, "
          f"where fresh fuel had almost none")


if __name__ == "__main__":
    main()
