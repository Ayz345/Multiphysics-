"""
Write the twenty systems as study files the app can open.

    python scenarios/export_studies.py

Each file carries both halves of the thing: the study - goals, loads, the
methods chosen and every constant set on them - and the *system* it is about,
which is the geometry, what fills each body, the reaction set and any motions.
A study without its model names bodies that do not exist, so the two travel
together in one file rather than as a pair you have to open in the right order.

Open one from the System workspace with **Open study**, walk forward to the
contract page, and press Run. Nothing has to be re-entered.

The clocks are the scenarios' own, and some of them are long: the repository
runs a hundred thousand years and the pack runaway solves a stiff exotherm six
times over. Where a scenario sweeps a parameter, the file carries the single
representative case rather than the sweep - the sweeps live in the scenario
scripts, which is where varying something is easier to say.
"""

import importlib
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for path in (HERE, ROOT):
    if path not in sys.path:
        sys.path.insert(0, path)

OUT = os.path.join(ROOT, "studies")

# The representative case for each system, and what the file should be called.
# Where `build` takes arguments the defaults are used unless the interesting
# case is a different one - the wind farm at four diameters is the crowded
# layout, and the therapy plan is the conventional fractionation.
SYSTEMS = [
    (1, "s01_msr", (), "Molten salt reactor on load-follow"),
    (2, "s02_fusion", (), "Fusion divertor and breeding blanket"),
    (3, "s03_repository", (), "Geological repository, 100 000 years"),
    (4, "s04_proton_therapy", (30, 2.0), "Proton therapy, 30 x 2 Gy"),
    (5, "s05_dry_cask", (), "Spent fuel dry cask, 100 years"),
    (6, "s06_battery_runaway", (), "Battery pack runaway, 3 mm barrier"),
    (7, "s07_solid_state", (20.0,), "Solid-state cell at 20 A/m2"),
    (8, "s08_electrolyzer", (), "PEM electrolyser, ten years"),
    (9, "s09_wind_farm", (4.0,), "Wind farm at 4 diameters"),
    (10, "s10_gas_turbine", (), "Gas turbine hot section at 1750 K"),
    (11, "s11_heart", (2.0,), "Cardiac conduction, 2 uM blocker"),
    (12, "s12_implant", (), "Hip implant, fifteen years"),
    (13, "s13_bioreactor", (), "Fed-batch bioreactor"),
    (14, "s14_lpbf", (), "Laser powder bed fusion, 90 W"),
    (15, "s15_chip", (), "Advanced-node chip, five years"),
    (16, "s16_quantum", (), "Cosmic ray on a quantum processor"),
    (17, "s17_pressure_vessel", (), "Pressure vessel, forty years"),
    (18, "s18_hypersonic", (), "Reentry heat shield"),
    (19, "s19_satellite", (), "Satellite, eight-year mission"),
    (20, "s20_ev_crash", (), "Electric vehicle, crash to fire"),
    # The same wind farm, asked six other ways. Every file above is a forward
    # run, which for a long time meant thirteen of the fourteen study types had
    # no worked example at all - describable breadth rather than demonstrated
    # breadth. These are the questions that are not "watch it happen": when it
    # crosses, across a range, what matters, how sure, the worst corner, and
    # the best one. Same system, same physics, same constants.
    (21, "s21_study_types", ("lifetime",), "Wind farm: how long do the blades last",
     "lifetime_farm"),
    (22, "s21_study_types", ("map",), "Wind farm: fatigue across the wind range",
     "map_wind"),
    (23, "s21_study_types", ("sensitivity",), "Wind farm: what moves the answer",
     "sensitivity_farm"),
    (24, "s21_study_types", ("uncertainty",), "Wind farm: how sure is the life",
     "uncertainty_farm"),
    (25, "s21_study_types", ("bound",), "Wind farm: the worst corner",
     "bound_farm"),
    (26, "s21_study_types", ("optimise",), "Wind farm: the gentlest duty that works",
     "optimise_farm"),
    # And the fifteenth, which asks about the answer rather than the system:
    # a plate whose peak temperature has a closed form, refined until the app
    # can say how much of its own number is the mesh.
    (27, "s22_converge_plate", (), "Cooled plate: physics answer or mesh answer",
     "converge_plate"),
    # And the first whose answer is computed by solvers rather than by methods
    # written here: OpenMC's heating carried onto a finite-element mesh of the
    # pin, and the temperature solved there carried back, until they agree.
    (28, "s23_coupled_pin", (),
     "Fuel pin: Monte Carlo heating and finite-element temperature, both ways",
     "coupled_pin"),
    # And the same pin asked how sure its answers are: its power and its
    # conductivity uncertain, OpenMC's own error shown beside the spread.
    (29, "s23_coupled_pin", ("uncertainty",),
     "Fuel pin: its heating and its temperature, sampled over its power and "
     "its conductivity", "uncertainty_pin"),
]


def build(number, module, args):
    """
    One scenario's study and the system it is about.

    A scenario that poses several kinds of question rather than one system
    offers `for_export`, which fills in whatever that kind needs - a study of
    type "map" with nothing to vary is a file that opens and then says it has
    no map to draw.
    """
    source = importlib.import_module(module)
    maker = getattr(source, "for_export", None) if hasattr(source, "for_export") \
        else None
    made = (maker(*args) if maker else source.build(*args))
    study, spec = made[0], made[1]
    return study, spec


def main():
    if not os.path.isdir(OUT):
        os.makedirs(OUT)

    written = []
    for entry in SYSTEMS:
        number, module, args, title = entry[:4]
        stem = entry[4] if len(entry) > 4 else module.split("_", 1)[1]
        study, spec = build(number, module, args)
        study.title = title
        # The scenario's docstring says what the system is and why it is worth
        # asking about, and it is the best short account of it there is.
        summary = (importlib.import_module(module).__doc__ or "").strip()
        study.notes = summary.splitlines()

        name = "%02d_%s.json" % (number, stem)
        path = os.path.join(OUT, name)
        # Each body filled by a ready-made material carries its name and its
        # measured values (stage 7b, M0b, on the project owner's word: the re-make).
        study.save(path, spec)
        size = os.path.getsize(path) / 1024.0
        written.append((number, name, title, size))
        print("%2d  %-34s %-44s %6.1f kB"
              % (number, name, title, size))

    index = os.path.join(OUT, "README.md")
    with io.open(index, "w", encoding="utf-8") as fh:
        fh.write(_index(written))
    print()
    print("%d study files in %s" % (len(written), OUT))
    print("Open one from the System workspace: Open study, then Run.")
    return 0


def _index(written):
    lines = [
        "# Twenty-two systems, and seven other ways to ask",
        "",
        "Each file carries a study *and* the system it is about - the",
        "geometry, what fills every body, the reaction set, any motions, and",
        "every constant set on every method. Nothing has to be re-entered.",
        "",
        "**To run one:** open **Multiphysics**, choose **Open**, pick a file,",
        "then walk forward to the contract page and press Run. The geometry",
        "arrives with it.",
        "",
        "Regenerate them all with `python scenarios/export_studies.py`.",
        "",
        "| | File | System |",
        "|---|---|---|",
    ]
    for number, name, title, _size in written:
        lines.append("| %d | `%s` | %s |" % (number, name, title))
    lines += [
        "",
        "## What these are, and are not",
        "",
        "Each is one representative case. The scenario scripts in",
        "`scenarios/` sweep them - over barrier thickness, firing temperature,",
        "drug concentration, laser power - and print the comparison, which is",
        "where the interesting answer usually is. A study file holds one run",
        "because that is what the app opens.",
        "",
        "The constants are handbook and textbook values, chosen to put each",
        "mechanism in its right regime rather than to describe any particular",
        "alloy, cell, patient or machine. They are all editable: double-click",
        "any method on the review screen and its settings are there, with",
        "units and ranges.",
        "",
        "Some of these clocks are long. The repository runs a hundred thousand",
        "years and takes a few minutes; the pack runaway and the crash solve a",
        "stiff exotherm and take longer still. The shorter ones - the wind",
        "farm, the turbine, the chip, the vessel - finish in seconds.",
        "",
        "The fuel pin, 28, is computed by solvers the app drives rather than",
        "by its own methods: OpenMC in WSL, preCICE, gmsh and scikit-fem. It",
        "opens anywhere, and runs where those are installed - the app names",
        "whichever is missing before anything starts. ENGINE_INTEGRATIONS.md",
        "says how each is installed.",
    ]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    raise SystemExit(main())
