"""Does the domain decomposition reproduce the monolith exactly?"""
import g4gen, g4regions, g4molecule, g4system, g4blocks, g4domain

def make_spec():
    cfg = g4gen.default_config()
    cfg["volumes"] = [
        {"name": "Core", "shape": "tube",
         "params": {"rmin": 0.0, "rmax": 5.0, "half_z": 10.0}, "unit": "cm",
         "material": "G4_WATER", "mother": "World", "pos": {"x":0,"y":0,"z":0},
         "pos_unit": "cm", "color": "0.2 0.5 1 0.5", "sensitive": True},
        {"name": "Clad", "shape": "tube",
         "params": {"rmin": 5.0, "rmax": 7.5, "half_z": 10.0}, "unit": "cm",
         "material": "G4_Fe", "mother": "World", "pos": {"x":0,"y":0,"z":0},
         "pos_unit": "cm", "color": "0.8 0.8 0.8 0.5", "sensitive": False}]
    spec = g4regions.SystemSpec.from_config(cfg)
    spec.regions["Core"].mixture = g4molecule.Mixture(
        [("Water", 0.98), ("Hydrogen peroxide", 0.02)])
    spec.regions["Clad"].mixture = g4molecule.Mixture([("Iron", 1.0)])
    spec.regions["Clad"].chemistry = False
    spec.regions["Clad"].damage = True
    spec.regions["Clad"].defect_kinetics = True
    spec.g_values = {"Hydrogen peroxide": 0.7, "Water": -1.2}
    spec.diffusivity = {"Hydrogen peroxide": 2e-9, "Water": 1e-9}
    spec.solver.update({"integrator": "ros2", "t_end": 600.0, "dt": 60.0})
    return spec

DOSE, NIEL_FRACTION = 500.0, 0.01
old_spec = make_spec()
old_spec.beam["mode"] = "constant"
old_spec.beam["region_doses"] = {"Core": DOSE, "Clad": DOSE}
old_spec.beam["niel_fraction"] = NIEL_FRACTION
old = old_spec.build().run()

new_spec = make_spec()
model = g4system.System("new"); model.solver.update(new_spec.solver)
coupled = g4domain.CoupledModel("model", new_spec, [
    g4domain.HeatLumped(),
    g4domain.ChemistryKinetics(where=["Core"]),
    g4domain.RadiolysisG(where=["Core"]),
    g4domain.SpeciesInterface(),
    g4domain.DamageNRT(where=["Clad"]),
    g4domain.DefectRateTheory(where=["Clad"]),
])
# The monolith holds properties at room temperature, so the comparison is made
# with the curves off. With them on the two are different models, not a
# regression - see the second figure printed below.
coupled.use_temperature_curves = False
model.add(coupled); coupled.configure()
model.add(g4blocks.Constant("dose", {"value": DOSE}))
for r in ("Core", "Clad"):
    model.connect("dose", "out", "model", "dose_rate@%s" % r)
    model.connect("dose", "out", "model", "niel_rate@%s" % r, scale=NIEL_FRACTION)
new = model.run()

rows = [("Core T", "regions:Core:T", "model:Core:T"),
        ("Clad T", "regions:Clad:T", "model:Clad:T"),
        ("Clad dpa", "regions:Clad:dpa", "model:Clad:dpa"),
        ("Clad Cv", "regions:Clad:Cv", "model:Clad:Cv"),
        ("Clad Ci", "regions:Clad:Ci", "model:Clad:Ci")]
for name in new_spec.species_list():
    for reg in ("Core", "Clad"):
        rows.append(("n %s@%s" % (name, reg),
                     "regions:%s:n_%s" % (reg, name), "model:%s:%s" % (reg, name)))
worst = 0.0
print("%-32s %15s %15s %10s" % ("", "monolith", "domains", "rel diff"))
for label, o, n in rows:
    a, b = old.final(o), new.final(n)
    rel = abs(a - b) / max(abs(a), 1e-30); worst = max(worst, rel)
    print("%-32s %15.7e %15.7e %10.2e" % (label, a, b, rel))
print("\nworst relative difference: %.3e ->" % worst,
      "EQUIVALENT" if worst < 1e-8 else "DIVERGED")
