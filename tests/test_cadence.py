"""How often does anything actually talk to anything else?"""
import g4gen, g4regions, g4molecule, g4system, g4blocks, g4domain, g4engine

CALLS = {"engine": 0, "derivatives": 0, "engine_inputs": []}


class Counting(g4engine.AnalyticAdapter):
    def evaluate(self, request, ctx=None):
        CALLS["engine"] += 1
        CALLS["engine_inputs"].append(
            (round(request.t0, 1), round(request.t1, 1),
             round((request.inputs.get("temperature") or {}).get("Core", 0.0), 3)))
        return super().evaluate(request, ctx)


class CountingModel(g4domain.CoupledModel):
    def derivatives(self, t, y, u):
        CALLS["derivatives"] += 1
        return super().derivatives(t, y, u)


cfg = g4gen.default_config()
cfg["volumes"] = [{"name": "Core", "shape": "box",
                   "params": {"half_x": 5.0, "half_y": 5.0, "half_z": 5.0},
                   "unit": "cm", "material": "G4_WATER", "mother": "World",
                   "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
                   "color": "0.2 0.5 1 0.5", "sensitive": True}]
spec = g4regions.SystemSpec.from_config(cfg)
spec.regions["Core"].mixture = g4molecule.material("Light water").mixture()

T_END, DT = 300.0, 30.0
model = g4system.System("cadence")
model.solver.update({"integrator": "ros2", "t_end": T_END, "dt": DT})

coupled = CountingModel("model", spec, [g4domain.HeatLumped()])
model.add(coupled)
coupled.configure()

adapter = Counting("heater", produces=["heat_source"], needs=["temperature"],
                   formulas={"heat_source": "3000 - 2 * temperature"})
block = g4engine.EngineBlock("heater", adapter, "per_step",
                             regions=["Core"], wants=[("heat_source", "Core")])
block.snapshot_at = lambda t, u: [
    g4engine.RegionSnapshot.from_region(r) for r in coupled.regions]
block.geometry_at = lambda t: spec.config_at(t)
model.add(block)
model.connect("heater", "heat_source@Core", "model", "heat_source@Core")
model.connect("model", "temperature@Core", "heater", "temperature@Core")

result = model.run()

print("run: t_end = %.0f s, macro dt = %.0f s" % (T_END, DT))
print("  macro steps the clock takes         : %d" % int(T_END / DT))
print("  times the ENGINE was invoked        : %d" % CALLS["engine"])
print("  times the DOMAINS were evaluated    : %d" % CALLS["derivatives"])
print("  ratio, domain evals per engine call : %.1f"
      % (CALLS["derivatives"] / max(CALLS["engine"], 1)))
print()
print("what the engine saw, per invocation (t0, t1, temperature it was given):")
for row in CALLS["engine_inputs"]:
    print("   t0=%7.1f  t1=%7.1f   T=%8.3f" % row)
print()
print("the engine's output as the model saw it (held flat between calls):")
t = result.t
q = result.series("heater.heat_source@Core")
T = result.series("model:Core:T")
for i in range(0, len(t), max(len(t) // 12, 1)):
    print("   t=%7.1f   heat_source=%9.3f   T=%8.3f" % (t[i], q[i], T[i]))
