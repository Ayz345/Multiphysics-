"""
11. A drug reaching a heart, from the binding constant to the wave.

The chain is four scales deep and each one is a different kind of model. A
molecule binds an ion channel, which is a Langmuir isotherm on a concentration.
The occupancy slows the inward current, which is a time constant in a cell
model. The slower upstroke propagates more slowly, which is a diffusion problem
across the tissue. And a wave that propagates too slowly blocks - which is the
thing anybody actually wants to know.

All four are in one state vector here, which is the only reason the last one
can depend on the first. The interesting output is not a number but a
threshold: the concentration at which conduction fails.
"""

import common as c

STRIP = 6                       # cells in the strip


def build(drug_uM=0.0):
    """A strip of tissue, paced at one end, with a channel blocker in it."""
    volumes = []
    for i in range(STRIP):
        volumes.append(c.box("Cell%d" % (i + 1), (1.0, 1.0, 0.5),
                             pos=(0, 0, (i - (STRIP - 1) / 2.0) * 1.0),
                             material="G4_MUSCLE_SKELETAL_ICRP",
                             color="0.8 0.3 0.3 0.7"))
    spec = c.system(volumes, world_half=20.0)

    # The mixture is in mole fractions, and water is 55.5 mol/L - so a
    # micromolar drug is a mole fraction of 1e-6/55.5, not of 1e-6. Getting
    # that wrong made 0.5 uM read as 28 uM and saturated the receptor before
    # the sweep had started.
    tissue = {"Water": 1.0}
    if drug_uM > 0:
        tissue["Ethanol"] = drug_uM * 1e-6 / 55.5
    for i in range(STRIP):
        c.fill(spec, "Cell%d" % (i + 1), mixture=c.mixture(tissue),
               temperature=310.15, fixed=True)

    s = c.study("Conduction with a blocker", kind="transient",
                t_end=1.2, dt=0.002)
    s.schedule["rtol"] = 1e-6

    c.goal(s, "Does the wave reach the far end?", "membrane_potential",
           ["Cell%d" % STRIP])
    c.goal(s, "How much of the channel is blocked?", "block_fraction",
           ["Cell1"])

    c.use(s, "electrophysiology", "mitchell_schaeffer",
          why="the question is whether a wave propagates",
          tau_in=0.003, tau_out=0.10, tau_open=0.13, tau_close=0.15,
          u_gate=0.13, gate_width=0.01,
          # The coupling that makes a strip of cells a cable. Chosen so that
          # g*A/d matches a cardiac diffusivity of about 1e-3 m2/s over the
          # 1 cm cells here, which is what gives half a metre a second.
          gap_conductance=60.0,
          # The molecular end of the chain: a blocker with a 2 uM Kd that
          # trebles the inward time constant when it is fully bound.
          drug="Ethanol", Kd=2.0e-6, block_effect=3.0,
          # Paced at one end only.
          pace="Cell1", period=1.0, stimulus_width=0.004, stimulus=0.6,
          first_beat=0.02, beats=1.0, reference_velocity=0.5)
    return s, spec


def main():
    c.banner(11, "Cardiac conduction with a channel blocker",
             "molecule -> channel -> cell -> tissue, in one state vector")
    check = c.Check()
    print()

    print("   drug [uM]   block   cells activated   arrival at the far end   "
          "CV [m/s]")
    rows = []
    for drug in (0.0, 0.5, 2.0, 8.0, 40.0):
        s, spec = build(drug_uM=drug)
        r = c.run(s, spec)
        block = c.final(r, "block_fraction", "Cell1") or 0.0
        cv = c.final(r, "conduction_velocity", "Cell1") or 0.0
        activated, arrival = 0, None
        for i in range(STRIP):
            name = "Cell%d" % (i + 1)
            when = c.when(r, "membrane_potential", name, 0.3)
            if when is not None:
                activated += 1
                if i == STRIP - 1:
                    arrival = when
        rows.append((drug, block, activated, arrival, cv))
        print("   %8.1f   %5.3f   %11d/%d   %20s   %7.3f"
              % (drug, block, activated, STRIP,
                 ("%.3f s" % arrival) if arrival else "never", cv))

    clean, blocked = rows[0], rows[-1]
    check.that("with no drug the wave crosses the whole strip",
               clean[2] == STRIP, "%d of %d cells" % (clean[2], STRIP))
    check.that("binding rises with concentration and saturates",
               rows[1][1] < rows[2][1] < rows[3][1] < rows[4][1]
               and rows[4][1] > 0.9,
               "%.3f at 0.5 uM to %.3f at 40 uM" % (rows[1][1], rows[4][1]))
    check.that("conduction slows as the channel is blocked",
               blocked[4] < clean[4],
               "%.3f m/s to %.3f m/s" % (clean[4], blocked[4]))
    check.that("and at a high enough concentration it blocks",
               blocked[2] < STRIP,
               "%d of %d cells activated at 40 uM" % (blocked[2], STRIP))

    failed = [row for row in rows if row[2] < STRIP]
    passed = [row for row in rows if row[2] == STRIP]
    if failed and passed:
        print()
        print("   Conduction fails between %.1f and %.1f uM - which is the"
              % (max(r[0] for r in passed), min(r[0] for r in failed)))
        print("   answer that could not be read off the binding constant, the")
        print("   cell model or the tissue geometry on their own.")
        check.that("there is a concentration threshold for block",
                   max(r[0] for r in passed) < min(r[0] for r in failed))

    print()
    print("   This is not a heart and must not be read as one. Two variables")
    print("   are not an ionic model: no calcium, no potassium, no alternans")
    print("   mechanism, and u is not a voltage in millivolts. It cannot")
    print("   predict proarrhythmia. What it does show honestly is a chain of")
    print("   four scales in which the last link genuinely depends on the")
    print("   first - and a threshold that is a property of the whole chain.")
    return check.report()


if __name__ == "__main__":
    raise SystemExit(1 if main() else 0)
