"""The axial fuel pin again, with its heating tallied on a mesh through the body.

`make_axial_case.py` asks where the power is along the pin: eight bins in a
line. Roadmap stage 3 asks where it is in the body: a cylindrical mesh of
rings, sectors and slices, each bin a real volume at a real place, handed to
the app as values on a mesh rather than as a profile.

Two tallies score the same heating over the same fuel. One is over the cell as
a whole and one over the mesh, and the mesh spans exactly the fuel - radius
0.41 cm, 40 cm tall - so its bins partition the cell tally. The bridge checks
the two against each other on arrival, as it does for a profile.

The geometry, materials and settings are `make_axial_case.py`'s, imported from
it rather than copied, so the two cases cannot drift apart.

    .venv-engines/Scripts/python.exe examples/engines/make_pin_mesh_case.py

Writes `pin_mesh_model.xml` and the connection `pin_mesh.json`. Running it
needs the transport executable and nuclear data - see ENGINE_INTEGRATIONS.md.
"""
import json
import math
from pathlib import Path

import openmc

import make_axial_case as axial

HERE = Path(__file__).resolve().parent

RINGS, SECTORS, SLICES = 4, 8, 40


def main():
    fuel = openmc.Material(material_id=1, name="Fuel")
    for nuclide, fraction in axial.FUEL_NUCLIDES.items():
        fuel.add_nuclide(nuclide, fraction)
    fuel.set_density("g/cm3", axial.FUEL_DENSITY)

    water = openmc.Material(material_id=2, name="Moderator")
    for nuclide, fraction in axial.WATER_NUCLIDES.items():
        water.add_nuclide(nuclide, fraction)
    water.set_density("g/cm3", axial.WATER_DENSITY)

    pin = openmc.ZCylinder(r=axial.FUEL_RADIUS)
    box = openmc.model.RectangularPrism(axial.PITCH, axial.PITCH,
                                        boundary_type="reflective")
    top = openmc.ZPlane(z0=+axial.HEIGHT / 2, boundary_type="vacuum")
    bottom = openmc.ZPlane(z0=-axial.HEIGHT / 2, boundary_type="vacuum")
    fuel_cell = openmc.Cell(cell_id=1, fill=fuel, region=-pin & -top & +bottom)
    water_cell = openmc.Cell(cell_id=2, fill=water,
                             region=+pin & -box & -top & +bottom)

    settings = openmc.Settings()
    settings.run_mode = "eigenvalue"
    settings.batches, settings.inactive, settings.particles = 150, 30, 20000
    settings.seed = 1729
    settings.source = openmc.IndependentSource(space=openmc.stats.Box(
        (-axial.FUEL_RADIUS, -axial.FUEL_RADIUS, -axial.HEIGHT / 2),
        (axial.FUEL_RADIUS, axial.FUEL_RADIUS, axial.HEIGHT / 2)))

    flux = openmc.Tally(tally_id=1)
    flux.filters = [openmc.CellFilter(fuel_cell)]
    flux.scores = ["flux"]

    heating = openmc.Tally(tally_id=2)
    heating.filters = [openmc.CellFilter(fuel_cell)]
    heating.scores = ["heating-local"]

    # Exactly the fuel: every heating event in the fuel lands in one bin, and
    # nothing outside it lands in any.
    mesh = openmc.CylindricalMesh(
        mesh_id=2,
        r_grid=[axial.FUEL_RADIUS * i / RINGS for i in range(RINGS + 1)],
        phi_grid=[2 * math.pi * j / SECTORS for j in range(SECTORS + 1)],
        z_grid=[-axial.HEIGHT / 2 + axial.HEIGHT * k / SLICES
                for k in range(SLICES + 1)])
    on_mesh = openmc.Tally(tally_id=3)
    on_mesh.filters = [openmc.MeshFilter(mesh)]
    on_mesh.scores = ["heating-local"]
    # The flux over the same bins, for roadmap stage 4: each bin's score over
    # its own volume is the flux there, a value at a place rather than an
    # amount, and its mean by volume is the cell tally's flux.
    flux_on_mesh = openmc.Tally(tally_id=4)
    flux_on_mesh.filters = [openmc.MeshFilter(mesh)]
    flux_on_mesh.scores = ["flux"]

    model = openmc.Model(
        openmc.Geometry([fuel_cell, water_cell]),
        openmc.Materials([fuel, water]), settings,
        openmc.Tallies([flux, heating, on_mesh, flux_on_mesh]))
    model.export_to_model_xml(HERE / "pin_mesh_model.xml")

    connection = json.loads((HERE / "axial.json").read_text(encoding="utf-8"))
    connection["model"] = "pin_mesh_model.xml"
    connection["regions"] = {
        "Fuel": {
            "material_id": 1,
            "nuclides": dict(axial.FUEL_NUCLIDES),
            "tallies": {"neutron_flux": 1, "heat_source": 2, "power_density": 2},
            # The tally whose bins become values on a mesh, and where the
            # body's centre is in the model, in cm. The pin is centred on the
            # model's origin, which is stated rather than assumed.
            "meshes": {"heat_source": {"tally": 3, "origin": [0.0, 0.0, 0.0]},
                       "power_density": {"tally": 3, "origin": [0.0, 0.0, 0.0]},
                       "neutron_flux": {"tally": 4, "origin": [0.0, 0.0, 0.0]}},
        }
    }
    (HERE / "pin_mesh.json").write_text(json.dumps(connection, indent=2) + "\n",
                                        encoding="utf-8")
    print(f"wrote pin_mesh_model.xml and pin_mesh.json: {RINGS} rings x "
          f"{SECTORS} sectors x {SLICES} slices = {RINGS * SECTORS * SLICES} bins")


if __name__ == "__main__":
    main()
