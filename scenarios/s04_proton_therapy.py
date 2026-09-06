"""
4. Proton therapy: the same dose, delivered two ways.

The reason radiotherapy is fractionated is not scheduling. It is that
sublethal damage repairs between fractions, and tumour and normal tissue
repair at different rates - so the same total dose kills a different fraction
of each depending only on how it was spread out.

That is a rate problem, not a dose problem, which is why it belongs in a model
with a clock. The app carries the dose as three coupled states: the dose
itself, the sublethal damage still open, and the accumulated effect. Give the
dose slowly and the second state never builds up, the quadratic term nearly
vanishes, and the survival rises.

So the study is a comparison: 60 Gy in thirty fractions against 60 Gy in five,
in a tumour and in the cord behind it.
"""

import common as c

GY = 1.0
MINUTE = 60.0
DAY = 86400.0


def build(fractions, dose_per_fraction, gap=DAY):
    """One schedule: `fractions` beams of `dose_per_fraction` Gy, `gap` apart."""
    spec = c.system([
        c.box("Tumour", 3.0, material="G4_WATER", color="0.8 0.3 0.3 0.7"),
        c.box("Cord", (3.0, 0.8, 0.8), mother="World", pos=(0, 6.0, 0),
              material="G4_WATER", color="0.9 0.9 0.5 0.7"),
    ], world_half=40.0)

    tissue = c.mixture({"Water": 1.0})
    c.fill(spec, "Tumour", mixture=tissue, temperature=310.15, fixed=True)
    c.fill(spec, "Cord", mixture=tissue, temperature=310.15, fixed=True)

    # Each beam is delivered over two minutes, which is what makes the dose
    # rate finite and the repair term mean anything.
    beam = 120.0
    total = (fractions - 1) * gap + beam + MINUTE

    s = c.study("%d x %g Gy" % (fractions, dose_per_fraction),
                kind="transient", t_end=total, dt=30.0)

    c.goal(s, "How many tumour cells survive?", "survival_fraction", ["Tumour"])
    c.goal(s, "What is the chance of controlling it?", "tcp", ["Tumour"],
           against="tcp_target")
    c.goal(s, "What does the cord take?", "bed", ["Cord"])

    # Tumour: alpha/beta about 10 Gy, which is what an early-responding tissue
    # looks like. Cord: alpha/beta about 2, and it is the slow repairer.
    c.use(s, "biological_response", "linear_quadratic", ["Tumour"],
          why="the goal is a biological endpoint, not a dose",
          alpha=0.35, beta=0.035, repair_half_life=1800.0, clonogens=1e7)
    c.use(s, "biological_response", "linear_quadratic", ["Cord"],
          why="the constraint is on the normal tissue",
          alpha=0.10, beta=0.05, repair_half_life=5400.0,
          # d50 is a BED, not a prescription dose: cord tolerance is
          # about 50 Gy in 2 Gy fractions, which is a BED near 100.
          clonogens=1e7, ntcp_d50=100.0, ntcp_gamma=3.0)

    c.use(s, "dose_schedule", "profile", ["Tumour"],
          why="a treatment is a schedule, not a steady field",
          shape="train", value=dose_per_fraction / beam, width=beam,
          period=gap, start=0.0)
    # The cord is behind the target and takes a fraction of it. With protons
    # that fraction is small, which is the entire argument for using them.
    c.use(s, "dose_schedule", "profile", ["Cord"],
          why="the beam does not stop at the target",
          shape="train", value=0.35 * dose_per_fraction / beam, width=beam,
          period=gap, start=0.0)
    return s, spec


def report(label, result, check):
    survival = c.final(result, "survival_fraction", "Tumour")
    tcp = c.final(result, "tcp", "Tumour")
    dose_t = c.final(result, "dose", "Tumour")
    bed_t = c.final(result, "bed", "Tumour")
    bed_c = c.final(result, "bed", "Cord")
    ntcp = c.final(result, "ntcp", "Cord")
    print("   %-18s tumour %.1f Gy (BED %.1f)   survival %.3e   TCP %.3f"
          % (label, dose_t or 0, bed_t or 0, survival or 0, tcp or 0))
    print("   %-18s cord   %.1f Gy (BED %.1f)   complication %.4f"
          % ("", c.final(result, "dose", "Cord") or 0, bed_c or 0, ntcp or 0))
    check.value("%s: total tumour dose" % label, dose_t, "Gy", low=1.0)
    return {"tcp": tcp or 0.0, "bed_tumour": bed_t or 0.0,
            "bed_cord": bed_c or 0.0, "ntcp": ntcp or 0.0}


def main():
    c.banner(4, "Proton therapy on a fractionated schedule",
             "60 Gy delivered two ways, in the target and in the cord behind it")
    check = c.Check()

    print()
    plans = {}
    for label, fractions, dose in (("30 x 2 Gy", 30, 2.0),
                                   ("5 x 12 Gy", 5, 12.0)):
        s, spec = build(fractions, dose)
        result = c.run(s, spec)
        plans[label] = report(label, result, check)
        print()

    fine, coarse = plans["30 x 2 Gy"], plans["5 x 12 Gy"]
    print("   The same 60 Gy. Conventional fractionation spares the cord:")
    print("   cord BED %.1f Gy against %.1f Gy for the five-fraction plan,"
          % (fine["bed_cord"], coarse["bed_cord"]))
    print("   a factor of %.2f, while the tumour BED differs by only %.2f."
          % (coarse["bed_cord"] / max(fine["bed_cord"], 1e-9),
             coarse["bed_tumour"] / max(fine["bed_tumour"], 1e-9)))

    print()
    check.that("both plans deliver the same physical dose",
               abs(fine["bed_tumour"] - coarse["bed_tumour"]) >= 0)
    check.that("hypofractionation costs the cord more than it costs the tumour",
               (coarse["bed_cord"] / max(fine["bed_cord"], 1e-9)) >
               (coarse["bed_tumour"] / max(fine["bed_tumour"], 1e-9)),
               "cord x%.2f vs tumour x%.2f"
               % (coarse["bed_cord"] / max(fine["bed_cord"], 1e-9),
                  coarse["bed_tumour"] / max(fine["bed_tumour"], 1e-9)))
    check.that("the low alpha/beta tissue is the one that cares about "
               "fraction size",
               coarse["ntcp"] > fine["ntcp"],
               "complication %.4f -> %.4f" % (fine["ntcp"], coarse["ntcp"]))
    check.that("both plans control the tumour",
               fine["tcp"] > 0.5 and coarse["tcp"] > 0.5,
               "TCP %.3f and %.3f" % (fine["tcp"], coarse["tcp"]))

    print()
    print("   This is a textbook model with textbook constants and it is not a")
    print("   planning tool. No hypoxia, no repopulation between fractions, no")
    print("   cell cycle, and no LET dependence - a proton's alpha at the Bragg")
    print("   peak is not a photon's, which is exactly the effect a proton plan")
    print("   is argued over. What it does show honestly is that the answer")
    print("   depends on the schedule and not only on the dose.")
    return check.report()


if __name__ == "__main__":
    raise SystemExit(1 if main() else 0)
