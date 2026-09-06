"""
g4spatialpage_sim_pages.py - the simulation half of the System workspace,
lifted out while it is unfinished.

These are the Process, Run and Results pages exactly as they were, kept as a
mixin so they can go back without being rewritten. Nothing imports this file;
it is not wired into the app.

To put them back:

    1. Copy the helpers below (INTEGRATORS, BEAM_MODES, HEAT_RAMP, ramp_colour,
       _pairs_to_text, _text_to_pairs) back into g4spatialpage.py.
    2. Make the workspace inherit the mixin:

           class SpatialWorkspace(SimulationPagesMixin):

       or paste the methods straight back into the class.
    3. Restore the imports these need: `queue`, `threading`, `g4sysui`.
    4. Put back the __init__ fields: self.result, self._run_thread,
       self._run_queue, self._cancel, self._poll_job, self._suspend.
    5. Add the pages to pages() and to SECTIONS in app.py:

           ("Process", "Reactions, yields, source"),
           ("Run",     "Solver, clock, progress"),
           ("Results", "Histories and maps"),

    6. Restore the Save/Open buttons to the Run page if you want them there
       rather than on Geometry, and give _save back its _read_process() and
       _form_to_solver() calls.
    7. _draw_geometry was simplified when these came out - it no longer takes
       field_values/label and no longer tints by a field. The version the
       Results page needs is kept at the bottom of this file.

What still works underneath, untouched: g4regions.SystemSpec.build() assembles
a runnable model, g4system runs it, and g4field couples Geant4 per region. Only
the user interface for driving them was removed.
"""

import os
import queue
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import g4mesh
import g4molecule
import g4regions
import g4sysui
import g4system
import theme

MODULE_VERSION = 1


INTEGRATORS = [
    ("ros2", "ros2 - stiff (chemistry, defect kinetics)"),
    ("rk45", "rk45 - adaptive, general purpose"),
    ("rk4", "rk4 - fixed step, for debugging"),
]

BEAM_MODES = [
    ("off", "No radiation - chemistry and heat only"),
    ("constant", "A dose rate I state, per region"),
    ("geant4", "Geant4 transport, run every macro step"),
]

# Blue through red, for tinting regions by a field value.
HEAT_RAMP = ["#2E4A6B", "#3C7FA8", "#59B0A8", "#9CC96B", "#E8C33F",
             "#EE8C3C", "#DC4B3E"]


def ramp_colour(fraction):
    """A colour from the ramp, as an 'r g b a' string for the preview."""
    if fraction != fraction:                       # NaN
        return "0.4 0.4 0.4 0.35"
    fraction = min(max(fraction, 0.0), 1.0)
    position = fraction * (len(HEAT_RAMP) - 1)
    low = int(position)
    high = min(low + 1, len(HEAT_RAMP) - 1)
    blend = position - low

    def channel(index, offset):
        return int(HEAT_RAMP[index][offset:offset + 2], 16) / 255.0

    r = channel(low, 1) + blend * (channel(high, 1) - channel(low, 1))
    g = channel(low, 3) + blend * (channel(high, 3) - channel(low, 3))
    b = channel(low, 5) + blend * (channel(high, 5) - channel(low, 5))
    return f"{r:.3f} {g:.3f} {b:.3f} 0.75"


class SimulationPagesMixin:
    """The Process, Run and Results pages, ready to be mixed back in."""

    # ==================================================================
    # Process
    # ==================================================================
    def _page_process(self):
        page, content = self.app._page_frame(
            "Process",
            "What the molecules do to each other, and what the radiation does "
            "to them.")

        columns = ttk.Frame(content, style="Page.TFrame")
        columns.pack(fill="both", expand=True)

        left = ttk.Frame(columns, style="Page.TFrame")
        left.pack(side="left", fill="both", expand=True)

        ttk.Label(left, text="REACTIONS", style="Field.TLabel").pack(anchor="w")
        ttk.Label(left, text="One elementary step per line, over the molecules in "
                             "your regions. 'A + B -> C ; k=1e3', '<=>' with kf "
                             "and kr for reversible, or 'A=... Ea=...' in kJ/mol "
                             "for an Arrhenius rate.",
                  style="Muted.TLabel", wraplength=460,
                  justify="left").pack(anchor="w", pady=(0, 4))
        self.reactions_text = tk.Text(left, height=13, wrap="none", undo=True)
        theme.style_text(self.reactions_text, self.fonts)
        self.reactions_text.insert("1.0", self.spec.reactions)
        self.reactions_text.pack(fill="both", expand=True)
        self.reactions_text.bind("<FocusOut>", lambda e: self._read_process())

        ttk.Label(left, text="TRANSIENT SPECIES", style="Field.TLabel").pack(
            anchor="w", pady=(10, 0))
        ttk.Label(left, text="Species that only ever exist mid-reaction - "
                             "radicals, ions - and so are in no mixture. Space "
                             "separated.",
                  style="Muted.TLabel", wraplength=460,
                  justify="left").pack(anchor="w")
        self.transients_var = tk.StringVar(value=" ".join(self.spec.transients))
        entry = ttk.Entry(left, textvariable=self.transients_var)
        entry.pack(fill="x", pady=(2, 0))
        entry.bind("<FocusOut>", lambda e: self._read_process())

        theme.hairline(columns, "vertical").pack(side="left", fill="y", padx=12)

        right = ttk.Frame(columns, style="Page.TFrame", width=420)
        right.pack(side="right", fill="both")
        right.pack_propagate(False)

        ttk.Label(right, text="RADIOLYSIS YIELDS", style="Field.TLabel").pack(
            anchor="w")
        ttk.Label(right, text="'species = G' per line, in molecules per 100 eV. "
                             "Dose creates them at G x dose rate x mass. Use a "
                             "negative G for a molecule being destroyed.",
                  style="Muted.TLabel", wraplength=400,
                  justify="left").pack(anchor="w", pady=(0, 4))
        self.g_text = tk.Text(right, height=7, wrap="none", undo=True)
        theme.style_text(self.g_text, self.fonts)
        self.g_text.insert("1.0", _pairs_to_text(self.spec.g_values))
        self.g_text.pack(fill="x")
        self.g_text.bind("<FocusOut>", lambda e: self._read_process())

        ttk.Label(right, text="DIFFUSION", style="Field.TLabel").pack(
            anchor="w", pady=(10, 0))
        ttk.Label(right, text="'species = D' per line, in m2/s, for species that "
                             "cross between touching regions. Anything not "
                             "listed stays put.",
                  style="Muted.TLabel", wraplength=400,
                  justify="left").pack(anchor="w", pady=(0, 4))
        self.diff_text = tk.Text(right, height=6, wrap="none", undo=True)
        theme.style_text(self.diff_text, self.fonts)
        self.diff_text.insert("1.0", _pairs_to_text(self.spec.diffusivity))
        self.diff_text.pack(fill="x")
        self.diff_text.bind("<FocusOut>", lambda e: self._read_process())

        toggles = ttk.Frame(right, style="Page.TFrame")
        toggles.pack(fill="x", pady=(10, 0))
        self.conduction_var = tk.BooleanVar(value=self.spec.conduction)
        self.diffusion_var = tk.BooleanVar(value=self.spec.diffusion)
        ttk.Checkbutton(toggles, text="Heat conduction between touching regions",
                        variable=self.conduction_var,
                        command=self._read_process).pack(anchor="w")
        ttk.Checkbutton(toggles, text="Species diffusion between touching regions",
                        variable=self.diffusion_var,
                        command=self._read_process).pack(anchor="w")

        ttk.Label(right, text="RADIATION SOURCE", style="Field.TLabel").pack(
            anchor="w", pady=(12, 0))
        self.beam_var = tk.StringVar()
        combo = ttk.Combobox(right, textvariable=self.beam_var,
                             values=[label for _, label in BEAM_MODES],
                             state="readonly")
        combo.pack(fill="x", pady=(2, 6))
        combo.bind("<<ComboboxSelected>>", lambda e: self._beam_mode_changed())

        self.beam_host = ttk.Frame(right, style="Page.TFrame")
        self.beam_host.pack(fill="both", expand=True)

        for key, label in BEAM_MODES:
            if key == self.spec.beam.get("mode", "off"):
                self.beam_var.set(label)
        self._build_beam_fields()
        return page

    def _beam_mode_changed(self):
        label = self.beam_var.get()
        for key, text in BEAM_MODES:
            if text == label:
                self.spec.beam["mode"] = key
        self._build_beam_fields()

    def _build_beam_fields(self):
        for child in self.beam_host.winfo_children():
            child.destroy()
        self.beam_vars = {}
        mode = self.spec.beam.get("mode", "off")

        if mode == "off":
            ttk.Label(self.beam_host,
                      text="Nothing is irradiating anything. Chemistry, heat and "
                           "diffusion still run.",
                      style="Muted.TLabel", wraplength=400,
                      justify="left").pack(anchor="w")
            return

        if mode == "constant":
            ttk.Label(self.beam_host,
                      text="'region = Gy/s' per line. A region not listed gets "
                           "the default below.",
                      style="Muted.TLabel", wraplength=400,
                      justify="left").pack(anchor="w")
            self.dose_text = tk.Text(self.beam_host, height=5, wrap="none")
            theme.style_text(self.dose_text, self.fonts)
            self.dose_text.insert("1.0",
                                  _pairs_to_text(self.spec.beam["region_doses"]))
            self.dose_text.pack(fill="x", pady=(2, 6))
            self.dose_text.bind("<FocusOut>", lambda e: self._read_process())
            fields = [("dose_rate", "Default dose rate (Gy/s)"),
                      ("niel_fraction", "NIEL fraction")]
        else:
            ttk.Label(self.beam_host,
                      text="Geant4 runs once per macro step on this geometry, "
                           "with each region's material built from its mixture, "
                           "and reports the energy that landed in each one. The "
                           "first step compiles the project.",
                      style="Muted.TLabel", wraplength=400,
                      justify="left").pack(anchor="w", pady=(0, 6))
            fields = [("events_per_step", "Events per step"),
                      ("energy_MeV", "Beam energy (MeV)"),
                      ("rate", "Beam rate (particles/s)"),
                      ("particle", "Particle (blank keeps the project's)"),
                      ("niel_fraction", "NIEL fraction"),
                      ("workdir", "Build folder (blank = beside the model)")]

        grid = ttk.Frame(self.beam_host, style="Page.TFrame")
        grid.pack(fill="x")
        for row, (key, label) in enumerate(fields):
            ttk.Label(grid, text=label, style="Muted.TLabel").grid(
                row=row, column=0, sticky="w", pady=2)
            var = tk.StringVar(value=str(self.spec.beam.get(key, "")))
            self.beam_vars[key] = var
            entry = ttk.Entry(grid, textvariable=var, width=18,
                              style="Data.TEntry")
            entry.grid(row=row, column=1, sticky="w", padx=(10, 0), pady=2)
            entry.bind("<FocusOut>", lambda e: self._read_process())

        if mode == "geant4":
            ttk.Label(self.beam_host,
                      text="NIEL fraction defaults to zero on purpose. Geant4 "
                           "reports total deposition, nearly all of it "
                           "ionisation; treating that as displacement damage "
                           "overstates lattice damage enormously. Supply a value "
                           "from a NIEL table for your beam.",
                      style="Muted.TLabel", wraplength=400,
                      justify="left").pack(anchor="w", pady=(8, 0))

    def _read_process(self):
        """Pull every field on the Process page back into the spec."""
        if self._suspend:
            return
        try:
            self.spec.reactions = self.reactions_text.get("1.0", "end-1c")
            self.spec.transients = self.transients_var.get().replace(",", " ").split()
            self.spec.g_values = _text_to_pairs(self.g_text.get("1.0", "end-1c"))
            self.spec.diffusivity = _text_to_pairs(
                self.diff_text.get("1.0", "end-1c"))
            self.spec.conduction = self.conduction_var.get()
            self.spec.diffusion = self.diffusion_var.get()
            for key, var in getattr(self, "beam_vars", {}).items():
                raw = var.get().strip()
                if key in ("particle", "workdir"):
                    self.spec.beam[key] = raw
                elif key == "events_per_step":
                    self.spec.beam[key] = int(float(raw or 1000))
                else:
                    self.spec.beam[key] = float(raw or 0.0)
            if hasattr(self, "dose_text"):
                self.spec.beam["region_doses"] = _text_to_pairs(
                    self.dose_text.get("1.0", "end-1c"))
        except (ValueError, tk.TclError) as e:
            self._status(f"that value did not read as a number: {e}")

    # ==================================================================
    # Run
    # ==================================================================
    def _page_run(self):
        page, content = self.app._page_frame(
            "Run", "Advance the whole system: transport, chemistry, heat and "
                   "damage, on one clock.")

        bar = ttk.Frame(content, style="Page.TFrame")
        bar.pack(fill="x", pady=(0, 8))
        ttk.Button(bar, text="Open model", style="Small.TButton",
                   command=self._open).pack(side="left")
        ttk.Button(bar, text="Save model", style="Small.TButton",
                   command=self._save).pack(side="left", padx=(6, 0))
        ttk.Button(bar, text="Save as", style="Small.TButton",
                   command=self._save_as).pack(side="left", padx=(6, 0))
        ttk.Button(bar, text="Check", style="Small.TButton",
                   command=lambda: self._check(verbose=True)).pack(side="left",
                                                                   padx=(14, 0))

        grid = ttk.Frame(content, style="Page.TFrame")
        grid.pack(fill="x")
        ttk.Label(grid, text="INTEGRATOR", style="Field.TLabel").grid(
            row=0, column=0, sticky="w", pady=(4, 2))
        self.integrator_var = tk.StringVar()
        ttk.Combobox(grid, textvariable=self.integrator_var,
                     values=[label for _, label in INTEGRATORS],
                     state="readonly", width=40).grid(
            row=0, column=1, sticky="w", padx=(16, 0), pady=(4, 2))
        ttk.Label(grid, text="Chemistry is stiff by nature - start with ros2.",
                  style="Muted.TLabel").grid(row=0, column=2, sticky="w",
                                             padx=(14, 0))

        self.solver_vars = {}
        rows = [("t_start", "Start time (s)", ""),
                ("t_end", "End time (s)", ""),
                ("dt", "Macro step (s)",
                 "How often results are recorded, and how long Geant4 holds a "
                 "result before running again."),
                ("rtol", "Relative tolerance", ""),
                ("atol", "Absolute tolerance",
                 "Below this an amount counts as zero. Set it well under your "
                 "smallest meaningful concentration.")]
        for index, (key, label, note) in enumerate(rows, start=1):
            ttk.Label(grid, text=label.upper(), style="Field.TLabel").grid(
                row=index, column=0, sticky="w", pady=(8, 2))
            var = tk.StringVar()
            self.solver_vars[key] = var
            ttk.Entry(grid, textvariable=var, width=18,
                      style="Data.TEntry").grid(row=index, column=1, sticky="w",
                                                padx=(16, 0), pady=(8, 2))
            if note:
                ttk.Label(grid, text=note, style="Muted.TLabel", wraplength=430,
                          justify="left").grid(row=index, column=2, sticky="w",
                                               padx=(14, 0))

        actions = ttk.Frame(content, style="Page.TFrame")
        actions.pack(fill="x", pady=(16, 10))
        self.run_button = ttk.Button(actions, text="Run", style="Go.TButton",
                                     command=self._start_run)
        self.run_button.pack(side="left")
        self.stop_button = ttk.Button(actions, text="Stop", style="Stop.TButton",
                                      state="disabled", command=self._stop_run)
        self.stop_button.pack(side="left", padx=8)
        self.progress = ttk.Progressbar(actions, mode="determinate", length=250)
        self.progress.pack(side="left", padx=16)
        self.run_status = ttk.Label(actions, text="", style="Muted.TLabel")
        self.run_status.pack(side="left")

        self.run_log = self.app._make_log(content, height=13)
        scroll = ttk.Scrollbar(content, orient="vertical",
                               command=self.run_log.yview)
        self.run_log.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.run_log.pack(fill="both", expand=True)

        self._solver_to_form()
        return page

    def _solver_to_form(self):
        for key, var in self.solver_vars.items():
            var.set(f"{self.spec.solver.get(key, 0):g}")
        for key, label in INTEGRATORS:
            if key == self.spec.solver.get("integrator", "ros2"):
                self.integrator_var.set(label)

    def _form_to_solver(self):
        for key, var in self.solver_vars.items():
            self.spec.solver[key] = float(var.get())
        for key, label in INTEGRATORS:
            if label == self.integrator_var.get():
                self.spec.solver["integrator"] = key

    def _check(self, verbose=False):
        self._read_process()
        problems = self.spec.problems()
        if verbose:
            if problems:
                messagebox.showwarning(
                    "Check", "This model cannot run yet:\n\n" +
                             "\n".join(f"  - {p}" for p in problems))
            else:
                messagebox.showinfo("Check", "Ready to run.\n\n" +
                                    self.spec.describe())
        return problems

    def _start_run(self):
        if self.is_running():
            return
        self._read_process()
        try:
            self._form_to_solver()
        except ValueError as e:
            messagebox.showerror("Run", f"A solver setting is not a number: {e}")
            return
        problems = self._check()
        if problems:
            messagebox.showerror("Run", "This model cannot run yet:\n\n" +
                                 "\n".join(f"  - {p}" for p in problems))
            return

        self.result = None
        self._cancel = False
        self.progress.configure(value=0, maximum=100)
        self.run_button.configure(state="disabled")
        self.stop_button.configure(state="normal")
        self.run_status.configure(text="running")
        self.app._log_write("")
        self.app._log_write("=" * 72)
        self.app._log_write(f"Evolving {self.spec.describe()}", "head")
        solver = self.spec.solver
        self.app._log_write(
            f"  {solver['integrator']}, t = {solver['t_start']:g} to "
            f"{solver['t_end']:g} s, macro step {solver['dt']:g} s, "
            f"source: {self.spec.beam.get('mode')}")

        workdir = (os.path.dirname(self.path) if self.path
                   else os.path.dirname(os.path.abspath(__file__)))
        self._run_thread = threading.Thread(target=self._worker, args=(workdir,),
                                            daemon=True)
        self._run_thread.start()
        self._poll()

    def _worker(self, workdir):
        try:
            model = self.spec.build(runtime_config=self.app.config_data)
            result = model.run(
                log=lambda m: self._run_queue.put(("log", m)),
                cancel=lambda: self._cancel,
                on_step=lambda t, frac: self._run_queue.put(("progress", frac)),
                workdir=workdir)
            self._run_queue.put(("done", result))
        except Exception as e:
            self._run_queue.put(("error", f"{type(e).__name__}: {e}"))

    def _stop_run(self):
        self._cancel = True
        self.run_status.configure(text="stopping")
        self.app._log_write("Stopping after the current step.", "warn")

    def _poll(self):
        drained = 0
        try:
            while drained < 300:
                kind, payload = self._run_queue.get_nowait()
                drained += 1
                if kind == "log":
                    self.app._log_write(payload)
                elif kind == "progress":
                    self.progress.configure(value=payload * 100)
                elif kind == "done":
                    self._finished(payload)
                elif kind == "error":
                    self._failed(payload)
        except queue.Empty:
            pass
        if self.is_running() or not self._run_queue.empty():
            self._poll_job = self.app.after(80, self._poll)
        else:
            self._poll_job = None

    def _finished(self, result):
        self.result = result
        self.run_button.configure(state="normal")
        self.stop_button.configure(state="disabled")
        self.progress.configure(value=100)
        self.run_status.configure(text="cancelled" if result.cancelled
                                  else "finished")
        for line in result.summary():
            self.app._log_write("  " + line)
        for message in result.messages:
            self.app._log_write("  " + message, "warn")
        self.app._log_write("=== Done ===" if not result.cancelled else "Stopped.")
        self._fill_signals(default=True)

    def _failed(self, message):
        self.run_button.configure(state="normal")
        self.stop_button.configure(state="disabled")
        self.run_status.configure(text="failed")
        self.app._log_write(message, "err")
        messagebox.showerror("Run", message)

    # ==================================================================
    # Results
    # ==================================================================
    def _page_results(self):
        page, content = self.app._page_frame(
            "Results", "What every region did, and where.")

        body = ttk.Frame(content, style="Page.TFrame")
        body.pack(fill="both", expand=True)

        side = ttk.Frame(body, style="Page.TFrame", width=260)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        ttk.Label(side, text="SIGNALS", style="Field.TLabel").pack(anchor="w")
        self.filter_var = tk.StringVar()
        entry = ttk.Entry(side, textvariable=self.filter_var)
        entry.pack(fill="x", pady=(4, 6))
        entry.bind("<KeyRelease>", lambda e: self._fill_signals())
        self.signal_list = tk.Listbox(side, selectmode="extended",
                                      exportselection=False)
        theme.style_listbox(self.signal_list)
        self.signal_list.pack(fill="both", expand=True)
        self.signal_list.bind("<<ListboxSelect>>", lambda e: self._update_plot())

        options = ttk.Frame(side, style="Page.TFrame")
        options.pack(fill="x", pady=(8, 0))
        self.log_var = tk.BooleanVar(value=False)
        self.norm_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(options, text="Log scale", variable=self.log_var,
                        command=self._update_plot).pack(anchor="w")
        ttk.Checkbutton(options, text="Scale each to its own range",
                        variable=self.norm_var,
                        command=self._update_plot).pack(anchor="w")
        ttk.Button(side, text="Export CSV", style="Small.TButton",
                   command=self._export).pack(fill="x", pady=(8, 0))

        theme.hairline(body, "vertical").pack(side="left", fill="y", padx=10)

        right = ttk.Frame(body, style="Page.TFrame")
        right.pack(side="left", fill="both", expand=True)
        self.plot = g4sysui.TimeSeriesPlot(right, self.fonts, height=300)
        self.plot.pack(fill="both", expand=True)

        theme.hairline(right).pack(fill="x", pady=8)

        spatial = ttk.Frame(right, style="Page.TFrame")
        spatial.pack(fill="both", expand=True)
        controls = ttk.Frame(spatial, style="Page.TFrame")
        controls.pack(fill="x")
        ttk.Label(controls, text="GEOMETRY, TINTED BY", style="Field.TLabel").pack(
            side="left")
        self.field_var = tk.StringVar(value="T")
        self.field_combo = ttk.Combobox(controls, textvariable=self.field_var,
                                        state="readonly", width=16)
        self.field_combo.pack(side="left", padx=(8, 12))
        self.field_combo.bind("<<ComboboxSelected>>", lambda e: self._update_map())
        self.time_var = tk.DoubleVar(value=1.0)
        self.time_scale = ttk.Scale(controls, from_=0.0, to=1.0, value=1.0,
                                    variable=self.time_var,
                                    command=lambda v: self._update_map())
        self.time_scale.pack(side="left", fill="x", expand=True)
        self.field_scale = ttk.Label(controls, text="", style="Muted.TLabel")
        self.field_scale.pack(side="left", padx=(12, 0))

        self.result_preview = g4preview.GeometryPreview(spatial, self.fonts,
                                                        height=220)
        self.result_preview.pack(fill="both", expand=True, pady=(6, 0))
        self.map_label = ttk.Label(spatial, text="Run the model to see this.",
                                   style="Muted.TLabel")
        self.map_label.pack(anchor="w", pady=(6, 0))
        return page

    def _fill_signals(self, default=False):
        if not hasattr(self, "signal_list"):
            return
        previous = [self.signal_list.get(i)
                    for i in self.signal_list.curselection()]
        self.signal_list.delete(0, "end")
        if not self.result:
            return
        needle = self.filter_var.get().strip().lower()
        names = [n for n in self.result.names
                 if n.startswith("regions.") and (not needle or needle in n.lower())]
        for name in names:
            self.signal_list.insert("end", name)

        wanted = previous
        if default and not previous:
            wanted = [n for n in names if n.endswith(".T")][:4] or names[:3]
        for index, name in enumerate(names):
            if name in wanted:
                self.signal_list.selection_set(index)

        fields = []
        for name in self.result.names:
            if name.startswith("regions.") and "." in name[8:]:
                field = name.split(".", 2)[2]
                if field not in fields:
                    fields.append(field)
        self.field_combo.configure(values=fields)
        if fields and self.field_var.get() not in fields:
            self.field_var.set(fields[0])
        self._update_plot()
        self._update_map()

    def _update_plot(self):
        if not hasattr(self, "plot"):
            return
        names = [self.signal_list.get(i) for i in self.signal_list.curselection()]
        self.plot.show(self.result, names, log_y=self.log_var.get(),
                       normalise=self.norm_var.get())

    def _update_map(self):
        if not self.result or not self.result.t:
            return
        field = self.field_var.get()
        if not field:
            return
        fraction = min(max(self.time_var.get(), 0.0), 1.0)
        t0, t1 = self.result.t[0], self.result.t[-1]
        moment = t0 + fraction * (t1 - t0)
        values = {}
        for region in self.spec.active_regions():
            key = f"regions.{region.name}.{field}"
            if key in self.result.data:
                values[region.name] = self.result.at(key, moment)
        if not values:
            return
        self._draw_geometry(values, f"{field} at t = {moment:.4g} s")
        self.map_label.configure(
            text="   ".join(f"{name} {value:.4g}"
                            for name, value in sorted(values.items())))

    def _export(self):
        if not self.result:
            messagebox.showinfo("Export", "Run the model first.")
            return
        names = [self.signal_list.get(i) for i in self.signal_list.curselection()]
        path = filedialog.asksaveasfilename(
            title="Export results", defaultextension=".csv",
            initialfile="system_results.csv", filetypes=[("CSV", "*.csv")])
        if not path:
            return
        self.result.write_csv(path, names or None)
        self.app._log_write(f"Wrote {path}", "ok")


    def _reload_forms(self):
        self.reactions_text.delete("1.0", "end")
        self.reactions_text.insert("1.0", self.spec.reactions)
        self.transients_var.set(" ".join(self.spec.transients))
        self.g_text.delete("1.0", "end")
        self.g_text.insert("1.0", _pairs_to_text(self.spec.g_values))
        self.diff_text.delete("1.0", "end")
        self.diff_text.insert("1.0", _pairs_to_text(self.spec.diffusivity))
        self.conduction_var.set(self.spec.conduction)
        self.diffusion_var.set(self.spec.diffusion)
        for key, label in BEAM_MODES:
            if key == self.spec.beam.get("mode", "off"):
                self.beam_var.set(label)
        self._build_beam_fields()
        self._solver_to_form()
        self._refresh_molecules()
        self._refresh_regions()



def _pairs_to_text(mapping):
    return "\n".join(f"{k} = {v:g}" for k, v in sorted(mapping.items()))


def _text_to_pairs(text):
    out = {}
    for raw in (text or "").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        name, _, value = line.partition("=")
        name = name.strip()
        if not name:
            continue
        try:
            out[name] = float(value)
        except ValueError:
            continue
    return out


#


# ---------------------------------------------------------------------------
# The field-tinting version of _draw_geometry, which the Results page needs.
# The live one in g4spatialpage.py only distinguishes filled bodies from empty
# ones; this one colours them by a value.
# ---------------------------------------------------------------------------

    def _draw_geometry(self, field_values=None, label=""):
        """
        The geometry, tinted by a field when there is one to show.

        The preview takes its colours from the configuration, so a copy is made
        with each region's colour replaced. That keeps the spatial view honest -
        it is the same geometry, drawn by the same code, as the Geometry page.
        """
        if not hasattr(self, "geo_preview"):
            return
        import copy
        config = copy.deepcopy(self.spec.config)
        if field_values:
            finite = [v for v in field_values.values() if v == v]
            low = min(finite) if finite else 0.0
            high = max(finite) if finite else 1.0
            span = (high - low) or 1.0
            for volume in config.get("volumes", []):
                value = field_values.get(volume["name"])
                volume["color"] = ("0.30 0.34 0.40 0.18" if value is None
                                   else ramp_colour((value - low) / span))
            if hasattr(self, "field_scale"):
                self.field_scale.configure(
                    text=f"{label}   {low:.4g} to {high:.4g}")
        else:
            for volume in config.get("volumes", []):
                region = self.spec.regions.get(volume["name"])
                if region is None or not region.mixture:
                    volume["color"] = "0.30 0.34 0.40 0.18"
        self.geo_preview.show(config)
        if hasattr(self, "result_preview"):
            self.result_preview.show(config)
