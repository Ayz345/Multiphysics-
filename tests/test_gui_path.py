"""What a person can actually set, as opposed to what a script can.

The physics being reachable from Python is not the same as it being reachable
from the app, and for a while it was not: 39 of the buildable methods declared
no parameters, so the interview could pick creep and could not say which alloy,
and the method dialog then *discarded* any constant it did not recognise - so a
study written in Python lost its physics by being opened.

These checks stand between those two things. They drive the real widgets with
no window on screen, so what is checked is the same code a person clicks.
"""

import json
import os
import tempfile
import tkinter as tk
import types

import theme
import g4catalog
import g4gen
import g4interview
import g4molecule
import g4physics
import g4regions
import g4spatialpage
import g4study
import g4compile

CHECKS = []


def check(claim, ok, detail=""):
    CHECKS.append((claim, bool(ok), detail))
    return ok


def water_model(name="Core"):
    cfg = g4gen.default_config()
    cfg["volumes"] = [{"name": name, "shape": "box",
                       "params": {"half_x": 5.0, "half_y": 5.0, "half_z": 5.0},
                       "unit": "cm", "material": "G4_WATER", "mother": "World",
                       "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
                       "color": "0.2 0.5 1 0.5", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(cfg)
    spec.regions[name].mixture = g4molecule.material("Light water").mixture()
    return spec


root = tk.Tk()
root.withdraw()
root.fonts = theme.apply(root)


# ---------------------------------------------------------------------------
# 1. Every buildable method offers its constants, and they survive the widget.
# ---------------------------------------------------------------------------
bare, broken = [], []
for cap in g4catalog.CAPABILITIES:
    for method in cap.methods:
        if not method.ready():
            continue
        domain = g4study.Domain(capability=cap.id, method=method.id)
        dialog = g4interview.MethodDialog(root, domain)
        dialog.withdraw()
        editor = dialog.editor
        values = editor.values() if editor else {}
        if editor and values is None:
            broken.append("%s.%s: %s" % (cap.id, method.id, editor.error))
        for spec in method.params:
            if spec.name not in (values or {}):
                broken.append("%s.%s: %s has no field"
                              % (cap.id, method.id, spec.name))
        # Engine methods are configured in UsageDialog, not MethodDialog.
        if not method.params and not method.engine and method.backend not in g4catalog.STATED_BACKENDS:
            bare.append("%s.%s" % (cap.id, method.id))
        dialog.destroy()

check("every buildable method's settings render and coerce", not broken,
      "; ".join(broken[:3]) or "checked every one")
# The ones with nothing to set are the ones that genuinely have nothing: a
# lumped heat balance, a motion whose formula lives on the body, and the four
# that read the reaction set instead - which has its own editor.
# `chemistry.local_kinetics` is there for the same reason as `kinetics`: it
# takes the rate law from the reaction set and the temperatures from whatever
# heat method is solving the body, and has no third thing to be told.
# `conservation.ledger` is the same again: it reads whichever heat method owns
# the body and whatever inventory is there, and reports what it finds. What
# counts as a residual small enough to accept is the reader's judgement and
# belongs where the answer is read, not on the domain producing it.
check("the only methods with no settings are the ones that need none",
      set(bare) <= {"heat.lumped", "chemistry.kinetics",
                    "chemistry.local_kinetics", "radiolysis.g_values",
                    "species_transport.interface", "motion.scheduled",
                    "motion.feedback", "conservation.ledger"},
      ", ".join(sorted(bare)))


# ---------------------------------------------------------------------------
# 2. A constant set in the dialog reaches the study, and one it never heard of
#    is not thrown away.
# ---------------------------------------------------------------------------
domain = g4study.Domain(capability="creep", method="larson_miller",
                        params={"lmp_a": 29100.0, "hand_written": 7.0})
dialog = g4interview.MethodDialog(root, domain)
dialog.withdraw()
shown = dialog.editor.values()
check("a value already on the study is what the field shows",
      abs(shown.get("lmp_a", 0) - 29100.0) < 1e-6,
      "lmp_a came back as %s" % shown.get("lmp_a"))

dialog.editor.widgets["lmp_b"][1].set("4321")
dialog._save()
merged = dict(domain.params)
merged.update(dialog.params)
check("a value typed into the field reaches the study",
      abs(merged.get("lmp_b", 0) - 4321.0) < 1e-6,
      "lmp_b came back as %s" % merged.get("lmp_b"))
check("and a constant the catalog never declared is kept",
      merged.get("hand_written") == 7.0,
      "hand_written came back as %s" % merged.get("hand_written"))

# A field that will not parse must refuse the whole set rather than silently
# reverting one constant to its default.
domain = g4study.Domain(capability="creep", method="larson_miller")
dialog = g4interview.MethodDialog(root, domain)
dialog.withdraw()
dialog.editor.widgets["lmp_a"][1].set("not a number")
dialog._save()
check("a field that will not parse refuses the whole set",
      dialog.result is None and dialog.complaint.cget("text"),
      dialog.complaint.cget("text")[:60])
dialog.destroy()


# ---------------------------------------------------------------------------
# 3. The reaction set, transients and yields round-trip through their editor.
# ---------------------------------------------------------------------------
spec = water_model()
spec.transients = ["OH", "H2O2"]
spec.g_values = {"OH": 2.7}
spec.reactions = "OH + OH -> H2O2 ; k=5.5e9"

dialog = g4spatialpage.ReactionDialog(root, spec)
dialog.withdraw()
settings = dialog._check(quiet=True)
check("a reaction set survives being opened", settings is not None
      and settings["transients"] == ["OH", "H2O2"]
      and settings["g_values"] == {"OH": 2.7},
      "" if settings else dialog.complaint.cget("text"))

dialog.reactions.delete("1.0", "end")
dialog.reactions.insert("1.0", "OH + Nonsense -> H2O2 ; k=1e9")
check("a reaction naming a species nothing carries is refused here, not at "
      "the run", dialog._check(quiet=True) is None
      and "Nonsense" in dialog.complaint.cget("text"),
      dialog.complaint.cget("text")[:60])
dialog.destroy()


# ---------------------------------------------------------------------------
# 4. The whole way through: resolve a goal, set the constants the way the
#    dialog does, compile, and run.
# ---------------------------------------------------------------------------
spec = water_model("Vessel")
spec.regions["Vessel"].mixture = g4molecule.material("316 stainless steel").mixture()
spec.regions["Vessel"].temperature = 850.0

study = g4study.Study("Assembled the way the app assembles one")
study.schedule.update({"t_end": 3600.0, "dt": 60.0, "integrator": "ros2"})
study.goals.append(g4study.Goal(
    ask="How much creep life does it spend?", quantity="creep_life_fraction",
    where=["Vessel"], against="creep_spent", id="g1"))
study.resolve(g4catalog.SystemView(spec))
picked = {"%s.%s" % (d.capability, d.method) for d in study.domains}
check("a goal on creep life resolves to something that can compute it",
      any(p.startswith("creep.") for p in picked), ", ".join(sorted(picked)))

# Set every chosen method's constants through its own dialog, which is what a
# person does on the review screen.
for entry in study.domains:
    method = entry.spec()
    if method is None or not method.params:
        continue
    dialog = g4interview.MethodDialog(root, entry)
    dialog.withdraw()
    if "stress_free_temperature" in dialog.editor.widgets:
        dialog.editor.widgets["stress_free_temperature"][1].set("850")
    if "lmp_a" in dialog.editor.widgets:
        dialog.editor.widgets["lmp_a"][1].set("29100")
    dialog._save()
    entry.params.update(dialog.params)
    dialog.destroy()

study.loads.append(g4study.Applied(load="applied_stress", value=6.0e7,
                                   where=["Vessel"]))
study.loads.append(g4study.Applied(load="heat_load", value=400.0,
                                   where=["Vessel"]))
plan = g4compile.compile_study(study, spec)
check("and it compiles", plan.ready(), "; ".join(plan.problems[:2]) or "")

if plan.ready():
    result = plan.run()
    life = result.final("model.creep_life_fraction@Vessel")
    stress = result.final("model.stress_vm@Vessel")
    check("and runs, spending creep life", life is not None and life > 0,
          "life fraction %.3e" % (life or 0))
    check("under a stress the constants it was given produced",
          stress is not None and stress > 1e6, "%.3g Pa" % (stress or 0))

# ---------------------------------------------------------------------------
# 4. How hard the solver works is a setting, not a constant in the source.
#
# Tolerance and Jacobian reuse both change how long a run takes and neither
# changes the question it answers, which is exactly the kind of knob that gets
# left in the code where nobody can reach it. Jacobian reuse is also the one
# setting that trades accuracy for speed, so being able to turn it off and
# check an answer does not move is the whole point of it having a field.
# ---------------------------------------------------------------------------
spec = water_model()
app = types.SimpleNamespace(fonts=root.fonts, page_host=root,
                            config_data=spec.config)
flow = g4interview.SystemFlow(app, types.SimpleNamespace(spec=spec))
flow.study.goals.append(g4study.Goal(ask="How hot?", quantity="temperature",
                                     where=["Core"], id="g1"))
flow.study.domains.append(g4study.Domain(capability="heat", method="lumped",
                                         where=["Core"], why="goal g1"))
flow._build_contract(tk.Frame(root))

check("the solver settings have fields at all",
      set(flow.solver_vars) == {"rtol", "atol", "max_step", "jacobian_age",
                                "workers", "coupling_tol", "coupling_iters",
                                "coupling_relax"},
      str(sorted(flow.solver_vars)))
check("and start empty, because the study does not carry them",
      all(v.get() == "" for v in flow.solver_vars.values())
      and "rtol" not in flow.study.schedule)

flow.solver_vars["rtol"].set("1e-8")
flow.solver_vars["atol"].set("1e-12")
flow.solver_vars["max_step"].set("0.05")
flow.solver_vars["jacobian_age"].set("40")
flow.solver_vars["workers"].set("3")
flow._read_clock()
check("a worker count reaches the study as a whole number",
      flow.study.schedule.get("workers") == 3
      and isinstance(flow.study.schedule.get("workers"), int),
      repr(flow.study.schedule.get("workers")))
check("a tolerance typed into the field reaches the study",
      flow.study.schedule.get("rtol") == 1e-8, repr(flow.study.schedule.get("rtol")))
check("absolute tolerance and maximum internal step reach the study",
      flow.study.schedule.get("atol") == 1e-12
      and flow.study.schedule.get("max_step") == .05)
check("a Jacobian age reaches it as a whole number",
      flow.study.schedule.get("jacobian_age") == 40
      and isinstance(flow.study.schedule.get("jacobian_age"), int),
      repr(flow.study.schedule.get("jacobian_age")))

flow.solver_vars["jacobian_age"].set("0")
flow._read_clock()
check("zero survives, and is not read as blank",
      flow.study.schedule.get("jacobian_age") == 0)

# Iterated engine coupling, from the tickbox to the solver the run is given.
check("engine feedback iteration is off unless it is asked for",
      not flow.coupling_var.get() and "coupling" not in flow.study.schedule)
flow.coupling_var.set(True)
flow.solver_vars["coupling_tol"].set("1e-7")
flow.solver_vars["coupling_iters"].set("50")
flow.solver_vars["coupling_relax"].set("0.6")
flow._read_clock()
check("ticking it puts the study into iterated coupling",
      flow.study.schedule.get("coupling") == "picard",
      repr(flow.study.schedule.get("coupling")))
check("coupling tolerance, sweeps and damping reach the study",
      flow.study.schedule.get("coupling_tol") == 1e-7
      and flow.study.schedule.get("coupling_iters") == 50
      and isinstance(flow.study.schedule.get("coupling_iters"), int)
      and flow.study.schedule.get("coupling_relax") == 0.6,
      repr([flow.study.schedule.get(k) for k in
            ("coupling_tol", "coupling_iters", "coupling_relax")]))
check("and what the tickbox set is what the solver is given",
      g4compile._solver_from(flow.study).get("coupling") == "picard"
      and g4compile._solver_from(flow.study).get("coupling_relax") == 0.6)
check("closing the step on itself is off unless it is asked for",
      not flow.step_var.get() and "coupling_time" not in flow.study.schedule)
flow.step_var.set(True)
flow._read_clock()
check("and ticking it makes the macro step implicit in time",
      flow.study.schedule.get("coupling_time") == "end"
      and g4compile._solver_from(flow.study).get("coupling_time") == "end")
flow.step_var.set(False)
flow._read_clock()
check("and unticking it leaves the study without the setting",
      "coupling_time" not in flow.study.schedule)
flow.coupling_var.set(False)
flow._read_clock()
check("unticking it takes the setting off rather than writing the default",
      "coupling" not in flow.study.schedule)
flow.coupling_var.set(True)
flow._read_clock()

solver_path = os.path.join(tempfile.gettempdir(), "gui_path_solver.json")
flow.study.save(solver_path, spec)
reopened = g4study.Study.load(solver_path)
check("both survive a save and an open",
      reopened.schedule.get("rtol") == 1e-8
      and reopened.schedule.get("jacobian_age") == 0,
      "rtol=%r age=%r" % (reopened.schedule.get("rtol"),
                          reopened.schedule.get("jacobian_age")))

flow.solver_vars["rtol"].set("")
flow.solver_vars["jacobian_age"].set("   ")
flow.solver_vars["workers"].set("")
flow._read_clock()
check("clearing a field takes the setting off the study rather than "
      "freezing the last value",
      "rtol" not in flow.study.schedule
      and "jacobian_age" not in flow.study.schedule)

flow.solver_vars["rtol"].set("not a number")
flow._read_clock()
check("and text that will not parse sets nothing",
      "rtol" not in flow.study.schedule)

flow.study.schedule["rtol"] = 1e-7
flow.study.schedule["jacobian_age"] = 3
solver_plan = g4compile.compile_study(flow.study, spec)
check("what the field set is what the solver is given",
      solver_plan.model is not None
      and solver_plan.model.solver.get("rtol") == 1e-7
      and solver_plan.model.solver.get("jacobian_age") == 3,
      "; ".join(solver_plan.problems[:1]) or "rtol and age both arrived")

flow._write_solver_hint()
# The page splits into two groups, each with its own hint beside it. A reader
# looking up one box should not have to read about seven others to find it.
check("coupling has its own hint, not a paragraph bolted onto the accuracy one",
      flow.coupling_hint.cget("text") != flow.solver_hint.cget("text")
      and "Jacobian" not in flow.coupling_hint.cget("text"))
check("and with no engine it says so once instead of explaining at length",
      "no external engines" in flow.coupling_hint.cget("text"),
      flow.coupling_hint.cget("text")[:60])
_kept = list(flow.study.engine_uses)
flow.study.engine_uses.append(g4study.EngineUse("openmc"))
flow._write_solver_hint()
# Whichever way the tickboxes are set by now, the text must describe the
# setting rather than excuse itself - the wording differs between on and off,
# so what is checked is that it says something substantial about coupling.
check("and describes itself once there is an engine to couple",
      "no external engines" not in flow.coupling_hint.cget("text")
      and len(flow.coupling_hint.cget("text")) > 200
      and "macro step" in flow.coupling_hint.cget("text"),
      flow.coupling_hint.cget("text")[:70])
flow.study.engine_uses[:] = _kept
flow._write_solver_hint()

check("and the page says what the setting costs",
      len(flow.solver_hint.cget("text")) > 60)


with tempfile.TemporaryDirectory() as engine_folder:
    engine_config = os.path.join(engine_folder, "engine.json")
    with open(engine_config, "w", encoding="utf-8") as stream:
        stream.write('{"fixed_geometry": true}')
    engine_use = g4study.EngineUse("fem", params={"timeout": 321})
    dialog = g4interview.UsageDialog(root, engine_use)
    dialog.config_var.set(engine_config)
    dialog._save()
    check("native engine configuration can be selected through the dialog",
          dialog.params.get("config") == engine_config and dialog.params.get("timeout") == 321)
    engine_use.params = dialog.params
    check("native connection settings survive the engine serialization",
          g4study.EngineUse.from_dict(engine_use.to_dict()).params == dialog.params)

    # Whether the solver is reachable is asked here rather than found out at
    # the end of a compile. This connection declares nothing, so it must say
    # what is missing, and say it by name.
    incomplete = g4interview.UsageDialog(root, g4study.EngineUse("fem"))
    incomplete.config_var.set(engine_config)
    incomplete._check_connection()
    reported = incomplete.status.cget("text")
    check("an incomplete connection says so in the dialog, not at run time",
          "Not usable yet" in reported and "case" in reported, reported[:90])
    incomplete.destroy()

    good = os.path.join(engine_folder, "thermo.json")
    with open(good, "w", encoding="utf-8") as stream:
        json.dump({"database": good, "regions": {"Body": {}}}, stream)
    ready = g4interview.UsageDialog(root, g4study.EngineUse("thermo"))
    ready.config_var.set(good)
    usable, detail = ready.connection_report()
    # pycalphad is optional, so either verdict is legitimate here. What must
    # never happen is a complaint about a key that is plainly present, or one
    # about the connection file itself, which is well-formed.
    check("and a complete one is judged on the solver, not on missing keys",
          "missing" not in detail and "Expecting" not in detail
          and len(detail) > 10, detail[:90])
    ready.destroy()

# ---------------------------------------------------------------------------
# Holding a face at a temperature, for an engine that builds its own mesh.
#
# The faces come from each body's shape, so this works with no mesher
# installed - and it offers the names the solver will really use rather than
# asking somebody to remember them.
# ---------------------------------------------------------------------------
mesh_use = g4study.EngineUse("meshfem", produces=["temperature"])
mesh_dialog = g4interview.UsageDialog(root, mesh_use, spec)
# Keyed by body as well as face: two tubes both have a `side`, and one key
# per face meant the second silently took the first one's temperature.
check("a meshing engine offers a box per body and face",
      set(mesh_dialog.boundary_vars) ==
      {("Core", f) for f in ("x-", "x+", "y-", "y+", "z-", "z+")},
      str(sorted(mesh_dialog.boundary_vars)))
check("and they start empty, because an unheld face is insulated",
      all(v.get() == "" for v in mesh_dialog.boundary_vars.values()))
mesh_dialog.boundary_vars[("Core", "x-")].set("850")
mesh_dialog._save()
check("a held face reaches the engine's own settings, under its body",
      mesh_dialog.params.get("boundary") == {"Core": {"x-": 850.0}},
      repr(mesh_dialog.params.get("boundary")))

again = g4interview.UsageDialog(root, mesh_use, spec)
again.params = dict(mesh_use.params, boundary={"x-": 850.0})
reopened = g4interview.UsageDialog(
    root, g4study.EngineUse("meshfem", produces=["temperature"],
                            params={"boundary": {"Core": {"z+": 700.0}}}), spec)
check("and an already-held face comes back filled in",
      reopened.boundary_vars[("Core", "z+")].get() == "700.0",
      reopened.boundary_vars[("Core", "z+")].get())

blanked = g4interview.UsageDialog(
    root, g4study.EngineUse("meshfem", produces=["temperature"],
                            params={"boundary": {"Core": {"z+": 700.0}}}), spec)
blanked.boundary_vars[("Core", "z+")].set("")
blanked._save()
# Written through as "every face insulated" rather than dropped. Dropping it
# would expose whatever the connection file holds, which is the opposite of
# what clearing a box looks like it does.
check("clearing every face is recorded, not dropped back to the file",
      blanked.params.get("boundary") == {}, repr(blanked.params.get("boundary")))

refused = g4interview.UsageDialog(
    root, g4study.EngineUse("meshfem", produces=["temperature"]), spec)
refused.boundary_vars[("Core", "x-")].set("-5")
try:
    refused._read_boundaries()
    ok = False
except ValueError as error:
    ok = "above zero" in str(error)
check("a face held below absolute zero is refused, not accepted", ok)

plain = g4interview.UsageDialog(root, g4study.EngineUse("openmc"), spec)
check("an engine that is handed a case offers no faces to hold",
      plain.boundary_vars == {})
for dialog in (mesh_dialog, again, reopened, blanked, refused, plain):
    dialog.destroy()

# The Run action must remain reachable at ordinary desktop window sizes. The
# window is laid out withdrawn at that size, never shown: no test maps a window
# on the project owner's desktop (track S, review 1). Where the button sits is read from
# the sizes Tk gave, parent by parent, not from the screen.
import tk_events  # noqa: E402

layout_window = tk.Toplevel(root)
layout_window.withdraw()
layout_host = tk.Frame(layout_window)
layout_host.pack(fill="both", expand=True)
flow._build_contract(layout_host)
tk_events.sized(layout_window, "1000x620")
flow.clock_canvas.event_generate("<Configure>")
layout_window.update()


def _placed_y(widget):
    y, w = 0, widget
    while w is not layout_window:
        if not w.winfo_manager():
            return None
        y += w.winfo_y()
        w = w.nametowidget(w.winfo_parent())
    return y


run = flow.run_button
run_y = _placed_y(run)
check("Run remains visible when the clock settings exceed the viewport",
      run_y is not None and run.winfo_width() > 1 and run.winfo_height() > 10 and
      run_y >= 0 and run_y + run.winfo_height() <= layout_window.winfo_height(),
      f"y {run_y}, height {run.winfo_height()}, window {layout_window.winfo_height()}")
flow.clock_canvas.yview_moveto(1)
layout_window.update()
check("all clock and coupling settings are reachable by scrolling",
      flow.clock_canvas.yview()[0] > 0 and flow.clock_canvas.yview()[1] == 1.0,
      repr(flow.clock_canvas.yview()))
layout_window.destroy()

root.destroy()


# ---------------------------------------------------------------------------
print("what a person can set, driven through the real widgets")
print()
bad = 0
for claim, ok, detail in CHECKS:
    if not ok:
        bad += 1
    print("   %s %-62s %s" % ("ok  " if ok else "BAD ", claim, detail))
print()
declared = sum(len(m.params) for c in g4catalog.CAPABILITIES for m in c.methods)
print("   %d settings declared across the catalog" % declared)
print()
print("ALL SETTABLE" if not bad else "%d did not" % bad)
raise SystemExit(1 if bad else 0)
