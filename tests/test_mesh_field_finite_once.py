"""
A mesh field's finiteness, tested once when it is made (stage 9, M5 P-10: GATE_M5_P10_FIX_RULING R-49 as amended by
GATE_M5_P10_FIX_BEHIND_RULING R-51; the cases of GATE_M5_P10_FIX_NOTEA_WORD).

    python tests/test_mesh_field_finite_once.py

MeshField.problems() walked every value with math.isfinite at every call, and the driver asks it of one field about
45,000 times a step (M5 P-10, DIAG_5). The field now holds the answer with the tuple it was made on, and tests again
only when its values are not that tuple. What it answers must not change:

1. **The reference is the old body.** `reference_problems` below is MeshField.problems as it was at 7454908, the
   isfinite walk inline, and `reference_values` is what the old __init__ made of the values. Every case is answered
   by both and compared: the values made (or the exception raised making them, by type and text) and problems().
2. **Floats, and what is not a float.** NaN, +inf and -inf at the first, a middle and the last value, all finite and
   the finite extremes, for 1, 3 and 6 components at cells and at points, total and local; and ints, bools, strings,
   numpy floats, generators, a tuple, a Decimal NaN, the largest floats, one value short with an inf. Each as made,
   after a pickle round trip, scaled, with other values, and with a transfer set.
3. **Numbers set behind the class are new numbers.** A field's values replaced past __init__ (object.__setattr__, as
   tests/test_mesh_fields.py and tests/test_reductions.py do) are tested again: finite to NaN, NaN to finite, finite
   to finite, the same tuple set back. problems() itself writes nothing.
"""

import decimal
import math
import os
import pickle
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import numpy as np  # noqa: E402

import g4meshfield  # noqa: E402
from g4meshfield import COMPONENTS, TENSOR_ORDER, Mesh, MeshField  # noqa: E402

SIZE = 0.01
KUHN = ((0, 1, 3, 7), (0, 1, 5, 7), (0, 2, 3, 7), (0, 2, 6, 7), (0, 4, 5, 7), (0, 4, 6, 7))


def cube(n):
    """A 1 cm cube cut into n x n x n small cubes of six tetrahedra each (as tests/test_mesh_fields.py's)."""
    step = SIZE / n
    index, points = {}, []
    for k in range(n + 1):
        for j in range(n + 1):
            for i in range(n + 1):
                index[(i, j, k)] = len(points)
                points.append((i * step - SIZE / 2, j * step - SIZE / 2, k * step - SIZE / 2))
    cells = []
    for k in range(n):
        for j in range(n):
            for i in range(n):
                corner = [index[(i + (c & 1), j + (c >> 1 & 1), k + (c >> 2 & 1))] for c in range(8)]
                cells.extend([corner[a] for a in tet] for tet in KUHN)
    return Mesh("Box", "body", points, "tetra", cells, name=f"{n}^3 cubes")


def reference_problems(self, label="a mesh field"):
    """MeshField.problems at 7454908 (g4meshfield.py l.706-732), word for word, the walk inline."""
    where = f"{label}: "
    if not isinstance(self.mesh, Mesh):
        return [f"{where}a mesh field needs a Mesh, not "
                f"{type(self.mesh).__name__}"]
    if self.kind not in self.KINDS:
        return [f"{where}a field must say whether it is 'total' or "
                f"'local', not {self.kind!r}"]
    if self.location not in self.LOCATIONS:
        return [f"{where}values live at the 'cell's or the 'point's, not "
                f"{self.location!r}"]
    if self.components not in COMPONENTS:
        return [f"{where}a value has 1 component (scalar), 3 (vector) or "
                f"6 (symmetric tensor, {' '.join(TENSOR_ORDER)}), not "
                f"{self.components!r}"]
    trouble = self.mesh.problems(f"{label}'s mesh")
    if trouble:
        return trouble
    expected = self.mesh.locations(self.location) * self.components
    if len(self.values) != expected:
        return [f"{where}{len(self.values)} values do not fit "
                f"{self.mesh.locations(self.location)} {self.location}s of "
                f"{self.components} component(s)"]
    if not all(math.isfinite(v) for v in self.values):
        return [f"{where}every value must be finite"]
    return []


def outcome(fn):
    """("made", result) or ("raised", type, text)."""
    try:
        return ("made", fn())
    except Exception as e:  # the answer, whatever it is
        return ("raised", type(e).__name__, str(e))


def reference_values(values):
    """What the old __init__ made of the values: tuple(float(v) for v in values)."""
    return outcome(lambda: tuple(float(v) for v in values))


def shown(r):
    return r if r[0] == "raised" else ("made", repr(r[1]))


class Compare:
    """Make a field by the code under test and by the reference; collect every disagreement."""

    def __init__(self):
        self.bad, self.compared = [], 0

    def field(self, name, make, values_for_reference):
        """make() builds the field under test; values_for_reference() gives the values the old __init__ was
        handed (a fresh generator each call)."""
        got = outcome(make)
        want = reference_values(values_for_reference())
        self.compared += 1
        g = ("raised",) + got[1:] if got[0] == "raised" else ("made", repr(got[1].values))
        if g != shown(want):
            self.bad.append(f"{name}: made {g} where the reference makes {shown(want)}")
            return None
        if got[0] == "raised":
            return None
        f = got[1]
        self.problems(name, f)
        held = f._finite
        if held[0] is not f.values or held[1] != all(math.isfinite(v) for v in f.values):
            self.bad.append(f"{name}: the slot {held!r} is not (the values, their test)")
        return f

    def problems(self, name, f):
        self.compared += 1
        a, b = outcome(lambda: f.problems("f")), outcome(lambda: reference_problems(f, "f"))
        if a != b:
            self.bad.append(f"{name}: problems() {a} where the reference says {b}")


def report(case, cmp):
    case.assertGreater(cmp.compared, 0)
    case.assertEqual(cmp.bad, [], f"{len(cmp.bad)} of {cmp.compared} disagree; the first: "
                                  + "; ".join(cmp.bad[:3]))


class TheSameAnswerOnFloats(unittest.TestCase):
    def test_floats_with_nan_and_inf_anywhere(self):
        mesh, cmp = cube(2), Compare()
        for comp in (1, 3, 6):
            for loc in ("cell", "point"):
                for kind in ("total", "local"):
                    n = mesh.locations(loc) * comp
                    base = [0.25 + 0.001 * i for i in range(n)]
                    tries = [("all finite", list(base)),
                             ("finite extremes", [-0.0, 5e-324, 1.7976931348623157e308, -1.7976931348623157e308]
                              + base[4:])]
                    for bad_name, bad in (("nan", math.nan), ("+inf", math.inf), ("-inf", -math.inf)):
                        for at_name, at in (("first", 0), ("middle", n // 2), ("last", n - 1)):
                            v = list(base)
                            v[at] = bad
                            tries.append((f"{bad_name} at the {at_name}", v))
                    tries += [("nan everywhere", [math.nan] * n), ("one short, with a nan", [math.nan] + base[1:-1])]
                    for name, values in tries:
                        label = f"{comp} comp, {loc}, {kind}: {name}"
                        f = cmp.field(label, lambda: MeshField(mesh, values, kind, loc, comp), lambda: values)
                        if f is None:
                            continue
                        cmp.field(label + ", pickled", lambda: pickle.loads(pickle.dumps(f)), lambda: f.values)
                        cmp.field(label + ", with_values", lambda: f.with_values(values), lambda: values)
                        cmp.field(label + ", scaled(1.0)", lambda: f.scaled(1.0), lambda: [v * 1.0 for v in f.values])
        report(self, cmp)
        self.assertEqual(cmp.compared, 156 * 8, cmp.compared)


class TheSameAnswerOnWhatIsNotAFloat(unittest.TestCase):
    def test_seventeen_inputs_that_are_not_lists_of_floats(self):
        mesh, cmp = cube(1), Compare()
        n = mesh.locations("point")
        floats = [0.5 + 0.01 * i for i in range(n)]

        def with_first(x):
            return lambda: [x] + floats[1:]

        cases = [("ints", lambda: list(range(1, n + 1))),
                 ("bools", lambda: [True, False] * (n // 2)),
                 ('the string "nan"', with_first("nan")), ('the string "inf"', with_first("inf")),
                 ('the string "-inf"', with_first("-inf")), ('the string "1e400"', with_first("1e400")),
                 ('the string "1.5"', with_first("1.5")),
                 ("numpy float64", lambda: np.array(floats, dtype=np.float64)),
                 ("numpy float32", lambda: np.array(floats, dtype=np.float32)),
                 ("numpy float64 with a nan", lambda: np.array([math.nan] + floats[1:], dtype=np.float64)),
                 ("numpy float32 with an inf", lambda: np.array([math.inf] + floats[1:], dtype=np.float32)),
                 ("a generator, finite", lambda: (v for v in floats)),
                 ("a generator with a nan", lambda: (v for v in [math.nan] + floats[1:])),
                 ("a tuple", lambda: tuple(floats)),
                 ("a Decimal NaN", lambda: floats[:3] + [decimal.Decimal("NaN")] + floats[4:]),
                 ("the largest floats", lambda: [1.7976931348623157e308] * n),
                 ("one short, with an inf", lambda: [math.inf] + floats[2:])]
        self.assertEqual(len(cases), 17)
        transfer = {"left": 1.0, "arrived": 1.0, "how": "test"}
        for name, values in cases:
            label = f"point scalar: {name}"
            f = cmp.field(label, lambda: MeshField(mesh, values(), "local", "point"), values)
            cmp.field(label + ", with a transfer",
                      lambda: MeshField(mesh, values(), "local", "point", transfer=transfer), values)
            if f is None:
                continue
            cmp.field(label + ", pickled", lambda: pickle.loads(pickle.dumps(f)), lambda: f.values)
            for k in (math.inf, 0.0):
                cmp.field(f"{label}, scaled({k})", lambda: f.scaled(k), lambda: [v * k for v in f.values])
            nan_values = [math.nan] + list(f.values[1:])
            cmp.field(label + ", with_values to a nan", lambda: f.with_values(nan_values), lambda: nan_values)
            ones = [1.0] * len(f.values)
            cmp.field(label + ", with_values to 1.0", lambda: f.with_values(ones), lambda: ones)
        report(self, cmp)


class NumbersSetBehindTheClassAreNew(unittest.TestCase):
    def setUp(self):
        self.mesh = Mesh("Box", "body", [(0, 0, 0), (0.001, 0, 0), (0.002, 0, 0)], "vertex",
                         measures=[1e-9, 1e-9, 1e-9])

    def behind(self, start, to):
        f = MeshField(self.mesh, start, "total", "cell")
        before = (f.problems("f"), reference_problems(f, "f"))
        self.assertEqual(before[0], before[1])
        object.__setattr__(f, "values", to)
        held = f._finite
        got, want = f.problems("f"), reference_problems(f, "f")
        self.assertIs(f._finite, held, "problems() wrote the slot")
        return got, want

    def test_finite_to_nan(self):
        got, want = self.behind([1.0, 2.0, 3.0], (math.nan, 2.0, 3.0))
        self.assertEqual(want, ["f: every value must be finite"])
        self.assertEqual(got, want)

    def test_nan_to_finite(self):
        got, want = self.behind([1.0, math.inf, 3.0], (1.0, 2.0, 3.0))
        self.assertEqual(want, [])
        self.assertEqual(got, want)

    def test_finite_to_finite(self):
        got, want = self.behind([1.0, 2.0, 3.0], (10.0, 20.0, 30.0))
        self.assertEqual(got, want)
        self.assertEqual(got, [])

    def test_the_same_tuple_set_back(self):
        f = MeshField(self.mesh, [1.0, -math.inf, 3.0], "total", "cell")
        made = f.values
        object.__setattr__(f, "values", (1.0, 2.0, 3.0))
        self.assertEqual(f.problems("f"), reference_problems(f, "f"))
        object.__setattr__(f, "values", made)
        self.assertIs(f.values, f._finite[0])
        self.assertEqual(f.problems("f"), reference_problems(f, "f"))
        self.assertEqual(f.problems("f"), ["f: every value must be finite"])
        object.__setattr__(f, "values", f.values)
        self.assertEqual(f.problems("f"), reference_problems(f, "f"))

    def test_problems_writes_nothing(self):
        f = MeshField(self.mesh, [1.0, 2.0, 3.0], "total", "cell")
        held = f._finite
        for values in ((math.nan, 2.0, 3.0), (1.0, 2.0, 3.0), f.values):
            object.__setattr__(f, "values", values)
            f.problems("f")
            self.assertIs(f._finite, held)


if __name__ == "__main__":
    print(f"g4meshfield {os.path.abspath(g4meshfield.__file__)}")
    result = unittest.main(exit=False, verbosity=1).result
    if result.wasSuccessful():
        print("\nA FIELD'S FINITENESS IS TESTED ONCE AND STILL TOLD")
    sys.exit(0 if result.wasSuccessful() else 1)
