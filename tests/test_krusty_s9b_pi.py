"""Stage 9b P-I (GATE_S9B_PI_PLAN_RULING R-371 to R-375; plan s9b_think/pi/S9B_PI_PLAN.md a0d75aa1): the decay heat. From
the connection's own switch the fuel is heated by f_dep x P + D in place of P, P the kinetics' power handed at each step's
start, D the decay power by superposition over a history the step carries (P-F's rules, s9b_surrogate_6b.py); before
the switch nothing changes. Two forms get entries, R4lo and WW (R-372), and the control "none". No transport runs here,
no run record is read.

  T1 THE ENTRIES: each S9B_PI_RUNS entry is SC2_NODEBB's (or SC2_NODEBB_SMOKE's) with decay_heat ONLY; the constants by
     repr; every old entry unchanged (bbd567e); the three merges hold every name.
  T2 COMPOSED: the connection SC2_NODEBB's plus decay_heat only, its from_t the entry's switch; the adapter admits it.
  T3 THE REFUSALS, each by name: R4hi, an unknown form, a key too many or too few, f_dep outside (0, 1], T_op not above
     0, from_t not the after's t, no after, a steady or a CalculiX call, a live shape, points not rising, WW's exponent
     not below 0; a call straddling from_t; a call past from_t with no history.
  T4 D BY HAND: decay_power on hand-made histories against values made here from the formulas (R4lo's 60-s, log10 and
     86400-s edges; WW's 1-s floor; none).
  T5 THE WORKER'S CALLS (the slab, insulated, one temperature): before from_t the answers EQUAL by repr to the same
     calls without the key, nothing carried or provided; the first call's history; the heat f_dep x P + D_call; the
     control EQUAL by repr at EVERY call.
  T6 A RESTART: the history through JSON between calls gives D EQUAL to the calls without it, and EQUAL to one sum over
     the whole history.
  T7 C-1 (R-371 (a)): D_call the mean of D(t0) and D(t1); the slab stores the deposited heat.
  T8 THE PROVENANCE'S IDENTITY: deposited = f_dep x P + D_call at each call.

    C:/dev/Geant4app/.venv-engines/Scripts/python.exe -B tests/test_krusty_s9b_pi.py   (from the worktree)
"""
import ast
import copy
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

import g4engine  # noqa: E402
import g4native  # noqa: E402
import test_krusty_s9b_g4 as g4t  # noqa: E402
from test_meshfem_transient import SLAB, SLAB_VOLUME, transient_options  # noqa: E402

b25 = g4t.b25
nb = g4t.nb
BASE_REV = "bbd567e"
NEW = ("SC2_NODEBB_DH_R4LO", "SC2_NODEBB_DH_WW", "SC2_NODEBB_DH_R4LO_SMOKE", "SC2_NODEBB_DH_WW_SMOKE",
       "SC2_NODEBB_DH0_SMOKE")
MERGED = g4t.MERGED + ("S9B_PI_RUNS",)
T_OP = 97092.0
R4LO = {"form": "R4lo", "f_dep": 0.94, "T_op": T_OP, "points": [[60.0, 0.03], [300.0, 0.04], [1800.0, 0.05],
                                                                 [86400.0, 0.06]]}
WW = {"form": "WW", "f_dep": 1.0 - 0.05594317950819124, "T_op": T_OP, "A": 0.0622, "exponent": -0.2, "floor_s": 1.0}
NONE = {"form": "none", "f_dep": 1.0, "T_op": T_OP}
WANTS = ("temperature", "energy_stored", "energy_lost")
SWITCH, DT, WATTS = 10.0, 5.0, (100.0, 120.0, 90.0, 95.0, 110.0, 80.0)
EXACT = 1e-12
STORED = 1e-8          # the slab's energy_stored against the heat put in: the solver's own 2.9e-9 at 100 W (a CHOICE,
                       # said before the check; seen on the parent's plain call, 99.99999971230031 W stored of 100 W)


def key(form, from_t=SWITCH):
    return dict(copy.deepcopy(form), from_t=from_t)


def options(decay=None, **extra):
    extra.setdefault("after", {"t": SWITCH})
    if decay is not None:
        extra["decay_heat"] = decay
    return transient_options(conductivity=1.0e7, **extra)


def request(t0, t1, state=None, watts=0.0):
    req = g4engine.Request([(q, "Slab") for q in WANTS],
                           [g4engine.RegionSnapshot("Slab", SLAB_VOLUME, 17340.0 * SLAB_VOLUME, 17.34, 400.0)],
                           geometry={"volumes": [dict(SLAB)]}).to_dict()
    req.update({"t0": t0, "t1": t1, "state": state, "inputs": {"heat_source": {"Slab": watts}}})
    return req


def solve(t0, t1, state=None, opts=None, watts=0.0):
    with tempfile.TemporaryDirectory() as folder:
        return g4native.solve_meshfem(request(t0, t1, state, watts), options() if opts is None else opts, Path(folder))


def run(opts, calls=len(WATTS), through_json=False):
    """calls of DT from 0 s, each at its WATTS; the answers."""
    out, state = [], None
    for i in range(calls):
        if through_json and state is not None:
            state = json.loads(json.dumps(state))
        answer = solve(i * DT, (i + 1) * DT, state, opts, WATTS[i])
        out.append(answer)
        state = answer["state"]
    return out


def dh(answer):
    text = answer["provenance"].get("decay_heat")
    return None if text is None else json.loads(text)["Slab"]


def b_lo(tau):
    """R4lo by hand (R-333 (d)): 0 before; 3 % at 60 s from 0 linearly; log10-linear to 4 % at 300, 5 % at 1800, 6 % at
    86400; 6 % after."""
    pts = ((60.0, 0.03), (300.0, 0.04), (1800.0, 0.05), (86400.0, 0.06))
    if tau < 0.0:
        return 0.0
    if tau < 60.0:
        return 0.03 * tau / 60.0
    if tau >= 86400.0:
        return 0.06
    for (a, fa), (b, fb) in zip(pts, pts[1:]):
        if a <= tau <= b:
            return fa + (fb - fa) * (math.log10(tau) - math.log10(a)) / (math.log10(b) - math.log10(a))


def f_ww(tau):
    return 0.0622 * max(tau, 1.0) ** -0.2


def rel(a, b):
    return abs(a - b) / max(abs(a), abs(b), 1e-300)


class T1_TheEntries(unittest.TestCase):

    def test_t1_each_entry_is_its_base_with_decay_heat_only(self):
        d = nb.driver()
        self.assertEqual(sorted(d.S9B_PI_RUNS), sorted(NEW))
        self.assertEqual(d.S9B_PI_T_OP, T_OP)
        self.assertEqual(d.S9B_PI_R4LO, R4LO)
        self.assertEqual(d.S9B_PI_WW, WW)
        self.assertEqual(repr(d.S9B_PI_WW["f_dep"]), repr(1.0 - 0.05594317950819124))
        self.assertEqual(d.S9B_PI_NONE, NONE)
        base, smoke = d.S9B_NODEBB_RUNS["SC2_NODEBB"], d.S9B_NODEBB_RUNS["SC2_NODEBB_SMOKE"]
        for name, form, b in (("SC2_NODEBB_DH_R4LO", R4LO, base), ("SC2_NODEBB_DH_WW", WW, base),
                              ("SC2_NODEBB_DH_R4LO_SMOKE", R4LO, smoke), ("SC2_NODEBB_DH_WW_SMOKE", WW, smoke),
                              ("SC2_NODEBB_DH0_SMOKE", NONE, smoke)):
            self.assertEqual(g4t.added(d.S9B_PI_RUNS[name], b), ({"decay_heat": form}, []), name)
        self.assertNotIn("decay_heat", base)
        self.assertEqual((base["switch"], smoke["switch"]), (7200.0, 30.0))

    def test_t1_every_old_entry_unchanged(self):
        old = {}
        for name in g4t.MERGED:
            old.update(getattr(nb.driver_at(BASE_REV), name, {}))
        new = {}
        d = nb.driver()
        for name in MERGED:
            new.update(getattr(d, name, {}))
        self.assertEqual(sorted(set(new) - set(old)), sorted(NEW))
        self.assertEqual(set(old) - set(new), set())
        for k in old:
            self.assertEqual(new[k], old[k], k)

    def test_t1_each_merge_holds_every_name(self):
        d = nb.driver()
        found = nb.merges_in_source()
        self.assertEqual(sorted(found), sorted(nb.MERGE_FUNCTIONS))
        for fn, node in found.items():
            runs = eval(compile(ast.Expression(node), str(nb.DRIVER_SOURCE), "eval"), dict(d.__dict__))
            for name in NEW:
                self.assertIn(name, runs, fn)
                self.assertEqual(runs[name], d.S9B_PI_RUNS[name], (fn, name))


class T2_Composed(unittest.TestCase):

    def test_t2_the_connection_is_sc2_nodebbs_plus_decay_heat(self):
        got = b25.composed(("SC2_NODEBB_DH_R4LO", "SC2_NODEBB_DH_WW", "SC2_NODEBB", "SC2_NODEBB_DH0_SMOKE",
                            "SC2_NODEBB_SMOKE"))
        for name, base, form, at in (("SC2_NODEBB_DH_R4LO", "SC2_NODEBB", R4LO, 7200.0),
                                     ("SC2_NODEBB_DH_WW", "SC2_NODEBB", WW, 7200.0),
                                     ("SC2_NODEBB_DH0_SMOKE", "SC2_NODEBB_SMOKE", NONE, 30.0)):
            c_new, c_old = got[name]["connection"], got[base]["connection"]
            differ = sorted(k for k in set(c_new) | set(c_old) if c_new.get(k) != c_old.get(k))
            self.assertEqual(differ, ["decay_heat"], name)
            self.assertEqual(c_new["decay_heat"], dict(form, from_t=at), name)
            self.assertEqual(c_new["after"]["t"], at, name)
            for k in ("block", "produces", "dt", "t_end"):
                self.assertEqual(got[name][k], got[base][k], (name, k))
            ok, why = g4engine.make_adapter("meshfem", "probe", c_new).check(c_new, None)
            self.assertTrue(ok, why)
        print("T2: each connection differs from its base in decay_heat only, from_t at the entry's switch")


class T3_Refusals(unittest.TestCase):

    def refused(self, decay, words, **extra):
        with self.assertRaises(ValueError) as raised:
            g4native.stated_decay_heat(options(decay, **extra))
        self.assertIn(words, str(raised.exception))
        ok, why = g4engine.make_adapter("meshfem", "probe", options(decay, **extra)).check(options(decay, **extra),
                                                                                             None)
        self.assertFalse(ok)
        return str(raised.exception)

    def test_t3_admitted(self):
        for form in (R4LO, WW, NONE):
            self.assertEqual(g4native.stated_decay_heat(options(key(form)))["form"], form["form"])
        self.assertIsNone(g4native.stated_decay_heat(options()))

    def test_t3_each_refusal(self):
        self.refused(dict(key(R4LO), form="R4hi"), "R4hi is not carried")
        self.refused(dict(key(R4LO), form="R4"), "form is one of")
        self.refused(dict(key(R4LO), extra=1.0), "and nothing else")
        self.refused({k: v for k, v in key(R4LO).items() if k != "points"}, "and nothing else")
        self.refused(dict(key(WW), points=R4LO["points"]), "and nothing else")
        self.refused(dict(key(NONE), f_dep=0.0), "f_dep")
        self.refused(dict(key(NONE), f_dep=1.5), "f_dep")
        self.refused(dict(key(NONE), T_op=0.0), "T_op")
        self.refused(key(NONE, from_t=SWITCH + DT), "change point")
        self.refused(key(NONE), "change point", after=None)
        self.refused(key(NONE), "transient g4fem", transient=False)
        self.refused(key(NONE), "transient g4fem", backend="calculix")
        self.refused(key(NONE), "live shape", heat_shape="live")
        self.refused(dict(key(R4LO), points=[[300.0, 0.04], [60.0, 0.03]]), "rise in tau")
        self.refused(dict(key(WW), exponent=0.2), "exponent")

    def test_t3_a_straddling_call_and_a_missing_history(self):
        with self.assertRaises(ValueError) as raised:
            solve(SWITCH - 2.5, SWITCH + 2.5, None, options(key(NONE)), 100.0)
        self.assertIn("decay_heat's from_t", str(raised.exception))
        with self.assertRaises(ValueError) as raised:
            solve(SWITCH + DT, SWITCH + 2 * DT, None, options(key(NONE)), 100.0)
        self.assertIn("no history was carried", str(raised.exception))


class T4_DByHand(unittest.TestCase):

    def test_t4_r4lo(self):
        d = g4native.stated_decay_heat(options(key(R4LO)))
        ivs = [[-T_OP, 0.0, 10.0], [0.0, 5.0, 12.0], [5.0, 10.0, 7.0]]
        for t in (0.0, 5.0, 10.0, 30.0, 60.0, 61.0, 300.0, 1000.0, 86400.0, 2e5):
            want = math.fsum(p * (b_lo(t - s) - b_lo(t - e)) for s, e, p in ivs if s <= t)
            self.assertLess(rel(g4native.decay_power(d, ivs, t), want), EXACT, t)
        self.assertEqual(g4native.decay_power(d, [[-T_OP, 0.0, 10.0]], 0.0), 10.0 * 0.06)
        self.assertEqual(g4native._r4lo_built(30.0, d["points"]), 0.03 * 30.0 / 60.0)
        self.assertEqual(g4native._r4lo_built(86400.0, d["points"]), 0.06)
        self.assertEqual(g4native._r4lo_built(-1.0, d["points"]), 0.0)

    def test_t4_ww_and_none(self):
        d = g4native.stated_decay_heat(options(key(WW)))
        ivs = [[-T_OP, 0.0, 10.0], [0.0, 5.0, 12.0], [5.0, 10.0, 7.0]]
        for t in (0.0, 0.5, 5.0, 10.0, 10.5, 100.0, 1e5):
            want = math.fsum(p * (f_ww(t - e) - f_ww(t - s)) for s, e, p in ivs if e <= t)
            self.assertLess(rel(g4native.decay_power(d, ivs, t), want) if want else abs(g4native.decay_power(d, ivs, t)),
                            EXACT, t)
        self.assertEqual(g4native.decay_power(d, [[-T_OP, 0.0, 10.0]], 0.0), 10.0 * (f_ww(0.0) - f_ww(T_OP)))
        self.assertEqual(f_ww(0.0) - f_ww(T_OP), 0.05594317950819124)
        n = g4native.stated_decay_heat(options(key(NONE)))
        self.assertEqual(g4native.decay_power(n, ivs, 10.0), 0.0)


class T5_TheWorkersCalls(unittest.TestCase):

    def test_t5_before_from_t_nothing_changes(self):
        plain = run(options(), calls=2)
        for form in (R4LO, WW):
            got = run(options(key(form)), calls=2)
            for a, b in zip(got, plain):
                self.assertEqual(repr(a["values"]), repr(b["values"]), form["form"])
                self.assertEqual(a["state"], b["state"], form["form"])
                self.assertNotIn("decay_heat", a["state"])
                self.assertIsNone(dh(a))
                self.assertEqual(a["log"], b["log"])

    def test_t5_the_first_call_and_the_heat(self):
        for form in (R4LO, WW):
            got = run(options(key(form)), calls=3)
            third = got[2]
            p = WATTS[2]
            self.assertEqual(third["state"]["decay_heat"]["intervals"],
                             [[SWITCH - T_OP, SWITCH, p], [SWITCH, SWITCH + DT, p]])
            r = dh(third)
            d = g4native.stated_decay_heat(options(key(form)))
            ivs = third["state"]["decay_heat"]["intervals"]
            d0, d1 = g4native.decay_power(d, ivs, SWITCH), g4native.decay_power(d, ivs, SWITCH + DT)
            self.assertEqual((r["D_t0_W"], r["D_t1_W"], r["P_W"]), (d0, d1, p))
            self.assertLess(rel(d0, (1.0 - form["f_dep"]) * p), 1e-9)          # continuous at the switch: f_eq P
            self.assertEqual(r["deposited_W"], form["f_dep"] * p + (d0 + d1) / 2.0)
            self.assertTrue(any("decay heat from t = 10 s" in line for line in third["log"]))
            print(f"T5 {form['form']}: the first call P {p!r} W, D(t0) {d0!r}, D(t1) {d1!r}, heat {r['deposited_W']!r} W")

    def test_t5_the_control_is_plain_at_every_call(self):
        plain = run(options())
        got = run(options(key(NONE)))
        for i, (a, b) in enumerate(zip(got, plain)):
            self.assertEqual(repr(a["values"]), repr(b["values"]), i)
            self.assertEqual({k: v for k, v in a["state"].items() if k != "decay_heat"}, b["state"], i)
            if i * DT >= SWITCH:
                self.assertEqual(dh(a)["deposited_W"], WATTS[i])
                self.assertEqual(len(a["state"]["decay_heat"]["intervals"]), i)


class T6_ARestart(unittest.TestCase):

    def test_t6_the_history_through_json(self):
        for form in (R4LO, WW):
            whole = run(options(key(form)))
            split = run(options(key(form)), through_json=True)
            for a, b in zip(whole, split):
                self.assertEqual(dh(a), dh(b))
                self.assertEqual(repr(a["values"]), repr(b["values"]))
            ivs = whole[-1]["state"]["decay_heat"]["intervals"]
            self.assertEqual(len(ivs), len(WATTS) - 2 + 1)
            d = g4native.stated_decay_heat(options(key(form)))
            t1 = len(WATTS) * DT
            self.assertEqual(dh(whole[-1])["D_t1_W"], g4native.decay_power(d, ivs, t1))


class T7_C1(unittest.TestCase):

    def test_t7_the_mean_and_the_slab_stores_it(self):
        for form in (R4LO, WW):
            for a in run(options(key(form)))[2:]:
                r = dh(a)
                self.assertEqual(r["D_W"], (r["D_t0_W"] + r["D_t1_W"]) / 2.0)
                stored = a["values"]["energy_stored"]["Slab"]
                self.assertLess(rel(stored, r["deposited_W"]), STORED, form["form"])


class T8_TheIdentity(unittest.TestCase):

    def test_t8_deposited_is_f_dep_p_plus_d(self):
        for form in (R4LO, WW, NONE):
            for a in run(options(key(form)))[2:]:
                r = dh(a)
                self.assertEqual(r["deposited_W"], r["f_dep"] * r["P_W"] + r["D_W"])
                self.assertEqual((r["form"], r["f_dep"]), (form["form"], form["f_dep"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
