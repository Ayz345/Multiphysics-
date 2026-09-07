"""Write the Godiva criticality case and its connection.

Godiva is HEU-MET-FAST-001 in the ICSBEP handbook: a bare sphere of highly
enriched uranium, and one of the most reproduced critical experiments there is.
Its benchmark eigenvalue is 1.0000 +/- 0.0010, which is what makes it worth
having here - a k_eff the app computes can be compared against a number nobody
in this project chose.

The dimensions and composition below are the benchmark specification:
radius 8.7407 cm, density 18.74 g/cm3, and the three uranium isotopes at the
atom fractions given for the HEU alloy.

Run with an interpreter that has the OpenMC Python API:

    .venv-engines/Scripts/python.exe examples/engines/make_godiva_case.py

This writes the model only. Running it needs the transport executable and
fissile nuclear data, which on Windows means a Linux runtime - see
ENGINE_INTEGRATIONS.md.
"""
import json
from pathlib import Path

import openmc

HERE = Path(__file__).resolve().parent

RADIUS_CM = 8.7407          # HEU-MET-FAST-001 benchmark sphere
DENSITY = 18.74             # g/cm3
ATOM_FRACTIONS = {          # benchmark HEU alloy, atom fractions, summing to 1
    "U234": 0.0102,
    "U235": 0.9371,
    "U238": 0.0527,
}


def main():
    fuel = openmc.Material(material_id=1, name="Fuel")
    for nuclide, fraction in ATOM_FRACTIONS.items():
        fuel.add_nuclide(nuclide, fraction)
    fuel.set_density("g/cm3", DENSITY)

    surface = openmc.Sphere(r=RADIUS_CM, boundary_type="vacuum")
    cell = openmc.Cell(cell_id=1, fill=fuel, region=-surface)

    settings = openmc.Settings()
    settings.run_mode = "eigenvalue"
    settings.batches, settings.inactive, settings.particles = 130, 30, 5000
    settings.seed = 1729
    settings.source = openmc.IndependentSource(
        space=openmc.stats.Point((0, 0, 0)))

    tallies = []
    for ident, score in ((1, "flux"), (2, "heating-local")):
        tally = openmc.Tally(tally_id=ident)
        tally.filters = [openmc.CellFilter(cell)]
        tally.scores = [score]
        tallies.append(tally)

    model = openmc.Model(openmc.Geometry([cell]), openmc.Materials([fuel]),
                         settings, openmc.Tallies(tallies))
    model.export_to_model_xml(HERE / "godiva_model.xml")

    connection = {
        "model": "godiva_model.xml",
        "fixed_geometry": True,
        "where": ["Core"],
        # An eigenvalue calculation is not normalized by the source; a rate is
        # still required by the protocol for the tallies that are, and must be
        # set to the intended power rather than inferred from k.
        "source_rate": 1e12,
        "regions": {
            "Core": {
                "material_id": 1,
                "nuclides": dict(ATOM_FRACTIONS),
                "tallies": {"neutron_flux": 1, "heat_source": 2,
                            "power_density": 2},
            }
        },
        # The statistics the published comparison was measured with. A
        # benchmark check is only as good as its own uncertainty, and at the
        # 5000 histories the model file carries, k_eff's standard deviation is
        # larger than the benchmark's and the comparison says little.
        "batches": 160,
        "inactive": 30,
        "particles": 20000,
        "seed": 1729,
        "runtime": "wsl",
        "distribution": "Ubuntu-24.04",
        "container_python": "/opt/conda/envs/omc/bin/python",
        "executable": "/opt/conda/envs/omc/bin/openmc",
        "cross_sections": "/opt/nucdata/hdf5/cross_sections.xml",
        "timeout": 1800,
    }
    out = HERE / "godiva.json"
    out.write_text(json.dumps(connection, indent=2), encoding="utf-8")
    print(f"wrote {HERE / 'godiva_model.xml'} and {out}")
    print(f"Godiva: bare HEU sphere, r = {RADIUS_CM} cm, {DENSITY} g/cm3.")
    print("Benchmark k_eff = 1.0000 +/- 0.0010 (ICSBEP HEU-MET-FAST-001).")


if __name__ == "__main__":
    main()
