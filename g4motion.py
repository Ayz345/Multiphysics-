"""
g4motion.py - bodies that move while the model runs.

A control rod is the obvious case, and it is one the rest of this app could not
express: a volume has a position, and that position was a number decided once.
But the interesting thing about a rod is that it is somewhere different at the
end of the run than at the start, and *where* is usually the answer to the
question rather than an input to it.

So a body may carry motions. Each one names something about the body that
changes - a position axis, or a dimension - and gives a formula for it:

    Rod   pos.z  =  -40 + 40 * min(t / 3600, 1)        a programmed withdrawal
    Rod   pos.z  =  -40 + 8 * (T_Core - 560)           a rod that chases power
    Tank  half_z =  10 * (1 - 0.3 * t / 86400)         a level that drains

The first is a function of time. The second is a function of something the
model works out as it goes, which is the point: a rod driven by the temperature
it is controlling is a feedback loop through the geometry, and there is no way
to write that as a fixed number.

Formulas are the same restricted arithmetic the rest of the app uses - names,
numbers, operators and the maths library, parsed and rejected by g4blocks rather
than handed to eval(). A formula cannot reach anything but the signals it is
offered.

What this module does and does not do
-------------------------------------
It holds the description, checks it, and evaluates it against a set of signal
values. It does not run anything. Two consequences worth knowing before relying
on a moving model:

  * Moving a body changes the transport problem, so Geant4 has to be regenerated
    and rebuilt when the geometry moves - which is far more expensive than
    re-running it with a different beam energy.
  * Which bodies touch is worked out from the shapes, so a body that moves can
    change the contact map underneath the heat and diffusion couplings. Contacts
    are found once at the start unless something re-runs them.

Units are the body's own - a position in the volume's `pos_unit`, a dimension in
its `unit` - because that is what the user is looking at while they type. Time
is always seconds.
"""

import ast
import copy
import re

import g4blocks
import g4placement
from g4system import SystemError

MODULE_VERSION = 1

# What a motion is allowed to drive. Rotation is absent because nothing in the
# project generator supports it - a volume has a position and a shape, and no
# orientation - so offering it here would write a value nothing could use.
POSITION_AXES = ["pos.x", "pos.y", "pos.z"]

# The names the generator and the volume maths actually use. A tube is
# rmin/rmax/half_z, not rmin/rmax/hz - getting this wrong offers the user a
# target that silently writes a key nothing reads.
SHAPE_PARAMS = {
    "box": ["half_x", "half_y", "half_z"],
    "tube": ["rmin", "rmax", "half_z"],
    "sphere": ["rmin", "rmax"],
    "mesh": [],
}


def targets_for(volume):
    """Everything about this body a motion could drive, in menu order."""
    out = list(POSITION_AXES)
    shape = (volume or {}).get("shape", "box")
    params = (volume or {}).get("params", {})
    for name in SHAPE_PARAMS.get(shape, []):
        if name in params:
            out.append(f"params.{name}")
    return out


def target_unit(volume, target):
    """The unit a formula's result is read in, for this target."""
    if target.startswith("pos."):
        return (volume or {}).get("pos_unit", "cm")
    return (volume or {}).get("unit", "cm")


def current_value(volume, target):
    """What the body's value is now, so a dialog can start from it."""
    if target.startswith("pos."):
        return float((volume or {}).get("pos", {}).get(target[4:], 0.0))
    return float((volume or {}).get("params", {}).get(target[7:], 0.0))


# ---------------------------------------------------------------------------
# The signals a formula may refer to
#
# The model names its outputs with dots - "Core.T" - which is not something a
# formula can contain, so they are offered here under identifier-safe names.
# Listing them is the whole usability of this feature: a user should be able to
# see what they are allowed to write, rather than guess and be told no.
# ---------------------------------------------------------------------------

def _ident(name):
    """A body name as something a formula can mention."""
    cleaned = re.sub(r"\W+", "_", str(name)).strip("_")
    return cleaned or "body"


def available_signals(spec=None):
    """
    {name: what it is} for everything a motion formula may use.

    `t` is always there. The rest depend on what the model will actually
    compute, so a spec with no regions offers little and a spec with chemistry
    on offers a great deal.
    """
    out = {"t": "Time since the run started, in seconds"}
    if spec is None:
        return out
    try:
        regions = [r for r in spec.region_list() if r.mixture]
    except Exception:
        regions = []
    for region in regions:
        tag = _ident(region.name)
        out[f"T_{tag}"] = f"Temperature of {region.name}, in K"
        if getattr(region, "damage", False):
            out[f"dpa_{tag}"] = f"Displacements per atom in {region.name}"
    try:
        species = spec.species_list()
    except Exception:
        species = []
    for region in regions:
        tag = _ident(region.name)
        for name in species:
            out[f"n_{tag}_{_ident(name)}"] = \
                f"Moles of {name} in {region.name}"
    return out


def signal_values(spec, result=None, time=0.0):
    """
    The environment a formula is evaluated in.

    With no run behind it every signal but `t` reads zero, which is what the
    preview uses and what it says on screen - a formula that depends on a
    temperature cannot be previewed honestly before anything has computed one.
    """
    env = {name: 0.0 for name in available_signals(spec)}
    env["t"] = float(time)
    if result is not None:
        for region in spec.region_list():
            tag = _ident(region.name)
            for signal, series in (("T", f"regions.{region.name}.T"),):
                try:
                    env[f"{signal}_{tag}"] = result.at(series, time)
                except Exception:
                    pass
    return env


# ---------------------------------------------------------------------------
# One motion
# ---------------------------------------------------------------------------

class Motion:
    """One thing about one body that changes while the model runs."""

    def __init__(self, target="pos.z", expression="0", minimum=None,
                 maximum=None, rate_limit=None, note=""):
        self.target = target
        self.expression = expression
        self.minimum = minimum          # in the target's own unit
        self.maximum = maximum
        self.rate_limit = rate_limit    # unit per second; the drive speed
        self.note = note
        self._code = None

    # -- checking ------------------------------------------------------------
    def names(self):
        """
        Every signal this formula mentions.

        Read off the parse tree rather than by splitting text, so that `min`
        and `pi` are recognised as the maths library rather than reported as
        signals the model fails to provide.
        """
        try:
            tree = ast.parse(self.expression or "0", mode="eval")
        except SyntaxError:
            return []
        used = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
        return sorted(used - set(g4blocks.MATH_FUNCTIONS)
                      - set(g4blocks.MATH_CONSTANTS))

    def compile(self, allowed):
        """
        Compile the formula, or raise SystemError saying what is wrong with it.

        `allowed` is the set of signal names on offer. Anything else is a typo
        or a signal the model will not produce, and either way it is better
        found here than as a zero at run time.
        """
        self._code = g4blocks.compile_expr(self.expression, allowed,
                                           where=f"the formula for {self.target}")
        return self._code

    def problems(self, volume, allowed):
        """Readable complaints about this motion, empty if it is fine."""
        out = []
        if self.target not in targets_for(volume):
            out.append(f"{self.target} is not something {volume.get('name')} "
                       f"has - it is a {volume.get('shape')}.")
        try:
            self.compile(allowed)
        except SystemError as e:
            out.append(str(e))
        unknown = [n for n in self.names() if n not in allowed]
        if unknown:
            out.append(f"nothing in the model produces {', '.join(unknown)}")
        if (self.minimum is not None and self.maximum is not None
                and self.minimum > self.maximum):
            out.append("the lower limit is above the upper one")
        return out

    # -- evaluating ----------------------------------------------------------
    def value(self, env):
        """Where this motion puts its target, given the signals, clamped."""
        if self._code is None:
            self.compile(set(env))
        result = float(g4blocks.eval_expr(self._code, env))
        if self.minimum is not None:
            result = max(result, self.minimum)
        if self.maximum is not None:
            result = min(result, self.maximum)
        return result

    def apply(self, volume, env):
        """Write this motion's value into a volume dict, in place."""
        value = self.value(env)
        if self.target.startswith("pos."):
            volume.setdefault("pos", {})[self.target[4:]] = value
        else:
            volume.setdefault("params", {})[self.target[7:]] = value
        return value

    def describe(self, volume=None):
        unit = target_unit(volume, self.target) if volume else ""
        text = f"{self.target} = {self.expression}"
        if unit:
            text += f"  [{unit}]"
        bounds = []
        if self.minimum is not None:
            bounds.append(f"min {self.minimum:g}")
        if self.maximum is not None:
            bounds.append(f"max {self.maximum:g}")
        if self.rate_limit:
            bounds.append(f"no faster than {self.rate_limit:g} {unit}/s")
        if bounds:
            text += "   (" + ", ".join(bounds) + ")"
        return text

    def is_scheduled(self):
        """True when this is a plain function of time, with no feedback."""
        return set(self.names()) <= {"t"}

    # -- persistence ---------------------------------------------------------
    def to_dict(self):
        out = {"target": self.target, "expression": self.expression}
        for key in ("minimum", "maximum", "rate_limit"):
            value = getattr(self, key)
            if value is not None:
                out[key] = value
        if self.note:
            out["note"] = self.note
        return out

    @classmethod
    def from_dict(cls, data):
        return cls(target=data.get("target", "pos.z"),
                   expression=data.get("expression", "0"),
                   minimum=data.get("minimum"), maximum=data.get("maximum"),
                   rate_limit=data.get("rate_limit"), note=data.get("note", ""))

    def __repr__(self):
        return f"<Motion {self.target} = {self.expression!r}>"


# ---------------------------------------------------------------------------
# Applying them to a whole geometry
# ---------------------------------------------------------------------------

def moved_config(config, motions_by_body, env):
    """
    A copy of the configuration with every body where the formulas put it.

    A copy rather than the configuration itself, so that scrubbing a preview
    through time cannot quietly rewrite the geometry the Geant4 pages describe.
    """
    moved = copy.deepcopy(config)
    for volume in g4placement.described(moved):
        for motion in motions_by_body.get(volume.get("name"), []):
            try:
                motion.apply(volume, env)
            except (SystemError, ValueError, ZeroDivisionError):
                pass            # a broken formula leaves the body where it was
    return moved


def travel(motion, volume, spec, t_start, t_end, samples=25):
    """
    How far this motion goes over a stretch of time, as (low, high).

    Only meaningful for a motion that depends on time alone - anything with
    feedback in it depends on a run that has not happened, so there is nothing
    honest to report and None comes back instead.
    """
    if not motion.is_scheduled():
        return None
    try:
        motion.compile({"t"})
    except SystemError:
        return None
    values = []
    for index in range(samples + 1):
        moment = t_start + (t_end - t_start) * index / max(samples, 1)
        try:
            values.append(motion.value({"t": moment}))
        except (ValueError, ZeroDivisionError):
            return None
    return (min(values), max(values)) if values else None
