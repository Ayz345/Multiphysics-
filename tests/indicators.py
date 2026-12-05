"""
The project's two indicators (docs/PROCESS_AND_RESULTS.md, stage 5c), re-derived from the shipped studies.

    python tests/indicators.py

The leading indicator was the number of states the integrator advances in the
most capable shipped study. Counted that way, a study whose temperature field
is solved on thousands of nodes by a finite-element solve reads as the handful
of states the model keeps beside it, so roadmap stage 5c restated it:

  unknowns solved   the model's states, as the old count takes them, plus the
                    free nodes of every mesh an engine solves a field on - the
                    nodes of the mesh less those held at a stated value, which
                    are known before the solve

A Monte Carlo tally is not counted. Its bins are estimates of where particles
deposited something, not unknowns a solve found, and they are listed beside
the count rather than in it.

The meshes are made the way the run makes them - `mesh_for`, from the study's
own geometry and its own mesh size - so nothing here runs a solver; it needs
gmsh, and it needs nothing else. `tests/check_coupled_study.py` holds the count
for study 28 to the size of the field its run actually returned.

The second indicator is how many shipped studies use an external solver: a
program the app drives rather than code running inside it. The app's own
finite-element backend is an adopted library in process, and alone it would
not count; OpenMC, CalculiX and OpenFOAM do.
"""

import glob
import json
import os
import sys
import xml.etree.ElementTree as ElementTree

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
os.chdir(ROOT)

import g4blocks           # noqa: F401,E402  (registers the block types)
import g4compile          # noqa: E402
import g4study            # noqa: E402


def held_nodes(mesh, adapter, region):
    """Points of `mesh` on a face the connection holds at a stated value."""
    boundary = (adapter.options().get("boundary") or {})
    faces = boundary.get(region, boundary) if isinstance(boundary, dict) else {}
    held = set()
    for face, value in (faces or {}).items():
        if value is None or face not in mesh.faces:
            continue
        held.update(mesh.faces[face])
    return held


def solved_meshes(plan):
    """(engine, body, nodes, free nodes) for every mesh an engine solves on."""
    out = []
    for block in plan.engines.values():
        adapter = block.adapter
        if adapter is None or not adapter.mesh_outputs():
            continue
        geometry = block.geometry_at(0.0) if block.geometry_at else {}
        for region in block.regions:
            try:
                mesh = adapter.mesh_for(region, geometry)
            except Exception as error:
                raise SystemExit(f"{block.name} could not mesh {region}: {error}")
            if mesh is None:
                continue
            nodes = len(mesh.points)
            out.append((adapter.ID, region, nodes,
                        nodes - len(held_nodes(mesh, adapter, region))))
    return out


def tally_bins(plan):
    """(engine, body, bins) for every Monte Carlo tally on a mesh."""
    out = []
    for block in plan.engines.values():
        adapter = block.adapter
        if adapter is None or adapter.ID != "openmc":
            continue
        options = adapter.options()
        root = ElementTree.parse(options["model"]).getroot()
        meshes = {m.get("id"): m for m in root.iter("mesh")}
        tallies = {t.get("id"): t for t in root.iter("tally")}
        filters = {f.get("id"): f for f in root.iter("filter")}
        for region, entry in (options.get("regions") or {}).items():
            seen = set()
            for described in (entry.get("meshes") or {}).values():
                tally = tallies[str(described["tally"])]
                for filter_id in tally.find("filters").text.split():
                    mesh_id = filters[filter_id].find("bins").text.strip()
                    if mesh_id in seen:
                        continue
                    seen.add(mesh_id)
                    mesh = meshes[mesh_id]
                    bins = 1
                    for axis in ("r_grid", "phi_grid", "z_grid"):
                        grid = mesh.find(axis)
                        if grid is not None:
                            bins *= len(grid.text.split()) - 1
                    dimension = mesh.find("dimension")
                    if dimension is not None:
                        bins = 1
                        for n in dimension.text.split():
                            bins *= int(n)
                    out.append((adapter.ID, region, bins))
    return out


def count(path):
    study = g4study.Study.load(path)
    plan = g4compile.compile_study(study, study.spec())
    if plan.problems:
        raise SystemExit(f"{os.path.basename(path)} does not compile: "
                         + "; ".join(plan.problems))
    plan.model._layout_state()
    states = len(plan.model._initial_state())
    meshes = solved_meshes(plan)
    external = sorted({block.adapter.ID for block in plan.engines.values()
                       if block.adapter is not None
                       and hasattr(block.adapter, "needed_executable")
                       and block.adapter.needed_executable(block.adapter.options())})
    return {"states": states, "meshes": meshes, "bins": tally_bins(plan),
            "engines": sorted({e.engine for e in study.engine_uses}),
            "external": external,
            "unknowns": states + sum(free for _e, _r, _n, free in meshes)}


def main():
    rows = {os.path.basename(p): count(p)
            for p in sorted(glob.glob(os.path.join(ROOT, "studies", "*.json")))}
    print(f"{'study':<26} {'states':>6} {'unknowns':>9}  {'engines':<18} "
          f"meshes solved on / tally bins (not counted)")
    for name, row in rows.items():
        meshes = "; ".join(f"{engine} {free:,} free of {nodes:,} nodes"
                           for engine, _r, nodes, free in row["meshes"])
        bins = "; ".join(f"{engine} {bins:,} bins" for engine, _r, bins in row["bins"])
        print(f"{name:<26} {row['states']:>6} {row['unknowns']:>9,}  "
              f"{', '.join(row['engines']) or '-':<18} "
              f"{' / '.join(x for x in (meshes, bins) if x)}")
    top = max(rows, key=lambda n: rows[n]["unknowns"])
    old = max(rows, key=lambda n: rows[n]["states"])
    with_engines = [n for n, r in rows.items() if r["external"]]
    print()
    print(f"First indicator, restated: {rows[top]['unknowns']:,} unknowns solved in "
          f"{top}. Counted the old way, states only: {rows[old]['states']} in {old}.")
    print(f"Second indicator: {len(with_engines)} of {len(rows)} shipped studies use "
          f"an external solver" + (f" ({', '.join(with_engines)})" if with_engines else ""))
    print(json.dumps({n: {"states": r["states"], "unknowns": r["unknowns"]}
                      for n, r in rows.items()}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
