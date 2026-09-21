"""Roadmap stage 6b, DAGMC measured against CSG - step 3, in WSL with omc's
OpenMC (built with DAGMC; omc is not changed - this only reads the .h5m files
the throwaway env dagmc6b wrote; see ENGINE_INTEGRATIONS.md, "DAGMC, measured
and not adopted", and run.sh here for the whole measurement):

    /opt/conda/envs/omc/bin/python compare.py <variant> <seed> <out_dir>
    variants: csg_exact  csg_equal_1p5  dagmc_1p5  csg_equal_0p75  dagmc_0p75
              volume_<variant>   (OpenMC's stochastic volume of the fuel only)

Study 28's pin, as one fuel cell in water: the reference model's materials
(pin_loop_model.xml: UO2 10.4 g/cm3, water 0.74 g/cm3), fuel at 900 K, a
1.26 cm square lattice cell with reflective sides. The fuel runs z = -20 to
+20 cm; the box runs one centimetre past it at each end, vacuum there, in
every variant - so no DAGMC surface lies on a CSG boundary. Variants:

    csg_exact        the cylinder, r = 0.41 cm, as OpenMC's reference does it
    csg_equal_<m>    a cylinder holding the <m> mesh's volume (r smaller), so a
                     difference from DAGMC is tracking, not the volume
    dagmc_<m>        the fuel as the boundary of meshfem's own mesh at <m>,
                     water the implicit complement

Tallied: k, and heating-local on the reference's 1,280-bin cylindrical mesh.
Settings are the study's own: 20,000 particles, 150 batches, 30 inactive.
Writes <out_dir>/<variant>_s<seed>.json with k, its sigma, the heating per
bin with its sigma, the wall time of the transport, and the lost particles.
"""
import json
import math
import os
import sys
import time

import numpy as np
import openmc

# The .h5m files make_h5m.py wrote: in the folder this runs in, unless
# DAGMC_FILES says where.
FILES = os.environ.get("DAGMC_FILES", os.getcwd())
R, HALF, PITCH = 0.41, 20.0, 1.26
XS = "/opt/nucdata/hdf5/cross_sections.xml"
MESH_CM3 = {"1p5": 20.77728, "0p75": 21.03712}      # from pin_surface.py
PARTICLES = int(os.environ.get("PARTICLES", 20000))
BATCHES = int(os.environ.get("BATCHES", 150))
INACTIVE = int(os.environ.get("INACTIVE", 30))


def materials():
    fuel = openmc.Material(name="fuel")
    fuel.set_density("g/cm3", 10.4)
    for nuclide, fraction in (("U235", 0.016333333333333335), ("U238", 0.317),
                              ("O16", 0.6666666666666666)):
        fuel.add_nuclide(nuclide, fraction, "ao")
    fuel.temperature = 900.0
    water = openmc.Material(name="water")
    water.set_density("g/cm3", 0.74)
    water.add_nuclide("H1", 0.6666666666666666, "ao")
    water.add_nuclide("O16", 0.3333333333333333, "ao")
    mats = openmc.Materials([fuel, water])
    mats.cross_sections = XS
    return fuel, water, mats


def box():
    sides = [openmc.XPlane(-PITCH / 2, boundary_type="reflective"),
             openmc.XPlane(PITCH / 2, boundary_type="reflective"),
             openmc.YPlane(-PITCH / 2, boundary_type="reflective"),
             openmc.YPlane(PITCH / 2, boundary_type="reflective"),
             openmc.ZPlane(-HALF - 1.0, boundary_type="vacuum"),
             openmc.ZPlane(HALF + 1.0, boundary_type="vacuum")]
    return (+sides[0] & -sides[1] & +sides[2] & -sides[3]
            & +sides[4] & -sides[5])


def geometry(variant, fuel, water):
    inside = box()
    if variant.startswith("csg"):
        radius = R
        if variant.startswith("csg_equal_"):
            radius = math.sqrt(MESH_CM3[variant.split("_")[-1]] / (math.pi * 2 * HALF))
        pin = openmc.ZCylinder(r=radius)
        caps = +openmc.ZPlane(-HALF) & -openmc.ZPlane(HALF)
        fuel_cell = openmc.Cell(cell_id=100, fill=fuel, region=-pin & caps)
        water_cell = openmc.Cell(cell_id=2, fill=water,
                                 region=inside & ~(-pin & caps))
        return openmc.Geometry([fuel_cell, water_cell]), fuel_cell, radius
    mesh = variant.split("_")[-1]
    universe = openmc.DAGMCUniverse(os.path.join(FILES, f"pin_{mesh}mm.h5m"),
                                    auto_geom_ids=True)
    outer = openmc.Cell(cell_id=1, fill=universe, region=inside)
    return openmc.Geometry(openmc.Universe(cells=[outer])), None, None


def model(variant, seed):
    fuel, water, mats = materials()
    geo, fuel_cell, radius = geometry(variant, fuel, water)
    settings = openmc.Settings()
    settings.run_mode = "eigenvalue"
    settings.particles, settings.batches, settings.inactive = (
        PARTICLES, BATCHES, INACTIVE)
    settings.seed = seed
    settings.temperature = {"method": "interpolation", "range": (250.0, 2500.0)}
    settings.source = openmc.IndependentSource(space=openmc.stats.Box(
        (-R, -R, -HALF), (R, R, HALF)))
    mesh = openmc.CylindricalMesh(
        r_grid=np.linspace(0.0, R, 5), phi_grid=np.linspace(0.0, 2 * math.pi, 9),
        z_grid=np.linspace(-HALF, HALF, 41))
    tally = openmc.Tally(name="heating")
    tally.filters = [openmc.MeshFilter(mesh)]
    tally.scores = ["heating-local"]
    return openmc.Model(geo, mats, settings, openmc.Tallies([tally])), fuel_cell, radius


def transport(variant, seed, out):
    work = os.path.join(out, f"{variant}_s{seed}")
    os.makedirs(work, exist_ok=True)
    m, _cell, radius = model(variant, seed)
    began = time.time()
    point = m.run(cwd=work, output=False)
    took = time.time() - began
    with openmc.StatePoint(point) as sp:
        k = sp.keff
        tally = sp.get_tally(name="heating")
        mean = tally.mean.flatten().tolist()
        std = tally.std_dev.flatten().tolist()
    # A run that loses more than OpenMC's own limit of particles stops; one
    # that finishes lost at most that many.
    return {"variant": variant, "seed": seed, "radius_cm": radius,
            "k": k.nominal_value, "k_sigma": k.std_dev, "wall_s": took,
            "heating": mean, "heating_sigma": std,
            "particles": PARTICLES, "batches": BATCHES}


def volume(variant, out, samples=10_000_000):
    """OpenMC's own stochastic volume of the fuel material, with its sigma."""
    variant = variant[len("volume_"):]
    work = os.path.join(out, f"volume_{variant}")
    os.makedirs(work, exist_ok=True)
    m, _cell, _radius = model(variant, 1)
    fuel = next(mat for mat in m.materials if mat.name == "fuel")
    calc = openmc.VolumeCalculation([fuel], samples,
                                    (-PITCH / 2, -PITCH / 2, -HALF - 1.0),
                                    (PITCH / 2, PITCH / 2, HALF + 1.0))
    m.settings.volume_calculations = [calc]
    began = time.time()
    m.calculate_volumes(cwd=work, output=False)
    took = time.time() - began
    results = [f for f in os.listdir(work) if f.startswith("volume_")]
    calc.load_results(os.path.join(work, sorted(results)[0]))
    got = calc.volumes[fuel.id]
    return {"variant": variant, "samples": samples, "fuel_cm3": got.nominal_value,
            "sigma_cm3": got.std_dev, "wall_s": took}


def main():
    variant, seed, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    os.makedirs(out, exist_ok=True)
    got = volume(variant, out) if variant.startswith("volume_") else \
        transport(variant, seed, out)
    name = (variant if variant.startswith("volume_") else f"{variant}_s{seed}")
    with open(os.path.join(out, name + ".json"), "w") as handle:
        json.dump(got, handle)
    brief = {k: v for k, v in got.items() if k not in ("heating", "heating_sigma")}
    print(json.dumps(brief))


if __name__ == "__main__":
    main()
