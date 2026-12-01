"""Stage 9b (GATE_S9B_SURROGATE_RECORD_WORD R-127; GATE_S9B_R126_ANSWER R-130; GATE_S9B_R128_ERRATUM R-131;
GATE_S9B_ENTRY_SWITCH_RULING R-132): NODE B, the converters' lumped mass behind cut:HeatPipe2 and cut:HeatPipe6.
No transport runs here and no run record is read.

  A. THE WORKER (g4native.solve_meshfem) on an insulated slab, node B behind its x- and x+ faces. The slab's
     conductivity 1e7 W/m/K makes it one temperature to ~1e-7 relative, so each step has a CLOSED FORM:
     C (T1 - T0) / dt = - G (T1 - T_B0) - H (T1 - S), H a stated loss film's W / (at - S) on a node-B face or 0; the
     fuel's intake by node B is G (T1 - T_B0) and its energy_lost that plus H (T1 - S). Node B's own step is
     C_B (T_B1 - T_B0) / dt = into - D - W_B (T_B0 - S_B) / (at_B - S_B), from the STATED C_B, D and W_B; its three
     quantities; two calls carry T_B and the whole-run sums (C_B (T_K - start_K) = into_J - drawn_J - lost_J); the
     after-set steps D and the loss with the connection's change; a stated loss film and node B's on one face are one
     film. Refusals by name.
  B. THE DRIVER: SC2_NODEB and SC2_NODEB_SMOKE are SC2's and SC2_SMOKE's entries with ONE key, node_b {"dT": 190.0,
     "loss_at_node_b": True} (R-132: Form B', dT 190 C); the old entries unchanged (eb0b451); the three merges hold
     both names. COMPOSED: the connection is SC2's but the converters' draw and losses moved to node B; node B's G and
     T_B(0) RE-MADE here from the before-balance (B': T_B(0) = t0 - dT, G = (530 + loss_B(T_B(0))) / dT; R-131's
     printed 2.9018 W/K and 21.33 W); Form B (the switch off) by sc2_node_b: G = 530 / dT, losses kept on the fuel;
     the composed connection passes the adapter's check; the meshfem use asks node B's three quantities.

    C:/dev/Geant4app/.venv-engines/Scripts/python.exe -B tests/test_krusty_s9b_nodeb.py   (from the worktree)
"""
import ast
import contextlib
import copy
import io
import json
import os
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

import g4engine  # noqa: E402
import g4native  # noqa: E402
from test_meshfem_transient import SLAB, SLAB_VOLUME, transient_options  # noqa: E402

DRIVER_SOURCE = HERE / "run_krusty_free_run.py"
KINETICS = "examples/engines/krusty/kinetics_groups.json"
BASE_REV = "eb0b451"
NEW = ("SC2_NODEB", "SC2_NODEB_SMOKE")
NODE_KEY = {"dT": 190.0, "loss_at_node_b": True}                  # R-132
MERGED = ("VARIANTS", "RECORD_RUNS", "A2_RUNS", "FIX_M3_RUNS", "FIX_M4_RUNS", "M4_T6_RUNS", "M4_T5_RUNS", "M5_P3_RUNS",
          "M5_P6_RUNS", "M5_P8_RUNS", "M5_P9_RUNS", "M5_P12_RUNS", "M5_P13_RUNS", "S9B_REFL_RUNS", "S9B_NODEB_RUNS")
MERGE_FUNCTIONS = ("compose", "main_segmented", "main")
NODE_Q = ("energy_stored_node_b", "energy_into_node_b", "temperature_node_b")
WANTS = ("temperature", "energy_stored", "energy_lost") + NODE_Q

# the slab (test_meshfem_transient's): 17.34 g/cm3 read as 17,340 kg/m3, 142 J/kg/K
C_SLAB = 17340.0 * SLAB_VOLUME * 142.0
T0, DT = 400.0, 5.0
NODE = {"J_per_K": 50.0, "G_W_per_K": 0.05, "T_start_K": 300.0, "faces": ["x-", "x+"], "draw_W": 2.0,
        "loss": {"watts": 1.0, "at": 400.0, "surroundings": 250.0}}
CLOSED = 1e-5          # the closed form against a body one temperature to ~1e-7 (k 1e7): a CHOICE said before the check
EXACT = 1e-12          # node B's own arithmetic, re-made from the stated numbers


def options(node=None, **extra):
    return transient_options(conductivity=1.0e7, node_b=copy.deepcopy(NODE if node is None else node), **extra)


def request(t0, t1, state=None, wants=WANTS, watts=0.0):
    req = g4engine.Request([(q, "Slab") for q in wants],
                           [g4engine.RegionSnapshot("Slab", SLAB_VOLUME, 17340.0 * SLAB_VOLUME, 17.34, T0)],
                           geometry={"volumes": [dict(SLAB)]}).to_dict()
    req.update({"t0": t0, "t1": t1, "state": state, "inputs": {"heat_source": {"Slab": watts}}})
    return req


def solve(t0, t1, state=None, opts=None, wants=WANTS):
    with tempfile.TemporaryDirectory() as folder:
        return g4native.solve_meshfem(request(t0, t1, state, wants), options() if opts is None else opts,
                                      Path(folder))


def record(answer):
    return json.loads(answer["provenance"]["node_b"])["Slab"]


def film_law(loss, t):
    return 0.0 if loss is None else loss["watts"] * (t - loss["surroundings"]) / (loss["at"] - loss["surroundings"])


def closed_step(t_slab, t_b, g, h=0.0, s=0.0):
    """The isothermal slab's backward-Euler step against node B's film (outside T_B0) and a loss film h to s."""
    return (C_SLAB * t_slab / DT + g * t_b + h * s) / (C_SLAB / DT + g + h)


def rel(a, b):
    return abs(a - b) / max(abs(a), abs(b), 1e-300)


class A1_OneCallIsTheClosedForm(unittest.TestCase):

    def test_a1_the_fuel_side(self):
        answer = solve(0.0, DT)
        t1 = closed_step(T0, NODE["T_start_K"], NODE["G_W_per_K"])
        nodes = answer["state"]["regions"]["Slab"]
        self.assertLess(max(rel(v, t1) for v in nodes), CLOSED)
        into = answer["values"]["energy_into_node_b"]["Slab"]
        self.assertGreater(into, 0.0)                                   # the hotter body gives heat to node B
        self.assertLess(rel(into, NODE["G_W_per_K"] * (t1 - NODE["T_start_K"])), CLOSED)
        # only node B's faces exchange: what the fuel lost is what node B took, the step's own two face flows
        self.assertLess(rel(answer["values"]["energy_lost"]["Slab"], into), 1e-9)
        print(f"A1: T1 {t1!r} K (closed form), nodes {min(nodes)!r} to {max(nodes)!r}; into {into!r} W")

    def test_a1_node_bs_step(self):
        answer = solve(0.0, DT)
        r = record(answer)
        t_b0 = NODE["T_start_K"]
        lost = film_law(NODE["loss"], t_b0)
        t_b1 = t_b0 + DT * (r["into_W"] - NODE["draw_W"] - lost) / NODE["J_per_K"]
        self.assertEqual(r["T_before_K"], t_b0)
        self.assertLess(rel(r["T_after_K"], t_b1), EXACT)
        self.assertEqual(r["draw_W"], NODE["draw_W"])
        self.assertLess(rel(r["loss_W"], lost), EXACT)
        self.assertEqual(r["set"], "before")
        self.assertEqual(r["J_per_K"], NODE["J_per_K"])
        values = answer["values"]
        self.assertLess(rel(values["temperature_node_b"]["Slab"], t_b1), EXACT)
        self.assertLess(rel(values["energy_stored_node_b"]["Slab"], NODE["J_per_K"] * (t_b1 - t_b0) / DT), 1e-9)
        self.assertLess(rel(values["energy_stored_node_b"]["Slab"], r["into_W"] - NODE["draw_W"] - lost), 1e-9)
        self.assertLess(rel(values["energy_into_node_b"]["Slab"], r["into_W"]), EXACT)
        log = "\n".join(answer["log"])
        self.assertIn("Slab: node B behind x-, x+", log)
        self.assertIn("Slab: node B, 50.0 J/K:", log)
        print(f"A1: node B {r}")


class A2_TwoCallsCarryNodeB(unittest.TestCase):

    def test_a2_the_carried_state_and_the_whole_run_sums(self):
        first = solve(0.0, DT)
        second = solve(DT, 2 * DT, first["state"])
        r1, r2 = record(first), record(second)
        self.assertEqual(r2["T_before_K"], r1["T_after_K"])
        t_slab = closed_step(T0, NODE["T_start_K"], NODE["G_W_per_K"])
        t_slab2 = closed_step(t_slab, r1["T_after_K"], NODE["G_W_per_K"])
        self.assertLess(rel(r2["into_W"], NODE["G_W_per_K"] * (t_slab2 - r1["T_after_K"])), CLOSED)
        c = second["state"]["node_b"]
        self.assertEqual(c["T_K"], r2["T_after_K"])
        self.assertEqual(c["start_K"], NODE["T_start_K"])
        lhs = NODE["J_per_K"] * (c["T_K"] - c["start_K"])
        net = c["into_J"] - c["drawn_J"] - c["lost_J"]
        gross = abs(c["into_J"]) + abs(c["drawn_J"]) + abs(c["lost_J"])
        self.assertLess(abs(lhs - net) / gross, EXACT)
        self.assertLess(rel(c["drawn_J"], 2 * DT * NODE["draw_W"]), EXACT)
        print(f"A2: carried {c}; C_B dT_B {lhs!r} J against {net!r} J")


class A3_TheAfterSet(unittest.TestCase):

    def test_a3_d_and_the_loss_step_with_the_connections_change(self):
        node = dict(NODE, after={"draw_W": 0.0, "loss": {"watts": 4.0, "at": 400.0, "surroundings": 250.0}})
        opts = options(node, after={"t": DT, "draw": {}})
        first = solve(0.0, DT, opts=opts)
        second = solve(DT, 2 * DT, first["state"], opts=opts)
        r1, r2 = record(first), record(second)
        self.assertEqual((r1["set"], r1["draw_W"]), ("before", 2.0))
        self.assertLess(rel(r1["loss_W"], film_law(NODE["loss"], r1["T_before_K"])), EXACT)
        self.assertEqual((r2["set"], r2["draw_W"]), ("after", 0.0))
        self.assertLess(rel(r2["loss_W"], film_law(node["after"]["loss"], r2["T_before_K"])), EXACT)
        t_b2 = r2["T_before_K"] + DT * (r2["into_W"] - 0.0 - r2["loss_W"]) / NODE["J_per_K"]
        self.assertLess(rel(r2["T_after_K"], t_b2), EXACT)

    def test_a3_no_after_keeps_the_before_set(self):
        opts = options(after={"t": DT, "draw": {}})
        second = solve(DT, 2 * DT, solve(0.0, DT, opts=opts)["state"], opts=opts)
        self.assertEqual((record(second)["set"], record(second)["draw_W"]), ("after", NODE["draw_W"]))


class A4_OneFaceTwoFilms(unittest.TestCase):

    def test_a4_a_stated_loss_on_a_node_b_face(self):
        loss = {"watts": 3.0, "at": 400.0, "surroundings": 250.0, "faces": ["x-"]}
        answer = solve(0.0, DT, opts=options(loss=loss))
        h = loss["watts"] / (loss["at"] - loss["surroundings"])
        t1 = closed_step(T0, NODE["T_start_K"], NODE["G_W_per_K"], h, loss["surroundings"])
        into = answer["values"]["energy_into_node_b"]["Slab"]
        self.assertLess(rel(into, NODE["G_W_per_K"] * (t1 - NODE["T_start_K"])), CLOSED)
        self.assertLess(rel(answer["values"]["energy_lost"]["Slab"], into + h * (t1 - loss["surroundings"])), CLOSED)
        self.assertLess(max(rel(v, t1) for v in answer["state"]["regions"]["Slab"]), CLOSED)


class A5_Refusals(unittest.TestCase):

    def check(self, opts):
        return g4engine.make_adapter("meshfem", "probe", opts).check(opts, None)

    def test_a5_the_connection_is_admitted(self):
        ok, why = self.check(options())
        self.assertTrue(ok, why)

    def test_a5_mis_stated_keys(self):
        cases = [
            (dict(NODE, J_per_K=0.0), "J_per_K is a number above zero"),
            (dict(NODE, G_W_per_K=-0.05), "G_W_per_K is a number above zero"),
            (dict(NODE, T_start_K=float("nan")), "T_start_K is a number above zero"),
            (dict(NODE, draw_W=-1.0), "draw_W is a number of zero or more"),
            (dict(NODE, faces=[]), "faces are a list"),
            (dict(NODE, faces=["x-", "x-"]), "faces are a list"),
            ({k: v for k, v in NODE.items() if k != "G_W_per_K"}, "node_b is {J_per_K"),
            (dict(NODE, lag=0), "node_b is {J_per_K"),
            (dict(NODE, loss={"watts": 1.0, "at": 200.0, "surroundings": 250.0}), "is not above its surroundings"),
            (dict(NODE, loss={"watts": 1.0, "at": 400.0}), "node_b's loss is"),
            (dict(NODE, after={"t": 5.0}), "node_b's after is"),
            (dict(NODE, after={"draw_W": 0.0}), "the connection states no change"),
        ]
        for node, said in cases:
            ok, why = self.check(options(node))
            self.assertFalse(ok, node)
            self.assertIn(said, why)
        ok, why = self.check(options(backend="calculix"))
        self.assertFalse(ok)
        self.assertIn("node_b is a transient g4fem step's", why)

    def test_a5_the_worker_refuses(self):
        cases = [
            (dict(opts=options(draw={"x+": 1.0})), "carries a draw of the body's and sits behind node B"),
            (dict(opts=options(after={"t": 50.0, "draw": {"x-": 1.0}})), "carries a draw of the body's"),
            (dict(opts=options(dict(NODE, faces=["x-", "q+"]))), "node_b names q+, and this mesh has no such face"),
            (dict(opts=options(dict(NODE, J_per_K=0.2))), "beyond 1: lagged one step, it would overshoot"),
            (dict(opts=transient_options()), "node B's quantities, asked of a connection that states node_b"),
            (dict(wants=("temperature", "energy_lost")), "ask energy_into_node_b beside it"),
        ]
        for case, said in cases:
            with self.assertRaises(ValueError) as caught:
                solve(0.0, DT, **case)
            self.assertIn(said, str(caught.exception), case)


# ---------------------------------------------------------------------------------------------------------- driver

def driver():
    import run_krusty_free_run
    return run_krusty_free_run


def merged(module):
    out = {}
    for name in MERGED:
        out.update(getattr(module, name, {}))
    return out


def driver_at(rev):
    text = subprocess.run(["git", "-C", str(ROOT), "--no-optional-locks", "show", f"{rev}:tests/run_krusty_free_run.py"],
                          capture_output=True, check=True, stdin=subprocess.DEVNULL).stdout.decode("utf-8")
    module = types.ModuleType(f"run_krusty_free_run_{rev}")
    module.__file__ = str(HERE / "run_krusty_free_run.py")
    exec(compile(text, module.__name__, "exec"), module.__dict__)
    return module


def merges_in_source():
    """{function: the merge's dict(...) call node}: the one call to dict in each of MERGE_FUNCTIONS whose ** arguments
    name M5_P13_RUNS."""
    tree = ast.parse(DRIVER_SOURCE.read_text(encoding="utf-8"))
    found = {}
    for fn in tree.body:
        if isinstance(fn, ast.FunctionDef) and fn.name in MERGE_FUNCTIONS:
            calls = [n for n in ast.walk(fn) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                     and n.func.id == "dict" and any(k.arg is None and isinstance(k.value, ast.Name)
                                                     and k.value.id == "M5_P13_RUNS" for k in n.keywords)]
            assert len(calls) == 1, (fn.name, len(calls))
            found[fn.name] = calls[0]
    return found


def own_folder_named(value, out):
    if isinstance(value, dict):
        return {k: own_folder_named(v, out) for k, v in value.items()}
    if isinstance(value, list):
        return [own_folder_named(v, out) for v in value]
    if isinstance(value, str) and value.startswith(out):
        return "<OUT>" + value[len(out):]
    return value


def composed(runs):
    d = driver()
    got = {}
    with tempfile.TemporaryDirectory() as folder:
        for run in runs:
            out = Path(folder) / run
            printed = io.StringIO()
            with contextlib.redirect_stdout(printed):
                made = d.compose(run, out, kinetics=str(ROOT / KINETICS))
            assert made is not None, printed.getvalue()[-2000:]
            block = json.loads((out / "inputs" / "reactivity_feedback.json").read_text(encoding="utf-8"))
            block.pop("said")
            meshfem = [u for u in made[0].engine_uses if u.engine == "meshfem"]
            assert len(meshfem) == 1, meshfem
            got[run] = {"connection": own_folder_named(json.loads(
                            (out / "inputs" / "meshfem_connection.json").read_text(encoding="utf-8")), str(out)),
                        "block": block, "produces": list(meshfem[0].produces)}
    return got


def expected_node(d, at, around, loss_at_node_b, d_t=190.0):
    """Node B re-made from the lines (R-131): the converters' draw and losses from SC2_SINK, the before-balance
    G (t0 - T_B(0)) = 530 + loss_B(T_B(0)) at the drop dT."""
    conv = len(d.SC2_CONVERTERS)
    draw = d.SC2_SINK["before"]["draw"][0] * conv                                   # 2 x 265
    node = {"J_per_K": 9000.0, "faces": ["cut:HeatPipe2", "cut:HeatPipe6"], "draw_W": draw, "after": {"draw_W": 0.0}}
    if loss_at_node_b:
        w0, w1 = d.SC2_SINK["before"]["loss"][0] * conv, d.SC2_SINK["after"]["loss"][0] * conv  # 2 x 35, 2 x 75
        node["loss"] = {"watts": w0, "at": at, "surroundings": around}
        node["after"]["loss"] = {"watts": w1, "at": at, "surroundings": around}
        t_b = at - d_t
        g = (draw + w0 * (t_b - around) / (at - around)) / d_t
    else:
        g = draw / d_t
        t_b = at - draw / g
    node.update(G_W_per_K=g, T_start_K=t_b)
    return node


class B1_TheEntries(unittest.TestCase):

    def test_b1_each_is_its_base_with_the_one_key(self):
        d = driver()
        self.assertEqual(sorted(d.S9B_NODEB_RUNS), sorted(NEW))
        for new, old in (("SC2_NODEB", d.SC2), ("SC2_NODEB_SMOKE", d.RECORD_RUNS["SC2_SMOKE"])):
            self.assertEqual(d.S9B_NODEB_RUNS[new], dict(old, node_b=NODE_KEY), new)

    def test_b1_every_old_entry_unchanged(self):
        old, new = merged(driver_at(BASE_REV)), merged(driver())
        self.assertEqual(sorted(set(new) - set(old)), sorted(NEW))
        self.assertEqual(set(old) - set(new), set())
        for k in old:
            self.assertEqual(new[k], old[k], k)

    def test_b1_each_merge_holds_both_names(self):
        d = driver()
        found = merges_in_source()
        self.assertEqual(sorted(found), sorted(MERGE_FUNCTIONS))
        for fn, node in found.items():
            runs = eval(compile(ast.Expression(node), str(DRIVER_SOURCE), "eval"), dict(d.__dict__))
            for name in NEW:
                self.assertIn(name, runs, fn)
                self.assertEqual(runs[name], d.S9B_NODEB_RUNS[name], (fn, name))


class B2_Composed(unittest.TestCase):

    def check(self, new, old):
        d = driver()
        got = composed((new, old))
        c_new, c_old = got[new]["connection"], got[old]["connection"]
        self.assertEqual(got[new]["block"], got[old]["block"])
        conv = [f"cut:{p}" for p in d.SC2_CONVERTERS]
        at = float(c_old["expansion_reference"])
        around = c_old["loss"][0]["surroundings"]
        self.assertEqual(at, d.SC2_T0)
        self.assertEqual(around, d.SC2_T0 - d.SC2_T0 / 4)
        # the connection is SC2's but the converters' draw and losses, and node_b
        moved = ("draw", "loss", "after", "node_b")
        self.assertEqual({k: v for k, v in c_new.items() if k not in moved},
                         {k: v for k, v in c_old.items() if k not in moved})
        self.assertNotIn("node_b", c_old)
        self.assertEqual(c_new["draw"], {f: w for f, w in c_old["draw"].items() if f not in conv})
        self.assertEqual(sorted(c_old["draw"]), sorted(set(c_new["draw"]) | set(conv)))
        self.assertEqual(c_new["loss"], [x for x in c_old["loss"] if x["faces"] not in [[f] for f in conv]])
        self.assertEqual(len(c_old["loss"]) - len(c_new["loss"]), 2)
        self.assertEqual(c_new["after"]["t"], c_old["after"]["t"])
        self.assertEqual(c_new["after"]["draw"], c_old["after"]["draw"])
        self.assertEqual(c_new["after"]["loss"],
                         [x for x in c_old["after"]["loss"] if x["faces"] not in [[f] for f in conv]])
        node = expected_node(d, at, around, True)
        self.assertEqual(c_new["node_b"], node)
        # the before-balance, and R-131's printed numbers (Gate's python -c)
        loss_b0 = node["loss"]["watts"] * (node["T_start_K"] - around) / (at - around)
        self.assertLess(rel(node["G_W_per_K"] * (at - node["T_start_K"]), 530.0 + loss_b0), EXACT)
        self.assertEqual(round(node["G_W_per_K"], 4), 2.9018)
        self.assertEqual(round(loss_b0, 2), 21.33)
        self.assertEqual(round(9000.0 / node["G_W_per_K"], 1), 3101.6)
        self.assertEqual(node["T_start_K"], at - 190.0)
        for q in NODE_Q:
            self.assertIn(q, got[new]["produces"])
            self.assertNotIn(q, got[old]["produces"])
        ok, why = g4engine.make_adapter("meshfem", "probe", c_new).check(c_new, None)
        self.assertTrue(ok, why)
        print(f"B2 {new}: node_b {c_new['node_b']}")

    def test_b2_the_run(self):
        self.check("SC2_NODEB", "SC2")

    def test_b2_the_smoke(self):
        self.check("SC2_NODEB_SMOKE", "SC2_SMOKE")

    def test_b2_form_b_the_switch_off(self):
        d = driver()
        at, around = d.SC2_T0, d.SC2_T0 - d.SC2_T0 / 4
        connection = d.sc2_sink(at, around, d.SC2_SWITCH)
        old = copy.deepcopy(connection)
        node = d.sc2_node_b(connection, at, around, {"dT": 190.0, "loss_at_node_b": False})
        self.assertEqual(node, expected_node(d, at, around, False))
        self.assertLess(rel(node["G_W_per_K"] * (at - node["T_start_K"]), 530.0), EXACT)
        self.assertEqual(round(node["G_W_per_K"], 4), 2.7895)
        self.assertEqual(connection["loss"], old["loss"])
        self.assertEqual(connection["after"], old["after"])
        self.assertEqual(connection["draw"], {f: w for f, w in old["draw"].items()
                                              if f not in ("cut:HeatPipe2", "cut:HeatPipe6")})

    def test_b2_refused(self):
        d = driver()
        at, around = d.SC2_T0, d.SC2_T0 - d.SC2_T0 / 4
        for stated in ({"dT": 190.0}, {"dT": 0.0, "loss_at_node_b": True}, {"dT": 190.0, "loss_at_node_b": 1},
                       {"dT": 190.0, "loss_at_node_b": True, "C_B": 1.0}):
            with self.assertRaises(SystemExit):
                d.sc2_node_b(d.sc2_sink(at, around, d.SC2_SWITCH), at, around, stated)


if __name__ == "__main__":
    print("Stage 9b NODE B (R-127, R-131, R-132): the worker on a slab, the driver's entries and composition")
    os.chdir(ROOT)
    unittest.main(verbosity=2)
