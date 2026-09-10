"""
Run every scenario in this folder and say which of them still hold up.

    python scenarios/run_all.py            everything
    python scenarios/run_all.py 1 7 14     only those

Each scenario is a real system posed to the app end to end: a geometry filled
with matter, a question, the domains that answer it, and the scenario's own
opinion of whether the answer is believable. They print numbers a person has to
look at; what is checked automatically is weaker and more useful - that the
model ran, that the answer moved the way physics says it should, and that
nothing came back as a silent zero or a NaN.

Most of the checks that fail here have failed because the *check* was wrong,
not the model. That is worth expecting: a scenario that reports what you
assumed is not telling you anything.
"""

import io
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

SCENARIOS = [
    (1, "s01_msr", "molten salt reactor on load-follow"),
    (2, "s02_fusion", "fusion divertor and breeding blanket"),
    (3, "s03_repository", "geological repository, 100 000 years"),
    (4, "s04_proton_therapy", "proton therapy, two fractionations"),
    (5, "s05_dry_cask", "spent fuel dry cask, 100 years"),
    (6, "s06_battery_runaway", "pack thermal runaway and propagation"),
    (7, "s07_solid_state", "solid-state plating and fracture"),
    (8, "s08_electrolyzer", "PEM electrolyser over ten years"),
    (9, "s09_wind_farm", "offshore wind farm wakes and fatigue"),
    (10, "s10_gas_turbine", "gas turbine hot section"),
    (11, "s11_heart", "cardiac conduction with a blocker"),
    (12, "s12_implant", "hip implant, fifteen years"),
    (13, "s13_bioreactor", "fed-batch bioreactor"),
    (14, "s14_lpbf", "laser powder bed fusion to fatigue life"),
    (15, "s15_chip", "chip wear-out against soft errors"),
    (16, "s16_quantum", "cosmic ray on a quantum processor"),
    (17, "s17_pressure_vessel", "pressure vessel and thermal shock"),
    (18, "s18_hypersonic", "reentry heat shield"),
    (19, "s19_satellite", "satellite mission life"),
    (20, "s20_ev_crash", "electric vehicle, crash to fire"),
    (21, "s21_study_types", "one system, eight kinds of question"),
    (22, "s22_converge_plate", "how much of an answer is the mesh"),
]


def main(argv):
    wanted = {int(a) for a in argv if a.isdigit()}
    env = dict(os.environ)
    env["PYTHONPATH"] = ROOT + os.pathsep + env.get("PYTHONPATH", "")

    results, started = [], time.time()
    for number, module, label in SCENARIOS:
        if wanted and number not in wanted:
            continue
        path = os.path.join(HERE, module + ".py")
        if not os.path.exists(path):
            continue
        clock = time.time()
        done = subprocess.run([sys.executable, path], cwd=HERE, env=env,
                              capture_output=True, text=True)
        elapsed = time.time() - clock
        text = done.stdout
        bad = text.count("BAD ")
        good = text.count("ok   ")
        if done.returncode != 0 and not bad:
            state = "RAISED"
            print(done.stderr.rstrip()[-1500:])
        else:
            state = "ok" if not bad else "%d BAD" % bad
        results.append((number, label, good, bad, state, elapsed))
        print("%2d  %-42s %2d ok  %-8s %5.1f s"
              % (number, label, good, state if bad else "", elapsed))

    print()
    print("=" * 74)
    failed = [r for r in results if r[3] or r[4] == "RAISED"]
    total_ok = sum(r[2] for r in results)
    print("%d scenarios, %d checks, %.0f s"
          % (len(results), total_ok, time.time() - started))
    if failed:
        for number, label, _good, bad, state, _t in failed:
            print("   %2d %-42s %s" % (number, label, state))
        return 1
    print("every check in every scenario passed")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
