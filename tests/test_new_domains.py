"""Every domain added in the build-out, exercised once.

Not a proof that any of the physics is right - the scenario files are where a
number gets looked at. This is the cheaper check underneath: that each domain
claims its state, runs without raising, and produces something that moves. A
domain that silently produces a flat zero passes no useful test and is the
failure this app is most prone to, so "it moved" is the assertion.
"""

import g4gen, g4regions, g4molecule, g4domain, g4system, g4catalog


def body(name="Part", material="316 stainless steel", temperature=800.0,
         half=5.0, extra=()):
    cfg = g4gen.default_config()
    volumes = [{"name": name, "shape": "box",
                "params": {"half_x": half, "half_y": half, "half_z": half},
                "unit": "cm", "material": "G4_Fe", "mother": "World",
                "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
                "color": "0.7 0.7 0.7 0.5", "sensitive": False}]
    volumes.extend(extra)
    cfg["volumes"] = volumes
    spec = g4regions.SystemSpec.from_config(cfg)
    for volume in volumes:
        spec.regions[volume["name"]].mixture = \
            g4molecule.material(material).mixture()
        spec.regions[volume["name"]].temperature = temperature
    return spec


def run(domains, spec=None, t_end=3600.0, dt=60.0, sources=None):
    spec = spec or body()
    model = g4system.System("smoke")
    model.solver.update({"integrator": "ros2", "t_end": t_end, "dt": dt})
    coupled = g4domain.CoupledModel("model", spec, domains)
    model.add(coupled)
    coupled.configure()
    for port, value in (sources or {}).items():
        import g4blocks
        tag = "src_" + port.replace("@", "_").replace(".", "_")
        model.add(g4blocks.Constant(tag, {"value": value}))
        model.connect(tag, "out", "model", port)
    return model.run()


def moved(result, name):
    try:
        series = result.series(name)
    except KeyError:
        return None
    if not series:
        return None
    return max(series) - min(series)


CHECKS = []


def check(label, result, name, expect_movement=True):
    change = moved(result, name)
    if change is None:
        CHECKS.append((label, False, "no signal %r" % name))
        return None
    ok = (change > 0) if expect_movement else True
    CHECKS.append((label, ok, "%s spans %.4g, ends %.6g"
                   % (name, change, result.final(name))))
    return result.final(name)


D = g4domain.DOMAINS

# -- mechanics --------------------------------------------------------------
result = run([g4domain.HeatLumped(),
              D["thermal_stress.constrained_1d"](params={
                  "stress_free_temperature": 300.0}),
              D["creep.norton"](params={"A": 1e-6, "n": 5.0, "Q": 280e3}),
              D["creep.larson_miller"](params={"lmp_a": 26000.0,
                                               "lmp_b": 4000.0}),
              D["fatigue.miner"](params={"cycles_per_second": 1.0,
                                         "stress_amplitude": 1.2e8}),
              D["crack_growth.paris"](params={"cycles_per_second": 1.0,
                                              "stress_range": 1.5e8,
                                              "C": 3e-12, "m": 3.0,
                                              "a0": 1e-3})],
             sources={"heat_source@Part": 200.0})
check("thermal stress rises with temperature", result, "model.stress_vm@Part")
check("creep strain accumulates", result, "model:Part:eps_cr")
check("creep life is consumed", result, "model:Part:life")
check("fatigue usage accumulates", result, "model:Part:usage")
check("a crack grows", result, "model:Part:a")
check("stress intensity is reported", result, "model.stress_intensity@Part")

# -- matter -----------------------------------------------------------------
result = run([g4domain.HeatLumped(),
              D["corrosion.parabolic"](params={"kp0": 1e-4, "Q": 140e3}),
              D["phase_transformation.jmak"](params={"k0": 1e4, "Q": 100e3}),
              D["grain_growth.power_law"](params={"k0": 1e-2, "Q": 200e3})],
             sources={"heat_source@Part": 500.0})
check("an oxide grows", result, "model:Part:x")
check("wall is lost under it", result, "model:Part:loss")
check("a phase transforms", result, "model:Part:X")
check("grains coarsen", result, "model:Part:d")

# Melting, with enough power to reach the melting point.
result = run([g4domain.HeatLumped(),
              D["phase_change.enthalpy"](params={"melting_point": 1700.0,
                                                 "mushy_width": 30.0,
                                                 "latent_heat": 2.7e5})],
             sources={"heat_source@Part": 4.0e5}, t_end=1200.0, dt=10.0)
check("it melts", result, "model.melt_fraction@Part")

# -- gas out of a solid -----------------------------------------------------
result = run([g4domain.HeatLumped(),
              D["gas_release.booth"](params={"production_rate": 1e-6,
                                             "D0": 1e-8, "Q": 200e3,
                                             "grain_radius": 5e-6,
                                             "free_volume": 1e-5})],
             sources={"heat_source@Part": 100.0})
check("gas is made", result, "model:Part:generated")
check("some of it gets out", result, "model:Part:released")
check("it raises a pressure", result, "model.gas_pressure@Part")

# -- fluids -----------------------------------------------------------------
result = run([g4domain.HeatLumped(),
              D["flow_network.natural_circulation"](params={
                  "cold_temperature": 300.0, "K": 20.0, "height": 3.0}),
              D["two_phase.correlation"](params={
                  "saturation_temperature": 600.0})],
             sources={"heat_source@Part": 3000.0})
check("buoyancy drives a flow", result, "model.mass_flow@Part")
check("a CHF margin is reported", result, "model.chf_ratio@Part",
      expect_movement=False)

# -- electrical -------------------------------------------------------------
result = run([g4domain.HeatLumped(),
              D["joule_heating.resistive"](params={"alpha_resistivity": 0.004}),
              D["battery_ageing.empirical_fade"](params={"capacity_Ah": 5.0}),
              D["reliability.degradation_linked"](params={
                  "failure_rate": 1e-6, "a_fatigue": 50.0}),
              D["fatigue.miner"](params={"cycles_per_second": 0.1,
                                         "stress_amplitude": 1.5e8}),
              D["thermal_stress.constrained_1d"](params={
                  "stress_free_temperature": 800.0})],
             spec=body(material="Copper", temperature=305.0),
             sources={"current@Part": 300.0}, t_end=36000.0, dt=600.0)
check("a current heats it", result, "model.temperature@Part")
check("resistance follows temperature", result, "model.resistance@Part")
check("a cell fades", result, "model:Part:fade")
check("survival falls as damage accumulates", result, "model:Part:S")

# -- nuclear ----------------------------------------------------------------
result = run([g4domain.HeatLumped(),
              D["decay_heat.standard_curve"](params={
                  "rated_power": 3.0e3, "irradiation_time": 4.7e7,
                  "cooling_time": 100.0}),
              D["radiative_exchange.gray_ambient"](params={
                  "ambient_temperature": 300.0, "mode": "radiation",
                  "area": 0.06, "emissivity": 0.8})],
             t_end=86400.0, dt=600.0)
check("decay heat falls with time", result, "model.decay_heat@Part")
check("and it warms the body", result, "model.temperature@Part")

result = run([g4domain.HeatLumped(),
              D["heat_load.profile"](params={"shape": "pulse", "value": 5000.0,
                                             "start": 100.0, "width": 200.0})],
             t_end=1000.0, dt=10.0)
check("a pulse arrives and stops", result, "model.heat_source@Part")

# -- biology ----------------------------------------------------------------
spec = body(material="PMMA (Perspex)", temperature=310.0)
result = run([D["biological_response.linear_quadratic"](params={
                  "alpha": 0.3, "beta": 0.03, "clonogens": 1e7}),
              D["dose_schedule.profile"](params={
                  "shape": "train", "value": 0.5, "width": 4.0,
                  "period": 86400.0, "start": 0.0})],
             spec=spec, t_end=32.0 * 86400.0, dt=600.0)
check("dose accumulates", result, "model:Part:D")
check("survival falls", result, "model.survival_fraction@Part")
check("tumour control rises", result, "model.tcp@Part")

# -- the ones no scenario happens to use ------------------------------------
#
# A domain nothing exercises is a domain nothing tests. These are the ones the
# twenty systems in scenarios/ do not reach, checked here so that being
# unfashionable is not the same as being unverified.

result = run([g4domain.HeatLumped(),
              D["flow_network.resistance"](params={
                  "pressure_rise": 2.5e5, "K": 12.0, "flow_area": 0.02,
                  "density": 998.0}),
              D["species_transport.profile_1d"](params={
                  "nodes": 12, "D0": 3e-7, "Ea": 0.55,
                  "inlet_concentration": 1.0, "outlet_concentration": 0.0})],
             sources={"heat_source@Part": 400.0})
check("a stated head drives a flow", result, "model.mass_flow@Part",
      expect_movement=False)
check("and a velocity with it", result, "model.velocity@Part",
      expect_movement=False)
check("a species works through a wall", result, "model.concentration@Part")
check("and comes out the far side", result, "model.permeation_flux@Part")

# Decay heat from an inventory the model is actually integrating, rather than
# from a correlation - the honest version of the same quantity.
result = run([g4domain.HeatLumped(),
              D["depletion.bateman"](params={
                  "nuclides": "\n".join(["Co60 = 5.27 y", "Ni60 = stable"]),
                  "initial": "Co60 = 4.0e22",
                  "chain": "Co60 -> Ni60 : 1.0"}),
              D["decay_heat.from_inventory"](params={
                  "mean_decay_energy": 2.5, "local_fraction": 0.9}),
              D["shielding_dose.line_of_sight"](params={
                  "gamma_constant": 3.5e-13, "distance": 2.0,
                  "mu": 5.0, "through": "Part", "buildup": 3.0})],
             t_end=3.156e8, dt=3.156e6)
check("an inventory makes heat", result, "model.decay_heat@Part")
check("and a dose to somebody standing there", result,
      "model.ambient_dose@Part")
check("both fall as it decays", result, "model.activity@Part")

# The remaining schedule shapes, on the quantities they exist for.
result = run([g4domain.HeatLumped(),
              D["flux_schedule.profile"](params={
                  "shape": "ramp", "value": 5e13, "start": 100.0,
                  "width": 400.0}),
              D["electrical_load.profile"](params={
                  "shape": "train", "value": 12.0, "width": 60.0,
                  "period": 200.0}),
              D["battery_ageing.empirical_fade"](params={"capacity_Ah": 8.0}),
              D["semiconductor_damage.lifetime_damage"]()],
             spec=body(material="Silicon", temperature=300.0),
             t_end=1200.0, dt=10.0)
check("a flux ramps up and holds", result, "model.neutron_flux@Part")
check("a current cycles", result, "model.current@Part")
check("the fluence it delivers ages a semiconductor", result,
      "model.carrier_lifetime@Part")
check("and the current charges a cell", result, "model:Part:soc")

# A drive that can only move so fast, with the position in the state vector.
import g4motion
spec = body(material="Boron carbide, 90% B-10", temperature=300.0)
spec.regions["Part"].motions = [g4motion.Motion(
    target="pos.z", expression="40", minimum=0.0, maximum=40.0)]
result = run([g4domain.HeatLumped(),
              D["motion.rate_limited"](params={"speed": 0.5, "lag": 2.0}),
              D["motion.scheduled"]()],
             spec=spec, t_end=300.0, dt=5.0)
check("a rate-limited drive travels toward its demand", result,
      "model:Part:pos")
moved_to = result.final("model:Part:pos")
CHECKS.append(("and arrives without overshooting the demand",
               0.0 < moved_to <= 40.0 + 1e-9,
               "0 -> %.2f of a 40 demand, in 300 s at 0.5 /s" % moved_to))

# Creep by Norton, with the stress relaxation that makes it a feedback loop.
result = run([g4domain.HeatLumped(),
              D["thermal_stress.constrained_1d"](params={
                  "stress_free_temperature": 300.0, "constraint": 0.05}),
              D["creep.norton"](params={"A": 2e-2, "n": 5.0, "Q": 280e3,
                                        "relaxation": True})],
             sources={"heat_source@Part": 300.0})
check("creep strain accumulates under Norton", result, "model:Part:eps_cr")
check("and relaxes the stress that drove it", result,
      "model.stress_relaxation@Part")
stress = result.series("model.stress_vm@Part")
CHECKS.append(("so the stress comes down rather than only up",
               stress[-1] < max(stress),
               "peaks %.3g Pa, ends %.3g Pa" % (max(stress), stress[-1])))


# -- the catalog and the domains must agree ---------------------------------
#
# Both describe the same physics and both are written by hand, which is the
# shape every drift in this app has taken. These are the cheap checks that
# catch it: a quantity named by nobody, a criterion on a quantity that does not
# exist, a capability in a field the interview cannot label.

known_fields = {f for f, _label in g4catalog.FIELDS}
CHECKS.append(("every capability is in a field the interview can label",
               not [c.id for c in g4catalog.CAPABILITIES
                    if c.field not in known_fields],
               "%d fields" % len(known_fields)))

unknown = sorted({q for cap in g4catalog.CAPABILITIES
                  for q in list(cap.provides) + list(cap.requires)
                  if g4catalog.quantity(q) is None})
CHECKS.append(("every quantity a capability names is in the vocabulary",
               not unknown, ", ".join(unknown) or "%d quantities"
               % len(g4catalog.QUANTITIES)))

unknown = sorted({q for cls in g4domain.DOMAINS.values()
                  for q in tuple(cls.PROVIDES) + tuple(cls.REQUIRES)
                  + tuple(cls.PUBLISHES)
                  if g4catalog.quantity(q) is None})
CHECKS.append(("every quantity a domain names is in the vocabulary too",
               not unknown, ", ".join(unknown) or "all of them"))

unknown = [k.id for k in g4catalog.CRITERIA
           if g4catalog.quantity(k.quantity) is None]
CHECKS.append(("every criterion measures something that exists",
               not unknown, ", ".join(unknown) or "%d criteria"
               % len(g4catalog.CRITERIA)))

# And the one that caught four unreachable goals: a backend that produces a
# quantity its capability does not declare cannot be found by the resolver.
undeclared = []
for cls in g4domain.DOMAINS.values():
    cap = g4catalog.capability(cls.CAPABILITY)
    if cap is None:
        continue
    for quantity in tuple(cls.PROVIDES) + tuple(cls.PUBLISHES):
        if quantity not in cap.provides:
            undeclared.append("%s -> %s" % (cls.ID, quantity))
CHECKS.append(("no backend produces a quantity its capability hides",
               not undeclared, ", ".join(undeclared[:4]) or "checked "
               "%d domains" % len(g4domain.DOMAINS)))

CHECKS.append(("nothing registered a backend the catalog does not offer",
               not g4catalog.drift(), "; ".join(g4catalog.drift()) or "none"))


# -- summary ----------------------------------------------------------------
print("smoke test of the domains added in the build-out")
print()
bad = 0
for label, ok, detail in CHECKS:
    if not ok:
        bad += 1
    print("   %s %-42s %s" % ("ok  " if ok else "BAD ", label, detail))
print()
built = [(c.id, m.id) for c in g4catalog.CAPABILITIES for m in c.methods
         if m.ready()]
print("   %d of %d catalog methods can be built"
      % (len(built), sum(len(c.methods) for c in g4catalog.CAPABILITIES)))
print("   %d domains registered" % len(g4domain.DOMAINS))
if g4domain.EXTENSION_PROBLEMS:
    print("   modules that failed to load:", g4domain.EXTENSION_PROBLEMS)
    bad += 1
print()
print("ALL MOVED" if not bad else "%d did not" % bad)
raise SystemExit(1 if bad else 0)
