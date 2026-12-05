"""A pin whose fuel is cut into axial slices, each its own transport cell.

Every other OpenMC case here has one fuel cell, so it has one temperature.
A power profile can come out of such a model but nothing can go back in: the
transport keeps seeing a body that is the same temperature from end to end,
and the loop the stage notes call the first-priority pairing - deposition to
local temperature to material update - is open at one end.

This cuts the fuel into `SEGMENTS` stacked cells sharing one material. OpenMC
takes a temperature per cell, so each slice can be held at its own, and the
same cells are the tally bins - which makes the power profile and the
temperature profile the same partition of the same body rather than two grids
that happen to have the same number of divisions.

Vacuum at both ends, so the power sags towards them and there is a real shape
for the coupling to converge on.

Run with an interpreter that has the OpenMC Python API:

    .venv-engines/Scripts/python.exe examples/engines/make_segmented_case.py
"""
import json
from pathlib import Path

import openmc

HERE = Path(__file__).resolve().parent

PITCH = 1.26            # cm
FUEL_RADIUS = 0.41      # cm
HEIGHT = 40.0           # cm of fuel
SEGMENTS = 8            # axial slices, each its own cell
FUEL_DENSITY = 10.4     # g/cm3
WATER_DENSITY = 0.74    # g/cm3
ENRICHMENT = 0.049

FUEL_NUCLIDES = {
    "U235": ENRICHMENT / 3.0,
    "U238": (1.0 - ENRICHMENT) / 3.0,
    "O16": 2.0 / 3.0,
}
WATER_NUCLIDES = {"H1": 2.0 / 3.0, "O16": 1.0 / 3.0}

FIRST_CELL = 100        # fuel slices are 100, 101, ... bottom to top


def main():
    fuel = openmc.Material(material_id=1, name="Fuel")
    for nuclide, fraction in FUEL_NUCLIDES.items():
        fuel.add_nuclide(nuclide, fraction)
    fuel.set_density("g/cm3", FUEL_DENSITY)

    water = openmc.Material(material_id=2, name="Moderator")
    for nuclide, fraction in WATER_NUCLIDES.items():
        water.add_nuclide(nuclide, fraction)
    water.set_density("g/cm3", WATER_DENSITY)

    pin = openmc.ZCylinder(r=FUEL_RADIUS)
    box = openmc.model.RectangularPrism(PITCH, PITCH, boundary_type="reflective")
    bottom = openmc.ZPlane(z0=-HEIGHT / 2, boundary_type="vacuum")
    top = openmc.ZPlane(z0=+HEIGHT / 2, boundary_type="vacuum")

    # The cuts between slices are ordinary transmission planes: they divide
    # the fuel into cells without dividing the physics.
    edges = [bottom] + [openmc.ZPlane(z0=-HEIGHT / 2 + HEIGHT * i / SEGMENTS)
                        for i in range(1, SEGMENTS)] + [top]
    slices = []
    for index in range(SEGMENTS):
        region = -pin & +edges[index] & -edges[index + 1]
        slices.append(openmc.Cell(cell_id=FIRST_CELL + index, fill=fuel,
                                  region=region))
    coolant = openmc.Cell(cell_id=2, fill=water,
                          region=+pin & -box & +bottom & -top)

    settings = openmc.Settings()
    settings.run_mode = "eigenvalue"
    settings.batches, settings.inactive, settings.particles = 150, 30, 20000
    settings.seed = 1729
    # Interpolating between the library's temperatures is what lets each slice
    # hold its own; without it every cell would snap to the nearest tabulated
    # value and the feedback would move in steps.
    settings.temperature = {"method": "interpolation", "range": (250.0, 2500.0)}
    settings.source = openmc.IndependentSource(space=openmc.stats.Box(
        (-FUEL_RADIUS, -FUEL_RADIUS, -HEIGHT / 2),
        (FUEL_RADIUS, FUEL_RADIUS, HEIGHT / 2)))

    everywhere = openmc.CellFilter(slices)
    flux = openmc.Tally(tally_id=1)
    flux.filters = [everywhere]
    flux.scores = ["flux"]
    heating = openmc.Tally(tally_id=2)
    heating.filters = [everywhere]
    heating.scores = ["heating-local"]

    model = openmc.Model(
        openmc.Geometry(slices + [coolant]),
        openmc.Materials([fuel, water]), settings,
        openmc.Tallies([flux, heating]))
    model.export_to_model_xml(HERE / "segmented_model.xml")

    ids = [FIRST_CELL + i for i in range(SEGMENTS)]
    connection = {
        "model": "segmented_model.xml",
        "fixed_geometry": True,
        "where": ["Fuel"],
        # Chosen so the pin runs at about 4 kW over its 40 cm - a linear
        # rating of 100 W/cm, which is ordinary for a PWR - rather than the
        # nominal 1e12 that produces 15 W and no temperature rise worth
        # feeding back.
        "source_rate": 2.7e14,
        "needs": ["temperature"],
        "axis": "z",
        "regions": {
            "Fuel": {
                "material_id": 1,
                "nuclides": dict(FUEL_NUCLIDES),
                # The cells, bottom to top. Temperatures are written into
                # these in this order, and the profile is read back off the
                # same ones - so the two are the same partition by
                # construction rather than by agreement.
                "cells": ids,
                # Where the pin's centre is in the model, in cm, so that a
                # temperature arriving on a mesh in the body's own frame is
                # placed in the right cells.
                "origin": [0.0, 0.0, 0.0],
                "tallies": {"neutron_flux": 1, "heat_source": 2},
                "profiles": {"heat_source": 2, "neutron_flux": 1},
            }
        },
        "batches": 150,
        "inactive": 30,
        "particles": 20000,
        "seed": 1729,
        "runtime": "wsl",
        "distribution": "Ubuntu-24.04",
        "container_python": "/opt/conda/envs/omc/bin/python",
        "executable": "/opt/conda/envs/omc/bin/openmc",
        "cross_sections": "/opt/nucdata/hdf5/cross_sections.xml",
        "timeout": 3000,
    }
    out = HERE / "segmented.json"
    out.write_text(json.dumps(connection, indent=2), encoding="utf-8")
    print(f"wrote {HERE / 'segmented_model.xml'} and {out}")
    print(f"{HEIGHT} cm of fuel in {SEGMENTS} slices, cells {ids[0]}-{ids[-1]}, "
          f"vacuum at both ends.")
    print("Each slice takes its own temperature, and the same cells are the "
          "tally bins.")


if __name__ == "__main__":
    main()
