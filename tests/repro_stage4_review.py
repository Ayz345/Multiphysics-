"""Independent stage 4 review probes, not regression tests.

Print current behavior; synthetic solver output is explicitly mocked.
Run: .venv-engines/Scripts/python.exe tests/repro_stage4_review.py
"""
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import g4compile
import g4engine
import g4native
import g4study
import g4studytypes
from g4meshfield import Mesh, MeshField
from g4system import Block, Port, System, mesh_port_name
from test_reductions import foam_case


class TwoBodies(Block):
    FEEDTHROUGH = "none"
    OUTPUTS = tuple(Port(mesh_port_name("temperature", body), "temperature",
                         "K", rank="mesh_field")
                    for body in ("Body-A", "Body_A"))

    def outputs(self, t, y, u):
        return {mesh_port_name("temperature", body): MeshField(
            Mesh(body, "body", [(0, 0, 0)], "vertex", measures=[1]),
            [value], "local")
            for body, value in (("Body-A", 300), ("Body_A", 900))}


def colliding_goals():
    model = System("two separately named bodies")
    producer = TwoBodies("solver")
    model.add(producer)
    goals = [g4study.Goal(quantity="temperature", where=[body], reduce="max")
             for body in ("Body-A", "Body_A")]
    plan = SimpleNamespace(model=model, coupled=None, engines={"e": producer},
                           study=SimpleNamespace(goals=goals), problems=[], reductions={})
    g4compile._wire_goal_reductions(plan)
    result = model.run(t_end=1, dt=1)
    print("F1 compiler problems:", plan.problems)
    print("F1 expected goal maxima: [300, 900]; actual:",
          [g4studytypes.goal_value(result, goal) for goal in goals])
    print("F1 reduction blocks:", list(plan.reductions.values()))


def moved_patch():
    with tempfile.TemporaryDirectory() as root:
        source, run = Path(root, "case"), Path(root, "run")
        for name in ("0", "constant", "system"):
            (source / name).mkdir(parents=True)
        run.mkdir()

        def fake_solver(argv, cwd, timeout):
            foam_case(cwd)
            final_mesh = cwd / "2" / "polyMesh"
            final_mesh.mkdir()
            initial = cwd / "constant" / "polyMesh" / "points"
            # At the final time the whole mesh has translated by +10 m in x.
            import re
            text = re.sub(g4native._FOAM_TRIPLE,
                          lambda m: "(%g %s %s)" %
                          (float(m[1]) + 10, m[2], m[3]), initial.read_text())
            (final_mesh / "points").write_text(text)
            return "synthetic OpenFOAM output"

        request = g4engine.Request([("pressure", "Body")],
            [g4engine.RegionSnapshot("Body", 1, 1, 1, 300)]).to_dict()
        options = {"case": str(source), "end_time": 2,
                   "commands": [["mockSolver"]], "origin": {"Body": [0, 0, 0]},
                   "outputs": {"pressure": {"Body": {
                       "field": "p", "patch": "outlet", "kind": "local"}}}}
        with patch.object(g4native, "run_command", fake_solver):
            out = g4native.solve_openfoam(request, options, run)
        response = g4engine.Response.from_dict(dict(out, protocol="g4exchange/1"))
        print("F2 response errors:", response.errors)
        print("F2 expected final outlet centre: (12, 0.5, 0.5); actual:",
              response.mesh_fields[("pressure", "Body")].mesh.points[0])


if __name__ == "__main__":
    colliding_goals()
    moved_patch()
