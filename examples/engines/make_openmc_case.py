"""Generate a fixed-source water-sphere smoke test; requires OpenMC Python.

Run here, then set cross_sections in openmc.json to the installed nuclear data.
This is a connection example, not a reactor benchmark.
"""
import json
from pathlib import Path
import openmc

root = Path(__file__).resolve().parent
water = openmc.Material(material_id=1, name="Body")
water.add_nuclide("H1", 2)
water.add_nuclide("O16", 1)
water.set_density("g/cm3", 1)
surface = openmc.Sphere(r=1, boundary_type="vacuum")
cell = openmc.Cell(cell_id=1, fill=water, region=-surface)
settings = openmc.Settings()
settings.run_mode = "fixed source"
settings.batches, settings.particles, settings.seed = 10, 1000, 1729
settings.source = openmc.IndependentSource(space=openmc.stats.Point((0, 0, 0)),
                                          energy=openmc.stats.Discrete([1e6], [1]))
tallies = []
for ident, score in ((1, "flux"), (2, "heating-local")):
    tally = openmc.Tally(tally_id=ident)
    tally.filters = [openmc.CellFilter(cell)]
    tally.scores = [score]
    tallies.append(tally)
model = openmc.Model(openmc.Geometry([cell]), openmc.Materials([water]), settings, openmc.Tallies(tallies))
model.export_to_model_xml(root / "openmc_model.xml")
(root / "openmc.json").write_text(json.dumps({
    "model": "openmc_model.xml", "fixed_geometry": True, "where": ["Body"],
    "source_rate": 1e6, "regions": {"Body": {"material_id": 1,
        "nuclides": {"H1": 2/3, "O16": 1/3},
        "tallies": {"neutron_flux": 1, "heat_source": 2, "power_density": 2}}}
}, indent=2), encoding="utf-8")
print("Generated openmc_model.xml and openmc.json. Match Body to a 1 cm radius water sphere.")
