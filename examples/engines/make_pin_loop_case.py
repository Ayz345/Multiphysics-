"""The segmented pin again, with its heating tallied on a mesh through the body.

Roadmap stage 5c ships a study that closes the loop both ways: OpenMC's heating
on a mesh of its own, carried onto a finite-element mesh of the same pin, and
the temperature solved there carried back onto OpenMC's transport cells. No
case here could do both. `pin_mesh.json` tallies heating on a mesh, but its
fuel is one cell - one temperature - and its source rate deposits about 15 W,
nothing worth feeding back. `segmented.json` has eight cells that each take a
temperature and runs at about 4 kW, but tallies only per cell.

This is `segmented_model.xml` itself, read back, with one tally added: heating
over a cylindrical mesh spanning exactly the fuel, so its bins partition the
cell tallies. The geometry, the materials, the temperature interpolation and
the source are segmented's by construction rather than by copying, and the
connection is segmented's with the mesh named.

    .venv-engines/Scripts/python.exe examples/engines/make_pin_loop_case.py

Writes `pin_loop_model.xml` and the connection `pin_loop.json`. Running it
needs the transport executable and nuclear data - see ENGINE_INTEGRATIONS.md.
"""
import json
import math
from pathlib import Path
import sys

import openmc

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import make_segmented_case as segmented                   # noqa: E402

# Rings, sectors and slices of the heating mesh. The bins reach the app as a
# cloud of points, each at its bin's centroid, so a ring needs sectors: a whole
# ring has no single place to stand for it.
RINGS, SECTORS, SLICES = 4, 8, 40
MESH_TALLY = 3


def main(rings=RINGS, sectors=SECTORS, slices=SLICES, out=HERE, stem="pin_loop",
         particles=None):
    out = Path(out)
    model = openmc.Model.from_model_xml(HERE / "segmented_model.xml")
    fuel = [cell for cell in model.geometry.get_all_cells().values()
            if cell.fill is not None and cell.fill.id == 1]
    assert len(fuel) == segmented.SEGMENTS, len(fuel)

    # Exactly the fuel: every heating event in a fuel cell lands in one bin,
    # and nothing outside the fuel lands in any.
    radius, height = segmented.FUEL_RADIUS, segmented.HEIGHT
    mesh = openmc.CylindricalMesh(
        mesh_id=2,
        r_grid=[radius * i / rings for i in range(rings + 1)],
        phi_grid=[2 * math.pi * j / sectors for j in range(sectors + 1)],
        z_grid=[-height / 2 + height * k / slices for k in range(slices + 1)])
    on_mesh = openmc.Tally(tally_id=MESH_TALLY)
    on_mesh.filters = [openmc.MeshFilter(mesh)]
    on_mesh.scores = ["heating-local"]
    model.tallies.append(on_mesh)
    if particles:
        model.settings.particles = int(particles)
    model.export_to_model_xml(out / f"{stem}_model.xml")

    connection = json.loads((HERE / "segmented.json").read_text(encoding="utf-8"))
    connection["model"] = f"{stem}_model.xml"
    if particles:
        connection["particles"] = int(particles)
    entry = connection["regions"]["Fuel"]
    # The bins whose heating becomes values on a mesh, and where the pin's
    # centre is in the model, in cm - stated, as the cells' origin is.
    entry["meshes"] = {"heat_source": {"tally": MESH_TALLY,
                                       "origin": list(entry["origin"])}}
    # What this model takes for granted, carried out with every number a
    # study computes from it.
    connection["assumptions"] = [
        "The geometry is fixed: the pin does not expand as it heats, so the "
        "reactivity that expansion would take away is not in k.",
        "Each of the eight axial slices of fuel takes one temperature, its mean "
        "over the slice; the radial profile inside a slice is not seen by the "
        "transport.",
        "The water stays at the temperature the model file gives it; nothing "
        "heats it.",
        "The power is stated, not found: the heating is normalised to a source "
        "of 2.7e14 neutrons per second, which deposited 4,028 W in the fuel in "
        "the run that checks this study.",
        "Every tally carries Monte Carlo scatter: at 20,000 particles in 120 "
        "active batches about one watt in a hundred moves between two runs.",
    ]
    (out / f"{stem}.json").write_text(json.dumps(connection, indent=2) + "\n",
                                      encoding="utf-8")
    print(f"wrote {stem}_model.xml and {stem}.json: {segmented.SEGMENTS} "
          f"transport cells, heating on {rings} rings x {sectors} sectors x "
          f"{slices} slices = {rings * sectors * slices} bins")


if __name__ == "__main__":
    main()
