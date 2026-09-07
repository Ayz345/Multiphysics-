"""Real pycalphad verification for the CALPHAD bridge.

Run with the interpreter that has pycalphad installed:

    .venv-engines/Scripts/python.exe tests/check_calphad_integration.py

Six checks, in order of how much they would tell you if they failed:

  1. The bridge reports what the solver said. Phase fractions against a direct
     `equilibrium()` call, so nothing is lost or rescaled on the way out.
  2. Mass balance. The phase fractions and the phase compositions the same
     equilibrium reports have to reproduce the alloy they came from - the lever
     rule - which is arithmetic the bridge does not perform and cannot fake.
  3. Closure. The fractions of the stable phases sum to one.
  4. Melting is bracketed and monotone between the two brackets.
  5. Two melting points against SGTE unary values that were not read out of
     this app: aluminium 933.47 K, zinc 692.68 K.
  6. `follow_composition` reads mass fractions off the body and lands on the
     same equilibrium as the equivalent stated mole fractions.

Then the whole thing again through the app's own path: a saved study, reopened,
compiled and run.

What this establishes is that the bridge drives pycalphad correctly and does
not distort its answer. It does not validate the Al-Zn database, and a database
is not evidence for an alloy it was not assessed for.
"""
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

# Unary melting points from the SGTE pure-element description, quoted here so
# the comparison is against a published number rather than against this run.
SGTE_MELTING = {"AL": 933.47, "ZN": 692.68}


def bridge(config, **params):
    adapter = g4engine.make_adapter("thermo", "equilibrium", dict(
        config=str(config), python=sys.executable,
        workdir=str(ROOT / "tests/calphad_validation"), **params))
    usable, why = adapter.available()
    assert usable, why
    adapter.prepare()
    return adapter


def ask(adapter, quantities, temperature, name="Body", elements=None):
    body = g4engine.RegionSnapshot(name, 1.0, 1000.0, 3.0, temperature,
                                   elements=elements or {})
    request = g4engine.Request([(q, name) for q in quantities], [body],
                               geometry={"volumes": [{"name": name}]})
    response = adapter.evaluate(request)
    assert not response.errors, response.errors
    return response


def melting_onset(adapter, low, high, tolerance=0.05):
    """Lowest temperature at which any liquid is stable, by bisection."""
    assert ask(adapter, ["melt_fraction"], low).values[("melt_fraction", "Body")] == 0
    assert ask(adapter, ["melt_fraction"], high).values[("melt_fraction", "Body")] > 0
    while high - low > tolerance:
        middle = 0.5 * (low + high)
        if ask(adapter, ["melt_fraction"], middle).values[("melt_fraction", "Body")] > 0:
            high = middle
        else:
            low = middle
    return 0.5 * (low + high)


def main():
    import json
    from pycalphad import Database, equilibrium, variables as v

    config = ROOT / "examples/engines/calphad.json"
    if not config.is_file():
        raise SystemExit("run examples/engines/make_calphad_case.py first")
    connection = json.loads(config.read_text(encoding="utf-8"))
    database = connection["database"]
    entry = connection["regions"]["Body"]
    phases, components = entry["phases"], entry["components"]
    adapter = bridge(config)

    # -- 1, 2, 3: against the solver itself, and against a mass balance -------
    temperature = 800.0
    answer = ask(adapter, ["melt_fraction", "phase_fraction.FCC_A1",
                           "phase_fraction.LIQUID"], temperature)
    dbf = Database(database)
    direct = equilibrium(dbf, sorted(components) + ["VA"], phases,
                         {v.T: temperature, v.P: entry["pressure"], v.N: 1.0,
                          v.X("ZN"): components["ZN"]})
    found = [str(p) for p in direct.Phase.values.reshape(-1)]
    moles = [float(x) for x in direct.NP.values.reshape(-1)]
    total = sum(x for p, x in zip(found, moles) if p and x == x)
    expected = {p: x / total for p, x in zip(found, moles) if p and x == x}

    worst = 0.0
    for phase, fraction in expected.items():
        reported = answer.values[(f"phase_fraction.{phase}", "Body")]
        worst = max(worst, abs(reported - fraction))
    assert worst < 1e-12, worst
    print(f"PASS: phase fractions match a direct pycalphad equilibrium "
          f"to {worst:.3g} absolute")

    composition = direct.X.values.reshape(len(found), -1)
    order = [str(c) for c in direct.component.values]
    balance = 0.0
    for index, phase in enumerate(found):
        if phase:
            balance += expected[phase] * float(composition[index][order.index("ZN")])
    residual = abs(balance - components["ZN"])
    assert residual < 1e-9, residual
    print(f"PASS: lever rule closes on the stated alloy; zinc balance "
          f"residual {residual:.3g}")

    closure = abs(sum(expected.values()) - 1.0)
    assert closure < 1e-12, closure
    reported_liquid = answer.values[("melt_fraction", "Body")]
    assert abs(reported_liquid - expected.get("LIQUID", 0.0)) < 1e-12
    assert 0 < reported_liquid < 1, reported_liquid
    print(f"PASS: stable phases sum to one within {closure:.3g}; at "
          f"{temperature:g} K this alloy is {reported_liquid:.6f} liquid")

    # -- 4: melting is bracketed and monotone --------------------------------
    assert ask(adapter, ["melt_fraction"], 600.0).values[("melt_fraction", "Body")] == 0.0
    assert ask(adapter, ["melt_fraction"], 1000.0).values[("melt_fraction", "Body")] == 1.0
    # Inside the mushy range for this alloy: solidus near 739 K, liquidus 836 K.
    steps = (760.0, 780.0, 800.0, 820.0)
    ladder = [ask(adapter, ["melt_fraction"], t).values[("melt_fraction", "Body")]
              for t in steps]
    assert all(0 < x < 1 for x in ladder), ladder
    assert all(b > a for a, b in zip(ladder, ladder[1:])), ladder
    print("PASS: melt fraction is 0 at 600 K, 1 at 1000 K and rises "
          "monotonically between: "
          + ", ".join(f"{t:.0f} K {x:.4f}" for t, x in zip(steps, ladder)))

    # -- 5: two melting points against published unary values ----------------
    for element, other in (("AL", "ZN"), ("ZN", "AL")):
        dilute = dict(connection)
        dilute["regions"] = {"Body": dict(entry, components={element: 1 - 1e-6,
                                                             other: 1e-6})}
        path = ROOT / "tests/calphad_validation/_dilute.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(dilute), encoding="utf-8")
        onset = melting_onset(bridge(path), 400.0, 1000.0)
        published = SGTE_MELTING[element]
        assert abs(onset - published) < 1.0, (element, onset, published)
        print(f"PASS: {element} melts at {onset:.2f} K against the SGTE unary "
              f"value {published} K ({abs(onset - published):.2f} K apart)")

    # -- 6: composition read off the body ------------------------------------
    masses = {e: dbf.refstates[e]["mass"] for e in ("AL", "ZN")}
    weight = {e: components[e] * masses[e] for e in ("AL", "ZN")}
    scale = sum(weight.values())
    followed = dict(connection)
    followed["regions"] = {"Body": {k: value for k, value in entry.items()
                                    if k != "components"}}
    followed["regions"]["Body"]["follow_composition"] = True
    path = ROOT / "tests/calphad_validation/_followed.json"
    path.write_text(json.dumps(followed), encoding="utf-8")
    live = ask(bridge(path), ["melt_fraction"], temperature,
               elements={e: w / scale for e, w in weight.items()})
    gap = abs(live.values[("melt_fraction", "Body")] - reported_liquid)
    assert gap < 1e-9, gap
    print(f"PASS: composition read off the body as mass fractions reaches the "
          f"same equilibrium, {gap:.3g} apart")

    # -- the app's own path --------------------------------------------------
    config_dict = g4gen.default_config()
    config_dict["volumes"] = [{"name": "Body", "shape": "box", "unit": "m",
                               "params": {"half_x": .5, "half_y": .5, "half_z": .5},
                               "material": "G4_Al", "mother": "World",
                               "pos": {"x": .5, "y": .5, "z": .5}, "pos_unit": "m"}]
    spec = g4regions.SystemSpec.from_config(config_dict)
    spec.regions["Body"].mixture = g4molecule.Mixture(
        [(g4molecule.lookup("Aluminium"), 1)], density=2.7)
    spec.regions["Body"].temperature = temperature
    study = g4study.Study("CALPHAD Al-Zn melt fraction verification")
    study.engine_uses = [g4study.EngineUse(
        "thermo", produces=["melt_fraction"],
        params={"config": "examples/engines/calphad.json",
                "workdir": "tests/calphad_validation"})]
    study.goals = [g4study.Goal(quantity="melt_fraction", where=["Body"])]
    study.schedule.update(t_end=1, dt=1)
    path = ROOT / "examples/engines/calphad_study.json"
    study.save(path, spec)
    opened = g4study.Study.load(path)
    plan = g4compile.compile_study(opened, opened.spec())
    assert plan.ready(), plan.problems
    result = plan.run()
    block = next(iter(plan.engines.values()))
    through_app = result.final(block.name + ".melt_fraction@Body")
    assert abs(through_app - reported_liquid) < 1e-12, (through_app, reported_liquid)
    print(f"PASS: saved study reopened, compiled, wired and ran through the app "
          f"path; melt fraction {through_app:.6f}")


if __name__ == "__main__":
    main()
