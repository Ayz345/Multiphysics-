"""
A body described once and placed by a rule, solved as the bodies it places.

Roadmap stage 6b, milestone 3c. Two cases, each run the way the app runs a
study - opened or built, resolved, compiled, run:

  the tube bank   `examples/engines/tube_bank_study.json`: `tube_part.step`
                  written ONCE in the geometry, with a `repeat` rule - 3 x 3 at
                  30 mm, the tubes free-standing - and its nine instances,
                  `Tube#1` .. `Tube#9`, solved. Each tube's bore and skin are
                  held at the pair the study states under its name, with 200 W
                  in its wall, so each has its own closed form, T(r), which every
                  node of every tube is held to - within 2.5 % of its span at
                  the 1.2 mm the connection states. That is discretisation,
                  measured once at three sizes: 3.09 % at 2.4 mm, 1.54 % at
                  1.2 mm and 0.76 % at 0.8 mm (1,179, 6,257 and 18,073 nodes a
                  tube; probe m3c_bank_sizes.py). Each tube's energy balance -
                  scaled by the heat that flows through it (Gate's ruling on
                  meshfem's balance, M3c) - is rounding under both backends.
  the swap test   Gate's K1 and C4, twice. Swap two tubes' fields and the check
                  refuses them: it tells one tube's answer from another's. Swap
                  two tubes' held pairs in a copy of the study and run it: each
                  tube then meets the pair under its own name in the copy and not
                  the one the maker's rule gave its place - the number travels by
                  the name, never by where a tube stands.
  one mesh        Gate's C5 and C16: the nine are one mesh moved to nine places -
                  one node count, one worst element, one mesh_deficit - and the
                  record says so, once.
  in a plate      Gate's C1: three instances of the tube, each in a bore of
                  `holed_plate.step`, placed and fragmented with the plate where
                  they stand and meshed as one: the face each tube shares with
                  the plate is found by OpenCASCADE and carries both names - three
                  distinct faces. Run twice. With the tubes' ends and the plate's
                  top and bottom held on one field linear in height, the bores
                  are parallel to the gradient and carry no heat whatever the two
                  conductivities: the field is that line, and every node of all
                  four bodies is held to it. Not to rounding: linear tetrahedra
                  hold a linear field exactly only where every insulated facet is
                  parallel to its gradient, and a faceted cylinder's triangles
                  lean - so the tubes' walls leak a little, and the field misses
                  the line by 2.6e-4 of its span at 2 mm and 9.7e-5 at 1 mm
                  (measured once, the plate's own nodes 6.8e-5 and 1.3e-5). What
                  crosses each bore is under 1e-4 of what runs through its tube,
                  and each body's own account balances to under 1e-3 of it.
                  Exact in the continuum, to discretisation on the mesh.
                  With the three tubes' ends held apart and the plate held at
                  its two ends, heat crosses the bores: no closed form, so the
                  whole's balance - exact by construction - and the two backends
                  agreeing are what is checked. Each body's own account is
                  printed, not held: counted by its own elements alone, its one
                  mismatch is its gradient's across the bore, and the bore
                  ends at an edge where the tube leaves the plate - a corner
                  the joined solid folds inward at, where the field is
                  singular - so it closes far slower than the mesh size
                  (Tube#2's 0.436 of its flow at 2 mm, 0.310 at 1 mm; stage
                  6b, review 8, B3) - which is what that account is for: it
                  measures the mesh.
  both backends   CalculiX on the same meshes, by the study's `backend` setting.

Needs gmsh and scikit-fem; CalculiX for the second backend.

    python tests/check_tube_bank.py
"""
import math
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "examples" / "engines"))

import g4catalog                                          # noqa: E402
import g4compile                                          # noqa: E402
import g4engine                                           # noqa: E402
import g4gen                                              # noqa: E402
import g4molecule                                         # noqa: E402
import g4placement                                        # noqa: E402
import g4regions                                          # noqa: E402
import g4study                                            # noqa: E402
from g4system import mesh_port_name                       # noqa: E402

STUDY = ROOT / "examples/engines/tube_bank_study.json"
CONNECTION = "examples/engines/tube_bank_meshfem.json"
BORE, SKIN, LENGTH, CONDUCTIVITY, POWER = 0.005, 0.010, 0.040, 15.0, 200.0


def exact(radius, bore, skin):
    """A hollow cylinder, uniform generation, both surfaces held."""
    q = POWER / (math.pi * (SKIN ** 2 - BORE ** 2) * LENGTH)
    a = ((skin - bore + q * (SKIN ** 2 - BORE ** 2) / (4 * CONDUCTIVITY))
         / math.log(SKIN / BORE))
    b = bore + q * BORE ** 2 / (4 * CONDUCTIVITY) - a * math.log(BORE)
    return -q * radius ** 2 / (4 * CONDUCTIVITY) + a * math.log(radius) + b


def run(study, spec=None):
    spec = spec or study.spec()
    plan = g4compile.compile_study(study, spec)
    assert plan.wired(), "; ".join(plan.problems + plan.unavailable)
    started = time.time()
    result = plan.run()
    engine = next(block for block in plan.model.blocks.values()
                  if hasattr(block, "log_lines"))
    bodies = sorted(spec.regions)
    fields = {body: result.field_series(
        f"{engine.name}.{mesh_port_name('temperature', body)}")[-1][1]
        for body in bodies}
    return plan, result, engine, fields, time.time() - started


def axes(spec):
    """Each tube's axis, (x, y) in metres, where the rule placed it - geometry
    the check reads to know a node's radius, never a load."""
    written = {v["name"]: v for v in g4placement.described(spec.config)}
    return {v["name"]: g4placement.absolute_centre(v, written)[:2]
            for v in g4placement.volumes(spec.config)}


def worst_against(fields, pairs, where):
    """{tube: the largest distance of any node from its closed form, as a
    fraction of its own span}, each tube held to the pair under its name."""
    worst = {}
    for body, field in fields.items():
        bore, skin = pairs[body]
        cx, cy = where[body]
        worst[body] = max(
            abs(value - exact(math.hypot(x - cx, y - cy), bore, skin))
            for (x, y, _z), value in zip(field.mesh.points, field.values)
        ) / abs(bore - skin)
    return worst


def balances(result):
    """{body: the energy balance its run published}."""
    return {name.split("@", 1)[1]: series[-1]
            for name, series in result.data.items()
            if ".energy_balance@" in name}


def backends_agree(fields, build, backend="calculix"):
    """Every node of every body, CalculiX's against the app's backend, on a
    study `build()` makes again - (study, its system, or None for its own) -
    and the balances CalculiX's run published."""
    other, spec = build()
    other.engine_uses[0].params["backend"] = backend
    probe = g4engine.make_adapter("meshfem", "probe",
                                  dict(other.engine_uses[0].params))
    usable, why = probe.available()
    if not usable:
        return None, why, 0.0, {}
    _p, result, theirs_engine, theirs, wall = run(other, spec)
    assert any("CalculiX" in line for line in theirs_engine.log_lines)
    assert all(theirs[body].mesh.same(fields[body].mesh) for body in fields)
    return (max(abs(a - b) for body in fields
                for a, b in zip(fields[body].values, theirs[body].values)),
            "", wall, balances(result))


def tube_bank():
    import make_studies
    opened = g4study.Study.load(str(STUDY))
    spec = opened.spec()
    (written,) = g4placement.described(spec.config)
    assert written["repeat"] == {"kind": "grid", "counts": [3, 3, 1],
                                 "pitch": [0.03, 0.03, 0.0]}, written["repeat"]
    names = [f"Tube#{n}" for n in range(1, 10)]
    assert sorted(spec.regions) == sorted(names), sorted(spec.regions)
    stated = opened.engine_uses[0].params["boundary"]
    pairs = {body: (stated[body]["bore"], stated[body]["skin"]) for body in names}
    assert len(set(pairs.values())) == 9, "two tubes share a pair"
    # what the file states is what the maker's rule gave each place
    table = g4placement.instance_table(spec.config)
    rule = {body: make_studies.tube_bank_pair(*divmod(table[body][1] - 1, 3))
            for body in names}
    assert pairs == rule, (pairs, rule)
    print(f"the file: one tube written, repeated 3 x 3; nine held pairs under "
          f"the nine names, from {min(p[0] for p in pairs.values()):g}/"
          f"{max(p[1] for p in pairs.values()):g} K to "
          f"{max(p[0] for p in pairs.values()):g}/"
          f"{min(p[1] for p in pairs.values()):g} K")

    plan, result, engine, fields, wall = run(opened)
    where = axes(spec)
    worst = worst_against(fields, pairs, where)
    assert max(worst.values()) < 0.025, worst
    own_balance = balances(result)
    assert sorted(own_balance) == sorted(names), own_balance
    assert max(abs(v) for v in own_balance.values()) < 1e-9, own_balance
    print(f"PASS: {STUDY.name} opened, compiled and ran in {wall:.1f} s - nine "
          f"tubes, every node of each within "
          f"{100 * max(worst.values()):.2f} % of its own span of its closed form "
          f"T(r) at 1.2 mm; each tube's balance, over the heat through it, "
          f"within {max(abs(v) for v in own_balance.values()):.1e}")

    # -- one mesh, nine places --------------------------------------------------------
    counts = {len(field.mesh.points) for field in fields.values()}
    assert len(counts) == 1, counts
    deficits = [result.data[f"{engine.name}.mesh_deficit@{body}"][-1]
                for body in names]
    assert max(deficits) - min(deficits) < 1e-12, deficits
    said = [line for line in engine.log_lines if "meshed once" in line]
    assert said == [f"Tube: meshed once, and that mesh moved to each of the 9 "
                    f"places its rule gives - Tube#1, Tube#2 .. Tube#9 - by "
                    f"gmsh's own affine transform."], said
    print(f"PASS: one mesh moved to nine places - {counts.pop()} nodes each, "
          f"mesh_deficit {deficits[0]:+.6f} in every tube to "
          f"{max(deficits) - min(deficits):.1e}, and the record says it once: "
          f"{said[0][:60]}...")

    # -- the swap test, twice (K1, C4) --------------------------------------------------
    swapped = dict(fields)
    swapped["Tube#1"] = fields["Tube#1"].with_values(fields["Tube#9"].values)
    swapped["Tube#9"] = fields["Tube#9"].with_values(fields["Tube#1"].values)
    refused = worst_against(swapped, pairs, where)
    assert refused["Tube#1"] > 0.1 and refused["Tube#9"] > 0.1, refused
    print(f"PASS: with Tube#1's and Tube#9's answers swapped the check refuses "
          f"both - {100 * refused['Tube#1']:.0f} % and "
          f"{100 * refused['Tube#9']:.0f} % of their spans off")

    def exchanged():
        copy_of = g4study.Study.load(str(STUDY))
        held = copy_of.engine_uses[0].params["boundary"]
        held["Tube#1"], held["Tube#9"] = held["Tube#9"], held["Tube#1"]
        return copy_of

    copy_of = exchanged()
    _p, _r, _e, moved, wall = run(copy_of)
    theirs = {body: (copy_of.engine_uses[0].params["boundary"][body]["bore"],
                     copy_of.engine_uses[0].params["boundary"][body]["skin"])
              for body in names}
    own = worst_against(moved, theirs, where)
    rules = worst_against(moved, pairs, where)
    assert max(own.values()) < 0.025, own
    assert rules["Tube#1"] > 0.1 and rules["Tube#9"] > 0.1, rules
    assert all(rules[body] < 0.025 for body in names
               if body not in ("Tube#1", "Tube#9")), rules
    print(f"PASS: a copy with Tube#1's and Tube#9's pairs exchanged, run in "
          f"{wall:.1f} s - every tube meets the pair under its own name in the "
          f"copy (within {100 * max(own.values()):.2f} %), and those two no "
          f"longer meet what the rule gave their places "
          f"({100 * rules['Tube#1']:.0f} %, {100 * rules['Tube#9']:.0f} % off)")

    gap, why, wall, theirs_balance = backends_agree(
        fields, lambda: (g4study.Study.load(str(STUDY)), None))
    if gap is None:
        print(f"\n      CalculiX is not here, so the two backends were not "
              f"compared: {why}")
    else:
        assert gap < 1e-3, gap
        worst_balance = max(abs(v) for v in theirs_balance.values())
        assert worst_balance < 1e-5, theirs_balance
        print(f"PASS: CalculiX on the same nine meshes, in {wall:.1f} s: every "
              f"node of every tube to {gap:.1e} K of the app's backend, and "
              f"its reactions, node by node, balance each tube to "
              f"{worst_balance:.1e} of the heat through it")
    return wall


# -- Gate's C1: three instances in a plate -------------------------------------------

LINE = (300.0, 2000.0)          # T = a + b z, K and K/m


def line(z):
    return LINE[0] + LINE[1] * z


def plate_and_tubes(ends=None, plate_held="top and bottom"):
    """The plate part at its origin and the tube part repeated 3 x 1 at 25 mm,
    each instance in a bore: the tubes stand 15 mm below the plate and 15 mm
    above it. Their faces named on each part in its own frame; the faces they
    share found by OpenCASCADE where they stand. The plate is held on the
    line at its top and bottom, or at 300 K at its two ends - faces no tube
    touches."""
    import g4cad
    config = g4gen.default_config()
    plate, plate_faces = g4cad.describe(str(ROOT / "examples/engines/holed_plate.step"))
    plate["faces"] = {
        "top": [s for _t, s in plate_faces if s["type"] == "Plane"
                and abs(s["centre"][2] - 0.010) < 1e-12],
        "bottom": [s for _t, s in plate_faces if s["type"] == "Plane"
                   and abs(s["centre"][2]) < 1e-12],
        "west": [s for _t, s in plate_faces if s["type"] == "Plane"
                 and abs(s["centre"][0]) < 1e-12],
        "east": [s for _t, s in plate_faces if s["type"] == "Plane"
                 and abs(s["centre"][0] - 0.080) < 1e-12]}
    tube, tube_faces = g4cad.describe(str(ROOT / "examples/engines/tube_part.step"))
    tube["faces"] = {
        "lower_end": [s for _t, s in tube_faces if s["type"] == "Plane"
                      and abs(s["centre"][2] + 0.020) < 1e-12],
        "upper_end": [s for _t, s in tube_faces if s["type"] == "Plane"
                      and abs(s["centre"][2] - 0.020) < 1e-12]}
    assert all(len(found) == 1 for found in
               list(plate["faces"].values()) + list(tube["faces"].values()))
    config["volumes"] = [
        {"name": "Plate", "shape": "cad", "mother": "World", "unit": "m",
         "params": plate, "pos": {"x": 0.0, "y": 0.0, "z": 0.0},
         "pos_unit": "m", "material": "G4_Fe", "sensitive": True},
        {"name": "Tube", "shape": "cad", "mother": "World", "unit": "m",
         "params": tube, "pos": {"x": 0.015, "y": 0.015, "z": 0.005},
         "pos_unit": "m", "material": "G4_Fe", "sensitive": True,
         "repeat": {"kind": "grid", "counts": [3, 1, 1],
                    "pitch": [0.025, 0.0, 0.0]}}]
    placed = g4placement.volumes(config)
    config["interfaces"] = [
        {"name": g4cad.interface_name(*entry["between"]),
         "between": list(entry["between"]), "faces": entry["faces"],
         "conformal": True} for entry in g4cad.describe_placed(placed)]
    spec = g4regions.SystemSpec.from_config(config)
    steel = g4molecule.material("316 stainless steel").mixture()
    for region in spec.regions.values():
        region.mixture = steel
        region.temperature = 300.0
    ends = ends or {body: (line(-0.015), line(0.025))
                    for body in ("Tube#1", "Tube#2", "Tube#3")}
    boundary = {"Plate": ({"bottom": line(0.0), "top": line(0.010)}
                          if plate_held == "top and bottom"
                          else {"west": 300.0, "east": 300.0})}
    boundary.update({body: {"lower_end": low, "upper_end": high}
                     for body, (low, high) in ends.items()})
    study = g4study.Study("Three tubes, placed by a rule, in a bored plate")
    study.goals = [g4study.Goal(quantity="temperature", where=[body],
                                reduce="max") for body in sorted(spec.regions)]
    study.open = [g4study.Open(quantity="heat_source", where=body, answer=0.0)
                  for body in sorted(spec.regions)]
    study.engine_uses = [g4study.EngineUse(
        "meshfem", usage="per_step", produces=["temperature", "energy_balance"],
        params={"config": CONNECTION, "workdir": "tests/meshfem_runs",
                "mesh_size": 0.002, "boundary": boundary,
                "conductivity": {"Plate": 50.0, "Tube#1": 15.0,
                                 "Tube#2": 15.0, "Tube#3": 15.0}})]
    study.schedule.update(t_end=1, dt=1)
    return study, spec


def whole_balance(engine):
    """The balance of bodies solved as one, as the solve says it."""
    (said,) = [line for line in engine.log_lines if "by construction" in line]
    return float(said.split("a balance of ")[1].split(" ")[0])


def crossings(engine):
    """{tube: (W through its lower end, W across its bore)} as the solve says
    them, each tube by its own elements."""
    found = {}
    for said in engine.log_lines:
        if not said.startswith("Tube#") or "across Plate|" not in said:
            continue
        tube = said.split(":")[0]
        held = float(said.split("lower_end ")[1].split(" W")[0])
        across = float(said.split(f"across Plate|{tube} ")[1].split(" W")[0])
        found[tube] = (held, across)
    assert sorted(found) == ["Tube#1", "Tube#2", "Tube#3"], found
    return found


def in_a_plate():
    study, spec = plate_and_tubes()
    interfaces = spec.config["interfaces"]
    assert [i["name"] for i in interfaces] == ["Plate|Tube#1", "Plate|Tube#2",
                                              "Plate|Tube#3"], interfaces
    for interface in interfaces:
        (face,) = interface["faces"]
        assert face["type"] == "Cylinder", face
        assert abs(face["area"] - 2 * math.pi * 0.010 * 0.010) < 1e-12, face
    print(f"\nthe plate: OpenCASCADE finds where each placed tube meets it - "
          f"{', '.join(i['name'] for i in interfaces)}, each one Cylinder of "
          f"{interfaces[0]['faces'][0]['area'] * 1e6:.4f} mm2 against "
          f"2 pi r h = {2 * math.pi * 10 * 10:.4f}")

    plan, result, engine, fields, wall = run(study, spec)
    # the path: the fragment made each shared face one face, both bodies' own
    placed_faces = []
    for interface in interfaces:
        name = interface["name"]
        tube = name.split("|")[1]
        sides = {}
        for body in ("Plate", tube):
            mesh = fields[body].mesh
            assert name in mesh.faces, (body, sorted(mesh.faces))
            sides[body] = {tuple(round(c, 12) for c in mesh.points[i]):
                           fields[body].values[i] for i in mesh.faces[name]}
        assert set(sides["Plate"]) == set(sides[tube]), f"{name} is not one face"
        assert max(abs(sides["Plate"][p] - sides[tube][p])
                   for p in sides["Plate"]) == 0.0
        placed_faces.append(set(sides["Plate"]))
    assert not (placed_faces[0] & placed_faces[1] or placed_faces[1] & placed_faces[2]
                or placed_faces[0] & placed_faces[2]), "two bores are one face"
    worst = max(abs(value - line(z)) for field in fields.values()
                for (_x, _y, z), value in zip(field.mesh.points, field.values))
    span = line(0.025) - line(-0.015)
    assert worst < 1e-3 * span, worst
    through = crossings(engine)
    for tube, (held, across) in through.items():
        assert abs(across) < 1e-4 * abs(held), (tube, held, across)
    own = balances(result)
    assert sorted(own) == ["Plate", "Tube#1", "Tube#2", "Tube#3"], own
    assert max(abs(v) for v in own.values()) < 1e-3, own
    whole = whole_balance(engine)
    assert abs(whole) < 1e-12, whole
    print(f"PASS: placed, fragmented with the plate and meshed as one, in "
          f"{wall:.1f} s: each tube's shared face is one face on both bodies, "
          f"at {', '.join(str(len(f)) for f in placed_faces)} places, three "
          f"distinct faces. Held on one line in height the bores carry no heat, "
          f"and every node of all four bodies is on that line to {worst:.1e} K "
          f"of an {span:g} K span - plate at 50 W/m/K, tubes at 15 - the "
          f"faceting of the curved walls; each bore carries under "
          f"{max(abs(a / h) for h, a in through.values()):.0e} of what runs "
          f"through its tube, each body's own account balances to "
          f"{max(abs(v) for v in own.values()):.1e} of it, and the whole to "
          f"{abs(whole):.0e}")
    gap, why, cwall, theirs_balance = backends_agree(fields, plate_and_tubes)
    if gap is not None:
        assert gap < 1e-3, gap
        assert max(abs(v) for v in theirs_balance.values()) < 1e-3, theirs_balance
        print(f"PASS: CalculiX on the same conformal mesh, in {cwall:.1f} s: "
              f"every node of all four bodies to {gap:.1e} K of the app's "
              f"backend, each body's own account to "
              f"{max(abs(v) for v in theirs_balance.values()):.1e}")

    ends = {"Tube#1": (line(-0.015), line(0.025)),
            "Tube#2": (line(-0.015) + 40.0, line(0.025) + 40.0),
            "Tube#3": (line(-0.015) - 30.0, line(0.025) + 10.0)}
    study, spec = plate_and_tubes(ends, plate_held="ends")
    plan, result, engine, fields, wall = run(study, spec)
    whole = whole_balance(engine)
    assert abs(whole) < 1e-12, whole
    through = crossings(engine)
    across = {tube: value for tube, (_held, value) in through.items()}
    assert max(abs(value) for value in across.values()) > 0.1, across
    own = balances(result)
    print(f"PASS: with the three tubes' ends held apart and the plate at its "
          f"ends the bores carry heat - "
          + ", ".join(f"{tube} {value:+.3f} W" for tube, value in across.items())
          + f" across its bore, by its own elements - and the whole balances to "
          f"{abs(whole):.0e}, exact by construction. Each body's own account, "
          f"which measures the mesh at the corner where a tube leaves the "
          f"plate: " + ", ".join(f"{body} {value:+.3f}"
                                 for body, value in sorted(own.items())))
    gap, why, cwall, _theirs = backends_agree(
        fields, lambda: plate_and_tubes(ends, plate_held="ends"))
    if gap is None:
        print(f"\n      CalculiX is not here, so the two backends were not "
              f"compared: {why}")
    else:
        assert gap < 1e-3, gap
        print(f"PASS: CalculiX on the same conformal mesh, in {cwall:.1f} s: "
              f"every node of all four bodies to {gap:.1e} K of the app's backend")


def main():
    for module in ("gmsh", "skfem"):
        try:
            __import__(module)
        except ImportError:
            print(f"not runnable here: {module} is not installed in "
                  f"{sys.executable}")
            return 0
    tube_bank()
    in_a_plate()
    print("\nPASS: a body described once and placed by a rule - nine free-standing "
          "tubes, each held to its own closed form by the pair under its name, "
          "one mesh moved nine times; three in a plate's bores, fragmented with "
          "it and solved as one, under both backends")
    return 0


if __name__ == "__main__":
    sys.exit(main())
