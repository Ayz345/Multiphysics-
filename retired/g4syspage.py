"""
g4syspage.py - the System workspace: three pages built on the canvas widgets.

    Blocks    a palette, the wiring diagram, and a property panel
    Run       solver settings, progress, and the run log
    Results   pick signals, plot them, export them

The workspace owns one System object and one Result. It lives in its own module
rather than in app.py because it is a self-contained third workspace: the Geant4
project pages and the NAA pages share a configuration, and this shares nothing
with either except the app shell and, when a live Geant4 block asks for it, the
project configuration currently open.

Runs happen on a worker thread. The engine is handed a log callback and a cancel
callback, both of which push through a queue that the GUI drains on a timer -
the same arrangement the build runner uses, and for the same reason: a run can
take minutes and the window has to stay alive.
"""

import os
import queue
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import g4blocks          # noqa: F401 - registers the general block types
import g4examples
import g4physics         # noqa: F401 - registers the domain block types
import g4sysui
import g4system
import theme

MODULE_VERSION = 1

try:
    import g4live        # noqa: F401 - registers the live Geant4 block
    LIVE_AVAILABLE = True
except Exception:        # missing Geant4 tooling must not break the workspace
    LIVE_AVAILABLE = False

INTEGRATORS = [
    ("rk45", "rk45 - adaptive, general purpose"),
    ("ros2", "ros2 - stiff (chemistry, defect kinetics)"),
    ("rk4", "rk4 - fixed step, for debugging"),
]


class SystemWorkspace:
    """Builds and drives the three System pages inside the main app window."""

    def __init__(self, app):
        self.app = app
        self.fonts = app.fonts
        self.system = g4system.System("Untitled system")
        self.result = None
        self.scenario_path = None
        self.dirty = False

        self._run_thread = None
        self._run_queue = queue.Queue()
        self._cancel = False
        self._poll_job = None
        self._param_rows = {}
        self._selected = (None, None)
        # Rebuilding the property panel destroys the very widget whose
        # focus-out triggered the rebuild, and destroying a focused widget
        # fires focus-out again. Without these two guards that is an infinite
        # loop, and it is reached by the ordinary act of editing a species list
        # and clicking somewhere else.
        self._suspend_params = False
        self._rebuild_job = None
        self._prop_holder = None
        self._wheel_bound = False

    # ==================================================================
    # Page construction
    # ==================================================================
    def pages(self):
        return [self._page_blocks(), self._page_run(), self._page_results()]

    # ---------------------------------------------------------- blocks page
    def _page_blocks(self):
        page, content = self.app._page_frame(
            "System model",
            "Wire blocks together, then run the whole thing against one clock.")

        bar = ttk.Frame(content, style="Page.TFrame")
        bar.pack(fill="x", pady=(0, 10))
        ttk.Button(bar, text="New", style="Small.TButton",
                   command=self._new).pack(side="left")
        ttk.Button(bar, text="Open", style="Small.TButton",
                   command=self._open).pack(side="left", padx=(6, 0))
        ttk.Button(bar, text="Save", style="Small.TButton",
                   command=self._save).pack(side="left", padx=(6, 0))
        ttk.Button(bar, text="Save as", style="Small.TButton",
                   command=self._save_as).pack(side="left", padx=(6, 0))
        ttk.Button(bar, text="Examples", style="Small.TButton",
                   command=self._open_examples).pack(side="left", padx=(14, 0))

        ttk.Label(bar, text="NAME", style="Field.TLabel").pack(side="left",
                                                               padx=(20, 6))
        self.name_var = tk.StringVar(value=self.system.name)
        entry = ttk.Entry(bar, textvariable=self.name_var, width=24)
        entry.pack(side="left")
        entry.bind("<FocusOut>", lambda e: self._rename_system())
        entry.bind("<Return>", lambda e: self._rename_system())

        ttk.Button(bar, text="Check", style="Small.TButton",
                   command=lambda: self._validate(verbose=True)).pack(side="right")
        ttk.Button(bar, text="Fit", style="Small.TButton",
                   command=lambda: self.canvas.fit()).pack(side="right", padx=(0, 6))
        ttk.Button(bar, text="Delete", style="Small.TButton",
                   command=lambda: self.canvas.delete_selection()).pack(
            side="right", padx=(0, 6))

        body = ttk.Frame(content, style="Page.TFrame")
        body.pack(fill="both", expand=True)

        # -- palette --
        palette = ttk.Frame(body, style="Page.TFrame", width=196)
        palette.pack(side="left", fill="y")
        palette.pack_propagate(False)
        ttk.Label(palette, text="BLOCKS", style="Field.TLabel").pack(anchor="w")
        self.palette = ttk.Treeview(palette, show="tree", selectmode="browse")
        self.palette.pack(fill="both", expand=True, pady=(4, 6))
        self.palette.bind("<Double-Button-1>", lambda e: self._add_selected())
        self.palette.bind("<<TreeviewSelect>>", self._on_palette_select)
        self.palette.bind("<Return>", lambda e: self._add_selected())
        ttk.Button(palette, text="Add block", style="Accent.TButton",
                   command=self._add_selected).pack(fill="x")
        self._fill_palette()

        theme.hairline(body, "vertical").pack(side="left", fill="y", padx=10)

        # -- properties (packed before the canvas so it keeps its width) --
        props = ttk.Frame(body, style="Page.TFrame", width=286)
        props.pack(side="right", fill="y")
        props.pack_propagate(False)
        ttk.Label(props, text="PROPERTIES", style="Field.TLabel").pack(anchor="w")
        self.prop_host = ttk.Frame(props, style="Page.TFrame")
        self.prop_host.pack(fill="both", expand=True, pady=(4, 0))

        theme.hairline(body, "vertical").pack(side="right", fill="y", padx=10)

        # -- canvas --
        centre = ttk.Frame(body, style="Page.TFrame")
        centre.pack(side="left", fill="both", expand=True)
        self.canvas = g4sysui.NodeCanvas(centre, self.fonts, self.system)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.on_select = self._on_canvas_select
        self.canvas.on_change = self._on_graph_change
        self.canvas.on_status = self._set_hint
        self.canvas.on_activate = lambda block: self.canvas.select_block(block.name)

        self.hint = ttk.Label(centre, text="", style="Muted.TLabel")
        self.hint.pack(anchor="w", pady=(6, 0))

        self._show_properties(None, None)
        return page

    def _fill_palette(self):
        self.palette.delete(*self.palette.get_children())
        self._palette_types = {}
        for category, classes in g4system.categories().items():
            parent = self.palette.insert("", "end", text=category, open=True)
            for cls in classes:
                node = self.palette.insert(parent, "end", text="   " + cls.LABEL)
                self._palette_types[node] = cls.TYPE

    def _on_palette_select(self, _event=None):
        selection = self.palette.selection()
        if not selection:
            return
        type_name = self._palette_types.get(selection[0])
        if not type_name:
            self._set_hint("")
            return
        cls = g4system.block_types()[type_name]
        self._set_hint(cls.DESCRIPTION or cls.LABEL)

    def _unique_name(self, base):
        name = base
        index = 2
        while name in self.system.blocks:
            name = f"{base}{index}"
            index += 1
        return name

    def _add_selected(self):
        selection = self.palette.selection()
        type_name = self._palette_types.get(selection[0]) if selection else None
        if not type_name:
            self._set_hint("Pick a block type first.")
            return
        cls = g4system.block_types()[type_name]
        base = "".join(ch for ch in cls.LABEL.lower().replace(" ", "_")
                       if ch.isalnum() or ch == "_") or cls.TYPE
        block = cls(self._unique_name(base))
        self.system.add(block)
        self.canvas.place_new(block)
        self._on_graph_change()
        self.canvas.select_block(block.name)

    # ------------------------------------------------------------- run page
    def _page_run(self):
        page, content = self.app._page_frame(
            "Run",
            "Choose how the clock advances, then watch it go.")

        grid = ttk.Frame(content, style="Page.TFrame")
        grid.pack(fill="x")

        self.solver_vars = {}
        rows = [
            ("t_start", "Start time", "s", "0"),
            ("t_end", "End time", "s", "100"),
            ("dt", "Macro step", "s",
             "How often signals are recorded, and how long a macro block such "
             "as Geant4 holds its inputs."),
            ("rtol", "Relative tolerance", "", "1e-6"),
            ("atol", "Absolute tolerance", "", "Below this, a value is noise."),
        ]
        ttk.Label(grid, text="INTEGRATOR", style="Field.TLabel").grid(
            row=0, column=0, sticky="w", pady=(4, 2))
        self.integrator_var = tk.StringVar()
        combo = ttk.Combobox(grid, textvariable=self.integrator_var,
                             values=[label for _, label in INTEGRATORS],
                             state="readonly", width=38)
        combo.grid(row=0, column=1, sticky="w", padx=(16, 0), pady=(4, 2))

        for index, (key, label, unit, help_text) in enumerate(rows, start=1):
            ttk.Label(grid, text=label.upper() + (f" ({unit})" if unit else ""),
                      style="Field.TLabel").grid(row=index, column=0, sticky="w",
                                                 pady=(8, 2))
            var = tk.StringVar()
            self.solver_vars[key] = var
            ttk.Entry(grid, textvariable=var, width=18, style="Data.TEntry").grid(
                row=index, column=1, sticky="w", padx=(16, 0), pady=(8, 2))
            if help_text and not help_text[0].isdigit():
                ttk.Label(grid, text=help_text, style="Muted.TLabel",
                          wraplength=430, justify="left").grid(
                    row=index, column=2, sticky="w", padx=(14, 0))

        actions = ttk.Frame(content, style="Page.TFrame")
        actions.pack(fill="x", pady=(18, 10))
        self.run_button = ttk.Button(actions, text="Run", style="Go.TButton",
                                     command=self._start_run)
        self.run_button.pack(side="left")
        self.stop_button = ttk.Button(actions, text="Stop", style="Stop.TButton",
                                      state="disabled", command=self._stop_run)
        self.stop_button.pack(side="left", padx=8)
        self.progress = ttk.Progressbar(actions, mode="determinate", length=260)
        self.progress.pack(side="left", padx=16)
        self.run_status = ttk.Label(actions, text="", style="Muted.TLabel")
        self.run_status.pack(side="left")

        self.run_log = self.app._make_log(content, height=15)
        scroll = ttk.Scrollbar(content, orient="vertical",
                               command=self.run_log.yview)
        self.run_log.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.run_log.pack(fill="both", expand=True)

        self._solver_to_form()
        return page

    # --------------------------------------------------------- results page
    def _page_results(self):
        page, content = self.app._page_frame(
            "Results", "Every signal in the system, against time.")

        body = ttk.Frame(content, style="Page.TFrame")
        body.pack(fill="both", expand=True)

        side = ttk.Frame(body, style="Page.TFrame", width=250)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        ttk.Label(side, text="SIGNALS", style="Field.TLabel").pack(anchor="w")
        self.filter_var = tk.StringVar()
        filter_entry = ttk.Entry(side, textvariable=self.filter_var)
        filter_entry.pack(fill="x", pady=(4, 6))
        filter_entry.bind("<KeyRelease>", lambda e: self._fill_signals())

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
                   command=self._export_csv).pack(fill="x", pady=(8, 0))

        theme.hairline(body, "vertical").pack(side="left", fill="y", padx=10)

        right = ttk.Frame(body, style="Page.TFrame")
        right.pack(side="left", fill="both", expand=True)
        self.plot = g4sysui.TimeSeriesPlot(right, self.fonts)
        self.plot.pack(fill="both", expand=True)
        self.result_summary = ttk.Label(right, text="No results yet.",
                                        style="Muted.TLabel", justify="left")
        self.result_summary.pack(anchor="w", pady=(8, 0))
        return page

    # ==================================================================
    # Properties panel
    # ==================================================================
    def _show_properties(self, kind, obj):
        for child in self.prop_host.winfo_children():
            child.destroy()
        self._param_rows = {}
        self._selected = (kind, obj)

        if kind == "block" and obj is not None:
            self._properties_for_block(obj)
        elif kind == "wire" and obj is not None:
            self._properties_for_wire(obj)
        else:
            ttk.Label(self.prop_host,
                      text="Nothing selected.\n\nClick a block to edit it, or a "
                           "wire to scale what it carries.",
                      style="Muted.TLabel", wraplength=260,
                      justify="left").pack(anchor="w")

    def _scrollable(self, parent):
        """A vertically scrolling frame - property panels outgrow their space."""
        holder = tk.Canvas(parent, bg=theme.PANEL, highlightthickness=0)
        bar = ttk.Scrollbar(parent, orient="vertical", command=holder.yview)
        inner = ttk.Frame(holder, style="Page.TFrame")
        inner.bind("<Configure>",
                   lambda e: holder.configure(scrollregion=holder.bbox("all")))
        window = holder.create_window((0, 0), window=inner, anchor="nw")
        holder.bind("<Configure>",
                    lambda e: holder.itemconfigure(window, width=e.width))
        holder.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        holder.pack(side="left", fill="both", expand=True)
        # One global wheel binding for the life of the workspace, aimed at
        # whichever panel is current. Binding again per rebuild would pile up a
        # new handler every time a block is selected.
        self._prop_holder = holder
        if not self._wheel_bound:
            self.app.bind_all("<MouseWheel>", self._wheel, add="+")
            self._wheel_bound = True
        return inner

    def _wheel(self, event):
        holder = self._prop_holder
        if holder is None:
            return
        try:
            widget = holder.winfo_containing(*holder.winfo_pointerxy())
        except (tk.TclError, KeyError):
            return
        while widget is not None:
            if widget is holder:
                holder.yview_scroll(-1 if event.delta > 0 else 1, "units")
                return
            widget = getattr(widget, "master", None)

    def _properties_for_block(self, block):
        inner = self._scrollable(self.prop_host)

        ttk.Label(inner, text=block.LABEL, style="Heading.TLabel").pack(
            anchor="w", pady=(0, 2))
        if block.DESCRIPTION:
            ttk.Label(inner, text=block.DESCRIPTION, style="Muted.TLabel",
                      wraplength=250, justify="left").pack(anchor="w", pady=(0, 8))

        ttk.Label(inner, text="NAME", style="Field.TLabel").pack(anchor="w")
        name_var = tk.StringVar(value=block.name)
        name_entry = ttk.Entry(inner, textvariable=name_var)
        name_entry.pack(fill="x", pady=(2, 10))
        name_entry.bind("<FocusOut>",
                        lambda e: self._rename_block(block, name_var))
        name_entry.bind("<Return>",
                        lambda e: self._rename_block(block, name_var))

        for spec in block.param_specs():
            self._param_widget(inner, block, spec)

        ports = ttk.Frame(inner, style="Page.TFrame")
        ports.pack(fill="x", pady=(12, 0))
        theme.hairline(ports).pack(fill="x", pady=(0, 6))
        for title, specs in (("Inputs", block.input_specs()),
                             ("Outputs", block.output_specs())):
            ttk.Label(ports, text=title.upper(), style="Field.TLabel").pack(anchor="w")
            if not specs:
                ttk.Label(ports, text="none", style="Muted.TLabel").pack(anchor="w")
            for spec in specs:
                text = spec.name + (f"  [{spec.unit}]" if spec.unit else "")
                ttk.Label(ports, text=text, style="Muted.TLabel").pack(anchor="w")
            ttk.Label(ports, text="").pack()

        if block.n_state():
            ttk.Label(ports, text=f"{block.n_state()} state variable(s)",
                      style="Muted.TLabel").pack(anchor="w")
        if block.is_macro():
            ttk.Label(ports,
                      text="Steps itself once per macro step, holding its inputs.",
                      style="Muted.TLabel", wraplength=250,
                      justify="left").pack(anchor="w")

    def _param_widget(self, parent, block, spec):
        row = ttk.Frame(parent, style="Page.TFrame")
        row.pack(fill="x", pady=(6, 0))
        label = spec.label + (f"  ({spec.unit})" if spec.unit else "")
        ttk.Label(row, text=label.upper(), style="Field.TLabel").pack(anchor="w")

        value = block.params.get(spec.name, spec.default)

        if spec.kind == "bool":
            var = tk.BooleanVar(value=bool(value))
            ttk.Checkbutton(row, text="", variable=var,
                            command=lambda: self._apply_param(block, spec, var)
                            ).pack(anchor="w")
            self._param_rows[spec.name] = var
        elif spec.kind == "choice":
            var = tk.StringVar(value=str(value))
            combo = ttk.Combobox(row, textvariable=var, values=spec.choices,
                                 state="readonly")
            combo.pack(fill="x", pady=(2, 0))
            combo.bind("<<ComboboxSelected>>",
                       lambda e: self._apply_param(block, spec, var))
            self._param_rows[spec.name] = var
        elif spec.kind in ("table", "species", "reactions"):
            height = 8 if spec.kind != "table" else 6
            text = tk.Text(row, height=height, wrap="none", undo=True)
            theme.style_text(text, self.fonts)
            text.insert("1.0", str(value or ""))
            text.pack(fill="x", pady=(2, 0))
            text.bind("<FocusOut>", lambda e: self._apply_text(block, spec, text))
            self._param_rows[spec.name] = text
        else:
            var = tk.StringVar(value=str(value))
            entry_row = ttk.Frame(row, style="Page.TFrame")
            entry_row.pack(fill="x", pady=(2, 0))
            entry = ttk.Entry(entry_row, textvariable=var,
                              style="Data.TEntry" if spec.kind in
                              ("float", "int") else "TEntry")
            entry.pack(side="left", fill="x", expand=True)
            entry.bind("<FocusOut>", lambda e: self._apply_param(block, spec, var))
            entry.bind("<Return>", lambda e: self._apply_param(block, spec, var))
            if spec.kind == "path":
                ttk.Button(entry_row, text="...", width=3, style="Small.TButton",
                           command=lambda: self._browse_into(block, spec, var)
                           ).pack(side="left", padx=(4, 0))
            self._param_rows[spec.name] = var

        if spec.help:
            ttk.Label(row, text=spec.help, style="Muted.TLabel", wraplength=250,
                      justify="left").pack(anchor="w", pady=(2, 0))

    def _browse_into(self, block, spec, var):
        if "dir" in spec.name:
            chosen = filedialog.askdirectory(title=spec.label)
        else:
            chosen = filedialog.askopenfilename(
                title=spec.label,
                filetypes=[("JSON", "*.json"), ("All files", "*.*")])
        if chosen:
            var.set(chosen)
            self._apply_param(block, spec, var)

    def _apply_param(self, block, spec, var):
        if self._suspend_params:
            return
        raw = var.get()
        try:
            block.set_params({spec.name: raw})
        except (ValueError, g4system.SystemError) as e:
            self._set_hint(f"{spec.label}: {e}")
            return
        self._after_param_change(block, spec)

    def _apply_text(self, block, spec, widget):
        if self._suspend_params:
            return
        try:
            text = widget.get("1.0", "end-1c")
        except tk.TclError:
            return              # the panel was rebuilt out from under it
        block.set_params({spec.name: text})
        self._after_param_change(block, spec)

    def _after_param_change(self, block, spec):
        self.dirty = True
        # A parameter can add or remove ports - species lists, input names, a
        # matrix shape. Any wire into a port that no longer exists has to go,
        # or the graph would keep a connection to nothing.
        valid_in = set(block.input_names())
        valid_out = set(block.output_names())
        dropped = [c for c in self.system.connections
                   if (c.dst == block.name and c.dst_port not in valid_in) or
                   (c.src == block.name and c.src_port not in valid_out)]
        for conn in dropped:
            self.system.connections.remove(conn)
        if dropped:
            self._set_hint(f"{len(dropped)} wire(s) removed - the ports they "
                           "used are gone after that change.")
        else:
            self._set_hint(f"{block.name}.{spec.name} updated")
        self._validate()
        self.canvas.redraw()
        # Rebuilding the panel keeps dynamic port lists honest, but it has to
        # happen after this event finishes rather than inside it.
        if dropped or spec.kind in ("species", "reactions", "text", "table"):
            self._rebuild_properties(block)

    def _rebuild_properties(self, block):
        if self._rebuild_job is not None:
            return
        self._rebuild_job = self.app.after_idle(self._do_rebuild, block.name)

    def _do_rebuild(self, name):
        self._rebuild_job = None
        block = self.system.blocks.get(name)
        if block is None:
            return
        self._suspend_params = True
        try:
            self._show_properties("block", block)
        finally:
            self._suspend_params = False

    def _rename_block(self, block, var):
        new = var.get().strip()
        if not new or new == block.name:
            var.set(block.name)
            return
        try:
            self.system.rename(block.name, new)
        except g4system.SystemError as e:
            self._set_hint(str(e))
            var.set(block.name)
            return
        self.dirty = True
        self.canvas.select_block(new)
        self._set_hint(f"renamed to {new}")

    def _properties_for_wire(self, conn):
        inner = self._scrollable(self.prop_host)
        ttk.Label(inner, text="Wire", style="Heading.TLabel").pack(anchor="w")
        ttk.Label(inner, text=f"{conn.src}.{conn.src_port}\n  to\n"
                              f"{conn.dst}.{conn.dst_port}",
                  style="Muted.TLabel", justify="left").pack(anchor="w",
                                                             pady=(2, 10))

        src = self.system.blocks.get(conn.src)
        dst = self.system.blocks.get(conn.dst)
        sp = src.output_spec(conn.src_port) if src else None
        dp = dst.input_spec(conn.dst_port) if dst else None
        if sp and dp:
            ttk.Label(inner,
                      text=f"carries {sp.quantity} [{sp.unit or '-'}]\n"
                           f"expected {dp.quantity} [{dp.unit or '-'}]",
                      style="Muted.TLabel", justify="left").pack(anchor="w",
                                                                 pady=(0, 10))

        ttk.Label(inner,
                  text="The value is scaled on the wire: out * scale + offset. "
                       "This is where a unit conversion belongs.",
                  style="Muted.TLabel", wraplength=250,
                  justify="left").pack(anchor="w", pady=(0, 8))

        for field in ("scale", "offset"):
            ttk.Label(inner, text=field.upper(), style="Field.TLabel").pack(anchor="w")
            var = tk.StringVar(value=str(getattr(conn, field)))
            entry = ttk.Entry(inner, textvariable=var, style="Data.TEntry")
            entry.pack(fill="x", pady=(2, 8))
            entry.bind("<FocusOut>",
                       lambda e, f=field, v=var: self._apply_wire(conn, f, v))
            entry.bind("<Return>",
                       lambda e, f=field, v=var: self._apply_wire(conn, f, v))

        ttk.Button(inner, text="Disconnect", style="Small.TButton",
                   command=lambda: self._disconnect(conn)).pack(fill="x",
                                                                pady=(6, 0))

    def _apply_wire(self, conn, field, var):
        try:
            setattr(conn, field, float(var.get()))
        except ValueError:
            self._set_hint(f"{field} has to be a number")
            var.set(str(getattr(conn, field)))
            return
        self.dirty = True
        self._validate()
        self.canvas.redraw()

    def _disconnect(self, conn):
        if conn in self.system.connections:
            self.system.connections.remove(conn)
        self.canvas.selection = None
        self._on_graph_change()
        self._show_properties(None, None)

    # ==================================================================
    # Graph events and validation
    # ==================================================================
    def _on_canvas_select(self, kind, obj):
        self._show_properties(kind, obj)

    def _on_graph_change(self):
        self.dirty = True
        self._validate()
        self.canvas.redraw()

    def _set_hint(self, text):
        if hasattr(self, "hint"):
            self.hint.configure(text=text)

    def _validate(self, verbose=False):
        problems = self.system.validate()
        self.canvas.set_problems(problems)
        errors = [p for p in problems if not p.startswith("WARNING")]
        warnings = [p[8:] for p in problems if p.startswith("WARNING")]
        if verbose:
            if not problems:
                self._set_hint("No problems found - the system is ready to run.")
                messagebox.showinfo(
                    "Check", "No problems found.\n\n"
                             f"{len(self.system.blocks)} blocks, "
                             f"{len(self.system.connections)} wires.")
            else:
                lines = []
                if errors:
                    lines.append("Errors - these stop a run:")
                    lines += [f"  - {e}" for e in errors]
                if warnings:
                    if lines:
                        lines.append("")
                    lines.append("Warnings - the run will go ahead:")
                    lines += [f"  - {w}" for w in warnings]
                messagebox.showwarning("Check", "\n".join(lines))
        elif errors:
            self._set_hint(errors[0])
        return errors

    # ==================================================================
    # Files
    # ==================================================================
    def _rename_system(self):
        name = self.name_var.get().strip() or "Untitled system"
        if name != self.system.name:
            self.system.name = name
            self.dirty = True

    def _confirm_discard(self):
        if not self.dirty:
            return True
        return messagebox.askyesno(
            "Unsaved changes",
            "This system has changes that are not saved. Discard them?")

    def _adopt(self, system, path=None):
        self.system = system
        self.scenario_path = path
        self.dirty = False
        self.name_var.set(system.name)
        self.canvas.show(system)
        self.canvas.fit()
        self._solver_to_form()
        self._show_properties(None, None)
        self._validate()
        if system.description:
            self.app._log_write("")
            self.app._log_write(system.name, "head")
            for line in system.description.splitlines():
                self.app._log_write("  " + line)

    def _new(self):
        if not self._confirm_discard():
            return
        self._adopt(g4system.System("Untitled system"))
        self._set_hint("New system. Add blocks from the palette.")

    def _open(self):
        if not self._confirm_discard():
            return
        path = filedialog.askopenfilename(
            title="Open a system scenario",
            filetypes=[("System scenario", "*.json"), ("All files", "*.*")])
        if not path:
            return
        try:
            system = g4system.System.load(path)
        except (OSError, ValueError, g4system.SystemError) as e:
            messagebox.showerror("Open", f"Could not open that file:\n\n{e}")
            return
        self._adopt(system, path)
        self._set_hint(f"opened {os.path.basename(path)}")

    def _save(self):
        if not self.scenario_path:
            return self._save_as()
        self._rename_system()
        try:
            self.system.save(self.scenario_path)
        except OSError as e:
            messagebox.showerror("Save", str(e))
            return
        self.dirty = False
        self._set_hint(f"saved to {self.scenario_path}")

    def _save_as(self):
        path = filedialog.asksaveasfilename(
            title="Save the system scenario", defaultextension=".json",
            initialfile=(self.system.name.replace(" ", "_") + ".json"),
            filetypes=[("System scenario", "*.json")])
        if not path:
            return
        self.scenario_path = path
        self._save()

    def _open_examples(self):
        if not self._confirm_discard():
            return
        ExampleDialog(self.app, self)

    def load_example(self, key):
        try:
            system = g4examples.build(key)
        except Exception as e:
            messagebox.showerror("Examples", f"Could not build that example:\n\n{e}")
            return
        self._adopt(system)
        self._set_hint(f"{system.name} loaded - see the log for what it models.")

    # ==================================================================
    # Running
    # ==================================================================
    def _solver_to_form(self):
        solver = self.system.solver
        for key, var in self.solver_vars.items():
            var.set(f"{solver.get(key, 0):g}")
        current = solver.get("integrator", "rk45")
        for key, label in INTEGRATORS:
            if key == current:
                self.integrator_var.set(label)
                break

    def _form_to_solver(self):
        solver = self.system.solver
        for key, var in self.solver_vars.items():
            try:
                solver[key] = float(var.get())
            except ValueError:
                raise g4system.SystemError(
                    f"{key} is not a number: {var.get()!r}")
        label = self.integrator_var.get()
        for key, text in INTEGRATORS:
            if text == label:
                solver["integrator"] = key
                break

    def _start_run(self):
        if self._run_thread and self._run_thread.is_alive():
            return
        try:
            self._form_to_solver()
        except g4system.SystemError as e:
            messagebox.showerror("Run", str(e))
            return

        errors = self._validate()
        if errors:
            messagebox.showerror(
                "Run", "This system cannot run yet:\n\n" +
                       "\n".join(f"  - {e}" for e in errors))
            return

        # A live Geant4 block with no saved configuration uses whatever is open
        # on the Geant4 project pages, so the two workspaces stay in step.
        for block in self.system.blocks.values():
            if getattr(block, "TYPE", "") == "geant4_live" and \
                    not (block.p("config_path") or "").strip():
                block.runtime_config = self.app.config_data

        self.result = None
        self._cancel = False
        self.progress.configure(value=0, maximum=100)
        self.run_button.configure(state="disabled")
        self.stop_button.configure(state="normal")
        self.run_status.configure(text="running")
        self.app._log_write("")
        self.app._log_write("=" * 72)
        self.app._log_write(f"Running {self.system.name}", "head")
        solver = self.system.solver
        self.app._log_write(
            f"  {solver['integrator']}, t = {solver['t_start']:g} to "
            f"{solver['t_end']:g} s, macro step {solver['dt']:g} s")

        workdir = (os.path.dirname(self.scenario_path) if self.scenario_path
                   else os.path.dirname(os.path.abspath(__file__)))
        self._run_thread = threading.Thread(
            target=self._run_worker, args=(workdir,), daemon=True)
        self._run_thread.start()
        self._poll_run()

    def _run_worker(self, workdir):
        try:
            result = self.system.run(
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

    def _poll_run(self):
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
                    self._run_finished(payload)
                elif kind == "error":
                    self._run_failed(payload)
        except queue.Empty:
            pass
        if (self._run_thread and self._run_thread.is_alive()) or \
                not self._run_queue.empty():
            self._poll_job = self.app.after(80, self._poll_run)
        else:
            self._poll_job = None

    def _run_finished(self, result):
        self.result = result
        self.run_button.configure(state="normal")
        self.stop_button.configure(state="disabled")
        self.progress.configure(value=100)
        self.run_status.configure(
            text="cancelled" if result.cancelled else "finished")
        for line in result.summary():
            self.app._log_write("  " + line)
        for message in result.messages:
            self.app._log_write("  " + message, "warn")
        self.app._log_write("=== Done ===" if not result.cancelled
                            else "Stopped.", None)
        self._fill_signals(select_default=True)
        self.result_summary.configure(text="   ".join(result.summary()))

    def _run_failed(self, message):
        self.run_button.configure(state="normal")
        self.stop_button.configure(state="disabled")
        self.run_status.configure(text="failed")
        self.app._log_write(message, "err")
        messagebox.showerror("Run", message)

    # ==================================================================
    # Results
    # ==================================================================
    def _fill_signals(self, select_default=False):
        if not hasattr(self, "signal_list"):
            return
        previous = [self.signal_list.get(i) for i in self.signal_list.curselection()]
        self.signal_list.delete(0, "end")
        if not self.result:
            return
        needle = self.filter_var.get().strip().lower()
        names = [n for n in self.result.names
                 if not needle or needle in n.lower()]
        for name in names:
            self.signal_list.insert("end", name)

        wanted = previous
        if select_default and not previous:
            # Default to the outputs of blocks nothing else consumes: the end of
            # a chain is almost always what the model was built to find out.
            sinks = set(self.system.blocks) - {c.src for c in
                                               self.system.connections}
            wanted = [n for n in names
                      if n.split(".")[0].split(":")[0] in sinks][:4] or names[:3]
        for index, name in enumerate(names):
            if name in wanted:
                self.signal_list.selection_set(index)
        self._update_plot()

    def _update_plot(self):
        if not hasattr(self, "plot"):
            return
        names = [self.signal_list.get(i) for i in self.signal_list.curselection()]
        self.plot.show(self.result, names, log_y=self.log_var.get(),
                       normalise=self.norm_var.get())

    def _export_csv(self):
        if not self.result:
            messagebox.showinfo("Export", "Run the system first.")
            return
        names = [self.signal_list.get(i) for i in self.signal_list.curselection()]
        path = filedialog.asksaveasfilename(
            title="Export results", defaultextension=".csv",
            initialfile=self.system.name.replace(" ", "_") + ".csv",
            filetypes=[("CSV", "*.csv")])
        if not path:
            return
        try:
            self.result.write_csv(path, names or None)
        except OSError as e:
            messagebox.showerror("Export", str(e))
            return
        self.app._log_write(f"Wrote {path}", "ok")
        messagebox.showinfo("Export",
                            f"Wrote {len(names) or len(self.result.names)} "
                            f"signal(s) to\n{path}")

    # ==================================================================
    def is_running(self):
        return bool(self._run_thread and self._run_thread.is_alive())

    def cancel(self):
        self._cancel = True


class ExampleDialog(tk.Toplevel):
    """Pick one of the worked scenarios."""

    def __init__(self, parent, workspace):
        super().__init__(parent)
        self.title("Example systems")
        self.resizable(False, False)
        theme.style_dialog(self)
        self.workspace = workspace
        self.grab_set()

        ttk.Label(self, text="Worked scenarios", style="Heading.TLabel").grid(
            row=0, column=0, sticky="w", padx=14, pady=(14, 2))
        ttk.Label(self,
                  text="Starting points with defensible numbers, not validated "
                       "models. Open one, run it, then take it apart.",
                  style="Muted.TLabel", wraplength=430,
                  justify="left").grid(row=1, column=0, sticky="w", padx=14)

        self.tree = ttk.Treeview(self, columns=("what",), show="tree headings",
                                 height=len(g4examples.EXAMPLES), selectmode="browse")
        self.tree.heading("#0", text="Scenario")
        self.tree.heading("what", text="What it models")
        self.tree.column("#0", width=250)
        self.tree.column("what", width=340)
        self.tree.grid(row=2, column=0, padx=14, pady=12)
        self._keys = {}
        for key, label, description in g4examples.EXAMPLES:
            if key == "beam_heating" and not LIVE_AVAILABLE:
                continue
            node = self.tree.insert("", "end", text=label, values=(description,))
            self._keys[node] = key
        self.tree.bind("<Double-Button-1>", lambda e: self._choose())

        buttons = ttk.Frame(self)
        buttons.grid(row=3, column=0, pady=(0, 12))
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="left",
                                                                     padx=6)
        ttk.Button(buttons, text="Open", style="Accent.TButton",
                   command=self._choose).pack(side="left", padx=6)

    def _choose(self):
        selection = self.tree.selection()
        if not selection:
            return
        key = self._keys.get(selection[0])
        self.destroy()
        if key:
            self.workspace.load_example(key)
