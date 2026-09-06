"""The point of all of it: resolve the transient, run the engine rarely.

The rod withdraws over two seconds on its own formula. The transport code says
what a centimetre of rod is worth and what the Doppler coefficient is, and is
asked about ten times in twenty seconds. Everything fast happens in the state
vector between those calls.
"""
import g4gen, g4regions, g4molecule, g4motion, g4system, g4domain, g4engine

CALLS = {"n": 0, "at": []}


class Transport(g4engine.AnalyticAdapter):
    def evaluate(self, request, ctx=None):
        CALLS["n"] += 1
        CALLS["at"].append(round(request.t1, 3))
        return g4engine.Response(coefficients={
            "alpha_fuel": -2.5e-5,            # per kelvin
            "alpha_rod": 5.0e-5,              # per centimetre of withdrawal
            "generation_time": 2.0e-5,
        })


def build(dt, engine_every):
    CALLS["n"], CALLS["at"] = 0, []
    cfg = g4gen.default_config()
    cfg["volumes"] = [
        {"name": "Core", "shape": "tube",
         "params": {"rmin": 0.0, "rmax": 5.0, "half_z": 10.0}, "unit": "cm",
         "material": "G4_WATER", "mother": "World",
         "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
         "color": "0.2 0.5 1 0.5", "sensitive": True},
        {"name": "Rod", "shape": "tube",
         "params": {"rmin": 0.0, "rmax": 1.0, "half_z": 10.0}, "unit": "cm",
         "material": "G4_B", "mother": "World",
         "pos": {"x": 0, "y": 0, "z": -40.0}, "pos_unit": "cm",
         "color": "0.9 0.6 0.2 0.6", "sensitive": False}]
    spec = g4regions.SystemSpec.from_config(cfg)
    spec.regions["Core"].mixture = g4molecule.material("UO2, 4.95% enriched").mixture()
    spec.regions["Rod"].mixture = g4molecule.material("Boron carbide, 90% B-10").mixture()
    # 40 cm of withdrawal over two seconds.
    spec.regions["Rod"].motions = [
        g4motion.Motion("pos.z", "-40 + 40 * min(t / 2, 1)")]

    model = g4system.System("prompt")
    model.solver.update({"integrator": "ros2", "t_end": 20.0, "dt": dt})
    kinetics = g4domain.PointKinetics(
        where=["Core"],
        params={"rated_power": 5.0e4, "rod_body": "Rod",
                "rod_reference": -40.0, "reference_temperature": 293.15})
    coupled = g4domain.CoupledModel("model", spec,
                                    [g4domain.HeatLumped(where=["Core"]), kinetics])
    coupled.use_temperature_curves = False
    model.add(coupled)
    coupled.configure()

    adapter = Transport("transport", produces=[], needs=["temperature"])
    block = g4engine.EngineBlock("transport", adapter, "on_trigger",
                                 regions=["Core"], wants=[], every=engine_every)
    block.coefficient_sink = coupled
    block.snapshot_at = lambda t, u: [
        g4engine.RegionSnapshot.from_region(r) for r in coupled.regions]
    block.geometry_at = lambda t: spec.config_at(t)
    model.add(block)
    model.connect("model", "temperature@Core", "transport", "temperature@Core")
    return model.run()


print("rod: 40 cm out over 2 s, worth 5 pcm/cm = +200 pcm total")
print("Doppler -2.5 pcm/K, rated 50 kW, generation time 2e-5 s\n")

result = build(dt=0.05, engine_every=40)
print("solver step 0.05 s, transport asked every 40th step")
print("   transport calls: %d, at t = %s ..." % (CALLS["n"], CALLS["at"][:5]))
print("   model samples  : %d\n" % len(result.t))

n = result.series("model:Core:n")
T = result.series("model:Core:T")
rho = result.series("model.reactivity@Core")
print("   %8s %10s %14s %10s" % ("t (s)", "rho (pcm)", "power (x rated)", "T (K)"))
for moment in (0.0, 0.25, 0.5, 1.0, 1.5, 2.0, 3.0, 5.0, 10.0, 20.0):
    i = min(range(len(result.t)), key=lambda k: abs(result.t[k] - moment))
    print("   %8.2f %10.1f %14.4f %10.2f"
          % (result.t[i], rho[i], n[i], T[i]))
print("\n   peak power %.4f x rated at t = %.2f s"
      % (max(n), result.t[n.index(max(n))]))
print("   the rod ramp is resolved in %d samples, not %d"
      % (sum(1 for t in result.t if t <= 2.0), 2))
