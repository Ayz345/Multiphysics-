"""Three couplings that used to be quietly missing.

Each of these failed silently rather than loudly, which is why they are worth a
check of their own: a rod that contributed no reactivity, a surrogate that
attributed one body's change to both, and a contact map that went stale the
moment anything moved.
"""
import g4gen, g4regions, g4molecule, g4motion, g4domain, g4engine, g4system


def spec_with(volumes, mixtures):
    cfg = g4gen.default_config()
    cfg["volumes"] = volumes
    spec = g4regions.SystemSpec.from_config(cfg)
    for name, material in mixtures.items():
        spec.regions[name].mixture = g4molecule.material(material).mixture()
    return spec


def tube(name, rmin, rmax, z=0.0, hz=10.0, colour="0.2 0.5 1 0.5"):
    return {"name": name, "shape": "tube",
            "params": {"rmin": rmin, "rmax": rmax, "half_z": hz},
            "unit": "cm", "material": "G4_WATER", "mother": "World",
            "pos": {"x": 0, "y": 0, "z": z}, "pos_unit": "cm",
            "color": colour, "sensitive": False}


# ---------------------------------------------------------------------------
print("1. a rod driven by feedback contributes reactivity")
spec = spec_with([tube("Core", 0.0, 5.0), tube("Rod", 0.0, 1.0, z=-40.0)],
                 {"Core": "UO2, 4.95% enriched",
                  "Rod": "Boron carbide, 90% B-10"})
# Position is a function of the core temperature, not of time.
spec.regions["Rod"].motions = [
    g4motion.Motion("pos.z", "-40 + 0.2 * (T_Core - 293.15)",
                    minimum=-40.0, maximum=0.0)]

kinetics = g4domain.PointKinetics(
    where=["Core"], params={"rated_power": 5.0e4, "rod_body": "Rod",
                            "rod_reference": -40.0})
model = g4system.System("feedback rod")
model.solver.update({"integrator": "ros2", "t_end": 20.0, "dt": 0.5})
coupled = g4domain.CoupledModel("model", spec,
                                [g4domain.HeatLumped(where=["Core"]), kinetics])
coupled.use_temperature_curves = False
model.add(coupled)
coupled.configure()
coupled.coefficients.update({"alpha_rod": 5.0e-5, "alpha_fuel": -2.5e-5,
                             "generation_time": 2.0e-5})
result = model.run()
rho = result.series("model.reactivity@Core")
T = result.series("model:Core:T")
moved = coupled.body_position("Rod", 20.0)
print("   core reached %.1f K, rod followed to %.2f cm" % (T[-1], moved))
print("   reactivity ranged %.1f to %.1f pcm" % (min(rho), max(rho)))
print("   -> %s\n" % ("the rod is in the loop"
                      if max(rho) - min(rho) > 1.0 else "*** STILL SILENT ***"))
assert max(rho) - min(rho) > 1.0, "feedback rod reactivity is silently constant"

# ---------------------------------------------------------------------------
print("2. a surrogate separates two inputs that move together")
sur = g4engine.Surrogate("two", produces=["dose_rate"],
                         needs=["temperature"], regions=["A", "B"])
# Truth: dose = 100 - 0.5*T_A + 0.2*T_B. Both move every call, so a secant
# would hand the whole change to each of them.
for ta, tb in ((300, 300), (320, 310), (350, 300), (330, 340), (360, 350)):
    dose = 100.0 - 0.5 * ta + 0.2 * tb
    sur.update({("temperature", "A"): float(ta), ("temperature", "B"): float(tb)},
               {("dose_rate", "A"): dose})
got_a = sur.slopes.get((("dose_rate", "A"), ("temperature", "A")))
got_b = sur.slopes.get((("dose_rate", "A"), ("temperature", "B")))
print("   fitted d/dT_A = %.4f (true -0.5), d/dT_B = %.4f (true +0.2)"
      % (got_a or 0.0, got_b or 0.0))
ok = (got_a is not None and abs(got_a + 0.5) < 1e-6
      and got_b is not None and abs(got_b - 0.2) < 1e-6)
print("   -> %s\n" % ("both recovered" if ok else "*** WRONG ***"))
assert ok, "surrogate did not recover the known independent response slopes"

# ---------------------------------------------------------------------------
print("3. the contact map follows a body that moves")
spec = spec_with([tube("Core", 0.0, 5.0), tube("Shell", 5.0, 7.5, z=0.0)],
                 {"Core": "Light water", "Shell": "Zircaloy-4"})
# The shell starts around the core and slides away along z.
spec.regions["Shell"].motions = [g4motion.Motion("pos.z", "0 + 3 * t")]
spec.solver.update({"dt": 1.0})
coupled = g4domain.CoupledModel("m", spec, [g4domain.HeatLumped()])
coupled.configure()
print("   at t=0  : %d contact(s)" % len(coupled.interfaces))
coupled.refresh_contacts(20.0)
print("   at t=20 : %d contact(s) after the shell slid %g cm away"
      % (len(coupled.interfaces), 3 * 20))
print("   -> %s" % ("the map is re-measured"
                    if len(coupled.interfaces) == 0 else
                    "still touching - check the geometry, not the code"))
assert len(coupled.interfaces) == 0, "moving bodies retained a stale thermal contact"
