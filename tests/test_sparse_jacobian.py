"""
A Jacobian built from what the model says about itself, and nothing lost by it.

    python tests/test_sparse_jacobian.py

Roadmap stage 1 put NumPy and SciPy under the integrators. Three things had to
stay true through that, and this is where each of them is pinned.

1. **The arithmetic did not change.** The explicit integrators do the same
   operations in the same order on arrays that they used to do on lists, so
   they are compared against the list form to the last bit. The stiff one now
   factorises with LAPACK or SuperLU rather than a hand-written LU, so it is
   compared to rounding - and to the same count of accepted and rejected steps,
   which is the part that would move first if a Jacobian were different.
2. **A declared structure covers the truth.** Every structure the thermal
   stack declares is compared entry by entry against a Jacobian taken one state
   at a time, on temperatures chosen to be uneven, and a structured Jacobian of
   a real study is compared against the dense one.
3. **A structure that is wrong gets caught.** A block that lies about its
   coupling has to be found out by the probe, finish on dense Jacobians, say so
   in the result, and land on exactly the answer a dense run gives.

The list-based integrators below are the ones that ran before stage 1, kept
here verbatim apart from comments. They are the reference and nothing else.
"""

import json
import math
import os
import random
import sys
import time
import types
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import g4blocks  # noqa: F401  (registers the block types)
import g4compile
import g4gen
import g4molecule
import g4regions
import g4study
import g4system
from g4system import Block, Param, Port


# ---------------------------------------------------------------------------
# The integrators as they were: lists in, lists out
# ---------------------------------------------------------------------------

def reference_error_norm(self, y, trial, error):
    g4system._finite(trial, "trial state")
    g4system._finite(error, "local error estimate")
    tolerances = [self._atol[i] + self.solver["rtol"] *
                  max(abs(y[i]), abs(trial[i])) for i in range(len(y))]
    norm = max((abs(error[i]) / tol for i, tol in enumerate(tolerances)),
               default=0.0)
    for index in self._nonnegative:
        if trial[index] < -tolerances[index]:
            norm = max(norm, -trial[index] / tolerances[index])
    return norm


def reference_rk4(self, t0, t1, y, order, loop, held, ctx):
    n = max(1, int(self.solver.get("substeps", 4)))
    if self.solver.get("max_step"):
        n = max(n, int(math.ceil((t1 - t0) / self.solver["max_step"])))
    h = (t1 - t0) / n
    t = t0
    for _ in range(n):
        k1 = self._rhs(t, y, order, loop, held).tolist()
        y2 = [y[i] + 0.5 * h * k1[i] for i in range(len(y))]
        k2 = self._rhs(t + 0.5 * h, y2, order, loop, held).tolist()
        y3 = [y[i] + 0.5 * h * k2[i] for i in range(len(y))]
        k3 = self._rhs(t + 0.5 * h, y3, order, loop, held).tolist()
        y4 = [y[i] + h * k3[i] for i in range(len(y))]
        k4 = self._rhs(t + h, y4, order, loop, held).tolist()
        y = [y[i] + h * (k1[i] + 2 * k2[i] + 2 * k3[i] + k4[i]) / 6.0
             for i in range(len(y))]
        t += h
        ctx.check_cancel()
    return y, n, 0, False


def reference_rk45(self, t0, t1, y, order, loop, held, ctx):
    span = t1 - t0
    if not y:
        return y, 1, 0, False
    h = self._h0 if getattr(self, "_h0", None) else span
    h_min, h_max = self._step_limits(t0, t1)
    h = min(max(h, h_min), h_max)
    t = t0
    accepted = rejected = 0
    budget = self.solver["max_substeps"]
    while t < t1:
        h_min, h_max = self._step_limits(t, t1)
        h = min(max(h, h_min), h_max)
        k = []
        for stage in range(6):
            ys = list(y)
            for j, coeff in enumerate(self._CK_B[stage]):
                if coeff:
                    kj = k[j]
                    for i in range(len(y)):
                        ys[i] += h * coeff * kj[i]
            k.append(self._rhs(t + self._CK_A[stage] * h, ys, order, loop,
                               held).tolist())
        y5 = list(y)
        y4 = list(y)
        for stage in range(6):
            c5, c4 = self._CK_C5[stage], self._CK_C4[stage]
            ks = k[stage]
            for i in range(len(y)):
                if c5:
                    y5[i] += h * c5 * ks[i]
                if c4:
                    y4[i] += h * c4 * ks[i]
        err = reference_error_norm(self, y, y5, [a - b for a, b in zip(y5, y4)])
        if err <= 1.0:
            t = t1 if h >= t1 - t else t + h
            y = y5
            accepted += 1
        else:
            rejected += 1
        factor = 0.9 * (err ** -0.2) if err > 0 else 5.0
        h = max(h_min, h * min(max(factor, 0.2), 5.0))
        budget -= 1
        if budget <= 0 and t < t1:
            raise g4system.SystemError("reference rk45 ran out of substeps")
        ctx.check_cancel()
    self._h0 = h
    return y, accepted, rejected, False


def reference_jacobian(self, t, y, order, loop, held, f0):
    n = len(y)
    jac = [[0.0] * n for _ in range(n)]
    for j in range(n):
        scale = max(abs(y[j]), self._atol[j] / self.solver["rtol"], 1e-300)
        delta = max(math.sqrt(math.ulp(1.0)) * scale, math.ulp(y[j]))
        yp = list(y)
        yp[j] += delta
        delta = yp[j] - y[j]
        fp = self._rhs(t, yp, order, loop, held).tolist()
        for i in range(n):
            jac[i][j] = (fp[i] - f0[i]) / delta
    return jac


def reference_ros2(self, t0, t1, y, order, loop, held, ctx):
    n = len(y)
    if n == 0:
        return y, 1, 0, False
    span = t1 - t0
    h = self._h0 if getattr(self, "_h0", None) else span * 0.01
    h_min, h_max = self._step_limits(t0, t1)
    h = min(max(h, h_min), h_max)
    gamma = 1.0 - math.sqrt(2.0) / 2.0
    t = t0
    accepted = rejected = 0
    budget = self.solver["max_substeps"]
    max_age = int(self.solver.get("jacobian_age", 25))
    jac = None
    jac_age = 0
    lu = perm = None
    lu_h = None
    while t < t1:
        h_min, h_max = self._step_limits(t, t1)
        h = min(max(h, h_min), h_max)
        f0 = self._rhs(t, y, order, loop, held).tolist()
        if jac is None or jac_age >= max_age:
            jac = reference_jacobian(self, t, y, order, loop, held, f0)
            jac_age = 0
            lu = None
        if lu is None or lu_h != h:
            w = [[(1.0 if i == j else 0.0) - h * gamma * jac[i][j]
                  for j in range(n)] for i in range(n)]
            lu, perm = g4system.lu_decompose(w)
            lu_h = h
        k1 = g4system.lu_solve(lu, perm, [h * f0[i] for i in range(n)])
        y1 = [y[i] + k1[i] for i in range(n)]
        f1 = self._rhs(t + h, y1, order, loop, held).tolist()
        k2 = g4system.lu_solve(lu, perm,
                               [h * f1[i] - 2.0 * k1[i] for i in range(n)])
        y_new = [y[i] + 1.5 * k1[i] + 0.5 * k2[i] for i in range(n)]
        err = reference_error_norm(self, y, y_new,
                                   [0.5 * (k1[i] + k2[i]) for i in range(n)])
        if err <= 1.0:
            t = t1 if h >= t1 - t else t + h
            y = y_new
            accepted += 1
            jac_age += 1
        else:
            rejected += 1
            jac = None
        factor = 0.9 * (err ** -0.5) if err > 0 else 4.0
        h = max(h_min, h * min(max(factor, 0.25), 4.0))
        budget -= 1
        if budget <= 0 and t < t1:
            raise g4system.SystemError("reference ros2 ran out of substeps")
        ctx.check_cancel()
    self._h0 = h
    return y, accepted, rejected, False


# ---------------------------------------------------------------------------
# Small models
# ---------------------------------------------------------------------------

class Pendulum(Block):
    """Smooth, nonlinear, and not stiff: what the explicit integrators are for."""
    TYPE = "test_pendulum"
    FEEDTHROUGH = "none"
    OUTPUTS = (Port("theta", "angle", "rad"),)

    def state_names(self):
        return ["theta", "omega"]

    def initial_state(self):
        return [1.2, 0.0]

    def derivatives(self, t, y, u):
        assert isinstance(y, list), "a block is handed a list"
        return [y[1], -math.sin(y[0]) - 0.1 * y[1]]

    def outputs(self, t, y, u):
        assert isinstance(y, list), "a block is handed a list"
        return {"theta": y[0]}


class Robertson(Block):
    """Robertson's kinetics, with the fast rates slowed enough to finish."""
    TYPE = "test_robertson"
    FEEDTHROUGH = "none"
    OUTPUTS = (Port("a", "moles", "mol"),)

    def state_names(self):
        return ["a", "b", "c"]

    def initial_state(self):
        return [1.0, 0.0, 0.0]

    def derivatives(self, t, y, u):
        a, b, c = y
        return [-0.04 * a + 1e2 * b * c,
                0.04 * a - 1e2 * b * c - 30.0 * b * b,
                30.0 * b * b]

    def outputs(self, t, y, u):
        return {"a": y[0]}


class Chain(Block):
    """Each state diffuses into its neighbours. Whether it says so is a switch."""
    TYPE = "test_chain"
    FEEDTHROUGH = "none"
    PARAMS = (Param("n", kind="int", default=30), Param("rate", default=40.0),
              Param("honest", kind="bool", default=True))
    OUTPUTS = (Port("first", "amount", ""),)

    def state_names(self):
        return [f"c{i}" for i in range(int(self.p("n")))]

    def initial_state(self):
        n = int(self.p("n"))
        return [1.0 if i < n // 2 else 0.0 for i in range(n)]

    def derivatives(self, t, y, u):
        rate, n = self.p("rate"), len(y)
        return [rate * ((y[i - 1] if i else y[i]) - 2.0 * y[i] +
                        (y[i + 1] if i < n - 1 else y[i]))
                for i in range(n)]

    def outputs(self, t, y, u):
        return {"first": y[0]}

    def jacobian_pattern(self):
        n = int(self.p("n"))
        if not self.p("honest"):
            return [], []                # only the implied diagonal: a lie
        return (list(range(1, n)) + list(range(n - 1)),
                list(range(n - 1)) + list(range(1, n)))


class Lag(Block):
    """One state chasing its input."""
    TYPE = "test_lag"
    FEEDTHROUGH = "none"
    INPUTS = (Port("u", "power", "W"),)
    OUTPUTS = (Port("y", "power", "W"),)
    PARAMS = (Param("tau", default=5.0),)

    def state_names(self):
        return ["y"]

    def initial_state(self):
        return [0.0]

    def derivatives(self, t, y, u):
        return [(u["u"] - y[0]) / self.p("tau")]

    def outputs(self, t, y, u):
        return {"y": y[0]}


class Twice(Block):
    """No state; its output is its input doubled, at the same instant."""
    TYPE = "test_twice"
    FEEDTHROUGH = "all"
    INPUTS = (Port("x", "power", "W"),)
    OUTPUTS = (Port("out", "power", "W"),)

    def outputs(self, t, y, u):
        return {"out": 2.0 * u["x"]}


def bar(name="bar", **settings):
    params = {"n_nodes": 12, "length": 0.02, "area": 0.01, "k": 15.0,
              "rho": 7900.0, "cp": 500.0, "T0": 300.0, "left_bc": "insulated",
              "right_bc": "convective", "h": 3000.0}
    params.update(settings)
    block = g4system.make_block("thermal_bar", name, params)
    block.configure()
    return block


def finals(result, system):
    return {label: result.final(label) for label in system._state_labels}


class NoCancel:
    def check_cancel(self):
        pass


def prepared(system):
    """A system laid out the way `run` lays one out, ready for its pieces."""
    system._validate_solver()
    system._wire_shapes()           # `run` draws these when it checks the model
    order, loop = system._schedule()
    system._layout_state()
    system._layout_feedthrough()
    system._mark_connected_inputs()
    system._h0 = None
    system._left_endpoint = None
    system._jacobian_structure = system._plan_jacobian()
    system._jacobian_fallback = None
    return order, loop, {}, NoCancel()


def plate(nodes, jacobian="auto"):
    """The shipped cooled-plate study, at a stated resolution."""
    with open(os.path.join(ROOT, "studies", "27_converge_plate.json"),
              encoding="utf-8") as handle:
        data = json.load(handle)
    for domain in data["domains"]:
        if domain["capability"] == "heat":
            domain["params"]["nodes"] = nodes
    plan = g4compile.compile_study(g4study.Study.from_dict(data),
                                   g4regions.SystemSpec.from_dict(data["model"]))
    plan.model.solver["jacobian"] = jacobian
    return plan.model, data["schedule"]["dt"]


# ---------------------------------------------------------------------------
# 1. The arithmetic did not change
# ---------------------------------------------------------------------------

class TheArithmeticDidNotChange(unittest.TestCase):

    def pendulum_run(self, integrator, reference=None):
        system = g4system.System("pendulum")
        system.add(Pendulum("p"))
        system.solver.update(integrator=integrator, t_end=20.0, dt=1.0,
                             substeps=8)
        if reference is not None:
            setattr(system, f"_integrate_{integrator}",
                    types.MethodType(reference, system))
        result = system.run()
        return result, system

    def test_rk45_is_the_list_form_to_the_bit(self):
        new, system = self.pendulum_run("rk45")
        old, _ = self.pendulum_run("rk45", reference_rk45)
        self.assertEqual(new.steps, old.steps)
        self.assertEqual(new.rejected, old.rejected)
        for label in ("p:theta", "p:omega"):
            self.assertEqual(new.data[label], old.data[label], label)

    def test_rk4_is_the_list_form_to_the_bit(self):
        new, _ = self.pendulum_run("rk4")
        old, _ = self.pendulum_run("rk4", reference_rk4)
        for label in ("p:theta", "p:omega"):
            self.assertEqual(new.data[label], old.data[label], label)

    def stiff_system(self):
        system = g4system.System("stiff")
        system.add(Robertson("chem"))
        system.add(bar("wall", n_nodes=12, k_of_T="12.0 + 0.004 * T"))
        system.add(g4blocks.Constant("heat", {"value": 4000.0}))
        system.connect("heat", "out", "wall", "q_in")
        system.solver.update(integrator="ros2", t_end=60.0, dt=10.0)
        return system

    def test_ros2_matches_the_list_form_to_rounding_and_step_for_step(self):
        new_system = self.stiff_system()
        new = new_system.run()
        old_system = self.stiff_system()
        old_system._integrate_ros2 = types.MethodType(reference_ros2, old_system)
        old = old_system.run()
        self.assertEqual((new.steps, new.rejected), (old.steps, old.rejected))
        for label, value in finals(old, old_system).items():
            self.assertAlmostEqual(new.final(label), value,
                                   delta=1e-10 * max(abs(value), 1e-12),
                                   msg=label)

    def test_a_block_is_still_handed_lists(self):
        for integrator in ("rk45", "rk4", "ros2"):
            result, _ = self.pendulum_run(integrator)
            self.assertTrue(math.isfinite(result.final("p:theta")), integrator)


# ---------------------------------------------------------------------------
# 2. A declared structure covers the truth
# ---------------------------------------------------------------------------

def dense_jacobian_of(block, y, u, step=1e-3):
    """Which derivatives moved, state by state - exactly, not approximately."""
    base = block.derivatives(0.0, list(y), u)
    moved = np.zeros((len(y), len(y)), dtype=bool)
    for j in range(len(y)):
        nudged = list(y)
        nudged[j] += step
        after = block.derivatives(0.0, nudged, u)
        moved[:, j] = [a != b for a, b in zip(after, base)]
    return moved


def declared_of(block, n):
    rows, cols = block.jacobian_pattern()
    allowed = np.eye(n, dtype=bool)
    allowed[np.asarray(rows, dtype=int), np.asarray(cols, dtype=int)] = True
    return allowed


class TheStackDeclaresEnough(unittest.TestCase):

    CASES = [
        {"geometry": "planar"},
        {"geometry": "cylindrical", "length_z": 0.05},
        {"geometry": "cylindrical", "length_z": 0.05, "r_inner": 0.004},
        {"geometry": "spherical"},
        {"geometry": "spherical", "r_inner": 0.002},
        {"geometry": "planar", "k_of_T": "10.0 + 0.02 * T"},
        {"geometry": "planar", "cp_of_T": "400.0 + 0.3 * T"},
        {"geometry": "cylindrical", "length_z": 0.05,
         "k_of_T": "2.0 + 3000.0 / (T - 100.0)", "cp_of_T": "300.0 + 0.1 * T"},
    ]
    FACES = [("insulated", "convective"), ("fixed", "fixed"),
             ("convective", "insulated"), ("fixed", "convective")]

    def uneven(self, n):
        rng = random.Random(7)
        return [350.0 + 600.0 * rng.random() for _ in range(n)]

    def inputs(self):
        return {"q_in": 2500.0, "T_left": 320.0, "T_right": 290.0,
                "h_left": 0.0, "h_right": 1500.0}

    def test_every_dependency_the_stack_has_is_one_it_declares(self):
        n = 15
        for case in self.CASES:
            for left, right in self.FACES:
                block = bar(n_nodes=n, left_bc=left, right_bc=right,
                            length=0.01, **case)
                moved = dense_jacobian_of(block, self.uneven(n), self.inputs())
                undeclared = moved & ~declared_of(block, n)
                self.assertFalse(undeclared.any(),
                                 f"{case} {left}/{right}: undeclared "
                                 f"{np.argwhere(undeclared)[:3].tolist()}")

    def test_one_conductivity_is_one_per_element_to_the_bit(self):
        """The fast path is the general one with nothing varying.

        Until stage 5 the bar had two forms, an array one for a constant
        conductivity and a face-by-face loop for one that varies, and this
        held them equal to the bit. Both are the finite-element backend's
        operator now; what is left to hold is that handing it one number and
        handing it that number for every element are the same arithmetic.
        """
        n = 40
        for case in self.CASES:
            if "k_of_T" in case:
                continue                 # that one is per element already
            for left, right in self.FACES:
                block = bar(n_nodes=n, left_bc=left, right_bc=right, **case)
                y, u = self.uneven(n), self.inputs()
                fast = block.derivatives(0.0, y, u)
                every = [block.p("k")] * block._operator.elements
                block.conductivities = lambda temps, every=every: every
                self.assertEqual(fast, block.derivatives(0.0, y, u),
                                 f"{case} {left}/{right}")

    def test_a_composition_hook_makes_it_decline(self):
        block = bar()
        block.k_scale = lambda index, temperature: 1.0
        self.assertIsNone(block.jacobian_pattern())

    def test_the_geometry_it_hands_out_cannot_reshape_it(self):
        block = bar(geometry="cylindrical", length_z=0.05)
        geometry = block.cell_geometry()
        self.assertIsInstance(geometry["volumes"], tuple)
        geometry["faces"] = None
        self.assertIsNotNone(block.cell_geometry()["faces"])

    def test_ten_thousand_cells_is_a_setting_it_accepts(self):
        block = bar(n_nodes=10000)
        self.assertEqual(len(block.state_names()), 10000)


class AStructuredJacobianIsTheDenseOne(unittest.TestCase):

    def test_on_the_shipped_cooled_plate(self):
        model, _dt = plate(40)
        order, loop, held, _ctx = prepared(model)
        structure = model._jacobian_structure
        self.assertIsNotNone(structure, "the plate declares its structure")
        # A real profile rather than the uniform start, so every term is live.
        y = np.array([300.0 + 400.0 * (i / 39.0) ** 2 for i in range(40)])
        f0 = model._rhs(0.0, y, order, loop, held)
        delta = model._perturbations(y)
        sparse = structure.build(model, 0.0, y, order, loop, held, f0, delta)
        dense = model._dense_jacobian(0.0, y, order, loop, held, f0, delta)
        np.testing.assert_allclose(sparse.toarray(), dense, rtol=1e-12, atol=0.0)
        self.assertIsNone(structure.check(model, 0.0, y, order, loop, held, f0,
                                          delta, sparse))

    def test_and_so_the_run_is_the_same_run(self):
        runs = {}
        for jacobian in ("auto", "dense"):
            model, dt = plate(60, jacobian)
            runs[jacobian] = (model.run(t_end=200.0, dt=dt), model)
        (auto, model), (dense, _) = runs["auto"], runs["dense"]
        self.assertEqual(auto.jacobian["structure"], "sparse")
        self.assertEqual(dense.jacobian["structure"], "dense")
        # Three groups for a chain of cells, one more for the face the stream
        # reads, and one evaluation to check it: five, whatever the cell count.
        self.assertEqual(auto.jacobian["evaluations"], 5)
        self.assertEqual((auto.steps, auto.rejected),
                         (dense.steps, dense.rejected))
        for label, value in finals(dense, model).items():
            self.assertAlmostEqual(auto.final(label), value,
                                   delta=1e-12 * abs(value), msg=label)


class TheWiringIsPartOfTheStructure(unittest.TestCase):

    def system(self, jacobian="auto"):
        system = g4system.System("wired")
        system.add(g4blocks.Constant("demand", {"value": 1500.0}))
        system.add(Lag("lag"))
        system.add(Twice("twice"))
        system.add(bar("wall", n_nodes=50))
        system.connect("demand", "out", "lag", "u")
        system.connect("lag", "y", "twice", "x")
        system.connect("twice", "out", "wall", "q_in")
        system.solver.update(integrator="ros2", t_end=120.0, dt=20.0,
                             jacobian=jacobian)
        return system

    def test_a_change_reaches_through_a_block_with_no_state(self):
        system = self.system()
        prepared(system)
        self.assertEqual(system._reaches("lag"), {"twice", "wall"})
        self.assertEqual(system._reaches("wall"), set())
        structure = system._jacobian_structure
        self.assertIsNotNone(structure)
        lag = system._slices["lag"][0]
        lo, hi = system._slices["wall"]
        pattern = np.zeros((structure.n, structure.n), dtype=bool)
        for j in range(structure.n):
            pattern[structure.indices[structure.indptr[j]:structure.indptr[j + 1]], j] = True
        self.assertTrue(pattern[lo:hi, lag].all(),
                        "every cell of the wall reads the lag through its heating")

    def test_and_the_run_agrees_with_a_dense_one(self):
        auto_system, dense_system = self.system("auto"), self.system("dense")
        auto, dense = auto_system.run(), dense_system.run()
        self.assertEqual(auto.jacobian["structure"], "sparse")
        self.assertNotIn("fell_back_at", auto.jacobian)
        self.assertEqual((auto.steps, auto.rejected),
                         (dense.steps, dense.rejected))
        for label, value in finals(dense, dense_system).items():
            self.assertAlmostEqual(auto.final(label), value,
                                   delta=1e-10 * max(abs(value), 1e-9),
                                   msg=label)


class ColouringGroupsWhatSharesNoRow(unittest.TestCase):

    def chain(self, n):
        return (list(range(1, n)) + list(range(n - 1)),
                list(range(n - 1)) + list(range(1, n)))

    def test_a_chain_of_ten_thousand_is_three_groups(self):
        rows, cols = self.chain(10000)
        self.assertEqual(g4system.JacobianStructure(10000, rows, cols).groups, 3)

    def test_a_state_everyone_reads_costs_one_more(self):
        n = 10000
        rows, cols = self.chain(n)
        rows += list(range(n))
        cols += [n - 1] * n
        self.assertEqual(g4system.JacobianStructure(n, rows, cols).groups, 4)

    def test_a_row_that_reads_everything_leaves_nothing_to_group(self):
        n = 200
        rows, cols = self.chain(n)
        rows += [0] * n
        cols += list(range(n))
        self.assertEqual(g4system.JacobianStructure(n, rows, cols).groups, n)


# ---------------------------------------------------------------------------
# 3. A structure that is wrong gets caught
# ---------------------------------------------------------------------------

class AStructureThatLiesIsCaught(unittest.TestCase):

    def run_chain(self, honest, jacobian="auto"):
        system = g4system.System("chain")
        system.add(Chain("chain", {"honest": honest}))
        system.solver.update(integrator="ros2", t_end=2.0, dt=0.5,
                             jacobian=jacobian)
        return system.run(), system

    def test_the_lie_is_found_and_named(self):
        result, _ = self.run_chain(honest=False)
        self.assertEqual(result.jacobian["structure"], "dense")
        self.assertIn("fell_back_at", result.jacobian)
        said = [m for m in result.messages if "left out a dependency" in m]
        self.assertEqual(len(said), 1, result.messages)
        self.assertIn("chain", said[0])

    def test_and_the_answer_is_the_dense_answer_exactly(self):
        lied, system = self.run_chain(honest=False)
        dense, _ = self.run_chain(honest=True, jacobian="dense")
        self.assertEqual((lied.steps, lied.rejected), (dense.steps, dense.rejected))
        for label in system._state_labels:
            self.assertEqual(lied.final(label), dense.final(label), label)

    def test_while_the_truth_is_used_and_agrees(self):
        honest, system = self.run_chain(honest=True)
        dense, _ = self.run_chain(honest=True, jacobian="dense")
        self.assertEqual(honest.jacobian["structure"], "sparse")
        self.assertEqual(honest.jacobian["evaluations"], 4)
        self.assertEqual((honest.steps, honest.rejected),
                         (dense.steps, dense.rejected))
        for label in system._state_labels:
            self.assertAlmostEqual(honest.final(label), dense.final(label),
                                   delta=1e-10, msg=label)

    def test_a_setting_it_does_not_know_is_refused(self):
        system = g4system.System("chain")
        system.add(Chain("chain"))
        system.solver.update(integrator="ros2", jacobian="banana")
        with self.assertRaises(g4system.SystemError) as raised:
            system.run()
        self.assertIn("jacobian", str(raised.exception))


R_FUEL, R_CLAD, HALF_Z = 4.1e-3, 4.75e-3, 5e-3


def pellet_in_cladding(jacobian="auto"):
    """A pellet conducting into its cladding across a stated gap conductance.

    Stated rather than a gap width, because a width that follows the metal
    reads both bodies' mean temperatures, and a stack declines to describe
    that. A conductance leaves the contact reading only the two cells that
    touch, which is the structure worth checking.
    """
    config = g4gen.default_config()
    config["volumes"] = [
        {"name": "Fuel", "shape": "tube", "mother": "World", "unit": "cm",
         "params": {"rmax": R_FUEL * 100, "half_z": HALF_Z * 100},
         "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
         "material": "G4_WATER", "sensitive": True},
        {"name": "Clad", "shape": "tube", "mother": "World", "unit": "cm",
         "params": {"rmin": R_FUEL * 100, "rmax": R_CLAD * 100,
                    "half_z": HALF_Z * 100},
         "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
         "material": "G4_WATER", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions["Fuel"].mixture = g4molecule.Mixture(
        [(g4molecule.lookup("UO2"), 1)], density=10.4)
    spec.regions["Clad"].mixture = g4molecule.Mixture(
        [(g4molecule.lookup("Zr"), 1)], density=6.5)
    for name in ("Fuel", "Clad"):
        spec.regions[name].temperature = 560.0
    study = g4study.Study("a pellet in its cladding")
    study.goals = [g4study.Goal(quantity="temperature_max", where=["Fuel"])]
    study.domains = [
        g4study.Domain(capability="heat", method="stack_1d", where=["Fuel"],
                       params={"nodes": 12, "geometry": "cylindrical",
                               "gap_conductance": 5000.0}, why="test"),
        g4study.Domain(capability="heat", method="stack_1d", where=["Clad"],
                       params={"nodes": 6, "geometry": "cylindrical",
                               "right_temperature": 560.0}, why="test")]
    study.loads.append(g4study.Applied(load="heat_load", value=300.0,
                                       where=["Fuel"]))
    study.schedule.update(t_end=40.0, dt=10.0, integrator="ros2")
    plan = g4compile.compile_study(study, spec)
    if not plan.wired():
        raise AssertionError("; ".join(plan.problems + plan.unavailable))
    plan.model.solver["jacobian"] = jacobian
    return plan.model


class AContactIsPartOfTheStructure(unittest.TestCase):

    def touching(self, model):
        coupled = model.blocks["model"]
        offset = model._slices["model"][0]
        fuel, fuel_width = coupled.span("temperature", "Fuel")
        clad, _clad_width = coupled.span("temperature", "Clad")
        return offset + fuel + fuel_width - 1, offset + clad

    def test_the_touching_cells_are_declared_and_nothing_is_missing(self):
        model = pellet_in_cladding()
        order, loop, held, _ctx = prepared(model)
        structure = model._jacobian_structure
        self.assertIsNotNone(structure,
                             "two stacks and a stated conductance declare")
        rng = random.Random(3)
        y = np.array([600.0 + 300.0 * rng.random()
                      for _ in range(structure.n)])
        f0 = model._rhs(0.0, y, order, loop, held)
        delta = model._perturbations(y)
        sparse = structure.build(model, 0.0, y, order, loop, held, f0, delta)
        dense = model._dense_jacobian(0.0, y, order, loop, held, f0, delta)
        np.testing.assert_allclose(sparse.toarray(), dense, rtol=1e-12,
                                   atol=0.0)
        self.assertIsNone(structure.check(model, 0.0, y, order, loop, held,
                                          f0, delta, sparse))
        fuel_face, clad_face = self.touching(model)
        # Not a vacuous pass: heat really crosses between these two cells.
        self.assertNotEqual(dense[fuel_face, clad_face], 0.0)
        self.assertNotEqual(dense[clad_face, fuel_face], 0.0)

    def test_and_the_run_agrees_with_a_dense_one(self):
        auto_model, dense_model = pellet_in_cladding(), pellet_in_cladding("dense")
        auto, dense = auto_model.run(), dense_model.run()
        self.assertEqual(auto.jacobian["structure"], "sparse")
        self.assertNotIn("fell_back_at", auto.jacobian)
        self.assertEqual((auto.steps, auto.rejected),
                         (dense.steps, dense.rejected))
        for label, value in finals(dense, dense_model).items():
            self.assertAlmostEqual(auto.final(label), value,
                                   delta=1e-10 * abs(value), msg=label)


class AStudyCanAskForIt(unittest.TestCase):

    def test_a_dense_jacobian_in_the_schedule_reaches_the_solver(self):
        # The compiler copies schedule settings across by name. A setting left
        # off that list is dropped without a word, which is the one way a
        # study could ask for a dense Jacobian and quietly not get one.
        study = g4study.Study("asks for it")
        study.schedule.update(jacobian="dense")
        self.assertEqual(g4compile._solver_from(study)["jacobian"], "dense")


class AWorkerNeedsNoNumPy(unittest.TestCase):
    """
    Why the stdlib-only rule existed, now that it does not.

    Nobody wrote the reason down, and stage 1 found it by breaking it: a solver
    worker runs under the solver runtime's own Python and imports g4engine,
    which imports g4blocks and g4system. OpenFOAM's worker in Ubuntu has no
    NumPy, and the coupled OpenFOAM check failed on the first import. The
    worker never integrates, so the modules must import without NumPy or
    SciPy - and a run on such a Python must refuse, by name.
    """

    PROGRAM = r"""
import sys
class Refuse:
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in ("numpy", "scipy"):
            raise ImportError("no " + name + " on this runtime")
        return None
sys.meta_path.insert(0, Refuse())
sys.path.insert(0, ROOT)
import g4native                      # what a solver worker imports
import g4system
print("IMPORTED")
system = g4system.System("worker side")
try:
    system.run(t_end=1.0, dt=1.0)
except g4system.Unavailable as error:
    print("REFUSED", error)
"""

    def test_the_worker_imports_and_a_run_refuses(self):
        import subprocess
        program = self.PROGRAM.replace("ROOT", repr(ROOT))
        done = subprocess.run([sys.executable, "-c", program],
                              capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        self.assertIn("IMPORTED", done.stdout)
        self.assertIn("REFUSED", done.stdout)
        self.assertIn("NumPy and SciPy", done.stdout)


# ---------------------------------------------------------------------------
# What stage 1 was for
# ---------------------------------------------------------------------------

class TenThousandCells(unittest.TestCase):

    def test_run_at_all(self):
        system = g4system.System("fine")
        system.add(bar("wall", n_nodes=10000))
        system.add(g4blocks.Constant("heat", {"value": 4000.0}))
        system.connect("heat", "out", "wall", "q_in")
        system.solver.update(integrator="ros2", t_end=20.0, dt=10.0)
        started = time.perf_counter()
        result = system.run()
        took = time.perf_counter() - started
        self.assertEqual(result.jacobian["structure"], "sparse")
        self.assertLessEqual(result.jacobian["evaluations"], 5)
        temperatures = [result.final(f"wall:T{i + 1}") for i in range(10000)]
        self.assertTrue(all(math.isfinite(t) for t in temperatures))
        # Heated through its volume, cooled on its right face: warmer than it
        # started, hottest at the insulated face, coolest at the cooled one.
        self.assertGreater(min(temperatures), 300.0)
        self.assertEqual(max(temperatures), temperatures[0])
        self.assertEqual(min(temperatures), temperatures[-1])
        print(f"\n   10,000 cells, 20 s simulated: {took:.2f} s wall, "
              f"{result.steps} steps, {result.jacobian['evaluations']} "
              f"evaluations per Jacobian", flush=True)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    outcome = unittest.TextTestRunner(verbosity=2).run(suite)
    if outcome.wasSuccessful():
        print("\nSTRUCTURE HOLDS")
    sys.exit(0 if outcome.wasSuccessful() else 1)
