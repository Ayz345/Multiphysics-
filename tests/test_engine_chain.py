"""Two engines in series, plus one precomputed: the flow between codes."""
import os, sys
import g4gen, g4regions, g4molecule, g4study, g4compile, g4engine, g4system

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable

def make_spec():
    cfg = g4gen.default_config()
    cfg["volumes"] = [{"name": "Core", "shape": "box",
        "params": {"half_x": 5.0, "half_y": 5.0, "half_z": 5.0}, "unit": "cm",
        "material": "G4_WATER", "mother": "World", "pos": {"x":0,"y":0,"z":0},
        "pos_unit": "cm", "color": "0.2 0.5 1 0.5", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(cfg)
    spec.regions["Core"].mixture = g4molecule.material("Light water").mixture()
    spec.solver.update({"integrator": "ros2", "t_end": 300.0, "dt": 30.0})
    return spec

spec = make_spec()
study = g4study.Study("Chained engines")
study.schedule.update({"t_end": 300.0, "dt": 30.0, "integrator": "ros2"})
study.domains.append(g4study.Domain(capability="heat", method="lumped",
                                    where=["Core"], why="the test wants it"))

# A precomputed table: a leakage fraction worked out once, before the clock.
table = os.path.join(HERE, "leakage.json")
g4engine.write_table(table, {("k_eff", None): 1.02}, note="from a criticality run")
study.engine_uses.append(g4study.EngineUse(
    engine="openmc", usage="precompute", produces=["k_eff"],
    params={"path": table}, why="worked out once"))

# Engine A: neutronics. Reads k_eff (from the table), produces neutron_flux.
study.engine_uses.append(g4study.EngineUse(
    engine="openmc", usage="per_step", produces=["neutron_flux"],
    params={"command": '"%s" "%s"' % (PY, os.path.join(HERE, "helper_engine_a.py")),
            "needs": ["k_eff"]},
    why="a transport code"))

# Engine B: reads engine A's flux, produces the heating. Never sees engine A.
study.engine_uses.append(g4study.EngineUse(
    engine="fem", usage="per_step", produces=["heat_source"],
    params={"command": '"%s" "%s"' % (PY, os.path.join(HERE, "helper_engine_b.py")),
            "needs": ["neutron_flux"]},
    why="a thermal code"))
study.couplings.append(g4study.Coupling(
    quantity="heat_source", source="engine:fem:per_step", target="domain:heat",
    where="Core", cadence="macro"))

plan = g4compile.compile_study(study, spec)
print("== plan ==")
for line in plan.describe():
    print("   " + line)
print("   problems:", plan.problems or "none")
print("   notes:", plan.notes or "none")

print("\n== connections the compiler made ==")
for c in plan.model.connections:
    print("   %-34s -> %s" % ("%s.%s" % (c.src, c.src_port),
                              "%s.%s" % (c.dst, c.dst_port)))

result = plan.run()
print("\n== it ran ==")
names = ["engine_openmc_precompute.k_eff",
         "engine_openmc_per_step.neutron_flux@Core",
         "engine_fem_per_step.heat_source@Core",
         "model:Core:T"]
print("   %8s " % "t" + "".join("%28s" % n.split(".")[-1] for n in names))
for i in (0, len(result.t)//2, len(result.t)-1):
    row = "   %8.0f " % result.t[i]
    for n in names:
        row += "%28.5g" % result.series(n)[i]
    print(row)
