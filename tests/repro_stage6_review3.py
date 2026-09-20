"""
repro_stage6_review3.py - probes for the review of stage 6, milestone 3
(commits a863b97, 3cefd25, 8070fb1; reviewed at 8070fb1). Prints what the code
does; a refusal is an outcome; nothing asserts. No solver: the two-body solves
go through the bridge's own `solve_meshfem` in process, on the g4fem backend.

    python tests/repro_stage6_review3.py          every probe
    python tests/repro_stage6_review3.py K1 K5    only those

Findings are in problems_stage6_review3.md under the same letters.
"""

import copy
import json
import os
import shutil
import sys
import tempfile
import traceback
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for folder in (ROOT, HERE):
    if folder not in sys.path:
        sys.path.insert(0, folder)
os.chdir(ROOT)

import g4cad            # noqa: E402
import g4engine         # noqa: E402
import g4native         # noqa: E402
import g4volmesh        # noqa: E402

PARTS = os.path.join(ROOT, "examples", "engines")
WORK = tempfile.mkdtemp(prefix="repro_stage6_r3_")


def say(*words):
    print(*words, flush=True)


def outcome(label, call):
    try:
        value = call()
        say(f"    {label}: {value}")
        return value
    except Exception as error:
        say(f"    {label}: REFUSED {type(error).__name__}: {str(error)[:360]}")
        return None


def wall():
    """The shipped wall's geometry and its connection's options, resolved."""
    with open(os.path.join(PARTS, "wall_study.json"), encoding="utf-8") as f:
        model = json.load(f)["model"]
    g4cad.resolved(model, PARTS)
    with open(os.path.join(PARTS, "wall_meshfem.json"), encoding="utf-8") as f:
        options = json.load(f)
    return copy.deepcopy(model["geometry"]), options


def solve(geometry, options, heat=None, bodies=("Lower", "Upper")):
    """The bridge's own solve, in process; a line of what came back."""
    options = dict(options, backend="g4fem", mesh_size=0.002)
    adapter = g4engine.make_adapter("meshfem", "probe", options)
    wants = [(q, body) for body in bodies
             for q in ("temperature", "energy_balance")]
    request = g4engine.Request(wants, [], geometry=geometry).to_dict()
    request["inputs"] = {"heat_source": heat if heat is not None
                         else {"Lower": 0.0, "Upper": 20.0}}
    folder = tempfile.mkdtemp(prefix="solve_", dir=WORK)
    answer = g4native.solve_meshfem(request, adapter.options(), Path(folder))
    out = []
    for body in bodies:
        values = answer["mesh_fields"]["temperature"][body]["values"]
        out.append(f"{body} {min(values):.3f}..{max(values):.3f} K, balance "
                   f"{answer['values']['energy_balance'][body]:+.3g}")
    return "; ".join(out), answer


def rename_face(geometry, body, old, new):
    for volume in geometry["volumes"]:
        if volume["name"] == body:
            faces = volume["params"]["faces"]
            faces[new] = faces.pop(old)


# ---------------------------------------------------------------------------
def K1():
    say("\nK1  two bodies solved together, each with a face of its own that "
        "somebody called the same thing")
    geometry, options = wall()
    outcome("as shipped (Lower: under 300, Upper: top 350)",
            lambda: solve(geometry, options)[0])
    # `joined`'s own docstring: "two bodies may both have a `hot`".
    rename_face(geometry, "Lower", "under", "outside")
    rename_face(geometry, "Upper", "top", "outside")
    options["boundary"] = {"Lower": {"outside": 300.0},
                           "Upper": {"outside": 350.0}}
    outcome("both outer faces named 'outside', held at 300 and 350",
            lambda: solve(geometry, options)[0])
    bodies = outcome("mesh_together", lambda: g4volmesh.mesh_together(
        geometry["volumes"], geometry["interfaces"], 0.002))
    if bodies:
        union = g4volmesh.joined(bodies)
        say(f"    the union's faces: {sorted(union.face_nodes)}")
        for name, body in bodies.items():
            z = {round(body.nodes[n][2], 6) for n in body.face_nodes["outside"]}
            say(f"      {name}'s own 'outside' is at z = {sorted(z)}")
        z = {round(union.nodes[n][2], 6)
             for n in union.face_nodes.get("outside", ())}
        say(f"      the union's 'outside' is at z = {sorted(z)}")


# ---------------------------------------------------------------------------
def K2():
    say("\nK2  a colon in somebody's word: the union keys a face "
        "'<body>:<face>' and tells a shared face by having no colon")
    geometry, options = wall()
    geometry["interfaces"][0]["name"] = "steel:oxide"
    outcome("the interface named 'steel:oxide'",
            lambda: solve(geometry, options)[0])

    def notes():
        _line, answer = solve(geometry, options)
        return [line[:230] for line in answer.get("log", []) +
                list(answer.get("notes", []))
                if "across" in line or "sharing" in line]
    outcome("what the run says crossed it", notes)
    geometry, options = wall()
    for volume in geometry["volumes"]:
        if volume["name"] == "Upper":
            volume["name"] = "Lower:a"
    geometry["interfaces"][0]["between"] = ["Lower", "Lower:a"]
    rename_face(geometry, "Lower", "under", "a:b")
    rename_face(geometry, "Lower:a", "top", "b")
    options["conductivity"] = {"Lower": 15.0, "Lower:a": 3.0}
    options["where"] = ["Lower", "Lower:a"]
    options["boundary"] = {"Lower": {"a:b": 300.0}, "Lower:a": {"b": 350.0}}
    outcome("bodies 'Lower' and 'Lower:a', faces 'a:b' and 'b' (both 'Lower:a:b')",
            lambda: solve(geometry, options,
                          heat={"Lower": 0.0, "Lower:a": 20.0},
                          bodies=("Lower", "Lower:a"))[0])


# ---------------------------------------------------------------------------
def K3():
    say("\nK3  an interface that states it is not conformal")
    geometry, options = wall()
    same = outcome("conformal: true ", lambda: solve(geometry, options)[0])
    geometry["interfaces"][0]["conformal"] = False
    other = outcome("conformal: false", lambda: solve(geometry, options)[0])
    say(f"    the same answer: {same == other}")

    def said():
        _line, answer = solve(geometry, options)
        text = json.dumps(answer.get("provenance", {})) + " ".join(
            answer.get("log", []))
        return [word for word in ("conformal", "not conformal", "non-conformal")
                if word in text]
    outcome("words about it in the run's record", said)
    import subprocess
    found = subprocess.run(
        [sys.executable, "-c",
         "import re,glob;print(sorted({f for f in glob.glob('g4*.py') "
         "for l in open(f,encoding='utf-8') "
         "if re.search(r'''[\\[(.]\\s*['\\\"]conformal['\\\"]|get\\(['\\\"]conformal''', l)}))"],
        capture_output=True, text=True, cwd=ROOT).stdout.strip()
    say(f"    production files that read the key: {found}")


# ---------------------------------------------------------------------------
def K4():
    say("\nK4  one body of the pair solved without the other")
    geometry, options = wall()
    options["where"] = ["Upper"]
    options["boundary"] = {"Upper": {"top": 350.0}}
    outcome("with the wall's own conductivity, stated by body",
            lambda: solve(geometry, options, heat={"Upper": 20.0},
                          bodies=("Upper",))[0])
    options["conductivity"] = 3.0

    def alone():
        line, answer = solve(geometry, options, heat={"Upper": 20.0},
                             bodies=("Upper",))
        about = [note[:200] for note in answer.get("log", [])
                 if "Lower" in note or "share" in note or "insulat" in note]
        return f"{line}; said about the face it shares: {about}"
    outcome("Upper alone, top held at 350 K, 20 W inside", alone)
    options["boundary"] = {"Upper": {"Lower|Upper": 320.0, "top": 350.0}}
    adapter = g4engine.make_adapter("meshfem", "probe", dict(options))
    outcome("what compile's check (Adapter.refuses) says of holding the "
            "shared face", lambda: repr(adapter.refuses(["Upper"], geometry)))
    outcome("Upper alone, the shared face held at 320 K - what the two-body "
            "refusal advises",
            lambda: solve(geometry, options, heat={"Upper": 20.0},
                          bodies=("Upper",))[0])


# ---------------------------------------------------------------------------
def K5():
    say("\nK5  D3b: the profile a touching box is now given, against the box")
    import g4compile
    import g4domain
    import g4regions
    import g4study

    def box(name, half, pos):
        return {"name": name, "shape": "box", "unit": "cm", "mother": "World",
                "params": dict(zip(("half_x", "half_y", "half_z"), half)),
                "pos": dict(zip("xyz", pos)), "pos_unit": "cm",
                "material": "G4_Fe"}
    world = {"name": "World", "shape": "box", "unit": "cm",
             "params": {"half_x": 500, "half_y": 500, "half_z": 500},
             "material": "G4_AIR"}
    cases = (("study 11's cells, 2 x 2 x 1 cm stacked on z",
              (1.0, 1.0, 0.5), (0, 0, 1.0), "z"),
             ("a 100 x 100 x 1 cm plate touched edge-on, on x",
              (50.0, 50.0, 0.5), (100.0, 0, 0), "x"),
             ("a 1 x 1 x 100 cm bar touched end-on, on z",
              (0.5, 0.5, 50.0), (0, 0, 100.0), "z"))
    for label, half, shift, axis in cases:
        say(f"  {label}")
        config = {"world": world, "volumes": [box("Core", half, (0, 0, 0)),
                                              box("Next", half, shift)]}

        def plan_of():
            spec = g4regions.SystemSpec.from_config(config)
            study = g4study.Study()
            study.goals = [g4study.Goal("temperature", ["Core"])] \
                if hasattr(g4study, "Goal") else []
            return spec, study
        try:
            import test_method_contracts as contracts
            case = contracts.ThermalStack()
            pair = case.touching_boxes()
            for volume, mine in zip(pair.config["volumes"], config["volumes"]):
                volume["params"] = dict(mine["params"])
                volume["pos"] = dict(mine["pos"])
                volume["unit"] = volume["pos_unit"] = "cm"
            spec = g4regions.SystemSpec.from_config(pair.config)
            for region in spec.regions.values():
                region.mixture = copy.deepcopy(pair.regions["Core"].mixture)
            plan = case.plan(spec)
        except Exception as error:
            say(f"    could not build the plan: {type(error).__name__}: {error}")
            continue
        say(f"    ready: {plan.ready()}  problems: {plan.problems[:1]}")
        if not plan.ready():
            continue
        domain = next(d for d in plan.coupled.domains
                      if isinstance(d, g4domain.HeatStack1D))
        block = domain._blocks["Core"][0]
        k = "xyz".index(axis)
        extent = 2 * half[k] * 1e-2
        across = 1.0
        for j in range(3):
            if j != k:
                across *= 2 * half[j] * 1e-2
        length, area = block.p("length"), block.p("area")
        say(f"    the plan says: "
            f"{[n for n in plan.notes if 'profile runs along' in n][0][:150]}")
        say(f"    the box along {axis}: {extent:.4g} m long, {across:.4g} m2 "
            f"across; the profile: {length:.4g} m long, {area:.4g} m2 across")
        say(f"    through-resistance L/A, the box's over the profile's: "
            f"{(extent / across) / (length / area):.4g}")


PROBES = {"K1": K1, "K2": K2, "K3": K3, "K4": K4, "K5": K5}

if __name__ == "__main__":
    asked = [word for word in sys.argv[1:] if not word.startswith("--")]
    say(f"repro_stage6_review3: root {ROOT}")
    for key in asked or list(PROBES):
        try:
            PROBES[key]()
        except Exception:
            say(f"  {key}: THE PROBE ITSELF BROKE")
            traceback.print_exc()
    shutil.rmtree(WORK, ignore_errors=True)
