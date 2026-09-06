"""Blocks that already existed, now reachable from a study.

None of this is new physics. It is the physics that was already in g4blocks and
g4physics, translated into the catalog's vocabulary so a study can ask for it.
"""
import g4gen, g4regions, g4molecule, g4domain, g4system, g4blocks, g4catalog


def water_body(name="Core"):
    cfg = g4gen.default_config()
    cfg["volumes"] = [{"name": name, "shape": "box",
                       "params": {"half_x": 5.0, "half_y": 5.0, "half_z": 5.0},
                       "unit": "cm", "material": "G4_WATER", "mother": "World",
                       "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
                       "color": "0.2 0.5 1 0.5", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(cfg)
    spec.regions[name].mixture = g4molecule.material("Light water").mixture()
    spec.solver.update({"integrator": "ros2", "t_end": 600.0, "dt": 10.0})
    return spec


def run(domains, heat=3000.0, t_end=600.0):
    spec = water_body()
    model = g4system.System("wrapped")
    model.solver.update({"integrator": "ros2", "t_end": t_end, "dt": 10.0})
    coupled = g4domain.CoupledModel("model", spec, domains)
    coupled.use_temperature_curves = False
    model.add(coupled)
    coupled.configure()
    model.add(g4blocks.Constant("q", {"value": heat}))
    model.connect("q", "out", "model", "heat_source@Core")
    return model.run(), coupled


print("how many methods a study can actually ask for:")
built = [(cap.id, m.id) for cap in g4catalog.CAPABILITIES
         for m in cap.methods if m.ready()]
print("   %d of %d\n" % (len(built),
                         sum(len(c.methods) for c in g4catalog.CAPABILITIES)))

# ---------------------------------------------------------------------------
print("1. a trip watching the temperature (threshold block)")
trip = g4domain.DOMAINS["trips.threshold"](
    where=["Core"], params={"watch": "temperature", "limit": 330.0})
result, _ = run([g4domain.HeatLumped(), trip])
state = result.series("model.trip_state@Core")
T = result.series("model:Core:T")
fired = next((i for i, v in enumerate(state) if v > 0.5), None)
print("   temperature reached %.1f K" % T[-1])
print("   trip fired at t = %s s, T = %s K"
      % (result.t[fired] if fired is not None else "never",
         "%.1f" % T[fired] if fired is not None else "-"))
print("   -> %s\n" % ("it fired at the level"
                      if fired is not None else "*** NEVER FIRED ***"))

# ---------------------------------------------------------------------------
print("2. radiative loss to a cold ambient (thermal_link block)")
bare, _ = run([g4domain.HeatLumped()])
radiating = g4domain.DOMAINS["radiative_exchange.gray_ambient"](
    where=["Core"], params={"ambient_temperature": 293.15, "mode": "radiation",
                            "area": 0.06, "emissivity": 0.9})
cooled, _ = run([g4domain.HeatLumped(), radiating])
print("   without the loss: %.1f K" % bare.final("model:Core:T"))
print("   with it         : %.1f K" % cooled.final("model:Core:T"))
print("   -> %s\n" % ("heat is leaving"
                      if cooled.final("model:Core:T")
                      < bare.final("model:Core:T") - 0.5
                      else "*** NO EFFECT ***"))

# ---------------------------------------------------------------------------
print("3. a PID holding a setpoint (pid block)")
pid = g4domain.DOMAINS["control_loop.pid"](
    where=["Core"], params={"watch": "temperature", "setpoint": 320.0,
                            "kp": 1.0, "ki": 0.05})
result, _ = run([g4domain.HeatLumped(), pid])
signal = result.series("model.control_signal@Core")
T = result.series("model:Core:T")
print("   temperature %.1f -> %.1f K, controller output %.3f -> %.3f"
      % (T[0], T[-1], signal[0], signal[-1]))
print("   -> %s" % ("the controller responds to the error"
                    if abs(signal[-1] - signal[0]) > 1e-6
                    else "*** OUTPUT NEVER MOVED ***"))
