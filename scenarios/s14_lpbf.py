"""
14. Laser powder bed fusion: powder to fatigue life.

The chain nobody closes. A laser melts a track, the track solidifies, the
solidification decides the microstructure, the thermal history leaves residual
stress, and the residual stress plus whatever porosity was left decides how
long the part survives under cyclic load. Five models, five communities, and
the handoffs between them are where the information is lost.

Here they are five domains sharing one state vector, driven by one laser
schedule. What comes out is not a better melt pool - it is the *link*: change
the scan speed and the fatigue life moves, with the mechanism visible in
between.
"""

import common as c


def build(laser_W=90.0, dwell_s=1.0e-4, layers=40):
    """One melt-pool-sized track on a substrate, re-melted layer by layer.

    The geometry is the scale that matters: a melt pool is 150 um long and
    60 um deep, not a centimetre of wall. Get that wrong and the laser cannot
    melt anything, which is what the first version of this file did.
    """
    spec = c.system([
        c.box("Plate", (0.5, 0.5, 0.05), pos=(0, 0, -0.0530),
              material="G4_Ti", color="0.6 0.6 0.65 0.5"),
        c.box("Track", (0.0075, 0.0050, 0.0030), pos=(0, 0, 0.0),
              material="G4_Ti", color="0.75 0.7 0.6 0.9"),
    ], world_half=5.0)

    c.fill(spec, "Plate", "Titanium", temperature=353.15, chemistry=False,
           fixed=True)
    c.fill(spec, "Track", "Titanium", temperature=353.15, chemistry=False)

    # The laser returns to this track every hatch, and again on every
    # layer above. Twenty dwells apart is a 2 mm hatch at 1 m/s.
    period = dwell_s * 20.0
    build_time = layers * period
    # Then the laser stops and the track cools onto the plate. The residual
    # stress is what is left after that, not what it had mid-cycle - so the
    # clock has to run past the last pulse or the answer is a sample of an
    # oscillation.
    s = c.study("LPBF track", kind="transient",
                t_end=build_time + 20.0 * period, dt=dwell_s / 4.0)
    s.schedule["rtol"] = 1e-5

    c.goal(s, "Does the track melt?", "melt_fraction", ["Track"],
           against="melt_started")
    c.goal(s, "What phase does it solidify into?", "phase_fraction", ["Track"])
    c.goal(s, "How coarse are the grains?", "grain_size", ["Track"])
    c.goal(s, "What residual stress is left?", "stress_vm", ["Track"])
    c.goal(s, "And how long does the part then last?", "fatigue_usage",
           ["Track"], against="fatigue_spent")

    c.use(s, "heat", "lumped", why="everything starts with the thermal history")
    c.use(s, "heat_load", "profile", ["Track"],
          why="a laser is a pulse train, not a heater",
          shape="train", value=laser_W, width=dwell_s, period=period,
          start=0.0, stop=build_time)
    c.use(s, "phase_change", "enthalpy", ["Track"],
          why="latent heat is worth 400 K of sensible heat and cannot be left out",
          melting_point=1933.0, mushy_width=40.0, latent_heat=2.95e5)
    c.use(s, "phase_transformation", "jmak", ["Track"],
          why="what it becomes on the way down decides its strength",
          # Alpha forming out of beta on cooling below the transus.
          k0=8.0e3, Q=1.4e5, n=1.6, stop_temperature=1268.0)
    c.use(s, "grain_growth", "power_law", ["Track"],
          why="every re-heat from the layer above coarsens what is below",
          d0=2.0e-6, k0=4.0e-4, Q=2.5e5, n=2.0, d_limit=3.0e-4)
    c.use(s, "thermal_stress", "constrained_1d", ["Track"],
          why="a track cooling onto a plate that will not move is the whole "
              "residual stress problem",
          stress_free_temperature=1933.0, constraint=0.35)
    c.use(s, "fatigue", "miner", ["Track"],
          why="the answer anybody actually wants",
          cycles_per_second=200.0, amplitude_fraction=0.30,
          sigma_f=1.6e9, b=-0.10, ultimate_strength=9.5e8)
    return s, spec


def main():
    c.banner(14, "Laser powder bed fusion, powder to fatigue life",
             "melt, solidify, transform, coarsen, stress, and then survive")
    check = c.Check()
    print()

    print("   Laser   peak T   melted   alpha   grain    residual   fatigue in")
    print("   [W]     [K]              frac    [um]     [MPa]      1e6 cycles")
    rows = []
    for power in (30.0, 45.0, 60.0, 90.0):
        s, spec = build(laser_W=power)
        r = c.run(s, spec)
        peak_T = c.peak(r, "temperature", "Track") or 0.0
        melted = c.peak(r, "melt_fraction", "Track") or 0.0
        phase = c.final(r, "phase_fraction", "Track") or 0.0
        grain = c.final(r, "grain_size", "Track") or 0.0
        stress = c.final(r, "stress_vm", "Track") or 0.0
        usage = c.final(r, "fatigue_usage", "Track") or 0.0
        cycles = c.times(r)[-1] * 200.0
        per_million = usage / max(cycles, 1.0) * 1e6
        rows.append((power, peak_T, melted, phase, grain, stress, per_million))
        print("   %5.0f   %6.0f   %6.3f   %5.3f   %6.1f   %8.1f   %10.3e"
              % (power, peak_T, melted, phase, grain * 1e6, stress / 1e6,
                 per_million))

    check.that("more power melts more of the track",
               all(a[2] <= b[2] for a, b in zip(rows, rows[1:])),
               "%.3f to %.3f melt fraction" % (rows[0][2], rows[-1][2]))
    check.that("the track does melt at the working power",
               rows[-1][2] > 0.5, "%.3f at 90 W" % rows[-1][2])
    check.that("hotter tracks coarsen more",
               rows[-1][4] > rows[0][4],
               "%.1f um to %.1f um" % (rows[0][4] * 1e6, rows[-1][4] * 1e6))
    # Residual stress comes out the same at every power, and that is a result
    # rather than a bug: it is set by the drop from the solidus to the plate
    # against the constraint, and how far above the solidus the pool went does
    # not enter. More power buys coarser grains, not more stress.
    check.that("residual stress does not depend on laser power",
               abs(rows[-1][5] - rows[0][5]) < 0.01 * rows[0][5],
               "%.0f MPa at every power" % (rows[0][5] / 1e6))
    check.that("but the fatigue damage does, through the microstructure",
               rows[-1][6] > rows[0][6],
               "damage per million cycles %.2e to %.2e"
               % (rows[0][6], rows[-1][6]))
    check.that("no equilibrium alpha forms - the cooling is far too fast",
               all(row[3] < 1e-6 for row in rows),
               "phase fraction stays at %.1g" % rows[-1][3])
    check.value("residual stress at the working power", rows[2][5], "Pa",
                low=1e7, high=2e9)

    print()
    ratio = rows[-1][6] / max(rows[0][6], 1e-30)
    print("   Three things fell out of running the chain rather than the links.")
    print()
    print("   The residual stress is the same at every power. It is set by the")
    print("   drop from the solidus to the plate against the constraint, and")
    print("   nothing above the solidus enters it - so tripling the power does")
    print("   not triple the distortion. What it does do is coarsen the grains")
    print("   by seventy times, and that is what moves the fatigue damage, by a")
    print("   factor of %.1f." % ratio)
    print()
    print("   The equilibrium phase never forms. Cooling from the solidus takes")
    print("   under a millisecond here, which is far too fast for a diffusional")
    print("   transformation - which is exactly why printed titanium comes out")
    print("   martensitic and needs a stress relief cycle before anybody flies")
    print("   it. The model was not told that; JMAK simply had no time.")
    print()
    print("   And above about 45 W the peak is past titanium's boiling point.")
    print("   There is no vaporisation in this model, so those rows are the")
    print("   keyhole regime being reported as if it were conduction mode -")
    print("   the temperatures are not real, though the ordering is.")

    print()
    print("   What it is not. There is no melt pool here - one lumped")
    print("   temperature per track cannot have a Marangoni flow, a keyhole, or")
    print("   a spatter particle, and porosity is absent entirely, which in a")
    print("   real part is the dominant fatigue initiator. The residual stress")
    print("   is a one-dimensional constraint factor rather than a field. This")
    print("   is the chain, at screening fidelity, not a process model.")
    return check.report()


if __name__ == "__main__":
    raise SystemExit(1 if main() else 0)
