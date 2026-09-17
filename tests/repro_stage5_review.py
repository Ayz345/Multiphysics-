"""Independent stage 5 review probes; synthetic fields, no external solver.

Reports observed behavior, rather than asserting the current defects.
Run: .venv-engines/Scripts/python.exe tests/repro_stage5_review.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import g4fem
from g4meshfield import Mesh
from test_fem_backend import box


def thin_slab_flux():
    # Linear temperature is represented exactly even with one element layer.
    solid = g4fem.Solid(box(1, 1, 1, 1, 1, 1))
    operator = solid.operator(held=("x-", "x+"))
    held = {"x-": 600.0, "x+": 300.0}
    values = operator.solve(1.0, held=held)
    print("F1 expected face flows: {'x-': 300, 'x+': -300}; actual:",
          operator.face_flows(1.0, values[:operator.states], held=held))
    print("F1 states:", operator.states, "integral k|grad T|^2:",
          float(sum(operator.dissipation(1.0, values))))


def conflicting_held_faces():
    described = box(3, 3, 3, 1, 1, 1).to_dict()
    # Shear the box; keep its named faces. This is still a valid linear mesh.
    described["points"] = [[x + 0.2 * y, y, z]
                            for x, y, z in described["points"]]
    solid = g4fem.Solid(Mesh.from_dict(described))
    held = {"x-": 600.0, "y-": 300.0}
    answers = []
    for order in (("x-", "y-"), ("y-", "x-")):
        operator = solid.operator(held=order)
        values = operator.solve(1.0, held=held)
        answers.append(dict(zip(operator.places, values)))
    overlap = set(solid.mesh.faces["x-"]) & set(solid.mesh.faces["y-"])
    free = set(range(len(solid.mesh.points))) - (
        set(solid.mesh.faces["x-"]) | set(solid.mesh.faces["y-"]))
    first = min(overlap)
    print("F2 expected: refuse conflicting held values on shared nodes")
    print("F2 shared vertex temperature, forward/reverse face order:",
          float(answers[0][first]), float(answers[1][first]))
    print("F2 largest change at a free vertex:",
          float(max(abs(answers[0][i] - answers[1][i]) for i in free)))


if __name__ == "__main__":
    thin_slab_flux()
    conflicting_held_faces()
