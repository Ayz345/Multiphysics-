"""
The conjugate heat case of stage 7b's M2: preCICE's flow-over-heated-plate
tutorial (preCICE tutorials 98a78fe2) set to the conditions of Vynnycky et al.
1998, Fig. 8(a) - Pr = 1e-2, lambda = 0.25, Re = 500, k = 1 - on the domain M2's
step 0 measured as the comparison domain.

    python3 make_cht_case.py <tutorial case dir> <new case dir> [key=value ...]

Run where the tutorial is (WSL here: /opt/precice-tutorials/flow-over-heated-plate).
Keys (defaults = the comparison domain; step 0, STEP0.md sections 2-3):
    height=2        the domain's height in b (the tutorial's 0.5). Above 0.5 b a
                    second row of blocks is stacked with coarser cells, so the
                    tutorial's near-wall mesh (41 cells, grading 15) is kept as is
    upstream=2      the inlet's distance before the plate, in b
    downstream=5    the outlet's distance after the plate, in b
    refine=1.0      a factor on every cell count (step 0's mesh band: 1.5)
    ny_top=20       cells in the stacked row, geometric grading 4
    k_solid=100     the solid's conductivity (W/m/K): 100 is k = 1 against the
                    fluid's mu Cp / Pr = 100; 500 is k = 5; 2000 is k = 20
    window=0.01     the coupling window and both solvers' time step (s); 0.1
                    diverges on every grown domain (step 0, section 2)
    max_time=100    the end (s); one flow-through of the plate is b / U = 10 s,
                    and the case is steady by ~60 s (step 0)
    inlet=uniform   uniform U at the inlet, or farfield: the paper's own
                    far-field velocity (p. 53) at the inlet's x, with C_d from
                    its Table 1 at Re = 500
    edge=1          the cells either side of the plate's leading edge made this
                    many times narrower (the tutorial's are 0.0025 b): the plate's
                    and the upstream block's gradings are solved for it, their
                    cell counts kept
    fluid_only=0    1: the fluid alone, for Table 1 - the plate's face held at
                    310 K, no preCICE, the wall's shear integrated beside its heat
    conform=1       1: the solid's cells along the interface made the fluid's
                    (the plate block's count and grading), so the two interface
                    meshes conform - the shipped case's one change to the
                    tutorial's meshes (Gate, 11 Oct: the tutorial's 32 uniform
                    cells, mapped nearest-neighbour, leave the balance at
                    -1.75e-3); 0 keeps the tutorial's 32
    solid_nx=0      the solid's cells along the interface instead (with the plate
                    block's grading), for the solid's mesh band: 0 = as above
    solid_ny=16     the solid's cells through its depth (the tutorial's 16)
    plate_nx=0      the fluid's cells along the plate instead of 161 (with
                    edge=, the first cell's width; the solid's interface cells
                    follow where conform=1): a band over both sides at once

What changes from the tutorial: g = 0 (the paper is forced convection), constant
density 1 (Re = rho U b / mu = 500 stays), slip on the floor downstream of the
plate too (the paper's symmetry line), the domain, the window and end time;
both cases write 12 digits and only at the end; the fluid integrates its own
wall heat flux over the interface every step (the balance's fluid side). The
solid's mesh (32 x 16 over 1 x 0.25 b) is the tutorial's. Writes
make_cht_case.json in the new folder with the parameters and the fluid's cell
count.
"""
import json
import math
import os
import re
import shutil
import sys

TUTORIAL = "precice/tutorials 98a78fe2dc2f6c5d84b2b30d35d00352782236f8, flow-over-heated-plate"
CD_RE_HALF = 1.482          # Vynnycky et al. 1998, Table 1: C_d Re^1/2 at Re = 500
RE = 500.0
U = 0.1                     # the tutorial's free stream (m/s); b = 1 m


def parse(args):
    out = {"height": 2.0, "upstream": 2.0, "downstream": 5.0, "refine": 1.0,
           "ny_top": 20, "k_solid": 100.0, "window": 0.01, "max_time": 100.0,
           "inlet": "uniform", "edge": 1.0, "fluid_only": 0, "conform": 1,
           "solid_nx": 0, "solid_ny": 16, "plate_nx": 0}
    for arg in args:
        key, value = arg.split("=", 1)
        if key not in out:
            raise SystemExit(f"unknown key {key}; keys: {', '.join(out)}")
        if isinstance(out[key], str):
            out[key] = value
        else:
            out[key] = type(out[key])(float(value))
    if out["inlet"] not in ("uniform", "farfield"):
        raise SystemExit("inlet is uniform or farfield")
    return out


def sub(case, path, pattern, replacement, count=1):
    # Read as written on any side (a Windows checkout writes CRLF), written LF.
    with open(path, newline="") as handle:
        text = handle.read().replace("\r\n", "\n")
    new, n = re.subn(pattern, replacement, text, count=count, flags=re.M)
    if n == 0:
        raise SystemExit(f"{path}: nothing matched {pattern!r}")
    with open(path, "w", newline="\n") as handle:
        handle.write(new)
    print(f"  {os.path.relpath(path, case)}: {n} x {pattern[:50]!r}")


def counts(p):
    f = p["refine"]
    return {"up": max(2, round(81 * f * p["upstream"] / 0.5)),
            "mid": int(p.get("plate_nx") or 0) or max(2, round(161 * f)),
            "down": max(2, round(51 * f * p["downstream"] / 2.0)),
            "ny": max(2, round(41 * f)),
            "ny_top": max(2, round(p["ny_top"] * f))}


def block_mesh(p):
    """The fluid's blockMeshDict for the domain asked, the tutorial's lower row kept."""
    xs = [-p["upstream"], 0.0, 1.0, 1.0 + p["downstream"]]
    ys = [0.0, 0.5] + ([p["height"]] if p["height"] > 0.5 + 1e-12 else [])
    zs = [0.0, 0.4]
    index, verts = {}, []
    for j, y in enumerate(ys):
        for i, x in enumerate(xs):
            for k, z in enumerate(zs):
                index[(i, j, k)] = len(verts)
                verts.append((x, y, z))
    n = counts(p)
    up, mid = gradings(p)
    rows = [(n["up"], f"{up:.12g}"), (n["mid"], f"{mid:.12g}"), (n["down"], "1")]

    def hexa(i, j, nx, ny, gx, gy):
        return (f"    hex ({index[(i,j,0)]} {index[(i+1,j,0)]} {index[(i+1,j+1,0)]} {index[(i,j+1,0)]} "
                f"{index[(i,j,1)]} {index[(i+1,j,1)]} {index[(i+1,j+1,1)]} {index[(i,j+1,1)]}) "
                f"({nx} {ny} 1) simpleGrading ({gx} {gy} 1)")
    blocks = [hexa(i, 0, nx, n["ny"], gx, 15) for i, (nx, gx) in enumerate(rows)]
    if len(ys) == 3:
        blocks += [hexa(i, 1, nx, n["ny_top"], gx, 4) for i, (nx, gx) in enumerate(rows)]
    top_j = len(ys) - 1

    def face(a, b, c, d):
        return f"            ({index[a]} {index[b]} {index[c]} {index[d]})"
    patches = [
        ("inlet", [face((0, j, 0), (0, j + 1, 0), (0, j + 1, 1), (0, j, 1)) for j in range(top_j)]),
        ("outlet", [face((3, j, 0), (3, j + 1, 0), (3, j + 1, 1), (3, j, 1)) for j in range(top_j)]),
        ("top", [face((i, top_j, 0), (i + 1, top_j, 0), (i + 1, top_j, 1), (i, top_j, 1)) for i in range(3)]),
        ("slip-bottom", [face((0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1))]),
        ("bottom", [face((2, 0, 0), (3, 0, 0), (3, 0, 1), (2, 0, 1))]),
        ("interface", [face((1, 0, 0), (2, 0, 0), (2, 0, 1), (1, 0, 1))])]
    boundary = "\n".join(
        f"    {name}\n    {{\n        type wall;\n        faces\n        (\n" + "\n".join(faces)
        + "\n        );\n    }" for name, faces in patches)
    text = ("FoamFile\n{\n    version     2.0;\n    format      ascii;\n    class       dictionary;\n"
            "    object      blockMeshDict;\n}\n\n"
            f"// Stage 7b, M2 (make_cht_case.py): the tutorial's channel grown - inlet {xs[0]:g} b, "
            f"outlet {xs[3]:g} b, height {ys[-1]:g} b; the lower row is the tutorial's mesh "
            f"({n['up']}/{n['mid']}/{n['down']} x {n['ny']}, refine {p['refine']:g}).\n\n"
            "vertices\n(\n" + "\n".join(f"    ({x:g} {y:g} {z:g})" for x, y, z in verts) + "\n);\n\n"
            "blocks\n(\n" + "\n".join(blocks) + "\n);\n\nedges\n(\n);\n\nboundary\n(\n"
            + boundary + "\n);\n\nmergePatchPairs\n(\n);\n")
    cells = sum(nx * n["ny"] for nx, _ in rows) + (
        sum(nx * n["ny_top"] for nx, _ in rows) if len(ys) == 3 else 0)
    return text, cells


def first_cell(length, cells, ratio):
    """The first cell of `cells` growing geometrically to `ratio` times it."""
    if ratio == 1:
        return length / cells
    r = ratio ** (1.0 / (cells - 1))
    return length * (1 - r) / (1 - r ** cells)


def gradings(p):
    """(upstream, plate) x-gradings: the tutorial's .2 and 5 at edge = 1; for a
    finer edge, each solved so the cell beside the leading edge - the
    upstream block's last, the plate's first - is the tutorial's over `edge`."""
    if p["edge"] == 1 and not p.get("plate_nx"):
        return 0.2, 5.0
    n = counts(p)
    target = first_cell(1.0, max(2, round(161 * p["refine"])), 5.0) / p["edge"]

    def solve(length, cells, last):
        """The grading whose cell at the edge is `target`: the block's first
        (plate) or its last (upstream, which shrinks towards the edge)."""
        lo, hi = 1.0, 1e6
        for _ in range(200):
            g = math.sqrt(lo * hi)
            edge_cell = (first_cell(length, cells, 1.0 / g) * (1.0 / g) if last
                         else first_cell(length, cells, g))
            lo, hi = (g, hi) if edge_cell > target else (lo, g)
        return 1.0 / g if last else g
    return solve(p["upstream"], n["up"], True), solve(1.0, n["mid"], False)


def graded(length, cells, ratio):
    """blockMesh's nodes along one edge: `cells` cells growing geometrically so
    the last is `ratio` times the first."""
    if cells == 1 or ratio == 1:
        return [length * i / cells for i in range(cells + 1)]
    r = ratio ** (1.0 / (cells - 1))
    first = length * (1 - r) / (1 - r ** cells)
    nodes, at = [0.0], 0.0
    for i in range(cells):
        at += first * r ** i
        nodes.append(at)
    nodes[-1] = length
    return nodes


def inlet_centres(p):
    """The inlet's face centres' heights (m), in the order blockMesh lists them."""
    n = counts(p)
    lower = graded(0.5, n["ny"], 15.0)
    nodes = list(lower)
    if p["height"] > 0.5 + 1e-12:
        nodes += [0.5 + y for y in graded(p["height"] - 0.5, n["ny_top"], 4.0)[1:]]
    return [(a + b) / 2 for a, b in zip(nodes, nodes[1:])]


def farfield(x_paper, y_paper):
    """The paper's far-field velocity upstream (p. 53), over U: from
    psi ~ y + (C_d/2)[-1 + (1/pi) atan2(y, x)], u = d psi/dy, v = -d psi/dx."""
    cd = CD_RE_HALF / math.sqrt(RE)
    r2 = x_paper * x_paper + y_paper * y_paper
    return (1.0 + cd / (2 * math.pi) * x_paper / r2, cd / (2 * math.pi) * y_paper / r2)


FLUID_FUNCTIONS = """    wallHeatFlux
    {
        type            wallHeatFlux;
        libs            (fieldFunctionObjects);
        patches         (interface);
        writeControl    writeTime;
        log             false;
    }
    heatIntegral
    {
        type            surfaceFieldValue;
        libs            (fieldFunctionObjects);
        regionType      patch;
        name            interface;
        operation       areaIntegrate;
        fields          (wallHeatFlux);
        writeControl    timeStep;
        writeInterval   1;
        writeFields     false;
        log             false;
    }
"""


SHEAR_FUNCTIONS = """    wallShearStress
    {
        type            wallShearStress;
        libs            (fieldFunctionObjects);
        patches         (interface);
        writeControl    writeTime;
        log             false;
    }
    shearIntegral
    {
        type            surfaceFieldValue;
        libs            (fieldFunctionObjects);
        regionType      patch;
        name            interface;
        operation       areaIntegrate;
        fields          (wallShearStress);
        writeControl    timeStep;
        writeInterval   1;
        writeFields     false;
        log             false;
    }
"""


def to_fluid_only(fluid):
    """A made case's fluid as Table 1's problem: the plate's face held at
    310 K, no preCICE, and the wall's shear integrated beside its heat every
    step. Used here and by tests/check_cht_published.py on the shipped case."""
    sub(fluid, os.path.join(fluid, "system", "controlDict"),
        r"    preCICE_Adapter\n    \{[^}]*\}\n", "")
    sub(fluid, os.path.join(fluid, "system", "controlDict"),
        r"(    heatIntegral\n    \{[^}]*\}\n)", r"\1" + SHEAR_FUNCTIONS.replace("\\", "\\\\"))
    sub(fluid, os.path.join(fluid, "0", "T"),
        r"(    interface\n    \{\n        type\s+)fixedGradient;\n        gradient\s+uniform 0;",
        r"\1fixedValue;\n        value           uniform 310;")


def main(src, case, p):
    if os.path.exists(case):
        shutil.rmtree(case)
    os.makedirs(case)
    sides = ("fluid-openfoam",) if p["fluid_only"] else ("fluid-openfoam", "solid-openfoam")
    if not p["fluid_only"]:
        shutil.copy2(os.path.join(src, "precice-config.xml"), case)
    for side in sides:
        for part in ("0", "constant", "system"):
            shutil.copytree(os.path.join(src, side, part), os.path.join(case, side, part))
    print("case", case, "from", src)
    fluid = os.path.join(case, "fluid-openfoam")
    solid = os.path.join(case, "solid-openfoam")
    text, cells = block_mesh(p)
    open(os.path.join(fluid, "system", "blockMeshDict"), "w").write(text)
    print(f"  fluid blockMeshDict written: {cells} cells")
    sub(case, os.path.join(fluid, "constant", "g"), r"value\s+\(0 -9\.81 0\);", "value           (0 0 0);")
    tp = os.path.join(fluid, "constant", "thermophysicalProperties")
    sub(case, tp, r"equationOfState perfectGas;", "equationOfState rhoConst;")
    sub(case, tp, r"(    thermodynamics\n)", "    equationOfState\n    {\n        rho             1;\n    }\n\\1")
    sub(case, os.path.join(fluid, "0", "U"), r"(    bottom\n    \{\n        type\s+)noSlip;", r"\1slip;")
    if p["inlet"] == "farfield":
        x_paper = -p["upstream"] - 0.5
        values = [farfield(x_paper, y) for y in inlet_centres(p)]
        listed = "\n".join(f"({U * u:.12g} {U * v:.12g} 0)" for u, v in values)
        sub(case, os.path.join(fluid, "0", "U"),
            r"(    inlet\n    \{\n        type\s+fixedValue;\n        value\s+)\$internalField;",
            r"\1nonuniform List<vector> " + str(len(values)) + "\n(\n" + listed + "\n)\n;")
        p["inlet_u_at_floor"] = values[0][0]
    for side in [os.path.join(case, s) for s in sides]:
        cd = os.path.join(side, "system", "controlDict")
        sub(case, cd, r"^deltaT\s+[0-9.e-]+;", f"deltaT          {p['window']:g};")
        sub(case, cd, r"^endTime\s+[0-9.e-]+;", f"endTime         {p['max_time']:g};")
        sub(case, cd, r"^writeInterval\s+[0-9.e-]+;", f"writeInterval   {p['max_time']:g};")
        sub(case, cd, r"^writePrecision\s+\d+;", "writePrecision  12;")
    sub(case, os.path.join(fluid, "system", "controlDict"),
        r"(    preCICE_Adapter\n    \{[^}]*\}\n)", r"\1" + FLUID_FUNCTIONS.replace("\\", "\\\\"))
    if p["fluid_only"]:
        to_fluid_only(fluid)
    else:
        if p["conform"] or p["solid_nx"] or p["solid_ny"] != 16:
            _up, mid = gradings(p)
            nx = p["solid_nx"] or (counts(p)["mid"] if p["conform"] else 32)
            grading = mid if (p["conform"] or p["solid_nx"]) else 1
            sub(case, os.path.join(solid, "system", "blockMeshDict"),
                r"\(32 16 1\) simpleGrading \(1 1 1\)",
                f"({nx} {p['solid_ny']} 1) simpleGrading ({grading:.12g} 1 1)")
        sub(case, os.path.join(solid, "system", "preciceDict"),
            r"k\s+\[ 1  1 -3 -1 0 0 0 \] [0-9.e-]+;", f"k   [ 1  1 -3 -1 0 0 0 ] {p['k_solid']:g};")
        cfg = os.path.join(case, "precice-config.xml")
        sub(case, cfg, r'<time-window-size value="[0-9.e-]+" />',
            f'<time-window-size value="{p["window"]:g}" />')
        sub(case, cfg, r'<max-time value="[0-9.e-]+" />', f'<max-time value="{p["max_time"]:g}" />')
    p["gradings"] = list(gradings(p))
    p["fluid_cells"] = cells
    p["windows"] = round(p["max_time"] / p["window"])
    p["from"] = TUTORIAL
    with open(os.path.join(case, "make_cht_case.json"), "w") as stream:
        json.dump(p, stream, indent=1, sort_keys=True)
        stream.write("\n")
    print("  windows:", p["windows"], "| fluid cells:", cells, "| make_cht_case.json written")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], parse(sys.argv[3:]))
