"""
g4engine.py - external codes as participants in one model.

Geant4 is one of these. It is not the shape of the interface, and nothing in
this module knows what a photon is.

An engine is any code that can be handed a description of the system and asked
for numbers about it: a neutron transport code, a finite element solver, a CFD
run, a thermodynamic database, a spreadsheet, a shell script somebody wrote on
a Tuesday. What they have in common is the only thing this module models:

    you give it   the geometry, what each body is made of, and the current
                  value of the quantities it says it needs
    it gives back the quantities it says it produces, per body

Everything else - what language it is written in, whether it runs in this
process or as a subprocess on another machine, whether it takes microseconds or
an hour - is the adapter's problem, not the model's.

Usage modes
-----------
The same code answers different questions depending on when it is asked, so
*when* is a property of the use rather than of the engine:

    precompute   once, before the clock starts. Produces constants and tables
                 the model then reads for free. The cheapest way to use an
                 expensive code, and the one to reach for first.
    per_step     every macro step, with its inputs frozen. Fresh numbers at the
                 current state. The macro step is the coupling error.
    on_trigger   when a stated condition fires - the composition has drifted,
                 a temperature crossed a line. Refreshes a stale table without
                 paying for it every step.
    post         once, on the final state. Answers a question about where it
                 ended up rather than how it got there.

Data flow between engines
-------------------------
An adapter declares `produces` and `needs`, both as quantity names from the
catalog's vocabulary. That is all the compiler needs to wire them: whoever owns
a quantity is connected to whoever needs it, whether the two ends are two
engines, an engine and a domain, or two domains. There is no special case for
one code talking to another - a neutronics run feeding a thermal solver which
feeds a fuel performance code is three adapters and two edges, and none of them
knows about the others.

The exchange protocol
---------------------
`CommandAdapter` runs an arbitrary program and talks to it in JSON, which is
what lets a code participate without this app knowing anything about it:

    ->  {"protocol": "g4exchange/1", "usage": "per_step",
         "t0": 0.0, "t1": 60.0,
         "wants": [{"quantity": "dose_rate", "region": "Core"}],
         "regions": [{"name": "Core", "volume_m3": 1e-4, "mass_kg": 1.1,
                      "temperature": 900.0, "composition": {...}}],
         "geometry": {...},
         "inputs": {"temperature": {"Core": 900.0}, "k_eff": 1.02}}

`inputs` is keyed by quantity. A per-body quantity arrives as a dictionary of
bodies; a global one - k_eff, and anything else the catalog marks global -
arrives as a bare number.

    <-  {"protocol": "g4exchange/1",
         "values": {"dose_rate": {"Core": 1.5}},
         "log": ["ran 10000 histories"], "errors": []}

Write that and your code is a first-class part of the model.
"""

import copy
import json
import math
import os
import re
import subprocess
import tempfile

import g4blocks
import g4wire
from g4system import (Block, NeedsInput, Param, Port, SystemError,
                      Unavailable, lu_decompose, lu_solve, mesh_port_name,
                      profile_port_name)

MODULE_VERSION = 7

PROTOCOL = "g4exchange/1"

USAGE_MODES = ("precompute", "per_step", "on_trigger", "post")


# ===========================================================================
# What an adapter is asked, and what it answers
# ===========================================================================

def unstated_words(missing):
    """What a connection that lacks keys it must name is told - the one
    wording, at the wiring step and when the block is configured alike."""
    return (f"its connection names no {', '.join(missing)}, which it must: "
            f"the study's to state, in the connection file the engine use "
            f"names (\"config\") or on the use itself - no method brings them "
            f"with it")


class Request:
    """Everything an engine is told about the system before being asked."""

    def __init__(self, wants, regions, geometry=None, inputs=None,
                 t0=0.0, t1=0.0, usage="per_step", params=None, fields=None,
                 state=None, materials=None, mesh_fields=None, meshes=None,
                 mesh_records=None):
        self.wants = list(wants)        # [(quantity, region or None)]
        self.regions = list(regions)    # [RegionSnapshot]
        self.geometry = geometry or {}  # the volume list, moved to t0
        self.inputs = inputs or {}      # {quantity: {region: value}}
        # {quantity: {region: Field}} - the shape behind an input, when
        # whoever produced it had one. Always optional: the scalar in `inputs`
        # is the same answer reduced, so an engine that does not read fields
        # is not missing information, only resolution.
        self.fields = fields or {}
        # {quantity: {region: MeshField}} - values on a mesh, already carried
        # onto the mesh this engine solves on - and {region: Mesh}, that mesh.
        # Empty unless something sent this engine a mesh field, so every other
        # request is the request it always was.
        self.mesh_fields = mesh_fields or {}
        self.meshes = meshes or {}
        # {region: {what: which}} - what whoever made such a mesh recorded of
        # it against its geometry, where the geometry could be measured. Beside
        # the mesh and not in it: a mesh's identity is its points and cells.
        self.mesh_records = mesh_records or {}
        # What this engine left behind at the end of its last call, when it is
        # one of the few that is allowed to leave anything. Empty otherwise,
        # and empty on the first call of every run.
        self.state = dict(state or {})
        # What the *model* currently agrees each body is made of, which is a
        # different thing: `state` is this engine's own, and this is everyone
        # else's. {region: {"atom_densities": {...}, "as_of": t, "by": block}}.
        # Empty until something publishes a composition, so an engine that
        # never asks is unaffected and one that does can tell "nobody has said"
        # from "unchanged".
        self.materials = dict(materials or {})
        self.t0 = float(t0)
        self.t1 = float(t1)
        self.usage = usage
        self.params = dict(params or {})

    def remember_verdicts(self, keys):
        """
        Keep the verdict of each mesh this request sends that is checked
        already, under the key `g4wire.dehydrate` made of it (stage 7b, M1b) -
        so the same content handed back is not checked again in this process.
        No mesh is checked in order to be kept.
        """
        from g4meshfield import remember_verdict
        for region, mesh in self.meshes.items():
            remember_verdict(keys.get(("meshes", region)), mesh)
        for quantity, per_region in self.mesh_fields.items():
            for region, field in per_region.items():
                remember_verdict(keys.get(("mesh_fields", quantity, region)),
                                 getattr(field, "mesh", None))

    def quantities(self):
        return sorted({q for q, _r in self.wants})

    def region_names(self):
        return [r.name for r in self.regions]

    def to_dict(self):
        return {
            "protocol": PROTOCOL,
            "usage": self.usage,
            "t0": self.t0, "t1": self.t1,
            "wants": [{"quantity": q, "region": r} for q, r in self.wants],
            "regions": [r.to_dict() for r in self.regions],
            "geometry": self.geometry,
            "inputs": self.inputs,
            "fields": {quantity: {region: field.to_dict()
                                  for region, field in per_region.items()}
                       for quantity, per_region in self.fields.items()},
            "state": self.state,
            "params": self.params,
            # Only when something has published one, so an ordinary request is
            # byte for byte the request it always was.
            **({"materials": self.materials} if self.materials else {}),
            **({"mesh_fields": {quantity: {region: field.to_dict()
                                           for region, field in per_region.items()}
                                for quantity, per_region in self.mesh_fields.items()}}
               if self.mesh_fields else {}),
            **({"meshes": {region: mesh.to_dict()
                           for region, mesh in self.meshes.items()}}
               if self.meshes else {}),
            **({"mesh_records": self.mesh_records} if self.mesh_records else {}),
        }


class RegionSnapshot:
    """One body, as an engine needs to see it.

    Deliberately not a Region: an adapter should not have to import the app's
    object model to answer a question, and a subprocess cannot anyway."""

    def __init__(self, name, volume_m3=0.0, mass_kg=0.0, density=0.0,
                 temperature=293.15, composition=None, elements=None,
                 material=None, phase="solid", nuclides=None,
                 nuclides_as_of=None, nuclides_from=None):
        self.name = name
        self.volume_m3 = volume_m3
        self.mass_kg = mass_kg
        self.density = density
        self.temperature = temperature
        self.composition = dict(composition or {})   # molecule -> mole fraction
        self.elements = dict(elements or {})         # symbol -> mass fraction
        self.material = material                     # a g4gen material entry
        self.phase = phase
        # What this body is made of *now*, when an engine has burned it and
        # published the result: nuclide -> absolute atom density, in whatever
        # unit the engine that produced it reports (atoms/barn-cm for OpenMC).
        #
        # Absolute rather than fractional, and beside `composition` rather than
        # instead of it, for the same reason the depletion carries it that way:
        # transmutation moves atoms between nuclides and changes how many there
        # are, so a fraction plus a density cannot say what happened without
        # also being told the new density. And `composition` still describes
        # the molecules the study was written with, which is what builds the
        # geometry's material entry - it is the *nuclear* composition that has
        # moved on, and saying so separately keeps the two from being confused.
        self.nuclides = dict(nuclides or {})
        self.nuclides_as_of = nuclides_as_of      # the time that describes
        self.nuclides_from = nuclides_from        # the block that published it

    def to_dict(self):
        out = {"name": self.name, "volume_m3": self.volume_m3,
               "mass_kg": self.mass_kg, "density": self.density,
               "temperature": self.temperature,
               "composition": self.composition, "elements": self.elements,
               "material": self.material, "phase": self.phase}
        # Left out when nobody has burned this body, so a snapshot for an
        # ordinary study travels as exactly the JSON it always did.
        if self.nuclides:
            out["nuclides"] = self.nuclides
            out["nuclides_as_of"] = self.nuclides_as_of
            out["nuclides_from"] = self.nuclides_from
        return out

    @classmethod
    def from_region(cls, region, temperature=None):
        """Read one off a g4regions.Region, tolerating an empty one."""
        composition, elements, material, phase = {}, {}, None, "solid"
        density = 0.0
        if region.mixture:
            try:
                composition = {m.name: x for m, x in region.mixture.components}
                elements = region.mixture.element_mass_fractions()
                material = region.mixture.material_config(region.name)
                phase = region.mixture.dominant_phase()
                density = region.mixture.effective_density()
            except Exception:
                pass
        try:
            volume_m3, mass_kg = region.volume_m3(), region.mass_kg()
        except Exception:
            volume_m3, mass_kg = 0.0, 0.0
        return cls(region.name, volume_m3, mass_kg, density,
                   temperature if temperature is not None else region.temperature,
                   composition, elements, material, phase)


class Field:
    """
    One quantity's distribution through one body, as cells along a line.

    This is deliberately not a mesh. It is a single direction through a body,
    in the body's own normalised coordinate from 0 to 1, divided into cells
    that need not be equal. That is enough for the things a lumped body cannot
    say - a hot face, an axial power shape, a burnup gradient down a pin - and
    it is honestly less than conjugate heat transfer between two CAD meshes,
    which this is not and does not pretend to be.

    `kind` is the part that cannot be guessed, because the app's own quantities
    disagree about it: `heat_source` is a total in watts while `temperature` is
    a temperature. So a field says which it is, and there is no default:

        "total"   each value is the amount in that cell. The body's scalar is
                  their sum, and a remap moves amounts between cells without
                  creating or destroying any.
        "local"   each value is the value there. The body's scalar is the
                  length-weighted mean, and a remap preserves that mean.

    Getting this wrong is exactly the kind of error that produces a plausible
    number, so a field that does not say is refused rather than assumed.
    """

    KINDS = ("total", "local")

    def __init__(self, edges, values, kind, measures=None, axis=None,
                 body=None):
        self.edges = [float(e) for e in edges]
        self.values = [float(v) for v in values]
        self.kind = str(kind)
        # How much body each cell is, physically - m3 for a volume field.
        # Without it the cells are weighted by their share of the coordinate,
        # which is the same thing only where they are the same size. A pellet
        # divided into equal radial steps has an outer cell holding hundreds
        # of times the material of its centre, and a length-weighted average
        # of that is not its average temperature.
        self.measures = None if measures is None else [float(m) for m in measures]
        # Which direction through the body the cells run, and whose body it
        # is. Two engines handed the same list of numbers could otherwise read
        # it as two different directions and neither would be wrong.
        self.axis = axis
        self.body = body

    def problems(self, label=""):
        """Everything wrong with this field, named. Empty means usable."""
        where = f"{label}: " if label else ""
        if self.kind not in self.KINDS:
            return [f"{where}a field must say whether it is 'total' or "
                    f"'local', not {self.kind!r}"]
        if len(self.edges) < 2:
            return [f"{where}a field needs at least two cell edges"]
        if len(self.values) != len(self.edges) - 1:
            return [f"{where}{len(self.values)} values do not fit "
                    f"{len(self.edges)} edges"]
        numbers = self.edges + self.values
        if any(isinstance(x, bool) or not math.isfinite(x) for x in numbers):
            return [f"{where}a field's edges and values must all be finite"]
        if any(b <= a for a, b in zip(self.edges, self.edges[1:])):
            return [f"{where}cell edges must increase: {self.edges}"]
        if self.measures is not None:
            if len(self.measures) != len(self.values):
                return [f"{where}{len(self.measures)} cell measures for "
                        f"{len(self.values)} values"]
            if any(not math.isfinite(m) or m <= 0 for m in self.measures):
                return [f"{where}every cell must have a finite positive "
                        f"measure; a cell holding nothing cannot be averaged "
                        f"over or remapped through"]
        if abs(self.edges[0]) > 1e-12 or abs(self.edges[-1] - 1.0) > 1e-12:
            return [f"{where}cell edges run across the body from 0 to 1, "
                    f"not from {self.edges[0]:g} to {self.edges[-1]:g}"]
        return []

    def widths(self):
        return [b - a for a, b in zip(self.edges, self.edges[1:])]

    def weights(self):
        """What each cell counts for: its measure, or its width without one."""
        return self.widths() if self.measures is None else list(self.measures)

    def compatible(self, other, label=""):
        """Whether two fields describe the same direction through one body."""
        where = f"{label}: " if label else ""
        if self.kind != other.kind:
            return [f"{where}one is a {self.kind} and the other a {other.kind}"]
        for name, mine, theirs in (("axis", self.axis, other.axis),
                                   ("body", self.body, other.body)):
            if mine is not None and theirs is not None and mine != theirs:
                return [f"{where}one runs along {name} {mine!r} and the other "
                        f"{theirs!r}. The same list of numbers read in two "
                        f"directions is two different answers."]
        return []

    def reduce(self):
        """The single number this field stands behind.

        A body's scalar port keeps carrying this whether or not anything reads
        the shape, so an engine that knows nothing about fields is handed the
        same answer it always was.

        A total is a total whatever the cells are. A local value is averaged
        over how much body each cell is - its measure where one is known, and
        its share of the coordinate otherwise, which are the same thing only
        when the cells are equal.
        """
        if self.kind == "total":
            return math.fsum(self.values)
        weights = self.weights()
        total = math.fsum(weights)
        if total <= 0:
            raise SystemError("a field whose cells have no extent cannot be "
                              "averaged")
        return math.fsum(v * w for v, w in zip(self.values, weights)) / total

    def reduced(self, how):
        """
        One number from this field, by a rule somebody named on a wire.

        `reduce` is the rule this field's kind implies. This is the rule a
        consumer asked for, so it has to make sense for what the cells hold:
        a sum of temperatures is not a temperature, and the mean or the peak of
        amounts per cell depends on how finely the body happened to be cut.
        Those are refused rather than computed.
        """
        if how == "sum":
            if self.kind != "total":
                raise SystemError(
                    "the sum of a distribution of values at places is not a "
                    "quantity of anything; reduce it by 'mean', 'max' or 'min'")
            return math.fsum(self.values)
        if how not in ("mean", "max", "min"):
            raise SystemError(f"unknown reduction {how!r}")
        if self.kind != "local":
            raise SystemError(
                f"the {how} of a distribution of amounts depends on how many "
                f"cells the body was cut into, so it is not a property of the "
                f"body; reduce it by 'sum'")
        if how == "mean":
            return self.reduce()
        return max(self.values) if how == "max" else min(self.values)

    def remap(self, edges):
        """This field on someone else's cells.

        Overlap-weighted, so the reduction above is preserved exactly: a total
        stays the same total, a mean stays the same mean. Two engines that
        divide a body differently can then exchange a shape without either of
        them quietly gaining or losing what it describes.
        """
        target = Field(edges, [0.0] * (len(edges) - 1), self.kind,
                       axis=self.axis, body=self.body)
        problems = target.problems("target cells")
        if problems:
            raise SystemError("; ".join(problems))
        # How much body sits in each unit of the coordinate, cell by cell.
        # Without measures that is flat, and everything below reduces to the
        # plain length-weighted arithmetic it used to be.
        spans = list(zip(self.edges, self.edges[1:]))
        density = [m / (b - a) for m, (a, b) in zip(self.weights(), spans)]
        out, carried = [], []
        for low, high in zip(target.edges, target.edges[1:]):
            amount, measure = 0.0, 0.0
            for value, rho, (a, b) in zip(self.values, density, spans):
                overlap = min(high, b) - max(low, a)
                if overlap <= 0:
                    continue
                share = rho * overlap
                measure += share
                # A total is split by the fraction of its own cell that lands
                # here; a local value is averaged over what lands here. Both
                # weigh by measure rather than by length, so a remap across
                # cells of different size neither invents nor loses any.
                amount += (value * share / (rho * (b - a)) if self.kind == "total"
                           else value * share)
            out.append(amount if self.kind == "total" else
                       (amount / measure if measure > 0 else 0.0))
            carried.append(measure)
        target.values = out
        if self.measures is not None:
            target.measures = carried
        return target

    def scaled(self, factor):
        return Field(self.edges, [v * factor for v in self.values], self.kind,
                     measures=self.measures, axis=self.axis, body=self.body)

    def at(self, position):
        """The value in the cell containing `position`. Piecewise constant."""
        for value, (a, b) in zip(self.values, zip(self.edges, self.edges[1:])):
            if a <= position <= b:
                return value
        return self.values[-1] if position > self.edges[-1] else self.values[0]

    def to_dict(self):
        out = {"edges": list(self.edges), "values": list(self.values),
               "kind": self.kind}
        # Left out when absent, so a field with nothing to say about its cells
        # or its direction travels as the same JSON it always did.
        if self.measures is not None:
            out["measures"] = list(self.measures)
        if self.axis is not None:
            out["axis"] = self.axis
        if self.body is not None:
            out["body"] = self.body
        return out

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict):
            raise ValueError("a field must be a JSON object")
        return cls(data.get("edges") or [], data.get("values") or [],
                   data.get("kind", ""), measures=data.get("measures"),
                   axis=data.get("axis"), body=data.get("body"))

    @classmethod
    def uniform(cls, values, kind, measures=None, axis=None, body=None):
        """Equal cells, which is what a mesh tally usually hands back."""
        count = len(values)
        edges = [i / count for i in range(count + 1)]
        return cls(edges, values, kind, measures=measures, axis=axis, body=body)

    def __repr__(self):
        where = f" along {self.axis}" if self.axis else ""
        sized = " with measures" if self.measures is not None else ""
        return (f"<Field {self.kind} {len(self.values)} cells{where}{sized} "
                f"reducing to {self.reduce():g}>")


def _kind_matches_quantity(quantity, field, label):
    """Refuse a distribution whose `kind` contradicts what the quantity is.

    An *amount* distributed over cells is watts per cell and its scalar is
    their sum. A *value* distributed over cells is the value there and its
    scalar is their average. Declaring one and shaping the other is wrong by
    however many cells the body happens to have, and it is wrong in a way that
    survives every check made of the physics: the profile has the right shape,
    the units in the catalog still read W, and the number is simply too big.

    Found by a manufactured solution, where the exact answer was known: a
    `heat_source` shaped as a local value published a mean in W/m3 onto a port
    that means watts, and a body that should have reached 460 K reached 10578.

    Anything the catalog has not decided about is left alone - the check
    exists to catch a stated contradiction, not to invent a rule for
    quantities nobody has classified.
    """
    try:
        import g4catalog
        entry = g4catalog.QUANTITIES.get(str(quantity).split(".", 1)[0])
    except Exception:
        return []
    extensive = getattr(entry, "extensive", None) if entry else None
    if extensive is None or field.kind not in ("total", "local"):
        return []
    if extensive and field.kind != "total":
        return [f"{label} is an amount in {entry.unit or 'its own units'}, so "
                f"a distribution of it is how much is in each cell and its "
                f"kind is 'total'. Shaped as 'local' its scalar is the mean of "
                f"the cells rather than their sum, which is the same answer "
                f"divided by however many cells this body has."]
    if not extensive and field.kind != "local":
        units = entry.unit or "its own units"
        return [f"{label} is a value at a place, in {units}, so a "
                f"distribution of it is the value in each cell and its kind "
                f"is 'local'. Shaped as 'total' its scalar is the sum of the "
                f"cells, which is that value multiplied by however many cells "
                f"this body has."]
    return []


WINDOW_NUMBERS = ("t", "heat_out_of_solid", "heat_into_fluid", "balance")


def _windows_from(rows):
    """
    A coupled solve's windows as the wire carries them, checked: each a window
    number and time, its iterations, whether it converged, the convergence
    measure at each iteration, and - where the solve read the interface - the
    heat each side computed and the interface's places. Anything else is
    refused by name, not carried (stage 7b, M2).
    """
    if not isinstance(rows, list):
        raise ValueError("windows must be a list, one entry per coupling window")
    out = []
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"windows[{index}] is not an object")
        unknown = set(row) - {"window", "iterations", "converged", "residuals",
                              "interface"} - set(WINDOW_NUMBERS)
        if unknown:
            raise ValueError(f"windows[{index}] holds {', '.join(sorted(unknown))}, "
                             f"which nothing reads")
        # Read as written, never converted: a count that is no whole number, a
        # "converged" that is no true/false, a number written as text, is not
        # the run's (M2's review 1, Z2).
        for name in ("window", "iterations"):
            if type(row.get(name)) is not int:
                raise ValueError(f"windows[{index}].{name} is {row.get(name)!r}, not a "
                                 f"whole number")
        if type(row.get("converged")) is not bool:
            raise ValueError(f"windows[{index}].converged is {row.get('converged')!r}, "
                             f"not true or false")
        entry = {"window": row["window"], "iterations": row["iterations"],
                 "converged": row["converged"]}
        if entry["window"] < 1 or entry["iterations"] < 1:
            raise ValueError(f"windows[{index}]: a window counts from 1 and takes "
                             f"at least one iteration")
        for name in WINDOW_NUMBERS:
            if name in row:
                entry[name] = _window_number(row[name], f"windows[{index}].{name}")
        if "t" not in entry:
            raise ValueError(f"windows[{index}] has no time")
        # Absent, none were written; written, they are a list of lists - a
        # false, {}, 0 or "" is not read as none (M2's review 2, AB2).
        residuals = row.get("residuals", [])
        if not isinstance(residuals, list) or not all(isinstance(it, list) for it in residuals):
            raise ValueError(f"windows[{index}].residuals is not a list of lists")
        entry["residuals"] = [[_window_number(v, f"windows[{index}].residuals")
                               for v in it] for it in residuals]
        if "interface" in row:
            sides = row["interface"]
            if not isinstance(sides, dict) or not all(
                    isinstance(data, dict) and all(isinstance(v, list) for v in data.values())
                    for data in sides.values()):
                raise ValueError(f"windows[{index}].interface is not sides of named lists")
            entry["interface"] = {
                str(side): {str(name): [_window_number(v, f"windows[{index}].interface")
                                        for v in values]
                            for name, values in data.items()}
                for side, data in sides.items()}
        out.append(entry)
    return out


def _window_number(value, where):
    """A number as written - an int or a float, finite; text, true/false or
    none is refused by name, and so is an integer too large for a float (M2's
    review 2, AB1: it raised a bare OverflowError)."""
    if type(value) not in (int, float):
        raise ValueError(f"{where} holds {value!r}, which is not a number")
    try:
        number = float(value)
    except OverflowError:
        raise ValueError(f"{where} holds an integer of {len(str(abs(value)))} digits, "
                         f"too large for a number") from None
    if not math.isfinite(number):
        raise ValueError(f"{where} holds {value!r}, which is not a number")
    return number


class Response:
    """
    What came back. Values are keyed (quantity, region); region None is global.

    `coefficients` is the other half, and for anything fast it is the important
    half. A value is what the engine measured at one instant; a coefficient is
    how that measurement *responds*, and a domain holding a coefficient can be
    integrated at the solver's own resolution long after the engine has stopped
    running. A transport code that reports a Doppler coefficient and a set of
    delayed-neutron fractions has said everything needed to follow a power
    excursion in milliseconds, having itself run once.
    """

    def __init__(self, values=None, log=None, errors=None, coefficients=None,
                 fields=None, state=None, provenance=None):
        self.values = dict(values or {})
        self.coefficients = dict(coefficients or {})
        # What produced this answer, as strings: the solver and its version,
        # the data library it read, the seed where one decides the result.
        # Separate from `log` because a log is prose written for a person to
        # read once, and this is meant to be carried out of the run and
        # compared with the next one - "reproducible results" is a claim
        # nobody can check about a run that did not record what it was.
        self.provenance = dict(provenance or {})
        # (quantity, region) -> Field. Optional, and the scalar above is still
        # the answer: a field says how that answer is distributed, never
        # something different from it.
        self.fields = dict(fields or {})
        # (quantity, region) -> g4meshfield.MeshField. The same answer again,
        # at real places on the mesh the engine solved on - never a different
        # answer from the scalar.
        self.mesh_fields = {}
        # What to hand this engine at the start of its next call. `None` means
        # it left nothing, which is different from leaving an empty state: a
        # solver that carries an inventory and reports `{}` has lost it.
        self.state = state
        self.log = list(log or [])
        self.errors = list(errors or [])
        # region -> (mesh fingerprint, deficit): how much of each body's
        # geometry a mesh the solver made of it leaves out (stage 6b). Made
        # where the mesh is made - here only for a mesh the worker made; one
        # the app sent is measured in the app.
        self.mesh_deficits = {}
        # One entry per coupling window of a coupled solve the engine ran
        # itself - two participants preCICE couples (stage 7b, M2): its time,
        # iterations, whether it converged, the convergence measure at each
        # iteration, and the interface's heat on each side. [] for any other.
        self.windows = []

    def get(self, quantity, region=None, default=0.0):
        return self.values.get((quantity, region), default)

    def ok(self):
        return not self.errors

    def validate(self, wants=()):
        """Reject incomplete or invalid answers before publishing any values."""
        problems = list(self.errors)
        for quantity, region in wants:
            if (quantity, region) not in self.values:
                field = self.mesh_fields.get((quantity, region))
                if field is not None and getattr(field, "components", 1) > 1:
                    continue        # a tensor is answered at places, not as one number
                problems.append(f"missing required output {_port_name(quantity, region)}")
        for key, value in self.values.items():
            if not isinstance(key, tuple) or len(key) != 2:
                problems.append(f"invalid output key {key!r}")
                continue
            try:
                finite = not isinstance(value, bool) and math.isfinite(float(value))
            except (ValueError, TypeError, OverflowError):
                finite = False
            if not finite:
                problems.append(f"non-finite or non-numeric output {_port_name(*key)}: {value!r}")

        def check_coefficients(value, path):
            if isinstance(value, dict):
                for key, item in value.items():
                    check_coefficients(item, f"{path}.{key}")
            elif isinstance(value, (list, tuple)):
                for index, item in enumerate(value):
                    check_coefficients(item, f"{path}[{index}]")
            elif (not isinstance(value, (int, float)) or isinstance(value, bool)
                  or not math.isfinite(value)):
                problems.append(f"non-finite or non-numeric coefficient {path}: {value!r}")

        check_coefficients(self.coefficients, "coefficients")
        if self.state is not None:
            if not isinstance(self.state, dict):
                problems.append("an engine's carried state must be an object")
            else:
                check_coefficients(self.state, "state")

        for key, field in self.fields.items():
            if not isinstance(key, tuple) or len(key) != 2:
                problems.append(f"invalid field key {key!r}")
                continue
            label = _port_name(*key)
            if not isinstance(field, Field):
                problems.append(f"field {label} is not a field")
                continue
            problems.extend(_kind_matches_quantity(key[0], field, label))
            trouble = field.problems(label)
            if trouble:
                problems.extend(trouble)
                continue
            # A field and a scalar that disagree is almost always a unit
            # mistake - watts against watts per cubic metre, a total reported
            # as a mean. Both numbers look reasonable and one of them is
            # wrong, so they are made to agree here rather than downstream.
            if key in self.values:
                try:
                    stated = float(self.values[key])
                except (TypeError, ValueError):
                    continue
                reduced = field.reduce()
                if abs(stated - reduced) > 1e-6 * max(abs(stated), abs(reduced), 1e-30):
                    problems.append(
                        f"{label}: the field {'sums' if field.kind == 'total' else 'averages'} "
                        f"to {reduced:g} but the value says {stated:g}. One of "
                        f"them is in the wrong units.")

        for key, field in self.mesh_fields.items():
            if not isinstance(key, tuple) or len(key) != 2:
                problems.append(f"invalid mesh field key {key!r}")
                continue
            label = _port_name(*key)
            from g4meshfield import MeshField
            if not isinstance(field, MeshField):
                problems.append(f"mesh field {label} is not a mesh field")
                continue
            problems.extend(_kind_matches_quantity(key[0], field, label))
            trouble = field.problems(label)
            if trouble:
                problems.extend(trouble)
                continue
            if (field.body is not None and key[1] is not None
                    and field.body != key[1]):
                problems.append(f"{label}: the mesh field says it is in "
                                f"{field.body!r}")
                continue
            # An amount is unambiguous: its places sum to the body's number on
            # any mesh, so a disagreement is a unit or normalisation mistake.
            # A value is not held to one number here, because the body's mean
            # on two discretisations differs by how each weighs its places.
            if (field.kind == "total" and field.components == 1
                    and key in self.values):
                try:
                    stated = float(self.values[key])
                except (TypeError, ValueError):
                    continue
                summed = field.reduce()
                if abs(stated - summed) > 1e-6 * max(abs(stated), abs(summed), 1e-30):
                    problems.append(
                        f"{label}: the mesh field sums to {summed:g} but the "
                        f"value says {stated:g}. They are one answer at two "
                        f"ranks, so one of them is wrong.")
        return problems

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict):
            return cls(errors=["engine response must be a JSON object"])
        if data.get("protocol", PROTOCOL) != PROTOCOL:
            return cls(errors=[f"unsupported engine protocol {data['protocol']!r}"])
        values = {}
        try:
            for quantity, per_region in (data.get("values") or {}).items():
                if isinstance(per_region, dict):
                    for region, value in per_region.items():
                        key = None if region in ("", "*", "global") else region
                        values[(quantity, key)] = value
                else:
                    values[(quantity, None)] = per_region
            fields = {}
            for quantity, per_region in (data.get("fields") or {}).items():
                if not isinstance(per_region, dict):
                    raise ValueError(f"fields.{quantity} must be keyed by body")
                for region, entry in per_region.items():
                    key = None if region in ("", "*", "global") else region
                    fields[(quantity, key)] = Field.from_dict(entry)
            mesh_fields = {}
            # Several fields on one mesh name it once: a solver that answers
            # stress, strain and displacement on 20,000 nodes sends the nodes
            # one time, and every field that names it holds the same Mesh.
            from g4meshfield import Mesh, MeshField
            shared = {str(name): Mesh.from_dict(entry)
                      for name, entry in (data.get("meshes") or {}).items()}
            for quantity, per_region in (data.get("mesh_fields") or {}).items():
                if not isinstance(per_region, dict):
                    raise ValueError(f"mesh_fields.{quantity} must be keyed by body")
                for region, entry in per_region.items():
                    key = None if region in ("", "*", "global") else region
                    if isinstance(entry, dict) and isinstance(entry.get("mesh"), str):
                        if entry["mesh"] not in shared:
                            raise ValueError(
                                f"mesh_fields.{quantity}.{region} names mesh "
                                f"{entry['mesh']!r}, which the response does "
                                f"not carry")
                        entry = dict(entry, mesh=shared[entry["mesh"]])
                    mesh_fields[(quantity, key)] = MeshField.from_dict(entry)
            provenance = data.get("provenance") or {}
            if not isinstance(provenance, dict):
                raise ValueError("provenance must be an object of strings")
            provenance = {str(k): str(v) for k, v in provenance.items()}
            response = cls(values, data.get("log"), data.get("errors"),
                           data.get("coefficients"), fields, data.get("state"),
                           provenance)
            response.mesh_fields = mesh_fields
            response.windows = _windows_from(data.get("windows") or [])
            deficits = data.get("mesh_deficits") or {}
            if not isinstance(deficits, dict):
                raise ValueError("mesh_deficits must be keyed by body")
            for region, entry in deficits.items():
                deficit = float(entry["deficit"])
                if not math.isfinite(deficit):
                    raise ValueError(f"mesh_deficits.{region} is not a number")
                response.mesh_deficits[str(region)] = (str(entry["mesh"]),
                                                       deficit)
        except (TypeError, ValueError, AttributeError, OverflowError) as e:
            return cls(errors=[f"malformed engine response: {e}"])
        response.errors = response.validate()
        if not response.errors:
            response.values = {key: float(value) for key, value in values.items()}
            # A field that came without its scalar still owes one, and the
            # field is where it comes from - the mesh field first, since it is
            # what was solved; a profile sent beside it is then held to it.
            for key, field in response.mesh_fields.items():
                if field.components == 1:
                    response.values.setdefault(key, field.reduce())
            for key, field in response.fields.items():
                response.values.setdefault(key, field.reduce())
        return response

    def __repr__(self):
        return f"<Response {len(self.values)} values, {len(self.errors)} errors>"


# ===========================================================================
# Adapters
# ===========================================================================

def listed(value):
    """The bodies a setting names as a list of them: `where`."""
    if not isinstance(value, list):
        return []
    return [name for name in value if isinstance(name, str)]


def keyed(value):
    """The bodies a setting names as the keys of a map by body - and none
    where it states one value for every body, as a number or a list does."""
    return list(value) if isinstance(value, dict) else []


def keyed_void(value):
    """The bodies a map by body states hold nothing: the keys whose entry is {"void": true} - the connection's own word
    that the body is empty, so it is no body the engine solves (stage 8, M2-14a: M2-6 (g)'s void body on the study
    route, which refused the KRUSTY study once per Vapour body). Each is still a name the geometry must place
    (r2: `keyed` names it for that)."""
    return [name for name, entry in value.items()
            if isinstance(entry, dict) and entry.get("void")] if isinstance(value, dict) else []


def keyed_per_quantity(value):
    """The bodies a setting names under each quantity it maps -
    {quantity: {body: ...}}, as a reference case's `outputs` does."""
    names = []
    for per_body in (value.values() if isinstance(value, dict) else ()):
        names += [name for name in keyed(per_body) if name not in names]
    return names


class Adapter:
    """
    One way of getting numbers out of an external code.

    A subclass implements `evaluate`. Everything else has a default that does
    the harmless thing, so an adapter that is only ever precomputed does not
    have to think about macro steps.
    """

    ID = "adapter"
    LABEL = "An external code"
    PRODUCES = ()          # quantity names it can supply
    NEEDS = ()             # quantity names it wants supplied to it
    PARAMS = ()
    SCOPE = "region"       # "region" or "global": how its answers are keyed
    HEAT_INCLUDES_DOSE = False  # true only when W and Gy/s describe the same deposition
    # The settings a bridge reads by a body's NAME, each with how the names are
    # read out of it (roadmap stage 6b, review 8, B1 and B7). Declared on the
    # bridge that reads them, and read by the one rule for a name
    # (`g4study.EngineUse.bodies_named`), so a setting that points at a body is
    # held to the bodies the geometry places in the form the bridge itself
    # reads it - and a bridge that keys a new setting by body says so where it
    # reads it. Every use claims its bodies by `where`, which the resolver
    # reads of any engine (`g4study.EngineUse.regions`).
    BY_BODY = {"where": listed}
    # Of those, the bodies a setting itself states hold nothing, each setting with how they are read out of it (stage
    # 8, M2-14a r2). They are still names held to the geometry, as every key of a BY_BODY setting is; only the check
    # that an engine is handed matter (`g4study.engine_bodies_without_matter`) leaves them out.
    STATED_EMPTY = {}
    # What it reads of a body - the keys of the RegionSnapshot it is handed -
    # each with what for, a conditional read saying its condition (stage 7b,
    # M1a; Gate's ruling). Held to the code by tests/test_engine_reads.py (the
    # worker's code read statically, Geant4's reads recorded) and by the
    # solver tier's last check (requests replayed through the real solve);
    # a saved run lists them per body (g4runfile).
    BODY_READS = {}
    # Where the connection's own text names further reads of a body, {the
    # function that reads them: words} - a deck's tokens, a boundary's input,
    # a formula: always a temperature, density, mass or volume, and only where
    # no input carries it. `named_body_reads` resolves them from the
    # connection.
    NAMED_READS = {}
    # {property: the connection option that states it in place of the body's}
    STATES = {}

    def states(self, options=None):
        """{property: option} this connection states in place of the body's:
        `STATES`, unless a bridge says which of them a connection states (a
        saved run's rows, g4runfile; stage 8, M1a)."""
        return self.STATES

    def named_body_reads(self, options=None):
        """[(snapshot key, body or None for every body it acts in, why)] -
        the reads the connection's own text names."""
        return []

    def checks_unchanged(self):
        """The snapshot keys this use refuses to see change between calls."""
        return ()

    def answers_at_step_end(self):
        """Whether each call answers the state at the END of its step - an
        engine that steps in time - rather than a steady state for the step's
        inputs. The run records a per_step answer at its step's start either
        way (the zero-order hold), so for such an engine the sample at t
        holds its state at t + dt, and the run says so (stage 8, M3; review
        37, AK1). False for every bridge that does not step in time."""
        return False

    def __init__(self, name, params=None):
        self.name = name
        self.params = {p.name: p.default for p in self.PARAMS}
        if params:
            for key, value in params.items():
                self.params[key] = value
        self._prepared = False

    def p(self, key, default=None):
        return self.params.get(key, default)

    # -- lifecycle -----------------------------------------------------------
    def available(self):
        """(usable, why not). Checked before a run rather than during one."""
        return True, ""

    def prepare(self, ctx=None):
        """Compile, build, open a file - whatever costs once rather than often."""
        self._prepared = True

    def repeatable(self):
        """
        Whether asking twice for the same interval gives an answer, not a step.

        An implicit coupling re-asks every engine in a loop until they agree,
        so a bridge that re-solves from the request each time can take part
        and one that continues from where it left off cannot. False here
        because a code that keeps a running case is the more dangerous of the
        two to guess about: it would answer, plausibly, for the wrong span of
        time. A bridge that rebuilds says so.
        """
        return False

    def carries_state(self):
        """
        Whether this engine's next call continues from where this one ended.

        Almost nothing does, and that is a feature rather than a limitation:
        an invocation that rebuilds from its request cannot report a stale
        answer as a fresh one, and can be re-asked as often as an implicit
        coupling needs. Carrying state gives that up deliberately, so it is
        declared by the connection and never inferred, and everything that
        depends on re-asking refuses such an engine by name.
        """
        return False

    def advances_composition(self):
        """
        Whether what it carries from call to call is its bodies' inventory -
        whether it BURNS them, and so owns their composition (one writer per
        body, `MaterialState.claim`). By default, whatever carries state: an
        adapter that says nothing is a depletion as before. One whose carried
        state is something else - a temperature field, a source bank - says
        so (stage 9, M1-F4).
        """
        return self.carries_state()

    def recoverable(self):
        """
        Whether the state this bridge carries lives entirely in what it hands
        back, so putting that back puts the engine back.

        An adapter that returns its state as a `Response.state` and reads it
        from `Request.state` is recoverable by construction: the block holds
        the only copy, and restoring the copy restores the engine. That is the
        common case and the default.

        An adapter that also leaves something outside this process - a case
        directory it will reopen, a restart file already written, a running
        subprocess with its own history - is not, because putting the block
        back would leave that other copy still saying otherwise. Such a bridge
        answers False and stays out of iterated steps, which is the honest
        result rather than a silent one.
        """
        return True

    def evaluate(self, request, ctx=None):
        raise NotImplementedError

    def finish(self, ctx=None):
        """Release anything held. Called whether or not the run succeeded."""

    def produces(self):
        return list(self.PRODUCES)

    def needs(self):
        return list(self.NEEDS)

    def mesh_outputs(self):
        """Quantities this adapter can answer with values on a mesh. None here."""
        return ()

    def mesh_inputs(self):
        """Quantities it can take as values on a mesh it solves on. None here."""
        return ()

    # What a connection has to name for a quantity this bridge answers to
    # come back as a field - a shape through the body, or values on a mesh -
    # by quantity: read by a goal's field question, which names an engine
    # only where its bridge says it can, and says what that takes (roadmap
    # stage 7, review 1, F3). Empty here: every answer is one number.
    FIELD_WHEN = {}

    def answers(self, quantity, region):
        """Whether a call answers `quantity` in `region` at all: every quantity
        it is asked for in every body it acts in, here. A bridge whose
        connection names what it reads body by body - two participants, a
        fluid's cells and a solid's face (stage 7b, M2) - answers only those."""
        return True

    def bodies_handed(self, answering, bodies):
        """The bodies whose snapshots a call is handed, of `bodies` (every body the model holds, in its order): those
        it answers for (`answering`, its `where`) here. A bridge that builds more of the app's geometry than it
        answers for is handed all of that, at each body's own density, so no body it transports stands in (stage 8,
        M2-14b; Gate's ruling of 22:53: the two jobs of `where` kept apart in g4compile's `_engine_block`)."""
        return [name for name in bodies if name in answering]

    def profile_outputs(self):
        """
        Quantities a call sends a shape for, beside the number. None here.

        Declared as values on a mesh are (`mesh_outputs`), and for the same
        reason: an engine's profile port is there for every quantity it
        answers in a body, and one that no call fills is no field - a goal's
        number read from it was 0.0, with no error (stage 7, review 1, F1).
        """
        return ()

    def sends_profile(self, quantity, region):
        """Whether a call sends `quantity`'s shape in `region`."""
        return quantity in self.profile_outputs()

    def sends_mesh(self, quantity, region):
        """Whether a call answers `quantity` in `region` as values on a mesh."""
        return quantity in self.mesh_outputs()

    def unstated(self):
        """
        What this bridge's connection must name and does not: [].

        An input nobody gave, which no machine supplies - where `available`
        says what this machine lacks. Read from the connection alone; nothing
        is started. The resolver asks it of an engine a method of its own
        brought in, which cannot bring a connection with it (stage 7, review
        1, F2).
        """
        return []

    def mesh_for(self, region, geometry):
        """The `g4meshfield.Mesh` it solves a body on, or None if it has none."""
        return None

    def mesh_record(self, region):
        """{what: which} about the mesh `mesh_for` last made of a body, against
        the geometry it was made from - or {} where it keeps none."""
        return {}

    def mesh_deficit(self, region):
        """(mesh fingerprint, deficit) of the mesh `mesh_for` last made of a
        body - how much of the geometry it leaves out - or None."""
        return None

    def makes_meshes(self):
        """Whether its bridge solves on a mesh of the app's own geometry, and so
        answers a `mesh_deficit` for each body it meshes (stage 6b): the fact
        the catalogue's `meshes` flag states, and is tested against."""
        return type(self).mesh_for is not Adapter.mesh_for

    def remarks(self, regions, geometry):
        """What whoever reads the plan should be told about these bodies: []."""
        return []

    def refuses(self, regions, geometry):
        """Why this study cannot be run as it stands on these bodies, or ''.

        A mistake in the study, where `lacks` is something the machine has not
        got: a setting that names a face a body does not have, say. Asked when
        the study compiles, so it is said before anything runs.
        """
        return ""

    def lacks(self, regions, geometry):
        """What this machine has not got that these bodies need, or ''.

        Beyond the solver itself, which `available()` answers for: a file a
        body's description refers to, say. Asked when the study compiles.
        """
        return ""

    def mesh_support(self, quantity, region=None):
        """Where a quantity it answers on a mesh lives: 'body', or 'face' for a
        boundary patch. The port says so, and the field is held to it. Asked
        with the body, where a bridge answers one quantity in the cells of one
        body and on a face of another (stage 7b, M2)."""
        return "body"

    def mesh_kind(self, quantity):
        """'total' or 'local' for what it answers on a mesh, where it knows."""
        return None

    def shape_alone(self):
        """
        Quantities whose mesh it takes as a SHAPE alone (stage 9, M1-2e): the
        values' sum is not used, the number beside them comes from elsewhere.
        None by default.
        """
        return ()

    def mesh_as_given(self):
        """
        Quantities it takes on a mesh without holding a mesh of its own.

        It reads the values where they arrive - averaging them onto its own
        cells, say - so nothing is carried onto a mesh for it, and a wire into
        it names no map.
        """
        return ()

    def supplies(self, quantity):
        """
        Whether this adapter can answer for a quantity.

        Asked rather than compared against `produces()`, because some answers
        are named for something the adapter cannot know until it runs - a rate
        per species, an amount per phase. An adapter with a family of those
        says so by overriding this; the compiler does not need to know which
        adapter it is talking to.
        """
        return quantity in self.produces()

    def describe(self):
        return self.LABEL

    def __repr__(self):
        return f"<{type(self).__name__} {self.name!r}>"


class AnalyticAdapter(Adapter):
    """
    An engine that is a formula.

    Not a toy: a great many couplings in a real model are a correlation someone
    fitted, and making that a first-class engine means it is wired, logged and
    reported exactly like a code that takes an hour. It is also the only adapter
    that can be tested without anything installed, which makes it what the rest
    of this module is tested against.

    Formulas go through the same restricted-arithmetic parser as everything
    else, and may use `t`, and any quantity this adapter declares it needs,
    under the name `<quantity>` for a global or `<quantity>_<region>` per body.
    """

    # A formula reads the body's mass, volume, density or temperature by
    # naming it, and an input of the same name stands above it (stage 7b,
    # M1a).
    NAMED_READS = {"_environment": "the snapshot names a formula uses"}
    FORMULA_NAMES = ("mass_kg", "volume_m3", "density", "temperature")

    def named_body_reads(self, options=None):
        named = {}
        for quantity, expression in sorted(self.formulas.items()):
            for name in self.FORMULA_NAMES:
                if re.search(r"(?<![A-Za-z0-9_])" + name + r"(?![A-Za-z0-9_])",
                             str(expression)) and name not in self.needs():
                    named.setdefault(name, f"named by the formula for {quantity}, "
                                           f"where no input carries it")
        return [(name, None, why) for name, why in named.items()]

    ID = "analytic"
    LABEL = "A formula"

    def __init__(self, name, params=None, produces=None, needs=None,
                 formulas=None, scope="region", shapes=None, cells=0,
                 shape_axis=None):
        super().__init__(name, params)
        self._produces = list(produces or [])
        self._needs = list(needs or [])
        self.formulas = dict(formulas or {})    # quantity -> expression
        # quantity -> (expression in `x`, kind). `x` is the middle of each
        # cell in the body's own coordinate, so a shape is written the way it
        # would be drawn. The scalar stays whatever `formulas` says, and the
        # shape is normalised to match it - a formula cannot disagree with
        # itself about how much there is.
        self.shapes = dict(shapes or {})
        self.cells = int(cells or 0)
        # Which direction its shapes run through a body. Declared, because a
        # formula in `x` says nothing about what x is a distance along, and
        # two engines exchanging shapes have to mean the same direction.
        self.shape_axis = shape_axis
        self.SCOPE = scope
        self._code = {}

    def produces(self):
        return list(self._produces)

    def needs(self):
        return list(self._needs)

    def profile_outputs(self):
        """A shape for every quantity one is written for, and nothing else."""
        return tuple(self.shapes)

    def prepare(self, ctx=None):
        both = sorted(set(self.formulas) & set(self.shapes))
        if both:
            raise SystemError(
                f"{self.name}: " + ", ".join(both) + " has both a value and a "
                "shape. A shape already says how much there is - its cells sum "
                "or average to the body's number - so a second formula for the "
                "same quantity can only agree by accident. Declare one.")
        for quantity, entry in self.shapes.items():
            if (not isinstance(entry, (tuple, list)) or len(entry) != 2
                    or entry[1] not in Field.KINDS):
                raise SystemError(
                    f"{self.name}: the shape for {quantity} must be "
                    f"(expression, kind) with kind 'total' or 'local'")
        if self.shapes and self.cells < 1:
            raise SystemError(f"{self.name}: a shape needs a cell count")
        allowed = {"t"} | set(self._needs)
        for quantity in self._produces:
            expression = self.formulas.get(quantity, "0")
            # Per-region names are only known once the regions are, so the
            # compile allows any name and evaluation supplies what it has.
            self._code[quantity] = (expression, allowed)
        self._prepared = True

    def _environment(self, request, region):
        """The names a formula for this body may use, and their values.

        The snapshot goes in first, as a description of the body, and the
        wired inputs go on top. The other order looks harmless and is not: a
        snapshot carries the temperature the body *started* at, so letting it
        overwrite a live input silently freezes the feedback loop while every
        other sign of life - the calls, the logs, the values arriving -
        carries on looking correct.
        """
        env = {"t": request.t1}
        snapshot = next((r for r in request.regions if r.name == region), None)
        if snapshot is not None:
            env["mass_kg"] = snapshot.mass_kg
            env["volume_m3"] = snapshot.volume_m3
            env["density"] = snapshot.density
            env["temperature"] = snapshot.temperature
        for needed, per_region in request.inputs.items():
            if isinstance(per_region, dict):
                if region in per_region:
                    env[needed] = per_region[region]
                elif len(per_region) == 1:
                    # A global answer built from a per-body input is
                    # unambiguous when there is only one body, and that is
                    # the ordinary case for a controller or a total.
                    env[needed] = next(iter(per_region.values()))
                # Otherwise the bare name is left undefined on purpose. It
                # used to read zero here, which is the worst answer
                # available: a formula reading a live quantity as nothing
                # produces a number, and a number that came from nowhere
                # is indistinguishable from a converged one. Undefined
                # fails by name and points at the per-body form below.
                for other, value in per_region.items():
                    env[f"{needed}_{_ident(other)}"] = value
            else:
                env[needed] = per_region
        return env

    def evaluate(self, request, ctx=None):
        values = {}
        for quantity, region in request.wants:
            expression = self.formulas.get(quantity)
            if expression is None:
                continue
            env = self._environment(request, region)
            try:
                code = g4blocks.compile_expr(expression, set(env),
                                             where=f"{self.name}.{quantity}")
                values[(quantity, region)] = float(g4blocks.eval_expr(code, env))
            except SystemError as e:
                return Response(errors=[str(e)])
        fields, trouble = self._shapes_for(request)
        if trouble:
            return Response(errors=trouble)
        # A shape defines its quantity outright, so its scalar is the shape
        # reduced. That is the only way the two cannot contradict each other,
        # and it is why declaring a formula and a shape for one quantity is
        # refused rather than reconciled.
        for key, field in fields.items():
            values[key] = field.reduce()
        return Response(values, fields=fields)

    def _shapes_for(self, request):
        """Evaluate each declared shape, cell by cell.

        Inside a shape a needed quantity means its value *here* rather than
        its value for the whole body, which is what makes a cell-wise coupling
        - this cell's temperature from this cell's heat - a formula anyone can
        write. When the producer sent no shape, the body's single number
        stands in for every cell, which is exactly the lumped answer and is
        the right thing to fall back to.
        """
        fields, problems = {}, []
        cells = max(int(self.cells or 0), 1)
        middles = [(i + 0.5) / cells for i in range(cells)]
        edges = [i / cells for i in range(cells + 1)]
        for quantity, region in request.wants:
            entry = self.shapes.get(quantity)
            if entry is None:
                continue
            expression, kind = entry
            incoming = {}
            for needed, per_region in request.fields.items():
                field = per_region.get(region)
                if field is None:
                    continue
                axis = getattr(field, "axis", None)
                if (self.shape_axis is not None and axis is not None
                        and axis != self.shape_axis):
                    problems.append(
                        f"{self.name}.{quantity}: the {needed} profile runs "
                        f"along {axis!r} and this one along "
                        f"{self.shape_axis!r}. The same cells in two "
                        f"directions are two different bodies.")
                    continue
                incoming[needed] = field.remap(edges).values
            base = self._environment(request, region)
            raw = []
            for index, middle in enumerate(middles):
                local = dict(base)
                local["x"] = middle
                for needed, per_cell in incoming.items():
                    local[needed] = per_cell[index]
                try:
                    code = g4blocks.compile_expr(
                        expression, set(local),
                        where=f"{self.name}.{quantity} shape")
                    raw.append(float(g4blocks.eval_expr(code, local)))
                except SystemError as e:
                    problems.append(str(e))
                    raw = []
                    break
            if not raw:
                continue
            field = Field.uniform(raw, kind, axis=self.shape_axis, body=region)
            trouble = field.problems(_port_name(quantity, region))
            if trouble:
                problems.extend(trouble)
                continue
            fields[(quantity, region)] = field
        return fields, problems

    def repeatable(self):
        """A formula is a function of its request and nothing else."""
        return True


class TableAdapter(Adapter):
    """
    An engine whose answer was worked out earlier and written down.

    This is how the result of *any* external code gets into a model without the
    app knowing anything about that code: run it however you like, write a
    table, point at the file. It is also what a precompute run leaves behind, so
    an expensive engine is paid for once and read for free afterwards.

    The file is JSON: {"values": {"<quantity>": {"<region>": number}}}, which is
    the same shape a live engine returns.
    """

    ID = "table"
    LABEL = "A table worked out earlier"
    PARAMS = (Param("path", "Table file", kind="path", default=""),)

    def __init__(self, name, params=None, produces=None):
        super().__init__(name, params)
        self._produces = list(produces or [])
        self._table = None

    def produces(self):
        if self._table is not None:
            return sorted({q for q, _r in self._table.values})
        return list(self._produces)

    def available(self):
        path = self.p("path", "")
        if not path:
            return False, "no table file was given"
        if not os.path.exists(path):
            return False, f"{path} does not exist"
        return True, ""

    def prepare(self, ctx=None):
        path = self.p("path", "")
        try:
            with open(path, encoding="utf-8") as fh:
                self._table = Response.from_dict(json.load(fh))
        except Exception as e:
            raise SystemError(f"{self.name}: could not read {path}: {e}")
        self._prepared = True

    def evaluate(self, request, ctx=None):
        if self._table is None:
            self.prepare(ctx)
        if self._table.errors:
            return Response(errors=self._table.errors)
        values = {}
        for quantity, region in request.wants:
            if (quantity, region) in self._table.values:
                values[(quantity, region)] = self._table.values[(quantity, region)]
            elif (quantity, None) in self._table.values:
                values[(quantity, region)] = self._table.values[(quantity, None)]
        return Response(values, log=[f"read {len(values)} values from a table"],
                        coefficients=self._table.coefficients)

    def repeatable(self):
        """Reading a file twice reads the same numbers twice."""
        return True


class CommandAdapter(Adapter):
    """
    An engine that is another program.

    The general case, and the reason this module is not shaped around any one
    code. The program is handed a JSON request on standard input and is expected
    to write a JSON response to standard output; anything it writes to standard
    error is logged rather than treated as failure, because a great many
    scientific codes are chatty on stderr while working perfectly.

    Nothing about the program is assumed: it may be a Python script, a compiled
    binary, a shell wrapper around a queue submission. If it can read JSON and
    write JSON it can take part in the model.
    """

    ID = "command"
    LABEL = "Another program"
    # The whole snapshot, to a program this app does not read (stage 7b, M1a).
    BODY_READS = {key: "the whole snapshot, to a program this app does not read"
                  for key in ("volume_m3", "mass_kg", "density", "temperature",
                              "composition", "elements", "material", "phase")}
    PARAMS = (
        Param("command", "Program to run", kind="text", default=""),
        Param("workdir", "Working directory", kind="path", default=""),
        Param("timeout", "Seconds to wait", kind="float", default=600.0),
        Param("repeatable", "Re-solves from the request every call",
              kind="bool", default=False,
              help="Only then can it take part in an iterated coupling loop. "
                   "A program that continues from its own last state must "
                   "leave this off."),
        Param("carry_state", "Continues from its own last call", kind="bool",
              default=False,
              help="The `state` it returns is handed back to it next call. "
                   "This makes it un-repeatable, so it cannot sit in a "
                   "coupling loop or an implicit step."),
    )

    def __init__(self, name, params=None, produces=None, needs=None):
        super().__init__(name, params)
        self._produces = list(produces or [])
        self._needs = list(needs or [])

    def produces(self):
        return list(self._produces)

    def needs(self):
        return list(self._needs)

    def available(self):
        command = str(self.p("command", "")).strip()
        if not command:
            return False, "no command was given"
        return True, ""

    def evaluate(self, request, ctx=None):
        command = str(self.p("command", "")).strip()
        if not command:
            return Response(errors=[f"{self.name}: no command to run"])
        workdir = self.p("workdir", "") or None
        # A mesh's arrays travel in their own file (g4wire, stage 7): written
        # into a folder of this call's own, which the request names in full;
        # the command writes any answer on a mesh beside it, and that file is
        # looked for there and nowhere else.
        exchange = None
        try:
            sent = request.to_dict()
            if g4wire.holds_arrays(sent):
                exchange = tempfile.mkdtemp(prefix="g4wire_", dir=workdir or None)
                keys = {}
                sent = g4wire.dehydrate(sent, os.path.join(exchange, "request.vtkhdf"),
                                        keys)
                sent["sidecar"]["file"] = os.path.join(exchange, "request.vtkhdf")
                request.remember_verdicts(keys)
        except g4wire.WireError as error:
            return Response(errors=[f"{self.name}: {error}"])
        payload = json.dumps(sent)
        try:
            finished = subprocess.run(
                command, shell=True, input=payload, capture_output=True,
                text=True, cwd=workdir or None,
                timeout=float(self.p("timeout", 600.0)))
        except subprocess.TimeoutExpired:
            return Response(errors=[f"{self.name}: timed out after "
                                    f"{self.p('timeout')} s"])
        except OSError as e:
            return Response(errors=[f"{self.name}: could not run it: {e}"])

        log = [line for line in (finished.stderr or "").splitlines() if line.strip()]
        if finished.returncode != 0:
            return Response(log=log, errors=[
                f"{self.name}: exited {finished.returncode}. "
                f"{(log or ['no message'])[-1]}"])
        text = (finished.stdout or "").strip()
        if not text:
            return Response(log=log, errors=[f"{self.name}: wrote nothing back"])
        try:
            data = json.loads(text)
        except json.JSONDecodeError as e:
            return Response(log=log, errors=[
                f"{self.name}: its output is not JSON ({e}). "
                f"First line: {text.splitlines()[0][:120]!r}"])
        try:
            data = g4wire.hydrate(data, exchange or workdir or os.getcwd(),
                                  "its answer")
        except g4wire.WireError as error:
            return Response(log=log, errors=[f"{self.name}: {error}"])
        response = Response.from_dict(data)
        response.log = log + response.log
        return response

    def repeatable(self):
        """
        Whether the program behind this is a solve or a continuation.

        Unknowable from here - the whole point of this adapter is that nothing
        about the program is assumed - so it is the connection that says, and
        the default is the safe answer. Set `repeatable` true only for a
        command that starts from its request every time.
        """
        return bool(self.p("repeatable", False)) and not self.carries_state()

    def carries_state(self):
        return bool(self.p("carry_state", False))


class Geant4Adapter(Adapter):
    """
    Geant4 transport, as one engine among several.

    Wraps the project generation and per-volume scoring that already exist in
    g4field, so nothing about the transport changes - what changes is that it
    now sits behind the same interface as everything else and is wired by the
    same rule.
    """

    ID = "geant4"
    LABEL = "Geant4 - Monte Carlo particle transport"
    # What g4field's transport configuration takes of each body's snapshot
    # (Geant4Field._transport_config; stage 7b, M1a): its material entry,
    # rebuilt with the live density, temperature, phase and element mass
    # fractions, and its mass, which must be positive.
    BODY_READS = {
        "material": "the body's material entry, its elements' isotopes kept",
        "density": "the material's density, as the body holds it now",
        "temperature": "the material's temperature",
        "phase": "the material's state (solid, liquid, gas)",
        "elements": "the element mass fractions the material is written with",
        "mass_kg": "checked finite and positive before a transport",
    }
    PRODUCES = ("dose_rate", "niel_rate", "heat_source")
    NEEDS = ()
    HEAT_INCLUDES_DOSE = True
    PARAMS = (
        Param("events_per_step", "Events per invocation", kind="int",
              default=1000, minimum=1),
        Param("rate", "Beam rate", kind="float", default=1e9, unit="1/s"),
        Param("energy_MeV", "Beam energy", kind="float", default=6.0, unit="MeV"),
        Param("particle", "Particle", kind="text", default=""),
        Param("niel_fraction", "NIEL fraction", kind="float", default=0.0),
        Param("geant4_dir", "Geant4 install", kind="path", default=""),
        Param("workdir", "Build folder", kind="path", default=""),
        Param("cache_tolerance", "Relative energy tolerance for cached transport",
              kind="float", default=0.0, minimum=0.0),
        Param("timeout", "Transport timeout", default=1800.0, unit="s", minimum=1.0),
    )

    def __init__(self, name, params=None):
        super().__init__(name, params)
        self.spec = None                # set by the compiler
        self.runtime_config = None
        self._block = None

    def bodies_handed(self, answering, bodies):
        """Every body that holds matter, whatever it answers for: the transport places every volume, and one whose
        body it was not handed would be filled with its configured material (g4field refuses that, M2-14c; this
        hands it, M2-14d)."""
        return list(bodies)

    def repeatable(self):
        """
        Each invocation transports a fresh set of histories.

        The generated project is cached and the build is reused, which is a
        saving on compilation and not a physical state: the same request twice
        scores the same geometry twice. Statistically the two answers differ
        by the Monte Carlo uncertainty, so a coupling tolerance tighter than
        that noise will not converge - which is a real limit and shows up as a
        loop that runs out of sweeps rather than as a wrong number.
        """
        return True

    def available(self):
        try:
            import g4build
        except ImportError as e:
            return False, f"g4build is not importable: {e}"
        try:
            found = g4build.find_geant4_cmake_dir(self.p("geant4_dir") or None)
        except g4build.Geant4NotFound:
            found = None
        if found:
            return True, ""
        return False, ("no Geant4 installation was found. Set the method's "
                       "Geant4 install, or Geant4_DIR, or use a table instead.")

    def prepare(self, ctx=None):
        import g4field
        self._block = g4field.Geant4Field(self.name, dict(self.params))
        self._block.spec = self.spec
        self._block.runtime_config = self.runtime_config
        self._block.configure()
        self._prepared = True

    def evaluate(self, request, ctx=None):
        if self._block is None:
            self.prepare(ctx)
        try:
            self._block.set_transport_state(request.geometry, request.regions)
            inputs = {port.name: port.default for port in self._block.input_specs()}
            for name in inputs:
                if name in request.inputs and not isinstance(request.inputs[name], dict):
                    inputs[name] = request.inputs[name]
            raw = self._block.advance(request.t0, request.t1, inputs, ctx)
        except Exception as e:
            return Response(errors=[f"{self.name}: {e}"])
        if not raw or raw.get("ok") != 1.0:
            return Response(errors=[f"{self.name}: transport did not produce a valid result"])
        values = {}
        for key, value in (raw or {}).items():
            if key.startswith("dose_"):
                values[("dose_rate", key[5:])] = value
            elif key.startswith("niel_"):
                values[("niel_rate", key[5:])] = value
            elif key.startswith("power_"):
                values[("heat_source", key[6:])] = value
        return Response(values)

    def finish(self, ctx=None):
        if self._block is not None:
            try:
                self._block.finish(ctx)
            except Exception:
                pass


ADAPTERS = {cls.ID: cls for cls in
            (AnalyticAdapter, TableAdapter, CommandAdapter, Geant4Adapter)}


def native_adapters():
    """The native bridges, asked for rather than listed here.

    Imported late and only on demand: g4native imports this module, and a
    machine with no solver installed must still open the app.
    """
    try:
        import g4native
    except ImportError:
        return {}
    return dict(g4native.NATIVE)


def adapter_class(engine, params):
    """
    The adapter class a use of `engine` with these settings is made as, or
    None where nothing stands behind it - in the one order the compiler makes
    it in (`g4compile._adapter_for`): Geant4 by its own adapter; a table, a
    command or a formula by theirs, whatever engine they stand in for; then the
    engine's native bridge.

    Asked by the compiler and by the one rule for a name, which reads a
    setting by body only where the adapter that will run reads it so (roadmap
    stage 6b, review 8, B1).
    """
    params = params or {}
    if engine == "geant4":
        return Geant4Adapter
    if params.get("path"):
        return TableAdapter
    if params.get("command"):
        return CommandAdapter
    if params.get("formulas") or params.get("shapes"):
        # A shape is a formula too - one written per cell instead of per body -
        # so an engine that declares only shapes is still an analytic one.
        return AnalyticAdapter
    return native_adapters().get(engine)


def make_adapter(kind, name, params=None, **extra):
    native = native_adapters()
    if kind in native:
        return native[kind](name, params, **extra)
    cls = ADAPTERS.get(kind)
    if cls is None:
        known = sorted(set(ADAPTERS) | set(native))
        raise SystemError(f"unknown engine adapter {kind!r}. "
                          f"Known: {', '.join(known)}")
    return cls(name, params, **extra)


def _ident(name):
    out = "".join(c if c.isalnum() or c == "_" else "_" for c in str(name))
    return out.strip("_") or "x"


# ===========================================================================
# Standing in for an engine between its calls
#
# An engine cannot be part of the state vector. A Monte Carlo run cannot be
# asked for a derivative, it takes seconds to minutes, and the integrator wants
# an answer a hundred times per macro step - so the engine itself has to stay
# outside, stepping at its own cadence.
#
# What can go inside is a stand-in. Between calls, the engine's answer is
# represented as a local linear response in the quantities it consumes:
#
#     dose_rate(T) ~= dose_rate(T0) + d(dose_rate)/dT * (T - T0)
#
# evaluated at whatever T the integrator has reached at that substep, and
# refreshed the next time the engine actually runs. The engine is still called
# ten times; the model now sees a smooth, differentiable response instead of a
# staircase, so the feedback resolves at the integrator's own resolution rather
# than at the macro step's.
#
# The slope comes from the engine's own history - the secant between the last
# two calls - so nothing extra is run to get it. An adapter that can report its
# own sensitivities can supply them directly instead, which is better where it
# exists and rare where it does not.
#
# The honest limits, both enforced below:
#
#   * With one sample there is no slope, so it behaves exactly as a held
#     constant until a second call gives it one.
#   * A linear extrapolation run far from where it was fitted is a fiction.
#     The step it is allowed to make is capped at the size of the last step the
#     engine actually reported, and beyond that it flattens rather than
#     continuing to a number nobody measured.
# ===========================================================================

class Surrogate:
    """A differentiable stand-in for one engine, valid near its last call."""

    def __init__(self, name, produces=(), needs=(), regions=(), damping=1.0):
        self.name = name
        self.produces = list(produces)      # quantity names it supplies
        self.needs = list(needs)            # quantity names it responds to
        self.regions = list(regions)
        self.damping = float(damping)       # how far past the last step to trust
        self.basis = {}                     # (quantity, region) -> input at fit
        self.values = {}                    # (quantity, region) -> output at fit
        self.slopes = {}                    # (out, in) -> d out / d in
        self.last_span = {}                 # (out) -> |change| at the last call
        self.input_span = {}                # (in)  -> |change| at the last call
        self.history = []                   # recent (inputs, outputs) pairs
        self.samples = 0
        self.extrapolations = 0
        self.clamped = 0

    # -- putting it back ---------------------------------------------------
    #
    # A surrogate is fitted to the calls it has seen, so a sweep that is
    # thrown away must not leave it fitted to that sweep. Everything below is
    # plain numbers in plain containers; the copies are shallow one level
    # down because the values inside are floats.

    def checkpoint(self):
        return {"basis": dict(self.basis), "values": dict(self.values),
                "slopes": dict(self.slopes),
                "last_span": dict(self.last_span),
                "input_span": dict(self.input_span),
                "history": [(dict(i), dict(o)) for i, o in self.history],
                "samples": self.samples,
                "extrapolations": self.extrapolations,
                "clamped": self.clamped}

    def restore(self, snapshot):
        self.basis = dict(snapshot["basis"])
        self.values = dict(snapshot["values"])
        self.slopes = dict(snapshot["slopes"])
        self.last_span = dict(snapshot["last_span"])
        self.input_span = dict(snapshot["input_span"])
        self.history = [(dict(i), dict(o)) for i, o in snapshot["history"]]
        self.samples = snapshot["samples"]
        self.extrapolations = snapshot["extrapolations"]
        self.clamped = snapshot["clamped"]

    # -- learning ---------------------------------------------------------
    HISTORY = 12          # calls kept for the fit; older ones stop being true

    def update(self, inputs, outputs, sensitivities=None):
        """
        Take one real engine call and re-fit around it.

        `sensitivities` is the engine's own dOut/dIn where it can report them.
        Without it the slopes are fitted by least squares over the last several
        calls, which is what lets an output depend on more than one input:
        a secant between two calls attributes the whole change to every input
        that moved, so with two bodies heating at once it double counts, and
        the more inputs there are the worse it gets. Least squares separates
        them, and falls back to a secant while there are too few calls to
        separate anything.
        """
        self.history.append((dict(inputs), dict(outputs)))
        del self.history[:-self.HISTORY]

        if self.samples and not sensitivities:
            for out_key, new_value in outputs.items():
                old_value = self.values.get(out_key)
                if old_value is not None:
                    self.last_span[out_key] = abs(new_value - old_value)
            self._fit()
        if sensitivities:
            self.slopes.update(sensitivities)
        for in_key, new_input in inputs.items():
            old_input = self.basis.get(in_key)
            if old_input is not None:
                span = abs(new_input - old_input)
                if span > 0:
                    self.input_span[in_key] = span
        self.basis = dict(inputs)
        self.values = dict(outputs)
        self.samples += 1

    # -- answering --------------------------------------------------------
    def value(self, quantity, region, current, count=True):
        """
        What the engine would say now, given where the state has moved to.

        `current` is {(quantity, region): value} read from the live state.
        Returns None when this surrogate has nothing to say about that
        quantity, so the caller can fall back to a port.

        `count` is off for a second look at a number already asked for - the
        shape beside it is scaled by the same answer - so the tallies of how
        often it extrapolated and how often it was clamped stay one per use.
        """
        key = (quantity, region)
        if key not in self.values:
            return None
        base = self.values[key]
        if self.samples < 2:
            return base                     # no slope yet: a held constant

        change = 0.0
        for in_key, now in current.items():
            slope = self.slopes.get((key, in_key))
            if slope is None:
                continue
            start = self.basis.get(in_key)
            if start is None:
                continue
            change += slope * (now - start)

        if change and count:
            self.extrapolations += 1
        span = self.last_span.get(key)
        if span is not None and span > 0:
            cap = self.damping * span
            if abs(change) > cap:
                # Past where the engine has actually been. Flatten rather than
                # carry a straight line into territory nobody measured.
                change = cap if change > 0 else -cap
                if count:
                    self.clamped += 1
        return base + change

    def _fit(self):
        """
        Least squares for d(output)/d(input) over the calls kept.

        Solved through the normal equations with a small ridge term, which is
        enough for the handful of inputs an engine actually responds to and
        keeps the fit from blowing up when two of them move together.
        """
        if len(self.history) < 2:
            return
        in_keys = sorted({k for sample, _out in self.history for k in sample})
        out_keys = sorted({k for _in, sample in self.history for k in sample})
        if not in_keys or not out_keys:
            return
        if len(self.history) < len(in_keys) + 1:
            self._fit_secant(in_keys, out_keys)
            return

        base_in = self.history[-1][0]
        rows = []
        for sample, _out in self.history:
            rows.append([sample.get(k, 0.0) - base_in.get(k, 0.0)
                         for k in in_keys])
        n = len(in_keys)
        ridge = 1e-12
        normal = [[sum(r[i] * r[j] for r in rows) + (ridge if i == j else 0.0)
                   for j in range(n)] for i in range(n)]
        try:
            lu, perm = lu_decompose([row[:] for row in normal])
        except Exception:
            self._fit_secant(in_keys, out_keys)
            return

        base_out = self.history[-1][1]
        for out_key in out_keys:
            targets = [sample.get(out_key, 0.0) - base_out.get(out_key, 0.0)
                       for _in, sample in self.history]
            rhs = [sum(rows[r][i] * targets[r] for r in range(len(rows)))
                   for i in range(n)]
            try:
                solution = lu_solve(lu, perm, rhs)
            except Exception:
                continue
            for i, in_key in enumerate(in_keys):
                if abs(solution[i]) > 1e-30:
                    self.slopes[(out_key, in_key)] = solution[i]

    def _fit_secant(self, in_keys, out_keys):
        """Two calls and one input that moved: the only honest fit available."""
        if len(self.history) < 2:
            return
        (prev_in, prev_out), (now_in, now_out) = self.history[-2], self.history[-1]
        moved = [k for k in in_keys
                 if abs(now_in.get(k, 0.0) - prev_in.get(k, 0.0)) > 1e-12]
        if len(moved) != 1:
            return                  # cannot tell which input did it
        key = moved[0]
        step = now_in[key] - prev_in.get(key, 0.0)
        for out_key in out_keys:
            if out_key in prev_out and out_key in now_out:
                self.slopes[(out_key, key)] = \
                    (now_out[out_key] - prev_out[out_key]) / step

    def drift(self, current):
        """
        How far the inputs have moved from the fit, as a multiple of the last
        step the engine itself reported. One means "as far as the last time it
        was re-measured", which is the natural place to re-measure again.
        """
        if not self.basis:
            return 0.0
        worst = 0.0
        for key, now in current.items():
            start = self.basis.get(key)
            if start is None:
                continue
            step = self.input_span.get(key)
            if not step:
                continue
            worst = max(worst, abs(now - start) / step)
        return worst

    def report(self):
        if self.samples < 2:
            return (f"{self.name}: held constant between calls - it needs two "
                    f"calls before it has a slope to follow.")
        text = (f"{self.name}: {len(self.slopes)} response slopes from "
                f"{self.samples} calls, evaluated continuously between them.")
        if self.clamped:
            text += (f" Clamped {self.clamped} times at the edge of what the "
                     f"engine has actually reported - shorten the macro step "
                     f"if that is often.")
        return text


# ===========================================================================
# An engine in the graph
# ===========================================================================

def named_time_index(at, t0):
    """The position of t0 among a use's named times `at` (stage 9, M1-3a), or None where it is none of them, to 1e-9
    relative: the one matcher, asked by EngineBlock._due's firing and by OpenMC's seed_per_call (M1-3d)."""
    for n, t in enumerate(at):
        if abs(t0 - t) <= 1e-9 * max(1.0, abs(t)):
            return n
    return None


class EngineBlock(Block):
    """
    One adapter, used one way, as a node in the model.

    A per-step engine is a macro block, which is the right shape for it: a
    Monte Carlo run or a finite element solve cannot be asked for a derivative,
    so it steps itself with its inputs frozen and its outputs held constant. A
    precomputed one is not a macro block at all - it runs during configure and
    is a constant thereafter, which is exactly what makes an expensive code
    affordable inside a long integration.
    """

    TYPE = "engine"
    LABEL = "External engine"
    CATEGORY = "System"
    FEEDTHROUGH = "none"

    def __init__(self, name, adapter=None, usage="per_step", regions=(),
                 wants=(), every=1, trigger=None, at=None):
        super().__init__(name)
        self.adapter = adapter
        self.usage = usage
        self.regions = list(regions)        # RegionSnapshot providers
        self.wants = list(wants)            # [(quantity, region)]
        self.every = max(int(every), 1)     # for on_trigger: every N steps
        # A per_step use's named model times (stage 9, M1-3a): called at the steps whose t0 is listed, and only there.
        self.at = None if at is None else tuple(float(t) for t in at)
        self.trigger = trigger              # callable(t, u) -> bool
        self.drift_threshold = 0.0          # re-run when the inputs move this far
        self.geometry_at = None             # callable(t) -> geometry config
        self.snapshot_at = None             # callable(t, u) -> [RegionSnapshot]
        self._held = {}
        # output port -> Field, when one was sent: what this engine's profile
        # ports answer with. Read by nothing else - a shape leaves here on its
        # port, as the number beside it does.
        self._profiles = {}
        self.mesh_out = {}          # output port -> MeshField, when one was sent
        self._meshes = {}           # region -> the Mesh this engine solves on
        self._mesh_records = {}     # region -> what was recorded of it
        # region -> (mesh fingerprint, deficit), for the mesh it solves on now
        self.mesh_deficits = {}
        self._mesh_declared = None  # (taken on a mesh, answered on a mesh)
        self.carried = {}           # what the adapter left at its last call
        self._state_time = None     # the time that carried state describes
        self._step = 0
        self._counted_at = None     # macro step this engine has already counted
        self._answered = False      # whether a call has answered in this run
        self._answered_at = None    # the start of the interval it last answered
        self.log_lines = []
        # What produced this engine's answers: solver, version, data library.
        # Collected across the run and carried out on the result, because a
        # number without the version of the code that made it is not a
        # reproducible result, whatever else it is.
        self.provenance = {}
        # The coupling windows of the last answer that ran a coupled solve of
        # its own (`Response.windows`) - carried out on the result's `windows`.
        self.windows = []
        # The stand-in the coupled model reads between calls. Given to it by
        # the compiler; without one this block behaves exactly as before.
        self.surrogate = None
        self.coefficient_sink = None    # the CoupledModel, when there is one
        self._last_inputs = {}

    # -- declaration ---------------------------------------------------------
    def output_specs(self):
        ports = []
        for quantity, region in self.wants:
            if _components_of(quantity) > 1:
                # A tensor has no one number for a body and no line through
                # it: it exists as values at places, where the adapter answers
                # on a mesh, and as nothing else.
                if region and quantity in self._mesh_quantities()[1]:
                    ports.append(Port(mesh_port_name(quantity, region), quantity,
                                      _unit_of(quantity), rank="mesh_field",
                                      support=self._mesh_support(quantity, region),
                                      frame="body"))
                continue
            ports.append(Port(_port_name(quantity, region), quantity,
                              _unit_of(quantity), default=0.0))
            if region:
                # Whatever shape the engine sent with that number, on a port of
                # its own. Nothing, when a call sent none - which a profile
                # input can tell apart from a flat shape, and a number cannot.
                ports.append(Port(profile_port_name(quantity, region), quantity,
                                  _unit_of(quantity), rank="profile",
                                  support="body"))
                # And the values at places on a mesh, where the adapter can
                # answer that way. Declared only then: a port that no call can
                # ever fill would be a promise of resolution nobody has.
                if quantity in self._mesh_quantities()[1]:
                    ports.append(Port(mesh_port_name(quantity, region), quantity,
                                      _unit_of(quantity), rank="mesh_field",
                                      support=self._mesh_support(quantity, region),
                                      frame="body"))
        if self.calls_every():
            # Every sample between its calls holds an older answer, so the run
            # says which, sample by sample (stage 9, M1-2a; Gate's (c)).
            ports.append(Port("answered_at", "time", "s",
                              help="the start of the step whose call this engine's answers are",
                              own_record=True))
        return ports

    def calls_every(self):
        """Whether this is a per_step engine its use calls only at some steps -
        every N > 1 (stage 9, M1-2a) or at named times (M1-3a) - holding its
        answer between."""
        return self.usage == "per_step" and (self.every > 1 or self.at is not None)

    def _due(self, t0):
        """Whether the step starting at t0 calls it: one of its named times, or
        every N-th step."""
        if self.at is not None:
            return named_time_index(self.at, t0) is not None
        return (self._step - 1) % self.every == 0

    def _mesh_support(self, quantity, region=None):
        """Where an answer on a mesh lives: in the body, or on a face of it."""
        return (self.adapter.mesh_support(quantity, region)
                if self.adapter is not None else "body")

    def sends_field(self, quantity, region, rank):
        """
        Whether a call fills this engine's port for `quantity` in `region` of
        `rank` - "profile" or "mesh_field" - asked of its bridge, which reads
        its connection (roadmap stage 7, review 1, F1).

        The profile port is declared for every quantity answered in a body,
        so that an engine a shape is wired from can pass one on when a call
        sends it; a port declared and never filled is no field to take a
        goal's number from.
        """
        adapter = self.adapter
        if adapter is None:
            return False
        try:
            return bool(adapter.sends_profile(quantity, region)
                        if rank == "profile"
                        else adapter.sends_mesh(quantity, region))
        except Exception:
            return False

    def answered(self):
        """Whether a call of this engine has answered in this run."""
        return self._answered

    def not_yet(self):
        """Its number ports, until a call has answered: what they hold then is
        a placeholder for whoever is wired to them, not an answer, and the
        record says so (`System._record`, stage 7)."""
        if self._answered:
            return ()
        return tuple(port.name for port in self.output_specs()
                     if port.rank == "scalar")

    def held_since(self):
        """({port: the time of the answer it holds}) for a per_step engine:
        each call answers at the start of its step, from that moment's inputs,
        and nothing is called at the clock's end - so the last sample holds
        the last step's answer (stage 7, Gate on milestone 2). Empty for
        every other usage: a precomputed answer is meant to stand for the run,
        and one asked after the clock answers at its end."""
        if self.usage != "per_step" or self._answered_at is None:
            return {}
        return {port.name: self._answered_at for port in self.output_specs()
                if port.rank == "scalar"}

    def answers_at_step_end(self):
        """A per_step engine whose bridge answers its state at the end of each
        step (`Adapter.answers_at_step_end`): its sample at t, recorded at the
        step's start, holds its state at t + dt (stage 8, M3; review 37,
        AK1). False for every other usage."""
        return (self.usage == "per_step"
                and bool(getattr(self.adapter, "answers_at_step_end",
                                 lambda: False)()))

    def _answers(self):
        """The numbers this engine holds, and the shape behind each one."""
        answers = dict(self._held)
        answered_on_a_mesh = self._mesh_quantities()[1]
        for quantity, region in self.wants:
            if region and _components_of(quantity) > 1:
                if quantity in answered_on_a_mesh:
                    answers[mesh_port_name(quantity, region)] = \
                        self.mesh_out.get(_port_name(quantity, region))
                continue
            if region:
                answers[profile_port_name(quantity, region)] = \
                    self._profiles.get(_port_name(quantity, region))
                if quantity in answered_on_a_mesh:
                    answers[mesh_port_name(quantity, region)] = \
                        self.mesh_out.get(_port_name(quantity, region))
        return answers

    def input_specs(self):
        """
        One port per thing this engine needs - per body, or once.

        The scope matters: k_eff is one number for the whole model, so asking
        for it per body would build ports nothing produces, and the engine
        would be handed a zero while the value sat unconnected a few lines
        away.
        """
        ports = []
        for quantity in (self.adapter.needs() if self.adapter else []):
            if _scope_of(quantity) == "global":
                ports.append(Port(quantity, quantity, _unit_of(quantity),
                                  default=0.0))
                continue
            for region in self.regions:
                ports.append(Port(_port_name(quantity, region), quantity,
                                  _unit_of(quantity), default=0.0))
                # The same quantity whole, where a producer has it as a
                # distribution. Optional: the number above is always wired and
                # always sent, and an engine that nothing feeds a profile reads
                # whatever shape stands behind that number, as it always did.
                ports.append(Port(profile_port_name(quantity, region), quantity,
                                  _unit_of(quantity), rank="profile",
                                  support="body"))
                # Values on a mesh, where the adapter solves on one of its own
                # and can place them. Optional like the profile: the number is
                # still wired and still sent.
                if quantity in self._mesh_quantities()[0]:
                    ports.append(Port(mesh_port_name(quantity, region), quantity,
                                      _unit_of(quantity), rank="mesh_field",
                                      support="body", frame="body"))
        return ports

    def is_macro(self):
        return self.usage in ("per_step", "on_trigger")

    # -- lifecycle -----------------------------------------------------------
    def configure(self):
        if self.usage not in USAGE_MODES:
            raise SystemError(f"{self.name}: unknown engine usage {self.usage!r}")
        if self.adapter is None:
            raise SystemError(f"{self.name} has no adapter behind it")
        geometry = self.geometry_at(0.0) if self.geometry_at else {}
        refused = self.adapter.refuses(list(self.regions), geometry)
        if refused:
            raise SystemError(refused)
        # What its connection must name and does not is the study's to give,
        # not what this machine lacks (stage 7, Gate's placement on milestone
        # 1's review): asked before the machine is.
        missing = self.adapter.unstated()
        if missing:
            raise NeedsInput(unstated_words(missing))
        usable, why = self.adapter.available()
        # And what these bodies need beyond the solver - a part's file, say.
        # Asked whether or not the solver is here, so that a machine lacking
        # both is told both, not the second after the first is mended.
        lacking = self.adapter.lacks(
            list(self.regions), self.geometry_at(0.0) if self.geometry_at else {})
        if not usable or lacking:
            # Not a mistake in the study: the wiring is fine and the solver is
            # not here. Compilation keeps the two apart so the app can say
            # which one it is.
            raise Unavailable("; ".join(
                said for said in ("" if usable else why, lacking) if said))
        self.adapter.prepare()
        # Numbers only. A profile port's answer is whatever shape the last
        # call sent, and a held 0.0 under its name would be a number wearing a
        # profile's port.
        self._held = {port.name: 0.0 for port in self.output_specs()
                      if port.rank == "scalar"}
        self._profiles = {}
        self.mesh_out = {}
        self._meshes = {}
        self._mesh_records = {}
        self.mesh_deficits = {}
        # Emptied on every configure, which is once per run. A second run
        # inheriting the first one's inventory would be the worst kind of
        # wrong: reproducible only until somebody ran the study twice.
        self.carried = {}
        self._state_time = None
        self._step = 0
        self._counted_at = None
        self._answered = False
        self._answered_at = None
        self._last_inputs = {}
        self.log_lines = []
        if self.surrogate is not None:
            self.surrogate.__init__(
                self.surrogate.name, self.surrogate.produces,
                self.surrogate.needs, self.surrogate.regions,
                self.surrogate.damping)

    def is_initial(self):
        return self.usage == "precompute"

    def initialize(self, t, u, ctx):
        self._invoke(t, t, u, ctx)
        return self._answers()

    def is_post(self):
        return self.usage == "post"

    def postprocess(self, t, u, ctx):
        self._invoke(t, t, u, ctx)
        return self._answers()

    def finish(self, ctx):
        if self.adapter is not None:
            self.adapter.finish(ctx)

    # -- running -------------------------------------------------------------
    def repeatable(self):
        """
        Whether this engine can be re-asked for the interval it is on.

        Two things have to hold. The bridge has to re-solve from the request,
        which only it knows. And the usage has to be one where a second call
        means the same thing as the first: `on_trigger` decides whether to
        fire by counting steps and watching its inputs drift, so repeating a
        sweep would change what it decides, not just what it answers.

        An engine that answers False here can still be iterated - see
        `recoverable` - it just cannot be iterated by being asked again with
        nothing done in between.
        """
        if self.usage == "on_trigger":
            return False
        return self.adapter is not None and self.adapter.repeatable()

    # -- carrying state across a step ---------------------------------------
    def carries_state(self):
        """
        Whether anything here survives one call to the next.

        Two things do, and both matter. The inventory the adapter hands back
        when the connection says `carry_state` - a burned composition, a
        solver's own restart point. And the bookkeeping this block keeps for
        `on_trigger`: the step count, the inputs the last real call was made
        at, and the surrogate fitted to them. The second is easy to forget
        because it is not physics, and forgetting it is exactly as wrong: a
        rewound sweep that leaves the step counter advanced changes which
        later steps fire.
        """
        return (self.usage == "on_trigger"
                or (self.adapter is not None and self.adapter.carries_state()))

    def recoverable(self):
        """
        Whether an iterated step can put this engine back and ask it again.

        Everything this block holds is a plain structure of numbers, so
        putting that back is a copy. The question is whether that is all of
        it, and there are two ways for it not to be.

        The adapter may keep something this block never sees. A bridge that
        neither re-solves from its request nor hands its state back is holding
        the difference privately, and restoring this block would restore none
        of it - the engine would answer the next sweep from wherever the last
        one left it, which is the failure the whole lifecycle exists to
        prevent. So one of the two has to be true.

        Or the adapter may keep something outside this process entirely: a
        restart file already written, a mesh solver holding an open case. That
        cannot be put back by copying anything, and such a bridge says so by
        answering False to `adapter.recoverable()`.
        """
        if self.adapter is None or not self.adapter.recoverable():
            return False
        return self.adapter.repeatable() or self.adapter.carries_state()

    def checkpoint(self):
        """
        Everything carried, copied deeply enough to outlive the sweep.

        `log_lines` is deliberately absent. A rewound sweep did happen - the
        solver really ran - and the log is the record of what was run, not of
        what was kept. Putting it back would make a run that took forty engine
        calls read as though it took four, which is the opposite of what a log
        is for.
        """
        return {
            # What the block carries into the next call. Put back before every
            # attempt at a step, so each one starts from the same place.
            "carried": copy.deepcopy(self.carried),
            "step": self._step,
            "counted_at": self._counted_at,
            "last_inputs": dict(self._last_inputs),
            "surrogate": (self.surrogate.checkpoint()
                          if self.surrogate is not None else None),
            "state_time": self._state_time,
            # What the block last answered. This is the iterate a coupling
            # loop is converging, so it is deliberately *not* part of a
            # between-sweeps rewind - see `rewind` below.
            "held": dict(self._held),
            "fields": dict(self._profiles),
            "mesh_fields": dict(self.mesh_out),
            "answered": self._answered,
            "answered_at": self._answered_at,
            "provenance": copy.deepcopy(self.provenance),
            "windows": copy.deepcopy(self.windows),
            "coefficients": (copy.deepcopy(self.coefficient_sink.coefficients)
                             if self.coefficient_sink is not None else None),
        }

    def rewind(self, snapshot):
        """
        Put back what is carried, and leave the last answer where it is.

        A sweep is a better answer for the same interval. It has to start from
        the physical state the step started from - the inventory, the step
        count, the fit - or it is a second step wearing a sweep's clothes. It
        must *not* start from the answer the step started with, because the
        residual and the relaxation are both measured against the previous
        sweep. Putting the answer back too makes every sweep look like the
        first one, and a field that is converging never reads as converged.
        """
        self.carried = copy.deepcopy(snapshot["carried"])
        self._step = snapshot["step"]
        self._counted_at = snapshot["counted_at"]
        self._last_inputs = dict(snapshot["last_inputs"])
        self._state_time = snapshot["state_time"]
        if self.surrogate is not None and snapshot["surrogate"] is not None:
            self.surrogate.restore(snapshot["surrogate"])

    def restore(self, snapshot):
        """Everything, answers included: the step is abandoned, or resumed."""
        self.rewind(snapshot)
        self._held = dict(snapshot["held"])
        self._profiles = dict(snapshot["fields"])
        self.mesh_out = dict(snapshot.get("mesh_fields") or {})
        # An older restart record does not say, and the block's own word stands.
        self._answered = bool(snapshot.get("answered", self._answered))
        self._answered_at = snapshot.get("answered_at", self._answered_at)
        # Older restart records have no provenance; retain that as unknown.
        self.provenance = copy.deepcopy(snapshot.get("provenance", {}))
        self.windows = copy.deepcopy(snapshot.get("windows") or [])
        coefficients = snapshot.get("coefficients")
        if coefficients is not None and self.coefficient_sink is not None:
            self.coefficient_sink.coefficients.clear()
            self.coefficient_sink.coefficients.update(copy.deepcopy(coefficients))

    def commit(self, t0, t1):
        """
        The step is accepted, so what is carried now describes t1.

        Only moved here. If the adapter burned twice and reported once, the
        inventory is at t0 + 2*dt while this says t1, and the system's clock
        check finds the difference. Moving it inside `advance` instead would
        make the two agree by construction and the check would prove nothing.
        """
        self._state_time = float(t1)

    def state_time(self):
        """
        Where the carried state actually is, as best this block can tell.

        An adapter that tracks its own clock says so in what it hands back,
        under `at`. That is the answer worth having, because it comes from
        the engine's own arithmetic - how many seconds it has really burned,
        added to when it started - rather than from the system's expectation.
        The two disagreeing is the whole point of asking.

        Without it, the answer is whatever the last accepted commit wrote,
        which cannot disagree with anything. That is reported honestly rather
        than dressed up as a passing check.
        """
        if isinstance(self.carried, dict) and "at" in self.carried:
            try:
                return float(self.carried["at"])
            except (TypeError, ValueError):
                pass
        return self._state_time

    def owns_composition(self):
        """
        The bodies this engine burns, when it is one that carries an inventory.

        A depletion advancing several bodies owns all of them, so a second
        depletion over any one of them is refused before the run.
        """
        if self.adapter is None or not self.adapter.advances_composition():
            return ()
        return tuple(self.regions)

    def advance(self, t0, t1, u, ctx):
        # One macro step is one step, however many times a coupling loop has
        # to ask about it. Counting sweeps here would make `every N steps`
        # mean `every N sweeps` and drift the trigger cadence.
        if t0 != self._counted_at:
            self._step += 1
            self._counted_at = t0
        if self.usage == "on_trigger" and not self._fires(t0, u):
            return self._answers()
        # A stated every on per_step, read exactly: called at steps 1, 1 + N,
        # ...; or a stated at, at the steps its times name (M1-3a); between them
        # its last answer is held, untouched (stage 9, M1-2a: it had been
        # parsed, and ignored).
        if self.calls_every() and not self._due(t0):
            return self._answers()
        self._invoke(t0, t1, u, ctx)
        return self._answers()

    def outputs(self, t, y, u):
        return self._answers()

    def _fires(self, t, u):
        """
        Whether to actually run the code this step.

        A clock is the wrong test for a system that changes unevenly: a rod
        withdrawal wants the transport re-measured, and the hour of steady
        operation after it does not. So the default is drift - re-run when the
        quantities this engine responds to have moved further than the last
        step it was fitted over, which is exactly the point where the stand-in
        stops being trustworthy.
        """
        if self.trigger is not None:
            try:
                return bool(self.trigger(t, u))
            except Exception:
                return True
        if self.drift_threshold and self.surrogate is not None:
            moved = self.surrogate.drift(self._read_inputs(u))
            if moved >= self.drift_threshold:
                return True
        return (self._step - 1) % self.every == 0

    def _read_inputs(self, u):
        out = {}
        for quantity in (self.adapter.needs() if self.adapter else []):
            if _scope_of(quantity) == "global":
                out[(quantity, None)] = u.get(quantity, 0.0)
                continue
            for region in self.regions:
                out[(quantity, region)] = u.get(_port_name(quantity, region), 0.0)
        return out

    def _incoming_fields(self, u=None):
        """The shapes behind this engine's inputs, keyed the way it reads them.

        Read off the profile ports and nowhere else: what arrives there is the
        distribution itself, declared at both ends of its wire and checked on
        the way. A system wires one beside every number whose two ends have a
        shape to give and take (`System._wire_shapes`), so a shape still
        cannot come from anywhere its number did not. None is required. With
        none, an engine gets no fields, which is the state everything was in
        before fields existed.
        """
        u = u or {}
        fields = {}
        for quantity in (self.adapter.needs() if self.adapter else []):
            if _scope_of(quantity) == "global":
                continue        # a shape needs a body to have a shape through
            for region in self.regions:
                field = u.get(profile_port_name(quantity, region))
                if field is not None:
                    fields.setdefault(quantity, {})[region] = field
        return fields

    # -- meshes --------------------------------------------------------------
    def _mesh_quantities(self):
        """(taken on a mesh, answered on a mesh), asked of the adapter once."""
        if self._mesh_declared is None:
            adapter = self.adapter
            self._mesh_declared = (
                tuple(adapter.mesh_inputs()) if adapter is not None else (),
                tuple(adapter.mesh_outputs()) if adapter is not None else ())
        return self._mesh_declared

    def input_mesh(self, name):
        """
        The mesh this engine solves a body on, for a mesh-field input.

        Built when a value first arrives on such a port and not before: meshing
        costs, and an engine nothing sends a mesh field to has no reason to
        hold one. The same mesh then goes to the solver with the values carried
        onto it, so the two cannot be different discretisations of the body.
        The geometry is read as it stands at the start of the run; a body that
        moves is not re-meshed here.
        """
        quantity, region = split_port(name)
        if not quantity.endswith(".mesh") or region not in self.regions:
            return None
        if quantity[:-len(".mesh")] not in self._mesh_quantities()[0]:
            return None
        if self.adapter is not None and \
                quantity[:-len(".mesh")] in self.adapter.mesh_as_given():
            return None             # it reads the values where they arrive
        return self._mesh_of(region)

    def _mesh_of(self, region):
        mesh = self._meshes.get(region)
        if mesh is None:
            geometry = self.geometry_at(0.0) if self.geometry_at else {}
            try:
                mesh = self.adapter.mesh_for(region, geometry)
            except Exception as error:
                raise SystemError(f"{self.name} could not mesh {region} to "
                                  f"carry values onto: {error}") from error
            if mesh is None:
                raise SystemError(
                    f"{self.name} takes values on a mesh of its own for "
                    f"{region} and could not say which mesh that is, so there "
                    f"is nothing to carry them onto.")
            self._meshes[region] = mesh
            # What was measured of it where it was made goes with it: the
            # worker is handed a mesh and has no geometry to measure against.
            record = self.adapter.mesh_record(region)
            if record:
                self._mesh_records[region] = dict(record)
            deficit = self.adapter.mesh_deficit(region)
            if deficit is not None:
                self.mesh_deficits[region] = deficit
        return mesh

    def _incoming_mesh_fields(self, u):
        """The mesh fields that arrived, already on this engine's own meshes."""
        taken = self._mesh_quantities()[0]
        fields = {}
        for quantity in (self.adapter.needs() if self.adapter else []):
            if quantity not in taken or _scope_of(quantity) == "global":
                continue
            for region in self.regions:
                value = u.get(mesh_port_name(quantity, region))
                if value is not None:
                    fields.setdefault(quantity, {})[region] = value
        return fields

    # -- recorded beside the ports ---------------------------------------------
    def recorded_names(self):
        """Signals the run records beside this block's ports, not among them:
        each body's `mesh_deficit`, where its bridge solves on a mesh of the
        app's own geometry (stage 6b). Named before the run, so the record
        has a place for them; valued from the first mesh made, and changed
        only when another is - a re-mesh records the new mesh's. Not a port:
        nothing is wired from it, and no study file names it."""
        if self.adapter is None or not self.adapter.makes_meshes():
            return []
        return [f"{self.name}.{_port_name('mesh_deficit', region)}"
                for region in self.regions]

    def recorded_values(self):
        """{recorded name: value} for what `recorded_names` names and has."""
        return {f"{self.name}.{_port_name('mesh_deficit', region)}": deficit
                for region, (_mesh, deficit) in self.mesh_deficits.items()
                if region in self.regions}

    def field_for(self, quantity, region):
        """The shape behind one of this engine's outputs, if it published one.

        For looking at; a block that reads it is wired to the profile port.
        """
        return self._profiles.get(_port_name(quantity, region))

    def _invoke(self, t0, t1, u, ctx):
        snapshots = []
        if self.snapshot_at is not None:
            snapshots = self.snapshot_at(t0, u)
        shared = self._shared_compositions(ctx)
        # Attached here rather than where the snapshots are built, because
        # this is where the run context is in hand - so a hand-built system
        # gets the same treatment as one the compiler assembled, and a
        # snapshot provider does not have to know the registry exists.
        for snapshot in snapshots:
            entry = shared.get(snapshot.name)
            if not entry:
                continue
            snapshot.nuclides = dict(entry.get("atom_densities") or {})
            snapshot.nuclides_as_of = entry.get("as_of")
            snapshot.nuclides_from = entry.get("by")
        geometry = self.geometry_at(t0) if self.geometry_at else {}
        inputs = {}
        for quantity in (self.adapter.needs() if self.adapter else []):
            # Mirrors input_specs: a global quantity is one number, and arrives
            # as one, rather than as a dictionary keyed by bodies that all hold
            # the same value.
            if _scope_of(quantity) == "global":
                inputs[quantity] = u.get(quantity, 0.0)
                continue
            inputs[quantity] = {region: u.get(_port_name(quantity, region), 0.0)
                                for region in self.regions}

        request = Request(self.wants, snapshots, geometry, inputs,
                          t0=t0, t1=t1, usage=self.usage,
                          params=dict(self.params), fields=self._incoming_fields(u),
                          state=self.carried, materials=shared,
                          mesh_fields=self._incoming_mesh_fields(u),
                          meshes=dict(self._meshes),
                          mesh_records=dict(self._mesh_records))
        response = self.adapter.evaluate(request, ctx)
        if not isinstance(response, Response):
            raise SystemError(f"{self.name}: adapter must return a Response")
        self._last_inputs = {}
        for quantity, per_region in inputs.items():
            if isinstance(per_region, dict):
                for region, value in per_region.items():
                    self._last_inputs[(quantity, region)] = value
            else:
                self._last_inputs[(quantity, None)] = per_region
        # A mesh the worker made is measured there, and each call that made
        # one says so; one made here was measured in `_mesh_of`.
        self.mesh_deficits.update(response.mesh_deficits)
        for line in response.log:
            self.log_lines.append(line)
            if ctx is not None:
                ctx.log(f"[{self.name}] {line}")
        problems = response.validate(self.wants)
        if problems:
            raise SystemError(f"{self.name}: " + "; ".join(problems))
        for (quantity, region), value in response.values.items():
            port = _port_name(quantity, region)
            if port in self._held:
                self._held[port] = float(value)
        # Whatever shape came back is answered on the profile port beside the
        # scalar, for whoever is wired to it. Replaced wholesale each call, so
        # a field never outlives the answer it belonged to.
        self._profiles = {_port_name(quantity, region): field
                          for (quantity, region), field in response.fields.items()
                          if _port_name(quantity, region) in self._held}
        # The same for values on a mesh, held to the mesh this engine was given
        # where it was given one: an answer on a mesh nobody else holds cannot
        # be carried anywhere that is checked.
        self.mesh_out = {}
        answered = self._mesh_quantities()[1]
        wanted = set(self.wants)
        for (quantity, region), field in response.mesh_fields.items():
            port = _port_name(quantity, region)
            if (quantity, region) not in wanted or quantity not in answered:
                continue
            sent = self._meshes.get(region)
            if sent is not None and not field.mesh.same(sent):
                raise SystemError(
                    f"{self.name} was given a mesh of {region} to solve on and "
                    f"answered {quantity} on a different one.")
            self.mesh_out[port] = field
        # From here a port this call left empty is what the engine answered,
        # not what it has yet to: a goal's number is not read from it.
        self._answered = True
        self._answered_at = t0
        if "answered_at" in self._held:
            self._held["answered_at"] = float(t0)
        if self.surrogate is not None:
            self.surrogate.update(self._last_inputs,
                                  {k: float(v) for k, v in response.values.items()})
        if self.adapter.carries_state():
            if response.state is None:
                raise SystemError(
                    f"{self.name} carries state between calls but answered "
                    f"without any. The next call would silently start over "
                    f"from the beginning, so this is refused rather than "
                    f"quietly restarted.")
            self.carried = dict(response.state)
            self._publish_composition(t1, ctx)
        elif response.state is not None:
            raise SystemError(
                f"{self.name} returned state to carry, but its connection "
                f"does not say it carries any. Set carry_state on the "
                f"connection if that is what is meant; otherwise the state "
                f"would be computed and thrown away every call.")
        if response.coefficients and self.coefficient_sink is not None:
            # Coefficients go straight into the model, where a domain can
            # integrate them at whatever resolution the solver is using.
            self.coefficient_sink.coefficients.update(response.coefficients)
        if response.windows:
            self.windows = list(response.windows)
        if response.provenance:
            # Kept per engine and last-write-wins within it. An engine called
            # thirty times reports the same solver every time, and a run that
            # somehow saw two versions of one solver has a problem the last
            # value would hide - so a change is recorded rather than replaced.
            held = self.provenance
            for key, value in response.provenance.items():
                if key in held and held[key] != value:
                    seen = held[key].split(" | then ")
                    if value not in seen:
                        held[key] = held[key] + " | then " + value
                else:
                    held[key] = value

    def _shared_compositions(self, ctx):
        """
        What the model currently agrees each of this engine's bodies is made of.

        Read fresh on every call, including every sweep of an iterated step,
        because that is the point: an engine asked again after its neighbour
        burned the fuel should be told about the burn. A rejected sweep's write
        is rewound before the next one, so what arrives here is always the
        composition of an attempt that is still standing.

        A body this engine owns is left out. It already has that composition in
        its own carried state, and handing an engine its own inventory back
        under a second name invites it to be read twice.
        """
        shared = getattr(ctx, "materials", None) if ctx is not None else None
        if shared is None:
            return {}
        out = {}
        for region in self.regions:
            composition = shared.composition(region)
            if not composition or shared.published_by(region) == self.name:
                continue
            out[region] = dict(composition,
                               as_of=shared.as_of(region),
                               by=shared.published_by(region))
        return out

    def _publish_composition(self, t, ctx):
        """
        Put the inventory this engine just produced where everybody can read it.

        The state an adapter hands back is its own private business - a
        restart point, a solver's history, and, when the engine burns matter,
        the composition of the bodies it burned. Only the last of those means
        anything to another block, so only that is republished, under the body
        names the state itself uses.

        A depletion that reports nothing per body publishes nothing, and every
        other block goes on reading the study's compositions. That is the
        right outcome: an engine that will not say what a body is now made of
        should not be taken to have said it is unchanged.
        """
        regions = (self.carried or {}).get("regions")
        if not isinstance(regions, dict) or ctx is None:
            return
        shared = getattr(ctx, "materials", None)
        if shared is None:
            return
        publishing = {name: composition
                      for name, composition in regions.items()
                      if isinstance(composition, dict)}
        if publishing:
            shared.update(self.name, t, publishing)


def _port_name(quantity, region):
    """One flat name for a quantity in a body, since ports are flat."""
    return quantity if region in (None, "", "*") else f"{quantity}@{region}"


def split_port(name):
    """The inverse: 'dose_rate@Core' -> ('dose_rate', 'Core')."""
    if "@" in name:
        quantity, region = name.split("@", 1)
        return quantity, region
    return name, None


def _scope_of(quantity):
    try:
        import g4catalog
        spec = g4catalog.quantity(quantity)
        return spec.scope if spec else "region"
    except Exception:
        return "region"


def _unit_of(quantity):
    try:
        import g4catalog
        spec = g4catalog.quantity(quantity)
        return spec.unit if spec else ""
    except Exception:
        return ""


def _components_of(quantity):
    """How many numbers one value of a quantity is: 1, or 6 for a tensor."""
    try:
        import g4catalog
        spec = g4catalog.quantity(quantity)
        return int(getattr(spec, "components", 1)) if spec else 1
    except Exception:
        return 1


# ===========================================================================
# Writing a table out, so an expensive answer is paid for once
# ===========================================================================

def write_table(path, values, note=""):
    """Save {(quantity, region): value} in the same shape an engine returns."""
    grouped = {}
    for (quantity, region), value in values.items():
        grouped.setdefault(quantity, {})[region or "*"] = value
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"protocol": PROTOCOL, "note": note, "values": grouped},
                  fh, indent=2)
    return path
