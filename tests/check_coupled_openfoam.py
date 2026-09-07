"""A real solver inside a converged feedback loop.

`tests/test_implicit_coupling.py` checks the iteration against closed-form
fixed points, but every engine in it is a formula. This runs the same
algorithm with OpenFOAM actually in the loop: a controller sets the moving
wall, icoFoam solves the shear flow, the flow it gets back changes the wall it
asks for, and neither can go first.

What makes it checkable is that Couette flow is linear. The steady mean
velocity is exactly U/2, so the bridge reports

    mass_flow = rho * A * U / 2 = 0.005 * u

for the connection's rho*A = 0.01. Closing a proportional controller around it,

    u = 1 + gain * (target - mass_flow)

gives one fixed point, and arithmetic says where it is:

    u = (1 + gain * target) / (1 + 0.005 * gain)

With gain 100 and target 0.008 kg/s that is u = 1.8 / 1.5 = 1.2 exactly, and
mass_flow = 0.006 kg/s. The offset from the target is real - a proportional
controller with finite gain does not reach its setpoint - and it is the fixed
point of the coupled system, not an error.

Nothing here is a validation of OpenFOAM or of a controller. What it
establishes is that the coupling iteration drives a genuine external solver
repeatedly over one macro step and lands where the arithmetic says it must.

Needs OpenFOAM through the runtime named in examples/engines/couette.json.
Each sweep is one icoFoam run, so this takes a minute or two.

    python tests/check_coupled_openfoam.py
"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import g4compile                                          # noqa: E402
import g4gen                                              # noqa: E402
import g4molecule                                         # noqa: E402
import g4regions                                          # noqa: E402
import g4study                                            # noqa: E402

GAIN = 100.0
TARGET = 0.008          # kg/s
SCALE = 0.005           # kg/s per unit wall velocity: rho * A / 2


def expected():
    velocity = (1 + GAIN * TARGET) / (1 + SCALE * GAIN)
    return velocity, SCALE * velocity


def build():
    config = g4gen.default_config()
    config["volumes"] = [{
        "name": "Body", "shape": "box", "mother": "World", "unit": "m",
        "params": {"half_x": 0.5, "half_y": 0.5, "half_z": 0.5},
        "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "m",
        "material": "G4_WATER", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions["Body"].mixture = g4molecule.material("Light water").mixture()
    spec.regions["Body"].temperature = 300.0

    study = g4study.Study("OpenFOAM inside a converged control loop")
    study.goals = [g4study.Goal(quantity="mass_flow", where=["Body"])]
    study.engine_uses = [
        g4study.EngineUse(
            "cfd", usage="per_step", produces=["mass_flow"],
            params={"config": "examples/engines/couette.json",
                    "workdir": "tests/openfoam_validation"},
            why="icoFoam on the moving-lid channel."),
        g4study.EngineUse(
            "cfd", usage="per_step", produces=["control_signal"],
            params={"needs": ["mass_flow"],
                    "formulas": {"control_signal":
                                 f"1 + {GAIN} * ({TARGET} - mass_flow)"}},
            why="A proportional controller on the wall velocity."),
    ]
    # The tolerance is well above icoFoam's own convergence, and far above the
    # 1e-12 the formula-only checks use: what is being converged here is the
    # exchange, not the solver.
    study.schedule.update(t_end=1, dt=1, coupling="picard",
                          coupling_tol=1e-6, coupling_iters=40)
    return study, spec


def main():
    study, spec = build()
    plan = g4compile.compile_study(study, spec)
    assert plan.wired(), plan.problems
    if plan.unavailable:
        raise SystemExit("OpenFOAM is not reachable here: "
                         + "; ".join(plan.unavailable))

    loop = plan.model._exchange_groups(
        [name for name, block in plan.model.blocks.items() if block.is_macro()])
    grouped = [g for g in loop if len(g) > 1]
    assert grouped, f"the two engines were not recognised as a loop: {loop}"
    print(f"PASS: the compiler sees one loop of {len(grouped[0])} engines: "
          f"{', '.join(grouped[0])}")

    result = plan.run()
    flow_block = next(b.name for b in plan.engines.values()
                      if "mass_flow@Body" in {p.name for p in b.output_specs()})
    signal_block = next(b.name for b in plan.engines.values()
                        if "control_signal" in {p.name for p in b.output_specs()})
    flow = result.final(flow_block + ".mass_flow@Body")
    velocity = result.final(signal_block + ".control_signal")
    want_velocity, want_flow = expected()

    sweeps, residual = result.coupling_effort()
    print(f"PASS: converged in {sweeps} sweeps, residual {residual:.3g}")
    print(f"      wall velocity {velocity:.9f} m/s, expected {want_velocity:.9f}")
    print(f"      mass flow     {flow:.9f} kg/s, expected {want_flow:.9f}")

    assert abs(velocity - want_velocity) < 1e-6, (velocity, want_velocity)
    assert abs(flow - want_flow) < 1e-8, (flow, want_flow)
    print(f"PASS: a real CFD solve inside the loop lands on the analytical "
          f"fixed point; velocity error {abs(velocity - want_velocity):.3g}, "
          f"flow error {abs(flow - want_flow):.3g}")

    for message in result.messages:
        if "Coupling" in message:
            print("      " + message)


if __name__ == "__main__":
    main()
