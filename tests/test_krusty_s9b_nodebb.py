"""Stage 9b (GATE_S9B_BPP_ENGINE_WORD R-146 to R-148): SC2_NODEBB, FORM B'' - SC2_NODEB with Ref. 4's ~9.0 kJ/C split:
C_A at the fuel's temperature (coupled_capacity, SC2's table fuel kept) and node B's C_B = 9000 - C_A. No transport runs
here and no run record is read but the surrogate's out line the entry's literals come from.

  A. THE WORKER with coupled_capacity AND node_b in one call, on the insulated slab (k 1e7 W/m/K, one temperature to
     ~1e-7): the closed form (C + C_m)(T1 - T0)/dt = - G (T1 - T_B0); the coupled capacity's rate C_m (T1 - T0)/dt; node
     B's intake G (T1 - T_B0) = the fuel's energy_lost; the body's ledger energy_stored + energy_stored_coupled +
     energy_lost = 0 (no source); node B's step from its stated C_B.
  B. THE DRIVER: SC2_NODEBB and SC2_NODEBB_SMOKE are SC2's and SC2_SMOKE's entries with node_b {dT 190.0, loss_at_node_b
     True, J_per_K C_B} and coupled_capacity {C_A, "capacity"}, nothing else; C_A and C_B by repr from
     s9b/plan5/s9b_surrogate_3_out.txt l.91, C_A re-made from its lines (2.369584536134992 kg x 595.0 J/kg-C), C_A + C_B =
     9000; every old entry unchanged (d125301); the three merges hold both names. COMPOSED: SC2_NODEBB's connection is
     SC2_NODEB's but node_b's J_per_K and coupled_capacity; no fuel_capacity_J_per_K, the specific_heat table kept; node
     B's G and T_B(0) unchanged; the meshfem use asks energy_stored_coupled and node B's three; the adapter admits it.
     sc2_node_b's J_per_K refused when not a capacity above zero.
  C. THE A2 NOTE (R-149): SC2_NODEBB's printed a2 note names coupled_capacity and does NOT carry the clause
     "fuel_capacity_J_per_K ... in place of specific_heat (removed ...)"; every entry that states fuel_capacity_J_per_K
     or coupled_capacity but the two new ones prints the a2 note EQUAL to d125301's, the clause in it.

    .venv-engines/Scripts/python.exe -B tests/test_krusty_s9b_nodebb.py   (from the worktree)
"""
import contextlib
import copy
import io
import json
import os
import re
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
import test_krusty_s9b_nodeb as nb  # noqa: E402
from test_meshfem_transient import K, SLAB, SLAB_VOLUME, transient_options  # noqa: E402

SURROGATE_OUT = Path("C:/dev/stage9_measurements/s9b/plan5/s9b_surrogate_3_out.txt")
H4_SHAPE = Path("C:/dev/stage9_measurements/m3/fix/shape/h0.004/heat_shape.json")  # the driver's FIX_SHAPE_H4 path
BASE_REV = "d125301"
NEW = ("SC2_NODEBB", "SC2_NODEBB_SMOKE")
MERGED = nb.MERGED + ("S9B_NODEBB_RUNS",)
NODE_Q = nb.NODE_Q
WANTS = nb.WANTS + ("energy_stored_coupled",)
C_SLAB, T0, DT = nb.C_SLAB, nb.T0, nb.DT
C_M = 30.0                                       # J/K coupled at the slab's mean (a test's number)
NODE = nb.NODE
CLOSED, EXACT = nb.CLOSED, nb.EXACT


def options(**extra):
    return transient_options(**dict({"conductivity": 1.0e7, "node_b": copy.deepcopy(NODE),
                                     "coupled_capacity": {"J_per_K": C_M, "weight": "capacity"}}, **extra))


def solve(t0, t1, state=None, opts=None, wants=WANTS):
    req = g4engine.Request([(q, "Slab") for q in wants],
                           [g4engine.RegionSnapshot("Slab", SLAB_VOLUME, 17340.0 * SLAB_VOLUME, 17.34, T0)],
                           geometry={"volumes": [dict(SLAB)]}).to_dict()
    req.update({"t0": t0, "t1": t1, "state": state, "inputs": {"heat_source": {"Slab": 0.0}}})
    with tempfile.TemporaryDirectory() as folder:
        return g4native.solve_meshfem(req, options() if opts is None else opts, Path(folder))


def rel(a, b):
    return nb.rel(a, b)


class A_CoupledAndNodeBInOneCall(unittest.TestCase):

    def test_a_the_closed_form(self):
        answer = solve(0.0, DT)
        g, t_b0 = NODE["G_W_per_K"], NODE["T_start_K"]
        t1 = ((C_SLAB + C_M) * T0 / DT + g * t_b0) / ((C_SLAB + C_M) / DT + g)
        nodes = answer["state"]["regions"]["Slab"]
        self.assertLess(max(rel(v, t1) for v in nodes), CLOSED)
        values = answer["values"]
        into = values["energy_into_node_b"]["Slab"]
        self.assertLess(rel(into, g * (t1 - t_b0)), CLOSED)
        self.assertLess(rel(values["energy_stored_coupled"]["Slab"], C_M * (t1 - T0) / DT), CLOSED)
        self.assertLess(rel(values["energy_lost"]["Slab"], into), 1e-9)
        ledger = values["energy_stored"]["Slab"] + values["energy_stored_coupled"]["Slab"] + values["energy_lost"]["Slab"]
        self.assertLess(abs(ledger) / into, CLOSED)        # k 1e7: the stiff solve; 1e-9 is held at k 11.3 below
        r = json.loads(answer["provenance"]["node_b"])["Slab"]
        lost = nb.film_law(NODE["loss"], t_b0)
        self.assertLess(rel(r["T_after_K"], t_b0 + DT * (r["into_W"] - NODE["draw_W"] - lost) / NODE["J_per_K"]), EXACT)
        stated = json.loads(answer["provenance"]["capacity_stated"])["Slab"]
        self.assertEqual(stated["coupled_J_per_K"], C_M)
        print(f"A: T1 {t1!r} K; into {into!r} W; coupled {values['energy_stored_coupled']['Slab']!r} W; ledger {ledger!r} W")

    def test_a_the_ledger_at_k_11_3(self):
        # the body's ledger with both keys at test_meshfem_transient's own conductivity, held to 1e-9 of the intake
        answer = solve(0.0, DT, opts=options(conductivity=K))
        values = answer["values"]
        into = values["energy_into_node_b"]["Slab"]
        ledger = values["energy_stored"]["Slab"] + values["energy_stored_coupled"]["Slab"] + values["energy_lost"]["Slab"]
        self.assertGreater(into, 0.0)
        self.assertLess(abs(ledger) / into, 1e-9)
        self.assertLess(rel(values["energy_lost"]["Slab"], into), 1e-9)
        print(f"A: k 11.3 ledger {ledger!r} W of intake {into!r} W")

    def test_a_two_calls(self):
        first = solve(0.0, DT)
        second = solve(DT, 2 * DT, first["state"])
        r1 = json.loads(first["provenance"]["node_b"])["Slab"]
        r2 = json.loads(second["provenance"]["node_b"])["Slab"]
        self.assertEqual(r2["T_before_K"], r1["T_after_K"])


# ---------------------------------------------------------------------------------------------------------- driver

def surrogate_line():
    line = SURROGATE_OUT.read_bytes().decode("utf-8").replace("\r", "").splitlines()[90]
    m = re.fullmatch(r"   L_r 0 cm: M (\S+) kg; C_A (\S+) J/K at T_f; C_B (\S+) J/K; G (\S+) W/K; T_B\(0\) (\S+) K; .*", line)
    assert m, line
    return {k: float(v) for k, v in zip(("M", "C_A", "C_B", "G", "T_B0"), m.groups())}


class B1_TheEntries(unittest.TestCase):

    @unittest.skipUnless(SURROGATE_OUT.is_file(), f"the record {SURROGATE_OUT} is not on this machine")
    def test_b1_the_literals_from_their_lines(self):
        s = surrogate_line()
        d = nb.driver()
        ca = d.S9B_NODEBB_CA["J_per_K"]
        cb = d.S9B_NODEBB_RUNS["SC2_NODEBB"]["node_b"]["J_per_K"]
        self.assertEqual(ca, s["C_A"])
        self.assertEqual(cb, s["C_B"])
        self.assertEqual(ca, 2.369584536134992 * 595.0)
        self.assertEqual(s["M"], 2.369584536134992)
        self.assertLess(abs(ca + cb - 9000.0) / 9000.0, 1e-15)

    @unittest.skipUnless(SURROGATE_OUT.is_file(), f"the record {SURROGATE_OUT} is not on this machine")
    def test_b1_each_is_its_base_with_the_two_keys(self):
        d = nb.driver()
        self.assertEqual(sorted(d.S9B_NODEBB_RUNS), sorted(NEW))
        cb = surrogate_line()["C_B"]
        for new, old in (("SC2_NODEBB", d.SC2), ("SC2_NODEBB_SMOKE", d.RECORD_RUNS["SC2_SMOKE"])):
            self.assertEqual(d.S9B_NODEBB_RUNS[new], dict(old, node_b={"dT": 190.0, "loss_at_node_b": True,
                                                                       "J_per_K": cb},
                                                          coupled_capacity={"J_per_K": surrogate_line()["C_A"],
                                                                            "weight": "capacity"}), new)
            self.assertNotIn("fuel_capacity_J_per_K", d.S9B_NODEBB_RUNS[new])

    def test_b1_every_old_entry_unchanged(self):
        old = {}
        for name in nb.MERGED:
            old.update(getattr(nb.driver_at(BASE_REV), name, {}))
        new = {}
        d = nb.driver()
        for name in MERGED:
            new.update(getattr(d, name, {}))
        self.assertEqual(sorted(set(new) - set(old)), sorted(NEW))
        self.assertEqual(set(old) - set(new), set())
        for k in old:
            self.assertEqual(new[k], old[k], k)

    def test_b1_each_merge_holds_both_names(self):
        import ast
        d = nb.driver()
        found = nb.merges_in_source()
        self.assertEqual(sorted(found), sorted(nb.MERGE_FUNCTIONS))
        for fn, node in found.items():
            runs = eval(compile(ast.Expression(node), str(nb.DRIVER_SOURCE), "eval"), dict(d.__dict__))
            for name in NEW:
                self.assertIn(name, runs, fn)
                self.assertEqual(runs[name], d.S9B_NODEBB_RUNS[name], (fn, name))


@unittest.skipUnless(SURROGATE_OUT.is_file(), f"the record {SURROGATE_OUT} is not on this machine")
class B2_Composed(unittest.TestCase):

    def check(self, new, old):
        got = nb.composed((new, old))
        c_new, c_old = got[new]["connection"], got[old]["connection"]
        self.assertEqual(got[new]["block"], got[old]["block"])
        self.assertEqual({k: v for k, v in c_new.items() if k not in ("node_b", "coupled_capacity")},
                         {k: v for k, v in c_old.items() if k != "node_b"})
        self.assertNotIn("coupled_capacity", c_old)
        self.assertNotIn("fuel_capacity_J_per_K", c_new)
        self.assertIn("specific_heat", c_new)
        self.assertEqual(c_new["specific_heat"], c_old["specific_heat"])
        s = surrogate_line()
        self.assertEqual(c_new["coupled_capacity"], {"J_per_K": s["C_A"], "weight": "capacity"})
        self.assertEqual({k: v for k, v in c_new["node_b"].items() if k != "J_per_K"},
                         {k: v for k, v in c_old["node_b"].items() if k != "J_per_K"})
        self.assertEqual(c_old["node_b"]["J_per_K"], 9000.0)
        self.assertEqual(c_new["node_b"]["J_per_K"], s["C_B"])
        self.assertEqual(c_new["node_b"]["G_W_per_K"], s["G"])
        self.assertEqual(c_new["node_b"]["T_start_K"], s["T_B0"])
        for q in NODE_Q + ("energy_stored_coupled",):
            self.assertIn(q, got[new]["produces"])
        self.assertNotIn("energy_stored_coupled", got[old]["produces"])
        ok, why = g4engine.make_adapter("meshfem", "probe", c_new).check(c_new, None)
        self.assertTrue(ok, why)
        print(f"B2 {new}: coupled {c_new['coupled_capacity']}; node_b J_per_K {c_new['node_b']['J_per_K']!r}")

    def test_b2_the_run(self):
        self.check("SC2_NODEBB", "SC2_NODEB")

    def test_b2_the_smoke(self):
        self.check("SC2_NODEBB_SMOKE", "SC2_NODEB_SMOKE")

    def test_b2_sc2_node_b_with_and_without_j_per_k(self):
        d = nb.driver()
        at, around = d.SC2_T0, d.SC2_T0 - d.SC2_T0 / 4
        plain = d.sc2_node_b(d.sc2_sink(at, around, d.SC2_SWITCH), at, around, {"dT": 190.0, "loss_at_node_b": True})
        split = d.sc2_node_b(d.sc2_sink(at, around, d.SC2_SWITCH), at, around,
                             {"dT": 190.0, "loss_at_node_b": True, "J_per_K": 7590.097200999679})
        self.assertEqual({k: v for k, v in split.items() if k != "J_per_K"},
                         {k: v for k, v in plain.items() if k != "J_per_K"})
        self.assertEqual((plain["J_per_K"], split["J_per_K"]), (9000.0, 7590.097200999679))
        for bad in (0.0, -1.0, True, "7590", float("nan")):
            with self.assertRaises(SystemExit):
                d.sc2_node_b(d.sc2_sink(at, around, d.SC2_SWITCH), at, around,
                             {"dT": 190.0, "loss_at_node_b": True, "J_per_K": bad})


A2_NOTE = "   a2 (plan v2 R-1, R-2 F-i; GATE_M3_A2_CODE_WORD): "
CLAUSE = "in place of specific_heat (removed"


def a2_notes(module, runs):
    """{run: the printed lines that start the a2 note} from module.compose(run), each in its own folder."""
    got = {}
    with tempfile.TemporaryDirectory() as folder:
        for run in runs:
            printed = io.StringIO()
            with contextlib.redirect_stdout(printed):
                made = module.compose(run, Path(folder) / run, kinetics=str(ROOT / nb.KINETICS))
            assert made is not None, printed.getvalue()[-2000:]
            got[run] = [x for x in printed.getvalue().splitlines() if x.startswith(A2_NOTE)]
    return got


@unittest.skipUnless(SURROGATE_OUT.is_file() and H4_SHAPE.is_file(), f"the records {SURROGATE_OUT} and {H4_SHAPE} are not both on this machine")
class C_TheA2Note(unittest.TestCase):

    def test_c_the_new_entries_without_the_clause(self):
        ca = surrogate_line()["C_A"]
        for run, lines in a2_notes(nb.driver(), NEW).items():
            self.assertEqual(lines, [A2_NOTE + f"coupled_capacity {{'J_per_K': {ca!r}, 'weight': 'capacity'}}; "
                                     "the meshfem use asks energy_stored_coupled beside energy_stored"], run)
            self.assertNotIn(CLAUSE, lines[0])
            self.assertNotIn("fuel_capacity_J_per_K", lines[0])
            print(f"C {run}: {lines[0].strip()}")

    def test_c_every_old_a2_note_unchanged(self):
        new = {}
        for name in MERGED:
            new.update(getattr(nb.driver(), name, {}))
        old_runs = sorted(k for k, v in new.items() if k not in NEW
                          and ("fuel_capacity_J_per_K" in v or "coupled_capacity" in v))
        self.assertIn("SC2_A2", old_runs)
        self.assertIn("SC2_A2_SMOKE", old_runs)
        now, then = a2_notes(nb.driver(), old_runs), a2_notes(nb.driver_at(BASE_REV), old_runs)
        for run in old_runs:
            self.assertEqual(len(now[run]), 1, run)
            self.assertEqual(now[run], then[run], run)
            self.assertIn(CLAUSE, now[run][0])
            self.assertIn("fuel_capacity_J_per_K 6000.0 J/K", now[run][0])
        print(f"C the old entries, a2 note EQUAL to {BASE_REV}'s with the clause: {old_runs}")


if __name__ == "__main__":
    print("Stage 9b SC2_NODEBB (R-146 to R-148): coupled_capacity and node_b together; the entries and composition")
    os.chdir(ROOT)
    unittest.main(verbosity=2)
