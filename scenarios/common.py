"""
Shared scaffolding for the scenario scripts.

Each scenario in this folder is one real system posed to the app: a geometry
filled with matter, a question, and the domains that answer it. They are not
tests - a test says pass or fail, and these print numbers a person has to look
at. What they check is weaker and more useful: that the model ran, that the
answer moved in the direction physics says it should, and that nothing came
back as a silent zero.

The helpers here exist so a scenario file reads as the system it describes
rather than as configuration.
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import g4gen
import g4molecule
import g4regions
import g4study
import g4studytypes


# ---------------------------------------------------------------------------
# Geometry
# ---------------------------------------------------------------------------

def box(name, half, mother="World", pos=(0.0, 0.0, 0.0), unit="cm",
        material="G4_WATER", sensitive=False, color="0.2 0.5 1 0.5"):
    """A box body. `half` is a half-length in `unit`, or a triple of them."""
    if not isinstance(half, (tuple, list)):
        half = (half, half, half)
    return {"name": name, "shape": "box",
            "params": {"half_x": float(half[0]), "half_y": float(half[1]),
                       "half_z": float(half[2])},
            "unit": unit, "material": material, "mother": mother,
            "pos": {"x": pos[0], "y": pos[1], "z": pos[2]}, "pos_unit": unit,
            "color": color, "sensitive": sensitive}


def shell(name, r_inner, r_outer, mother="World", pos=(0.0, 0.0, 0.0),
          unit="cm", material="G4_WATER", color="0.6 0.6 0.6 0.5"):
    """A spherical shell, which is how concentric bodies get a contact area."""
    return {"name": name, "shape": "sphere",
            "params": {"rmin": float(r_inner), "rmax": float(r_outer)},
            "unit": unit, "material": material, "mother": mother,
            "pos": {"x": pos[0], "y": pos[1], "z": pos[2]}, "pos_unit": unit,
            "color": color, "sensitive": False}


def tube(name, r_inner, r_outer, half_z, mother="World", pos=(0.0, 0.0, 0.0),
         unit="cm", material="G4_WATER", color="0.6 0.6 0.6 0.5"):
    return {"name": name, "shape": "tube",
            "params": {"rmin": float(r_inner), "rmax": float(r_outer),
                       "half_z": float(half_z)},
            "unit": unit, "material": material, "mother": mother,
            "pos": {"x": pos[0], "y": pos[1], "z": pos[2]}, "pos_unit": unit,
            "color": color, "sensitive": False}


def system(volumes, world_half=200.0):
    """A SystemSpec from a list of bodies, with a World big enough to hold them."""
    cfg = g4gen.default_config()
    cfg["world"] = dict(cfg.get("world", {}))
    cfg["world"].update({"half_x": world_half, "half_y": world_half,
                         "half_z": world_half, "unit": "cm"})
    cfg["volumes"] = list(volumes)
    return g4regions.SystemSpec.from_config(cfg)


def fill(spec, name, material=None, mixture=None, temperature=293.15,
         fixed=False, damage=False, defects=False, chemistry=True):
    """Put matter in a body and set what it takes part in."""
    region = spec.regions[name]
    if mixture is not None:
        region.mixture = mixture
    elif material is not None:
        region.mixture = g4molecule.material(material).mixture()
    region.temperature = float(temperature)
    region.fixed_temperature = bool(fixed)
    region.damage = bool(damage)
    region.defect_kinetics = bool(defects)
    region.chemistry = bool(chemistry)
    return region


def mixture(parts, basis="mole"):
    """A mixture from {molecule name: amount}."""
    mix = g4molecule.Mixture()
    mix.set_components([(name, float(amount)) for name, amount in parts.items()],
                       basis=basis)
    return mix


# ---------------------------------------------------------------------------
# Studies
# ---------------------------------------------------------------------------

def study(title, kind="transient", t_end=3600.0, dt=60.0, integrator="ros2"):
    s = g4study.Study(title)
    s.study_type = kind
    s.schedule.update({"t_end": float(t_end), "dt": float(dt),
                       "integrator": integrator})
    return s


def goal(s, ask, quantity, where, against="", id=None):
    entry = g4study.Goal(ask=ask, quantity=quantity, where=list(where),
                         against=against, id=id or "g%d" % (len(s.goals) + 1))
    s.goals.append(entry)
    return entry


def use(s, capability, method, where=(), why="", **params):
    entry = g4study.Domain(capability=capability, method=method,
                           where=list(where), params=params,
                           why=why or "asked for")
    s.domains.append(entry)
    return entry


def apply_load(s, load, value, where=()):
    entry = g4study.Applied(load=load, value=float(value), where=list(where))
    s.loads.append(entry)
    return entry


def vary(s, target, low=None, high=None, steps=None, kind="range", **kw):
    entry = g4study.Vary(target=target, kind=kind, low=low, high=high, **kw)
    if steps is not None:
        entry.steps = int(steps)
    s.vary.append(entry)
    return entry


# ---------------------------------------------------------------------------
# Running and reporting
# ---------------------------------------------------------------------------

class Check:
    """A scenario's own opinion of whether its answer is believable."""

    def __init__(self):
        self.lines = []
        self.bad = 0

    def that(self, claim, ok, detail=""):
        mark = "ok  " if ok else "BAD "
        if not ok:
            self.bad += 1
        self.lines.append("   %s %s%s" % (mark, claim,
                                          ("   (%s)" % detail) if detail else ""))
        return ok

    def value(self, label, v, unit="", low=None, high=None):
        """Report a number, and check it is inside the range physics allows.

        NaN is checked for by name rather than by comparison, because every
        comparison against NaN is False - so a NaN sails through a bounds check
        and gets reported as fine. That is the worst of the three ways a number
        can be missing.
        """
        ok = True
        why = ""
        if v is None:
            ok, why = False, "nothing produced it"
        elif v != v:
            ok, why = False, "not a number"
        else:
            if low is not None and v < low:
                ok, why = False, "below %g" % low
            if high is not None and v > high:
                ok, why = False, "above %g" % high
        shown = "none" if v is None else ("%.6g %s" % (v, unit)).strip()
        return self.that("%s = %s" % (label, shown), ok, why)

    def report(self):
        for line in self.lines:
            print(line)
        return self.bad


def run(s, spec, log=False):
    """Execute a study and hand back its StudyResult."""
    logger = (lambda text: print("      | " + text)) if log else None
    return g4studytypes.run_study(s, spec, log=logger)


def contract(s, spec):
    """What the compiler makes of this study, before running it."""
    import g4compile
    return g4compile.compile_study(s, spec)


def show(result, title=""):
    if title:
        print("   %s" % title)
    for line in result.describe():
        print("   " + line)


def series(result, quantity, region, run_index=0):
    """One recorded trace, or [] if nothing in the model produced it.

    Empty rather than zeros on purpose: a body that no domain solves for has no
    port at all, and the whole point of the distinction is that it should not
    be mistaken for a real answer of zero.
    """
    run = result.runs[run_index].result
    if run is None:
        return []
    name = g4studytypes.series_for(run, quantity, region)
    return list(run.series(name)) if name else []


def final(result, quantity, region, run_index=0):
    values = series(result, quantity, region, run_index)
    return values[-1] if values else None


def peak(result, quantity, region, run_index=0):
    values = series(result, quantity, region, run_index)
    return max(values) if values else None


def trough(result, quantity, region, run_index=0):
    values = series(result, quantity, region, run_index)
    return min(values) if values else None


def times(result, run_index=0):
    run = result.runs[run_index].result
    return list(run.t) if run is not None else []


def when(result, quantity, region, reaches, run_index=0, rising=True):
    """When a trace first passes a level, or None if it never does."""
    values = series(result, quantity, region, run_index)
    clock = times(result, run_index)
    for t, v in zip(clock, values):
        if (v >= reaches) if rising else (v <= reaches):
            return t
    return None


def banner(number, title, why):
    print()
    print("=" * 74)
    print("%2d. %s" % (number, title))
    print("    %s" % why)
    print("=" * 74)
