"""
Reviewer's probes for side track S's merge (68e9f75), round 1.

    python tests/repro_trackS.py

Prints what the code does, never asserts; a refusal is printed, not raised.
No window is shown: every window is withdrawn, nothing calls show_notes(),
deiconify(), main(), run() or mainloop(). See problems_trackS.md.
"""
import ast
import copy
import glob
import json
import os
import sys
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import tkinter as tk  # noqa: E402

said = []
for kind in ("showerror", "showinfo", "showwarning"):
    patch(f"tkinter.messagebox.{kind}",
          side_effect=lambda *a, _k=kind, **k: said.append((_k,) + a)).start()
patch("tkinter.Tk.mainloop", side_effect=RuntimeError("the probe never runs a mainloop")).start()

import g4compile  # noqa: E402
import g4dialogs  # noqa: E402
import g4gen  # noqa: E402
import g4shell  # noqa: E402
import g4study  # noqa: E402
import multiphysics  # noqa: E402


def section(title):
    print()
    print("=" * 72)
    print(title)
    print("=" * 72)


def run_safely(label, fn):
    try:
        fn()
    except Exception as e:  # a refusal is an outcome
        print(f"{label}: RAISED {type(e).__name__}: {e}")


# ---------------------------------------------------------------------------
def s1():
    section("S1  The particle Multiphysics' Geant4 engine fires: what sets it")
    app = multiphysics.MultiphysicsApp()
    app.withdraw()
    try:
        flow = app.interview
        flow.study.engine_uses = [g4study.EngineUse("geant4", "per_step")]
        plan = flow.plan(rebuild=True)
        adapter, problem = g4compile._adapter_for(flow.study.engine_uses[0], flow.spec(),
                                                  plan.runtime_config)
        print("adapter problem:", problem)
        adapter.prepare()
        handed = adapter._block._transport_config()
        print("handed source.particle:", repr(handed["source"].get("particle")),
              "| block param 'particle':", repr(adapter._block.p("particle")),
              "(g4field._macro writes /gun/particle only when the param is set)")

        dialog = g4dialogs.Geant4SettingsDialog(app, app.config_data)
        dialog.withdraw()
        before = copy.deepcopy(app.config_data)
        written = dialog.settings()
        dialog.destroy()
        changed = sorted({k for k in written if written.get(k) != before.get(k)} |
                         {f"source.{k}" for k in written["source"]
                          if written["source"][k] != before["source"].get(k)})
        print("the settings dialog's own fields:",
              [n for n in vars(dialog) if n.endswith(("_var", "list")) or n in ("world", "pos", "dir")])
        print("keys a Save would write that differ from now:", changed or "none")
        print("Multiphysics attributes naming a particle:",
              [n for n in dir(app) if "particle" in n.lower()])
        flow_src = open(os.path.join(ROOT, "g4interview.py"), encoding="utf-8").read()
        print("g4interview.py mentions source/particle on screen:",
              "particle" in flow_src.replace("# physics list, the world, the beam and the particles killed", ""))
    finally:
        app.destroy()
    print("On 06f04db's single window (Reviewer's keep/t1_lost_doors.txt): the Source page "
          "set to neutron, then Generate's _collect_config -> handed particle 'neutron'.")


# ---------------------------------------------------------------------------
def s2():
    section("S2  Tests in run_all that put a window on the desktop")
    for path in sorted(glob.glob(os.path.join(ROOT, "tests", "test_*.py"))):
        tree = ast.parse(open(path, encoding="utf-8").read())
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                    and node.func.attr in ("deiconify", "show_notes", "mainloop", "focus_force"):
                print(f"  {os.path.relpath(path, ROOT)}:{node.lineno}  .{node.func.attr}()")
    runner = open(os.path.join(ROOT, "tests", "run_all.py"), encoding="utf-8").read()
    for name in ("front_door", "multiphysics_notes"):
        print(f"  '{name}' named in run_all.py: {name in runner}")


# ---------------------------------------------------------------------------
def s3():
    section("S3  Geant4 settings: Save with nothing touched, on a geometry lacking a key")
    root = tk.Tk()
    root.withdraw()

    def untouched(cfg):
        before = copy.deepcopy(cfg)
        d = g4dialogs.Geant4SettingsDialog(root, cfg)
        d.withdraw()
        del said[:]
        d._on_save()
        if d.winfo_exists():
            d.destroy()
        out = []
        for key in ("physics_list", "world", "source", "run_control"):
            if before.get(key) != cfg.get(key):
                out.append(f"{key}: {before.get(key)!r} -> {cfg.get(key)!r}")
        return d.result, said[:1], out

    for label, mutate in (
            ("no physics_list", lambda c: c.pop("physics_list")),
            ("no source.dir", lambda c: c["source"].pop("dir")),
            ("no world.material", lambda c: c["world"].pop("material")),
            ("kill list holds 'geantino'", lambda c: c["run_control"].__setitem__(
                "kill_particles", ["geantino", "neutron"]))):
        cfg = g4gen.default_config()
        mutate(cfg)
        result, refused, out = untouched(cfg)
        print(f"{label}: saved={result} refused={refused}")
        for line in out:
            print("     ", line)
    shipped = 0
    for p in sorted(glob.glob("studies/*.json")) + sorted(glob.glob("examples/**/*.json", recursive=True)):
        d = json.load(open(p, encoding="utf-8"))
        m = d.get("model") if isinstance(d, dict) else None
        g = m.get("geometry") if isinstance(m, dict) else None
        if isinstance(g, dict):
            shipped += 1
            result, refused, out = untouched(copy.deepcopy(g))
            if out or refused:
                print("  shipped", p, out, refused)
    print(f"  {shipped} shipped model geometries checked (a line above for each one changed)")
    print("  g4gen._validate of physics_list '':",
          g4gen._validate(dict(g4gen.default_config(), physics_list=""), writes=False))
    root.destroy()


# ---------------------------------------------------------------------------
def s4():
    section("S4  The materials list after its material form closes")
    root = tk.Tk()
    root.withdraw()
    cfg = g4gen.default_config()
    lst = g4dialogs.CustomMaterialsDialog(root, cfg)
    lst.withdraw()
    print("grab before:", lst.grab_status())
    material = {"name": "B4C_x", "density": 2.52,
                "elements": [{"symbol": "B", "natoms": 4}, {"symbol": "C", "natoms": 1}]}

    def answered(d):
        d.result = copy.deepcopy(material)
        d.destroy()

    def cancelled(d):
        d.destroy()

    with patch.object(lst, "wait_window", side_effect=answered):
        lst._add()
    print("grab after an add:", lst.grab_status())
    lst.grab_set()
    with patch.object(lst, "wait_window", side_effect=cancelled):
        lst._add()
    print("grab after a cancelled add:", lst.grab_status())
    lst.destroy()
    root.destroy()


# ---------------------------------------------------------------------------
def s5():
    section("S5  Words Multiphysics now says that name the other program")
    del said[:]
    with patch.object(g4shell, "check_module_versions", return_value=["g4x.py is out of date"]):
        g4shell.run(multiphysics.MultiphysicsApp)
    print("stale module, Multiphysics:", " | ".join(said[-1][1:]).replace("\n", " / ") if said else "nothing said")
    src = open(os.path.join(ROOT, "g4shell.py"), encoding="utf-8").read()
    print("g4shell.run's crash dialog says 'next to app.py':", "next to app.py" in src)
    for name, line_has in (("g4field.py", "Geant4 workspace"), ("g4field.py", "Geant4 pages gave"),
                           ("g4live.py", "Geant4 project pages")):
        lines = [i + 1 for i, line in enumerate(open(os.path.join(ROOT, name), encoding="utf-8"))
                 if line_has in line]
        print(f"  {name} lines saying '{line_has}': {lines}")


# ---------------------------------------------------------------------------
def s6():
    section("S6  test_two_programs: what it counts as Radiation Tools' own")
    sys.path.insert(0, HERE)
    import test_two_programs as t
    started = t.loaded(["app"], started=("app", "App"))
    own = started - t.SHARED
    print("Radiation Tools started, its own (derived):", sorted(own))
    print("the test's written list RADIATION:", sorted(t.RADIATION))
    print("derived but not written:", sorted(own - t.RADIATION) or "none today")
    mp = t.loaded(["multiphysics"], started=("multiphysics", "MultiphysicsApp"))
    print("Multiphysics started holds any of Radiation Tools' derived own:", sorted(mp & own) or "none")
    print("A module only Radiation Tools imports, added after the list was written, is not in "
          "RADIATION: Multiphysics importing it passes test_multiphysics_started_holds_none_...")


for label, fn in (("S1", s1), ("S2", s2), ("S3", s3), ("S4", s4), ("S5", s5), ("S6", s6)):
    run_safely(label, fn)
