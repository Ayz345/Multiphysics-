"""A fuel pin with a real axial power shape, and the tally that reports it.

Every other OpenMC case here is axially reflective, which makes it infinitely
long and its axial power flat by construction. This one puts vacuum at both
ends instead, so neutrons leak out of the top and the bottom and the power
sags towards each end - the ordinary cosine-ish shape of a finite core, and
the simplest real distribution a transport code can be asked for.

Two tallies score the same heating over the same fuel: one over the cell as a
whole, one through a mesh of `CELLS` axial bins. That is not redundancy, it is
the check - every scoring event lands in exactly one mesh bin, so the bins must
sum to the cell tally. If the bridge ever gets the per-bin normalisation wrong
the two stop agreeing, and `tests/check_openmc_profile.py` is what notices.

Run with an interpreter that has the OpenMC Python API:

    .venv-engines/Scripts/python.exe examples/engines/make_axial_case.py

This writes the model only. Running it needs the transport executable and
nuclear data, which on Windows means a Linux runtime - see
ENGINE_INTEGRATIONS.md.
"""
import json
from pathlib import Path

import openmc

HERE = Path(__file__).resolve().parent

PITCH = 1.26            # cm, a typical PWR lattice pitch
FUEL_RADIUS = 0.41      # cm
HEIGHT = 40.0           # cm of fuel, short enough to leak from both ends
CELLS = 8               # axial bins the profile comes back in
FUEL_DENSITY = 10.4     # g/cm3, UO2
WATER_DENSITY = 0.74    # g/cm3, hot pressurised water
ENRICHMENT = 0.049      # atom fraction U235 among the uranium

FUEL_NUCLIDES = {
    "U235": ENRICHMENT / 3.0,
    "U238": (1.0 - ENRICHMENT) / 3.0,
    "O16": 2.0 / 3.0,
}
WATER_NUCLIDES = {"H1": 2.0 / 3.0, "O16": 1.0 / 3.0}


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
    # The one difference that matters: vacuum, not reflective. A neutron that
    # reaches either end is gone, so the fission rate falls off towards both.
    top = openmc.ZPlane(z0=+HEIGHT / 2, boundary_type="vacuum")
    bottom = openmc.ZPlane(z0=-HEIGHT / 2, boundary_type="vacuum")

    fuel_cell = openmc.Cell(cell_id=1, fill=fuel, region=-pin & -top & +bottom)
    water_cell = openmc.Cell(cell_id=2, fill=water,
                             region=+pin & -box & -top & +bottom)

    settings = openmc.Settings()
    settings.run_mode = "eigenvalue"
    settings.batches, settings.inactive, settings.particles = 150, 30, 20000
    settings.seed = 1729
    # Spread the starting source over the height, or the first generations
    # spend themselves climbing out of a point at the middle.
    settings.source = openmc.IndependentSource(space=openmc.stats.Box(
        (-FUEL_RADIUS, -FUEL_RADIUS, -HEIGHT / 2),
        (FUEL_RADIUS, FUEL_RADIUS, HEIGHT / 2)))

    flux = openmc.Tally(tally_id=1)
    flux.filters = [openmc.CellFilter(fuel_cell)]
    flux.scores = ["flux"]

    heating = openmc.Tally(tally_id=2)
    heating.filters = [openmc.CellFilter(fuel_cell)]
    heating.scores = ["heating-local"]

    # The mesh spans exactly the fuel, so its bins partition the cell tally.
    mesh = openmc.RegularMesh(mesh_id=1)
    mesh.lower_left = (-FUEL_RADIUS, -FUEL_RADIUS, -HEIGHT / 2)
    mesh.upper_right = (FUEL_RADIUS, FUEL_RADIUS, HEIGHT / 2)
    mesh.dimension = (1, 1, CELLS)

    profile = openmc.Tally(tally_id=3)
    profile.filters = [openmc.MeshFilter(mesh)]
    profile.scores = ["heating-local"]

    flux_profile = openmc.Tally(tally_id=4)
    flux_profile.filters = [openmc.MeshFilter(mesh)]
    flux_profile.scores = ["flux"]

    model = openmc.Model(
        openmc.Geometry([fuel_cell, water_cell]),
        openmc.Materials([fuel, water]), settings,
        openmc.Tallies([flux, heating, profile, flux_profile]))
    model.export_to_model_xml(HERE / "axial_model.xml")

    connection = {
        "model": "axial_model.xml",
        "fixed_geometry": True,
        "where": ["Fuel"],
        "source_rate": 1e12,
        "regions": {
            "Fuel": {
                "material_id": 1,
                "nuclides": dict(FUEL_NUCLIDES),
                "tallies": {"neutron_flux": 1, "heat_source": 2,
                            "power_density": 2},
                # Naming a tally here is what turns a body's single number
                # into cells along it. The tally must carry a mesh filter;
                # its bins in order become the cells.
                "profiles": {"heat_source": 3, "neutron_flux": 4},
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
    out = HERE / "axial.json"
    out.write_text(json.dumps(connection, indent=2), encoding="utf-8")
    print(f"wrote {HERE / 'axial_model.xml'} and {out}")
    print(f"{HEIGHT} cm of {ENRICHMENT * 100:.1f}% enriched UO2, vacuum at both "
          f"ends, {CELLS} axial bins.")
    print("Expect the power to peak in the middle and sag towards each end,")
    print("and the bins to sum to the cell tally exactly.")


if __name__ == "__main__":
    main()
