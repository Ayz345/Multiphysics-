"""Study -> resolve -> compile -> run, with a foreign program in the loop."""
import os, sys, json
import g4gen, g4regions, g4molecule, g4catalog, g4study, g4compile, g4engine

HERE = os.path.dirname(os.path.abspath(__file__))

def make_spec():
    cfg = g4gen.default_config()
    cfg["volumes"] = [
        {"name": "Core", "shape": "tube",
         "params": {"rmin": 0.0, "rmax": 5.0, "half_z": 10.0}, "unit": "cm",
         "material": "G4_WATER", "mother": "World", "pos": {"x": 0, "y": 0, "z": 0},
         "pos_unit": "cm", "color": "0.2 0.5 1 0.5", "sensitive": True},
        {"name": "Clad", "shape": "tube",
         "params": {"rmin": 5.0, "rmax": 7.5, "half_z": 10.0}, "unit": "cm",
         "material": "G4_Fe", "mother": "World", "pos": {"x": 0, "y": 0, "z": 0},
         "pos_unit": "cm", "color": "0.8 0.8 0.8 0.5", "sensitive": False}]
    spec = g4regions.SystemSpec.from_config(cfg)
    spec.regions["Core"].mixture = g4molecule.material("Light water").mixture()
    spec.regions["Clad"].mixture = g4molecule.material("Zircaloy-4").mixture()
    spec.regions["Clad"].chemistry = False
    spec.regions["Clad"].damage = True
    spec.solver.update({"integrator": "ros2", "t_end": 600.0, "dt": 60.0})
    return spec

spec = make_spec()
view = g4catalog.SystemView(spec)

study = g4study.Study("Cladding under irradiation")
study.rigor = "design"
study.schedule.update({"t_end": 600.0, "dt": 60.0, "integrator": "ros2"})
study.goals.append(g4study.Goal(ask="How hot does the core get?",
                                quantity="temperature", where=["Core"], id="g1"))
study.goals.append(g4study.Goal(ask="How much damage does the cladding take?",
                                quantity="dpa", where=["Clad"], id="g2"))
study.resolve(view)

print("== what the resolver decided ==")
for row in study.will_run():
    print("   %-58s <- %s" % (row["what"], row["why"]))
print("== questions it raised ==")
for hole in study.open:
    print("   [%s] %s" % (hole.kind, hole.question))

# Answer the radiation question with a foreign program rather than a number.
for hole in study.open:
    if hole.quantity in ("dose_rate", "niel_rate") and hole.kind == "choice":
        hole.answer = "none"
study.resolve(view)

study.engine_uses.append(g4study.EngineUse(
    engine="openmc", usage="per_step",
    produces=["dose_rate", "niel_rate"],
    params={"command": '"%s" "%s"' % (sys.executable,
                                      os.path.join(HERE, "helper_neutronics.py")),
            "needs": ["temperature"]},
    why="the user pointed it at a transport code"))
for quantity in ("dose_rate", "niel_rate"):
    for region in ("Core", "Clad"):
        study.couplings.append(g4study.Coupling(
            quantity=quantity, source="engine:openmc:per_step",
            target="domain:heat" if quantity == "dose_rate" else "domain:lattice_damage",
            where=region, cadence="macro"))

plan = g4compile.compile_study(study, spec)
print("\n== the plan ==")
for line in plan.describe():
    print("   " + line)
print("   problems:", plan.problems or "none")
print("   notes:", plan.notes or "none")

if plan.ready():
    result = plan.run()
    print("\n== it ran ==")
    # Read the published quantity, not a state slot. Which heat method the
    # resolver picked decides whether the slot is called T or T1..Tn, and this
    # check is about the engine loop rather than about that choice.
    for name in ("model.temperature@Core", "model:Clad:dpa"):
        print("   %-22s %.6g" % (name, result.final(name)))
    print("   engine invocations logged:",
          len(plan.engines["engine:openmc:per_step"].log_lines))
    # the engine's answer depended on the temperature the model reached
    t = result.t
    dose = result.series("engine_openmc_per_step.dose_rate@Core")
    temp = result.series("model.temperature@Core")
    print("\n   the loop closed - the engine saw the model's temperature:")
    for i in (0, len(t)//3, 2*len(t)//3, len(t)-1):
        print("      t=%6.0fs   T=%8.3f K   -> dose_rate=%9.4f Gy/s"
              % (t[i], temp[i], dose[i]))
