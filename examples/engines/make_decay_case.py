"""Write a decay-only depletion case, whose answer is the Bateman solution.

A burnup calculation is hard to check: the answer depends on the transport, the
chain and the fission yields all at once, and there is no closed form to compare
against. Switching the source rate off removes the transport entirely and leaves
arithmetic that does have one. A single radionuclide decays as

    A(t) = A0 * exp(-ln2 * t / T_half)

and that is a number this app can work out for itself, from the same half life
the chain declares, without asking OpenMC.

Caesium-137 is the nuclide here: 30.08 years, the one that governs how long
spent fuel and contaminated ground stay a problem, and long enough that a
schedule of a few years lands on the interesting part of the curve rather than
in its tail.

Run with an interpreter that has the OpenMC Python API:

    .venv-engines/Scripts/python.exe examples/engines/make_decay_case.py

Running it needs the transport executable, a depletion chain and a Linux
runtime - see ENGINE_INTEGRATIONS.md. No transport is performed, but OpenMC's
depletion still loads the model.
"""
import json
from pathlib import Path

import openmc

HERE = Path(__file__).resolve().parent

RADIUS_CM = 10.0
DENSITY = 1.0           # g/cm3; the amount is what matters, not the packing
CHAIN = "/opt/nucdata/chain/chain_endfb80_pwr.xml"


def main():
    # A single nuclide, so the inventory has exactly one decay constant in it
    # and the comparison is against one exponential rather than a sum.
    sample = openmc.Material(material_id=1, name="Sample")
    sample.add_nuclide("Cs137", 1.0)
    sample.set_density("g/cm3", DENSITY)

    surface = openmc.Sphere(r=RADIUS_CM, boundary_type="vacuum")
    cell = openmc.Cell(cell_id=1, fill=sample, region=-surface)

    settings = openmc.Settings()
    settings.run_mode = "fixed source"
    settings.batches, settings.particles = 10, 100
    settings.source = openmc.IndependentSource(
        space=openmc.stats.Point((0, 0, 0)),
        energy=openmc.stats.Discrete([1e6], [1]))

    model = openmc.Model(openmc.Geometry([cell]), openmc.Materials([sample]),
                         settings)
    model.export_to_model_xml(HERE / "decay_model.xml")

    connection = {
        "model": "decay_model.xml",
        "fixed_geometry": True,
        "where": ["Sample"],
        "source_rate": 1.0,
        "regions": {
            "Sample": {"material_id": 1, "nuclides": {"Cs137": 1.0},
                       "tallies": {}},
        },
        "depletion": {
            "chain": CHAIN,
            # Ten years in five steps. Long enough that the sample loses a
            # fifth of itself, so an error in the rate cannot hide.
            "timesteps": [730.5, 730.5, 730.5, 730.5, 730.5],
            "units": "d",
            "source_rate": 0.0,
        },
        "runtime": "wsl",
        "distribution": "Ubuntu-24.04",
        "container_python": "/opt/conda/envs/omc/bin/python",
        "executable": "/opt/conda/envs/omc/bin/openmc",
        "cross_sections": "/opt/nucdata/hdf5/cross_sections.xml",
        "timeout": 1800,
    }
    out = HERE / "decay.json"
    out.write_text(json.dumps(connection, indent=2), encoding="utf-8")
    print(f"wrote {HERE / 'decay_model.xml'} and {out}")
    print("Cs-137 sphere, ten years of decay in five steps, no transport.")
    print("Expect the activity to follow exp(-ln2 t / 30.08 y) exactly.")


if __name__ == "__main__":
    main()
