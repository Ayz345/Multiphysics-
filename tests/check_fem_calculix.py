"""
The finite-element backend and CalculiX, on one mesh, agree.

Roadmap stage 5 adopts scikit-fem as the app's in-process finite-element
backend, `g4fem`, and asks that the code the 1-D domains use also runs at
ndim = 3. `tests/test_fem_backend.py` holds that code to closed forms. This
holds it to another finite-element code: the tube a study describes, meshed
once by gmsh through `g4volmesh`, solved by CalculiX from the deck the app
writes and by `g4fem` from the same tetrahedra, and compared node by node.

Both are linear tetrahedra with a constant gradient in each - CalculiX's C3D4
and scikit-fem's P1 - so the two should be one linear system, and they differ
only by how each solves it and how many figures CalculiX prints. Three loads:

  held faces only          conduction through the wall, inner face hot
  a uniform source         plus heat made evenly through the metal
  heat at the nodes        plus watts placed node by node, the way a mapped
                           heat source arrives - CalculiX's *CFLUX, and the
                           same numbers on the backend's states

And one contract where two held faces meet at different values (second review
of stage 5, F1): an end held at its own temperature, meeting both the bore and
the skin, is refused by both without a precedence and, with one, is held the
same way at every shared node by both, which then agree node by node again.

Needs gmsh and the CalculiX executable the other checks use.

    python tests/check_fem_calculix.py
"""

import math
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import g4engine                                           # noqa: E402
import g4fem                                              # noqa: E402
import g4volmesh                                          # noqa: E402

CCX = ROOT / "tools/solvers/calculix/ccx_static.exe"
INNER, OUTER, HALF = 0.004, 0.009, 0.006
K, HOT, COLD = 15.0, 700.0, 300.0
SOURCE = 4.0e7                        # W/m3


HELD = {"inner": HOT, "outer": COLD}


def calculix(body, source=0.0, loads=None, held=HELD, precedence=()):
    deck = body.heat_deck(conductivity=K, boundary=held,
                          source=source, initial=COLD, loads=loads,
                          precedence=precedence)
    folder = Path(tempfile.mkdtemp(prefix="fem_calculix_"))
    (folder / "job.inp").write_text(deck, encoding="utf-8")
    done = subprocess.run([str(CCX), "-i", "job"], cwd=folder,
                          capture_output=True, text=True, timeout=900)
    log = done.stdout + done.stderr
    if "*ERROR" in log.upper() or done.returncode:
        raise SystemExit(f"CalculiX failed in {folder}:\n{log[-1500:]}")
    return g4volmesh.read_field((folder / "job.dat").read_text(), body.nodes)


def backend(body, source=0.0, loads=None, held=HELD, precedence=()):
    """The same problem through g4fem: (temperature by node id, operator)."""
    tags = sorted(body.nodes)
    solid = g4fem.Solid(body.to_mesh())
    operator = solid.operator(held=tuple(held), precedence=precedence)
    states = [tags[place] for place in operator.places[:operator.states]]
    heat = source * operator.measures
    if loads:
        heat = heat + np.array([loads.get(tag, 0.0) for tag in states])
    values = operator.solve(K, held=held, source=heat)
    return ({tags[place]: float(value)
             for place, value in zip(operator.places, values)}, operator)


def main():
    if not CCX.is_file():
        print(f"not runnable here: no CalculiX at {CCX}")
        return 0
    adapter = g4engine.make_adapter(
        "meshfem", "probe",
        {"config": str(ROOT / "examples/engines/meshfem.json")})
    usable, why = adapter.available()
    if not usable:
        print(f"not runnable here: {why}")
        return 0

    body = g4volmesh.Body.from_volume(
        {"name": "Tube", "shape": "tube", "unit": "m",
         "params": {"rmin": INNER, "rmax": OUTER, "half_z": HALF}})
    body.mesh(size=0.0008)
    print(f"a tube {INNER * 1000:g} to {OUTER * 1000:g} mm, "
          f"{2 * HALF * 1000:g} mm tall: {len(body.nodes)} nodes, "
          f"{len(body.elements)} linear tetrahedra, meshed once by gmsh")

    # A mapped heat source's shape: watts at each node, heavier near the bore.
    rng = np.random.default_rng(5)
    loads = {tag: float(2e-3 * (OUTER / math.hypot(x, y)) * rng.random())
             for tag, (x, y, _z) in body.nodes.items()}

    worst, first = 0.0, None
    for label, source, placed in (("held faces only", 0.0, None),
                                  ("a uniform source", SOURCE, None),
                                  ("heat at the nodes", SOURCE, loads)):
        theirs = calculix(body, source, placed)
        ours, operator = backend(body, source, placed)
        first = first or theirs
        moved = max(abs(theirs[tag] - first[tag]) for tag in body.nodes)
        # CalculiX prints a temperature to seven significant figures, so the
        # closest two solutions of one system can read is half a unit in the
        # seventh - at each node, for the size of the number printed there.
        excess = max(abs(ours[tag] - theirs[tag])
                     - 0.5 * 10.0 ** (math.floor(math.log10(abs(theirs[tag])))
                                      - 6)
                     for tag in body.nodes)
        gap = max(abs(ours[tag] - theirs[tag]) for tag in body.nodes)
        # Beyond that, what is left is the two solvers' own rounding, which
        # measured 2e-8 K here: a millionth of a kelvin is allowed.
        print(f"  {label:<20} moves the field up to {moved:7.3f} K; largest "
              f"difference at any node {gap:.1e} K, {max(excess, 0.0):.1e} K "
              f"beyond the figures CalculiX prints")
        assert excess <= 1e-6, (label, gap, excess)
        worst = max(worst, excess)

    # And the same operator on the same mesh closes its own balance: what the
    # held faces take out is what was put in.
    ours, operator = backend(body, SOURCE, loads)
    tags = sorted(body.nodes)
    values = np.array([ours[tags[p]] for p in operator.places])
    crossing = operator.face_flows(K, values[:operator.states],
                                   held={"inner": HOT, "outer": COLD})
    made = SOURCE * float(np.sum(operator.measures)) + sum(
        loads[tags[p]] for p in operator.places[:operator.states])
    balance = abs(crossing["inner"] + crossing["outer"] + made) / made
    print(f"  heat balance of the backend's own solution: {balance:.1e} of "
          f"the {made:.4g} W made")
    assert balance < 1e-9, balance

    # An end held at its own temperature meets the bore and the skin along
    # two circles. Without a precedence neither backend will choose.
    ends = {"inner": HOT, "outer": COLD, "z-": 450.0}
    try:
        body.heat_deck(conductivity=K, boundary=ends)
        raise AssertionError("the deck held two faces' edge at two values")
    except g4volmesh.MeshError as error:
        refused_deck = "z-" in str(error)
    try:
        backend(body, held=ends)
        raise AssertionError("g4fem held two faces' edge at two values")
    except g4fem.FemError as error:
        refused_fem = "z-" in str(error)
    assert refused_deck and refused_fem
    # With one, both hold every shared node at the face it puts first, and the
    # two solutions are one again.
    order = ("inner", "outer", "z-")
    theirs = calculix(body, SOURCE, None, held=ends, precedence=order)
    ours, _operator = backend(body, SOURCE, None, held=ends, precedence=order)
    edge = set(body.face_nodes["z-"]) & (set(body.face_nodes["inner"])
                                         | set(body.face_nodes["outer"]))
    assert all(theirs[n] in (HOT, COLD) and ours[n] == theirs[n] for n in edge)
    excess = max(abs(ours[tag] - theirs[tag])
                 - 0.5 * 10.0 ** (math.floor(math.log10(abs(theirs[tag]))) - 6)
                 for tag in body.nodes)
    print(f"  an end held at 450 K meeting both: refused by both without a "
          f"precedence; with one, the {len(edge)} shared nodes held alike and "
          f"{max(excess, 0.0):.1e} K beyond the printed figures at worst")
    assert excess <= 1e-6, excess
    worst = max(worst, excess)

    print(f"\nPASS: g4fem and CalculiX solve one mesh to the same temperatures "
          f"- held, heated evenly and heated node by node - to the seven "
          f"figures CalculiX prints, and {max(worst, 0.0):.1e} K beyond them "
          f"at worst across {HOT - COLD:g} K")
    return 0


if __name__ == "__main__":
    sys.exit(main())
