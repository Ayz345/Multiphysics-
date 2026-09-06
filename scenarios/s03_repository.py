"""
3. A deep geological repository, over a hundred thousand years.

Decay heat warms the canister, the canister corrodes in groundwater, the
bentonite swells around it, and eventually something gets out and has to be
followed to a person standing on the surface.

The whole chain in one run: an inventory, the heat it makes, the metal it eats
through, the dose it would give somebody, and what a release would do at the
fence line. What makes it a system problem rather than four calculations is
that the corrosion rate depends on the temperature the decay heat set, and the
decay heat is falling the whole time - so the canister is eaten fastest exactly
when it is hottest, which is early.
"""

import common as c


def build():
    spec = c.system([
        c.shell("Waste", 0.0, 20.0, material="G4_URANIUM_OXIDE",
                color="0.8 0.7 0.2 0.8"),
        c.shell("Canister", 20.0, 25.0, material="G4_Cu",
                color="0.75 0.45 0.2 0.7"),
        c.shell("Buffer", 25.0, 60.0, material="G4_CLAY",
                color="0.6 0.5 0.35 0.4"),
        c.shell("Rock", 60.0, 200.0, material="G4_CONCRETE",
                color="0.45 0.45 0.5 0.25"),
    ], world_half=400.0)

    # Everything arrives at the rock's own temperature. The heat-up is then
    # the model's answer rather than its starting condition.
    c.fill(spec, "Waste", "UO2, 4.95% enriched", temperature=285.0,
           chemistry=False)
    c.fill(spec, "Canister", "Copper", temperature=285.0, chemistry=False)
    c.fill(spec, "Buffer", mixture=c.mixture({
        "Silica": 0.55, "Alumina": 0.2, "Water": 0.25}), temperature=285.0)
    c.fill(spec, "Rock", "Ordinary concrete", temperature=285.0, fixed=True,
           chemistry=False)

    century = 3.156e9                       # a hundred years, in seconds
    s = c.study("Repository, 100 000 years", kind="transient",
                t_end=1000.0 * century, dt=century)
    s.schedule["rtol"] = 1e-5

    c.goal(s, "How hot does the canister get, and when?", "temperature",
           ["Canister"])
    c.goal(s, "How much copper is eaten in a hundred thousand years?",
           "wall_loss", ["Canister"])
    c.goal(s, "What dose would somebody at the surface see?", "ambient_dose",
           ["Waste"], against="dose_worker")
    c.goal(s, "And what would a release put in the air downwind?",
           "air_concentration", ["Waste"])

    c.use(s, "heat", "lumped", why="decay heat has to go somewhere")
    c.use(s, "decay_heat", "standard_curve", ["Waste"],
          why="the inventory is what makes this a problem at all",
          # Two tonnes of fuel that ran at about 50 MW in core, then sat in a
          # pond for fifty years before it came down here.
          rated_power=5.0e7,
          irradiation_time=1.4e8,          # about four and a half years in core
          cooling_time=1.6e9)              # fifty years in a pond first
    c.use(s, "corrosion", "parabolic", ["Canister"],
          why="anoxic groundwater on copper",
          # Copper in anoxic granitic groundwater: very slow, and the number is
          # the single most argued-over quantity in the whole safety case.
          kp0=2.0e-9, Q=45e3, k_linear=1e-13, Q_linear=45e3,
          pilling_bedworth=1.7)
    c.use(s, "depletion", "bateman", ["Waste"],
          why="the inventory decays while all this happens",
          # Caesium and strontium carry the heat and the dose for the first few
          # hundred years; americium takes over after that. Three nuclides is
          # not an inventory, and it is enough to show the shape.
          nuclides="\n".join(["Cs137 = 30.08 y", "Sr90 = 28.79 y",
                              "Am241 = 432.6 y", "Np237 = 2.144e6 y",
                              "Stable = stable"]),
          # Atom counts, not becquerels - the block integrates numbers of
          # nuclei and reports the activity. These are the atom counts behind
          # roughly 2.6e16, 1.8e16 and 4e14 Bq at emplacement.
          initial="\n".join(["Cs137 = 3.56e25", "Sr90 = 2.36e25",
                             "Am241 = 7.87e24"]),
          chain="\n".join(["Cs137 -> Stable : 1.0", "Sr90 -> Stable : 1.0",
                           "Am241 -> Np237 : 1.0", "Np237 -> Stable : 1.0"]))
    c.use(s, "shielding_dose", "line_of_sight", ["Waste"],
          why="an activity is not a dose to anybody",
          gamma_constant=1.4e-13, distance=500.0,
          mu=0.11, through="Rock", buildup=4.0)
    c.use(s, "dispersion", "gaussian_plume", ["Waste"],
          why="what a release would do at the fence",
          release_fraction_per_second=1e-14, wind_speed=3.0,
          distance=1000.0, release_height=1.0, stability="F")
    return s, spec


def main():
    c.banner(3, "Deep geological repository",
             "decay heat, canister corrosion, dose and release over 100 000 years")
    s, spec = build()
    result = c.run(s, spec)
    c.show(result)
    check = c.Check()
    print()

    clock = c.times(result)
    T = c.series(result, "temperature", "Canister")
    heat = c.series(result, "decay_heat", "Waste")
    if T and heat:
        hottest = max(range(len(T)), key=lambda i: T[i])
        print("   peak canister temperature %.1f K at %.0f years"
              % (T[hottest], clock[hottest] / 3.156e7))
        print("   decay heat %.0f W falling to %.1f W" % (heat[0], heat[-1]))
        check.that("the canister warms, peaks early, then cools back",
                   0 < hottest < 0.5 * len(T) and T[-1] < T[hottest],
                   "starts %.1f K, peaks %.1f K, ends %.1f K"
                   % (T[0], T[hottest], T[-1]))
        check.that("decay heat falls monotonically",
                   all(b <= a * 1.001 for a, b in zip(heat, heat[1:])))

    loss = c.final(result, "wall_loss", "Canister")
    activity = c.final(result, "activity", "Waste")
    dose = c.final(result, "ambient_dose", "Waste")
    air = c.final(result, "air_concentration", "Waste")

    print()
    if loss is not None:
        print("   copper eaten in 100 000 years: %.4g mm of a 50 mm wall"
              % (loss * 1000.0))
        check.that("the canister is not eaten through",
                   loss < 0.05, "%.4g m of 0.05 m" % loss)
    check.value("inventory left", activity, "Bq", low=0.0)
    check.value("dose at 500 m through the rock", dose, "Sv/h", low=0.0)
    check.value("downwind concentration if it leaked", air, "Bq/m3", low=0.0)

    a0 = c.series(result, "activity", "Waste")
    if a0 and a0[0] > 0:
        print("   inventory fell by a factor of %.3g" % (a0[0] / max(a0[-1], 1e-30)))
        check.that("the inventory decays away", a0[-1] < a0[0])

    print()
    print("   Where this stops. The corrosion law is extrapolated five orders")
    print("   of magnitude in time beyond any measurement, which is the honest")
    print("   description of every repository case ever made. Nothing here")
    print("   transports a radionuclide through the buffer - the release is a")
    print("   stated fraction, not a computed one - and the rock is a fixed")
    print("   temperature rather than a groundwater system.")
    return check.report()


if __name__ == "__main__":
    raise SystemExit(1 if main() else 0)
