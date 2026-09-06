"""A reactivity insertion: can the model follow it while transport runs rarely?

The rod is worth 200 pcm inserted over two seconds. Prompt response is in
milliseconds, Doppler feedback turns it round, delayed neutrons hold it. The
transport code supplies the coefficients and is called a handful of times.
"""
import g4gen, g4regions, g4molecule, g4system, g4blocks, g4domain, g4engine

CALLS = {"n": 0}


class Transport(g4engine.AnalyticAdapter):
    """Stands in for a transport code: reports coefficients, not a power."""

    def evaluate(self, request, ctx=None):
        CALLS["n"] += 1
        return g4engine.Response(
            values={},
            coefficients={
                "alpha_fuel": -2.5e-5,          # Doppler, per kelvin
                "generation_time": 2.0e-5,
                "beta_groups": [0.000215, 0.001424, 0.001274,
                                0.002568, 0.000748, 0.000273],
                "lambda_groups": [0.0124, 0.0305, 0.111, 0.301, 1.14, 3.01],
                # The rod is out by two seconds; worth +200 pcm once it is.
                "reactivity_external": 0.0020 * min(request.t1 / 2.0, 1.0),
            },
            log=["transport re-run at t=%.2f s" % request.t1])


def build(dt):
    CALLS["n"] = 0
    cfg = g4gen.default_config()
    cfg["volumes"] = [{"name": "Core", "shape": "tube",
                       "params": {"rmin": 0.0, "rmax": 5.0, "half_z": 10.0},
                       "unit": "cm", "material": "G4_WATER", "mother": "World",
                       "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
                       "color": "0.2 0.5 1 0.5", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(cfg)
    spec.regions["Core"].mixture = g4molecule.material("UO2, 4.95% enriched").mixture()

    model = g4system.System("excursion")
    model.solver.update({"integrator": "ros2", "t_end": 20.0, "dt": dt})
    kinetics = g4domain.PointKinetics(where=["Core"],
                                      params={"rated_power": 5.0e4})
    coupled = g4domain.CoupledModel("model", spec,
                                    [g4domain.HeatLumped(), kinetics])
    coupled.use_temperature_curves = False
    model.add(coupled)
    coupled.configure()

    adapter = Transport("transport", produces=[], needs=["temperature"])
    block = g4engine.EngineBlock("transport", adapter, "per_step",
                                 regions=["Core"], wants=[])
    block.coefficient_sink = coupled
    block.snapshot_at = lambda t, u: [
        g4engine.RegionSnapshot.from_region(r) for r in coupled.regions]
    block.geometry_at = lambda t: spec.config
    model.add(block)
    model.connect("model", "temperature@Core", "transport", "temperature@Core")
    return model.run(), coupled


print("rod worth +200 pcm inserted over 2 s, Doppler -2.5 pcm/K, rated 50 kW")
print("transport supplies coefficients only; kinetics is in the state vector\n")

for dt in (2.0, 1.0):
    result, coupled = build(dt)
    print("macro step %.0f s   -> transport called %d times, "
          "solver recorded %d samples" % (dt, CALLS["n"], len(result.t)))
    print("   %8s %14s %12s %12s" % ("t (s)", "power (x rated)", "T (K)", "rho (pcm)"))
    n = result.series("model:Core:n")
    T = result.series("model:Core:T")
    rho = result.series("model.reactivity@Core")
    for i in range(0, len(result.t), max(len(result.t) // 10, 1)):
        print("   %8.3f %14.4f %12.2f %12.1f"
              % (result.t[i], n[i], T[i], rho[i]))
    print("   peak power %.4f x rated, final %.4f\n"
          % (max(n), n[-1]))
