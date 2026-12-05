"""
g4fem.py - the one finite-element backend. Roadmap stage 5.

Heat through a body, matter diffusing through it and a current crossing it are
one equation with different coefficients:

    capacity * du/dt = div(c grad u) + source

temperature with conductivity and rho*cp per volume, a concentration with a
diffusivity and one, an electric potential with an electrical conductivity and
no capacity at all. The app used to keep three hand-written copies of that
operator: the conduction bar's exact shell conductances, the species transport's
face areas over centre distances, and the Joule method's series and parallel
resistances - and two of them disagreed about a curved body. This is the one
copy, and the assembly in it is not written here. scikit-fem integrates the
stiffness, the volumes, the face areas and the film matrices; this module
decides where the unknowns are, and applies what was integrated.

The clock stays the app's. An operator hands back rates for the app's own
integrators or solves one steady state when asked, and holds nothing between
calls, so nothing it computes is kept unless a step is committed.

Two kinds of body, one operator:

    Stack   ndim = 1. A body divided through its thickness - a slab, a pellet,
            a shell - with its values at the centres of its cells, which is
            where every stack in the app has always held them. The operator is
            linear elements between those centres, laid out in the coordinate
            in which a shell's steady conduction is a straight line: the depth
            for a slab, ln r for a cylinder, -1/r for a sphere. In that
            coordinate a linear element's stiffness is the exact conductance of
            the shell between two radii, which is what the conduction bar
            computed by hand, and a cell's volume is the integral of the
            shell's area across it. So a stack's numbers are the ones it had,
            to rounding. A potential lives at a stack's faces instead, on
            elements that are its cells.

    Solid   ndim = 3. A body filled with linear tetrahedra - a
            `g4meshfield.Mesh`, as `g4volmesh` builds from the geometry - with
            every value at the vertices. The same form, the same operator, the
            same calls.

Every unknown is one of three things:

    a state      what the caller integrates or solves for: a cell of a stack,
                 a vertex of a solid
    held         a value stated at a face - a stack's surface, the vertices of a
                 solid's face - and not solved for
    passed on    a stack's surface on a face that exchanges without being held,
                 through a film or a stated flux. It stores nothing, so at every
                 call it passes on what its face exchanges, through the half
                 cell between it and the state beside it: the film and the half
                 cell in series, which is what a convective face is

A face nobody names is insulated, which for finite elements is what a face is
unless something is said about it.

What is not here: advection. A stated velocity moves matter by an upwind flux
across a stack's faces, and a Galerkin form of that would oscillate on the
fronts it exists to carry; the species domain keeps it, on this module's face
areas. Nor a time integrator, a preconditioner, a shape function or an element
matrix - scikit-fem's are used: the project adopts libraries rather than writing them.
"""

import math

import numpy as np
from scipy import sparse
from scipy.sparse import csgraph
from scipy.sparse import linalg as sparse_linalg
from skfem import (Basis, BilinearForm, ElementLineP0, ElementLineP1,
                   ElementTetP1, FacetBasis, Functional, InteriorFacetBasis,
                   LinearForm, MeshLine1, MeshTet)
from skfem.helpers import dot, grad

MODULE_VERSION = 2

SHAPES = ("planar", "cylindrical", "spherical")
# Up to this many unknowns a steady solve is dense, as g4system's integrators
# are: LAPACK below it, SuperLU above.
DENSE_LIMIT = 64
STACK_FACES = ("left", "right")
# How far a steady solution may miss its own equations, relative to what drives
# it, before it is refused. A well-posed conduction problem solved by LU misses
# by rounding times its conditioning - 1e-10 on a mesh of thousands of nodes -
# and a system that is singular to rounding misses by more than it is driven.
RESIDUAL_LIMIT = 1e-6


class FemError(ValueError):
    """A body or a condition the backend cannot assemble, said in words."""


@BilinearForm
def _stiffness(u, v, w):
    return dot(grad(u), grad(v))


@BilinearForm
def _film(u, v, w):
    return u * v


@Functional
def _outflow(w):
    """-grad u . n on a facet: scikit-fem evaluates both."""
    return -dot(grad(w["u"]), w.n)


@LinearForm
def _measure(v, w):
    return v


def _pairs(local, connectivity):
    """Every pair of nodes an element couples, and how strongly for c = 1.

    `local` is scikit-fem's element matrices, (elements, nodes, nodes). For
    linear elements each row sums to zero, so an element's flow into a node is
    the sum over its other nodes of the coupling times the difference between
    them - which is how it is applied, one number per pair taken from one node
    and given to the other. That makes every exchange conservative by
    construction, whatever the coupling's sign on an obtuse tetrahedron.
    """
    corners = local.shape[1]
    first, second, unit, element = [], [], [], []
    for i in range(corners):
        for j in range(i + 1, corners):
            first.append(connectivity[i])
            second.append(connectivity[j])
            unit.append(-local[:, i, j])
            element.append(np.arange(local.shape[0]))
    return (np.concatenate(first), np.concatenate(second),
            np.concatenate(unit), np.concatenate(element))


def _passed_on(conductance, film, stated, outside, value):
    """What a node that stores nothing hands the state beside it.

    `film` is the film's conductance h*A, `stated` a flux times its area. The
    node's own balance - what arrives through the face equals what leaves
    through the half cell - solved for what leaves: the half cell and the film
    in series, and a stated flux whole. With no film a stated flux arrives
    whole whatever the half cell conducts, since there is nowhere else for it
    to go; and a face that exchanges nothing hands on exactly zero, rather
    than a difference of two equal numbers.
    """
    if film == 0.0:
        return stated
    if conductance <= 0.0:
        return 0.0
    return conductance * (film * (outside - value) + stated) / (conductance
                                                               + film)


class Surface:
    """What one named face of an operator is doing, and on which nodes."""

    __slots__ = ("name", "kind", "nodes", "areas", "film_rows", "film_cols",
                 "film_values")

    def __init__(self, name, kind, nodes, areas, film=None):
        self.name, self.kind = name, kind
        self.nodes = np.asarray(nodes, dtype=int)
        self.areas = np.asarray(areas, dtype=float)
        rows, cols, values = film if film is not None else ((), (), ())
        self.film_rows = np.asarray(rows, dtype=int)
        self.film_cols = np.asarray(cols, dtype=int)
        self.film_values = np.asarray(values, dtype=float)


class Operator:
    """
    div(c grad u) on one body, assembled once for c = 1 and applied for any c.

    `c` is one number, or one number per element - a conductivity evaluated at
    each element's own temperature, say - and the assembled couplings are
    scaled by it on every call. Nothing is reassembled during a run: the
    geometry does not change between two calls, and profiling the conduction
    bar once found its geometry rebuilt five times per evaluation, which cost
    more than the conduction.

    Nodes are numbered states first. `states` is how many there are; the rest
    are held or passed on, as the faces say.
    """

    def __init__(self, label, ndim, states, size, pairs, elements,
                 element_nodes, measures, surfaces, places=None,
                 precedence=(), element_measures=None):
        self.label, self.ndim = label, ndim
        # Each element's own measure, where the body knows it (a solid's
        # tetrahedra): what a consistent capacity is built from (M3-3).
        self.element_measures = (None if element_measures is None
                                 else np.asarray(element_measures, dtype=float))
        # Which held face keeps a node it shares with another held face at a
        # different value: the first of these that holds it. Stated, and saved
        # with a study, because the alternative is whichever face happened to
        # be applied last - see `_agree`.
        self.precedence = tuple(precedence)
        self.states, self.size = int(states), int(size)
        # Which place of the body each node is: a cell of a stack for a state
        # at the cells, a face of a stack at the faces, a point of a solid's
        # mesh. None for a stack's surface nodes, which are not places.
        self.places = tuple(places) if places is not None else None
        a, b, unit, element = pairs
        self._a = np.asarray(a, dtype=int)
        self._b = np.asarray(b, dtype=int)
        self._unit = np.asarray(unit, dtype=float)
        self._element = np.asarray(element, dtype=int)
        self.elements = int(elements)
        self.element_nodes = np.asarray(element_nodes, dtype=int)
        self.measures = np.asarray(measures, dtype=float)
        self.surfaces = dict(surfaces)
        self._split()

    def _split(self):
        n = self.states
        through = np.ones(len(self._a), dtype=bool)
        self._passed = {}
        for surface in self.surfaces.values():
            if surface.kind != "passed":
                continue
            pairs = []
            for node in surface.nodes:
                touching = np.flatnonzero((self._a == node) | (self._b == node))
                others = [int(self._b[p] if self._a[p] == node else self._a[p])
                          for p in touching]
                if len(touching) != 1 or others[0] >= n:
                    raise FemError(
                        f"{self.label}: the {surface.name} face's node stores "
                        f"nothing and has to pass what it exchanges to exactly "
                        f"one state beside it; it touches "
                        f"{len(touching)} nodes. Hold that face, or give its "
                        f"nodes somewhere to keep what arrives.")
                pairs.append((int(touching[0]), others[0]))
                through[touching[0]] = False
            self._passed[surface.name] = pairs
        self._through = np.flatnonzero(through)
        inside = (self._a < n) & (self._b < n)
        self._inside = np.flatnonzero(inside)
        # The pairs every rate reads, gathered once: a derivative is asked for
        # thousands of times a run, and gathering them per call cost more than
        # the conduction on a small body.
        self._through_a = self._a[self._through]
        self._through_b = self._b[self._through]
        self._through_unit = self._unit[self._through]
        self._through_element = self._element[self._through]
        # A stack's surface is one pair to one state; what one surface's flow
        # needs from it is that pair's coupling and the face's area.
        self._single = {}
        for surface in self.surfaces.values():
            if surface.kind == "held":
                pairs = np.flatnonzero((np.isin(self._a, surface.nodes)
                                        & (self._b < n))
                                       | (np.isin(self._b, surface.nodes)
                                          & (self._a < n)))
            elif surface.kind == "passed":
                pairs = [pair for pair, _state in self._passed[surface.name]]
            else:
                continue
            if len(pairs) == 1:
                self._single[surface.name] = (surface.kind,
                                              float(self._unit[pairs[0]]),
                                              float(surface.areas[0]))
        # The stiffness as matrix entries, for a steady solve: each pair's
        # coupling on both diagonals and off them, with its sign.
        count = len(self._a)
        self._matrix_entries = (
            np.concatenate([self._a, self._b, self._a, self._b]),
            np.concatenate([self._a, self._b, self._b, self._a]),
            np.tile(np.arange(count), 4),
            np.repeat([1.0, 1.0, -1.0, -1.0], count))
        self._held_surfaces = [s for s in self.surfaces.values()
                               if s.kind == "held"]
        self._exchanging = [s for s in self.surfaces.values()
                            if s.kind != "held"]
        # What crosses a held face is the reaction at its nodes: each node's
        # whole row of the operator, including an edge that runs straight to
        # another held face, which carries heat and reaches no state at all.
        # A node two held faces share is split between them by the area each
        # face has around it, so a symmetric pair of faces reports a symmetric
        # pair of flows whichever was named first, and the shares still add up
        # to what crossed the boundary. It used to go whole to the first face
        # named, which moved 0.3 % of the heat between two faces of a cube
        # when they were listed the other way round.
        weight = {}
        for surface in self.surfaces.values():
            if surface.kind != "held":
                continue
            for node, area in zip(surface.nodes, surface.areas):
                weight.setdefault(int(node), []).append((surface.name,
                                                         float(area)))
        self._applied = self._applied_order()
        self._held_nodes = {}
        self._held_weights = {}
        for surface in self.surfaces.values():
            if surface.kind != "held":
                continue
            nodes, shares = [], []
            for node in sorted(set(int(i) for i in surface.nodes)):
                faces = weight[node]
                mine = next(area for name, area in faces
                            if name == surface.name)
                total = math.fsum(area for _name, area in faces)
                nodes.append(node)
                shares.append(1.0 if len(faces) == 1 else
                              (mine / total if total > 0 else 1.0 / len(faces)))
            self._held_nodes[surface.name] = np.array(nodes, dtype=int)
            self._held_weights[surface.name] = np.array(shares, dtype=float)
        # Which held faces share nodes with which, so a value stated for one
        # can be held against the other's at every call.
        self._shared = []
        held_faces = [s.name for s in self.surfaces.values()
                      if s.kind == "held"]
        for index, name in enumerate(held_faces):
            mine = set(int(i) for i in self.surfaces[name].nodes)
            for other in held_faces[index + 1:]:
                theirs = mine & set(int(i)
                                    for i in self.surfaces[other].nodes)
                if theirs:
                    self._shared.append((name, other, sorted(theirs)))

    # -- what the caller sets per call ---------------------------------------
    def _values(self, values, held, strict=True):
        u = np.zeros(self.size)
        u[:self.states] = values
        for surface in self._applied:
            if held is None or surface.name not in held:
                if not strict:
                    continue
                raise FemError(
                    f"{self.label}: the {surface.name} face is held, and no "
                    f"value was given for it.")
            value = float(held[surface.name])
            if not math.isfinite(value):
                raise FemError(f"{self.label}: the {surface.name} face is held "
                               f"at {value!r}, which is not a number to hold "
                               f"anything at.")
            u[surface.nodes] = value
        if self._shared and strict:
            self._agree(held)
        return u

    def _applied_order(self):
        """Held faces in the order their values are written.

        The faces no precedence names first - where they share nodes they
        agree, or `_agree` refuses them - then the named ones, last-named
        first, so the face a study put first is the one left holding a node
        it shares. Nothing depends on the order the faces were listed in.
        """
        ranked = {name: i for i, name in enumerate(self.precedence)}
        unranked = [s for s in self._held_surfaces if s.name not in ranked]
        named = sorted((s for s in self._held_surfaces if s.name in ranked),
                       key=lambda s: -ranked[s.name])
        return unranked + named

    def _agree(self, held):
        """Two faces meeting at a node must hold it at the same value.

        Named faces share their edges - two painted surfaces of one part meet
        along one - and a node cannot be held at two temperatures. Written
        down, the last face to be applied would win, and reversing the order
        the faces were named in would change the answer everywhere. So it is
        checked here, at every call, because a held value may be a number the
        model is producing and two faces can agree at one time and not at the
        next.

        Unless the study said which face keeps the edge: a `precedence` that
        names either of the two settles it, the same way at every call and in
        every backend that honours it.
        """
        for name, other, nodes in self._shared:
            mine = float((held or {}).get(name, 0.0))
            theirs = float((held or {}).get(other, 0.0))
            if abs(mine - theirs) <= 1e-9 * max(1.0, abs(mine), abs(theirs)):
                continue
            if name in self.precedence or other in self.precedence:
                continue
            raise FemError(
                f"{self.label}: the {name} and {other} faces meet at "
                f"{len(nodes)} node{'s' if len(nodes) > 1 else ''} - node "
                f"{nodes[0]} among them - and hold {mine:g} and "
                f"{theirs:g} there. One place has one value: hold them at "
                f"the same one, leave one of the two faces to exchange "
                f"rather than hold, or say which face keeps the edge with a "
                f"precedence that names it.")

    def conductances(self, coefficient):
        """Every pair's coupling for this coefficient: W/K for a conductivity."""
        return self._scaled(coefficient, self._unit, self._element)

    def _scaled(self, coefficient, unit, element):
        if isinstance(coefficient, (int, float)) or np.ndim(coefficient) == 0:
            c = float(coefficient)
            if not c >= 0.0 or not math.isfinite(c):
                self._refuse_coefficient(c)
            return c * unit
        c = np.asarray(coefficient, dtype=float)
        if c.shape != (self.elements,):
            raise FemError(
                f"{self.label}: a coefficient is one number or one per element "
                f"({self.elements}), not {c.shape}.")
        if not (np.isfinite(c).all() and (c >= 0.0).all()):
            bad = int(np.flatnonzero(~(np.isfinite(c) & (c >= 0.0)))[0])
            self._refuse_coefficient(float(c[bad]), bad)
        return c[element] * unit

    def _refuse_coefficient(self, value, element=None):
        """A conductivity, diffusivity or electrical conductivity it cannot use.

        Negative is a body that carries heat from cold to hot - handed one, a
        body heated inside and held at 300 K came back colder than 300 K - and
        a value that is not a number makes every value it touches not one.
        Zero is allowed here: a species that does not diffuse still takes a
        stated flux. A steady solve refuses it separately.
        """
        where = "" if element is None else f" in element {element}"
        raise FemError(
            f"{self.label}: a coefficient of {value!r}{where}. A conductivity "
            f"or a diffusivity is a finite number no less than zero; a "
            f"negative one runs heat or matter uphill, and one that is not a "
            f"number turns every value it touches into one that is not either.")

    @staticmethod
    def _exchange(conditions, name):
        film = (conditions.get("film") or {}).get(name)
        flux = (conditions.get("flux") or {}).get(name, 0.0)
        h, outside = (film if film is not None else (0.0, 0.0))
        return float(h), float(outside), float(flux)

    # -- rates ---------------------------------------------------------------
    def flows(self, coefficient, values, held=None, film=None, flux=None):
        """
        What crosses into each state, per unit time: watts for heat.

        `held` gives a value for each held face; `film` a (coefficient,
        outside value) for faces exchanging through a film - W/m2/K and K for
        heat; `flux` an amount per unit area arriving through a face.
        """
        u = self._values(values, held)
        a, b = self._through_a, self._through_b
        crossing = self._scaled(coefficient, self._through_unit,
                                self._through_element) * (u[a] - u[b])
        flow = (np.bincount(a, weights=-crossing, minlength=self.size)
                + np.bincount(b, weights=crossing, minlength=self.size))
        if self._exchanging:
            g = self.conductances(coefficient) if self._passed else None
            conditions = {"film": film, "flux": flux}
            for into in self._surface_flows(g, u, conditions).values():
                for node, amount in into:
                    # A node another face holds takes no rate of its own: its
                    # value is stated, and what its face exchanges there shows
                    # up in that face's reaction.
                    if node < self.states:
                        flow[node] += amount
        return flow[:self.states]

    def _surface_flows(self, g, u, conditions):
        """(state, amount) crossing each exchanging face, by face."""
        found = {}
        n = self.states
        for surface in self._exchanging:
            h, outside, flux = self._exchange(conditions, surface.name)
            into = []
            if surface.kind == "passed":
                # The node stores nothing, so what its face exchanges and what
                # it hands the state beside it are one number - the half cell
                # and the film in series, and a stated flux whole.
                for (pair, state), area in zip(self._passed[surface.name],
                                               surface.areas):
                    into.append((state, _passed_on(g[pair], h * area,
                                                   flux * area, outside,
                                                   u[state])))
            else:
                # Every node of the face, the ones another face holds
                # included: what a film or a stated flux puts there is part of
                # what crosses this face, and at a held node it is taken off
                # that face's reaction rather than lost.
                if h:
                    rows, cols = surface.film_rows, surface.film_cols
                    amounts = h * surface.film_values * (outside - u[cols])
                    total = np.bincount(rows, weights=amounts,
                                        minlength=self.size)
                    into.extend((int(i), float(total[i]))
                                for i in np.unique(rows))
                if flux:
                    into.extend((int(node), flux * float(area))
                                for node, area in zip(surface.nodes,
                                                      surface.areas))
            found[surface.name] = into
        return found

    def face_flows(self, coefficient, values, held=None, film=None, flux=None,
                   leave_out=()):
        """
        What crosses into the body through each named face, in total.

        A face that exchanges reports what its film and its stated flux put
        into it. A held face reports its reaction: the whole row of the
        operator at each of its nodes, which counts an edge running to another
        held face as well as one reaching a state, less whatever a film or a
        flux already applied there. Summed over every named face, that is what
        crossed the boundary, so a body whose faces are all named balances.

        `leave_out` names nodes, in this operator's numbering, whose row a held
        face does not count because it is counted elsewhere: a held node on a
        face one body shares with another belongs, in that body's own account,
        to the shared face, whose flow is taken over all its nodes (stage 6b,
        review 8, B3). Nothing left out, nothing changes.
        """
        g = self.conductances(coefficient)
        u = self._values(values, held)
        conditions = {"film": film, "flux": flux}
        applied = self._surface_flows(g, u, conditions)
        found = {name: math.fsum(amount for _node, amount in into)
                 for name, into in applied.items()}
        elsewhere = np.zeros(self.size)
        for into in applied.values():
            for node, amount in into:
                elsewhere[node] += amount
        if self._held_nodes:
            # Each node's whole row: what conduction carries out of it.
            a, b = self._a, self._b
            crossing = g * (u[a] - u[b])
            row = (np.bincount(a, weights=crossing, minlength=self.size)
                   - np.bincount(b, weights=crossing, minlength=self.size))
            for name, nodes in self._held_nodes.items():
                share = self._held_weights[name]
                if len(leave_out):
                    kept = ~np.isin(nodes, np.asarray(leave_out, dtype=int))
                    nodes, share = nodes[kept], share[kept]
                found[name] = (math.fsum(share * row[nodes])
                               - math.fsum(share * elsewhere[nodes]))
        return found

    def surface_flow(self, face, coefficient, value, outside=0.0, h=0.0,
                     flux=0.0):
        """
        What crosses one surface of a stack into the state against it, from
        that state's value alone: held at `outside`, or exchanging through a
        film `h` with `outside` and a stated `flux` per unit area.

        `coefficient` is the one number the half cell's element carries. Zero
        for a face that is neither, which is insulated.
        """
        surface = self.surfaces.get(face)
        if surface is None:
            return 0.0
        single = self._single.get(face)
        if single is None:
            raise FemError(f"{self.label}: one surface's flow from one value "
                           f"is a stack's question; the {face} face reaches "
                           f"more than one state.")
        kind, unit, area = single
        conductance = float(coefficient) * unit
        if kind == "held":
            return conductance * (outside - value)
        return _passed_on(conductance, h * area, flux * area, outside, value)

    def pair_flows(self, coefficient, values, held=None):
        """(first, second, amount from first to second) between states."""
        g = self.conductances(coefficient)
        u = self._values(values, held)
        pairs = self._inside
        return (self._a[pairs], self._b[pairs],
                g[pairs] * (u[self._a[pairs]] - u[self._b[pairs]]))

    def element_means(self, values, held=None):
        """Each element's mean over the states it touches.

        Where a coefficient follows the value - a conductivity that follows
        temperature - this is where it is evaluated: at the mean of the two
        cells either side of a stack's face, and at the cell itself on the
        half cell against a surface, since the surface holds no state of its
        own. An element that touches no state takes the mean of its nodes.
        """
        u = self._values(values, held, strict=False)
        nodes = self.element_nodes
        mask = nodes < self.states
        count = mask.sum(axis=1)
        total = np.where(mask, u[nodes], 0.0).sum(axis=1)
        whole = u[nodes].mean(axis=1)
        return np.where(count > 0, total / np.maximum(count, 1), whole)

    def element_states(self):
        """For each element, the states it touches, in order."""
        return [[int(i) for i in row if i < self.states]
                for row in self.element_nodes]

    def pattern(self):
        """(rows, cols): which states each state's rate reads, off the diagonal."""
        pairs = self._inside
        a, b = self._a[pairs].tolist(), self._b[pairs].tolist()
        rows, cols = b + a, a + b
        for surface in self.surfaces.values():
            if surface.kind == "open":
                for r, c in zip(surface.film_rows, surface.film_cols):
                    if r != c and r < self.states and c < self.states:
                        rows.append(int(r))
                        cols.append(int(c))
        return rows, cols

    # -- steady states -------------------------------------------------------
    def solve(self, coefficient, held=None, film=None, flux=None,
              source=None):
        """Every node's value at steady state, the states as the unknowns.

        `source` is an amount per unit time into each state. A passed-on face
        has nothing to solve for, so an operator with one is refused here: a
        steady problem is built with its exchanging faces open.
        """
        n = self.states
        if self._passed:
            raise FemError(
                f"{self.label}: a steady solve takes its exchanging faces as "
                f"unknowns; build the operator for it with on='faces' or from "
                f"a solid.")
        u = self._values(np.zeros(n), held)
        g = self.conductances(coefficient)
        c = np.asarray(coefficient, dtype=float)
        if (c <= 0.0).any():
            where = ("" if c.ndim == 0 else
                     f" in element {int(np.flatnonzero(c <= 0.0)[0])}")
            raise FemError(
                f"{self.label}: a steady solve with a coefficient of zero"
                f"{where}. Something that does not conduct has no steady "
                f"profile to find: every value it isolates could be anything.")
        rows, cols, pairs, sign = self._matrix_entries
        data = g[pairs] * sign
        rhs = np.zeros(n)
        if source is not None:
            rhs += np.asarray(source, dtype=float)
        conditions = {"film": film, "flux": flux}
        for surface in self._exchanging:
            h, outside, stated = self._exchange(conditions, surface.name)
            if h:
                rows = np.concatenate([rows, surface.film_rows])
                cols = np.concatenate([cols, surface.film_cols])
                data = np.concatenate([data, h * surface.film_values])
                keep = surface.film_rows < n
                rhs += np.bincount(surface.film_rows[keep],
                                   weights=h * surface.film_values[keep]
                                   * outside, minlength=n)
            if stated:
                keep = surface.nodes < n
                rhs += np.bincount(surface.nodes[keep],
                                   weights=stated * surface.areas[keep],
                                   minlength=n)
        free = (rows < n) & (cols < n)
        held_part = (rows < n) & (cols >= n)
        if n:
            self._anchored(rows, cols, data, free, held_part, film)
        # What the held values push into the free rows, moved to the right.
        rhs -= np.bincount(rows[held_part],
                           weights=data[held_part] * u[cols[held_part]],
                           minlength=n)
        if n and n <= DENSE_LIMIT:
            # A small system is asked for at every evaluation of a model - a
            # current through ten cells - and building a sparse matrix costs
            # more than solving it. The same limit the integrators use.
            matrix = np.bincount(rows[free] * n + cols[free],
                                 weights=data[free],
                                 minlength=n * n).reshape(n, n)
            try:
                u[:n] = np.linalg.solve(matrix, rhs)
            except np.linalg.LinAlgError as error:
                raise FemError(f"{self.label}: the steady system could not be "
                               f"solved ({error}); it is singular.") from None
        elif n:
            matrix = sparse.csc_matrix((data[free], (rows[free], cols[free])),
                                       shape=(n, n))
            u[:n] = sparse_linalg.spsolve(matrix, rhs)
        if n:
            self._solved(matrix, u[:n], rhs)
        return u

    def capacity_matrix(self, capacity, mass="lumped"):
        """The states' capacity matrix, n x n: LUMPED - capacity per unit
        volume times each state's measure, on the diagonal - or CONSISTENT, the
        linear tetrahedron's own capacity * V_e / 20 * (1 + delta_ij) over each
        element's states (stage 8, M3-3). The two hold the same total: a
        consistent row sums to the lumped diagonal."""
        n = self.states
        cap = np.broadcast_to(np.asarray(capacity, dtype=float), (n,))
        if mass == "lumped":
            return sparse.csr_matrix((cap * self.measures[:n],
                                      (np.arange(n), np.arange(n))), shape=(n, n))
        if mass != "consistent":
            raise FemError(f"{self.label}: a capacity is lumped or consistent, not {mass!r}")
        if self.element_measures is None or self.ndim != 3:
            raise FemError(
                f"{self.label}: a consistent capacity is built from a solid's "
                f"tetrahedra; this body has none - ask it lumped")
        nodes = self.element_nodes
        rows, cols, data = [], [], []
        for e in range(self.elements):
            corners = nodes[e]
            share = self.element_measures[e] / 20.0
            for i in corners:
                if i >= n:
                    continue
                for j in corners:
                    if j >= n:
                        continue
                    # The capacity is a state's own: a per-state value is read
                    # at the row, as the lumped matrix reads it.
                    rows.append(i)
                    cols.append(j)
                    data.append(cap[i] * share * (2.0 if i == j else 1.0))
        return sparse.csr_matrix((data, (rows, cols)), shape=(n, n))

    def capacity_weights(self, capacity):
        """Each state's share of the body's lumped capacity - `capacity` per
        unit volume times its measure, over their sum: the weights of a
        coupled capacity's mean and of the heat it draws (stage 9, M3, a2's
        F-i). A consistent capacity's rows sum to the same diagonal."""
        n = self.states
        cap = np.broadcast_to(np.asarray(capacity, dtype=float), (n,))
        lumped = cap * self.measures[:n]
        return lumped / math.fsum(lumped)

    def step(self, coefficient, capacity, values, dt, held=None, film=None,
             flux=None, source=None, mass="lumped", coupled=None):
        """Every node's value one backward-Euler step of `dt` on from `values`.

        (C/dt + K + F) u1 = C/dt u0 + Q + F u_out + stated flux, with C the
        capacity LUMPED onto the states: `capacity` per unit volume (rho cp
        for heat) times each state's measure. One linear solve, so the
        coefficient is what the caller evaluated - for a conductivity that
        varies with temperature, at the step's start, lagged one step (first
        order, like the step). Nothing is kept: the clock that asks for the
        step is the app's (stage 8, M3-3). L-stable and first order; not
        Crank-Nicolson, whose stiff modes ring.

        `coupled`, J/K: a capacity held at the states' capacity-weighted mean
        temperature with no lag (stage 9, M3, a2's F-i, GATE_M3_A2_CODE_WORD).
        The heat it takes, coupled (mean1 - mean0) / dt, is drawn from every
        state by the same weights w (capacity_weights), so the system gains
        the rank-one term (coupled / dt) w w^T and the right-hand side
        (coupled / dt) w (w . u0). Solved by Sherman-Morrison: the old matrix
        against both right-hand sides in ONE solve call, one factorisation a
        step; the solve's check is on the whole system. None: as before.
        """
        n = self.states
        dt = float(dt)
        if not dt > 0.0 or not math.isfinite(dt):
            raise FemError(f"{self.label}: a transient step of {dt!r} s; a "
                           f"step forward in time is positive.")
        cap = np.broadcast_to(np.asarray(capacity, dtype=float), (n,))
        if n and not (cap > 0.0).all():
            raise FemError(
                f"{self.label}: a transient step with a capacity of zero or "
                f"less. A body that stores nothing has no transient - ask it "
                f"as a steady problem.")
        if self._passed:
            raise FemError(
                f"{self.label}: a transient step takes its exchanging faces as "
                f"unknowns; build the operator for it with on='faces' or from "
                f"a solid.")
        if coupled is not None and (isinstance(coupled, bool) or not isinstance(
                coupled, (int, float)) or not math.isfinite(coupled) or not coupled > 0.0):
            raise FemError(f"{self.label}: a coupled capacity is a number of J/K "
                           f"above zero, not {coupled!r}")
        u0 = np.asarray(values, dtype=float)[:n]
        u = self._values(np.zeros(n), held)
        storing = self.capacity_matrix(cap, mass).tocoo()
        rows, cols, pairs, sign = self._matrix_entries
        data = self.conductances(coefficient)[pairs] * sign
        # A held node keeps its value across the step, so its capacity couples
        # nothing: (u1 - u0) is zero there.
        rhs = (storing @ u0) / dt
        if source is not None:
            rhs = rhs + np.asarray(source, dtype=float)
        conditions = {"film": film, "flux": flux}
        for surface in self._exchanging:
            h, outside, stated = self._exchange(conditions, surface.name)
            if h:
                rows = np.concatenate([rows, surface.film_rows])
                cols = np.concatenate([cols, surface.film_cols])
                data = np.concatenate([data, h * surface.film_values])
                keep = surface.film_rows < n
                rhs += np.bincount(surface.film_rows[keep],
                                   weights=h * surface.film_values[keep]
                                   * outside, minlength=n)
            if stated:
                keep = surface.nodes < n
                rhs += np.bincount(surface.nodes[keep],
                                   weights=stated * surface.areas[keep],
                                   minlength=n)
        # The capacity over dt in the free rows - on the diagonal when lumped.
        rows = np.concatenate([rows, storing.row])
        cols = np.concatenate([cols, storing.col])
        data = np.concatenate([data, storing.data / dt])
        free = (rows < n) & (cols < n)
        held_part = (rows < n) & (cols >= n)
        rhs = rhs - np.bincount(rows[held_part],
                                weights=data[held_part] * u[cols[held_part]],
                                minlength=n)
        rank_one = None
        if coupled is not None and n:
            # The coupled capacity (a2's F-i): its old heat on the right, and
            # the weights as the second right-hand side of the same solve.
            weights = self.capacity_weights(cap)
            gain = float(coupled) / dt
            rhs = rhs + gain * weights * float(weights @ u0)
            rank_one = (gain, weights)
        asked = rhs if rank_one is None else np.column_stack([rhs, rank_one[1]])
        if n and n <= DENSE_LIMIT:
            matrix = np.bincount(rows[free] * n + cols[free],
                                 weights=data[free],
                                 minlength=n * n).reshape(n, n)
            solved = np.linalg.solve(matrix, asked)
        elif n:
            matrix = sparse.csc_matrix((data[free], (rows[free], cols[free])),
                                       shape=(n, n))
            solved = sparse_linalg.spsolve(matrix, asked)
        if n and rank_one is None:
            u[:n] = solved
        elif n:
            # Sherman-Morrison: (A + g w w^T)^-1 b = x - y g (w . x) / (1 + g (w . y)),
            # with A x = b and A y = w from the one call above.
            gain, weights = rank_one
            x, y = solved[:, 0], solved[:, 1]
            u[:n] = x - y * (gain * float(weights @ x) / (1.0 + gain * float(weights @ y)))
        if n:
            self._solved(matrix, u[:n], rhs, rank_one=rank_one)
        return u

    def _anchored(self, rows, cols, data, free, held_part, film):
        """Refuse a steady problem with no answer, before solving it.

        Every connected part of the body needs something fixing its level: a
        held node, or a film with a coefficient above zero at this call. A part
        with neither has no steady state - heat put in has nowhere to go, and
        with none put in any uniform value is as good as another - and a solver
        handed one returns a number anyway: 1e16 K, confidently, or numpy's
        word for a singular matrix. Said here in terms of the faces instead.
        """
        n = self.states
        link = free & (rows != cols) & (data != 0.0)
        graph = sparse.csr_matrix(
            (np.ones(int(link.sum())), (rows[link], cols[link])), shape=(n, n))
        parts, part = csgraph.connected_components(graph, directed=False)
        anchored = np.zeros(parts, dtype=bool)
        fixed = held_part & (data != 0.0)
        anchored[np.unique(part[rows[fixed]])] = True
        # A film on a free node: its own diagonal, beyond what conduction put
        # there. Worked out from the faces rather than the matrix, so a film
        # whose coefficient is zero at this call counts as nothing.
        for surface in self._exchanging:
            h = self._exchange({"film": film}, surface.name)[0]
            if h > 0.0 and surface.film_rows.size:
                on = surface.film_rows[surface.film_rows < n]
                anchored[np.unique(part[on])] = True
        if anchored.all():
            return
        loose = int((~anchored[part]).sum())
        held = sorted(s.name for s in self._held_surfaces)
        films = sorted(s.name for s in self._exchanging)
        said = []
        said.append(f"held faces: {', '.join(held)}" if held
                    else "no face is held")
        if films:
            said.append(f"exchanging faces {', '.join(films)} have no film "
                        f"above zero at this call")
        what = ("the body" if parts == 1 else
                f"{int((~anchored).sum())} of its {parts} separate parts")
        raise FemError(
            f"{self.label}: {what} - {loose} of {n} nodes - has nothing "
            f"fixing its level ({'; '.join(said)}). A steady state needs a "
            f"held face, or a film that exchanges with something, on every "
            f"connected part; without one, heat put in has nowhere to go and "
            f"any uniform value answers as well as another.")

    def _solved(self, matrix, values, rhs, rank_one=None):
        """Refuse a solution that misses its own equations.

        The structure check above catches a body with nothing fixing it; this
        catches whatever it lets through - a system singular to rounding,
        which a factorisation turns into a finite, large, wrong answer. With a
        rank-one term (gain, w) - a coupled capacity's - the equations are the
        whole system's, the matrix plus gain w w^T.
        """
        if sparse.issparse(matrix):
            made = matrix @ values
        else:
            made = matrix.dot(values)
        if rank_one is not None:
            gain, weights = rank_one
            made = made + gain * weights * float(weights @ values)
        drive = float(np.max(np.abs(rhs))) if rhs.size else 0.0
        miss = float(np.max(np.abs(made - rhs))) if rhs.size else 0.0
        if not np.isfinite(values).all() or (
                drive > 0.0 and miss > RESIDUAL_LIMIT * drive) or (
                drive == 0.0 and miss > 0.0):
            raise FemError(
                f"{self.label}: the steady solution misses its own equations "
                f"by {miss:.3g} against a drive of {drive:.3g}. The system is "
                f"singular or nearly so - a part of the body the faces barely "
                f"hold, or coefficients too far apart to solve together - so "
                f"the numbers it gave are not an answer.")

    def dissipation(self, coefficient, nodes):
        """Per element, the sum over its pairs of coupling times the
        difference squared: for a potential, the watts each element turns to
        heat, since that is u.K.u for an element whose rows sum to zero."""
        g = self.conductances(coefficient)
        u = np.asarray(nodes, dtype=float)
        drop = u[self._a] - u[self._b]
        return np.bincount(self._element, weights=g * drop * drop,
                           minlength=self.elements)


# ---------------------------------------------------------------------------
# ndim = 1
# ---------------------------------------------------------------------------

class Stack:
    """
    A body divided through its thickness, from `faces[0]` to `faces[-1]`.

    `extent` is what a unit of depth is multiplied by to make a volume: the
    cross-section of a slab in m2, the height of a cylinder in m. A sphere has
    none. A face's area is the shell's area at that depth, and the rest - each
    cell's volume and the conductance of every shell - is scikit-fem's integral
    over these cells.
    """

    ndim = 1

    def __init__(self, shape, faces, extent=1.0, label="stack"):
        if shape not in SHAPES:
            raise FemError(f"{label}: a stack is {', '.join(SHAPES)}, not "
                           f"{shape!r}")
        faces = [float(f) for f in faces]
        if len(faces) < 2 or not all(math.isfinite(f) for f in faces):
            raise FemError(f"{label}: a stack needs at least two finite faces")
        if any(not b > a for a, b in zip(faces, faces[1:])):
            raise FemError(f"{label}: a stack's faces must increase")
        if shape != "planar" and faces[0] < 0:
            raise FemError(f"{label}: a radius cannot be negative")
        extent = float(extent)
        if shape != "spherical" and not (math.isfinite(extent) and extent > 0):
            raise FemError(f"{label}: a {shape} stack needs a positive extent")
        self.label, self.shape, self.extent = label, shape, extent
        self.faces = tuple(faces)
        self.centres = tuple((a + b) / 2.0 for a, b in zip(faces, faces[1:]))
        cells = MeshLine1.init_tensor(np.array(faces))
        basis = Basis(cells, ElementLineP0(), intorder=4)
        weight = self.area_at

        @LinearForm
        def volume(v, w):
            return weight(w.x[0]) * v

        self.volumes = tuple(float(v) for v in volume.assemble(basis))
        self.areas = tuple(float(self.area_at(f)) for f in faces)
        self._unit = {}
        self._surface_unit = self._surfaces()

    # -- geometry ------------------------------------------------------------
    def area_at(self, depth):
        """The area of the surface at this depth, in m2.

        Asked with one depth or with scikit-fem's array of quadrature points,
        so a slab's constant is broadcast to whichever it was given.
        """
        if self.shape == "planar":
            return self.extent + 0.0 * depth
        if self.shape == "cylindrical":
            return 2.0 * math.pi * depth * self.extent
        return 4.0 * math.pi * depth * depth

    def _coordinate(self, depth):
        """Where a depth sits in the coordinate a shell conducts straight in."""
        if self.shape == "planar":
            return depth
        if self.shape == "cylindrical":
            return math.log(depth)
        return -1.0 / depth

    def _scale(self):
        """What a unit of that coordinate's stiffness is multiplied by."""
        if self.shape == "planar":
            return self.extent
        if self.shape == "cylindrical":
            return 2.0 * math.pi * self.extent
        return 4.0 * math.pi

    def _has_surface(self, face):
        """A face at the centre of a solid body has no area and no surface."""
        if face == "right" or self.shape == "planar":
            return True
        return self.faces[0] > 0.0

    def _line(self, points):
        """scikit-fem's stiffness on a line through these points, per element."""
        key = tuple(points)
        if key not in self._unit:
            mesh = MeshLine1.init_tensor(np.array(points))
            basis = Basis(mesh, ElementLineP1())
            local = _stiffness.coo_data(basis).tolocal()
            self._unit[key] = (mesh.t, -local[:, 0, 1] * self._scale())
        return self._unit[key]

    def _surfaces(self):
        """Each face's half cell, for a unit coefficient."""
        coordinates = [self._coordinate(c) for c in self.centres]
        found = {}
        for face in STACK_FACES:
            if not self._has_surface(face):
                found[face] = 0.0
                continue
            depth = self.faces[0] if face == "left" else self.faces[-1]
            points = ([self._coordinate(depth), coordinates[0]]
                      if face == "left" else
                      [coordinates[-1], self._coordinate(depth)])
            _t, unit = self._line(points)
            found[face] = float(unit[0])
        return found

    def surface_conductance(self, face):
        """W/K per unit coefficient from the cell against a face to the face."""
        return self._surface_unit[face]

    # -- operators -----------------------------------------------------------
    def operator(self, held=(), exchanging=(), on="cells"):
        """The operator with values at the cells (`on="cells"`) or the faces.

        `held` and `exchanging` name faces, `left` or `right`; any other face
        is insulated. At the cells a held face's surface is a held node and an
        exchanging face's is passed on. At the faces the two surfaces are
        nodes of the mesh themselves, so a held one is held and an exchanging
        one is an unknown like any other.
        """
        held, exchanging = tuple(held), tuple(exchanging)
        for face in held + exchanging:
            if face not in STACK_FACES:
                raise FemError(f"{self.label}: a stack's faces are left and "
                               f"right, not {face!r}")
        if set(held) & set(exchanging):
            raise FemError(f"{self.label}: a face is held or exchanging, not "
                           f"both")
        if on == "cells":
            return self._cell_operator(held, exchanging)
        if on == "faces":
            return self._face_operator(held, exchanging)
        raise FemError(f"{self.label}: an operator is on 'cells' or 'faces', "
                       f"not {on!r}")

    def _cell_operator(self, held, exchanging):
        n = len(self.centres)
        coordinates = [self._coordinate(c) for c in self.centres]
        a, b, unit, element, nodes = [], [], [], [], []
        if n > 1:
            t, conductance = self._line(coordinates)
            a.extend(int(i) for i in t[0])
            b.extend(int(i) for i in t[1])
            unit.extend(float(g) for g in conductance)
            element.extend(range(n - 1))
            nodes.extend([int(t[0, e]), int(t[1, e])] for e in range(n - 1))
        surfaces, size = {}, n
        for face in STACK_FACES:
            if face not in held and face not in exchanging:
                continue
            if not self._has_surface(face):
                continue
            state = 0 if face == "left" else n - 1
            node = size
            size += 1
            a.append(state)
            b.append(node)
            unit.append(self._surface_unit[face])
            element.append(len(nodes))
            nodes.append([state, node])
            area = self.areas[0] if face == "left" else self.areas[-1]
            surfaces[face] = Surface(face, "held" if face in held else "passed",
                                     [node], [area])
        return Operator(self.label, 1, n, size, (a, b, unit, element),
                        len(nodes), nodes, self.volumes, surfaces,
                        places=list(range(n)) + [None] * (size - n))

    def _face_operator(self, held, exchanging):
        if self.shape != "planar" and self.faces[0] <= 0.0:
            raise FemError(
                f"{self.label}: a potential across a solid {self.shape} body "
                f"would come from a point on its axis, where it is infinite. "
                f"A body with a bore has an inner face to hold.")
        count = len(self.faces)
        t, conductance = self._line([self._coordinate(f) for f in self.faces])
        order = [i for i in range(count)
                 if not ((i == 0 and "left" in held)
                         or (i == count - 1 and "right" in held))]
        states = len(order)
        order += [i for i in range(count) if i not in order]
        number = {old: new for new, old in enumerate(order)}
        a = [number[int(i)] for i in t[0]]
        b = [number[int(i)] for i in t[1]]
        nodes = [[number[int(t[0, e])], number[int(t[1, e])]]
                 for e in range(count - 1)]
        surfaces = {}
        for face, index in (("left", 0), ("right", count - 1)):
            if face in held or face in exchanging:
                surfaces[face] = Surface(
                    face, "held" if face in held else "open", [number[index]],
                    [self.areas[index]],
                    film=([number[index]], [number[index]],
                          [self.areas[index]]))
        return Operator(self.label, 1, states, count,
                        (a, b, [float(g) for g in conductance],
                         list(range(count - 1))),
                        count - 1, nodes, [0.0] * states, surfaces,
                        places=order)


# ---------------------------------------------------------------------------
# ndim = 3
# ---------------------------------------------------------------------------

class Solid:
    """
    A body filled with linear tetrahedra, from a `g4meshfield.Mesh`.

    Its named faces are the mesh's, and a face carries a condition only where
    the mesh gives the triangles covering it: those are what a film and a flux
    are integrated over, and a face known only by its points has no area to
    integrate.
    """

    ndim = 3

    def __init__(self, mesh, label=None):
        from g4meshfield import Mesh, MeshFieldError
        if not isinstance(mesh, Mesh):
            mesh = Mesh.from_dict(mesh)
        label = label or mesh.geometry
        try:
            mesh.usable(f"the mesh of {label}")
        except MeshFieldError as error:
            raise FemError(str(error)) from None
        if mesh.cell_type != "tetra" or mesh.support != "body":
            raise FemError(
                f"{label}: a solid is linear tetrahedra filling a body, not "
                f"{mesh.cell_type} cells on a {mesh.support}")
        self.label, self.mesh = label, mesh
        points = np.ascontiguousarray(np.array(mesh.points, dtype=float).T)
        cells = np.ascontiguousarray(np.array(mesh.cells, dtype=int).T)
        self._skmesh = MeshTet(points, cells)
        self._basis = Basis(self._skmesh, ElementTetP1())
        self._local = _stiffness.coo_data(self._basis).tolocal()
        self.measures = np.asarray(_measure.assemble(self._basis), dtype=float)
        self.volume = float(np.sum(self.measures))
        self._facets = None
        self._faces = {}

    def _facet_index(self):
        if self._facets is None:
            facets = np.sort(self._skmesh.facets, axis=0)
            self._facets = {tuple(int(i) for i in facets[:, k]): k
                            for k in range(facets.shape[1])}
        return self._facets

    def face(self, name):
        """(nodes, area per node, film triplets) for a named face."""
        if name in self._faces:
            return self._faces[name]
        if name not in self.mesh.faces:
            raise FemError(f"{self.label}: the mesh has no face {name!r}; it "
                           f"has {', '.join(sorted(self.mesh.faces)) or 'none'}")
        triangles = self.mesh.face_cells.get(name)
        if not triangles:
            raise FemError(
                f"{self.label}: face {name!r} is known by its points only. A "
                f"condition on it is integrated over its triangles, and the "
                f"mesh does not give them.")
        index = self._facet_index()
        chosen = []
        for triangle in triangles:
            key = tuple(sorted(int(i) for i in triangle))
            if key not in index:
                raise FemError(f"{self.label}: a triangle of face {name!r} is "
                               f"not a face of any tetrahedron")
            chosen.append(index[key])
        basis = FacetBasis(self._skmesh, ElementTetP1(),
                           facets=np.array(chosen, dtype=int))
        areas = np.asarray(_measure.assemble(basis), dtype=float)
        film = _film.assemble(basis).tocoo()
        nodes = np.array(sorted(set(int(i) for i in self.mesh.faces[name])),
                         dtype=int)
        found = (nodes, areas, (film.row, film.col, film.data))
        self._faces[name] = found
        return found

    def measures_of(self, cells):
        """
        Each node's share of the volume of `cells` alone, in m3.

        What `measures` is for the whole mesh, for some of its elements: a
        body's own part of a mesh several bodies share. A heat spread evenly
        through that body is this, times its density - scikit-fem's integral
        of each node's basis function over those elements and no others.
        """
        chosen = np.array(sorted(int(i) for i in cells), dtype=int)
        if not chosen.size:
            return np.zeros(len(self.mesh.points))
        basis = Basis(self._skmesh, ElementTetP1(), elements=chosen)
        return np.asarray(_measure.assemble(basis), dtype=float)

    def crossing(self, triangles, inside, coefficient, values):
        """
        What crosses an inner face, out of the body whose elements `inside`
        are, by those elements alone: the integral of -k grad u . n over
        `triangles`, in the units of the coefficient times the value per metre
        times m2 - watts, for a conductivity and kelvin.

        Two bodies solved as one system share the nodes of the face between
        them, so what leaves one and enters the other agree there by
        construction, and a balance built on that cannot fail. This is the
        other number: each side's own account of the face, from its own
        elements' gradient - scikit-fem's, on its one-sided facet basis; no
        gradient is written here. The two differ by what the mesh leaves
        unresolved, close as it is refined, and can disagree.

        `values` is one per mesh point, `coefficient` one number for that body.
        """
        inside = set(int(i) for i in inside)
        index = self._facet_index()
        facets = []
        for triangle in triangles:
            key = tuple(sorted(int(i) for i in triangle))
            if key not in index:
                raise FemError(f"{self.label}: a triangle of the inner face is "
                               f"not a face of any tetrahedron")
            facets.append(index[key])
        facets = np.array(facets, dtype=int)
        owners = self._skmesh.f2t[:, facets]
        if (owners < 0).any():
            raise FemError(f"{self.label}: that face is on the outside of the "
                           f"mesh; what crosses it is its reaction")
        values = np.asarray(values, dtype=float)
        k = float(coefficient)
        total = 0.0
        for side in (0, 1):
            mine = np.array([int(t) in inside for t in owners[side]], dtype=bool)
            other = np.array([int(t) in inside for t in owners[1 - side]],
                             dtype=bool)
            if (mine & other).any():
                raise FemError(f"{self.label}: that face has the same body on "
                               f"both sides, so nothing crosses out of it")
            chosen = facets[mine]
            if not chosen.size:
                continue
            basis = InteriorFacetBasis(self._skmesh, ElementTetP1(),
                                       facets=chosen, side=side)
            part = float(_outflow.assemble(basis, u=basis.interpolate(values)))
            # scikit-fem's normal leaves side 0's element. Out of this body is
            # that where this body is side 0, and against it where it is not.
            total += k * (part if side == 0 else -part)
        return total

    def operator(self, held=(), exchanging=(), on="cells", precedence=()):
        """The operator with values at the vertices, whatever `on` says.

        `precedence` names held faces in the order they keep a node they share
        with another held face at a different value - see `Operator._agree`.
        """
        held, exchanging = tuple(held), tuple(exchanging)
        stray = [name for name in precedence if name not in held]
        if stray:
            raise FemError(
                f"{self.label}: a precedence names {', '.join(stray)}, which "
                f"{'is' if len(stray) == 1 else 'are'} not held. It says which "
                f"held face keeps an edge two of them share.")
        if set(held) & set(exchanging):
            raise FemError(f"{self.label}: a face is held or exchanging, not "
                           f"both")
        count = len(self.mesh.points)
        fixed = set()
        for name in held:
            fixed.update(int(i) for i in self.face(name)[0])
        order = [i for i in range(count) if i not in fixed]
        states = len(order)
        order += sorted(fixed)
        number = np.empty(count, dtype=int)
        number[np.array(order, dtype=int)] = np.arange(count)
        t = self._skmesh.t
        a, b, unit, element = _pairs(self._local, t)
        surfaces = {}
        for name in held:
            nodes, areas, _film_t = self.face(name)
            surfaces[name] = Surface(name, "held", number[nodes], areas[nodes])
        for name in exchanging:
            nodes, areas, (rows, cols, values) = self.face(name)
            surfaces[name] = Surface(name, "open", number[nodes],
                                     areas[nodes],
                                     film=(number[rows], number[cols], values))
        measures = self.measures[np.array(order[:states], dtype=int)]
        p = self._skmesh.p
        edges = [p[:, t[k]] - p[:, t[0]] for k in (1, 2, 3)]
        volumes = np.abs(np.einsum("ij,ij->j", edges[0],
                                   np.cross(edges[1].T, edges[2].T).T)) / 6.0
        return Operator(self.label, 3, states, count,
                        (number[a], number[b], unit, element),
                        t.shape[1], number[t.T], measures, surfaces,
                        places=order, precedence=precedence,
                        element_measures=volumes)
