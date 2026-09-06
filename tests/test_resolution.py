"""Does the surrogate buy resolution, or only move the error around?

A strongly coupled case on purpose: the power falls hard as the body heats, so
holding it flat across a macro step is visibly wrong. The reference is the same
model with the engine called every second - 600 calls - which nobody would pay
for but which says where the answer really is.
"""
import g4gen, g4regions, g4molecule, g4system, g4blocks, g4domain, g4engine

CALLS = {"n": 0}


class Counting(g4engine.AnalyticAdapter):
    def evaluate(self, request, ctx=None):
        CALLS["n"] += 1
        return super().evaluate(request, ctx)


def run(dt, use_surrogate, formula):
    CALLS["n"] = 0
    cfg = g4gen.default_config()
    cfg["volumes"] = [{"name": "Core", "shape": "box",
                       "params": {"half_x": 5.0, "half_y": 5.0, "half_z": 5.0},
                       "unit": "cm", "material": "G4_WATER", "mother": "World",
                       "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
                       "color": "0.2 0.5 1 0.5", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(cfg)
    spec.regions["Core"].mixture = g4molecule.material("Light water").mixture()

    model = g4system.System("r")
    model.solver.update({"integrator": "ros2", "t_end": 600.0, "dt": dt})
    coupled = g4domain.CoupledModel("model", spec, [g4domain.HeatLumped()])
    coupled.use_temperature_curves = False
    model.add(coupled)
    coupled.configure()

    adapter = Counting("src", produces=["heat_source"], needs=["temperature"],
                       formulas={"heat_source": formula})
    block = g4engine.EngineBlock("src", adapter, "per_step", regions=["Core"],
                                 wants=[("heat_source", "Core")])
    block.snapshot_at = lambda t, u: [
        g4engine.RegionSnapshot.from_region(r) for r in coupled.regions]
    block.geometry_at = lambda t: spec.config
    if use_surrogate:
        block.surrogate = g4engine.Surrogate("src", produces=["heat_source"],
                                             needs=["temperature"],
                                             regions=["Core"])
        coupled.surrogates.append(block.surrogate)
    model.add(block)
    model.connect("src", "heat_source@Core", "model", "heat_source@Core")
    model.connect("model", "temperature@Core", "src", "temperature@Core")
    result = model.run()
    return result.final("model:Core:T"), CALLS["n"], block.surrogate


FORMULA = "8000 - 14 * temperature"
reference, ref_calls, _ = run(1.0, False, FORMULA)
print("reference: engine called every second")
print("   %d engine calls -> final T = %.4f K\n" % (ref_calls, reference))

print("%-8s %-14s %8s %12s %12s" % ("dt", "coupling", "calls", "final T", "error"))
rows = []
for dt in (60.0, 30.0, 10.0):
    for surrogate in (False, True):
        T, calls, sur = run(dt, surrogate, FORMULA)
        err = abs(T - reference)
        rows.append((dt, surrogate, calls, T, err, sur))
        print("%-8.0f %-14s %8d %12.4f %12.4f"
              % (dt, "surrogate" if surrogate else "held flat", calls, T, err))

print("\nerror cut, at identical engine cost:")
for dt in (60.0, 30.0, 10.0):
    held = next(r for r in rows if r[0] == dt and not r[1])
    sur = next(r for r in rows if r[0] == dt and r[1])
    factor = held[4] / sur[4] if sur[4] > 1e-12 else float("inf")
    print("   dt=%5.0f s  %8d calls both ways   %.4f K -> %.4f K   (%.0fx better)"
          % (dt, held[2], held[4], sur[4], factor))

sur = next(r for r in rows if r[0] == 30.0 and r[1])[5]
print("\n" + sur.report())
