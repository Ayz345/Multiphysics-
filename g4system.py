"""
g4system.py - a coupled, time-domain system simulator.

Geant4 answers one question extremely well: where energy goes when radiation
crosses matter. It has nothing to say about what happens next - bonds breaking,
radicals reacting, heat spreading, defects piling up in a lattice - and it has no
notion of a system evolving over minutes or years. This module supplies the part
Geant4 leaves out.

A scenario here is a directed graph. Nodes are Blocks, each owning a piece of
physics; edges carry scalar signals between them. The engine advances the whole
graph against one clock, so a Geant4 run can feed a dose rate into a radiolysis
network whose radicals corrode a wall whose temperature feeds back into the
reaction rates - all inside one time integration.

    sim = System()
    sim.add(SomeBlock("beam"))
    sim.add(OtherBlock("water"))
    sim.connect("beam", "dose_rate", "water", "dose_rate")
    result = sim.run(t_end=3600.0, dt=1.0)
    result.series("water.OH")

No GUI dependencies and nothing written on import. NumPy and SciPy carry the
arithmetic inside the integrators - the state vector, the Jacobian and the
linear solves are arrays - while every block is still handed plain lists of
floats and never has to know.


How the clock works
-------------------
Two kinds of block share one timeline:

  * Continuous blocks own an ODE state and are integrated together as a single
    coupled system. Coupling between them is tight: every substep re-resolves
    every signal, so a stiff chemical network sees the temperature the thermal
    block has at that instant, not the one it had at the top of the step.

  * Macro blocks step themselves over a whole macro step and cannot be asked for
    a derivative - a Geant4 subprocess is the motivating case. Their inputs are
    frozen at the start of the step (zero-order hold) and their outputs are held
    constant across it. That is a real approximation, and the macro step size is
    the knob controlling its error.

Algebraic (stateless) blocks are resolved in topological order. A cycle among
them is an algebraic loop, solved by damped fixed-point iteration; if it will not
converge the run stops with an error naming the blocks involved, rather than
quietly returning a wrong answer.


Choosing an integrator
----------------------
  rk45   Adaptive Cash-Karp. The default. Right for anything smooth.
  rk4    Fixed step. Predictable cost, no error control - for debugging.
  ros2  Rosenbrock, adaptive, with a numerical Jacobian. Use for stiff systems:
         reaction networks whose rate constants span decades, defect kinetics
         with fast recombination, anything where rk45 collapses to tiny steps.

Stiffness is detected and reported, not silently worked around: if rk45 spends
its whole budget shrinking the step, the run says so and names ros2.

The Jacobian ros2 works from is reused across steps and rebuilt when it stops
paying - see `jacobian_age` in the solver settings, which is the one knob that
trades a little accuracy for a lot of speed. It is a genuine trade and it is
bounded by the tolerances rather than hidden behind them: tightening `rtol`
brings a run with an aged Jacobian and one without back to the same answer, and
`jacobian_age = 0` restores the old behaviour exactly.

How many evaluations of the model a Jacobian costs is the other half of that.
With `jacobian = "auto"`, the default, every block with state is asked which of
its states each of its derivatives reads (`Block.jacobian_pattern`), and states
that share no derivative are perturbed together: a conduction stack of ten
thousand cells costs four evaluations rather than ten thousand. A block that
does not say is taken to couple all of its states, which is always safe, and
`jacobian = "dense"` treats the whole model that way. Every structured Jacobian
is checked along one extra direction that mixes all of its states before it is
used; a declaration that left out a dependency is caught there, the rest of the
run builds dense Jacobians, and the result says why. A wrong structure costs
time and never accuracy - ROS2 is second order whatever matrix stands in for
the Jacobian, which is also why an aged one is allowed at all.
"""

import csv
import json
import math
import sys
import time
import warnings

# A solver worker imports this module - for its port, parameter and error
# classes, through g4engine - and it runs under whatever Python the solver's
# own runtime provides: the distribution's inside WSL, or a container's. That
# Python need not have NumPy, and OpenFOAM's worker in Ubuntu does not. The
# worker never integrates anything, so the module still imports there, and
# whatever does need the arithmetic refuses by name instead.
try:
    import numpy as np
    from scipy.linalg import LinAlgWarning
    from scipy.linalg import lu_factor as _dense_factor
    from scipy.linalg import lu_solve as _dense_solve
    from scipy.sparse import csc_matrix
    from scipy.sparse.linalg import splu as _sparse_factor
    _MISSING_NUMERICS = None
except ImportError as _error:
    np = None
    _MISSING_NUMERICS = str(_error)

# Bumped whenever the interface this module exposes changes, so a stale copy is
# reported as a version mismatch rather than a bare AttributeError somewhere.
MODULE_VERSION = 6


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------

class SystemError(Exception):
    """Raised for anything that makes a scenario impossible to run."""


class ConvergenceError(SystemError):
    """An algebraic loop or an implicit solve failed to converge."""


class Unavailable(SystemError):
    """The model is sound; this machine cannot run it.

    A missing solver and a miswired study both stop a run, and telling a person
    they are the same thing wastes their afternoon. A study whose only problem
    is this is correct as written: it needs an installation, not an edit.
    """


class Unfit(SystemError):
    """This method cannot mean anything in this body, whatever numbers it is
    given - a gradient asked of a body solved as one temperature, say.

    Said by the kind of the error where it is raised, never by its words
    (roadmap stage 6b): the resolver goes back on a method of its own choosing
    refused this way, in the body named here, and on nothing else. `region`
    is that body, where the refusal knows it."""

    def __init__(self, message, region=None):
        super().__init__(message)
        self.region = region


class NeedsInput(SystemError):
    """A refusal that asks for something nobody gave - a face, a length, a
    nuclide list. The method would fit; the study is missing a statement.

    The user's to answer, never the resolver's to go back on: taking another
    method in its place would hide the question behind different physics
    (roadmap stage 6b)."""

    def __init__(self, message, region=None):
        super().__init__(message)
        self.region = region


class Cancelled(Exception):
    """Raised inside run() when the caller's cancel callback returns True."""


def _number(value):
    """A finite float, or NaN for anything that is not a number at all."""
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return float("nan")
    return float(value) if math.isfinite(value) else float("nan")


def _answers_are_held(block):
    """
    Whether what this block publishes is its held answer, not a recomputation.

    An engine asked at the coupling boundaries - every macro step, once before
    the clock starts, or once after it ends - answers into the run's `held`
    values, and that is where everything reading it has to look. The coupling
    loop relaxes the held value and measures its residual against it, and a
    rejected step puts the held value back. Reading the block's own last raw
    answer instead, which once happened for the engines asked before the clock
    and after it, handed each partner in a loop the raw iterate while the
    residual was measured against the relaxed one nobody was given: damping
    reached no one, invisibly at a relaxation of 1, which is where every run
    that used them sat.
    """
    return block.is_macro() or block.is_initial() or block.is_post()


def _is_residual(quantity):
    """
    Whether the catalogue marks this quantity a conservation residual.

    A residual - an energy balance, a transfer balance - is how far a solve
    failed to close, and ought to be zero. It is not an iterate of a coupling
    loop: nothing reads it to compute anything, and its relative change from
    one sweep to the next is rounding over rounding. Counted in a loop's
    residual it decided convergence on its own - CalculiX's balance of 1e-9
    changing sign between sweeps read as moving by 160 % - and relaxed it
    became a blend of residuals of different solves, a number that is the
    residual of nothing.
    """
    try:
        import g4catalog
    except Exception:
        return False
    entry = g4catalog.QUANTITIES.get(str(quantity))
    return bool(entry is not None and getattr(entry, "balance", False))


def _finite(values, label):
    """Reject invalid numerical data at the point where it enters a solve."""
    if np is not None and isinstance(values, np.ndarray):
        # The integrators' own vectors: checked whole, and walked one element
        # at a time only to name the one that is wrong.
        if values.dtype.kind == "f" and bool(np.isfinite(values).all()):
            return
        values = values.tolist()
    for index, value in enumerate(values):
        if not isinstance(value, (int, float)) or not math.isfinite(value):
            raise SystemError(f"{label}: non-finite or non-numeric value at "
                              f"index {index}: {value!r}")


# ---------------------------------------------------------------------------
# Port and parameter descriptions
#
# These are data, not behaviour: the GUI builds palettes and property panels by
# reading them, and the engine uses them to check wiring. Keeping them
# declarative is what lets a new block appear in the app without touching the
# app.
# ---------------------------------------------------------------------------

class Port:
    """
    One signal on a block: the physical quantity it carries, the unit it is in,
    and the shape that quantity takes on the wire.

    `rank` is the shape. A `scalar` carries one number - every port was one
    until roadmap stage 2, and it is still the default. A `profile` carries a
    `Field`: a distribution through one body, cell by cell, with its measures
    and its direction, and nothing reduces it on the way. A `mesh_field`
    carries a `g4meshfield.MeshField`: values at real places on one mesh of a
    body, and a wire from one mesh of the body to another has to name how the
    values are carried across - see `Connection`. A consumer that wants
    one number from a profile says how on the wire, and a wire that would have
    to guess is refused rather than resolved - see `System.validate`.

    `support` is where the value lives - a whole `body`, a `face`, or the model
    as a whole (`global`) - and `frame` is which way a distribution runs:
    "depth", "r", "z". Both are optional. Undeclared, nothing is checked, which
    is how every existing port stays exactly as it was; declared at both ends
    of a wire, they have to agree.
    """

    __slots__ = ("name", "quantity", "unit", "default", "help", "required",
                 "rank", "support", "frame", "own_record")

    SUPPORTS = ("body", "face", "global")

    def __init__(self, name, quantity="signal", unit="", default=0.0,
                 help="", required=False, rank="scalar", support=None,
                 frame=None, own_record=False):
        if rank not in RANKS:
            raise ValueError(f"port {name}: unknown rank {rank!r}. A port is "
                             f"one of {', '.join(RANKS)}.")
        if support is not None and support not in self.SUPPORTS:
            raise ValueError(f"port {name}: support must be one of "
                             f"{', '.join(self.SUPPORTS)}, not {support!r}")
        self.name = name
        self.quantity = quantity     # what it *is*: "power", "temperature", ...
        self.unit = unit             # what it is measured in: "W", "K", ...
        self.rank = rank             # "scalar", "profile" or "mesh_field"
        # Used when nothing is connected. A profile has no neutral value - a
        # flat one would be a claim about where the heat is - so an unconnected
        # profile input reads None, which means that nothing arrived.
        self.default = default if rank == "scalar" else None
        self.help = help
        self.required = required     # run refuses to start if unconnected
        self.support = support
        self.frame = frame
        # A block's own record, kept under the block's name and read by nothing - a cadenced engine's answered_at
        # (stage 9, M1-3g): two blocks' records are two records, not two writers of one quantity.
        self.own_record = bool(own_record)

    def label(self):
        text = f"{self.name} [{self.unit}]" if self.unit else self.name
        return text if self.rank == "scalar" else f"{text} ({self.rank})"

    def to_dict(self):
        out = {"name": self.name, "quantity": self.quantity, "unit": self.unit,
               "default": self.default, "help": self.help,
               "required": self.required}
        # Left out when they say nothing, so a scalar port is the same JSON it
        # always was.
        if self.rank != "scalar":
            out["rank"] = self.rank
        if self.support is not None:
            out["support"] = self.support
        if self.frame is not None:
            out["frame"] = self.frame
        if self.own_record:
            out["own_record"] = True
        return out


def profile_port_name(quantity, region):
    """
    The port that carries a quantity in a body as a distribution.

    Beside the scalar port `quantity@region`, never instead of it. The number
    and the shape are one measurement at two ranks, and a consumer wired to
    either one gets a complete answer at that rank.
    """
    return f"{quantity}.profile@{region}"


def shape_port_of(name):
    """
    The profile port beside a scalar port, by name.

    `heat_source@Fuel` has `heat_source.profile@Fuel` beside it, and a block's
    own `q_in` has `q_in.profile`. Whether either end declares one is the
    block's business; this is only where to look.
    """
    if "@" in name:
        quantity, region = name.split("@", 1)
        return profile_port_name(quantity, region)
    return f"{name}.profile"


def mesh_port_name(quantity, region):
    """
    The port that carries a quantity in a body as values on a mesh.

    Beside the number and the profile, never instead of them: one answer at
    three ranks, and a consumer wired to any of them gets it whole at that
    rank.
    """
    return f"{quantity}.mesh@{region}"


# ---------------------------------------------------------------------------
# Ranks: the shapes a value on a wire can take
#
# The bus never looks inside a value. Whether it is valid, what it becomes
# across a wire, how two of them blend while a loop converges and how far apart
# they are, how one goes into a restart record - each of those is asked of the
# value's rank. A field on a mesh, at stage 3, is one more rank, and nothing
# that moves values around has to learn its shape.
# ---------------------------------------------------------------------------

def _field_class():
    """`g4engine.Field`, bound on use for the same reason `_packable` is."""
    from g4engine import Field
    return Field


def field_step(old, new, weight, label="a profile"):
    """
    One relaxation step from one distribution towards another, and how far.

    Returns (blended, the largest relative change of any cell). The old field
    is remapped onto the new one's cells first, because an engine may divide a
    body differently between sweeps and a remap preserves what the field
    describes. The result keeps everything the new field carries: dropping the
    measures would turn a volume average back into a length one, and dropping
    the direction would let a relaxed profile be read the wrong way round by
    whoever reads it next - both silently.

    Both numbers mean something only while the two iterates are the same
    distribution through the same body. A field that changes its kind, its
    direction or its body between two sweeps has not moved by some amount; it
    has become a different quantity, and a residual taken on its numbers alone
    used to report that as settled. So it is refused. A change of cells is not
    refused, because a remap preserves what the field describes.

    And a cell's measure is part of what the field says. The same values over
    cells holding different amounts of body have different means, so a measure
    that moves counts in the residual, and where it moves the blend is taken on
    what the cells hold - the measure, and the measure-weighted value - rather
    than on the values alone, which would average a heavy cell and a light one
    as though they were the same size. Where no measure moves the two are the
    same arithmetic, and the plain blend is kept exactly.
    """
    trouble = old.compatible(new)
    if trouble:
        detail = "; ".join(trouble)
        raise SystemError(
            f"{label} changed between two iterations, and not by an amount: "
            f"{detail}{'' if detail.endswith('.') else '.'} A field that "
            f"changes what it describes has become a different quantity rather "
            f"than a nearer answer, and a blend of the two would describe "
            f"neither, so it is refused.")
    if (old.measures is None) != (new.measures is None):
        raise SystemError(
            f"{label}: one iteration's cells say how much body each holds and "
            f"the next one's do not. Whether a value is weighted by its cell's "
            f"measure cannot change between two answers to the same question.")
    if old.edges != new.edges:
        old = old.remap(new.edges)
    blended, measures, worst = [], None, 0.0
    if new.measures is None:
        for was, now in zip(old.values, new.values):
            scale = max(abs(was), abs(now), 1e-12)
            worst = max(worst, abs(now - was) / scale)
            blended.append(was + weight * (now - was))
    else:
        measures = []
        for was, now, held, holds in zip(old.values, new.values, old.measures,
                                         new.measures):
            scale = max(abs(was), abs(now), 1e-12)
            worst = max(worst, abs(now - was) / scale)
            if held == holds:
                measures.append(holds)
                blended.append(was + weight * (now - was))
                continue
            worst = max(worst, abs(holds - held) /
                        max(abs(held), abs(holds), 1e-300))
            measure = held + weight * (holds - held)
            measures.append(measure)
            if new.kind == "total" or measure <= 0:
                # An amount in a cell is an amount whatever the cell holds.
                blended.append(was + weight * (now - was))
            else:
                blended.append((was * held + weight * (now * holds - was * held))
                               / measure)
    return (type(new)(new.edges, blended, new.kind,
                      measures=new.measures if measures is None else measures,
                      axis=new.axis, body=new.body), worst)


class Rank:
    """One shape a value on a wire can take, and what the bus does with it."""

    name = ""

    def default(self, port):
        return port.default

    def problems(self, value, label, port=None):
        """What is wrong with a value, including against `port` if given."""
        return []

    def through(self, value, connection, target=None):
        """What `value` becomes across `connection`.

        `target` is what the reader holds its values on - a mesh, for a mesh
        field - or None when it takes whatever arrives.
        """
        return value

    def balance(self, value):
        """What carrying `value` left open, as a relative residual, or None."""
        return None

    def relax(self, old, new, weight, label=""):
        return new

    def change(self, old, new, label=""):
        return 0.0

    def pack(self, value):
        return value

    def unpack(self, data):
        return data


class ScalarRank(Rank):
    """One number, handled exactly as every port was before there were ranks."""

    name = "scalar"

    def problems(self, value, label, port=None):
        if not isinstance(value, (int, float)) or not math.isfinite(value):
            return [f"{label}: non-finite or non-numeric value at index 0: "
                    f"{value!r}"]
        return []

    def through(self, value, connection, target=None):
        return connection.apply(value)

    def relax(self, old, new, weight, label=""):
        return old + weight * (new - old)

    def change(self, old, new, label=""):
        return abs(new - old) / max(abs(old), abs(new), 1e-12)

    def pack(self, value):
        return float(value)

    def unpack(self, data):
        return float(data)


class ProfileRank(Rank):
    """A distribution through one body: a `Field`, carried whole."""

    name = "profile"

    def default(self, port):
        return None

    def problems(self, value, label, port=None):
        if value is None:
            return []
        if not isinstance(value, _field_class()):
            return [f"{label} carries a profile, and a {type(value).__name__} "
                    f"({value!r}) is not one"]
        return value.problems(label) or _declared_problems(value, port, label)

    def through(self, value, connection, target=None):
        if value is None:
            return None
        if connection.offset:
            raise SystemError(
                f"{connection}: a profile cannot cross a wire with an offset. "
                f"Adding a constant to every cell of a total invents that "
                f"constant once per cell.")
        return value if connection.scale == 1.0 else value.scaled(connection.scale)

    def relax(self, old, new, weight, label="a profile"):
        if old is None or new is None:
            return new
        return field_step(old, new, weight, label)[0]

    def change(self, old, new, label="a profile"):
        if old is None and new is None:
            return 0.0
        if old is None or new is None:
            return 1.0
        return field_step(old, new, 1.0, label)[1]

    def pack(self, value):
        return None if value is None else _packed(value)

    def unpack(self, data):
        return None if data is None else _unpacked(data)


def _mesh_field_class():
    """`g4meshfield.MeshField`, bound on use for the same reason `Field` is."""
    from g4meshfield import MeshField
    return MeshField


def mesh_field_step(old, new, weight, label="a mesh field"):
    """
    One relaxation step between two iterates on a mesh, and how far apart.

    The contract `field_step` keeps, with one rule stricter. Two iterates of a
    profile on different cells are compared by remapping, because a remap of
    cells along a line is exact and cheap. Two iterates on different meshes
    would need a mapping inside the convergence test - a method with an error
    of its own - and a residual carrying that error would say the coupling had
    not settled when it had, or the reverse. So an iterate that arrives on
    another mesh is refused: an engine that re-meshed between two sweeps has
    changed the question rather than moved towards an answer.
    """
    trouble = old.compatible(new)
    if trouble:
        detail = "; ".join(trouble)
        raise SystemError(
            f"{label} changed between two iterations, and not by an amount: "
            f"{detail}. A field that changes what it describes has become a "
            f"different quantity rather than a nearer answer, so it is "
            f"refused.")
    if not old.mesh.same(new.mesh):
        raise SystemError(
            f"{label} arrived on a different mesh from one iteration to the "
            f"next ({old.mesh!r}, then {new.mesh!r}). Comparing the two would "
            f"need a mapping inside the convergence test, and its error would "
            f"be read as the coupling's; keep one mesh for the whole iteration.")
    blended, worst = [], 0.0
    for was, now in zip(old.values, new.values):
        scale = max(abs(was), abs(now), 1e-12)
        worst = max(worst, abs(now - was) / scale)
        blended.append(was + weight * (now - was))
    return new.with_values(blended), worst


def _declared_mesh_problems(field, port, label):
    """
    Whether a mesh field is what the port carrying it declares.

    The lesson of the stage 2 review, applied from the start: two ports that
    agree about a frame prove nothing about the mesh that crosses between
    them. A point in a body's own frame is not the same place as that point in
    the world's, and a surface mesh is not a volume one. Only what both sides
    state is compared.
    """
    if port is None:
        return []
    out = []
    if port.frame is not None and field.mesh.frame != port.frame:
        out.append(f"{label} is declared in frame {port.frame!r}, and the mesh "
                   f"it carries is in {field.mesh.frame!r}. The same "
                   f"coordinates in two frames are two different places, so it "
                   f"is refused before anything reads it.")
    if port.support in ("body", "face") and field.mesh.support != port.support:
        out.append(f"{label} is declared on a {port.support}, and the mesh it "
                   f"carries covers a {field.mesh.support}.")
    return out


class MeshFieldRank(Rank):
    """
    Values on one mesh of a body: a `g4meshfield.MeshField`, carried whole.

    Everything a profile port guarantees, and one thing more. A reader may hold
    a mesh of its own - the one its solver works on - and a value arriving on a
    different mesh of the same body is carried onto it only by a mapping the
    wire names. Which method is a modelling choice with an error of its own, so
    it is stated rather than chosen; and whether values are summed across or
    interpolated follows from the field's kind, which `g4mapping` holds the
    stated constraint to.
    """

    name = "mesh_field"

    def default(self, port):
        return None

    def problems(self, value, label, port=None):
        if value is None:
            return []
        if not isinstance(value, _mesh_field_class()):
            return [f"{label} carries a mesh field, and a "
                    f"{type(value).__name__} is not one"]
        return value.problems(label) or _declared_mesh_problems(value, port,
                                                                label)

    def through(self, value, connection, target=None):
        if value is None:
            return None
        if connection.offset:
            raise SystemError(
                f"{connection}: a mesh field cannot cross a wire with an "
                f"offset. Adding a constant at every place of a total invents "
                f"that constant once per place.")
        if connection.scale != 1.0:
            value = value.scaled(connection.scale)
        if target is None or value.mesh.same(target):
            return value
        if connection.map is None:
            raise SystemError(
                f"{connection}: the values arrive on {value.mesh!r}, and "
                f"{connection.dst} holds its own {target!r}. Two meshes of one "
                f"body do not share their places, and carrying values between "
                f"them is a method with an error of its own, so the wire has "
                f"to name it: map='conservative:...' for an amount, "
                f"'consistent:...' for a value, 'scaled-consistent:...' for a "
                f"density whose integral has to hold.")
        import g4mapping
        try:
            return g4mapping.map_field(value, target, connection.map,
                                       label=str(connection))
        except g4mapping.MappingUnavailable as error:
            raise Unavailable(str(error)) from None
        except ValueError as error:
            raise SystemError(f"{connection}: {error}") from None

    def balance(self, value):
        transfer = getattr(value, "transfer", None)
        return None if not transfer else transfer.get("residual")

    def relax(self, old, new, weight, label="a mesh field"):
        if old is None or new is None:
            return new
        return mesh_field_step(old, new, weight, label)[0]

    def change(self, old, new, label="a mesh field"):
        """
        How far one iterate on a mesh moved from the last, as a fraction.

        A value - a temperature at each node - moves by its worst place, as a
        profile's does: a hot spot that moves is exactly what a coupling loop
        must not call settled. An amount - watts in each bin of a tally - moves
        by the part of it that moved, sum |new - old| over the larger of the
        two sums of sizes. Its worst bin is the bin with the fewest scores:
        on stage 5c's OpenMC tally, 1,280 bins at 2.4 million histories, the
        worst bin moved 5 to 9 per cent from one Monte Carlo run to the next
        where one watt in a hundred moved - both falling as 1/sqrt(N) - so a
        test on the worst bin measured the scatter of the emptiest bin, not
        the loop. What stops a moving hot spot hiding in this sum is the
        temperature it heats, a value on its own port, held to its worst node.

        The profile rank keeps its worst cell for amounts too: a profile's few
        cells each carry many scores, and nothing measured asks it to change.
        """
        if old is None and new is None:
            return 0.0
        if old is None or new is None:
            return 1.0
        # First, so that another mesh or another quantity is refused whatever
        # kind of field it is.
        worst = mesh_field_step(old, new, 1.0, label)[1]
        if new.kind != "total":
            return worst
        moved = math.fsum(abs(b - a) for a, b in zip(old.values, new.values))
        sizes = max(math.fsum(abs(a) for a in old.values),
                    math.fsum(abs(b) for b in new.values), 1e-300)
        return moved / sizes

    def pack(self, value):
        return None if value is None else _packed(value)

    def unpack(self, data):
        return None if data is None else _unpacked(data)


RANKS = {rank.name: rank for rank in (ScalarRank(), ProfileRank(),
                                      MeshFieldRank())}


def _declared_problems(field, port, label):
    """
    Whether a field is what the port carrying it declares.

    Two ports that agree about a direction prove nothing about the field that
    crosses between them: a producer can declare depth and send cells that run
    along a radius, and the reader would read them as a thickness. So the value
    is held to the declaration, not only the declarations to each other.

    Only what both sides state is compared. A port that declares no frame, or a
    field that does not say which way it runs, is not checked - which is how
    every port and field written before frames existed keeps working - but a
    direction stated by both has to be the same direction.
    """
    if (port is not None and port.frame is not None and field.axis is not None
            and field.axis != port.frame):
        return [f"{label} is declared to run along {port.frame!r}, and the "
                f"field it carries runs along {field.axis!r}. The same cells "
                f"read in two directions are two different answers, so it is "
                f"refused before anything reads it the wrong way."]
    return []


def _reduced(value, connection):
    """The one number a wire's named reduction makes of a profile.

    The field is checked first. A reduction is the one place a malformed field
    could disappear - cells in the wrong order, a missing measure, a NaN all
    make a maximum that looks like any other number - so it is refused here
    rather than reduced.
    """
    if not isinstance(value, (_field_class(), _mesh_field_class())):
        raise SystemError(
            f"{connection} reduces by {connection.reduce!r}, which needs a "
            f"profile or a mesh field, and a {type(value).__name__} arrived")
    trouble = value.problems(f"{connection.src}.{connection.src_port}")
    if trouble:
        raise SystemError("; ".join(trouble) + f", so {connection} will not "
                          f"reduce it by {connection.reduce!r}")
    import g4reduce
    try:
        return g4reduce.reduce(value, connection.reduce,
                               label=f"{connection.src}.{connection.src_port}")
    except ValueError as error:      # a field or a reduction says why itself
        if type(error).__name__ == "MappingUnavailable":
            raise Unavailable(str(error)) from None
        raise SystemError(f"{connection}: {error}") from None


class Param:
    """One editable setting on a block."""

    KINDS = ("float", "int", "bool", "choice", "text", "expr", "table", "species",
             "reactions", "path")

    __slots__ = ("name", "label", "kind", "default", "unit", "choices", "help",
                 "minimum", "maximum")

    def __init__(self, name, label=None, kind="float", default=0.0, unit="",
                 choices=None, help="", minimum=None, maximum=None):
        if kind not in self.KINDS:
            raise ValueError(f"unknown param kind {kind!r}")
        self.name = name
        self.label = label or name.replace("_", " ").capitalize()
        self.kind = kind
        self.default = default
        self.unit = unit
        self.choices = list(choices) if choices else []
        self.help = help
        self.minimum = minimum
        self.maximum = maximum

    def coerce(self, value):
        """Turn a GUI string (or anything else) into the right Python type."""
        if self.kind == "float":
            v = float(value)
            if self.minimum is not None and v < self.minimum:
                raise ValueError(f"{self.label} must be >= {self.minimum}")
            if self.maximum is not None and v > self.maximum:
                raise ValueError(f"{self.label} must be <= {self.maximum}")
            return v
        if self.kind == "int":
            v = int(float(value))
            if self.minimum is not None and v < self.minimum:
                raise ValueError(f"{self.label} must be >= {self.minimum}")
            if self.maximum is not None and v > self.maximum:
                raise ValueError(f"{self.label} must be <= {self.maximum}")
            return v
        if self.kind == "bool":
            if isinstance(value, str):
                return value.strip().lower() in ("1", "true", "yes", "on")
            return bool(value)
        if self.kind == "choice":
            v = str(value)
            if self.choices and v not in self.choices:
                raise ValueError(f"{self.label}: {v!r} is not one of "
                                 f"{', '.join(self.choices)}")
            return v
        return value


# ---------------------------------------------------------------------------
# Block base class
# ---------------------------------------------------------------------------

class Block:
    """
    One piece of physics.

    A subclass declares its ports and parameters, then implements whichever of
    the three behaviours it has:

      stateless    outputs(t, y, u) only - a gain, a rate law, a lookup
      continuous   state_names / initial_state / derivatives / outputs
      macro        is_macro() True and advance(t0, t1, u, ctx) - a black box
                   that steps itself, e.g. a Geant4 subprocess

    `u` is a dict of input name -> float, `y` is this block's own slice of the
    global state vector, never the whole thing.

    FEEDTHROUGH matters for scheduling: it lists the outputs whose value at time
    t depends on the inputs at time t. Getting it wrong does not corrupt results,
    but declaring feedthrough where there is none can invent an algebraic loop
    that is not really there, and the engine will refuse a scenario it could
    otherwise have run.
    """

    TYPE = "block"
    LABEL = "Block"
    CATEGORY = "General"
    DESCRIPTION = ""
    INPUTS = ()
    OUTPUTS = ()
    PARAMS = ()
    FEEDTHROUGH = "all"      # "all", "none", or a tuple of output names
    COLOR = None             # palette hint for the canvas; None = category colour

    def __init__(self, name, params=None):
        self.name = name
        self.params = {}
        for spec in self.param_specs():
            self.params[spec.name] = spec.default
        if params:
            self.set_params(params)
        self.notes = ""
        self.pos = (0.0, 0.0)    # canvas position, carried through save/load

    # -- declaration (override for blocks whose ports depend on parameters) ---
    def input_specs(self):
        return list(self.INPUTS)

    def output_specs(self):
        return list(self.OUTPUTS)

    def param_specs(self):
        return list(self.PARAMS)

    def input_names(self):
        return [p.name for p in self.input_specs()]

    def output_names(self):
        return [p.name for p in self.output_specs()]

    def input_spec(self, name):
        for p in self.input_specs():
            if p.name == name:
                return p
        return None

    def output_spec(self, name):
        for p in self.output_specs():
            if p.name == name:
                return p
        return None

    def input_mesh(self, name):
        """
        The mesh this block holds its values on, for a mesh-field input.

        None - the default - takes a mesh field on whatever mesh it arrives
        on. A block whose solver works on a mesh of its own says which, and a
        value arriving on any other mesh of the body is then carried onto it by
        the mapping its wire names, or refused if the wire names none.
        """
        return None

    # -- parameters ----------------------------------------------------------
    def set_params(self, values):
        specs = {s.name: s for s in self.param_specs()}
        for key, value in values.items():
            spec = specs.get(key)
            self.params[key] = spec.coerce(value) if spec else value

    def p(self, name, default=None):
        return self.params.get(name, default)

    # -- lifecycle -----------------------------------------------------------
    def configure(self):
        """
        Called once before a run, after parameters are final.

        Do parsing and precomputation here - compiling a reaction network,
        building a stoichiometry matrix, resolving a file path. Raise
        SystemError with a readable message if the parameters do not make sense;
        it is reported against this block by name.
        """

    def finish(self, ctx):
        """Called once after a run, successful or not. Release subprocesses."""

    # -- continuous behaviour ------------------------------------------------
    def state_names(self):
        """Names for this block's ODE state, in order. Empty means stateless."""
        return []

    def initial_state(self):
        return []

    def nonnegative_state_indices(self):
        """Local state indices whose accepted values must be nonnegative."""
        return []

    def next_discontinuity(self, t, t_end):
        """Next scheduled change in (t, t_end], or None. Never enumerate a train."""
        return None

    def derivatives(self, t, y, u):
        return []

    def jacobian_pattern(self):
        """
        Which of this block's own states each of its derivatives can depend on.

        None - the default - means any derivative may depend on any state,
        which is always safe. A block that knows better returns (rows, cols):
        two sequences of the same length, of local state indices, one pair for
        every derivative `rows[k]` that can move when state `cols[k]` does. The
        diagonal is implied, and inputs are not part of it - whatever arrives
        through a port is accounted for by the graph.

        This is what lets the stiff integrator build a Jacobian from a handful
        of evaluations instead of one per state, so it has to be a superset of
        the truth. Leaving a real dependency out does not make an answer wrong
        - the integrator's order does not rest on its Jacobian - but it can
        make a stiff run crawl, and every structured Jacobian is checked for
        exactly that before it is used.
        """
        return None

    # -- outputs -------------------------------------------------------------
    def outputs(self, t, y, u):
        """
        Return {output name: value}: a float for a scalar port, a `Field` for a
        profile port. A name left out reads as its port's default downstream -
        0.0 for a number, and nothing at all for a profile.
        """
        return {}

    # -- macro behaviour -----------------------------------------------------
    def is_macro(self):
        return False

    def is_initial(self):
        return False

    def initialize(self, t, u, ctx):
        return {}

    def is_post(self):
        return False

    def postprocess(self, t, u, ctx):
        return {}

    def advance(self, t0, t1, u, ctx):
        """
        Step a black box across a whole macro step with inputs held constant.

        Return a dict of outputs, held constant over [t0, t1). May be slow -
        this is where a Geant4 subprocess runs. Call ctx.log() to stream
        progress and check ctx.cancelled() to bail out early.
        """
        return {}

    def repeatable(self):
        """
        Whether this block can be given the same interval more than once.

        An implicit coupling solves one macro step repeatedly until the
        engines stop disagreeing with each other, which means calling
        `advance(t0, t1, ...)` several times for the same [t0, t1). That is
        only meaningful for a block that recomputes its answer from its
        inputs. A block that accumulates - a depletion carrying an inventory
        forward, a solver restarting from its own last written time - would
        advance several steps and report them as one, which is a wrong answer
        arrived at quietly.

        False for a macro block by default. A black box that steps itself is
        exactly the shape of thing that tends to hold state, so this is asked
        rather than assumed, and a block that can be iterated says so.

        Saying False is no longer the end of it. A block that carries state can
        still be iterated if it can be put back where the step found it - see
        `recoverable` below.
        """
        return not self.is_macro()

    # -- carrying state across a step ---------------------------------------
    #
    # `repeatable` is one way for a block to survive being asked twice: carry
    # nothing, recompute from the inputs, and the second answer is the first.
    # Plenty of real engines cannot work that way. A depletion holds an
    # inventory; a solver restarts from its own last written time; a surrogate
    # is fitted to the calls it has seen. Asking one of those twice used to be
    # refused outright, which meant the engines that most want implicit
    # coupling were the ones that could not have it.
    #
    # The other way is to be put back. A block that can hand over a copy of
    # everything it carries, and later be returned to exactly that, can be
    # asked as many times as a sweep needs: every attempt starts from the
    # state the step started from, and only the accepted one is kept.
    #
    #   checkpoint()          before the first attempt
    #   rewind(snapshot)      before every attempt after that
    #   restore(snapshot)     if the step is abandoned, and on a restart
    #   commit(t0, t1)        once, after the step is accepted
    #
    # The rule the whole thing rests on: no advance a block makes is kept
    # unless the step is committed. A sweep that is thrown away leaves no
    # trace - not in what it carries, not in the shared composition, not in
    # the counters that decide when it next runs.
    #
    # `rewind` and `restore` differ, and the difference is the whole reason a
    # sweep converges. What a block *carries* has to go back before every
    # attempt, so each one starts from the same physical state. What a block
    # last *answered* must not: that is the iterate, and a loop converges by
    # comparing each sweep against the one before it. Put the answer back too
    # and every sweep is measured against the start of the step instead, so a
    # field that is settling looks like a field that is still moving, and the
    # loop runs out of sweeps a hair away from its own fixed point.

    def carries_state(self):
        """Whether anything survives from one `advance` to the next."""
        return False

    def recoverable(self):
        """
        Whether an iterated step can put this block back and ask it again.

        Default: true for a block that carries nothing, because there is
        nothing to put back. A block that does carry something says so here
        only once `checkpoint` and `restore` between them cover all of it -
        the partial answer is the dangerous one, since what is missed is
        restored to whatever the abandoned sweep left it at.
        """
        return not self.carries_state()

    def checkpoint(self):
        """
        Everything this block carries, copied deeply enough to outlive the
        calls that follow. None means there is nothing to keep.
        """
        return None

    def restore(self, snapshot):
        """Put the block back exactly where `checkpoint` found it."""

    def rewind(self, snapshot):
        """
        Put back what this block carries, and leave its last answer alone.

        The default is `restore`, which is right for a block whose answer is
        recomputed from its inputs every call - there is nothing to leave
        alone. A block that holds its answer between calls, and whose answer
        a coupling loop is iterating on, overrides this.
        """
        self.restore(snapshot)

    def commit(self, t0, t1):
        """
        The step across [t0, t1) is accepted; what is carried now describes t1.

        Called once per accepted step, after the sweeps have finished. This is
        the only place a block's own clock is allowed to move.
        """

    def state_time(self):
        """
        The time the carried state actually describes, or None if it does not
        track one.

        A block that answers this is checked against the step boundary after
        every commit, which is what catches an engine that advanced twice and
        reported once.
        """
        return None

    def owns_composition(self):
        """
        The bodies whose matter this block advances, if any.

        Declared before the run so two engines that would both burn the same
        body are caught while it is still a wiring mistake, rather than at the
        second write, by which time the composition has been advanced twice
        and the first advance is gone.
        """
        return ()

    # -- introspection -------------------------------------------------------
    def feedthrough_outputs(self):
        if self.FEEDTHROUGH == "all":
            return set(self.output_names())
        if self.FEEDTHROUGH == "none":
            return set()
        return set(self.FEEDTHROUGH)

    def n_state(self):
        return len(self.state_names())

    def to_dict(self):
        return {"type": self.TYPE, "name": self.name, "params": dict(self.params),
                "pos": list(self.pos), "notes": self.notes}

    def __repr__(self):
        return f"<{type(self).__name__} {self.name!r}>"


# ---------------------------------------------------------------------------
# Block registry
#
# Blocks register themselves by TYPE so a scenario file can name a block type as
# a string. g4blocks imports this and decorates everything it defines.
# ---------------------------------------------------------------------------

_REGISTRY = {}


def register(cls):
    """Class decorator: make a Block type loadable from a scenario file."""
    if not issubclass(cls, Block):
        raise TypeError(f"{cls!r} is not a Block")
    if cls.TYPE in _REGISTRY and _REGISTRY[cls.TYPE] is not cls:
        raise ValueError(f"duplicate block type {cls.TYPE!r}")
    _REGISTRY[cls.TYPE] = cls
    return cls


def block_types():
    """All registered types, as {type: class}."""
    return dict(_REGISTRY)


def make_block(type_name, name, params=None):
    cls = _REGISTRY.get(type_name)
    if cls is None:
        raise SystemError(f"unknown block type {type_name!r}. Is g4blocks imported?")
    return cls(name, params)


def categories():
    """Registered blocks grouped by category, for building a palette."""
    out = {}
    for cls in _REGISTRY.values():
        out.setdefault(cls.CATEGORY, []).append(cls)
    for group in out.values():
        group.sort(key=lambda c: c.LABEL)
    return dict(sorted(out.items()))


# ---------------------------------------------------------------------------
# Connections
# ---------------------------------------------------------------------------

class Connection:
    """
    One wire. `scale` and `offset` apply on the wire itself: value*scale+offset.

    Unit conversion lives here rather than in a block because it is a property of
    the pairing, not of either end - grams per litre out of a chemistry block is
    the same signal whether the wall wants kg/m3 or not.
    """

    # The one other thing a wire may do, and only from a field to a number:
    # name the rule that makes one number of a distribution. `sum` for an
    # amount; `mean`, `max` or `min` for a value at a place; and for a field
    # that has places, `volume_mean`, `surface_mean(face)` and `probe(x, y, z)`
    # - the grammar is `g4reduce`'s, shared with a goal's `reduce`. Applied
    # first, and the scale and offset after, to the number it made. Stated
    # rather than chosen, because a pellet's average temperature and its peak
    # are answers to different questions.
    REDUCTIONS = ("sum", "mean", "max", "min", "volume_mean", "surface_mean",
                  "probe")

    # And one thing only a wire between two mesh fields may do: carry values
    # from the producer's mesh onto the reader's, where the two are different
    # meshes of one body. `map` is 'constraint:method' - see
    # `g4meshfield.parse_map` and `g4mapping`. Named, because the method is a
    # modelling choice with an error of its own and the constraint is a promise
    # about what the carry preserves.

    # And whether the system drew it rather than whoever built the model: a
    # profile wire beside a number whose two ends both have a shape - see
    # `System._wire_shapes`. Drawn again every time the model is checked and
    # never written into a saved file, so a file reads the same whether it was
    # saved before shapes had wires of their own or after.
    # And whether it is LAGGED (stage 9, M1-2d): a wire that says so carries the
    # answer its source last gave, one macro step late, taken once as the step
    # starts - `start` before the source has answered at all - and the order of
    # the step's calls does not wait on it. It is how a cycle of two engines is
    # made sequential by a stated lag, which explicit coupling asks for.
    __slots__ = ("src", "src_port", "dst", "dst_port", "scale", "offset",
                 "reduce", "map", "derived", "lag", "start")

    def __init__(self, src, src_port, dst, dst_port, scale=1.0, offset=0.0,
                 reduce=None, map=None, derived=False, lag=0, start=None):
        if reduce is not None:
            from g4reduce import ReductionError, parse as parse_reduction
            try:
                parse_reduction(reduce)
            except ReductionError as error:
                raise SystemError(f"a wire's reduce: {error}") from None
        if map is not None:
            from g4meshfield import MeshFieldError, parse_map
            try:
                parse_map(map)
            except MeshFieldError as error:
                raise SystemError(f"a wire's map: {error}") from None
        self.src = src
        self.src_port = src_port
        self.dst = dst
        self.dst_port = dst_port
        self.scale = float(scale)
        self.offset = float(offset)
        self.reduce = reduce
        self.map = map
        self.derived = bool(derived)
        self.lag = int(lag)
        self.start = start

    def apply(self, value):
        return value * self.scale + self.offset

    def to_dict(self):
        d = {"src": self.src, "src_port": self.src_port,
             "dst": self.dst, "dst_port": self.dst_port}
        if self.scale != 1.0:
            d["scale"] = self.scale
        if self.offset != 0.0:
            d["offset"] = self.offset
        if self.reduce is not None:
            d["reduce"] = self.reduce
        if self.map is not None:
            d["map"] = self.map
        if self.lag:
            d["lag"] = self.lag
            d["start"] = self.start
        return d

    def __repr__(self):
        return (f"<Connection {self.src}.{self.src_port} -> "
                f"{self.dst}.{self.dst_port}>")


# ---------------------------------------------------------------------------
# Run context: what a block can talk to while the clock is running
# ---------------------------------------------------------------------------

def _packed(value):
    """
    JSON for a checkpoint, tuple keys and all.

    A block's checkpoint is whatever that block carries, and plenty of it is
    keyed by (quantity, region) pairs or holds a Field. Between sweeps that
    never leaves memory and none of this is needed. A restart record is
    different: it is meant to be written to a file and read back next week, so
    it has to survive JSON exactly - not approximately, because a tuple key
    silently becoming the string "('heat', 'Core')" would reload into a
    surrogate that has never heard of that input and quietly refit itself.

    So the shapes JSON cannot hold are named rather than flattened, and
    `_unpacked` puts them back as they were.

    Only the types in `_PACKABLE` are named this way. A record is a file, and
    a file can have been edited or arrived from somewhere - so what it may ask
    to be rebuilt is a fixed list here rather than whatever module name it
    happens to contain.
    """
    if not _PACKABLE_LEARNED:
        _learn_packable()
    kind = _PACKABLE_BY_TYPE.get(type(value))
    if kind is not None:
        return {"~kind": kind, "~value": _packed(value.to_dict())}
    if isinstance(value, dict):
        if all(isinstance(key, str) for key in value):
            return {key: _packed(item) for key, item in value.items()}
        return {"~map": [[_packed(key), _packed(item)]
                         for key, item in value.items()]}
    if isinstance(value, tuple):
        return {"~tuple": [_packed(item) for item in value]}
    if isinstance(value, list):
        return [_packed(item) for item in value]
    return value


def _unpacked(value):
    """The inverse of `_packed`."""
    if isinstance(value, list):
        return [_unpacked(item) for item in value]
    if not isinstance(value, dict):
        return value
    if set(value) == {"~tuple"}:
        return tuple(_unpacked(item) for item in value["~tuple"])
    if set(value) == {"~map"}:
        out = {}
        for key, item in value["~map"]:
            key = _unpacked(key)
            out[tuple(key) if isinstance(key, list) else key] = _unpacked(item)
        return out
    if set(value) == {"~kind", "~value"}:
        built = _packable(value["~kind"])
        if built is None:
            raise SystemError(
                f"a restart record asks for a {value['~kind']!r} to be "
                f"rebuilt, which is not something a record may contain. Only "
                f"{', '.join(sorted(_PACKABLE))} are, and a record naming "
                f"anything else has been edited or was not written by this "
                f"app.")
        return built.from_dict(_unpacked(value["~value"]))
    return {key: _unpacked(item) for key, item in value.items()}


# The only non-JSON types a restart record may name. Kept as strings and
# resolved on use, because g4engine imports this module and cannot be imported
# from it at the top.
_PACKABLE = {"g4engine.Field", "g4meshfield.MeshField"}
_PACKABLE_BY_TYPE = {}
_PACKABLE_LEARNED = False


def _packable(kind):
    """The class behind a name in `_PACKABLE`, or None if it is not one."""
    if kind not in _PACKABLE:
        return None
    module, _, name = kind.rpartition(".")
    import importlib
    built = getattr(importlib.import_module(module), name)
    _PACKABLE_BY_TYPE[built] = kind
    return built


def _learn_packable():
    """
    Fill the type lookup once, so `_packed` does not import per value.

    Late rather than at import, because `g4engine` imports this module and
    cannot be imported from it at the top. A name that will not resolve is
    left out rather than raised on: `_packed` then treats such a value as
    ordinary data and JSON refuses it by itself, which is a clearer failure
    than an import error from a helper.
    """
    global _PACKABLE_LEARNED
    for kind in _PACKABLE:
        try:
            _packable(kind)
        except Exception:
            pass
    _PACKABLE_LEARNED = True


class MaterialState:
    """
    What every participant agrees the matter in each body currently is.

    A depletion carries nuclide densities from one of its own calls to the
    next, privately. That is enough for it to burn correctly and not enough
    for anybody else: a transport run, a property lookup or a chemistry step
    goes on reading the composition the study was written with, while the
    fuel changes underneath it. Two engines then describe the same body
    differently and neither is wrong about its own arithmetic.

    So an inventory is published here instead, with the time it describes and
    the name of the block that owns it, and read from here by anyone who needs
    to know what a body is made of now.

    Two rules make it worth having rather than merely convenient.

    One writer per body. Two engines that both advance the composition of the
    same body are advancing it twice, and the second write would look like an
    update rather than the duplication it is. The claim is made before the run
    and the collision is refused there, where it can still be fixed.

    Nothing is agreed until the step is. Everything written here is part of
    what a rejected sweep puts back, so a composition never describes an
    attempt that was thrown away.
    """

    def __init__(self):
        self._by_region = {}      # region -> composition dict
        self._at = {}             # region -> the time that composition is for
        self._owner = {}          # region -> the block that publishes it
        self._claims = {}         # region -> the block that claimed it

    # -- before the run ------------------------------------------------------
    def claim(self, block, regions):
        """Register one block as the writer for these bodies."""
        for region in regions:
            held = self._claims.get(region)
            if held is not None and held != block:
                raise SystemError(
                    f"{block} and {held} both advance the composition of "
                    f"{region}. Two engines burning the same body advance it "
                    f"twice per step, and the second write would look like an "
                    f"ordinary update. Give each body one owner - the other "
                    f"engine can read the composition instead of writing it.")
            self._claims[region] = block

    def owner_of(self, region):
        return self._claims.get(region)

    # -- during the run ------------------------------------------------------
    def update(self, block, t, regions):
        """
        Publish what `block` says these bodies are made of, as of time `t`.

        `regions` is {region: composition}, where a composition is whatever
        the engine reports - `atom_densities` today, and whatever a later
        engine needs beside it. Kept as given, because converting it here
        would make this the place that decides what a composition is, and it
        is not.
        """
        for region, composition in regions.items():
            held = self._claims.get(region)
            if held is not None and held != block:
                raise SystemError(
                    f"{block} published the composition of {region}, which "
                    f"{held} owns. A body's matter is advanced by one engine "
                    f"or the answer counts the same burn twice.")
            self._claims.setdefault(region, block)
            self._by_region[region] = dict(composition)
            self._at[region] = float(t)
            self._owner[region] = block

    def composition(self, region):
        """What this body is made of now, or None if nobody has said."""
        found = self._by_region.get(region)
        return dict(found) if found is not None else None

    def as_of(self, region):
        """The time the composition for this body describes."""
        return self._at.get(region)

    def published_by(self, region):
        return self._owner.get(region)

    def regions(self):
        return sorted(self._by_region)

    def summary(self):
        """One line per body, for a result to carry out of the run."""
        lines = []
        for region in self.regions():
            composition = self._by_region[region]
            densities = composition.get("atom_densities") or {}
            lines.append(
                f"{region}: {len(densities)} nuclides from "
                f"{self._owner.get(region, 'somewhere')}, as of "
                f"t = {self._at.get(region, float('nan')):g} s")
        return lines

    # -- putting it back -----------------------------------------------------
    def checkpoint(self):
        return ({r: dict(c) for r, c in self._by_region.items()},
                dict(self._at), dict(self._owner))

    def restore(self, snapshot):
        by_region, at, owner = snapshot
        self._by_region = {r: dict(c) for r, c in by_region.items()}
        self._at = dict(at)
        self._owner = dict(owner)



class RunContext:
    """Logging, cancellation and scratch space handed to blocks during a run."""

    def __init__(self, log=None, cancel=None, workdir=None, materials=None):
        self._log = log
        self._cancel = cancel
        self.workdir = workdir
        self.scratch = {}        # blocks may stash anything here
        # What the bodies are made of, shared between every block in the run.
        # A block that changes a composition publishes it here; a block that
        # depends on one reads it here, rather than from the study's own
        # starting values, which stop being true the moment anything burns.
        self.materials = materials if materials is not None else MaterialState()
        self.t = 0.0
        self.step = 0

    def log(self, message):
        if self._log:
            self._log(str(message))

    def cancelled(self):
        return bool(self._cancel and self._cancel())

    def check_cancel(self):
        if self.cancelled():
            raise Cancelled()


# ---------------------------------------------------------------------------
# Results
# ---------------------------------------------------------------------------

def crossing_time(t0, v0, t1, v1, limit):
    """When the line from (t0, v0) to (t1, v1) meets `limit`: the one
    interpolation of a crossing between two samples, which a lifetime's first
    crossing (`g4studytypes.crossing`) and a time above a limit both use."""
    if v1 == v0:
        return t1
    part = (limit - v0) / (v1 - v0)
    if not 0.0 <= part <= 1.0:          # not between them, or not a number
        return t1
    return t0 + part * (t1 - t0)


def time_above(times, values, limit):
    """
    How long a sampled quantity stood strictly above `limit`, taking it as
    the line between each pair of samples - so a crossing is placed between
    them, not at the next sample. From the first sample to the last, and
    nothing after it; a peak that rises and falls between two samples is not
    seen, the limit of every sampled quantity here (roadmap stage 7: it used
    to count each whole interval by its first sample).
    """
    total = 0.0
    pairs = list(zip(times, values))
    for (t0, v0), (t1, v1) in zip(pairs, pairs[1:]):
        above0, above1 = v0 > limit, v1 > limit
        if above0 and above1:
            total += t1 - t0
        elif above0 or above1:
            when = crossing_time(t0, v0, t1, v1, limit)
            total += (t1 - when) if above1 else (when - t0)
    return total


class Result:
    """
    Recorded time histories, plus what the run itself did.

    Signal names are "block.port" for outputs and "block:state" for states, so
    the two namespaces cannot collide.
    """

    def __init__(self, names):
        self.names = list(names)
        self.t = []
        self.data = {n: [] for n in self.names}
        self.messages = []
        self.wall_time = 0.0
        self.steps = 0
        self.rejected = 0
        self.cancelled = False
        self.stiff_warning = False
        self.invalid_signals = set()
        # name -> how many of its first samples were recorded before it had a
        # value at all: an engine before its first call, a reduction of its
        # field, a transfer into an engine not yet asked. Recorded as they
        # always were - the placeholder a port holds, or NaN where nothing is
        # held - and read by no goal (`g4studytypes.answered`, stage 7).
        self.waiting = {}
        # signal -> why it is not recorded: a number a method names but does
        # not write in a body - a yield margin nothing gives a yield strength
        # for - said where the signal would be (stage 7b, M0c; Gate's
        # condition: a withheld signal with no sentence is a silent zero).
        self.withheld = {}
        # name -> the time of the answer its last samples hold, where that is
        # before the last sample: a per_step engine's, and what is read from
        # it. A goal's time above a limit counts up to it and no further
        # (`g4studytypes.answered_span`, stage 7).
        self.held = {}
        # A reduction's number -> the recorded field it was taken of
        # (`<block>.<port>` in `fields`), from the model's own wires: what the
        # account reads to say how far a field stays near its extreme (stage
        # 7, milestone 2's review, H3). Not a signal.
        self.read_from = {}
        self.solver_settings = {}
        # block name -> {what: which version}. What actually produced the
        # numbers - the solver, its build, the data library it read. Recorded
        # rather than declared, because a study names the engine it wants and
        # only the engine knows which build answered.
        self.provenance = {}
        # (quantity, region) -> one standard deviation, in the value's own
        # units, as the engine that computed it reported. A Monte Carlo answer
        # without its noise is a number with an unstated number of significant
        # figures, and refining a mesh underneath it buys nothing.
        self.noise = {}
        # signal name -> the worst |residual| it reached over the run, for
        # every quantity the catalog declares to be a conservation residual.
        # A converged answer whose interface balance is open is converged onto
        # the wrong thing, so the two are reported together or not at all.
        self.balances = {}
        # One entry per coupling boundary: (t, sweeps, residual left). A
        # coupled answer without its residual is an assertion, not a result.
        self.coupling = []
        # block name -> one entry per coupling window of a coupled solve an
        # engine ran itself (two participants preCICE couples, stage 7b, M2):
        # its time, iterations, whether it converged, the convergence measure
        # at each iteration, and the interface's heat on each side - with each
        # side's temperature and heat flux at its places every so many windows.
        # `coupling` above is this model's own loop; this is the engine's.
        self.windows = {}
        # Every answer of a conservation residual an engine gave, in the
        # order it was given: (t, n, signal, value), n counting that
        # residual's answers within the step. A residual is not an iterate -
        # it is left out of a loop's convergence test and never blended - so
        # this is where one that drifts from sweep to sweep, or is large, can
        # still be seen. A step abandoned part way keeps its entries.
        self.sweep_balances = []
        # signal name -> [(time, Field)]. Recorded beside the scalars, so a
        # body solved as a profile can still be asked where and for how long.
        self.fields = {}
        # Where the run got to, in enough detail to carry on from: the state
        # vector, the held engine responses, every carried inventory and the
        # shared compositions. Written for every run that reached a first
        # accepted step, including a cancelled one - which is the case it is
        # most worth having, since that is the run somebody wants to resume.
        self.restart = None
        # How the stiff integrator built its Jacobians: on the model's declared
        # structure or one state at a time, what one cost in evaluations of the
        # model, and when - if ever - a declared structure was found wrong.
        self.jacobian = {}

    def note_coupling(self, t, iterations, residual):
        self.coupling.append((t, iterations, residual))

    def coupling_effort(self):
        """(worst sweeps, worst residual left) over the whole run."""
        if not self.coupling:
            return 0, 0.0
        return (max(c[1] for c in self.coupling),
                max(c[2] for c in self.coupling))

    def record_fields(self, t, shapes):
        for name, field in shapes.items():
            self.fields.setdefault(name, []).append((t, field))

    def field_names(self):
        return sorted(self.fields)

    def field_series(self, name):
        """[(time, Field)] for a signal that was solved as a distribution."""
        if name not in self.fields:
            raise KeyError(f"no field {name!r}. Available: "
                           f"{', '.join(self.field_names()[:20]) or '(none)'}")
        return self.fields[name]

    def field_at(self, name, t_query):
        """The distribution recorded nearest a time."""
        series = self.field_series(name)
        return min(series, key=lambda pair: abs(pair[0] - t_query))[1]

    def hottest(self, name):
        """(time, where, value) where this field reached its largest value.

        On a profile, where is the centre of the cell, in the body's own
        0-to-1 coordinate. On a mesh it is a `g4meshfield.Place` - a point or
        a cell of the mesh's own, in its coordinates, with how many locations
        held the value exactly (roadmap stage 7; this refused a mesh field
        before). The time is the first sample that reached it.
        """
        import g4meshfield
        best = None
        for t, field in self.field_series(name):
            if hasattr(field, "mesh"):
                place = g4meshfield.extreme(field, "max")
                if best is None or place.value > best[2]:
                    best = (t, place, place.value)
                continue
            widths = field.widths()
            for index, value in enumerate(field.values):
                if best is None or value > best[2]:
                    centre = field.edges[index] + widths[index] / 2.0
                    best = (t, centre, value)
        return best

    def fraction_above(self, name, threshold, t_query=None):
        """How much of the body is strictly over a limit, by volume fraction.

        On a profile, weighted by each cell's own measure where the field
        carries them, so it is a genuine volume fraction for a pellet and not
        merely the share of its radius; without measures, the share of the
        coordinate. On a mesh, `g4meshfield.over`'s share - each cell counted
        whole by its value, the mean of its corners for a field at points -
        whose bracket `over` gives beside it (roadmap stage 7: this counted a
        mesh field's points by lumped shares, zipped a tensor's six numbers
        against one weight each, and compared an amount per cell with a
        limit, all without a word).
        """
        import g4meshfield
        field = (self.field_at(name, t_query) if t_query is not None
                 else self.field_series(name)[-1][1])
        if hasattr(field, "mesh"):
            measure, _low, _high, whole = g4meshfield.over(field, threshold)
            return measure / whole
        weights = field.weights()
        over = math.fsum(w for v, w in zip(field.values, weights) if v > threshold)
        return over / math.fsum(weights)

    def time_above(self, name, threshold):
        """How long any part of the body stood strictly over a limit, in
        seconds: the field's largest value at each sample, as a line between
        samples (`time_above`, the module's). A peak inside one interval is
        not seen; nothing after the last sample is counted (roadmap stage 7:
        this counted each whole interval by its first sample, and read a
        tensor by its largest component)."""
        import g4meshfield
        series = self.field_series(name)
        peaks = [g4meshfield.extreme(field, "max").value if hasattr(field, "mesh")
                 else max(field.values) for _t, field in series]
        return time_above([t for t, _field in series], peaks, threshold)

    def record(self, t, values, pending=()):
        """One sample. A name in `pending` has no value yet and is not one
        that failed: a transfer into an engine not yet asked, which nothing has
        carried anything across."""
        self.t.append(t)
        for n in self.names:
            value = values.get(n, float("nan"))
            self.data[n].append(value)
            if n in pending:
                if self.waiting.get(n, 0) == len(self.data[n]) - 1:
                    self.waiting[n] = len(self.data[n])
                continue
            if not isinstance(value, (int, float)) or not math.isfinite(value):
                self.invalid_signals.add(n)

    def series(self, name):
        if name not in self.data:
            raise KeyError(f"no signal {name!r}. Available: "
                           f"{', '.join(sorted(self.data)[:20])}")
        return self.data[name]

    def final(self, name):
        s = self.series(name)
        return s[-1] if s else float("nan")

    def maximum(self, name):
        s = [v for v in self.series(name) if not math.isnan(v)]
        return max(s) if s else float("nan")

    def minimum(self, name):
        s = [v for v in self.series(name) if not math.isnan(v)]
        return min(s) if s else float("nan")

    def at(self, name, t_query):
        """Linear interpolation of one signal at an arbitrary time."""
        s = self.series(name)
        if not self.t:
            return float("nan")
        if t_query <= self.t[0]:
            return s[0]
        if t_query >= self.t[-1]:
            return s[-1]
        lo, hi = 0, len(self.t) - 1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if self.t[mid] <= t_query:
                lo = mid
            else:
                hi = mid
        span = self.t[hi] - self.t[lo]
        if span <= 0:
            return s[lo]
        f = (t_query - self.t[lo]) / span
        return s[lo] + f * (s[hi] - s[lo])

    def write_csv(self, path, names=None):
        cols = list(names) if names else self.names
        with open(path, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["time_s"] + cols)
            for i, t in enumerate(self.t):
                w.writerow([f"{t:.10g}"] +
                           [f"{self.data[c][i]:.10g}" for c in cols])
        return path

    def summary(self):
        lines = []
        if self.t:
            lines.append(f"{len(self.t)} samples over "
                         f"{self.t[-1] - self.t[0]:.6g} s")
        else:
            lines.append("no samples recorded")
        lines.append(f"{self.steps} accepted steps, {self.rejected} rejected")
        lines.append(f"{self.wall_time:.2f} s wall time")
        if self.cancelled:
            lines.append("run was cancelled before the end time")
        if self.invalid_signals:
            lines.append("Undefined/non-finite reported quantities: " +
                         ", ".join(sorted(self.invalid_signals)))
        for signal in sorted(self.withheld):
            lines.append(f"{signal} withheld: {self.withheld[signal]}")
        if self.stiff_warning:
            lines.append("the step size collapsed repeatedly - this system looks "
                         "stiff, try the ros2 integrator")
        return lines


# ---------------------------------------------------------------------------
# Small dense linear algebra, kept for the surrogate's normal equations.
#
# This used to carry the stiff integrator's linear solves as well, on the
# grounds that state vectors were tens to a few hundred long and an array
# library would not pay for itself. Profiling a 320-cell stack put more time in
# the pivot search below than in the physics, and a 10,000-cell one could not
# have been asked at all, so the integrator factorises with SciPy now. A
# surrogate fit is a handful of unknowns and is left exactly as it was.
# ---------------------------------------------------------------------------

def lu_decompose(a):
    """In-place LU with partial pivoting. Returns (lu, perm)."""
    n = len(a)
    perm = list(range(n))
    for k in range(n):
        pivot_row = max(range(k, n), key=lambda i: abs(a[i][k]))
        if abs(a[pivot_row][k]) < 1e-300:
            raise ConvergenceError("singular matrix in the implicit solve")
        if pivot_row != k:
            a[k], a[pivot_row] = a[pivot_row], a[k]
            perm[k], perm[pivot_row] = perm[pivot_row], perm[k]
        pivot = a[k][k]
        for i in range(k + 1, n):
            factor = a[i][k] / pivot
            a[i][k] = factor
            if factor:
                row_i, row_k = a[i], a[k]
                for j in range(k + 1, n):
                    row_i[j] -= factor * row_k[j]
    return a, perm


def lu_solve(lu, perm, b):
    n = len(lu)
    x = [b[perm[i]] for i in range(n)]
    for i in range(1, n):                      # forward substitution
        s = x[i]
        row = lu[i]
        for j in range(i):
            s -= row[j] * x[j]
        x[i] = s
    for i in range(n - 1, -1, -1):             # back substitution
        s = x[i]
        row = lu[i]
        for j in range(i + 1, n):
            s -= row[j] * x[j]
        x[i] = s / row[i]
    return x


def colour_columns(indptr, indices, n):
    """
    Group the columns of a sparse structure so that no two in a group share a
    row.

    Curtis, Powell and Reid's observation: if no derivative depends on two
    states in the same group, perturbing the whole group at once and taking one
    difference gives every entry of every column in it, because each row that
    moved moved for exactly one reason. Greedy and in column order, which keeps
    it deterministic - the same model always gets the same groups, and so the
    same Jacobian to the last bit.

    `indptr` and `indices` are compressed columns, as plain lists: the rows of
    column j are `indices[indptr[j]:indptr[j + 1]]`.
    """
    by_row = [[] for _ in range(n)]
    for j in range(n):
        for i in indices[indptr[j]:indptr[j + 1]]:
            by_row[i].append(j)
    colours = [-1] * n
    for j in range(n):
        taken = set()
        for i in indices[indptr[j]:indptr[j + 1]]:
            for k in by_row[i]:
                if colours[k] >= 0:
                    taken.add(colours[k])
        colour = 0
        while colour in taken:
            colour += 1
        colours[j] = colour
    return colours


class JacobianStructure:
    """
    Which derivative can move when which state does, for one run of a system.

    Written down once per run, from what the blocks declare about themselves
    and how they are wired, and used for every Jacobian the stiff integrator
    asks for: states that share no derivative are perturbed together, and each
    difference is written straight into the entries it can have produced.
    """

    # A structured Jacobian is checked along one direction that mixes every
    # state. A row that disagrees with it by more than this fraction of its own
    # size is taken to depend on something the structure left out. Finite
    # differences agree to about the square root of machine precision, so this
    # is loose by five decades on purpose: it is looking for a coupling strong
    # enough to change what the implicit solve does, not for truncation error.
    MISMATCH = 1e-3

    def __init__(self, n, rows, cols, owners=()):
        everything = np.arange(n, dtype=np.int64)
        rows = np.concatenate([np.asarray(rows, dtype=np.int64), everything])
        cols = np.concatenate([np.asarray(cols, dtype=np.int64), everything])
        pattern = csc_matrix((np.ones(len(rows)), (rows, cols)), shape=(n, n))
        pattern.sum_duplicates()
        pattern.sort_indices()
        self.n = n
        self.owners = tuple(owners)
        self.indptr = pattern.indptr
        self.indices = pattern.indices
        self.nnz = int(pattern.nnz)
        colours = np.array(colour_columns(self.indptr.tolist(),
                                          self.indices.tolist(), n),
                           dtype=np.int64)
        self.groups = int(colours.max()) + 1 if n else 0
        column_of = np.repeat(everything, np.diff(self.indptr))
        # Every column holds its own diagonal, so these come out in column
        # order: the slot of W's (j, j) entry is diagonal[j].
        self.diagonal = np.flatnonzero(self.indices == column_of)
        slot_colour = colours[column_of]
        slot_order = np.argsort(slot_colour, kind="stable")
        slot_bounds = np.searchsorted(slot_colour[slot_order],
                                      np.arange(self.groups + 1))
        state_order = np.argsort(colours, kind="stable")
        state_bounds = np.searchsorted(colours[state_order],
                                       np.arange(self.groups + 1))
        self._groups = []
        for colour in range(self.groups):
            slots = slot_order[slot_bounds[colour]:slot_bounds[colour + 1]]
            self._groups.append(
                (state_order[state_bounds[colour]:state_bounds[colour + 1]],
                 slots, self.indices[slots], column_of[slots]))
        self._row_count = np.bincount(self.indices, minlength=n)
        # The probe direction: every state moved by its own perturbation, by a
        # different fraction and either way. Fixed rather than random, so two
        # runs of one model make the same decision about it; varied rather than
        # uniform, because a missing entry hides behind a neighbour that moved
        # by exactly the same amount.
        mix = np.random.default_rng(20260914)
        self._mix = mix.uniform(0.5, 1.0, n) * mix.choice((-1.0, 1.0), n)

    def build(self, system, t, y, order, loop, held, f0, delta):
        """One Jacobian, at one evaluation of the model per group of states."""
        data = np.empty(self.nnz)
        for members, slots, rows, cols in self._groups:
            moved = y.copy()
            moved[members] = y[members] + delta[members]
            taken = moved - y
            fp = system._rhs(t, moved, order, loop, held)
            data[slots] = (fp[rows] - f0[rows]) / taken[cols]
        jacobian = csc_matrix((data, self.indices, self.indptr),
                              shape=(self.n, self.n))
        jacobian.diagonal_slots = self.diagonal
        return jacobian

    def check(self, system, t, y, order, loop, held, f0, delta, jacobian):
        """
        Whether a Jacobian predicts the model along a direction it was not
        built from. None if it does; otherwise (row, the change the model
        made, the change the Jacobian predicted) for the row that is worst.
        """
        moved = y + delta * self._mix
        direction = moved - y
        fp = system._rhs(t, moved, order, loop, held)
        taken = fp - f0
        predicted = jacobian @ direction
        eps = np.finfo(float).eps
        # Rounding: every entry in a row carries some, and so does the
        # difference itself.
        floor = (8.0 + self._row_count) * 4.0 * eps * (np.abs(fp) + np.abs(f0))
        allowed = self.MISMATCH * (np.abs(taken) + np.abs(predicted)) + floor
        miss = np.abs(taken - predicted)
        wrong = miss > allowed
        if not wrong.any():
            return None
        excess = np.where(wrong, miss / np.maximum(allowed, np.finfo(float).tiny),
                          0.0)
        row = int(np.argmax(excess))
        return row, float(taken[row]), float(predicted[row])


# ---------------------------------------------------------------------------
# The system
# ---------------------------------------------------------------------------

class System:
    """
    A graph of blocks plus the scheduler that advances it.

    Build it, check it, run it:

        sim = System("cooling loop")
        sim.add(block_a); sim.add(block_b)
        sim.connect("block_a", "T", "block_b", "T_in")
        result = sim.run(t_end=100.0, dt=0.5)
    """

    def __init__(self, name="Untitled system"):
        self.name = name
        self.description = ""
        self.blocks = {}
        self.connections = []
        # What the bodies are made of, as the run currently understands it.
        # Lives on the system rather than the run context so it survives
        # between runs of the same model for inspection, and is emptied at the
        # start of every run so the second run of a study is the first one.
        self.materials = MaterialState()
        self.solver = {
            "integrator": "rk45",
            "dt": 1.0,             # macro step: the reporting and hold interval
            "t_start": 0.0,
            "t_end": 100.0,
            "rtol": 1e-6,
            "atol": 1e-9,
            "atol_by_state": {},   # exact block:state names; other states use atol
            "max_step": None,      # continuous integration step, seconds
            "min_step": None,      # failure floor, never permission to violate error
            "substeps": 4,         # rk4 only
            # ros2 only: how many accepted steps one Jacobian may serve before
            # it is rebuilt. 0 rebuilds every step, which is what this did
            # before and costs about seven times as much.
            "jacobian_age": 25,
            # ros2 only: build each Jacobian on the structure the blocks
            # declare ("auto"), or one state at a time ("dense"). The answer
            # does not depend on it; the cost of a Jacobian does.
            "jacobian": "auto",
            "max_substeps": 100000,
            "loop_tol": 1e-9,
            "loop_iters": 200,
            "loop_damping": 1.0,
            # How external engines are coupled to each other across a macro
            # step. "explicit" calls each one once in dependency order, which
            # is what a loosely coupled run is and cannot represent a feedback
            # loop between two engines at all. "picard" repeats the step until
            # they agree, which is what makes neutronics against thermal
            # hydraulics - or any two-way exchange - a solvable problem here.
            "coupling": "explicit",
            "coupling_tol": 1e-4,     # relative, on the exchanged values
            "coupling_iters": 20,
            "coupling_relax": 1.0,    # <1 damps, >1 over-relaxes
            # Where in the macro step the engines are asked. "start" holds
            # their answer across the interval, which lags by a step. "end"
            # re-solves the step until their answer and the state it reaches
            # agree, which costs a sweep's worth of every engine each time.
            "coupling_time": "start",
        }

    # -- construction --------------------------------------------------------
    def add(self, block):
        if block.name in self.blocks:
            raise SystemError(f"there is already a block called {block.name!r}")
        self.blocks[block.name] = block
        return block

    def remove(self, name):
        self.blocks.pop(name, None)
        self.connections = [c for c in self.connections
                            if c.src != name and c.dst != name]

    def rename(self, old, new):
        if old not in self.blocks:
            raise SystemError(f"no block called {old!r}")
        if new in self.blocks:
            raise SystemError(f"there is already a block called {new!r}")
        block = self.blocks.pop(old)
        block.name = new
        self.blocks[new] = block
        for c in self.connections:
            if c.src == old:
                c.src = new
            if c.dst == old:
                c.dst = new

    def connect(self, src, src_port, dst, dst_port, scale=1.0, offset=0.0,
                reduce=None, map=None, lag=0, start=None):
        """
        Wire one output to one input.

        An input takes at most one wire - fan-in is a Sum block, explicitly, so
        that what is being added is visible on the canvas rather than implied.
        Outputs fan out freely.
        """
        for owner, port, kind in ((src, src_port, "output"), (dst, dst_port, "input")):
            block = self.blocks.get(owner)
            if block is None:
                raise SystemError(f"no block called {owner!r}")
            names = block.output_names() if kind == "output" else block.input_names()
            if port not in names:
                raise SystemError(
                    f"{owner!r} has no {kind} called {port!r}. It has: "
                    f"{', '.join(names) or '(none)'}")
        if src == dst:
            raise SystemError(f"{src!r} cannot be wired to itself; put a block "
                              "with state (an integrator, a lag) in the loop")
        existing = self.connection_into(dst, dst_port)
        if existing:
            raise SystemError(
                f"{dst}.{dst_port} is already driven by "
                f"{existing.src}.{existing.src_port}. Disconnect it first, or "
                "combine the two signals with a Sum block.")
        conn = Connection(src, src_port, dst, dst_port, scale, offset, reduce,
                          map, lag=lag, start=start)
        self.connections.append(conn)
        return conn

    def disconnect(self, dst, dst_port):
        before = len(self.connections)
        self.connections = [c for c in self.connections
                            if not (c.dst == dst and c.dst_port == dst_port)]
        return len(self.connections) != before

    def connection_into(self, dst, dst_port):
        for c in self.connections:
            if c.dst == dst and c.dst_port == dst_port:
                return c
        return None

    def signal_names(self):
        """Every recordable signal: outputs as block.port, states as block:state."""
        names = []
        for name in sorted(self.blocks):
            block = self.blocks[name]
            # A profile is recorded as a field, under the same kind of name,
            # rather than as a series of numbers it does not have.
            names += [f"{name}.{p.name}" for p in block.output_specs()
                      if p.rank == "scalar"]
            names += [f"{name}:{s}" for s in block.state_names()]
        return names

    # -- checking ------------------------------------------------------------
    def validate(self):
        """Return a list of human-readable problems. Empty means runnable."""
        problems = []
        if not self.blocks:
            problems.append("The system is empty - add at least one block.")

        for name in sorted(self.blocks):
            block = self.blocks[name]
            try:
                block.configure()
            except Unavailable as e:
                # Marked by this method from the exception's type, never by
                # matching text a block wrote, so a block cannot land in this
                # class by starting a sentence with the wrong word.
                problems.append(f"UNAVAILABLE {name}: {e}")
            except SystemError as e:
                problems.append(f"{name}: {e}")
            except Exception as e:            # a block's own bug, not the user's
                problems.append(f"{name}: {type(e).__name__}: {e}")

            for spec in block.input_specs():
                if spec.required and not self.connection_into(name, spec.name):
                    problems.append(
                        f"{name}.{spec.name} must be connected "
                        f"(it carries {spec.quantity} and has no sensible default).")

        # After configuring, because a block's ports - a model's profiles, an
        # engine's shapes - are only known once it is configured; and before
        # the wires are checked, so the ones drawn here are checked with the
        # rest.
        self._wire_shapes()
        for c in self.connections:
            src = self.blocks.get(c.src)
            dst = self.blocks.get(c.dst)
            if src is None or dst is None:
                problems.append(f"{c} refers to a block that no longer exists.")
                continue
            sp, dp = src.output_spec(c.src_port), dst.input_spec(c.dst_port)
            if sp is None or dp is None:
                problems.append(f"{c} refers to a port that no longer exists.")
                continue
            shape = self._shape_problems(c, sp, dp)
            if shape:
                problems.extend(shape)
                continue
            # A quantity mismatch is a warning, not an error: a scale factor on
            # the wire is a legitimate way to convert, and "signal" means the
            # port is deliberately untyped.
            if (sp.quantity != dp.quantity and "signal" not in
                    (sp.quantity, dp.quantity)):
                problems.append(
                    f"WARNING {c.src}.{c.src_port} carries {sp.quantity} "
                    f"[{sp.unit}] but {c.dst}.{c.dst_port} expects "
                    f"{dp.quantity} [{dp.unit}].")
            elif sp.unit != dp.unit and c.scale == 1.0 and sp.unit and dp.unit:
                problems.append(
                    f"WARNING {c.src}.{c.src_port} is in {sp.unit} but "
                    f"{c.dst}.{c.dst_port} expects {dp.unit}, and the wire has no "
                    "scale factor.")

        # A wire that carries values between two meshes needs the mapper, and
        # a machine without it has to hear so now - by name, before anything
        # runs - rather than at the first carry, which comes after the first
        # engine has already spent its minutes.
        mapped = [c for c in self.connections if c.map is not None]
        if mapped:
            import g4mapping
            usable, why = g4mapping.available()
            if not usable:
                for c in mapped:
                    problems.append(
                        f"UNAVAILABLE {c}: it carries values between two meshes "
                        f"by {c.map!r}, which preCICE does, and preCICE is not "
                        f"reachable here: {why}")

        try:
            self._schedule()
        except SystemError as e:
            problems.append(str(e))
        return problems

    @staticmethod
    def _shape_problems(c, sp, dp):
        """
        Whether what leaves one end of a wire is the shape the other end takes.

        Refusals, not warnings. A number arriving where a profile is expected,
        or a profile where one number is, can only be made to fit by inventing
        a rule - spread it evenly, average it - and a rule nobody stated is a
        silent reduction wearing a wire.
        """
        wire = f"{c.src}.{c.src_port} -> {c.dst}.{c.dst_port}"
        if c.map is not None and (sp.rank, dp.rank) != ("mesh_field",
                                                        "mesh_field"):
            return [f"{wire} names map={c.map!r}. A map carries values from "
                    f"one mesh of a body onto another, and this wire runs from "
                    f"a {sp.rank} to a {dp.rank}. Remove it."]
        if {sp.rank, dp.rank} == {"profile", "mesh_field"}:
            return [f"{wire}: {c.src}.{c.src_port} carries a {sp.rank} and "
                    f"{c.dst}.{c.dst_port} takes a {dp.rank}. A profile is "
                    f"cells along one line through a body and a mesh field is "
                    f"values at places in it; turning either into the other is "
                    f"a projection with a direction and a rule of its own, and "
                    f"none is invented here."]
        if c.reduce is not None:
            if sp.rank == "scalar":
                return [f"{wire} reduces a value that is already one number. "
                        f"Remove reduce={c.reduce!r}."]
            if dp.rank != "scalar":
                return [f"{wire} reduces a {sp.rank} into an input that takes a "
                        f"{dp.rank}. A reduction makes one number: remove it, or "
                        f"wire the {sp.rank} to an input that takes one number."]
        elif sp.rank != dp.rank:
            if dp.rank == "scalar":
                return [f"{wire}: {c.src}.{c.src_port} carries a {sp.rank} of "
                        f"{sp.quantity} and {c.dst}.{c.dst_port} takes one "
                        f"number. Say on the wire how it becomes one - "
                        f"reduce='mean' for a value at a place, 'sum' for an "
                        f"amount, 'max' or 'min' for an extreme - rather than "
                        f"having one chosen for you."]
            return [f"{wire}: {c.src}.{c.src_port} carries one number and "
                    f"{c.dst}.{c.dst_port} takes a {dp.rank}. One number says "
                    f"nothing about where in the body it is, so it cannot "
                    f"become a {dp.rank} without a rule for spreading it, and "
                    f"none is invented. Wire a {dp.rank} to it."]
        out = []
        if c.reduce is None and sp.rank != "scalar":
            if c.offset:
                out.append(f"{wire}: a {sp.rank} cannot cross a wire with an "
                           f"offset. Adding a constant to every cell of a "
                           f"total invents that constant once per cell.")
            # A wire the system drew beside a number is the pairing whoever
            # built the model made for that number, and was warned about there
            # if its quantities differ; refusing its shape for the same reason
            # would lose the shape and keep the number.
            if (sp.quantity != dp.quantity and not c.derived
                    and "signal" not in (sp.quantity, dp.quantity)):
                out.append(f"{wire}: a {sp.rank} of {sp.quantity} cannot feed "
                           f"one of {dp.quantity}. A distribution's cells mean "
                           f"what its quantity says - an amount in each cell, "
                           f"or the value there - so two of them are not "
                           f"converted by a scale factor the way two numbers "
                           f"are.")
        for what, why in (("support", "a value on one kind of place is not a "
                                      "value on another"),
                          ("frame", "the same cells read along two directions "
                                    "are two different answers")):
            mine, theirs = getattr(sp, what), getattr(dp, what)
            if mine is not None and theirs is not None and mine != theirs:
                out.append(f"{wire}: {c.src}.{c.src_port} has {what} {mine!r} "
                           f"and {c.dst}.{c.dst_port} has {what} {theirs!r}; "
                           f"{why}.")
        return out

    def errors(self):
        """Problems with the model itself. Fixing these means editing it."""
        return [p for p in self.validate()
                if not p.startswith(("WARNING", "UNAVAILABLE"))]

    def warnings(self):
        return [p[8:] for p in self.validate() if p.startswith("WARNING")]

    def unavailable(self):
        """What this machine is missing. Fixing these means installing something."""
        return [p[12:] for p in self.validate() if p.startswith("UNAVAILABLE")]

    # -- scheduling ----------------------------------------------------------
    def _schedule(self):
        """
        Work out the order to evaluate blocks in.

        Returns (order, loop_group). `order` is a list of block names in
        dependency order; `loop_group` is the set of blocks inside an algebraic
        loop, which have to be iterated rather than evaluated once.
        """
        deps = {name: set() for name in self.blocks}
        for c in self.connections:
            dst = self.blocks.get(c.dst)
            src = self.blocks.get(c.src)
            if dst is None or src is None:
                continue
            # Only a feedthrough output creates an evaluation-order dependency.
            # An output fed purely by state is already known at the top of a
            # step, so it does not constrain ordering - and that is exactly what
            # breaks most loops that look circular on the canvas.
            if c.src_port in src.feedthrough_outputs() and not src.is_macro():
                deps[c.dst].add(c.src)

        order, loop = [], set()
        remaining = dict((k, set(v)) for k, v in deps.items())
        while remaining:
            ready = sorted(k for k, d in remaining.items() if not d)
            if not ready:
                # Everything left is in, or downstream of, a cycle.
                loop = set(remaining)
                order += sorted(loop)
                break
            for k in ready:
                order.append(k)
                remaining.pop(k)
            for d in remaining.values():
                d.difference_update(ready)
        return order, loop

    # -- signal evaluation ---------------------------------------------------
    def _source_spec(self, conn):
        """The port a wire leaves from, as its block declared it."""
        cached = getattr(self, "_output_specs", None)
        if cached is not None and conn.src in cached:
            return cached[conn.src].get(conn.src_port)
        source = self.blocks.get(conn.src)
        return None if source is None else source.output_spec(conn.src_port)

    def _answered(self, conn):
        """
        Whether the block behind a wire has been asked for what the wire carries.

        An empty value means two different things on either side of that. Before
        - an engine not yet called, an algebraic loop on its first sweep reading
        a seed - it means only that nothing has been computed yet. After, it
        means the producer was asked and answered with nothing, and for a
        required input that is the fault worth stopping on.
        """
        source = self.blocks.get(conn.src)
        if source is None:
            return False
        if source.is_macro() or source.is_initial() or source.is_post():
            return conn.src in getattr(self, "_asked", ())
        if conn.src in getattr(self, "_loop_members", ()):
            return conn.src in getattr(self, "_loop_asked", ())
        # Anything else has been evaluated before whatever reads it: a port
        # driven by state in the first phase, and a feedthrough port ahead of
        # its readers in dependency order.
        return True

    def _gather_inputs(self, block_name, out_values):
        block = self.blocks[block_name]
        u = {}
        for spec in block.input_specs():
            conn = self.connection_into(block_name, spec.name)
            label = f"input {block_name}.{spec.name}"
            raw = (None if conn is None
                   else out_values.get(f"{conn.src}.{conn.src_port}"))
            if raw is None:
                if conn is not None and spec.required and self._answered(conn):
                    raise SystemError(
                        f"{label} is required, and {conn.src}.{conn.src_port}, "
                        f"which drives it, was evaluated and sent nothing. An "
                        f"empty required input would be read the way an "
                        f"optional one nobody wired is read - as though nothing "
                        f"had happened - so the run stops here instead.")
            elif not isinstance(raw, (int, float)):
                # What the producer sent, held to what it declared, before any
                # wire scales or reduces it: a reduction must not be the thing
                # that hides a malformed field.
                source = self._source_spec(conn)
                if source is not None and source.rank != "scalar":
                    trouble = RANKS[source.rank].problems(
                        raw, f"output {conn.src}.{conn.src_port}", source)
                    if trouble:
                        raise SystemError("; ".join(trouble))
            if spec.rank == "scalar":
                if raw is None:
                    u[spec.name] = spec.default
                elif conn.reduce is not None:
                    u[spec.name] = conn.apply(_reduced(raw, conn))
                else:
                    try:
                        u[spec.name] = conn.apply(raw)
                    except TypeError:
                        raise SystemError(
                            f"{label} takes one number, and "
                            f"{conn.src}.{conn.src_port} sent a "
                            f"{type(raw).__name__}. A profile reaches a "
                            f"number only through a wire that says how "
                            f"to reduce it.") from None
                _finite([u[spec.name]], label)
                continue
            rank = RANKS[spec.rank]
            if raw is None:
                value = rank.default(spec)
            else:
                value = rank.through(raw, conn, block.input_mesh(spec.name))
                # What carrying it left open, where the rank can say - a
                # mapping between two meshes - kept as a residual beside the
                # answer, under a name the balances are collected from.
                residual = rank.balance(value)
                transfers = getattr(self, "_transfers", None)
                if residual is not None and transfers is not None:
                    transfers[f"{block_name}.{spec.name}.transfer_balance"] = \
                        residual
            trouble = rank.problems(value, label, spec)
            if trouble:
                raise SystemError("; ".join(trouble))
            u[spec.name] = value
        return u

    def _exchange_dependencies(self, selected):
        """Which external evaluations wait on which, as {name: {names}}.

        A dependency runs through direct connections and through any chain of
        stateless conversions between them. A continuous state breaks one: an
        integrator's output at time t does not depend on its input at time t,
        which is exactly why a physical state between two engines is enough to
        make a loop sequential.
        """
        selected = set(selected)
        incoming = {}
        for connection in self.connections:
            if connection.lag:
                continue        # it carries the last step's answer: no wait on this one
            incoming.setdefault(connection.dst, []).append(connection)

        def upstream(name, visited):
            found = set()
            for connection in incoming.get(name, []):
                source = connection.src
                if source in selected:
                    found.add(source)
                elif source not in visited:
                    block = self.blocks[source]
                    if (not block.is_macro() and
                            connection.src_port in block.feedthrough_outputs()):
                        found.update(upstream(source, visited | {source}))
            return found

        return {name: upstream(name, {name}) for name in selected}

    def _exchange_order(self, selected):
        """The flat order, for a coupling that refuses to iterate."""
        return [name for group in self._exchange_groups(selected) for name in group]

    def _exchange_groups(self, selected):
        """
        External evaluations in dependency order, mutually dependent ones
        grouped together.

        A group of one is an engine that can be called, once, as soon as its
        inputs exist. A group of several is a feedback loop: those engines
        each need an answer from the others, so no order among them is right
        and the group has to be solved rather than sequenced.

        Under explicit coupling a loop is refused, because calling each engine
        once in some order and calling the result coupled would be a fiction.
        Under picard coupling the group is handed to the iteration.
        """
        deps = self._exchange_dependencies(selected)
        remaining = dict(deps)
        groups = []
        while remaining:
            ready = sorted(name for name, parents in remaining.items()
                           if not (parents - {name}))
            if ready:
                # Independent of each other, so each is its own group - except
                # one that feeds itself, which is a loop of a single engine.
                for name in ready:
                    groups.append([name])
                    del remaining[name]
                for parents in remaining.values():
                    parents.difference_update(ready)
                continue
            cycle = self._smallest_cycle(remaining)
            if self.solver["coupling"] != "picard":
                raise ConvergenceError(
                    "Cyclic external-engine coupling: " + ", ".join(cycle) +
                    ". Set the coupling to 'picard' to solve the loop by "
                    "iteration, supply a coupled adapter that converges it, or "
                    "put an explicit physical state/lag between the engines.")
            groups.append(cycle)
            for name in cycle:
                del remaining[name]
            for parents in remaining.values():
                parents.difference_update(cycle)
        return groups

    def _smallest_cycle(self, remaining):
        """
        One mutually dependent group out of what is left.

        Everything still here is downstream of a loop somewhere; the group
        wanted is a set that is closed under its own remaining dependencies,
        so that whatever it needs from outside has already been computed.
        Taking the smallest keeps an engine that merely reads a loop's answer
        out of the iteration, where it would cost a solver call per sweep for
        nothing.
        """
        best = None
        for start in sorted(remaining):
            closure, frontier = set(), [start]
            while frontier:
                name = frontier.pop()
                if name in closure:
                    continue
                closure.add(name)
                frontier.extend(remaining.get(name, ()) & set(remaining))
            if best is None or len(closure) < len(best):
                best = closure
        return sorted(best)

    def _check_repeatable(self, groups):
        """
        Refuse to iterate a block that can be neither re-asked nor put back.

        Solving a loop means calling every engine in it several times for one
        interval. There are two honest ways for a block to survive that. It
        can carry nothing and recompute from its inputs, so the second answer
        is the first - `repeatable`. Or it can carry something and be able to
        hand it over and take it back, so every sweep starts where the step
        started - `recoverable`. What is refused is neither: a block that
        would treat the sweeps as successive steps and return an answer for
        the wrong amount of time, looking completely ordinary while it did.
        """
        # An implicit macro step re-solves the whole interval, so every
        # external block is asked more than once - not just the ones caught in
        # a loop with each other.
        every = self.solver["coupling_time"] == "end"
        for group in groups:
            if not every and len(group) == 1 and not self._self_coupled(group[0]):
                continue
            refusing = [name for name in group
                        if not (self.blocks[name].repeatable() or
                                self.blocks[name].recoverable())]
            if refusing:
                why = ("An implicit macro step re-solves the interval"
                       if every and len(group) == 1 and
                       not self._self_coupled(group[0])
                       else "This coupling loop (" + ", ".join(group) +
                            ") has to be solved by repeating the step")
                raise SystemError(
                    why + ", but " + ", ".join(refusing) + " cannot answer "
                    "for the same interval twice - it carries state forward, "
                    "so repeating the call would advance it again rather than "
                    "re-solve it, and it cannot be put back between sweeps "
                    "either. Put a physical state between these engines, use "
                    "one that re-solves from its inputs, or set coupling_time "
                    "back to 'start'.")

    # -- stopping and continuing --------------------------------------------

    def _fingerprint(self):
        """
        What a restart record has to agree with to be usable.

        Not the whole model: parameters are allowed to differ, because
        continuing a study with a changed power or a longer end time is the
        ordinary reason to restart one. What may not differ is the shape the
        state vector has, which is the thing the saved numbers are positions
        in. Reading a saved state into a different layout would put a
        temperature where a concentration was, finitely and plausibly.
        """
        signature = {"states": list(self._state_labels),
                     "blocks": sorted(f"{n}:{self.blocks[n].TYPE}" for n in self.blocks)}
        support = {n: b.spatial_signature() for n, b in self.blocks.items()
                   if hasattr(b, "spatial_signature")}
        if support:
            signature["spatial_support"] = json.loads(json.dumps(support))
        return signature

    def _held_rank(self, key):
        """
        The rank of one held answer, `block.port`, whether or not a run has
        laid them out. A restart record can be applied to a model that has not
        run yet, and then the model's own ports are the only thing that can say
        what shape each saved answer is.
        """
        ranks = getattr(self, "_held_ranks", None)
        if ranks and key in ranks:
            return ranks[key]
        name, _, port = key.partition(".")
        block = self.blocks.get(name)
        spec = block.output_spec(port) if block is not None else None
        return spec.rank if spec is not None else "scalar"

    def _restart_record(self, t, y, held):
        """
        Everything needed to carry on from here in a later run.

        Every block, not only the ones that carry state across a step. A
        precompute engine carries nothing between steps and still holds the
        answer it was asked for once at the beginning; a probe carries nothing
        and still holds the extremes of the whole run. Both are part of where
        the run got to, and a record without them resumes into a model that
        has quietly forgotten things it knew.
        """
        return {
            "protocol": "g4restart/1",
            "fingerprint": self._fingerprint(),
            "t": float(t),
            "state": [float(v) for v in y],
            "held": {k: RANKS[self._held_rank(k)].pack(v)
                     for k, v in held.items()},
            "carried": _packed({name: kept for name, kept in
                                ((n, self.blocks[n].checkpoint())
                                 for n in sorted(self.blocks))
                                if kept is not None}),
            "matter": _packed(self.materials.checkpoint()),
        }

    def _apply_restart(self, record, held):
        """
        Put the model back where a restart record left it, and say where that is.

        Every part of it or none. A restart that loaded the state vector and
        skipped the inventories would run, converge, and be wrong from the
        first step - the fuel fresh again while the flux remembers it was not.
        """
        if not isinstance(record, dict) or record.get("protocol") != "g4restart/1":
            raise SystemError(
                "that is not a restart record. A run is continued from what "
                "`Result.restart` carried out of the previous one.")
        mine, theirs = self._fingerprint(), record.get("fingerprint") or {}
        if mine != theirs:
            missing = sorted(set(theirs.get("blocks") or ()) - set(mine["blocks"]))
            extra = sorted(set(mine["blocks"]) - set(theirs.get("blocks") or ()))
            difference = []
            if missing:
                difference.append("it has no " + ", ".join(missing))
            if extra:
                difference.append("it adds " + ", ".join(extra))
            if mine["states"] != (theirs.get("states") or []):
                difference.append(
                    f"its state vector is {len(mine['states'])} long where "
                    f"that one was {len(theirs.get('states', []))}")
            raise SystemError(
                "this restart record was written by a different model: " +
                ("; ".join(difference) or "the two do not line up") + ". The "
                "saved state is a list of numbers whose meaning is the layout "
                "it was written against, so reading it here would put one "
                "quantity where another was - finitely, and plausibly. "
                "Continue the model that wrote it, or start from the "
                "beginning.")
        y = [float(v) for v in record["state"]]
        _finite(y, "restarted state")
        held.clear()
        held.update({k: RANKS[self._held_rank(k)].unpack(v)
                     for k, v in (record.get("held") or {}).items()})
        for name, snapshot in (_unpacked(record.get("carried")) or {}).items():
            block = self.blocks.get(name)
            if block is None:
                raise SystemError(
                    f"the restart record carries state for {name}, which this "
                    f"model does not have.")
            block.restore(snapshot)
        self.materials.restore(_unpacked(record["matter"]))
        # The engines answered in the sitting that wrote this record, and what
        # they handed is restored with them: a block that reads it from then on
        # is told so here, before the resumed sitting's first exchange, so its
        # first sample reads it too. The precursors are NOT rebalanced - that
        # is once per study (stage 8, M3-5; Gate's F2).
        self._restart_said = []
        for name in sorted(self.blocks):
            told = getattr(self.blocks[name], "exchanged", None)
            if told is not None:
                self._restart_said.extend(told("restart") or [])
        return float(record["t"]), y

    def _claim_materials(self):
        """
        Settle who advances which body's matter, before anything runs.

        A collision here is a study that would count the same burn twice. It
        is refused at the point where it can still be fixed by rewiring,
        rather than mid-run when half the inventory has already moved.
        """
        for name in sorted(self.blocks):
            owned = self.blocks[name].owns_composition() or ()
            if owned:
                self.materials.claim(name, owned)

    # -- putting the engines back between sweeps ----------------------------
    #
    # An iterated step asks the same interval several times. Everything the
    # ODE state carries is rewound for free, because the integrator is handed
    # `start` each sweep. Everything a block carries privately is not, and
    # that is what these three do.

    def _snapshot_blocks(self, names, held=None):
        """
        Everything carried privately by `names`, plus the shared composition.

        Blocks that carry nothing are left out rather than snapshotted as
        None, so the rewind below can tell "nothing to put back" from "put
        back nothing", which are not the same instruction. The shared matter
        is always taken: it belongs to no single block, and a sweep that
        rewrote a body's inventory and was then thrown away has to lose that
        write like any other.
        """
        kept = {}
        for name in names:
            block = self.blocks.get(name)
            if block is None or not block.carries_state():
                continue
            kept[name] = block.checkpoint()
        return {"blocks": kept, "matter": self.materials.checkpoint(),
                "held": dict(held) if held is not None else None}

    def _rewind_blocks(self, snapshot):
        """
        Between sweeps: put back what the blocks carry, not what they answered.

        Rewind the writer's carried inventory, but retain shared composition
        as the current coupling estimate so readers can observe the preceding
        sweep. Abandoning the step uses restore and rolls both back.
        """
        for name, kept in snapshot["blocks"].items():
            self.blocks[name].rewind(kept)
        # Keep shared composition as an iteration estimate, like held fields.
        # Its writer advances from its rewound carried state, never from this.

    def _restore_blocks(self, snapshot, held=None):
        """
        The step is abandoned: put everything back, answers included.

        Nothing of the attempt survives, so the last recorded state, what the
        engines carry and what they last said all describe the same accepted
        moment. That is what makes the restart record written on the way out
        of a cancelled run usable rather than a mixture of two times.
        """
        for name, kept in snapshot["blocks"].items():
            self.blocks[name].restore(kept)
        self.materials.restore(snapshot["matter"])
        if held is not None and snapshot.get("held") is not None:
            held.clear()
            held.update(snapshot["held"])

    def _commit_blocks(self, names, t0, t1):
        """
        Accept the step: what each block carries now describes t1.

        The clock check afterwards is the point. An engine that stepped itself
        twice and reported once - the exact failure a rewound sweep exists to
        prevent - has a state at t0 + 2*dt while the system believes t1. It
        would otherwise be invisible: the numbers are all finite, the residual
        converged, and every later step inherits the drift.
        """
        for name in names:
            block = self.blocks.get(name)
            if block is None:
                continue
            # An initial or post block is asked at a moment rather than across
            # an interval - `initialize` and `postprocess` both get (t, t). Its
            # state describes that moment, and checking it against the far end
            # of a step it never spanned would accuse it of a drift that is
            # only the length of the step.
            reaches = t0 if (block.is_initial() or block.is_post()) else t1
            block.commit(t0, reaches)
            at = block.state_time()
            if at is None:
                continue
            slack = max(abs(t1 - t0), abs(reaches), 1.0) * 1e-9
            if abs(at - reaches) > slack:
                raise SystemError(
                    f"{name} finished the step from t = {t0:g} to {reaches:g}, "
                    f"but what it carries describes t = {at:g}. The state and "
                    f"the clock have come apart by {at - reaches:+.6g} s, "
                    f"which means the engine advanced by a different amount "
                    f"than it was asked for - most often a step taken twice "
                    f"and reported once. Every later step would inherit this, "
                    f"so it is stopped here.")

    def _self_coupled(self, name):
        """Whether a single block's own output comes back to its own input."""
        return name in self._exchange_dependencies([name]).get(name, set())

    def _invoke_exchange(self, name, t, t_next, state, order, loop, held, ctx,
                         probe=None):
        """Call one external block once and return what it answered.

        `probe` is where its inputs are read: (time, state). It defaults to the
        start of the step, which is what holding a response across an interval
        means. An implicit macro step reads them at the end instead, against
        the state the step is currently believed to reach.
        """
        at_t, at_state = probe if probe is not None else (t, state)
        # Also restores CoupledModel.last_state after the final RHS probe.
        out, _ = self._evaluate(at_t, at_state, order, loop, held)
        block = self.blocks[name]
        lagged = [c for c in self.connections if c.lag and c.dst == name]
        if lagged:
            # What a lagged wire carries this step, taken once as it started
            # (stage 9, M1-2d), and said in the block's log.
            values, said = self.lagged_inputs(t), self._lagged_said(t)
            out = dict(out)
            for c in lagged:
                out[f"{c.src}.{c.src_port}"] = values[(c.dst, c.dst_port)]
                spec = block.input_spec(c.dst_port)
                if not hasattr(block, "log_lines"):
                    continue
                if spec is None or spec.rank == "scalar":
                    block.log_lines.append(said[(c.dst, c.dst_port)])      # a number's, not its shape's
                elif (values[(c.dst, c.dst_port)] is None
                      and not getattr(self.blocks[c.src], "answered", lambda: True)()):
                    # A shape has no start: before its source has answered none is handed - the consumer's own rule
                    # for an absent shape (no field) - and that is said (Gate's added test). After it, a None is the
                    # source's own absent shape, as on any wire, and nothing more is said.
                    block.log_lines.append(f"t {t:g} s: {c.dst_port}: no shape yet - its lagged source "
                                           f"{c.src} has not answered, so none is handed")
        u = self._gather_inputs(name, out)
        if block.is_initial():
            values = block.initialize(t, u, ctx) or {}
        elif block.is_post():
            values = block.postprocess(t, u, ctx) or {}
        else:
            values = block.advance(t, t_next, u, ctx) or {}
        # Asked, whatever it answered. From here an empty answer on a required
        # input is the engine's answer, not the absence of one.
        self._asked = getattr(self, "_asked", set())
        self._asked.add(name)
        for port, value in values.items():
            spec = block.output_spec(port)
            kind = spec.rank if spec is not None else "scalar"
            if kind == "scalar":
                _finite([value], f"external output {name}.{port}")
                continue
            trouble = RANKS[kind].problems(value, f"external output {name}.{port}",
                                           spec)
            if trouble:
                raise SystemError("; ".join(trouble))
        return values

    def _exchange(self, groups, t, t_next, state, order, loop, held, ctx,
                  probe=None):
        """
        Bring every external block up to date at a coupling boundary.

        Returns (iterations, residual) for the hardest group in this step, so
        the run can report what the coupling actually cost and how well it
        converged. A step with no feedback loop reports (1, 0.0).
        """
        iterations, residual = 1, 0.0
        self.lagged_inputs(t)           # taken as the step starts, before any call in it
        for group in groups:
            if len(group) == 1 and not self._self_coupled(group[0]):
                values = self._invoke_exchange(group[0], t, t_next, state,
                                               order, loop, held, ctx, probe)
                for port, value in values.items():
                    held[f"{group[0]}.{port}"] = value
                    self._note_balance(t, f"{group[0]}.{port}", value)
                continue
            used, worst = self._converge_exchange(group, t, t_next, state,
                                                  order, loop, held, ctx, probe)
            iterations = max(iterations, used)
            residual = max(residual, worst)
        return iterations, residual

    def lagged_inputs(self, t):
        """{(dst, dst_port): the raw value a lagged wire carries in the step that starts at t} - taken ONCE a step (stage 9, M1-2d), as the step starts and before any engine is called in it: the answer its
        source holds then, which is its last; before the source has answered at all, the wire's stated `start` - never
        the 0.0 a held port starts at. Asked again within the step, after the source has answered, it is the same."""
        cached = getattr(self, "_lagged", None)
        if cached is not None and cached[0] == t:
            return cached[1]
        values, said = {}, {}
        for c in self.connections:
            if not c.lag:
                continue
            source = self.blocks[c.src]
            key = (c.dst, c.dst_port)
            if getattr(source, "answered", lambda: True)():
                values[key] = source.outputs(t, [], {}).get(c.src_port)
                at = getattr(source, "_answered_at", None)
                said[key] = (f"t {t:g} s: {c.dst_port} handed one macro step late: {c.src}'s answer of t0 = "
                             f"{at:g} s" if at is not None else
                             f"t {t:g} s: {c.dst_port} handed one macro step late: {c.src}'s last answer")
            else:
                values[key] = c.start
                said[key] = (f"t {t:g} s: {c.dst_port} handed one macro step late: the start's, no answer yet "
                             f"({c.start!r})")
        self._lagged = (t, values, said)
        return values

    def _lagged_said(self, t):
        """{(dst, dst_port): what a lagged wire's consumer is told it was handed in the step at t}."""
        self.lagged_inputs(t)
        return self._lagged[2]

    def _note_balance(self, t, key, value):
        """Keep one answer of a conservation residual on `sweep_balances`.

        Numbered by how many times that residual has been answered for this
        step, so an entry says which answer it was however the sweeps nest -
        a loop's inner sweeps inside an implicit step's outer ones, or a lone
        engine re-asked by every outer sweep. A step that is abandoned keeps
        its entries: they record what was asked, not what was accepted.
        """
        if key not in getattr(self, "_residual_keys", ()):
            return
        if not isinstance(value, (int, float)):
            return
        counts = self.__dict__.setdefault("_balance_counts", {})
        counts[(t, key)] = counts.get((t, key), 0) + 1
        getattr(self, "_sweep_balances", []).append(
            (t, counts[(t, key)], key, float(value)))

    def _material_change(self, previous):
        def flatten(value, path=''):
            if isinstance(value, dict):
                return {k: v for key, item in value.items()
                        for k, v in flatten(item, path + '/' + str(key)).items()}
            if isinstance(value, (int, float)):
                return {path: float(value)}
            return {}
        old = flatten(previous[0])
        new = flatten(self.materials.checkpoint()[0])
        return max((abs(new.get(k, 0.0) - old.get(k, 0.0)) /
                    max(abs(new.get(k, 0.0)), abs(old.get(k, 0.0)), 1e-12)
                    for k in old.keys() | new.keys()), default=0.0)

    def _converge_exchange(self, group, t, t_next, state, order, loop, held,
                           ctx, probe=None):
        """
        Solve one macro step for a group of engines that feed each other.

        Gauss-Seidel over the group, the same shape as the algebraic loop
        solver above and for the same reason: each engine is re-asked with the
        best values its neighbours have produced so far, and the sweep repeats
        until nothing moves. What makes this legitimate rather than a
        plausible-looking average is that every member re-solves the same
        interval from the same starting state each sweep - either because it
        carries nothing and recomputes, or because it is put back to where the
        step began before each sweep. That is what `repeatable()` and
        `recoverable()` are asked about before the run begins.

        The residual is measured on the raw answer against the value held
        before it, so relaxation changes how fast the loop converges and never
        what it converges to, and never flatters the residual.
        """
        tol = self.solver["coupling_tol"]
        weight = self.solver["coupling_relax"]
        # Where the members were when the step began. Anything one of them
        # carries privately is put back to here before every sweep after the
        # first, so a sweep that is thrown away leaves nothing behind it.
        at_entry = self._snapshot_blocks(group)
        for iteration in range(1, self.solver["coupling_iters"] + 1):
            ctx.check_cancel()
            if iteration > 1:
                self._rewind_blocks(at_entry)
            before_matter = self.materials.checkpoint()
            worst, where = 0.0, ""
            answered = {}
            for name in group:
                # An engine not asked yet this run has no earlier answer: what
                # is held for its number is the port's default, a zero nobody
                # computed. Blending into that handed a partner a fraction of
                # the first answer as a number while its shape arrived whole,
                # and a bridge that checks the two against each other refused.
                first = name not in getattr(self, "_asked", set())
                values = self._invoke_exchange(name, t, t_next, state, order,
                                               loop, held, ctx, probe)
                for port, value in values.items():
                    key = f"{name}.{port}"
                    kind = self._held_rank(key)
                    if key in getattr(self, "_residual_keys", ()):
                        # Recorded as answered, sweep by sweep, and not an
                        # iterate: see `_is_residual`.
                        held[key] = value
                        self._note_balance(t, key, value)
                        continue
                    answered[key] = value
                    if kind == "scalar" and first:
                        # Taken whole, as a field with no earlier iterate is.
                        change, held_next = 1.0, value
                    elif kind == "scalar":
                        old = held.get(key, 0.0)
                        scale = max(abs(old), abs(value), 1e-12)
                        change = abs(value - old) / scale
                        held_next = old + weight * (value - old)
                    else:
                        old = held.get(key)
                        change = RANKS[kind].change(old, value, key)
                        held_next = RANKS[kind].relax(old, value, weight, key)
                    # A shape has to be converged too, and is, on its own
                    # port: two profiles can hold the same total while the
                    # hot end moves from one face to the other, and a
                    # residual computed on the scalar alone reports that as
                    # settled. It is reported by its cells, so the message
                    # says which kind of thing would not settle.
                    if change > worst:
                        worst, where = change, (key if kind == "scalar"
                                                else f"{key} cell values")
                    held[key] = held_next
            material_change = self._material_change(before_matter)
            if material_change > worst:
                worst, where = material_change, "shared composition"
            if worst < tol:
                # Accepted: the last answers are the answer. Each is within
                # the tolerance of what its partners were last handed, and it
                # is what an engine's surrogate was fitted to - so the port,
                # the record, the shape and the number the model reads through
                # the surrogate are one value again. Relaxation shaped the
                # path to here; it does not get to shade the result.
                held.update(answered)
                return iteration, worst
        raise ConvergenceError(
            f"the coupling between {', '.join(group)} would not converge at "
            f"t = {t:g}: after {self.solver['coupling_iters']} sweeps "
            f"{where} was still moving by {worst:.3g}, against a tolerance of "
            f"{tol:g}. Lower coupling_relax to damp it, raise coupling_iters "
            "if it is merely slow, or shorten dt.")

    def _macro_step(self, t, t_next, y, groups, order, loop, held, ctx, first=False):
        """
        Advance one macro step and say what the coupling cost.

        Returns (state at t_next, sweeps, residual, accepted, rejected,
        hit_min). Two ways to do it, and the difference is where in the step
        the engines are asked.

        `coupling_time = "start"` asks them at t, holds the answer across the
        interval and integrates once. That is what holding a response means,
        and it is a lag: over the step, everything the engine was told has
        moved on, and its answer describes the state the step began at. The
        error is first order in dt and it does not announce itself - the
        curve is smooth, the residuals are small, and it is simply late.

        `coupling_time = "end"` iterates instead. The engines are asked about
        the state the step is currently believed to reach, the step is
        re-integrated from its own beginning with those answers, and that
        repeats until the answers and the end state agree with each other.
        Nothing is left describing a state the model has already left.

        This is the more expensive of the two by a factor of the sweep count,
        and it is not automatically more accurate in order - a self-consistent
        backward coupling is still first order. What it removes is the lag,
        and with it the instability that comes of feeding a stale answer into
        a stiff feedback.

        The accepted/rejected counts returned are the *last* sweep's, because
        they describe the trajectory that was kept. The sweeps it took to get
        there are reported separately, through `Result.coupling`.
        """
        every = [name for group in groups for name in group]
        if self.solver["coupling_time"] != "end":
            sweeps, residual = self._exchange(groups, t, t_next, y, order,
                                              loop, held, ctx)
            if first:
                y = self._rebalance_start(t, y)
                self._start_state = list(y)
            y_next, acc, rej, hit_min = self._integrate(
                t, t_next, y, order, loop, held, ctx)
            # One pass, so nothing was thrown away and the answer stands. A
            # loop inside a group may still have iterated and rewound itself;
            # this is where that settles.
            self._commit_blocks(every, t, t_next)
            return y_next, sweeps, residual, acc, rej, hit_min

        tol = self.solver["coupling_tol"]
        start = list(y)
        guess = list(y)
        y_next, acc, rej, hit_min = start, 0, 0, False
        # The whole interval is re-solved from here every sweep, so everything
        # the engines carry has to come back here too. Without this an
        # inventory would burn once per sweep and be reported once, and the
        # answer would look like an ordinary converged step.
        at_entry = self._snapshot_blocks(every)
        for sweep in range(1, self.solver["coupling_iters"] + 1):
            ctx.check_cancel()
            if sweep > 1:
                self._rewind_blocks(at_entry)
            before_matter = self.materials.checkpoint()
            before = dict(held)
            _sweeps, _residual = self._exchange(
                groups, t, t_next, start, order, loop, held, ctx,
                probe=(t_next, guess))
            if first and sweep == 1:
                start = self._rebalance_start(t, start)
                self._start_state = list(start)
            # Always from the beginning of the step: a sweep is a better
            # answer for the same interval, never a further advance through it.
            y_next, acc, rej, hit_min = self._integrate(
                t, t_next, list(start), order, loop, held, ctx)
            residual = self._material_change(before_matter)
            for key, value in held.items():
                if key in getattr(self, "_residual_keys", ()):
                    continue                # not an iterate; see `_is_residual`
                kind = self._held_rank(key)
                if kind == "scalar":
                    old = before.get(key, 0.0)
                    residual = max(residual, abs(value - old) /
                                   max(abs(old), abs(value), 1e-12))
                else:
                    residual = max(residual, RANKS[kind].change(
                        before.get(key), value, key))
            for old, new in zip(guess, y_next):
                residual = max(residual, abs(new - old) /
                               max(abs(old), abs(new), 1e-12))
            if residual < tol:
                self._commit_blocks(every, t, t_next)
                return y_next, sweep, residual, acc, rej, hit_min
            # Damping belongs on the guess, which is the only thing this loop
            # controls: a single engine's answer is written straight through
            # by the exchange, so relaxing it there would reach only the
            # engines caught in a loop with each other. Measured above on the
            # raw step, so relaxation changes the path and not the fixed point.
            weight = self.solver["coupling_relax"]
            guess = [g + weight * (n - g) for g, n in zip(guess, y_next)]
        # Nothing was accepted, so nothing may be kept. The run loop restores
        # the answers as well, from its own snapshot; this puts back what the
        # engines carry, which is what a caller catching this and shortening
        # dt would otherwise find several sweeps further on.
        self._restore_blocks(at_entry)
        raise ConvergenceError(
            f"the macro step at t = {t:g} would not close on itself after "
            f"{self.solver['coupling_iters']} sweeps: the engines and the "
            f"state they are asked about still disagree by {residual:.3g}, "
            f"against a tolerance of {tol:g}. Shorten dt, which is the "
            "setting this one is really about, or loosen coupling_tol if the "
            "disagreement is already below what the engines resolve.")

    def _mark_connected_inputs(self):
        """
        Tell every block which of its inputs are wired to something.

        A block cannot see the graph, and for some of them the difference
        between "nobody is supplying this" and "somebody is supplying zero" is
        the difference between a default and a pump that has stopped.
        """
        for name, block in self.blocks.items():
            block.connected_inputs = frozenset(
                spec.name for spec in block.input_specs()
                if self.connection_into(name, spec.name) is not None)

    def _wire_shapes(self):
        """
        Wire the shape beside every number whose two ends both have one.

        A number and the distribution behind it are one measurement at two
        ranks, on two ports. Where a block sends a number to another, and the
        sender has a profile port beside that output while the reader has one
        beside that input, the shape goes on a wire of its own between them:
        from the same block the number comes from, so a shape cannot arrive
        from anywhere its number did not, and checked like any other wire.

        This replaces a lookup that did the same thing unseen. A block used to
        be handed a function that followed the number's wire back and read
        whatever shape the producer had parked beside it; nothing declared
        that, and nothing checked it. Drawing the wire instead puts the shape
        where the rank checks, the dependency order and the record can all
        see it. A model built by hand gets the same wiring as a compiled one,
        and a system saved before shapes had wires of their own runs as it
        did.

        Drawn again each time the model is checked, so a number that is
        rewired takes its shape along and one that is disconnected takes its
        shape away. A shape somebody wired themselves is left alone. A wire
        that scales scales the shape, since a unit conversion applies to every
        cell alike; a wire with an offset carries the number only, because
        adding a constant to every cell of a total invents it once per cell.
        """
        self.connections = [c for c in self.connections if not c.derived]
        for c in list(self.connections):
            if c.offset or c.reduce is not None or c.map is not None:
                continue
            source, target = self.blocks.get(c.src), self.blocks.get(c.dst)
            if source is None or target is None:
                continue
            number_out = source.output_spec(c.src_port)
            number_in = target.input_spec(c.dst_port)
            if (number_out is None or number_in is None
                    or number_out.rank != "scalar" or number_in.rank != "scalar"):
                continue
            shape_out = source.output_spec(shape_port_of(c.src_port))
            shape_in = target.input_spec(shape_port_of(c.dst_port))
            if (shape_out is None or shape_in is None
                    or shape_out.rank != "profile" or shape_in.rank != "profile"):
                continue
            if self.connection_into(c.dst, shape_in.name) is not None:
                continue
            # A lagged number takes its shape one step late too: the two are one
            # answer at two ranks (stage 9, M1-2d). No start: a shape has none.
            self.connections.append(Connection(
                c.src, shape_out.name, c.dst, shape_in.name, scale=c.scale,
                derived=True, lag=c.lag))

    def _next_event(self, t, t_end):
        events = []
        for name, block in self.blocks.items():
            event = block.next_discontinuity(t, t_end)
            if event is not None:
                if not math.isfinite(event) or not t < event <= t_end:
                    raise SystemError(f"{name}: invalid next discontinuity "
                                      f"{event!r} after t={t:g}")
                events.append(event)
        return min(events) if events else None

    def _layout_feedthrough(self):
        """
        Split every block's outputs into the ones that depend on its inputs and
        the ones that do not. The distinction drives the two-phase evaluation
        below, so it is worked out once per run rather than per substep.
        """
        self._nonft = {}
        self._has_ft = {}
        # Each output's rank, and the outputs that carry a profile. A block's
        # ports do not change once a run has started, and asking a coupled
        # model for its ports builds them - which is not something to do on
        # every sample recorded or every sweep of an algebraic loop.
        self._output_ranks = {}
        self._output_specs = {}
        self._profile_outputs = []
        for name, block in self.blocks.items():
            through = block.feedthrough_outputs()
            specs = block.output_specs()
            names = [spec.name for spec in specs]
            self._nonft[name] = [p for p in names if p not in through]
            self._has_ft[name] = any(p in through for p in names)
            self._output_ranks[name] = {spec.name: spec.rank for spec in specs}
            self._output_specs[name] = {spec.name: spec for spec in specs}
            self._profile_outputs.extend(
                (name, spec.name) for spec in specs if spec.rank != "scalar")

    def _evaluate(self, t, state, order, loop, held):
        """
        Resolve every signal at time t, in two phases.

        Phase one computes the outputs that depend only on state and time. Those
        are exactly the outputs a block will produce whatever its inputs are, so
        they can be published before anything has been resolved - and publishing
        them is what lets the rest of the graph be ordered at all, since most
        wires in a physical model leave a block through a state-driven port.

        Phase two walks the feedthrough subgraph in dependency order. Only cycles
        made entirely of feedthrough edges reach _solve_loop, which is the
        definition of an algebraic loop.

        `state` is the global continuous state vector and `held` the frozen
        outputs of macro blocks. Returns (out_values, inputs_by_block).
        """
        out = dict(held)
        inputs = {}

        for name, ports in self._nonft.items():
            if not ports:
                continue
            block = self.blocks[name]
            if _answers_are_held(block):
                continue          # its outputs are held, not computed here
            # Inputs are unknown at this point, and by construction these ports
            # do not read them. Defaults keep any incidental reference finite.
            u = {spec.name: spec.default for spec in block.input_specs()}
            values = block.outputs(t, self._slice(state, name), u)
            for port in ports:
                if port in values:
                    out[f"{name}.{port}"] = values[port]

        for name in order:
            if name in loop:
                continue
            block = self.blocks[name]
            if _answers_are_held(block):
                continue
            u = self._gather_inputs(name, out)
            inputs[name] = u
            if not self._has_ft[name]:
                continue          # already published in phase one
            y = self._slice(state, name)
            for port, value in block.outputs(t, y, u).items():
                out[f"{name}.{port}"] = value

        if loop:
            self._solve_loop(t, state, loop, out, inputs)
        return out, inputs

    def _solve_loop(self, t, state, loop, out, inputs):
        """Damped Gauss-Seidel over the blocks caught in an algebraic loop."""
        tol = self.solver["loop_tol"]
        damping = self.solver["loop_damping"]
        names = sorted(loop)
        ranks = {name: self._output_ranks.get(name, {}) for name in names}
        # Who in the loop has been evaluated in this solve. Until a member has
        # been, what its readers find is the seed, and an empty seed is not an
        # answer; see `_answered`.
        self._loop_members, self._loop_asked = set(loop), set()
        # Seed anything still unknown, so the first sweep has numbers to work on.
        # A profile is seeded as nothing: there is no neutral shape to start from.
        for name in names:
            for port in self.blocks[name].output_names():
                seed = 0.0 if ranks[name].get(port, "scalar") == "scalar" else None
                out.setdefault(f"{name}.{port}", seed)

        for iteration in range(self.solver["loop_iters"]):
            worst = 0.0
            for name in names:
                block = self.blocks[name]
                u = self._gather_inputs(name, out)
                inputs[name] = u
                if _answers_are_held(block):
                    continue
                y = self._slice(state, name)
                values = block.outputs(t, y, u)
                self._loop_asked.add(name)
                for port, value in values.items():
                    key = f"{name}.{port}"
                    kind = ranks[name].get(port, "scalar")
                    if kind == "scalar":
                        old = out.get(key, 0.0)
                        new = old + damping * (value - old)
                        scale = max(abs(old), abs(new), 1e-12)
                        worst = max(worst, abs(new - old) / scale)
                    else:
                        old = out.get(key)
                        new = RANKS[kind].relax(old, value, damping, key)
                        worst = max(worst, RANKS[kind].change(old, new, key))
                    out[key] = new
            if worst < tol:
                return iteration + 1
        raise ConvergenceError(
            "an algebraic loop would not converge after "
            f"{self.solver['loop_iters']} iterations. Blocks in the loop: "
            f"{', '.join(names)}. Break it with a block that has state (an "
            "Integrator or a First-order lag), or lower the loop damping.")

    # -- state vector plumbing ----------------------------------------------
    def _layout_state(self):
        """Assign each block a slice of the global state vector."""
        self._slices = {}
        index = 0
        for name in sorted(self.blocks):
            n = self.blocks[name].n_state()
            self._slices[name] = (index, index + n)
            index += n
        self._n_state = index
        self._state_labels = []
        self._nonnegative = []
        for name in sorted(self.blocks):
            block = self.blocks[name]
            self._state_labels.extend(f"{name}:{state}" for state in block.state_names())
            lo, hi = self._slices[name]
            for local in block.nonnegative_state_indices():
                if not isinstance(local, int) or not 0 <= local < hi - lo:
                    raise SystemError(f"{name}: invalid nonnegative state index {local}")
                self._nonnegative.append(lo + local)
        overrides = self.solver.get("atol_by_state") or {}
        unknown = set(overrides) - set(self._state_labels)
        if unknown:
            raise SystemError("Unknown atol_by_state names: " + ", ".join(sorted(unknown)))
        self._atol = [float(overrides.get(name, self.solver["atol"]))
                      for name in self._state_labels]
        self._atol_array = np.array(self._atol, dtype=float)
        return index

    def _slice(self, state, name):
        lo, hi = self._slices[name]
        return state[lo:hi]

    def _initial_state(self):
        y = [0.0] * self._n_state
        for name in sorted(self.blocks):
            lo, hi = self._slices[name]
            if hi > lo:
                values = list(self.blocks[name].initial_state())
                if len(values) != hi - lo:
                    raise SystemError(
                        f"{name}: initial_state() returned {len(values)} values "
                        f"but state_names() declares {hi - lo}")
                y[lo:hi] = values
        _finite(y, "initial state")
        for index in self._nonnegative:
            if y[index] < 0:
                raise SystemError(f"{self._state_labels[index]}: negative initial state")
        return y

    def _rebalance_start(self, t, y):
        """After the first exchange and before the first step integrates: each block may set its own start again on
        what the engines have now handed it (stage 8, M3-1: point kinetics' precursors on the constants an engine
        hands, which arrive after every domain has claimed). What each says goes to the run's messages."""
        out = list(y)
        for name in sorted(self.blocks):
            rebalance = getattr(self.blocks[name], "rebalance_start", None)
            lo, hi = self._slices[name]
            if rebalance is None or hi <= lo:
                continue
            values, said = rebalance(t, out[lo:hi])
            if len(values) != hi - lo:
                raise SystemError(f"{name}: rebalance_start returned {len(values)} values for {hi - lo}")
            out[lo:hi] = list(values)
            self._start_notes.extend(said)
        _finite(out, "rebalanced initial state")
        return out

    def _rhs(self, t, state, order, loop, held):
        """
        dy/dt for the whole coupled system at (t, state), as an array.

        The integrators work in arrays. Every block is still handed a plain
        list of floats and hands one back, exactly as before, so nothing a
        block does has to know which side of that line it is on.
        """
        _finite(state, f"state near t={t:g}")
        if isinstance(state, np.ndarray):
            state = state.tolist()
        endpoint = getattr(self, "_left_endpoint", None)
        if endpoint is not None and t >= endpoint:
            t = math.nextafter(endpoint, -math.inf)
        out, inputs = self._evaluate(t, state, order, loop, held)
        dy = [0.0] * self._n_state
        for name in sorted(self.blocks):
            lo, hi = self._slices[name]
            if hi == lo:
                continue
            block = self.blocks[name]
            u = inputs.get(name)
            if u is None:
                u = self._gather_inputs(name, out)
            d = block.derivatives(t, state[lo:hi], u)
            if len(d) != hi - lo:
                raise SystemError(
                    f"{name}: derivatives() returned {len(d)} values but the "
                    f"block declares {hi - lo} states")
            dy[lo:hi] = d
            _finite(d, f"{name}: derivatives near t={t:g}")
        return np.array(dy, dtype=float)

    def _error_norm(self, y, trial, error):
        y = np.asarray(y, dtype=float)
        trial = np.asarray(trial, dtype=float)
        error = np.asarray(error, dtype=float)
        _finite(trial, "trial state")
        _finite(error, "local error estimate")
        if not len(y):
            return 0.0
        tolerances = self._atol_array + self.solver["rtol"] * \
            np.maximum(np.abs(y), np.abs(trial))
        norm = float(np.max(np.abs(error) / tolerances))
        for index in self._nonnegative:
            if trial[index] < -tolerances[index]:
                norm = max(norm, float(-trial[index] / tolerances[index]))
        return norm

    def _step_limits(self, t, t_end):
        remaining = t_end - t
        minimum = float(self.solver.get("min_step") or 0.0)
        # A final/event remainder may be shorter than a user-specified floor.
        minimum = min(minimum, remaining)
        minimum = max(minimum, math.ulp(t) if t else math.ulp(remaining))
        maximum = min(float(self.solver.get("max_step") or remaining), remaining)
        return minimum, maximum

    def _failed_tolerance(self, t, h, err):
        raise ConvergenceError(
            f"Cannot satisfy integration tolerances at t={t:.10g} s "
            f"(step={h:.6g} s, scaled error={err:.6g}). "
            "No inaccurate step was accepted. Check state scales, material "
            "constants and source discontinuities; use ros2 for stiffness.")

    # -- integrators ---------------------------------------------------------
    # Each advances the continuous state across one macro step and returns
    # (state, n_accepted, n_rejected, hit_min_step).

    def _integrate(self, t0, t1, y, order, loop, held, ctx):
        kind = self.solver["integrator"]
        if kind == "rk4":
            return self._integrate_rk4(t0, t1, y, order, loop, held, ctx)
        if kind == "ros2":
            return self._integrate_ros2(t0, t1, y, order, loop, held, ctx)
        return self._integrate_rk45(t0, t1, y, order, loop, held, ctx)

    def _integrate_rk4(self, t0, t1, y, order, loop, held, ctx):
        n = max(1, int(self.solver.get("substeps", 4)))
        if self.solver.get("max_step"):
            n = max(n, int(math.ceil((t1 - t0) / self.solver["max_step"])))
        if n > self.solver["max_substeps"]:
            raise SystemError("rk4 step count exceeds max_substeps")
        h = (t1 - t0) / n
        t = t0
        y = np.asarray(y, dtype=float)
        for _ in range(n):
            k1 = self._rhs(t, y, order, loop, held)
            y2 = y + 0.5 * h * k1
            k2 = self._rhs(t + 0.5 * h, y2, order, loop, held)
            y3 = y + 0.5 * h * k2
            k3 = self._rhs(t + 0.5 * h, y3, order, loop, held)
            y4 = y + h * k3
            k4 = self._rhs(t + h, y4, order, loop, held)
            y = y + h * (k1 + 2 * k2 + 2 * k3 + k4) / 6.0
            _finite(y, f"rk4 state near t={t+h:g}")
            if self._error_norm(y, y, np.zeros(len(y))) > 1:
                raise ConvergenceError("rk4 produced a negative physical inventory; "
                                       "reduce the step or use an adaptive solver")
            t += h
            ctx.check_cancel()
        return y.tolist(), n, 0, False

    # Cash-Karp coefficients: a fifth-order solution with an embedded
    # fourth-order one, so the difference between them estimates the local error
    # without extra right-hand-side evaluations.
    _CK_A = (0.0, 0.2, 0.3, 0.6, 1.0, 0.875)
    _CK_B = (
        (),
        (0.2,),
        (3 / 40, 9 / 40),
        (0.3, -0.9, 1.2),
        (-11 / 54, 2.5, -70 / 27, 35 / 27),
        (1631 / 55296, 175 / 512, 575 / 13824, 44275 / 110592, 253 / 4096),
    )
    _CK_C5 = (37 / 378, 0.0, 250 / 621, 125 / 594, 0.0, 512 / 1771)
    _CK_C4 = (2825 / 27648, 0.0, 18575 / 48384, 13525 / 55296, 277 / 14336, 0.25)

    def _integrate_rk45(self, t0, t1, y, order, loop, held, ctx):
        span = t1 - t0
        if not len(y):
            return list(y), 1, 0, False
        y = np.asarray(y, dtype=float)
        h = self._h0 if getattr(self, "_h0", None) else span
        h_min, h_max = self._step_limits(t0, t1)
        h = min(max(h, h_min), h_max)
        t = t0
        accepted = rejected = 0
        hit_min = False
        budget = self.solver["max_substeps"]

        while t < t1:
            h_min, h_max = self._step_limits(t, t1)
            h = min(max(h, h_min), h_max)
            if t + h <= t:
                self._failed_tolerance(t, h, math.inf)
            k = []
            for stage in range(6):
                ys = y.copy()
                for j, coeff in enumerate(self._CK_B[stage]):
                    if coeff:
                        ys += h * coeff * k[j]
                k.append(self._rhs(t + self._CK_A[stage] * h, ys, order, loop, held))

            y5 = y.copy()
            y4 = y.copy()
            for stage in range(6):
                c5, c4 = self._CK_C5[stage], self._CK_C4[stage]
                if c5:
                    y5 += h * c5 * k[stage]
                if c4:
                    y4 += h * c4 * k[stage]

            err = self._error_norm(y, y5, y5 - y4)

            if err <= 1.0:
                t = t1 if h >= t1 - t else t + h
                y = y5
                accepted += 1
            else:
                if h <= h_min:
                    self._failed_tolerance(t, h, err)
                rejected += 1

            # Step controller with the usual safety factor. Clamping the growth
            # stops one easy step from overshooting into a stiff region.
            factor = 0.9 * (err ** -0.2) if err > 0 else 5.0
            h = max(h_min, h * min(max(factor, 0.2), 5.0))
            budget -= 1
            if budget <= 0 and t < t1:
                raise SystemError(
                    f"the integrator used more than {self.solver['max_substeps']} "
                    f"substeps inside one macro step near t={t:.6g} s. The system "
                    "is probably stiff: switch the integrator to ros2, or raise "
                    "the tolerances.")
            ctx.check_cancel()

        self._h0 = h
        return y.tolist(), accepted, rejected, hit_min

    # A structure bigger than this is not written down. Colouring it would
    # need about as many evaluations as there are states, and the index arrays
    # alone would outweigh the dense matrix they were meant to save.
    STRUCTURE_LIMIT = 5_000_000

    def _plan_jacobian(self):
        """
        The structure every Jacobian in this run will be built on, or None.

        None means dense - one evaluation per state - which is what happens when
        it is asked for, when the integrator never builds a Jacobian, and when
        grouping the states would not save an evaluation. Otherwise each block
        contributes what it declares about itself, or all of its own states if
        it declares nothing, and the wiring contributes the rest: a block whose
        inputs can move, within one evaluation, when another block's state does
        depends on all of that block's states.
        """
        n = self._n_state
        if (not n or self.solver["integrator"] != "ros2"
                or self.solver.get("jacobian", "auto") == "dense"):
            return None
        slices = self._slices
        stateful = [name for name in sorted(self.blocks)
                    if slices[name][1] > slices[name][0]]
        width = {name: slices[name][1] - slices[name][0] for name in stateful}
        rows, cols, owners, size = [], [], [], 0
        for name in stateful:
            lo = slices[name][0]
            declared = self.blocks[name].jacobian_pattern()
            if declared is None:
                size += width[name] ** 2
                if size > self.STRUCTURE_LIMIT:
                    return None
                local = np.arange(width[name], dtype=np.int64)
                rows.append(np.repeat(local, width[name]) + lo)
                cols.append(np.tile(local, width[name]) + lo)
                continue
            local_rows = np.asarray(declared[0], dtype=np.int64)
            local_cols = np.asarray(declared[1], dtype=np.int64)
            if local_rows.ndim != 1 or local_rows.shape != local_cols.shape:
                raise SystemError(
                    f"{name}: jacobian_pattern() must return two flat "
                    f"sequences of the same length")
            if len(local_rows) and (
                    min(local_rows.min(), local_cols.min()) < 0 or
                    max(local_rows.max(), local_cols.max()) >= width[name]):
                raise SystemError(
                    f"{name}: jacobian_pattern() names a state outside the "
                    f"{width[name]} this block declares")
            size += len(local_rows)
            if size > self.STRUCTURE_LIMIT:
                return None
            rows.append(local_rows + lo)
            cols.append(local_cols + lo)
            owners.append(name)
        for source in stateful:
            s_lo, s_hi = slices[source]
            for target in sorted(self._reaches(source)):
                if target not in width:
                    continue
                size += width[target] * width[source]
                if size > self.STRUCTURE_LIMIT:
                    return None
                t_lo, t_hi = slices[target]
                rows.append(np.repeat(np.arange(t_lo, t_hi, dtype=np.int64),
                                      s_hi - s_lo))
                cols.append(np.tile(np.arange(s_lo, s_hi, dtype=np.int64),
                                    t_hi - t_lo))
        structure = JacobianStructure(
            n, np.concatenate(rows) if rows else (),
            np.concatenate(cols) if cols else (), owners)
        if structure.groups + 1 >= n:
            return None
        return structure

    def _reaches(self, source):
        """
        Every block whose inputs can move, inside one evaluation, when
        `source`'s state does.

        Anything `source` publishes may depend on its state. After that only a
        feedthrough output passes a change on - a port computed from state
        alone never sees its block's inputs - and a macro block's outputs are
        held across the whole step, so a change stops there.
        """
        reached, seen, frontier = set(), {source}, [(source, None)]
        while frontier:
            name, passing = frontier.pop()
            for connection in self.connections:
                if connection.src != name:
                    continue
                if passing is not None and connection.src_port not in passing:
                    continue
                block = self.blocks.get(connection.dst)
                if block is None or block.is_macro():
                    continue
                reached.add(connection.dst)
                if connection.dst in seen:
                    continue
                seen.add(connection.dst)
                through = (set(block.output_names()) -
                           set(self._nonft.get(connection.dst, ())))
                if through:
                    frontier.append((connection.dst, through))
        return reached

    def _describe_jacobian(self):
        """What `Result.jacobian` starts a run saying."""
        if self.solver["integrator"] != "ros2" or not self._n_state:
            return {}
        structure = self._jacobian_structure
        if structure is None:
            return {"structure": "dense", "states": self._n_state,
                    "evaluations": self._n_state}
        return {"structure": "sparse", "states": structure.n,
                "nonzeros": structure.nnz,
                "evaluations": structure.groups + 1,
                "declared_by": list(structure.owners)}

    def _perturbations(self, y):
        """How far each state is moved to difference it. The same rule as ever."""
        # A fixed perturbation floor overwhelms trace chemical inventories.
        # Scale each perturbation using that state's magnitude and tolerance.
        scale = np.maximum(np.maximum(np.abs(y),
                                      self._atol_array / self.solver["rtol"]),
                           1e-300)
        return np.maximum(math.sqrt(math.ulp(1.0)) * scale,
                          np.spacing(np.abs(y)))

    def _dense_jacobian(self, t, y, order, loop, held, f0, delta):
        """One evaluation of the model per state: the Jacobian this always built."""
        n = len(y)
        jac = np.empty((n, n))
        for j in range(n):
            moved = y.copy()
            moved[j] = y[j] + delta[j]
            fp = self._rhs(t, moved, order, loop, held)
            jac[:, j] = (fp - f0) / (moved[j] - y[j])
        return jac

    def _jacobian(self, t, y, order, loop, held, f0):
        """
        Numerical Jacobian by forward differences.

        Dense, it costs one evaluation of the model per state. On a structure,
        one per group of states that share no derivative plus one more to
        check the result - and a structure that fails the check is dropped for
        the rest of the run, with the reason kept for the result.
        """
        delta = self._perturbations(y)
        structure = getattr(self, "_jacobian_structure", None)
        if structure is None:
            return self._dense_jacobian(t, y, order, loop, held, f0, delta)
        jac = structure.build(self, t, y, order, loop, held, f0, delta)
        wrong = structure.check(self, t, y, order, loop, held, f0, delta, jac)
        if wrong is None:
            return jac
        row, taken, predicted = wrong
        label = self._state_labels[row]
        declared = ", ".join(structure.owners) or "the wiring"
        self._jacobian_structure = None
        self._jacobian_fallback = {
            "t": float(t),
            "message": (
                f"The Jacobian structure declared by {declared} left out a "
                f"dependency: near t = {t:.6g} s the derivative of {label} "
                f"moved by {taken:.6g} along a probe where the structure "
                f"predicted {predicted:.6g}. The rest of the run built dense "
                f"Jacobians, which costs one evaluation of the model per state "
                f"and changes nothing about the answer - but the declaration "
                f"is wrong, and should be fixed.")}
        return self._dense_jacobian(t, y, order, loop, held, f0, delta)

    # Up to this many states W is factorised by LAPACK as a dense matrix; above
    # it, by SuperLU even when it has no zeros in it. OpenBLAS starts threads
    # for mid-sized factorisations, and on a 32-core machine a 320-state one
    # took 140 ms that way against 2.4 ms in SuperLU and 1.3 ms on one thread.
    DENSE_LIMIT = 64

    def _factorise(self, jac, hg):
        """
        Factorise W = I - hg*J once, and hand back what solves with it.

        Raises ConvergenceError for a singular W, which the integrator answers
        by refreshing its Jacobian or shortening the step.
        """
        if isinstance(jac, np.ndarray):
            n = len(jac)
            w = np.eye(n) - hg * jac
            if n <= self.DENSE_LIMIT:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", LinAlgWarning)
                    lu, pivots = _dense_factor(w, check_finite=False)
                if not bool(np.isfinite(lu).all()) or \
                        float(np.abs(np.diagonal(lu)).min()) < 1e-300:
                    raise ConvergenceError("singular matrix in the implicit solve")
                return lambda b: _dense_solve((lu, pivots), b, check_finite=False)
            w = csc_matrix(w)
        else:
            data = -hg * jac.data
            slots = getattr(jac, "diagonal_slots", None)
            if slots is None:
                column_of = np.repeat(np.arange(jac.shape[1]), np.diff(jac.indptr))
                slots = np.flatnonzero(jac.indices == column_of)
            data[slots] += 1.0
            w = csc_matrix((data, jac.indices, jac.indptr), shape=jac.shape)
        try:
            factor = _sparse_factor(w)
        except RuntimeError as error:
            raise ConvergenceError(
                f"singular matrix in the implicit solve: {error}") from None
        return factor.solve

    def _integrate_ros2(self, t0, t1, y, order, loop, held, ctx):
        """
        ROS2: a two-stage Rosenbrock method, second order, with a first-order
        embedded estimate for step control.

            W k1 = h f(t, y)                 W = I - h*gamma*J
            W k2 = h f(t+h, y + k1) - 2 k1
            y_new = y + 3/2 k1 + 1/2 k2      embedded: y + k1

        Two linear solves per step and no Newton iteration, which is what keeps
        it cheap. gamma = 1 - sqrt(2)/2 is a root of gamma^2 - 2*gamma + 1/2, so
        R(inf) = 0 and the method is L-stable: a reaction whose relaxation time
        is nanoseconds stops forcing nanosecond steps once it has settled. That
        is the whole reason a radiolysis network is tractable over an hour of
        simulated time.
        """
        n = len(y)
        if n == 0:
            return list(y), 1, 0, False
        y = np.asarray(y, dtype=float)
        span = t1 - t0
        h = self._h0 if getattr(self, "_h0", None) else span * 0.01
        h_min, h_max = self._step_limits(t0, t1)
        h = min(max(h, h_min), h_max)
        gamma = 1.0 - math.sqrt(2.0) / 2.0
        t = t0
        accepted = rejected = 0
        hit_min = False
        budget = self.solver["max_substeps"]

        # The Jacobian is the expensive part of this method by a long way: it
        # costs n more evaluations of the whole model than the step itself
        # does, and profiling a five-second run put 93 per cent of the time in
        # here. Rebuilding it every step is not what a stiff solver has to do -
        # J only has to be close enough to keep the linear algebra useful,
        # since the error estimate below judges the step either way. So it is
        # kept and reused, and dropped the moment it stops earning its place:
        # after `jacobian_age` accepted steps, or as soon as a step is rejected
        # or a factorisation fails, both of which are what a stale J looks like.
        #
        # W is a different matter. It is I - h*gamma*J, so it goes stale when
        # *h* moves as well, and re-forming it costs one decomposition and no
        # model evaluations at all - cheap next to the Jacobian. It is
        # therefore refactorised on any change of step size, and only the
        # Jacobian inside it is allowed to age.
        #
        # Setting `jacobian_age` to 0 rebuilds on every step, which is what
        # this did before and is the setting to reach for if a result ever
        # looks like it turns on this.
        max_age = int(self.solver.get("jacobian_age", 25))
        jac = None
        jac_age = 0
        solve = None
        lu_h = None

        while t < t1:
            h_min, h_max = self._step_limits(t, t1)
            h = min(max(h, h_min), h_max)
            if t + h <= t:
                self._failed_tolerance(t, h, math.inf)
            f0 = self._rhs(t, y, order, loop, held)
            if jac is None or jac_age >= max_age:
                jac = self._jacobian(t, y, order, loop, held, f0)
                jac_age = 0
                solve = None

            if solve is None or lu_h != h:
                try:
                    solve = self._factorise(jac, h * gamma)
                    lu_h = h
                except ConvergenceError:
                    budget -= 1
                    if budget <= 0:
                        raise ConvergenceError("ros2 exhausted its linear-solve budget")
                    ctx.check_cancel()
                    if jac_age > 0:
                        # A singular W on an aged Jacobian is the Jacobian's
                        # fault more often than the step's. Ask for a fresh one
                        # at the same step before giving up any ground.
                        jac = None
                        continue
                    h *= 0.5
                    rejected += 1
                    solve = None
                    if h < h_min:
                        raise
                    continue

            k1 = solve(h * f0)
            y1 = y + k1
            f1 = self._rhs(t + h, y1, order, loop, held)
            k2 = solve(h * f1 - 2.0 * k1)
            y_new = y + 1.5 * k1 + 0.5 * k2

            # The embedded solution is y + k1, so the difference between the two
            # is half of (k1 + k2).
            err = self._error_norm(y, y_new, 0.5 * (k1 + k2))

            if err <= 1.0:
                t = t1 if h >= t1 - t else t + h
                y = y_new
                accepted += 1
                jac_age += 1
            else:
                if h <= h_min:
                    self._failed_tolerance(t, h, err)
                rejected += 1
                # A step this method could not take is the first sign that the
                # Jacobian it was taken with no longer describes the model.
                # Shrinking h as well, rather than only refreshing J, is what
                # keeps this from retrying its way around the budget.
                jac = None
            # Exponent 1/2: order two, error estimate of order one.
            factor = 0.9 * (err ** -0.5) if err > 0 else 4.0
            h = max(h_min, h * min(max(factor, 0.25), 4.0))
            budget -= 1
            if budget <= 0 and t < t1:
                raise SystemError(
                    f"the stiff integrator used more than "
                    f"{self.solver['max_substeps']} substeps inside one macro "
                    f"step near t={t:.6g} s. Check for a rate constant or a time "
                    "constant far outside the range you meant.")
            ctx.check_cancel()

        self._h0 = h
        return y.tolist(), accepted, rejected, hit_min

    # -- the run loop --------------------------------------------------------
    def _validate_solver(self):
        if self.solver["integrator"] not in ("rk4", "rk45", "ros2"):
            raise SystemError("Unknown integrator: " + str(self.solver["integrator"]))
        for key in ("dt", "rtol", "atol", "loop_tol", "loop_damping"):
            value = self.solver[key]
            if not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
                raise SystemError(f"solver {key} must be finite and greater than zero")
        for key in ("t_start", "t_end"):
            _finite([self.solver[key]], f"solver {key}")
        for key in ("max_step", "min_step"):
            value = self.solver.get(key)
            if value is not None and (not isinstance(value, (int, float)) or
                                      not math.isfinite(value) or value <= 0):
                raise SystemError(f"solver {key} must be finite and positive, or None")
        if (self.solver.get("max_step") and self.solver.get("min_step") and
                self.solver["min_step"] > self.solver["max_step"]):
            raise SystemError("solver min_step must not exceed max_step")
        if self.solver["coupling_time"] not in ("start", "end"):
            raise SystemError("solver coupling_time must be 'start' or 'end', "
                              f"not {self.solver['coupling_time']!r}")
        if self.solver.get("jacobian", "auto") not in ("auto", "dense"):
            raise SystemError("solver jacobian must be 'auto' or 'dense', not "
                              f"{self.solver.get('jacobian')!r}")
        if self.solver["coupling"] not in ("explicit", "picard"):
            raise SystemError("solver coupling must be 'explicit' or 'picard', "
                              f"not {self.solver['coupling']!r}")
        if not 0 < _number(self.solver["coupling_relax"]) <= 2:
            raise SystemError("solver coupling_relax must be greater than zero "
                              "and at most 2; below 1 damps a loop that "
                              "oscillates, above 1 accelerates one that crawls")
        if not _number(self.solver["coupling_tol"]) > 0:
            raise SystemError("solver coupling_tol must be finite and greater "
                              "than zero")
        for key in ("max_substeps", "substeps", "loop_iters", "jacobian_age",
                    "coupling_iters"):
            value = self.solver[key]
            if not isinstance(value, int) or value < (0 if key == "jacobian_age" else 1):
                raise SystemError(f"solver {key} must be a valid integer")
        overrides = self.solver.get("atol_by_state") or {}
        if not isinstance(overrides, dict):
            raise SystemError("atol_by_state must map exact block:state names to tolerances")
        for name, value in overrides.items():
            if not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
                raise SystemError(f"atol_by_state[{name!r}] must be finite and positive")

    def run(self, t_end=None, dt=None, t_start=None, log=None, cancel=None,
            on_step=None, workdir=None, record=None, resume=None):
        """
        Advance the whole system and return a Result.

        t_end/dt/t_start override the stored solver settings when given. `dt` is
        the macro step: how often signals are recorded, how long a macro block's
        inputs are held, and the outer step the integrator subdivides.

        `on_step(t, fraction)` is called once per macro step for progress, and
        `cancel()` is polled throughout; returning True unwinds the run and the
        partial Result comes back with .cancelled set.
        """
        if t_start is not None:
            self.solver["t_start"] = float(t_start)
        if t_end is not None:
            self.solver["t_end"] = float(t_end)
        if dt is not None:
            self.solver["dt"] = float(dt)

        if _MISSING_NUMERICS is not None:
            raise Unavailable(
                f"integrating a system needs NumPy and SciPy, and this Python "
                f"({sys.executable}) has not got them: {_MISSING_NUMERICS}. "
                f"Install them with `pip install -r requirements.txt`.")
        self._validate_solver()

        t0 = self.solver["t_start"]
        if resume is not None:
            # A continued run starts where the last one stopped, whatever
            # t_start says. Setting both would be two answers to the same
            # question, and the record is the one that knows.
            #
            # Only the protocol is checked here, because the rest of the
            # record is checked against a state layout that does not exist
            # yet. The interval is checked after that, so a record from
            # another model is told which it is rather than being turned away
            # for ending at the wrong time.
            if not isinstance(resume, dict) or                     resume.get("protocol") != "g4restart/1":
                raise SystemError(
                    "that is not a restart record. A run is continued from "
                    "what `Result.restart` carried out of the previous one.")
            t0 = float(resume["t"])
        t_final = self.solver["t_end"]
        step = self.solver["dt"]
        if step <= 0:
            raise SystemError("the macro step dt must be greater than zero.")
        if resume is None and t_final <= t0:
            raise SystemError("the end time must be after the start time.")

        errors = self.errors()
        if errors:
            raise SystemError("This system cannot run yet:\n  - " +
                              "\n  - ".join(errors))

        # Emptied first, then handed to the context: a second run of the same
        # study starts from the study's own compositions, not from wherever
        # the first run's burn left them.
        self.materials = MaterialState()
        ctx = RunContext(log=log, cancel=cancel, workdir=workdir,
                         materials=self.materials)
        order, loop = self._schedule()
        self._layout_state()
        self._layout_feedthrough()
        self._mark_connected_inputs()
        self._h0 = None
        self._left_endpoint = None
        y = self._initial_state()
        self._start_state, self._start_notes = None, []
        self._jacobian_structure = self._plan_jacobian()
        self._jacobian_fallback = None

        names = list(record) if record is not None else self.signal_names()
        # Every wire that maps a mesh field reports what the carry left open,
        # as a signal of its own that the balances are collected from.
        self._transfers = {}
        if record is None:
            names += [f"{c.dst}.{c.dst_port}.transfer_balance"
                      for c in self.connections if c.map is not None]
            # And what a block records beside its ports: a meshing engine's
            # mesh_deficit for each body (stage 6b).
            names += [recorded for name in sorted(self.blocks)
                      for recorded in getattr(self.blocks[name],
                                              "recorded_names", list)()]
        result = Result(names)
        result.solver_settings = json.loads(json.dumps(self.solver))
        result.jacobian = self._describe_jacobian()
        if loop:
            result.messages.append(
                "Algebraic loop solved by iteration: " + ", ".join(sorted(loop)))

        macro_blocks = [n for n in self.blocks if self.blocks[n].is_macro()]
        initial_blocks = [n for n in self.blocks if self.blocks[n].is_initial()]
        post_blocks = [n for n in self.blocks if self.blocks[n].is_post()]
        initial_groups = self._exchange_groups(macro_blocks + initial_blocks)
        macro_groups = self._exchange_groups(macro_blocks)
        post_groups = self._exchange_groups(post_blocks)
        self._check_repeatable(initial_groups + macro_groups + post_groups)
        self._claim_materials()
        held_specs = {f"{n}.{p.name}": p
                      for n in macro_blocks + initial_blocks + post_blocks
                      for p in self.blocks[n].output_specs()}
        held = {key: RANKS[p.rank].default(p) for key, p in held_specs.items()}
        # What shape each held answer is, for everything that has to blend,
        # compare or save one without looking inside it.
        self._held_ranks = {key: p.rank for key, p in held_specs.items()}
        # Which held answers are conservation residuals, by what the catalogue
        # says their quantity is and never by what the port is called.
        self._residual_keys = {key for key, p in held_specs.items()
                               if _is_residual(p.quantity)}
        self._sweep_balances = result.sweep_balances
        self._balance_counts = {}
        # Which blocks have been asked for their answers so far this run, and
        # who is in the algebraic loop; see `_answered`.
        self._asked = set()
        self._lagged = None             # a lagged wire's step values are this run's alone (stage 9, M1-2d)
        self._loop_members, self._loop_asked = set(loop), set()
        if resume is not None:
            # After configure(), which empties every inventory, and after
            # `held` exists, because a held response is part of where the run
            # was: an engine asked every third step must not be re-asked on
            # the first step after a restart merely because nothing was held.
            t0, y = self._apply_restart(resume, held)
            # What the restored blocks say of the door that told them (M3-5).
            result.messages.extend(self._restart_said)
            # Their held answers came out of the record, from the run that
            # asked them. An engine asked every third step is not re-asked on
            # the first step after a restart, and its answer still stands.
            self._asked.update(macro_blocks + initial_blocks)
            if t_final <= t0:
                raise SystemError(
                    f"this run would end at t = {t_final:g}, but the restart "
                    f"record it continues already reached t = {t0:g}. Raise "
                    f"t_end past there, or the run has nothing left to do.")
            result.messages.append(
                f"Continued from a restart record at t = {t0:g} s. The state, "
                f"the held engine responses, the carried inventories and the "
                f"shared compositions all came from it, so this run is the "
                f"tail of the one that wrote it and not a fresh study.")
        looped = sorted({name for group in initial_groups + macro_groups + post_groups
                         if len(group) > 1 or self._self_coupled(group[0])
                         for name in group})
        if macro_blocks:
            result.messages.append(
                "External engines exchange in dependency order at coupling boundaries. "
                "Their response is held or approximated between calls; verify coupling "
                "accuracy by reducing dt independently of the ODE tolerances.")
        if looped:
            result.messages.append(
                "Coupling loop solved by iteration each macro step: "
                + ", ".join(looped) + ". Converged residuals are reported "
                "below; a coupling tolerance is not an accuracy guarantee, so "
                "confirm the answer against a smaller dt as well.")
        wall0 = time.time()
        t = t0
        grid_index = 1
        index = 0

        try:
            while t < t_final:
                ctx.check_cancel()
                grid_time = min(t0 + grid_index * step, t_final)
                if grid_time <= t:
                    raise SystemError("dt is too small to advance the simulation clock")
                event = self._next_event(t, grid_time)
                t_next = event if event is not None else grid_time
                ctx.t, ctx.step = t, index
                # At a scheduled edge the old segment sees its left limit;
                # the next segment starts with the new source value.
                self._left_endpoint = event
                y_before = list(y)
                # A step is all-or-nothing. If it is abandoned part way -
                # cancelled, or refused by a solver - the engines go back to
                # where it found them, so the last recorded state and what
                # they carry still describe the same moment.
                # A resumed run has already been initialised - by the run
                # that wrote the record. Asking the precompute engines again
                # would re-evaluate them at the restart time and overwrite the
                # answers the record restored, and an engine whose answer
                # depends on when it was asked would quietly give a different
                # one. Initialisation happens once per study, not once per
                # sitting.
                first = index == 0 and resume is None
                stepping = (initial_groups if first else macro_groups)
                at_entry = self._snapshot_blocks(
                    [name for group in stepping for name in group], held)
                self._start_state = None
                try:
                    reached, used, worst, acc, rej, hit_min = self._macro_step(
                        t, t_next, y, stepping, order, loop, held, ctx, first=first)
                    # Inside the rewind, because a state that came back
                    # non-finite is a step that did not happen. Leaving the
                    # engines at t_next while the last good state is still at
                    # t would put the two out of step in the restart record
                    # written on the way out.
                    _finite(reached, f"accepted state at t={t_next:g}")
                except BaseException:
                    self._restore_blocks(at_entry, held)
                    raise
                y = reached
                if first and self._start_state is not None:
                    # The step began from the start set again on the engines'
                    # first answer (M3-1): that is the state t0 records.
                    y_before = self._start_state
                    result.messages.extend(self._start_notes)
                result.note_coupling(t, used, worst)
                # Recorded at the start of the step, from the state the step
                # started at and the exchange it settled on.
                out, _ = self._evaluate(t, y_before, order, loop, held)
                self._record(result, t, out, y_before)
                self._left_endpoint = None
                result.steps += acc
                result.rejected += rej
                if hit_min:
                    result.stiff_warning = True

                t = t_next
                if t >= grid_time:
                    grid_index += 1
                if event is not None:
                    self._h0 = None
                index += 1
                if on_step:
                    on_step(t, (t - t0) / (t_final - t0))

            ctx.t, ctx.step = t, index
            used, worst = self._exchange(post_groups, t, t, y, order, loop,
                                         held, ctx)
            self._commit_blocks([n for g in post_groups for n in g], t, t)
            result.note_coupling(t, used, worst)
            out, _ = self._evaluate(t, y, order, loop, held)
            self._record(result, t, out, y)

        except Cancelled:
            result.cancelled = True
            result.messages.append(f"Cancelled at t = {t:.6g} s.")
        finally:
            self._left_endpoint = None
            # Before `finish`, which is where a bridge lets go of whatever it
            # was holding. Written from the last *accepted* step: an abandoned
            # one has already put the engines back, so t, y and the
            # inventories describe the same moment.
            try:
                result.restart = self._restart_record(t, y, held)
            except Exception as e:
                result.messages.append(
                    f"This run cannot be continued from: {e}")
            for name in sorted(self.blocks):
                try:
                    self.blocks[name].finish(ctx)
                except Exception as e:
                    result.messages.append(f"{name}: cleanup failed: {e}")
            # A mapping service holds two solver-library processes open across
            # the run; they go when the run does, however it ended.
            mapping = sys.modules.get("g4mapping")
            if mapping is not None:
                try:
                    carried = mapping.provenance()
                    if carried:
                        result.provenance["mapping"] = carried
                    mapping.close_all()
                except Exception as e:
                    result.messages.append(f"mapping: cleanup failed: {e}")
            result.wall_time = time.time() - wall0

        if self._jacobian_fallback is not None:
            result.jacobian.update(structure="dense",
                                   fell_back_at=self._jacobian_fallback["t"])
            result.messages.append(self._jacobian_fallback["message"])

        if looped:
            sweeps, residual = result.coupling_effort()
            result.messages.append(
                f"Coupling converged: at worst {sweeps} sweeps in one macro "
                f"step, leaving a relative residual of {residual:.3g} against "
                f"a tolerance of {self.solver['coupling_tol']:g}.")

        # What actually produced the numbers: the solver each engine drove,
        # its version, and the data library it read. Collected off the blocks
        # rather than declared by the study, because a study says which engine
        # it wants and only the engine knows which build answered.
        for name in sorted(self.blocks):
            recorded = getattr(self.blocks[name], "provenance", None)
            if recorded:
                result.provenance[name] = dict(recorded)
            windows = getattr(self.blocks[name], "windows", None)
            if windows:
                result.windows[name] = [dict(w) for w in windows]
                missed = sum(1 for w in windows if not w["converged"])
                balances = [abs(w["balance"]) for w in windows if "balance" in w]
                result.messages.append(
                    f"{name} ran a coupled solve of {len(windows)} windows: "
                    f"{missed} ended at its iteration limit unconverged"
                    + (f"; the heat its two sides computed across the interface "
                       f"differed by at worst {max(balances):.3g} of the larger"
                       if balances else "") + ".")
        # A transient engine answers its state at the END of each step, and
        # the run records every per_step answer at the step's start - so its
        # sample at t holds its state at t + dt. Said in the run's own
        # messages, which a saved run keeps; the times are not moved (stage 8,
        # M3; review 37, AK1 - recording at the step's end is stage 9's call).
        for name in sorted(self.blocks):
            if getattr(self.blocks[name], "answers_at_step_end",
                       lambda: False)():
                result.messages.append(
                    f"{name} answers each step with its state at the step's "
                    f"end, and the run records every per_step answer at the "
                    f"step's start: its sample at t holds its state at t + dt, "
                    f"and its last two samples are equal - read its times one "
                    f"step later.")
        # And where a block's last samples hold an answer from before the
        # last sample - a per_step engine's last step - said by the block,
        # not guessed from two equal numbers (stage 7, Gate on milestone 2).
        if result.t:
            for name in sorted(self.blocks):
                for port, at in getattr(self.blocks[name], "held_since",
                                        dict)().items():
                    if at is not None and at < result.t[-1]:
                        result.held[f"{name}.{port}"] = float(at)
        # Which recorded field each reduction read, off its wire.
        for conn in self.connections:
            block = self.blocks.get(conn.dst)
            source = f"{conn.src}.{conn.src_port}"
            if (getattr(block, "TYPE", "") == "reduce" and conn.dst_port == "in"
                    and source in result.fields):
                result.read_from[f"{conn.dst}.out"] = source
        self._collect_noise(result)
        self._collect_balances(result)
        for block in self.blocks.values():
            said = getattr(block, "withheld_signals", None)
            if said is not None:
                result.withheld.update(said())
        if result.provenance:
            result.messages.append(
                "Produced by: " + "; ".join(
                    f"{name} - " + ", ".join(f"{k} {v}" for k, v
                                             in sorted(entry.items()))
                    for name, entry in sorted(result.provenance.items())) +
                ". A number without the version of the code that made it is "
                "not a reproducible result.")

        matter = self.materials.summary()
        if matter:
            result.messages.append(
                "Shared composition at the end of the run: " +
                "; ".join(matter) + ". Every block reading a composition read "
                "these, so the transport, properties and chemistry all saw "
                "the same matter the depletion produced.")

        if result.invalid_signals:
            result.messages.append("Undefined/non-finite reported quantities: " +
                                   ", ".join(sorted(result.invalid_signals)))

        if result.stiff_warning and self.solver["integrator"] != "ros2":
            result.messages.append(
                "The step size kept collapsing to its floor. That is what a stiff "
                "system looks like - switch the integrator to ros2.")
        return result

    def _collect_noise(self, result):
        """The statistical spread each engine reported about its own answer.

        A Monte Carlo answer has an error bar the code itself computed, and it
        is the one error source no amount of mesh refinement touches. Kept
        under the same `quantity@region` name the value has, so a reader
        holding a number can ask for its noise without knowing which engine
        produced it or how that engine spells uncertainty.

        Read off the coefficient sink because that is where an engine's
        coefficients land - `monte_carlo_std_dev` by that exact name, which is
        what the OpenMC bridge writes.
        """
        seen = []
        for name in sorted(self.blocks):
            sink = getattr(self.blocks[name], "coefficient_sink", None)
            # Every engine in a compiled study points at the *same* model, so
            # walking the blocks would read one dictionary once per engine.
            # Compared by identity rather than value: two sinks holding equal
            # coefficients are still two sinks.
            if sink is None or any(sink is other for other in seen):
                continue
            seen.append(sink)
            spread = (getattr(sink, "coefficients", {}) or {}).get(
                "monte_carlo_std_dev")
            if not isinstance(spread, dict):
                continue
            for quantity, per_region in spread.items():
                if isinstance(per_region, dict):
                    for region, value in per_region.items():
                        try:
                            result.noise[f"{quantity}@{region}"] = abs(float(value))
                        except (TypeError, ValueError):
                            continue
                else:
                    try:
                        result.noise[str(quantity)] = abs(float(per_region))
                    except (TypeError, ValueError):
                        continue

    def _collect_balances(self, result):
        """The worst each declared conservation residual reached, over the run.

        A quantity the catalog marks `balance=True` is one that ought to be
        zero, and how far from zero it got is how much of the physics the model
        failed to account for. Collected here rather than left in the recorded
        series because the question a reader has is "did anything fail to
        close", and answering it should not require knowing which signals are
        residuals - that is the catalog's job and it already knows.

        A converged answer whose interface balance is open is converged onto
        the wrong thing, so this leaves a run beside the convergence evidence
        rather than instead of it.
        """
        try:
            import g4catalog
        except Exception:
            return
        residuals = {name for name, quantity in g4catalog.QUANTITIES.items()
                     if getattr(quantity, "balance", False)}
        if not residuals:
            return
        for signal in result.data:
            quantity = signal.rsplit(".", 1)[-1].split("@", 1)[0]
            if quantity not in residuals:
                continue
            series = [abs(v) for v in result.data[signal]
                      if isinstance(v, (int, float)) and math.isfinite(v)]
            if series:
                result.balances[signal] = max(series)
        if result.balances:
            worst = max(result.balances.items(), key=lambda pair: pair[1])
            result.messages.append(
                f"Conservation residuals reported: {len(result.balances)}, "
                f"the worst {worst[1]:.3g} on {worst[0]}. These are relative "
                f"and should sit at rounding; a converged answer whose "
                f"balance is open is converged onto the wrong thing.")

    def _record(self, result, t, out, state):
        values = dict(out)
        transfers = getattr(self, "_transfers", None) or {}
        values.update(transfers)
        # A mapped wire into an engine asked once - before the clock or after
        # it - carries nothing until that engine is asked, so its transfer
        # balance is not there yet rather than undefined. An engine asked
        # after the clock is asked at the end of the run.
        asked = getattr(self, "_asked", set())
        pending = {f"{c.dst}.{c.dst_port}.transfer_balance"
                   for c in self.connections
                   if c.map is not None and c.dst not in asked
                   and f"{c.dst}.{c.dst_port}.transfer_balance" not in transfers}
        # A block's recorded values beside its ports; one it names and has
        # not yet made - a mesh not made yet - is not there yet.
        for name in sorted(self.blocks):
            block = self.blocks[name]
            recorded = getattr(block, "recorded_values", dict)()
            values.update(recorded)
            pending.update(n for n in getattr(block, "recorded_names", list)()
                           if n not in recorded)
            # And a block's ports with nothing answered on them yet - an engine
            # before its first call, a reduction of its field: recorded as they
            # always were, the placeholder they hold for whoever is wired to
            # them, and marked as not there yet, so that a goal's reading
            # starts at the first answer (stage 7, Gate's placement on
            # milestone 1's review). Never a NaN in the record: the record is
            # what it was, and only its readers changed.
            for port in getattr(block, "not_yet", tuple)():
                pending.add(f"{name}.{port}")
        for name in sorted(self.blocks):
            lo, hi = self._slices[name]
            if hi == lo:
                continue
            for offset, sname in enumerate(self.blocks[name].state_names()):
                values[f"{name}:{sname}"] = state[lo + offset]
        result.record(t, values, pending)
        # Whatever a block keeps for the record as a distribution, beside the
        # scalars under the same signal name - a coupled model's reaction heat
        # and stress through a body, which have a number on a port and a shape
        # nowhere else. Computing a profile and then storing only its average
        # is how "where was it hottest" becomes unanswerable after the run.
        # Kept, not sent: no block reads another's record.
        shapes = {}
        for name in sorted(self.blocks):
            for port, field in getattr(self.blocks[name], "recorded_fields",
                                       {}).items():
                shapes[f"{name}.{port}"] = field
        # And what each profile port is carrying, under its own signal name. The
        # same object as any shadow above, so nothing is stored twice.
        for name, port in getattr(self, "_profile_outputs", ()):
            value = out.get(f"{name}.{port}")
            if value is not None:
                # Held to its port on the way into the result too, so a field
                # nothing reads is not a field nothing checks.
                spec = self._output_specs.get(name, {}).get(port)
                trouble = RANKS[spec.rank if spec else "profile"].problems(
                    value, f"output {name}.{port}", spec)
                if trouble:
                    raise SystemError("; ".join(trouble))
                shapes[f"{name}.{port}"] = value
        if shapes:
            result.record_fields(t, shapes)

    # -- persistence ---------------------------------------------------------
    def to_dict(self):
        return {
            "format": "g4system-scenario",
            "version": MODULE_VERSION,
            "name": self.name,
            "description": self.description,
            "solver": dict(self.solver),
            "blocks": [self.blocks[n].to_dict() for n in sorted(self.blocks)],
            "connections": [c.to_dict() for c in self.connections
                            if not c.derived],
        }

    def save(self, path):
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(self.to_dict(), fh, indent=2)
        return path

    @classmethod
    def from_dict(cls, data):
        if data.get("format") != "g4system-scenario":
            raise SystemError("that file is not a system scenario.")
        model = cls(data.get("name", "Untitled system"))
        model.description = data.get("description", "")
        model.solver.update(data.get("solver", {}))
        for entry in data.get("blocks", []):
            block = make_block(entry["type"], entry["name"], entry.get("params"))
            block.pos = tuple(entry.get("pos", (0.0, 0.0)))
            block.notes = entry.get("notes", "")
            model.add(block)
        for entry in data.get("connections", []):
            model.connect(entry["src"], entry["src_port"],
                          entry["dst"], entry["dst_port"],
                          entry.get("scale", 1.0), entry.get("offset", 0.0),
                          entry.get("reduce"), entry.get("map"),
                          entry.get("lag", 0), entry.get("start"))
        return model

    @classmethod
    def load(cls, path):
        with open(path, encoding="utf-8") as fh:
            return cls.from_dict(json.load(fh))

    def __repr__(self):
        return (f"<System {self.name!r}: {len(self.blocks)} blocks, "
                f"{len(self.connections)} connections>")
