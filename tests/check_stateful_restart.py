"""An inventory burned through an iterated coupling, checked against the exact answer.

Stage 5's completion condition is three claims, and this checks all three with
numbers rather than with assertions about the plumbing:

  rejected iterations       an implicit step sweeps until the engines agree, and
  advance nothing           the inventory moves once per step, not once per sweep
  restart matches           stopping at t and continuing from a saved record
  uninterrupted execution   gives the same numbers as never stopping
  depletion participates    without duplicate advancement, which is checked by
                            the engine's own clock rather than by trusting it

The physics is a decaying inventory, chosen because it has a closed form:

    dN/dt = -lambda N        =>      N(t) = N0 exp(-lambda t)

The engine carries N and advances it exactly across each macro step. A second
engine reads the resulting power and returns a temperature, and the first
engine's *reported* power depends on that temperature - so the loop genuinely
has to iterate, several sweeps per step, while the inventory itself has an
exact answer that no amount of sweeping may disturb.

That separation is the point. It isolates the one thing stage 5 claims: the
sweeps are attempts, and only one of them happened.

    python tests/check_stateful_restart.py
"""

import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import g4engine                                           # noqa: E402
import g4system                                           # noqa: E402


REGION = "Core"
N0 = 1.0e24              # atoms
LAMBDA = 0.05            # per second
PER_DECAY = 2.0e-20      # watts per decay per second: about a kilowatt at N0
KELVIN_PER_WATT = 0.1    # how much the body warms for the heat it makes
T_END = 20.0
PORT_POWER = f"heat_source@{REGION}"
PORT_TEMPERATURE = f"temperature@{REGION}"


class Decay(g4engine.Adapter):
    """An inventory that decays exactly, and reports a temperature-sensitive power.

    Two halves on purpose. `N` advances by the closed form over whatever
    interval it is handed, and depends on nothing but time - so the exact
    answer is known and a sweep that burned twice is visible immediately. The
    *power* it reports depends on the temperature it is told, which is what
    gives the coupling something to converge and forces the sweeps to happen.
    """

    ID = "decay"

    def __init__(self, name, params=None):
        super().__init__(name, params)
        self.calls = 0

    def produces(self):
        return ["heat_source"]

    def needs(self):
        return ["temperature"]

    def carries_state(self):
        return True

    def repeatable(self):
        return False

    def evaluate(self, request, ctx=None):
        self.calls += 1
        was = request.state or {}
        n_before = float(was.get("N", N0))
        since = float(was.get("since", request.t0))
        seconds = float(was.get("seconds", 0.0)) + (request.t1 - request.t0)
        n_after = n_before * math.exp(-LAMBDA * (request.t1 - request.t0))

        temperature = (request.inputs.get("temperature") or {}).get(REGION, 300.0)
        # 2e-20 W per decay per second, so a fresh inventory gives about a
        # kilowatt, with warmer material emitting a little more of it - a
        # feedback strong enough to need several sweeps and weak enough to
        # converge.
        power = LAMBDA * n_after * PER_DECAY * (1.0 + 4.0e-4 * (temperature - 300.0))
        return g4engine.Response(
            {(quantity, region): power for quantity, region in request.wants},
            state={"N": n_after, "seconds": seconds, "since": since,
                   "at": since + seconds,
                   "regions": {REGION: {"atom_densities": {"Xe135": n_after}}}})


def model(dt=1.0, t_end=T_END, **solver):
    decay = Decay("decay")
    system = g4system.System("a decaying inventory against its own heat")
    system.add(g4engine.EngineBlock("decay", decay, "per_step", regions=[REGION],
                                    wants=[("heat_source", REGION)]))
    warm = g4engine.AnalyticAdapter(
        "warm", produces=["temperature"], needs=["heat_source"],
        formulas={"temperature": f"300 + {KELVIN_PER_WATT} * heat_source"})
    system.add(g4engine.EngineBlock("warm", warm, "per_step", regions=[REGION],
                                    wants=[("temperature", REGION)]))
    system.connect("decay", PORT_POWER, "warm", PORT_POWER)
    system.connect("warm", PORT_TEMPERATURE, "decay", PORT_TEMPERATURE)
    system.solver.update(dict(t_start=0.0, t_end=t_end, dt=dt,
                              coupling="picard", coupling_time="end",
                              coupling_tol=1e-12, coupling_iters=200))
    system.solver.update(solver)
    return system, decay


def inventory(system):
    return system.blocks["decay"].carried["N"]


def main():
    exact = N0 * math.exp(-LAMBDA * T_END)

    print("An inventory inside an implicit step")
    print("=" * 72)
    print(f"  N0 = {N0:.3e} atoms, lambda = {LAMBDA} /s, t = {T_END:g} s")
    print(f"  closed form N(t) = N0 exp(-lambda t) = {exact:.9e} atoms")
    print()

    print("  the sweeps are attempts, and only one of them happened")
    print("  " + "-" * 68)
    hardest = 0.0
    for dt in (4.0, 2.0, 1.0, 0.5):
        system, decay = model(dt=dt)
        system.run()
        steps = int(round(T_END / dt))
        got = inventory(system)
        error = abs(got - exact) / exact
        print(f"    dt = {dt:>4g} s : {steps:>2d} steps, {decay.calls:>3d} engine "
              f"calls ({decay.calls / steps:.1f} sweeps per step)")
        print(f"{'':17}N = {got:.9e}  ({error:.2e} relative to the closed form)")
        assert error < 1e-12, (dt, got, exact)
        assert decay.calls > steps, "the loop did not iterate, so this proves nothing"
        hardest = max(hardest, decay.calls / steps)
    print()
    print("    Every one of those swept several times per step and landed on the")
    print("    closed form to the last bit. An inventory advanced once per sweep")
    print("    would be exp(-lambda t) raised to the sweep count - not a small")
    print("    error, a different number entirely.")
    print()

    print("  what it would have been without the rewind")
    print("  " + "-" * 68)
    system, decay = model(dt=1.0)
    # A block that claims to carry nothing is never checkpointed, so the
    # thrown-away sweeps keep their advance.
    system.blocks["decay"].carries_state = lambda: False
    try:
        system.run()
        unrewound = inventory(system)
        print(f"    N = {unrewound:.9e}  "
              f"({unrewound / exact:.3e} times the right answer)")
    except g4system.ConvergenceError:
        unrewound = inventory(system)
        print(f"    the coupling never converged, and by the time it gave up the")
        print(f"    inventory had decayed to {unrewound:.9e}, which is")
        print(f"    {exact / max(unrewound, 1e-300):.3e} times too far.")
    assert unrewound < exact * 0.5, unrewound
    print()

    print("  a restart is the same run continued")
    print("  " + "-" * 68)
    whole, _ = model(dt=1.0)
    from_whole = whole.run()

    first, _ = model(dt=1.0, t_end=T_END / 2)
    record = first.run().restart
    on_disk = json.dumps(record)
    second, _ = model(dt=1.0)
    from_second = second.run(resume=json.loads(on_disk))

    a = from_whole.final("decay." + PORT_POWER)
    b = from_second.final("decay." + PORT_POWER)
    print(f"    uninterrupted 0 to {T_END:g} s : power {a!r}")
    print(f"    stopped at {T_END / 2:g} s, resumed : power {b!r}")
    print(f"    inventory  {inventory(whole):.9e}  vs  {inventory(second):.9e}")
    print(f"    the record is {len(on_disk)} bytes of JSON and carries "
          f"{len(record['carried'])} engine state(s)")
    assert a == b, (a, b)
    assert inventory(whole) == inventory(second)
    print("    identical to the last bit, through a file.")
    print()

    print("  the engine's own clock is checked, not trusted")
    print("  " + "-" * 68)
    system, decay = model(dt=1.0, t_end=4.0)
    plain = decay.evaluate

    def burns_twice(request, ctx=None):
        answer = plain(request, ctx)
        answer.state["seconds"] += (request.t1 - request.t0)
        answer.state["at"] = answer.state["since"] + answer.state["seconds"]
        return answer

    decay.evaluate = burns_twice
    try:
        system.run()
        raise AssertionError("an engine advancing twice per step went unnoticed")
    except g4system.SystemError as caught:
        print(f"    {caught}")
    print()

    print("  the composition is shared, not private")
    print("  " + "-" * 68)
    for line in whole.materials.summary():
        print(f"    {line}")
    left = whole.materials.composition(REGION)["atom_densities"]["Xe135"]
    print(f"    Xe135 read back from the registry: {left:.9e} atoms")
    assert left == inventory(whole)
    assert whole.materials.composition("Clad") is None, \
        "a body nobody burned must read as unknown, not as unchanged"
    print()

    print(f"PASS: an implicit step swept {hardest:.1f} times per step on average without")
    print("      moving the inventory, the closed form was met to the last bit at four")
    print("      step sizes, and a restart through a file was identical to never stopping.")


if __name__ == "__main__":
    main()
