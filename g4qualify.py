"""
Whether a number this app produced is converged, and what it is worth.

Every other module here is about getting an answer. This one is about the
question that comes immediately after it: *how much of that answer is the
physics, and how much is the mesh you happened to choose?*

An answer from a discretised model is not one number. It is the exact answer
plus a discretisation error that depends on how finely the body was cut, how
long the steps were, and how hard the coupling loop was made to work - and
none of those three is visible in the answer itself. A ten-cell wall and a
forty-cell wall both report a peak temperature to seven figures. Only one of
those figures is usually real.

The classical way to find out is to solve the same problem more than once at
different resolutions and read the *difference* rather than the values. If the
scheme is converging at its formal order, the differences shrink by a known
factor each time, so three levels are enough to say three things at once: what
order the scheme is actually achieving here (`observed_order`), what the
answer would be at zero mesh size (`extrapolate`), and how far the finest run
still is from it (`band`). That is Richardson extrapolation and Roache's Grid
Convergence Index, and the reason this module implements the general
non-constant-ratio form rather than the textbook `r = 2` one is that a real
refinement ladder for a coupled model rarely doubles cleanly: `nodes` is an
integer, `dt` has to divide the schedule, and a tolerance moves in decades.

Three warnings are built into the types here rather than left to a reader.

**An observed order is a measurement, not a property.** A second-order scheme
reports p = 2 only inside its asymptotic range. Outside it - too coarse, or so
fine that round-off and solver tolerance dominate the differences - p comes
back as anything at all, and an extrapolation built on it is arithmetic
without meaning. `Ladder.asymptotic` is what says whether the three levels
were actually in that range, and every number derived from a ladder that was
not says so.

**Convergence has a direction and can be absent.** The convergence ratio
R = (f3 - f2)/(f2 - f1) separates the three cases that look alike in a table:
0 < R < 1 is monotone convergence, -1 < R < 0 is oscillatory convergence
(where the band has to be widened, because the answer is bracketed rather than
approached), and |R| >= 1 is divergence, where refining made things worse and
no extrapolation is honest.

**A band is not an uncertainty.** What comes out of the ladder is the
discretisation error alone. Monte Carlo noise, uncertain material data, and
physics the model leaves out entirely are three other things, and adding them
into one number destroys the only information that would tell a user which one
to go and fix. `Estimate` keeps all four apart and `Estimate.dominant` says
which is in charge - which on a cooled plate is not the mesh: a ten per cent
uncertainty in the film coefficient, which is what a convection correlation
actually is, moves the answer a hundred times further than the mesh does.

**A difference below the solver's tolerance is not a difference.** A steady
body refined in *time* gives three answers agreeing to nine figures and
disagreeing in the tenth, and an order taken from those differences is
arithmetic on the integrator's rounding. `Ladder` carries a floor for that
reason, and below it reports the knob as resolved and offers no order at all -
not a wrong one, none, because nothing downstream can read what is not there.

**Converged is not the only claim.** `Estimate.qualified` asks for three
things at once, because each alone is one somebody could believe too much of:
an answer converged to six figures whose conservation residual is open is
converged onto the wrong thing; one whose accounting closes on a mesh too
coarse to resolve the gradient is adding up the wrong numbers correctly; and
either without its assumptions is a number without the conditions it holds
under. Reproducibility joins them where it was measured - and `None` where it
was not, because a claim nobody checked is not a weak claim, it is not a claim.
The residuals themselves come from `conservation.ledger`, which integrates
what crossed each body's boundary and compares it with what the body is
holding - a measurement of the run rather than an identity of one piece.

**And uncertain inputs are not automatically independent.** Two properties out
of one fit move together, and drawing them apart understates the spread where
they reinforce. A `vary` entry states a rank correlation, and it is induced by
reordering the draws rather than changing them, so every marginal comes out
exactly as declared. Where the correlations stated cannot all hold at once the
sampler says so rather than quietly falling back to independence, which would
answer a question nobody asked.

**Refinement has a price, and it is half the decision.** A band of 0.01% that
would take four hours to halve is a different answer from one that would take
four seconds, and a convergence table says nothing about which. `cost_exponent`
fits the growth through the levels that were timed and `next_level_cost` prices
one more halving - one, and no further, because an exponent over four points
predicts the fifth reasonably and the tenth not at all.

References: P. J. Roache, *Verification and Validation in Computational
Science and Engineering* (1998), and the ASME V&V 20 procedure, which is where
the safety factor of 1.25 for three or more levels comes from.
"""

import math

MODULE_VERSION = 2

# Roache's safety factor. 1.25 where three or more levels establish an
# observed order; 3.0 where the order had to be assumed because they did not.
SAFE_WITH_ORDER = 1.25
SAFE_ASSUMED_ORDER = 3.0

# What an observed order has to be within, relative to the formal one, before
# the three levels are called asymptotic. Roache's own rule of thumb is that p
# should be "close to" formal; 30% is the window used here, and it is stated
# rather than hidden because a reader may reasonably want a tighter one.
ORDER_WINDOW = 0.30

# Below this, "converging" is not a useful description of what the differences
# are doing: an order of 0.05 means halving the mesh bought three per cent of
# the remaining error, and no extrapolation built on it should be presented as
# an answer.
LOWEST_USEFUL_ORDER = 0.2


class Knob:
    """One setting that can be refined, and which way makes it finer.

    A refinement ladder needs a representative *size* per level, not just a
    parameter value, because the whole method is about how the error scales
    with that size. Cells and steps run opposite ways - forty nodes is finer
    than ten, a tenth of a second is finer than a second - and getting that
    backwards silently inverts every ratio, turning convergence into
    divergence in the report without anything failing.

    So each knob says which way it runs, once, here:

        `finer="up"`    more of it is finer: nodes, cells, batches, particles
        `finer="down"`  less of it is finer: dt, rtol, a coupling tolerance

    `size` is then a representative h in arbitrary units - only the *ratios*
    between levels are ever used, so it does not matter that a node count and
    a timestep are not comparable quantities.
    """

    def __init__(self, target, levels, finer="up", label=None, formal_order=None):
        self.target = str(target)
        self.levels = [float(v) for v in levels]
        if finer not in ("up", "down"):
            raise ValueError(f"{target}: `finer` is 'up' or 'down', not {finer!r}")
        self.finer = finer
        self.label = label or self.target.split(".")[-1]
        # What the scheme is supposed to achieve on this knob, where that is
        # known: the 1D stacks and the transport solve are second order in
        # space, the ROS2 integrator is second order in time. Left None for a
        # knob whose formal order is not a stated property - a solver
        # tolerance has no mesh order at all - and then the observed order is
        # reported without being judged against anything.
        self.formal_order = formal_order
        # The level the study itself runs at, filled in by whoever built the
        # ladder from a study. It is what every knob's correction is measured
        # from, so that several ladders can be added together.
        self.baseline = None
        if len(self.levels) < 2:
            raise ValueError(f"{target}: a ladder needs at least two levels")
        if any(v <= 0 for v in self.levels):
            raise ValueError(f"{target}: refinement levels must be positive")
        if len(set(self.levels)) != len(self.levels):
            raise ValueError(f"{target}: a level is repeated; each must differ")

    def size(self, value):
        """The representative h for one level, in whatever units suit."""
        value = float(value)
        return 1.0 / value if self.finer == "up" else value

    def ordered(self):
        """The levels coarse to fine, which is the order the method assumes."""
        return sorted(self.levels, key=self.size, reverse=True)

    def ratios(self):
        """h_coarse / h_fine between each neighbouring pair, coarse to fine."""
        sizes = [self.size(v) for v in self.ordered()]
        return [a / b for a, b in zip(sizes, sizes[1:])]

    def refines_space(self):
        """Whether refining this divides a body more finely, rather than time."""
        return self.target.split(".")[-1] in SPATIAL_PARAMS

    def describe(self):
        levels = ", ".join(f"{v:g}" for v in self.ordered())
        return f"{self.label}: {levels} ({'finer upward' if self.finer == 'up' else 'finer downward'})"


# What the app's own settings are, as refinement knobs. Declared once, here,
# so that a knob written out by hand in a study file and one this module found
# on its own cannot disagree about which way it runs or what order to expect.
#
# The formal orders are the schemes' own: ROS2 is second order in time, the
# 1D stacks and the tetrahedral conduction solve are second order in space. A
# tolerance has no formal order at all - tightening `rtol` does not refine a
# discretisation, it removes a solver error that was never a truncation term -
# so those knobs are refined and reported without being judged against one.
KNOWN_KNOBS = {
    "schedule.dt": ("down", 2.0, "macro step"),
    "schedule.max_step": ("down", 2.0, "solver step ceiling"),
    "schedule.rtol": ("down", None, "solver tolerance"),
    "schedule.atol": ("down", None, "solver tolerance"),
    "schedule.coupling_tol": ("down", None, "coupling tolerance"),
    "schedule.coupling_iters": ("up", None, "coupling sweeps"),
    "schedule.substeps": ("up", 2.0, "substeps per macro step"),
}

# Method parameters that are a discretisation rather than a physical input.
# Matched on the last segment of the dotted path, because the capability in
# the middle varies - `domains.heat.params.nodes` and
# `domains.species_field.params.nodes` are the same kind of knob.
KNOWN_PARAMS = {
    "nodes": ("up", 2.0, "cells through the body"),
    "cells": ("up", 2.0, "cells"),
    "batches": ("up", None, "Monte Carlo batches"),
    "particles": ("up", None, "histories per batch"),
    "mesh_size": ("down", 2.0, "mesh size"),
}

# The method parameters among those that divide a body in space. A ladder on
# one of these is the only kind that can say how finely a body was cut up; a
# ladder on a step or a tolerance refines time and the solver, and says nothing
# about space however small its band comes out.
SPATIAL_PARAMS = ("nodes", "cells", "mesh_size")


def knob_for(target, levels):
    """A `Knob` for one of the app's own settings, or None if it is not one.

    Returning None rather than guessing is deliberate. A refinement ladder run
    on something that is not a discretisation - a power, a coolant flow - is
    not a convergence study at all; it is a parameter sweep wearing one's
    clothes, and its "observed order" would be a number with no meaning that
    a reader would nonetheless read.
    """
    target = str(target)
    if target in KNOWN_KNOBS:
        finer, order, label = KNOWN_KNOBS[target]
        return Knob(target, levels, finer=finer, label=label, formal_order=order)
    last = target.split(".")[-1]
    if last in KNOWN_PARAMS:
        finer, order, label = KNOWN_PARAMS[last]
        parts = target.split(".")
        where = (parts[1] if len(parts) > 2 and parts[0] in ("domains", "engines")
                 else "")
        full = f"{where} {label}".strip()
        return Knob(target, levels, finer=finer, label=full, formal_order=order)
    return None


def _sign(x):
    return -1.0 if x < 0 else 1.0


def observed_order(values, ratios, tries=80, tolerance=1e-10):
    """
    The order of convergence three solutions actually achieved.

    `values` are the answers coarse to fine and `ratios` the h ratios between
    them, so three values come with two ratios. The literature indexes the
    other way - 1 is the *finest* grid in Roache and in ASME V&V 20 - and the
    translation is done once, here, rather than at every call site:

        eps21 = f_medium - f_fine      r21 = h_medium / h_fine
        eps32 = f_coarse - f_medium    r32 = h_coarse / h_medium

    With a constant ratio r this reduces to the familiar

        p = ln|eps32 / eps21| / ln(r)

    and with unequal ratios it is the implicit form

        p = |ln|eps32/eps21| + q(p)| / ln(r21),
        q(p) = ln((r21^p - s) / (r32^p - s)),  s = sign(eps32/eps21)

    which is solved below by bracketing its signed residual rather than by the
    fixed-point iteration it is usually written for - see `gap` and the note
    above the search for why that iteration is not good enough here.

    Getting those indices crossed is not a small error and does not announce
    itself: it returns a plausible order for every equal-ratio ladder, which
    is most of them, and a quietly wrong one as soon as the levels are uneven.

    Returns None where the order cannot be measured at all rather than a
    number that would be used as if it could: two identical answers give no
    difference to take a logarithm of, and a difference that changed sign
    means the solutions are bracketing rather than approaching, which
    `convergence_ratio` reports properly instead.
    """
    if len(values) < 3 or len(ratios) < 2:
        return None
    coarse, medium, fine = values[-3], values[-2], values[-1]
    r32, r21 = ratios[-2], ratios[-1]
    eps21, eps32 = medium - fine, coarse - medium
    if eps21 == 0 or eps32 == 0:
        return None
    if r21 <= 1 or r32 <= 1:
        return None
    s = _sign(eps32 / eps21)
    logs = math.log(abs(eps32 / eps21))
    log21 = math.log(r21)

    def gap(p):
        """How far `p` is from satisfying the implicit equation, signed.

        Written as `p*ln(r21) - ln|eps32/eps21| - q(p)` rather than as the
        difference of the two sides of the usual `p = |...|/ln(r21)` form. The
        absolute value in that form folds the function back on itself, and on
        a ladder whose two ratios are very different - 100, 10, 9, where the
        first refinement is tenfold and the second is a tenth of that - the
        result touches zero at the answer instead of crossing it, so a
        bracketing search sails straight past a root that is exactly right.
        This version crosses once, from below, and can be bracketed.
        """
        try:
            q = math.log((r21 ** p - s) / (r32 ** p - s))
        except (ValueError, ZeroDivisionError, OverflowError):
            return None
        value = p * log21 - logs - q
        return None if not math.isfinite(value) else value

    # Bisection rather than the fixed-point iteration the equation is usually
    # written for. That iteration is only contractive when the two refinement
    # ratios are close, and where they are not - a ladder of 4, 2, 1.5, which
    # is what an integer node count or a step that has to divide the schedule
    # actually produces - it creeps in at about 0.93 per pass and stops on the
    # iteration limit rather than on the answer. It looks converged: the order
    # comes back as 1.997 instead of 2, which reads as discretisation noise
    # and is entirely the solver.
    # The bracket is found by walking a grid rather than assuming the ends of
    # a range work: `gap` is undefined wherever `r^p - s` reaches zero, which
    # is p -> 0 for an ordinary ladder and somewhere inside the range when the
    # differences changed sign, so an endpoint is not reliably evaluable.
    grid = [0.02 * (1.35 ** i) for i in range(28)]        # 0.02 up to ~32
    previous = None
    bracket = None
    for point in grid:
        here = gap(point)
        if here is None:
            previous = None
            continue
        if here == 0:
            return point
        if previous is not None and previous[1] * here < 0:
            bracket = (previous[0], point, previous[1])
            break
        previous = (point, here)
    if bracket is not None:
        low, high, first = bracket
        for _ in range(200):
            middle = 0.5 * (low + high)
            here = gap(middle)
            if here is None:
                break
            if here == 0 or (high - low) < tolerance * max(1.0, middle):
                return middle
            if first * here <= 0:
                high = middle
            else:
                low, first = middle, here
        return 0.5 * (low + high)
    # No bracket at all - fall back to the fixed-point iteration the equation
    # is usually written for. It is right whenever it converges, and returning
    # None when it does not is the point: an order that could not be measured
    # has to be visible as such rather than arriving as the iteration limit.
    p = abs(logs / log21)
    for _ in range(tries):
        try:
            q = math.log((r21 ** p - s) / (r32 ** p - s))
            nxt = abs((logs + q) / log21)
        except (ValueError, ZeroDivisionError, OverflowError):
            return None
        if not math.isfinite(nxt):
            return None
        if abs(nxt - p) < tolerance * max(1.0, abs(p)):
            return nxt
        p = nxt
    return None


def convergence_ratio(values):
    """
    R = (f3 - f2) / (f2 - f1): which of the three behaviours this ladder shows.

    Reported rather than turned into a verdict here, because the verdict
    depends on it in three different ways and `Ladder` is where that lives.
    """
    if len(values) < 3:
        return None
    e21 = values[-2] - values[-3]
    e32 = values[-1] - values[-2]
    if e21 == 0:
        return None
    return e32 / e21


def extrapolate(values, ratio, order):
    """
    The answer at zero mesh size, by Richardson extrapolation.

        f_exact ~= f_fine + (f_fine - f_coarser) / (r^p - 1)

    Only as good as the order it is handed, which is exactly why nothing here
    extrapolates without saying where its order came from.
    """
    if order is None or len(values) < 2 or ratio is None or ratio <= 1:
        return None
    try:
        denominator = ratio ** order - 1.0
    except OverflowError:
        return None
    if abs(denominator) < 1e-12:
        return None
    fine, coarser = values[-1], values[-2]
    return fine + (fine - coarser) / denominator


def band(values, ratio, order, safety=SAFE_WITH_ORDER):
    """
    Roache's Grid Convergence Index for the finest solution, as a fraction.

    This is the relative band around the fine answer, so multiplying it by the
    answer gives the same thing in the answer's own units. It is deliberately
    a *band* and not an error: the exact answer is not known, and the claim
    made is the same one the GCI makes - that the true value lies within it
    with roughly 95% confidence when the ladder is asymptotic.
    """
    if order is None or len(values) < 2 or ratio is None or ratio <= 1:
        return None
    fine, coarser = values[-1], values[-2]
    scale = abs(fine) if fine != 0 else max(abs(coarser), 1e-300)
    try:
        denominator = ratio ** order - 1.0
    except OverflowError:
        return None
    if abs(denominator) < 1e-12:
        return None
    return safety * abs((fine - coarser) / scale) / abs(denominator)


class Ladder:
    """One knob refined, and everything three answers on it can be made to say.

    Built from the knob and the values that came back at each level, coarse to
    fine. Every derived number is computed once here and then simply read, so
    a report and a test cannot disagree about what the same ladder means.
    """

    def __init__(self, knob, values, quantity="", costs=None, sizes=None,
                 floor=0.0, h=None):
        self.knob = knob
        self.quantity = quantity
        self.values = [float(v) for v in values]
        # The smallest difference between two of these that means anything.
        # Below it the answers are the same answer and the differences are the
        # solver's own tolerance talking - and reading an order out of them
        # produces a number with no content that the report then presents as a
        # finding. A steady problem refined in time is exactly this case: the
        # three answers agree to nine figures and disagree in the tenth, and
        # without a floor that reads as *divergence*.
        self.floor = abs(float(floor))
        # What each level cost in seconds, and how many state variables it
        # solved. Refinement is not free and the price is the other half of
        # the decision: a band of 0.01% that would take four hours to halve is
        # a different answer from one that would take four seconds, and
        # nothing in a convergence table says which.
        self.costs = [float(c) for c in (costs or [])]
        self.sizes = [int(n) for n in (sizes or [])]
        # The study's own value's distance from the finest, where the band is
        # carried to it (`carry_to`), and the answer's unit for saying so.
        self.distance = 0.0
        self.unit = ""
        # Each level's representative h, coarse to fine. Measured off the
        # mesh made where the caller has it - a mesher does not make the size
        # it is asked for, and the order, the extrapolation, the band and the
        # cost are all computed on h (stage 7, milestone 2's review, H1) -
        # and otherwise the level's own, which the app's nodes and cells make
        # exactly.
        if h is not None:
            if len(h) != len(self.values) or any(
                    not (x > 0 and math.isfinite(x)) for x in h):
                raise ValueError(f"{knob.target}: {len(h)} measured sizes "
                                 f"for {len(self.values)} levels, each "
                                 f"positive and finite")
            self.h = [float(x) for x in h]
        else:
            self.h = [knob.size(v) for v in knob.ordered()][-len(self.values):] \
                if self.values else []
        self.h_measured = h is not None
        self.ratios = ([a / b for a, b in zip(self.h, self.h[1:])]
                       if len(self.values) > 1 else [])
        if self.flat():
            # Measured on differences that are below the floor, an order is
            # arithmetic on noise. Refused here rather than computed and then
            # explained away, so that nothing downstream can read it.
            self.order, self.ratio = None, None
        else:
            self.order = observed_order(self.values, self.ratios)
            self.ratio = convergence_ratio(self.values)
        used_order, self.assumed_order = self._order_to_use()
        self.used_order = used_order
        safety = SAFE_WITH_ORDER if not self.assumed_order else SAFE_ASSUMED_ORDER
        last = self.ratios[-1] if self.ratios else None
        self.extrapolated = extrapolate(self.values, last, used_order)
        self.band = band(self.values, last, used_order, safety)
        if self.oscillating() and self.band is not None:
            # An oscillating sequence brackets its answer rather than walking
            # onto it, so the fine value is not the best of the three and the
            # band has to cover the swing itself, not only the last step of it.
            swing = abs(self.values[-1] - self.values[-2])
            scale = abs(self.values[-1]) or 1e-300
            self.band = max(self.band, swing / scale)

    # -- what the three values are doing -------------------------------------
    def converging(self):
        """Monotone or oscillatory, but heading somewhere."""
        return self.ratio is not None and abs(self.ratio) < 1.0

    def oscillating(self):
        return self.ratio is not None and self.ratio < 0

    def diverging(self):
        return self.ratio is not None and abs(self.ratio) >= 1.0

    def flat(self):
        """Nothing moved at all - which is a converged answer, not a failure.

        A ladder on a knob the answer does not depend on is the normal result
        for, say, refining the timestep of a steady conduction problem, and
        reporting it as "order could not be measured" would read as a defect.
        """
        if len(self.values) < 2:
            # One answer, or none, is not a ladder that stayed still - it is a
            # ladder that never ran, and calling it resolved would be the most
            # flattering possible reading of no evidence.
            return False
        span = max(self.values) - min(self.values)
        scale = max(abs(v) for v in self.values) or 1.0
        return span <= max(1e-12 * scale, self.floor)

    def asymptotic(self):
        """
        Whether these levels are in the range the extrapolation assumes.

        Asymptotic means the error is behaving as `C * h^p` with one steady p -
        not that p came out equal to the scheme's formal order. Those are
        different claims, and conflating them makes the app call a perfectly
        clean result unresolved.

        A worked example from this app: `heat.stack_1d` is second order in
        space, but `temperature_max` reads the hottest *cell centre*, and a
        cell centre is half a cell away from the face where the peak of an
        insulated slab actually is. That sampling gap shrinks like h, so the
        reported maximum converges at first order however good the field
        underneath it is. First order is this observable's true asymptotic
        behaviour, and a band built on it is right.

        What is genuinely suspicious is an order *above* formal: no scheme
        beats its own order, so a p of 5.8 on a second-order method is noise
        in the differences being read as accuracy, and a band built on it
        would come out near zero. That is the case this refuses.
        """
        if self.flat():
            return True
        if not self.converging() or self.order is None:
            return False
        if self.order < LOWEST_USEFUL_ORDER:
            return False
        formal = self.knob.formal_order
        return formal is None or self.order <= formal * (1 + ORDER_WINDOW)

    def short_of_formal(self):
        """Converging cleanly, but slower than the scheme's formal order.

        Worth reporting on its own: it usually means the observable is not the
        field - a maximum read off cell centres, a value at a boundary - or
        that something in the model is only first order and is holding the
        rest back.
        """
        formal = self.knob.formal_order
        return (self.asymptotic() and not self.flat() and formal is not None
                and self.order is not None
                and self.order < formal * (1 - ORDER_WINDOW))

    def _order_to_use(self):
        """The order the band is built on, and whether it had to be assumed."""
        if self.flat():
            return (self.knob.formal_order or 1.0), False
        if self.asymptotic():
            return self.order, False
        # Not asymptotic: the measurement is still reported, but the band is
        # built on the formal order with the wider safety factor, because an
        # order taken from differences that are not behaving is not evidence.
        if self.knob.formal_order is not None:
            return self.knob.formal_order, True
        return (self.order, True) if self.order else (None, True)

    # -- saying it -----------------------------------------------------------
    def answer(self):
        """The number to quote: the extrapolation where it is trustworthy."""
        if self.asymptotic() and self.extrapolated is not None:
            return self.extrapolated
        return self.values[-1] if self.values else None

    def finest_band(self):
        """The band on the finest level's value, in the answer's own units."""
        if self.band is None:
            return None
        return self.band * (abs(self.values[-1]) or 1.0)

    def absolute_band(self):
        """The band in the answer's own units rather than as a fraction - on
        the value of the study's own setting, where `carry_to` was told it."""
        fine = self.finest_band()
        if fine is None:
            return None
        return fine + self.distance

    def carry_to(self, here):
        """
        Say the band on `here`, the value at the study's own setting.

        Where this ladder is not asymptotic no correction is made, and the
        study's value is quoted as it is; the band built on the finest level
        is a band on the finest value, and the study's value sits its distance
        from it - a bias the band has to carry. So that distance is added to
        this ladder's band: |here - exact| <= |here - finest| + |finest -
        exact| holds whenever the finest's own band does, and nothing is
        computed from an order that is not trusted (stage 7, milestone 2's
        review: found by doing H1, Gate's option (i); older than the stage).
        An asymptotic or flat ladder, or a study run at the finest level,
        carries nothing.
        """
        self.distance = 0.0
        if (here is not None and self.values and not self.asymptotic()
                and self.band is not None):
            self.distance = abs(float(here) - self.values[-1])

    def cost_exponent(self):
        """How the run time grows as this knob is refined: time ~ h^-c.

        Fitted by least squares through the log of both, over whatever levels
        reported a time. It is a measurement of this machine on this model, not
        a complexity result - a model small enough to be dominated by its own
        setup reports an exponent near zero and is telling the truth about
        itself.
        """
        hs = (self.h if self.h_measured
              else [self.knob.size(level) for level in self.knob.ordered()])
        pairs = [(h, cost) for h, cost in zip(hs, self.costs) if cost > 0]
        if len(pairs) < 2:
            return None
        xs = [-math.log(h) for h, _ in pairs]         # finer is larger
        ys = [math.log(c) for _, c in pairs]
        n = len(xs)
        mean_x, mean_y = math.fsum(xs) / n, math.fsum(ys) / n
        span = math.fsum((x - mean_x) ** 2 for x in xs)
        if span <= 0:
            return None
        return math.fsum((x - mean_x) * (y - mean_y)
                         for x, y in zip(xs, ys)) / span

    def next_level_cost(self):
        """What one more halving of h would cost in seconds, on this evidence.

        None where there is not enough of it. Deliberately not extrapolated
        further than one step: a fitted exponent over four points predicts the
        fifth reasonably and the tenth not at all.
        """
        exponent = self.cost_exponent()
        if exponent is None or not self.costs or self.costs[-1] <= 0:
            return None
        return self.costs[-1] * (2.0 ** exponent)

    def describe(self):
        if len(self.values) < 2:
            return (f"{self.knob.label}: {len(self.values)} of "
                    f"{len(self.knob.levels)} levels produced a number, which "
                    f"is not enough to compare anything against")
        if self.flat():
            return (f"{self.knob.label}: the answer did not move across "
                    f"{len(self.values)} levels, so it is resolved on this knob")
        parts = [f"{self.knob.label}: " +
                 " -> ".join(f"{v:.6g}" for v in self.values)]
        if self.diverging():
            parts.append("refining moved it further, not less - this is not "
                         "converging and no band is claimed")
            return "; ".join(parts)
        if self.order is not None:
            parts.append(f"observed order {self.order:.2f}" +
                         (f" against a formal {self.knob.formal_order:g}"
                          if self.knob.formal_order else "") +
                         (" on h from the meshes made (each one's measure per "
                          "cell, to one over its dimension): "
                          + ", ".join(f"{h * 1e3:.4g}" for h in self.h)
                          + " mm, where "
                          + ", ".join(f"{v:g}" for v in
                                      self.knob.ordered()[-len(self.h):])
                          + " were asked" if self.h_measured else ""))
            if self.short_of_formal():
                parts.append("converging cleanly but below the scheme's own "
                             "order, which is what an observable read at a "
                             "point rather than over the field does")
        else:
            parts.append("order not measurable from these levels")
        if self.oscillating():
            parts.append("oscillating, so the answer is bracketed rather than "
                         "approached")
        if self.band is not None:
            parts.append(f"band {self.band * 100:.3g}%" +
                         ("" if self.asymptotic() else
                          " on an assumed order, so read it as an indication"))
        if self.distance > 0:
            unit = f" {self.unit}" if self.unit else ""
            parts.append(
                f"on the study's own setting +/- "
                f"{self.absolute_band():.4g}{unit}: {self.distance:.4g} from "
                f"this setting to the finest level tried, and the finest's "
                f"{self.finest_band():.4g}"
                + (" on an assumed order" if self.assumed_order else ""))
        if (not self.h_measured and self.knob.refines_space()
                and self.knob.target.startswith("domains.")):
            parts.append("h is the setting itself: the app's own grid makes "
                         "the count asked")
        return "; ".join(parts)


class Estimate:
    """One goal's answer, with the error sources kept apart.

    The four are different in kind and a user fixes them in four different
    ways, so they are never summed into one number here:

      `discretisation`  how coarse the mesh, the step and the coupling were.
                        Fixed by refining, and measured by the ladders above.
      `statistical`     Monte Carlo noise, which an engine reports about its
                        own answer. Fixed by more histories.
      `parametric`      how uncertain the inputs were. Fixed by better data,
                        and measured by an uncertainty study rather than here.
      `omitted`         physics the chosen methods do not contain. Not a
                        number at all - it is the list of assumptions - and
                        pretending otherwise is the failure this whole module
                        exists to avoid.

    `dominant` is the one worth acting on. A study whose discretisation band
    is 0.01% and whose material data is 20% is not made better by a finer
    mesh, and a report that adds them says nothing about that.

    Beside them sits `balances`, which is not an error term at all: it is what
    the model failed to account for. An answer can be converged to six figures
    and still be converged onto the wrong thing, so `qualified` asks for all
    three at once - resolved, balanced, and with its assumptions stated.
    """

    def __init__(self, quantity, value, region=None):
        self.quantity = quantity
        self.region = region
        self.value = value
        self.discretisation = None      # absolute, in the value's units
        self.statistical = None         # absolute
        self.parametric = None          # absolute
        self.omitted = []               # stated assumptions, in words
        self.ladders = []
        # Requested refinements that failed or could not be configured.
        self.incomplete_ladders = []
        self.restart_required = False
        self.notes = []
        # signal -> worst |residual| any of the runs behind this reached, for
        # every quantity the catalog declares to be a conservation residual.
        # A converged answer whose interface balance is open is converged onto
        # the wrong thing, so it travels with the bands rather than instead of
        # them.
        self.balances = {}
        # How far a run split in two through a restart record ended from the
        # uninterrupted one, relatively. `None` where it was not checked, which
        # is different from zero: a claim of reproducibility that nobody
        # measured is not a weak claim, it is not a claim.
        self.restart_difference = None
        # What the model behind this answer solves on cells of a body, as
        # (quantity, body, cells), read off the compiled model by whoever ran
        # the study. An empty list is a finding - nothing here is divided, so
        # there is no space to refine - and `None` is the absence of one:
        # nobody looked, and nothing can be said about space either way.
        self.bodies_in_cells = None

    def add_ladder(self, ladder):
        self.ladders.append(ladder)
        contribution = ladder.absolute_band()
        if contribution is None:
            return
        # Knobs are refined one at a time, so their errors are independent
        # estimates of different things and combine in quadrature rather than
        # by addition - the same rule that applies to any set of independent
        # error sources, and the one ASME V&V 20 uses for the numerical term.
        current = self.discretisation or 0.0
        self.discretisation = math.sqrt(current ** 2 + contribution ** 2)

    def dominant(self):
        """Which source is in charge, as a name, or None if none is known."""
        named = {"discretisation": self.discretisation,
                 "statistical": self.statistical,
                 "parametric": self.parametric}
        known = {k: v for k, v in named.items() if v is not None}
        if not known:
            return None
        return max(known, key=known.get)

    def resolved(self):
        """Whether every ladder that ran was in its asymptotic range."""
        return (not self.incomplete_ladders and bool(self.ladders)
                and all(l.asymptotic() for l in self.ladders))

    def refined_in_space(self):
        """Whether any ladder behind this divided a body more finely - and its
        runs recorded what they divided (`Ladder.sized`, stage 7)."""
        return any(l.knob.refines_space() and getattr(l, "sized", True)
                   for l in self.ladders)

    def space(self):
        """What this answer can say about space, in one word.

          "refined"    a ladder divided a body more finely, and ran
          "lumped"     nothing in the model is divided into cells, so there
                       was nothing in space to refine: every body is one value
                       throughout, and that is an assumption, not a result
          "unrefined"  a body is solved on cells that no ladder refined
          None         nobody recorded whether anything was divided

        Kept apart from `resolved()`, which is about the ladders that ran and
        stays that way. A time-step band on a lumped model can be 1e-11 % and
        perfectly true, and it is still not the statement a mesh band of
        0.03 % is: one says the step does not matter, the other says the cells
        do not. Printed in one column without this word beside them, the first
        is read as the second.
        """
        if self.refined_in_space():
            return "refined"
        if self.bodies_in_cells is None:
            return None
        return "unrefined" if self.bodies_in_cells else "lumped"

    def balanced(self, tolerance=1e-6):
        """Whether every conservation residual behind this stayed at rounding.

        `None` where nothing reported one, which is different from zero and
        has to stay different: a model with no balance to report has not
        passed a conservation check, it has not taken one.
        """
        if not self.balances:
            return None
        return max(self.balances.values()) <= tolerance

    def reproducible(self, tolerance=1e-6):
        """Whether a run stopped and continued gave the same answer.

        `None` where it was not checked. Kept separate from the error terms
        because it is not one: a run that does not reproduce is not uncertain
        by that much, it is carrying state somewhere its restart record does
        not reach, and the size of the difference says nothing useful about
        how wrong the answer is.
        """
        if self.restart_difference is None:
            return None
        return self.restart_difference <= tolerance

    def qualified(self, tolerance=1e-6):
        """Converged, balanced, and with its assumptions stated.

        The three together, because each alone is a claim somebody could
        believe too much of: a converged answer whose balance is open is
        converged onto the wrong thing, a balanced one on a mesh too coarse to
        resolve the gradient is accounting for the wrong numbers correctly,
        and either without its assumptions is a number without the conditions
        it holds under.

        Reproducibility joins them when it was measured, and is not held
        against a study that did not ask for it - the check costs two more
        runs, and a study whose author declined to pay for it has not failed
        it. When requested, however, a missing comparison is incomplete and
        cannot qualify the result.
        """
        if not (self.resolved() and self.balanced(tolerance) and self.omitted):
            return False
        if self.restart_required:
            return self.reproducible(tolerance) is True
        return self.reproducible(tolerance) is not False

    def describe(self):
        where = f"@{self.region}" if self.region else ""
        head = f"{self.quantity}{where} = {self.value:.6g}" \
            if self.value is not None else f"{self.quantity}{where}: no value"
        parts = [head]
        for name, value in (("discretisation", self.discretisation),
                            ("Monte Carlo", self.statistical),
                            ("parameters", self.parametric)):
            if value is not None:
                relative = (f" ({value / abs(self.value) * 100:.3g}%)"
                            if self.value else "")
                parts.append(f"{name} +/- {value:.3g}{relative}")
        boss = self.dominant()
        if boss and len([v for v in (self.discretisation, self.statistical,
                                     self.parametric) if v is not None]) > 1:
            parts.append(f"{boss} dominates")
        if self.incomplete_ladders:
            parts.append("requested refinement checks were incomplete: "
                         + "; ".join(self.incomplete_ladders))
        elif not self.resolved() and self.ladders:
            parts.append("at least one ladder was outside its asymptotic range")
        where = self.space()
        if self.ladders and where == "lumped":
            parts.append(
                "nothing in this model is divided into cells, so there was "
                "nothing in space to refine and the band is the error of the "
                "steps alone; what this answer rests on is the lumped-body "
                "assumption - every body one value throughout - which no "
                "refinement here can measure")
        elif self.ladders and where == "unrefined":
            bodies = ", ".join(
                f"{quantity}@{body} ({cells} cells)" if isinstance(cells, int)
                else f"{quantity}@{body} (on a mesh an engine makes of it)"
                for quantity, body, cells in self.bodies_in_cells)
            one = len(self.bodies_in_cells) == 1
            parts.append(
                f"{bodies} {'is' if one else 'are'} solved on cells that no "
                f"ladder refined, so the band says nothing about how finely "
                f"{'it was' if one else 'they were'} divided")
        elif self.ladders and where is None:
            parts.append(
                "no ladder refined space, and nothing recorded whether the "
                "model divides any body into cells, so the band says nothing "
                "about space either way")
        if self.restart_required and self.restart_difference is None:
            parts.append("the requested restart check did not produce a comparison")
        closed = self.balanced()
        if closed is False:
            worst = max(self.balances.items(), key=lambda pair: pair[1])
            parts.append(f"a conservation residual is open: {worst[1]:.3g} on "
                         f"{worst[0]}")
        elif closed is None:
            parts.append("no conservation residual was reported, so nothing "
                         "here says the accounting closed")
        if self.restart_difference is not None:
            parts.append(
                f"stopping halfway and continuing agreed to "
                f"{self.restart_difference:.3g}"
                if self.reproducible() else
                f"a run split in two ended {self.restart_difference:.3g} away "
                f"from the uninterrupted one")
        return "; ".join(parts)


NUMERIC_TERMS = ("discretisation", "statistical", "parametric")


def unmeasured(estimate):
    """The numeric terms of `estimate` that nobody measured, by name.

    None on a term is "not measured", which is different from zero (the
    Estimate's own rule). A term that is truly zero - the statistical term of
    a deterministic solver, say - is stated as 0.0 by whoever knows it.
    """
    return [name for name in NUMERIC_TERMS if getattr(estimate, name) is None]


def combine(estimate):
    """
    The three numeric sources added in quadrature, for a reader who wants one.

    Offered as a function rather than an attribute so that taking the single
    number is a deliberate act with a name attached to it, and the parts stay
    the primary result. `omitted` is not in here and cannot be: a list of
    assumptions has no magnitude, and giving it one would be an invention.

    Refused - None - while any of the three is unmeasured (`unmeasured` names
    which). Adding the measured ones alone would take the missing term as
    zero, and an unknown contribution is not zero (FUTURE_PLANS, sec. 3, step
    8). Its callers today are the tests (tests/test_qualify.py); nothing in
    the app shows the single number.
    """
    if unmeasured(estimate):
        return None
    parts = [getattr(estimate, name) for name in NUMERIC_TERMS]
    return math.sqrt(math.fsum(v * v for v in parts))
