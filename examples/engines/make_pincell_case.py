"""Write an LEU pin cell, for a Doppler coefficient with an unambiguous sign.

Godiva answers the eigenvalue question against a published benchmark, but it is
a bare fast metal system whose Doppler coefficient is nearly zero - correct,
and useless as a check, because a coefficient consistent with zero cannot tell
a working measurement from a broken one.

This is the opposite case: low-enriched UO2 in water, a thermal spectrum, and
enough U-238 for resonance absorption to dominate. Heating the fuel broadens
those resonances, more neutrons are captured, and k falls. The coefficient is
firmly negative, by a few pcm per kelvin, and a bridge that reported a positive
one would be visibly wrong.

Deliberately simplified, and not a benchmark:

  * No cladding. Zirconium data is not in the two-element library this machine
    downloaded, and cladding is not what makes the Doppler effect.
  * No S(alpha,beta) thermal scattering law for hydrogen in water, so the
    thermal spectrum is free-gas. That shifts k_eff and is the reason no
    absolute eigenvalue is claimed here. It does **not** move the fuel
    resonances, which are epithermal, so the coefficient this case exists to
    measure is unaffected.
  * Reflective boundaries: an infinite lattice, not a core.

Run with an interpreter that has the OpenMC Python API:

    .venv-engines/Scripts/python.exe examples/engines/make_pincell_case.py
"""
import json
import math
from pathlib import Path

import openmc

HERE = Path(__file__).resolve().parent

PITCH = 1.26            # cm, a typical PWR lattice pitch
FUEL_RADIUS = 0.41      # cm
FUEL_DENSITY = 10.4     # g/cm3, UO2
WATER_DENSITY = 0.74    # g/cm3, hot pressurised water
ENRICHMENT = 0.049      # atom fraction U235 among the uranium

# UO2 as atom fractions over the whole compound: one uranium to two oxygen.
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
    top = openmc.ZPlane(z0=+PITCH / 2, boundary_type="reflective")
    bottom = openmc.ZPlane(z0=-PITCH / 2, boundary_type="reflective")

    fuel_cell = openmc.Cell(cell_id=1, fill=fuel, region=-pin & -top & +bottom)
    water_cell = openmc.Cell(cell_id=2, fill=water,
                             region=+pin & -box & -top & +bottom)

    settings = openmc.Settings()
    settings.run_mode = "eigenvalue"
    settings.batches, settings.inactive, settings.particles = 130, 30, 5000
    settings.seed = 1729
    settings.source = openmc.IndependentSource(
        space=openmc.stats.Point((0, 0, 0)))

    tally = openmc.Tally(tally_id=1)
    tally.filters = [openmc.CellFilter(fuel_cell)]
    tally.scores = ["flux"]
    heating = openmc.Tally(tally_id=2)
    heating.filters = [openmc.CellFilter(fuel_cell)]
    heating.scores = ["heating-local"]

    model = openmc.Model(openmc.Geometry([fuel_cell, water_cell]),
                         openmc.Materials([fuel, water]), settings,
                         openmc.Tallies([tally, heating]))
    model.export_to_model_xml(HERE / "pincell_model.xml")

    connection = {
        "model": "pincell_model.xml",
        "fixed_geometry": True,
        # Only the fuel is a live region: the moderator's temperature is not
        # what this case measures, and mapping it would let a coupled model
        # move both at once and call the result a fuel coefficient.
        "where": ["Fuel"],
        "source_rate": 1e12,
        "regions": {
            "Fuel": {
                "material_id": 1,
                "nuclides": dict(FUEL_NUCLIDES),
                "tallies": {"neutron_flux": 1, "heat_source": 2,
                            "power_density": 2},
            }
        },
        "coefficients": {"alpha_fuel": {"delta_temperature": 606.0}},
        "batches": 130,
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
    out = HERE / "pincell.json"
    out.write_text(json.dumps(connection, indent=2), encoding="utf-8")

    # The same pin, burnt rather than perturbed. Five days at a representative
    # linear rating: long enough to move U-235 by half a per cent and to bring
    # xenon to equilibrium, short enough to run in minutes.
    burn = {key: value for key, value in connection.items()
            if key != "coefficients"}
    burn["depletion"] = {
        "chain": "/opt/nucdata/chain/chain_endfb80_pwr.xml",
        "timesteps": [1.0, 1.0, 1.0, 1.0, 1.0],
        "units": "d",
        "power": 250.0,
        # The **fuel** volume, not the cell's. Depletion normalises the power
        # over the atoms it is told about, so taking the app's body volume - a
        # box enclosing the whole lattice cell, three times larger - would
        # spread the same watts over three times the fuel and under-burn it by
        # that factor. `fixed_geometry` asserts the mesh matches the body; this
        # is the number that assertion is actually about.
        "volume_cm3": round(math.pi * FUEL_RADIUS ** 2 * PITCH, 6),
        # What to report atom counts for. Named here because which nuclides
        # matter is a property of the question, and a 3820-nuclide chain has no
        # sensible default.
        "track": ["U235", "U238", "Pu239", "Xe135", "Cs137"],
    }
    # Enough histories that the reactivity the burn costs clears the Monte
    # Carlo noise. At 100k histories per step the standard deviation on k is
    # around 250 pcm, which is the same size as five days of depletion, and
    # k_eff then wanders rather than falls.
    burn["particles"] = 5000
    burn["batches"] = 80
    burn["inactive"] = 10
    burn["timeout"] = 5400
    burnt = HERE / "pincell_burn.json"
    burnt.write_text(json.dumps(burn, indent=2), encoding="utf-8")

    print(f"wrote {HERE / 'pincell_model.xml'}, {out} and {burnt}")
    print(f"LEU pin cell: {ENRICHMENT * 100:.1f}% enriched UO2, {PITCH} cm pitch, "
          f"fuel 294 K -> 900 K.")
    print("Expect a firmly negative alpha_fuel of a few pcm/K,")
    print("and five days at 250 W to deplete about half a per cent of the U-235.")


if __name__ == "__main__":
    main()
