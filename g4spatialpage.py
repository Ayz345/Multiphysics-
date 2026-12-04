"""
g4spatialpage.py - the System workspace: matter in the geometry.

Two pages so far:

    Molecules   what substances exist, and what mixtures they make
    Geometry    the bodies, and which molecules fill each one

The Geometry page edits a volume list of the same form the Geant4 project pages
describe (g4gen's configuration), held by the Multiphysics window; Radiation
Tools keeps its own. What this workspace adds is contents: a body holds a
mixture of molecules rather than the name of a material. Contents are keyed to
a body by name and survive reshaping and renaming.

Shape editing reuses the project pages' own dialogs, so the two behave
identically; they live in g4dialogs, which imports neither program.

Unfinished on purpose
---------------------
The pages that drove a simulation - Process, Run and Results - have been taken
out while that half is unfinished, and are kept intact in
retired/g4spatialpage_sim_pages.py as a mixin with instructions for putting them
back. Nothing was deleted: the machinery under them is untouched and still
works. g4regions.SystemSpec.build() assembles a runnable model, g4system
integrates it, and g4field couples Geant4 region by region - there is simply no
user interface pointed at them at the moment.

A model still saves and loads from the Geometry page, and what it writes
includes the reaction set, source and solver settings, so a file written now
will still open when those pages come back.
"""

import copy
import datetime
import os
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from tkinter import font as tkfont

import g4dialogs
import g4gen
import g4materials
import g4materialui
import g4mesh
import g4molecule
import g4motion
import g4physics
import g4placement
import g4preview
import g4props
import g4regions
import g4study
import g4system
import theme

MODULE_VERSION = 6


class WrapRow(ttk.Frame):
    """
    A row of controls that starts a new line where the next one does not fit.

    The geometry panel's rows held more buttons than the table side has room
    for at the window's default size, and a packed row asks for all of it:
    the preview beside the table was left without room (track S, mend 4).
    Controls keep their order and their own padding; a line after the first
    starts at the left edge.

    The row asks for the width of all its controls on one line, whatever lines
    it shows: where its master's width follows what its children ask for (the
    flow's card, at a large window), a row that asked for its widest line
    would widen the card when on one line and narrow it when wrapped, and the
    two would take turns for ever. Its height is set from the lines it makes.
    The layout runs again only when the lines differ from the ones on screen,
    so the <Configure> a new line raises (the row grows taller) ends there.
    """

    def __init__(self, master, **kw):
        super().__init__(master, **kw)
        self.pack_propagate(False)
        self.configure(width=1, height=1)
        self.items = []
        self.line_frames = []
        self.lines = None
        self.layouts = 0
        self._pending = None
        self.bind("<Configure>", self._schedule)

    def add(self, control, padx=0):
        pad = (padx, padx) if isinstance(padx, int) else tuple(padx)
        self.items.append((control, pad))
        control.bind("<Configure>", self._schedule, add="+")
        self._schedule()
        return control

    def _schedule(self, _event=None):
        if self._pending is None:
            self._pending = self.after_idle(self._layout)

    def _layout(self):
        self._pending = None
        width = self.winfo_width()
        if width <= 1:
            width = float("inf")
        lines, used, one_line = [[]], 0, 0
        for i, (control, pad) in enumerate(self.items):
            need = control.winfo_reqwidth() + pad[0] + pad[1]
            one_line += need
            if lines[-1] and used + need > width:
                lines.append([])
                used = -pad[0]
            lines[-1].append(i)
            used += need
        height = sum(max(self.items[i][0].winfo_reqheight() for i in line)
                     for line in lines) + 6 * (len(lines) - 1)
        if (one_line, height) != (self.winfo_reqwidth(), self.winfo_reqheight()):
            self.configure(width=one_line, height=height)
        if lines == self.lines:
            return
        self.lines = lines
        self.layouts += 1
        for control, _pad in self.items:
            control.pack_forget()
        for frame in self.line_frames:
            frame.pack_forget()
        while len(self.line_frames) < len(lines):
            self.line_frames.append(ttk.Frame(self, style=self.cget("style")))
        for n, line in enumerate(lines):
            frame = self.line_frames[n]
            frame.pack(fill="x", pady=(0 if n == 0 else 6, 0))
            for k, i in enumerate(line):
                control, pad = self.items[i]
                if n > 0 and k == 0:
                    pad = (0, pad[1])
                control.pack(in_=frame, side="left", padx=pad)
                # The line frames are made after the controls, so they stack
                # above them: lift each control back over its line.
                control.lift()


def shown_length(value, factor):
    """A stored size as the panel shows it: a half-length doubled, a radius as
    it is. Doubling and halving a binary float are exact, and repr is the
    shortest text that reads back as the same float, so a value shown and
    written back unchanged is the value that was stored."""
    text = repr(float(value) * factor)
    return text[:-2] if text.endswith(".0") else text


# -- the outside: what Geant4 transports through around the bodies (piece 2, M4)
#
# The World's material is read by Geant4 alone (C7, measured: c7_measured.md);
# the heat methods read their own ambient settings. So the outside row sets a
# gas at a temperature and pressure for transport and says it sets nothing
# for heat. The file keeps what the engines consume - a custom material's
# density and temperature - and no pressure key: the pressure shown is read
# back from them as an ideal gas (Gate's Q2, P1).

GAS_CONSTANT = 8.314462618          # J/mol/K (CODATA 2018, exact)

# gas: (how it is made, critical temperature K, critical pressure Pa, acentric
# factor). The critical constants are from Poling, Prausnitz and O'Connell,
# The Properties of Gases and Liquids, 5th ed., Appendix A (air: its
# pseudo-critical values); they serve only the warning below.
OUTSIDE_GASES = {
    "Air": ("Air", 132.5, 3.77e6, 0.035),
    "Nitrogen": ("Nitrogen", 126.2, 3.39e6, 0.037),
    "Argon": ("Argon", 150.7, 4.86e6, 0.0),
    "Helium": ("Helium", 5.19, 0.227e6, -0.39),
    "Carbon dioxide": ("Carbon dioxide", 304.1, 7.38e6, 0.225),
}
VACUUM = "Nothing (vacuum)"
OUTSIDE_PREFIX = "Outside_"
STATED_SUFFIX = "_stated"
# Geant4's NIST air is built at 20 degrees C and one atmosphere; its density
# (G4NistMaterialBuilder) is what a file naming G4_AIR transports through.
G4_AIR_DENSITY = 0.00120479         # g/cm3
G4_AIR_TEMPERATURE = 293.15         # K
IDEAL_GAS_WITHIN = 0.01             # |Z - 1| the ideal gas is trusted to


def outside_mixture(gas):
    """The library mixture a gas of the outside is made of."""
    made = OUTSIDE_GASES[gas][0]
    recipe = g4molecule.material(made)
    if recipe is not None:
        return recipe.mixture()
    return g4molecule.Mixture([(g4molecule.lookup(made), 1.0)])


def ideal_gas_density(gas, temperature, pressure):
    """g/cm3 of `gas` at `temperature` K and `pressure` Pa, as an ideal gas."""
    molar_mass = outside_mixture(gas).mean_molar_mass()          # g/mol
    return pressure * molar_mass / (GAS_CONSTANT * temperature) / 1e6


def ideal_gas_pressure(gas, temperature, density):
    """Pa that an ideal gas of `gas` at `temperature` K has at `density` g/cm3."""
    molar_mass = outside_mixture(gas).mean_molar_mass()
    return density * 1e6 * GAS_CONSTANT * temperature / molar_mass


def ideal_gas_departure(gas, temperature, pressure):
    """Z - 1 by the second virial coefficient (Pitzer, with Abbott's B0 and
    B1): how far the gas is from ideal at this state. Near condensation or at
    high pressure it is large, and the density the ideal gas gives is wrong."""
    _made, tc, pc, omega = OUTSIDE_GASES[gas]
    tr, pr = temperature / tc, pressure / pc
    b0 = 0.083 - 0.422 / tr ** 1.6
    b1 = 0.139 - 0.172 / tr ** 4.2
    return (b0 + omega * b1) * pr / tr


def pressure_text(pressure):
    """A pressure in kPa as shown: ten significant figures, so a typed value
    worked to a density and back reads as it was typed."""
    return f"{pressure / 1000.0:.10g}"


def read_outside(config):
    """What the World is filled with, as the outside row shows it:
    {"gas", "temperature", "pressure", "density", "stated", "known"} - known
    False for a material this row did not write (shown, not edited, until
    replaced)."""
    world = config.get("world") or {}
    name = world.get("material", "G4_AIR")
    if name == "G4_Galactic":
        return {"gas": VACUUM, "known": True, "material": name}
    if name == "G4_AIR":
        pressure = ideal_gas_pressure("Air", G4_AIR_TEMPERATURE, G4_AIR_DENSITY)
        return {"gas": "Air", "temperature": G4_AIR_TEMPERATURE, "pressure": pressure,
                "density": G4_AIR_DENSITY, "stated": False, "known": True,
                "material": name, "nist": True}
    entry = next((m for m in config.get("custom_materials", [])
                  if m.get("name") == name), None)
    gas = name[len(OUTSIDE_PREFIX):] if name.startswith(OUTSIDE_PREFIX) else ""
    stated = gas.endswith(STATED_SUFFIX)
    gas = gas[:-len(STATED_SUFFIX)].replace("_", " ") if stated else gas.replace("_", " ")
    if entry is None or gas not in OUTSIDE_GASES or "temperature" not in entry:
        return {"known": False, "material": name}
    temperature, density = float(entry["temperature"]), float(entry["density"])
    return {"gas": gas, "temperature": temperature, "density": density,
            "pressure": None if stated else ideal_gas_pressure(gas, temperature, density),
            "stated": stated, "known": True, "material": name}


def write_outside(config, gas, temperature=None, pressure=None, density=None):
    """Fill the World with `gas`: G4_Galactic for vacuum; otherwise a custom
    material of the gas's elements with its density (worked out from the
    pressure as an ideal gas, or `density` as stated) and temperature. The
    row's earlier material goes, unless a body names it."""
    world = config.setdefault("world", {})
    customs = config.setdefault("custom_materials", [])
    used = {v.get("material") for v in g4placement.described(config)}
    customs[:] = [m for m in customs if not (str(m.get("name", "")).startswith(OUTSIDE_PREFIX)
                                             and m.get("name") not in used)]
    if gas == VACUUM:
        world["material"] = "G4_Galactic"
        return
    stated = density is not None
    name = OUTSIDE_PREFIX + gas.replace(" ", "_") + (STATED_SUFFIX if stated else "")
    entry = outside_mixture(gas).material_config(name)
    entry["density"] = density if stated else ideal_gas_density(gas, temperature, pressure)
    entry["phase"] = "gas"
    entry["temperature"] = float(temperature)
    customs.append(entry)
    world["material"] = name


# The heat methods' own settings for the surroundings: (capability, method)
# -> the setting. Read from the study for the outside row's list; never
# written by it (Gate's ruling on C7).
AMBIENT_SETTINGS = {
    ("radiative_exchange", "gray_ambient"): "ambient_temperature",
    ("flow_network", "natural_circulation"): "cold_temperature",
}


def ambient_settings(study):
    """[(method label, where, setting label, value, unit)] for every heat
    method of `study` with a setting for its surroundings, as the study holds
    it (the catalog's default where the study states none)."""
    import g4catalog
    out = []
    for domain in getattr(study, "domains", []):
        name = AMBIENT_SETTINGS.get((domain.capability, domain.method))
        if name is None:
            continue
        spec = next(p for p in g4catalog.METHOD_PARAMS[f"{domain.capability}.{domain.method}"]
                    if p.name == name)
        value = domain.params.get(name, spec.default)
        out.append((f"{domain.capability}.{domain.method}",
                    ", ".join(domain.where) or "every body", spec.label, value, spec.unit))
    return out


class BodyPanel(ttk.Frame):
    """
    The selected body, edited where it is seen (piece 2, M1; the project owner's Option
    A). It replaces the two windows Edit shape and Set contents opened: the
    shape, where the body sits, what fills it and what it does, beside the 3-D
    view.

    No Geant4 material is asked: what fills a body is its material, and a body
    nothing fills is empty, written as G4_Galactic. Sizes are shown as full
    lengths; the file keeps half-lengths (`LENGTHS`). A value reaches the model
    only when it reads and g4gen would accept it; until then the field says
    why and the model keeps what it had. Every change can be undone, one step
    at a time, back to the same bytes.

    A body of a shape the panel does not edit (a CAD part, a mesh) is shown
    read-only and written back untouched; a body a repeat places edits the
    description that places them all, as Edit shape did, and says so.
    """

    # shape -> (key in params, label, factor shown/stored)
    LENGTHS = {
        "box": (("half_x", "Length x", 2.0), ("half_y", "Length y", 2.0),
                ("half_z", "Length z", 2.0)),
        "tube": (("rmax", "Outer radius", 1.0), ("rmin", "Inner radius", 1.0),
                 ("half_z", "Length", 2.0)),
        "sphere": (("rmax", "Outer radius", 1.0), ("rmin", "Inner radius", 1.0)),
    }
    EDITED_SHAPES = ("box", "tube", "sphere")
    EMPTY = "G4_Galactic"
    _FORM = object()                 # _carry_stated: no phase asked by the define page

    def __init__(self, parent, workspace):
        super().__init__(parent, style="Page.TFrame")
        self.ws = workspace
        self.current = None
        self.undo_stack = []
        self.messages = {}
        self._pending = {}
        # What the backend said when a body was last filled (picked_mixture's
        # note), the material an edited mix came from, and the bodies whose
        # offer of measured values was declined - per placed name.
        self._notes, self._origins, self._kept_as_file = {}, {}, set()
        # True while a waiting value is applied to the body it was typed for,
        # as another is being shown: the change is made, nothing is reselected
        self._flushing = False

        foot = ttk.Frame(self, style="Page.TFrame")
        foot.pack(side="bottom", fill="x", pady=(6, 0))
        self.undo_button = ttk.Button(foot, text="Undo", style="Small.TButton",
                                      command=self.undo)
        self.undo_button.pack(side="right")
        ttk.Label(foot, text="Changes apply as you type", style="Muted.TLabel").pack(
            side="left")

        self.canvas = tk.Canvas(self, bg=theme.PANEL, highlightthickness=0, width=320)
        self.scroll = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.scroll.set)
        self.scroll.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = ttk.Frame(self.canvas, style="Page.TFrame")
        self.canvas.create_window((0, 0), window=self.inner, anchor="nw", tags="inner")
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(
            scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(
            "inner", width=e.width))
        self.show(None)
        self._paint_undo()

    # -- what is selected ------------------------------------------------------
    def _target(self):
        """(index in the written list, its description, the placed name)."""
        name = self.current
        if name is None:
            return None, None, None
        index = self.ws._index_of(name)
        if index is None:
            return None, None, name
        return index, g4placement.described(self.ws.spec.config)[index], name

    def show(self, name, force=False):
        """Show body `name` (a placed body's name), or none. Showing changes
        nothing: only an edit does."""
        if name == self.current and not force and self.inner.winfo_children():
            self._paint_summary()
            return
        if name != self.current:
            self._flush()
        self._cancel_all()
        self.current = name
        for child in self.inner.winfo_children():
            child.destroy()
        self.messages = {}
        if name == self.OUTSIDE:
            self._show_outside()
            self.canvas.yview_moveto(0)
            return
        if name == self.NEW:
            self._show_new_part()
            self.canvas.yview_moveto(0)
            return
        index, volume, placed = self._target()
        if volume is None:
            ttk.Label(self.inner, text="Select a body to edit it here, or add one.",
                      style="Muted.TLabel", wraplength=290, justify="left").pack(
                anchor="w", padx=4, pady=8)
            return
        self._section_name(volume, placed)
        self._section_shape(volume)
        self._section_place(volume)
        self._section_fill()
        self._section_behaviour()
        if self.ws.catalog_differs(self.ws.spec.regions.get(placed)):
            # what your catalog holds otherwise is said where it is seen
            # (M5b's review 1, ruling 13's R2)
            self._bring_fill_into_view()
        else:
            self.canvas.yview_moveto(0)

    # -- building --------------------------------------------------------------
    def _heading(self, text):
        label = ttk.Label(self.inner, text=text, style="Field.TLabel")
        label.pack(anchor="w", padx=4, pady=(14, 4))
        return label

    def _message(self, key, parent=None):
        label = ttk.Label(parent or self.inner, text="", style="Muted.TLabel",
                          wraplength=290, justify="left", foreground=theme.DANGER)
        label.pack(anchor="w", padx=4)
        self.messages[key] = label
        return label

    def _entry(self, parent, key, value, width=10, commit=None):
        var = tk.StringVar(value=value)
        entry = ttk.Entry(parent, textvariable=var, width=width, style="Data.TEntry")
        # A field belongs to the body it was built for: its commit does
        # nothing once another is shown (review 8, H1 - a value typed for one
        # body was written into the next one selected).
        target = self.current
        apply = commit or (lambda k=key, v=var: self.commit(k, v.get()))

        def commit_here(apply=apply, target=target):
            if self.current != target:
                return False
            return apply()
        entry.bind("<Return>", lambda e: commit_here())
        entry.bind("<FocusOut>", lambda e: commit_here())
        var.trace_add("write", lambda *a, k=key, c=commit_here: self._soon(k, c))
        setattr(self, f"var_{key}", var)
        return entry

    def _soon(self, key, commit):
        """A value typed applies once typing stops, if it reads."""
        self._cancel(key)
        self._pending[key] = (self.after(600, lambda: self._fire(key)), commit)

    def _fire(self, key):
        _job, commit = self._pending.pop(key, (None, None))
        if commit is not None:
            commit()

    def _cancel(self, key):
        """Take a waiting commit off the queue - Tk's as well as ours."""
        job, _commit = self._pending.pop(key, (None, None))
        if job is not None:
            try:
                self.after_cancel(job)
            except tk.TclError:
                pass

    def _cancel_all(self):
        for key in list(self._pending):
            self._cancel(key)

    def _flush(self):
        """Apply now what is waiting to apply, to the body it was typed for -
        before another body is shown, so it is neither lost nor written into
        the next one."""
        self._flushing = True
        try:
            for key in list(self._pending):
                _job, commit = self._pending[key]
                self._cancel(key)
                commit()
        finally:
            self._flushing = False

    def destroy(self):
        self._cancel_all()
        super().destroy()

    def _section_name(self, volume, placed):
        ttk.Label(self.inner, text="BODY", style="Field.TLabel").pack(
            anchor="w", padx=4, pady=(4, 4))
        entry = self._entry(self.inner, "name", volume["name"], width=28)
        entry.pack(anchor="w", padx=4, fill="x")
        self._message("name")
        if placed != volume["name"]:
            count = len(self.ws._instances_of(volume))
            ttk.Label(self.inner, style="Muted.TLabel", wraplength=290, justify="left",
                      text=f"{placed} is one of the {count} bodies {volume['name']}'s "
                           "rule places. Its shape and place are the rule's: a change "
                           "here changes them all. What fills it is its own.").pack(
                anchor="w", padx=4, pady=(4, 0))

    def _section_shape(self, volume):
        self._heading("SHAPE")
        shape = volume.get("shape")
        if shape not in self.EDITED_SHAPES:
            ttk.Label(self.inner, style="Muted.TLabel", wraplength=290, justify="left",
                      text=f"{shape}: {self.ws._size_text(volume)}. Shown, not "
                           "edited here; it is kept exactly as it is.").pack(
                anchor="w", padx=4)
            return
        row = ttk.Frame(self.inner, style="Page.TFrame")
        row.pack(anchor="w", padx=4, fill="x")
        self.shape_var = tk.StringVar(value=shape)
        for value, label in (("box", "Box"), ("tube", "Tube"), ("sphere", "Sphere")):
            ttk.Radiobutton(row, text=label, value=value, variable=self.shape_var,
                            command=lambda: self.commit("shape", self.shape_var.get())
                            ).pack(side="left", padx=(0, 10))
        grid = ttk.Frame(self.inner, style="Page.TFrame")
        grid.pack(anchor="w", padx=4, pady=(6, 0))
        params = volume.get("params") or {}
        for i, (key, label, factor) in enumerate(self.LENGTHS[shape]):
            ttk.Label(grid, text=label).grid(row=i, column=0, sticky="w", pady=2)
            self._entry(grid, key, shown_length(params.get(key, 0.0), factor)).grid(
                row=i, column=1, sticky="w", padx=(8, 0), pady=2)
        ttk.Label(grid, text="Unit").grid(row=len(self.LENGTHS[shape]), column=0,
                                          sticky="w", pady=2)
        self.unit_var = tk.StringVar(value=volume.get("unit", "cm"))
        unit = ttk.Combobox(grid, textvariable=self.unit_var, state="readonly", width=6,
                            values=g4dialogs.UNITS_LENGTH)
        unit.grid(row=len(self.LENGTHS[shape]), column=1, sticky="w", padx=(8, 0), pady=2)
        unit.bind("<<ComboboxSelected>>", lambda e: self.commit("unit", self.unit_var.get()))
        self._message("size")

    def _section_place(self, volume):
        self._heading("PLACED")
        grid = ttk.Frame(self.inner, style="Page.TFrame")
        grid.pack(anchor="w", padx=4)
        ttk.Label(grid, text="Inside").grid(row=0, column=0, sticky="w", pady=2)
        self.mother_var = tk.StringVar(value=volume.get("mother", "World"))
        mother = ttk.Combobox(grid, textvariable=self.mother_var, state="readonly",
                              width=18, values=self.ws._mother_choices(volume["name"]))
        mother.grid(row=0, column=1, columnspan=4, sticky="w", padx=(8, 0), pady=2)
        mother.bind("<<ComboboxSelected>>",
                    lambda e: self.commit("mother", self.mother_var.get()))
        ttk.Label(grid, text="Centre at").grid(row=1, column=0, sticky="w", pady=2)
        pos = volume.get("pos") or {}
        for i, axis in enumerate(("x", "y", "z")):
            self._entry(grid, f"pos_{axis}", repr(float(pos.get(axis, 0.0))).removesuffix(".0"),
                        width=6).grid(row=1, column=1 + i, sticky="w",
                                      padx=(8 if i == 0 else 4, 0), pady=2)
        self.pos_unit_var = tk.StringVar(value=volume.get("pos_unit", "cm"))
        pos_unit = ttk.Combobox(grid, textvariable=self.pos_unit_var, state="readonly",
                                width=5, values=g4dialogs.UNITS_LENGTH)
        pos_unit.grid(row=1, column=4, sticky="w", padx=(4, 0), pady=2)
        pos_unit.bind("<<ComboboxSelected>>",
                      lambda e: self.commit("pos_unit", self.pos_unit_var.get()))
        turn = volume.get("rotation") or {}
        if turn and float(turn.get("angle", 0) or 0):
            ttk.Label(self.inner, style="Muted.TLabel",
                      text=f"Turned {turn.get('angle')} degrees about "
                           f"({turn.get('x', 0)}, {turn.get('y', 0)}, {turn.get('z', 1)})"
                      ).pack(anchor="w", padx=4)
        self._message("place")

    def _section_fill(self):
        self.fill_heading = self._heading("FILLED WITH")
        self.fill_box = ttk.Frame(self.inner, style="Page.TFrame")
        self.fill_box.pack(anchor="w", fill="x", padx=4)
        self.fill_mode = "summary"
        region = self.ws.spec.regions.get(self.current)
        grid = ttk.Frame(self.inner, style="Page.TFrame")
        grid.pack(anchor="w", padx=4, pady=(8, 0))
        ttk.Label(grid, text="Temperature (K)").grid(row=0, column=0, sticky="w", pady=2)
        self._entry(grid, "temperature",
                    repr(float(region.temperature)).removesuffix(".0")
                    if region is not None else "293.15").grid(
            row=0, column=1, sticky="w", padx=(8, 0), pady=2)
        self._message("fill")
        self._paint_fill()

    # -- what fills it: the summary, the library, a mix of your own (M2) ----------
    @staticmethod
    def source_word(value):
        """The word beside a property: the backend's own (g4props.tier_word,
        stage 7b M0c's B3) - the window works none out (Gate's C8)."""
        return g4props.tier_word(value)

    WORD_COLOURS = {"MEASURED": theme.NEUTRAL, "ESTIMATE": theme.POSITIVE,
                    "YOURS": theme.BEAM, "NOT KNOWN": theme.DANGER}

    def _used(self, placed):
        """{property: [PropertyUse]} the study's methods read of body `placed`
        (g4study.properties_used, M0c's B1); a body's density is read from
        the mixture itself and is shown above, not here."""
        study = getattr(getattr(self.ws.app, "interview", None), "study", None)
        if study is None or placed is None:
            return {}
        used = g4study.properties_used(study, self.ws.spec).get(placed, {})
        return {name: uses for name, uses in used.items() if name in g4props.PROPERTIES}

    def _region(self):
        _i, _v, placed = self._target()
        return self.ws.spec.regions.get(placed) if placed else None

    def _paint_fill(self, mode=None):
        box = getattr(self, "fill_box", None)
        if box is None or not box.winfo_exists():
            return
        if mode is not None:
            self.fill_mode = mode
        for child in box.winfo_children():
            child.destroy()
        self.shown_properties = {}
        {"summary": self._fill_summary, "library": self._fill_library,
         "mix": self._fill_mix}[self.fill_mode](box)
        if mode in ("library", "mix"):
            self._bring_fill_into_view()

    def _bring_fill_into_view(self):
        """The panel's view starts at FILLED WITH: what fills the body is
        what was asked for, after Next, Choose / Define it yourself and a pick
        (M5b's drive, 15 Oct: at the window's own size it stayed below the
        fold)."""
        self._bring_into_view(getattr(self, "fill_heading", None))

    def _bring_into_view(self, widget):
        """`widget`'s top at the top of the panel's view - wherever it sits
        in the panel (M5b's review 1: the card, R1)."""
        if widget is None or not widget.winfo_exists():
            return
        self.inner.update_idletasks()
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        height = self.inner.winfo_reqheight()
        if height > 0:
            y = widget.winfo_rooty() - self.inner.winfo_rooty()
            self.canvas.yview_moveto(y / height)

    def _paint_summary(self):
        if getattr(self, "fill_mode", "summary") == "summary":
            self._paint_fill()

    @staticmethod
    def _parts_text(components, basis):
        total = sum(float(a) for _n, a in components) or 1.0
        return ", ".join(f"{getattr(n, 'name', n)} {float(a) / total * 100:.4g}%"
                         for n, a in components) + f", by {basis}"

    def _fill_summary(self, box):
        index, volume, placed = self._target()
        region = self._region()
        mixture = region.mixture if region is not None else None
        self.fill_summary = ttk.Label(box, text="", wraplength=290, justify="left")
        self.fill_summary.pack(anchor="w")
        buttons = ttk.Frame(box, style="Page.TFrame")
        if not mixture:
            if volume is not None and volume.get("material") not in (None, "", self.EMPTY):
                self.fill_summary.configure(foreground=theme.POSITIVE, text=(
                    f"Nothing fills it, but Geant4 transports it as {volume['material']}, "
                    "a material set before fillings were chosen here. Choose what "
                    "fills it, or empty it."))
            else:
                self.fill_summary.configure(foreground=theme.TEXT_MUTED, text=(
                    "Empty: nothing is in it. Radiation passes through it as through "
                    "vacuum."))
            buttons.pack(anchor="w", pady=(6, 0))
            ttk.Button(buttons, text="Choose what fills it", style="Accent.TButton",
                       command=lambda: self._paint_fill("library")).pack(side="left")
            ttk.Button(buttons, text="Define it yourself", style="Small.TButton",
                       command=lambda: self.start_mix(fresh=True)).pack(side="left",
                                                                         padx=(8, 0))
            if volume is not None and volume.get("material") not in (None, "", self.EMPTY):
                ttk.Button(buttons, text="Empty it", style="Small.TButton",
                           command=self.empty).pack(side="left", padx=(8, 0))
            return
        recipe = g4molecule.material(mixture.label) if mixture.label else None
        if recipe is not None:
            title, parts = recipe.name, self._parts_text(recipe.components, recipe.basis)
        else:
            title = "Your mix"
            parts = self._parts_text([(m.name, x) for m, x in mixture.components], "mole")
        named = getattr(region, "material_name", None)
        if named:
            title = named
            entry = self.ws.spec.materials.get(named) or {}
            head = ttk.Frame(box, style="Page.TFrame")
            head.pack(anchor="w", fill="x", pady=(0, 4), before=self.fill_summary)
            g4materialui.swatch(head, entry.get("colour"),
                                g4materialui.phase_of(mixture)).pack(side="left")
            ttk.Label(head, text=named, style="Heading.TLabel").pack(side="left", padx=(8, 0))
        density = (f"{mixture.effective_density():.4g} g/cm3"
                   + ("" if mixture.density else ", worked out from its parts"))
        elements = "  ".join(f"{s} {f * 100:.1f}%"
                             for s, f in mixture.element_mass_fractions().items())
        self.fill_summary.configure(foreground=theme.TEXT,
                                    text=f"{title}\n{parts}\n{density}\nby mass: {elements}")
        g4materialui.bar(box, mixture.element_mass_fractions(), self.ws.fonts).pack(
            anchor="w", pady=(6, 0))
        if named:
            self._named_lines(box, named)
        note = self._notes.get(placed)
        if note:
            ttk.Label(box, text=note, style="Muted.TLabel", foreground=theme.POSITIVE,
                      wraplength=290, justify="left").pack(anchor="w", pady=(6, 0))
        origin = g4molecule.material(self._origins.get(placed) or "")
        offer = (None if recipe is not None or origin is not None
                 or placed in self._kept_as_file else g4molecule.recipe_matching(mixture))
        if offer is not None and offer.properties:
            self._offer(box, region, offer)
        used = self._used(placed)
        if used:
            self._property_rows(box, region, used, "What this study reads of it:",
                                was=origin)
        else:
            ttk.Label(box, style="Muted.TLabel", wraplength=290, justify="left",
                      text="No method of this study reads a property of what fills "
                           "it.").pack(anchor="w", pady=(6, 0))
        self._state_row(box, region, used)
        buttons.pack(anchor="w", pady=(8, 0))
        ttk.Button(buttons, text="Change material", style="Small.TButton",
                   command=lambda: self._paint_fill("library")).pack(side="left")
        ttk.Button(buttons, text="Edit the mix", style="Small.TButton",
                   command=self.start_mix).pack(side="left", padx=(8, 0))
        ttk.Button(buttons, text="Empty it", style="Small.TButton",
                   command=self.empty).pack(side="left", padx=(8, 0))

    def _property_rows(self, box, region, names, heading, was=None):
        """Each property with its value and source, as the engines get it:
        Region.material_property, the call g4domain.material_known makes; and
        which methods read it (`names` maps a property to its PropertyUses)."""
        ttk.Label(box, text=heading, style="Muted.TLabel").pack(anchor="w", pady=(8, 2))
        grid = ttk.Frame(box, style="Page.TFrame")
        grid.pack(anchor="w")
        self.shown_uses = {}
        for row, name in enumerate(names):
            uses = names[name] if isinstance(names, dict) else []
            self.shown_uses[name] = sorted({getattr(u, "method", str(u)) for u in uses})
            try:
                value = region.material_property(name)
            except Exception:
                value = None
            word = self.source_word(value)
            text = (f"{float(value.value):.4g} {value.unit}".strip()
                    if word != "NOT KNOWN" else "-")
            self.shown_properties[name] = (text, word)
            ttk.Label(grid, text=name.replace("_", " ").capitalize()).grid(
                row=row, column=0, sticky="w", padx=(0, 8))
            if was is not None and name in was.properties:
                ttk.Label(grid, text=f"was {was.properties[name]:.4g}, measured",
                          style="Muted.TLabel").grid(row=row, column=1, sticky="w",
                                                     padx=(0, 8))
            ttk.Label(grid, text=text).grid(row=row, column=2, sticky="e", padx=(0, 8))
            ttk.Label(grid, text=word, foreground=self.WORD_COLOURS[word],
                      font=self.ws.fonts.label).grid(row=row, column=3, sticky="w")
        readers = sorted({m for methods in self.shown_uses.values() for m in methods})
        if readers:
            ttk.Label(box, text="Read by " + ", ".join(readers) + ".", style="Muted.TLabel",
                      wraplength=290, justify="left").pack(anchor="w", pady=(2, 0))

    def _state_row(self, box, region, used):
        """State a value for one property of this material (M0c's B2,
        Mixture.state): it wins, reads as YOURS, and is kept through a save.
        Take back returns the property to what it was."""
        row = ttk.Frame(box, style="Page.TFrame")
        row.pack(anchor="w", pady=(6, 0))
        names = list(used) or list(g4props.PROPERTIES)
        stated = sorted(getattr(region.mixture, "stated", {}) or {})
        self.state_name = tk.StringVar(value=(stated or names)[0])
        self.state_value = tk.StringVar(value="")
        ttk.Label(row, text="State").pack(side="left")
        ttk.Combobox(row, textvariable=self.state_name, state="readonly", width=14,
                     values=sorted(set(names) | set(stated))).pack(side="left", padx=(4, 0))
        ttk.Entry(row, textvariable=self.state_value, width=8, style="Data.TEntry").pack(
            side="left", padx=(4, 0))
        ttk.Button(row, text="Set", style="Small.TButton",
                   command=self.state_property).pack(side="left", padx=(4, 0))
        if stated:
            ttk.Button(row, text="Take back", style="Small.TButton",
                       command=self.take_back).pack(side="left", padx=(4, 0))
        self._message("state", box)

    def state_property(self):
        region = self._region()
        if region is None or region.mixture is None:
            return False
        name, text = self.state_name.get(), self.state_value.get().strip()
        try:
            value = float(text)
        except ValueError:
            self._say("state", f"{text!r} is not a number.")
            return False
        if value != value or abs(value) == float("inf"):
            self._say("state", f"{text!r} is not a number.")
            return False
        held = (getattr(region.mixture, "stated", {}) or {}).get(name)
        if held is not None and held[0] == value:
            self._say("state", "")
            return False
        if getattr(region, "material_name", None):
            # a named material is defined once: the value is its, for every
            # body it fills (M5b, on M5a's condition 3)
            changed = self._named_copy(region)
            try:
                changed.state(name, value)
            except g4props.PropertyError as e:
                self._say("state", str(e))
                return False
            return self._edit_named(region, changed)
        before = self._snapshot()
        try:
            region.mixture.state(name, value)
        except g4props.PropertyError as e:
            # a value no material can have: the backend's sentence, and the
            # mixture as it was (review 8, H2)
            self._say("state", str(e))
            return False
        self.undo_stack.append(before)
        self.ws._refresh_regions()
        self._paint_fill("summary")
        self._paint_undo()
        return True

    def take_back(self):
        region = self._region()
        name = self.state_name.get()
        if region is None or region.mixture is None or \
                name not in (getattr(region.mixture, "stated", {}) or {}):
            return False
        if getattr(region, "material_name", None):
            changed = self._named_copy(region)
            changed.state(name, None)
            return self._edit_named(region, changed)
        self.undo_stack.append(self._snapshot())
        region.mixture.state(name, None)
        self.ws._refresh_regions()
        self._paint_fill("summary")
        self._paint_undo()
        return True

    def _offer(self, box, region, recipe):
        """C10: a body that IS a ready-made material its file kept no name for
        is offered the measured values; nothing changes until it is taken."""
        ttk.Label(box, wraplength=290, justify="left", foreground=theme.POSITIVE,
                  text=f"This is exactly the library's {recipe.name}, but the file kept "
                       "none of its measured values, so a run uses estimates. Nothing "
                       "changes until you choose.").pack(anchor="w", pady=(8, 2))
        measured = recipe.mixture()
        grid = ttk.Frame(box, style="Page.TFrame")
        grid.pack(anchor="w")
        ttk.Label(grid, text="", style="Muted.TLabel").grid(row=0, column=0)
        ttk.Label(grid, text="File", style="Muted.TLabel").grid(row=0, column=1, padx=6)
        ttk.Label(grid, text="Measured", style="Muted.TLabel").grid(row=0, column=2, padx=6)
        for row, name in enumerate(recipe.properties, start=1):
            try:
                now = region.material_property(name)
            except Exception:
                now = None
            known = g4props.mixture_property(name, measured)
            now_text = (f"{float(now.value):.4g} {now.unit}".strip() if self.source_word(now) != "NOT KNOWN"
                        else "-")
            self.shown_properties[name] = (now_text, self.source_word(now))
            ttk.Label(grid, text=name.replace("_", " ").capitalize()).grid(
                row=row, column=0, sticky="w")
            ttk.Label(grid, text=now_text).grid(row=row, column=1, sticky="e", padx=6)
            ttk.Label(grid, text=f"{float(known.value):.4g} {known.unit}".strip()).grid(
                row=row, column=2, sticky="e", padx=6)
        row = ttk.Frame(box, style="Page.TFrame")
        row.pack(anchor="w", pady=(6, 0))
        ttk.Button(row, text="Keep the file as it is", style="Small.TButton",
                   command=self.keep_as_file).pack(side="left")
        ttk.Button(row, text="Use the measured values", style="Accent.TButton",
                   command=lambda: self.use_measured(recipe)).pack(side="left", padx=(8, 0))

    def keep_as_file(self):
        """Say no to the offer: nothing is written, and it is not asked again
        for this body while the study is open."""
        _i, _v, placed = self._target()
        self._kept_as_file.add(placed)
        self._paint_fill("summary")

    def use_measured(self, recipe):
        """Take the offer: an edit like any other, with Undo (C10). The values
        are the material's measured ones, as the button says: what was stated
        for the body gives way, each named (Gate's G1)."""
        mixture, note = g4molecule.picked_mixture(recipe.name, recipe.components,
                                                  recipe.density, recipe.basis)
        return self._set_mixture(mixture, note, None,
                                 drop_for=f"{recipe.name}'s measured values")

    # the library
    MY_SUBSTANCES = "My substances"

    def _library_entries(self):
        query = self.lib_query.get() if hasattr(self, "lib_query") else ""
        category = self.lib_category.get() if hasattr(self, "lib_category") else "All"
        out = []
        if category in ("All", self.MY_SUBSTANCES):
            q = query.strip().lower()
            out += [m for name, m in sorted(self.ws.spec.molecules.items())
                    if not q or q in name.lower()]
        if category != self.MY_SUBSTANCES:
            out += [m for m in g4molecule.search_materials(query)
                    if category == "All" or m.category == category]
        return out

    def _tabs(self, box, which):
        """The project owner's two ways to fill a body: from the catalog, or defined
        yourself (M5b)."""
        row = ttk.Frame(box, style="Page.TFrame")
        row.pack(anchor="w", fill="x", pady=(0, 6))
        for key, label, command in (("catalog", "From the catalog",
                                     lambda: self._paint_fill("library")),
                                    ("define", "Define it yourself",
                                     lambda: self.start_mix(fresh=True))):
            ttk.Button(row, text=label, command=command,
                       style="Accent.TButton" if key == which else "Small.TButton").pack(
                side="left", padx=(0, 6))

    def _fill_library(self, box):
        _i, _v, placed = self._target()
        self._tabs(box, "catalog")
        top = ttk.Frame(box, style="Page.TFrame")
        top.pack(anchor="w", fill="x")
        ttk.Label(top, text="Search the catalog").pack(side="left")
        self.lib_query = tk.StringVar()
        search = ttk.Entry(top, textvariable=self.lib_query, width=22)
        search.pack(side="left", padx=(6, 0))
        self.lib_search = search
        # your own materials first: the catalog on this computer, and any the
        # study holds that it does not (M5b)
        ttk.Label(box, text="MY MATERIALS · ON THIS COMPUTER", style="Field.TLabel").pack(
            anchor="w", pady=(10, 2))
        self.mine_box = ttk.Frame(box, style="Page.TFrame")
        self.mine_box.pack(anchor="w", fill="x")
        ttk.Label(box, text="LIBRARY", style="Field.TLabel").pack(anchor="w", pady=(10, 2))
        self.lib_category = tk.StringVar(value="All")
        categories = (["All"] + list(g4molecule.material_categories())
                      + [self.MY_SUBSTANCES])
        cat = ttk.Combobox(box, textvariable=self.lib_category, values=categories,
                           state="readonly", width=30)
        cat.pack(anchor="w", pady=(0, 4))
        self.lib_count = ttk.Label(box, text="", style="Muted.TLabel")
        self.lib_count.pack(anchor="w")
        self.lib_list = tk.Listbox(box, height=8, width=40, exportselection=False,
                                   activestyle="none", bg=theme.PANEL, fg=theme.TEXT,
                                   selectbackground=theme.SELECT_BG,
                                   selectforeground=theme.TEXT, highlightthickness=0,
                                   relief="flat", borderwidth=1)
        self.lib_list.pack(anchor="w", fill="x")
        self.pick_box = ttk.Frame(box, style="Page.TFrame")
        self.pick_box.pack(anchor="w", fill="x", pady=(8, 0))
        self.lib_detail = ttk.Label(box, text="", wraplength=290, justify="left")
        self.lib_detail.pack(anchor="w", pady=(6, 0))
        self._message("pick", box)
        row = ttk.Frame(box, style="Page.TFrame")
        row.pack(anchor="w", pady=(6, 0))
        self.lib_fill = ttk.Button(row, text=f"Fill {placed} with it", style="Accent.TButton",
                                   command=self.fill_with_selected)
        self.lib_fill.pack(side="left")
        ttk.Button(row, text="Start a mix from it", style="Small.TButton",
                   command=lambda: self.start_mix(self._library_selected())).pack(
            side="left", padx=(8, 0))
        ttk.Button(row, text="Back", style="Small.TButton",
                   command=lambda: self._paint_fill("summary")).pack(side="left", padx=(8, 0))
        more = ttk.Frame(box, style="Page.TFrame")
        more.pack(anchor="w", pady=(6, 0))
        ttk.Label(more, text="Not here?", style="Muted.TLabel").pack(side="left")
        ttk.Button(more, text="New substance...", style="Small.TButton",
                   command=self.new_substance).pack(side="left", padx=(6, 0))
        self._picked = None
        self.lib_query.trace_add("write", lambda *a: self._refresh_library())
        cat.bind("<<ComboboxSelected>>", lambda e: self._refresh_library())
        self.lib_list.bind("<<ListboxSelect>>", lambda e: self._show_library_entry())
        self.lib_list.bind("<Double-Button-1>", lambda e: self.fill_with_selected())
        self._refresh_library()

    def _read_catalog(self):
        """This computer's catalog, or None and why it cannot be read."""
        try:
            return g4materials.read_catalog(), None
        except g4materials.CatalogError as error:
            return None, str(error)

    def _mine(self):
        """[(name, entry, where)]: the catalog's materials and the study's own
        copies - the study's copy shown where it holds the name, since that
        is what fills its bodies; `where` is "catalog", "study" or "both"."""
        catalog, self._catalog_problem = self._read_catalog()
        held = catalog.entries if catalog is not None else {}
        # what the list shows, as read: Remove hands these digests to the
        # catalog, so an entry changed since is said, not removed (review 27,
        # AF1; as _save_named hands _mix_read)
        self._list_read = catalog.digests() if catalog is not None else {}
        study = self.ws.spec.materials
        out = []
        for name in sorted(set(held) | set(study)):
            where = ("both" if name in held and name in study
                     else "study" if name in study else "catalog")
            out.append((name, study.get(name) or held[name], where))
        return out

    def _refresh_library(self):
        query = self.lib_query.get().strip().lower()
        self._my_entries = [m for m in self._mine() if not query or query in m[0].lower()]
        self._lib_entries = self._library_entries()
        self.lib_list.delete(0, "end")
        for entry in self._lib_entries:
            if isinstance(entry, g4molecule.Material):
                density = f"{entry.density:g} g/cm3" if entry.density else "density worked out"
                self.lib_list.insert("end", f"{entry.name}    {density}")
            else:
                self.lib_list.insert("end", f"{entry.name}    your substance")
        self.lib_count.configure(text=f"{len(self._lib_entries)} match")
        names = [name for name, _e, _w in self._my_entries]
        if self._picked and self._picked[0] == "mine" and self._picked[1] in names:
            pass
        elif names:
            self._picked = ("mine", names[0])
        elif self._lib_entries:
            self._picked = ("library",)
            self.lib_list.selection_set(0)
        else:
            self._picked = None
        self._paint_mine()
        self._show_library_entry(picked=False)

    def _entry_mixture(self, entry):
        try:
            return g4materialui.entry_mixture(entry, self.ws.library())
        except Exception:
            return None

    def _paint_mine(self):
        box = getattr(self, "mine_box", None)
        if box is None or not box.winfo_exists():
            return
        for child in box.winfo_children():
            child.destroy()
        if self._catalog_problem:
            ttk.Label(box, text=self._catalog_problem, style="Muted.TLabel",
                      foreground=theme.DANGER, wraplength=290, justify="left").pack(anchor="w")
        if not self._my_entries:
            ttk.Label(box, style="Muted.TLabel", wraplength=290, justify="left",
                      text=("None match." if self.lib_query.get().strip() else
                            "None yet. A material you define is kept here, on this "
                            "computer, for every study.")).pack(anchor="w")
            return
        shown = 12
        for name, entry, where in self._my_entries[:shown]:
            mixture = self._entry_mixture(entry)
            phase = g4materialui.phase_of(mixture) or "phase unknown"
            users = [r.name for r in self._bodies_naming(name)]
            sub = phase + (f" · used by {self._joined(users)}" if users else "")
            if where == "study":
                sub += " · in this study, not in your catalog"
            picked = self._picked == ("mine", name)
            ground = theme.SELECT_BG if picked else theme.PANEL
            row = tk.Frame(box, bg=ground)
            row.pack(anchor="w", fill="x", pady=1)
            mark = g4materialui.swatch(row, entry.get("colour"), phase, size=22,
                                       selected=picked)
            mark.configure(bg=ground)
            mark.pack(side="left", padx=(2, 6), pady=2)
            words = tk.Frame(row, bg=ground)
            words.pack(side="left", fill="x")
            title = tk.Label(words, text=name, bg=ground, fg=theme.TEXT,
                             font=self.ws.fonts.body, anchor="w")
            title.pack(anchor="w")
            detail = tk.Label(words, text=sub, bg=ground, fg=theme.TEXT_MUTED,
                              font=self.ws.fonts.small, anchor="w", wraplength=240,
                              justify="left")
            detail.pack(anchor="w")
            for widget in (row, mark, words, title, detail):
                widget.bind("<Button-1>", lambda e, n=name: self.pick_mine(n))
                widget.bind("<Double-Button-1>", lambda e, n=name: self.fill_with_named(n))
        if len(self._my_entries) > shown:
            ttk.Label(box, style="Muted.TLabel",
                      text=f"and {len(self._my_entries) - shown} more - search to "
                           "narrow").pack(anchor="w")

    def pick_mine(self, name):
        """One of your materials picked: shown with its look and its numbers."""
        self._picked = ("mine", name)
        self.lib_list.selection_clear(0, "end")
        self._paint_mine()
        self._show_library_entry(picked=False)
        self._bring_into_view(getattr(self, "pick_box", None))

    def _library_selected(self):
        chosen = self.lib_list.curselection() if hasattr(self, "lib_list") else ()
        return self._lib_entries[chosen[0]] if chosen else None

    def _picked_mine(self):
        """(name, entry, where) of your material picked, while no library row
        is selected - a library row selected wins."""
        if self._library_selected() is not None:
            return None
        if not getattr(self, "_picked", None) or self._picked[0] != "mine":
            return None
        for item in getattr(self, "_my_entries", []):
            if item[0] == self._picked[1]:
                return item
        return None

    def _show_library_entry(self, picked=True):
        entry = self._library_selected()
        if picked and entry is not None and getattr(self, "_picked", None) != ("library",):
            self._picked = ("library",)
            self._paint_mine()
        if entry is None:
            self.lib_detail.configure(text="")
        elif not isinstance(entry, g4molecule.Material):
            self.lib_detail.configure(text=f"{entry.name}: a substance this study "
                                           "defines.")
        else:
            lines = [entry.name, entry.category]
            if entry.note:
                lines.append(entry.note)
            lines.append("Made of " + self._parts_text(entry.components, entry.basis))
            if entry.properties:
                made = entry.mixture()
                measured = []
                for name in entry.properties:
                    value = g4props.mixture_property(name, made)
                    measured.append(f"{name.replace('_', ' ')} {float(value.value):.4g} "
                                    f"{value.unit}".strip())
                lines.append("Measured, and kept when you use it: " + "; ".join(measured))
            lines.append("Anything not listed is worked out from what it is made of, and "
                         "says so where it is used.")
            self.lib_detail.configure(text="\n".join(lines))
        self._show_picked()
        if picked and entry is not None:
            self._bring_into_view(getattr(self, "pick_box", None))

    def _show_picked(self):
        """The card of what is picked: its swatch and phase, the bar, the
        periodic table and the numbers the study reads of this body."""
        box = getattr(self, "pick_box", None)
        if box is None or not box.winfo_exists():
            return
        for child in box.winfo_children():
            child.destroy()
        _i, _v, placed = self._target()
        mine = self._picked_mine()
        entry = self._library_selected()
        if mine is not None:
            name, data, where = mine
            mixture, colour = self._entry_mixture(data), data.get("colour")
        elif entry is not None:
            name, where, colour = entry.name, "library", None
            try:
                mixture = (entry.mixture() if isinstance(entry, g4molecule.Material)
                           else g4molecule.Mixture([(entry, 1.0)]))
            except Exception:
                mixture = None
        else:
            self.lib_fill.configure(text=f"Fill {placed} with it")
            return
        self.lib_fill.configure(text=f"Fill {placed} with {name}")
        self._card(box, name, mixture, colour, placed)
        if where in ("catalog", "both"):
            ttk.Button(box, text="Remove from my catalog", style="Small.TButton",
                       command=lambda n=name: self.remove_from_catalog(n)).pack(
                anchor="w", pady=(6, 0))

    def _card(self, box, name, mixture, colour, placed):
        """A material as the project owner's design shows it - drawn, never written."""
        head = ttk.Frame(box, style="Page.TFrame")
        head.pack(anchor="w", fill="x")
        phase = g4materialui.phase_of(mixture)
        g4materialui.swatch(head, colour, phase).pack(side="left")
        words = ttk.Frame(head, style="Page.TFrame")
        words.pack(side="left", padx=(8, 0))
        ttk.Label(words, text=name, style="Heading.TLabel").pack(anchor="w")
        if mixture is None:
            ttk.Label(words, text="It does not read here.", style="Muted.TLabel",
                      foreground=theme.DANGER).pack(anchor="w")
            return
        ttk.Label(words, style="Muted.TLabel",
                  text=f"{phase or 'phase unknown'} · "
                       f"{g4materialui.density_text(mixture)}").pack(anchor="w")
        try:
            fractions = mixture.element_mass_fractions()
        except ValueError:
            fractions = {}
        if fractions:
            g4materialui.bar(box, fractions, self.ws.fonts).pack(anchor="w", pady=(6, 0))
            g4materialui.periodic_table(box, fractions, self.ws.fonts).pack(
                anchor="w", pady=(6, 0))
        used = list(self._used(placed))
        if used:
            ttk.Label(box, text=f"What this study reads of {placed}, as it would be:",
                      style="Muted.TLabel").pack(anchor="w", pady=(6, 2))
            g4materialui.number_card(box, g4materialui.number_rows(mixture, used),
                                     self.ws.fonts).pack(anchor="w")
            ttk.Label(box, text=g4materialui.TIER_WORDS, style="Muted.TLabel",
                      wraplength=290, justify="left").pack(anchor="w", pady=(4, 0))
        else:
            ttk.Label(box, style="Muted.TLabel", wraplength=290, justify="left",
                      text=f"Nothing read yet: no question of this study reads a property "
                           f"of {placed}.").pack(anchor="w", pady=(6, 0))

    def new_substance(self):
        """A substance from its formula (the substance editor), then shown
        among the study's own in the library, selected."""
        before = set(self.ws.spec.molecules)
        self.ws._new_molecule()
        added = [name for name in self.ws.spec.molecules if name not in before]
        self._paint_fill("library")
        if added:
            self.lib_category.set(self.MY_SUBSTANCES)
            self._refresh_library()
            names = [e.name for e in self._lib_entries]
            self.lib_list.selection_clear(0, "end")
            self.lib_list.selection_set(names.index(added[0]))
            self._show_library_entry()
        return added[0] if added else None

    def fill_with_selected(self):
        mine = self._picked_mine() if hasattr(self, "lib_list") else None
        if mine is not None:
            return self.fill_with_named(mine[0])
        entry = self._library_selected()
        if entry is None:
            return False
        if isinstance(entry, g4molecule.Material):
            mixture, note = g4molecule.picked_mixture(entry.name, entry.components,
                                                      entry.density, entry.basis)
        else:
            mixture, note = g4molecule.picked_mixture(None, [(entry, 1.0)])
        return self._set_mixture(mixture, note, None, drop_for="the material picked",
                                 leave=True)

    # a mix of your own - the project owner's screen 3, define it yourself (M5b)
    def start_mix(self, recipe=None, fresh=False):
        """The mix as rows, from a ready-made material, or from what fills the
        body now (its material's own parts while it is one) - or, `fresh`, a
        new material of your own: named, kept in your catalog unless you
        untick it. A body a named material fills edits that material."""
        region = self._region()
        mixture = region.mixture if region is not None and not fresh else None
        named = (getattr(region, "material_name", None)
                 if region is not None and not fresh and recipe is None else None)
        origin = None
        if recipe is None and mixture is not None:
            recipe = g4molecule.material(mixture.label) if mixture.label else None
            origin = recipe.name if recipe is not None else self._origins.get(self.current)
        if isinstance(recipe, g4molecule.Material):
            origin = recipe.name
            total = sum(float(a) for _n, a in recipe.components) or 1.0
            rows = [(n, f"{float(a) / total * 100:.6g}") for n, a in recipe.components]
            basis, density = recipe.basis, recipe.density
        elif recipe is not None:                          # one of the study's own
            rows, basis, density = [(recipe.name, "100")], "mole", None
        elif mixture is not None:
            rows = [(m.name, f"{x * 100:.6g}") for m, x in mixture.components]
            basis, density = "mole", mixture.density
        else:
            rows, basis, density = [("", "100")], "mass", None
        self._mix_origin = origin
        self._mix_editing = named
        self._mix_rows = [[tk.StringVar(value=n), tk.StringVar(value=a)] for n, a in rows]
        self.mix_basis = tk.StringVar(value=basis)
        self.mix_density = tk.StringVar(value=f"{density:g}" if density else "")
        catalog, self._mix_problem = self._read_catalog()
        self._mix_read = catalog.digests() if catalog is not None else {}
        entry = self.ws.spec.materials.get(named) if named else None
        worn = [e.get("colour") for e in list((catalog.entries if catalog else {}).values())
                + list(self.ws.spec.materials.values())]
        self.mix_name = tk.StringVar(value=named or "")
        self.mix_colour = tk.StringVar(value=(entry or {}).get("colour")
                                       or g4materialui.default_swatch(worn))
        stated = getattr(mixture, "stated_phase", None) if mixture is not None else None
        self.mix_phase = tk.StringVar(value=stated[0] if stated else "")
        # kept in the catalog by default for a new material; for an edit of a
        # named one, while the catalog holds what the study holds
        self.mix_keep = tk.BooleanVar(value=fresh or (
            entry is not None and self._mix_read.get(named) == entry.get("digest")))
        self._mix_shown = self._mix_state()
        self._paint_fill("mix")

    def _mix_state(self):
        return ([(n.get(), a.get()) for n, a in self._mix_rows], self.mix_basis.get(),
                self.mix_density.get(), self.mix_name.get().strip(), self.mix_phase.get(),
                self.mix_colour.get())

    def _fill_mix(self, box):
        _i, _v, placed = self._target()
        self._tabs(box, "define")
        if self._mix_editing:
            users = [r.name for r in self._bodies_naming(self._mix_editing)]
            ttk.Label(box, style="Muted.TLabel", wraplength=290, justify="left",
                      text=f"Editing {self._mix_editing}, which fills "
                           f"{self._joined(users)}: a change here is theirs too.").pack(
                anchor="w", pady=(0, 4))
        ttk.Label(box, text="Its name, in your catalog").pack(anchor="w")
        ttk.Entry(box, textvariable=self.mix_name, width=28).pack(anchor="w", fill="x")
        ttk.Label(box, text="Blank: a mix of this body's own, kept nowhere else.",
                  style="Muted.TLabel").pack(anchor="w")
        ttk.Label(box, text="WHAT IT IS MADE OF", style="Field.TLabel").pack(
            anchor="w", pady=(8, 2))
        names = sorted(set(self.ws.library()) | set(self.ws.spec.molecules))
        grid = ttk.Frame(box, style="Page.TFrame")
        grid.pack(anchor="w")
        ttk.Label(grid, text="Substance or formula", style="Muted.TLabel").grid(
            row=0, column=0, sticky="w")
        ttk.Label(grid, text="%", style="Muted.TLabel").grid(row=0, column=1, sticky="w")
        for row, (name, amount) in enumerate(self._mix_rows, start=1):
            ttk.Combobox(grid, textvariable=name, values=names, width=20).grid(
                row=row, column=0, sticky="w", pady=1)
            entry = ttk.Entry(grid, textvariable=amount, width=7, style="Data.TEntry")
            entry.grid(row=row, column=1, sticky="w", padx=(6, 0), pady=1)
            ttk.Button(grid, text="x", style="Small.TButton", width=2,
                       command=lambda r=row - 1: self._drop_mix_row(r)).grid(
                row=row, column=2, padx=(4, 0))
            amount.trace_add("write", lambda *a: self._paint_total())
            for var in (name, amount):
                var.trace_add("write", lambda *a: self._soon("preview", self._paint_preview))
        ttk.Button(box, text="+ Add a part", style="Small.TButton",
                   command=self._add_mix_row).pack(anchor="w", pady=(4, 0))
        basis = ttk.Frame(box, style="Page.TFrame")
        basis.pack(anchor="w", pady=(4, 0))
        for value, label in (("mass", "% by mass"), ("mole", "% by mole")):
            ttk.Radiobutton(basis, text=label, value=value, variable=self.mix_basis).pack(
                side="left", padx=(0, 12))
        self.mix_total = ttk.Label(box, text="", style="Muted.TLabel")
        self.mix_total.pack(anchor="w")
        dens = ttk.Frame(box, style="Page.TFrame")
        dens.pack(anchor="w", pady=(4, 0))
        ttk.Label(dens, text="Density (g/cm3)").pack(side="left")
        ttk.Entry(dens, textvariable=self.mix_density, width=8, style="Data.TEntry").pack(
            side="left", padx=(6, 0))
        ttk.Label(dens, text="blank: worked out", style="Muted.TLabel").pack(
            side="left", padx=(6, 0))
        phase = ttk.Frame(box, style="Page.TFrame")
        phase.pack(anchor="w", pady=(6, 0))
        ttk.Label(phase, text="Its phase").pack(side="left", padx=(0, 6))
        for value, label in (("solid", "Solid"), ("liquid", "Liquid"), ("gas", "Gas"),
                             ("", "Not stated")):
            ttk.Radiobutton(phase, text=label, value=value, variable=self.mix_phase).pack(
                side="left", padx=(0, 8))
        colours = ttk.Frame(box, style="Page.TFrame")
        colours.pack(anchor="w", pady=(6, 0))
        ttk.Label(colours, text="Its colour").pack(side="left", padx=(0, 6))
        self.colour_box = ttk.Frame(colours, style="Page.TFrame")
        self.colour_box.pack(side="left")
        self._paint_colours()
        ttk.Checkbutton(box, text="Keep it in my catalog, on this computer, for every study.",
                        variable=self.mix_keep).pack(anchor="w", pady=(8, 0))
        ttk.Label(box, style="Muted.TLabel", wraplength=290, justify="left",
                  text="This study keeps its own copy: a later change in the catalog is "
                       "said here, never applied.").pack(anchor="w")
        if self._mix_problem:
            ttk.Label(box, text=self._mix_problem, style="Muted.TLabel",
                      foreground=theme.DANGER, wraplength=290, justify="left").pack(anchor="w")
        self._message("mix", box)
        row = ttk.Frame(box, style="Page.TFrame")
        row.pack(anchor="w", pady=(6, 0))
        self.mix_apply = ttk.Button(row, text="", style="Accent.TButton",
                                    command=self.apply_mix)
        self.mix_apply.pack(side="left")
        ttk.Button(row, text="Cancel", style="Small.TButton",
                   command=lambda: self._paint_fill("summary")).pack(side="left", padx=(8, 0))
        ttk.Label(box, text="AS YOU TYPE, IT READS AS", style="Field.TLabel").pack(
            anchor="w", pady=(12, 2))
        self.preview_box = ttk.Frame(box, style="Page.TFrame")
        self.preview_box.pack(anchor="w", fill="x")
        for var in (self.mix_name, self.mix_keep):
            var.trace_add("write", lambda *a: self._paint_apply())
        for var in (self.mix_basis, self.mix_density, self.mix_phase, self.mix_colour):
            var.trace_add("write", lambda *a: self._soon("preview", self._paint_preview))
        self._paint_total()
        self._paint_apply()
        self._paint_preview()

    def _paint_apply(self):
        button = getattr(self, "mix_apply", None)
        if button is None or not button.winfo_exists():
            return
        _i, _v, placed = self._target()
        if self.mix_name.get().strip() and self.mix_keep.get():
            text = f"Save to my catalog and fill {placed}"
        else:
            text = f"Fill {placed} with it"
        button.configure(text=text)

    def _paint_colours(self):
        box = getattr(self, "colour_box", None)
        if box is None or not box.winfo_exists():
            return
        for child in box.winfo_children():
            child.destroy()
        for colour in theme.MATERIAL_SWATCHES:
            mark = g4materialui.swatch(box, colour, None, size=18,
                                       selected=colour == self.mix_colour.get())
            mark.pack(side="left", padx=(0, 3))
            mark.bind("<Button-1>", lambda e, c=colour: self._pick_colour(c))

    def _pick_colour(self, colour):
        self.mix_colour.set(colour)
        self._paint_colours()

    def _add_mix_row(self):
        self._mix_rows.append([tk.StringVar(value=""), tk.StringVar(value="")])
        self._paint_fill("mix")

    def _drop_mix_row(self, index):
        if len(self._mix_rows) > 1:
            del self._mix_rows[index]
        self._paint_fill("mix")

    def _paint_total(self):
        label = getattr(self, "mix_total", None)
        if label is None or not label.winfo_exists():
            return
        try:
            total = sum(float(a.get()) for n, a in self._mix_rows if n.get().strip())
            label.configure(text=f"Total {total:.4g}%",
                            foreground=theme.TEXT_MUTED if abs(total - 100) <= 0.01
                            else theme.DANGER)
        except ValueError:
            label.configure(text="Total: an amount does not read", foreground=theme.DANGER)

    def _read_mix(self):
        """The rows as (components, density); ValueError with the sentence
        that says what does not read."""
        library = self.ws.library()
        components = []
        for name_var, amount_var in self._mix_rows:
            name, amount = name_var.get().strip(), amount_var.get().strip()
            if not name:
                continue
            try:
                value = float(amount)
            except ValueError:
                raise ValueError(f"{name}: {amount!r} is not an amount.") from None
            if not value > 0 or value == float("inf"):
                raise ValueError(f"{name}: the amount must be above 0.")
            try:
                molecule = library.get(name) or g4molecule.lookup(name)
            except (KeyError, ValueError, g4molecule.FormulaError) as e:
                raise ValueError(f"{name}: {e}") from None
            components.append((molecule, value))
        text = self.mix_density.get().strip()
        try:
            density = float(text) if text else None
        except ValueError:
            raise ValueError(f"Density: {text!r} is not a number.") from None
        if density is not None and not density > 0:
            raise ValueError("The density must be above 0.")
        return components, density

    def preview(self):
        """What the rows read as, as they are typed: {"segments" (the bar's,
        or None), "why" (what does not read), "mixture", "fractions"}."""
        try:
            components, density = self._read_mix()
            if not components:
                raise ValueError("name at least one part.")
            mixture = g4molecule.Mixture(components, density, self.mix_basis.get())
            if self.mix_phase.get():
                mixture.state_phase(self.mix_phase.get())
            fractions = mixture.element_mass_fractions()
        except (ValueError, g4props.PropertyError) as e:
            return {"segments": None, "why": f"As typed it does not read: {e}",
                    "mixture": None, "fractions": None}
        return {"segments": g4materialui.bar_segments(fractions, 290), "why": "",
                "mixture": mixture, "fractions": fractions}

    def _paint_preview(self):
        self._cancel("preview")
        box = getattr(self, "preview_box", None)
        if box is None or not box.winfo_exists():
            return
        for child in box.winfo_children():
            child.destroy()
        _i, _v, placed = self._target()
        seen = self.preview()
        if seen["mixture"] is None:
            ttk.Label(box, text=seen["why"], style="Muted.TLabel", wraplength=290,
                      justify="left").pack(anchor="w")
            return
        mixture = seen["mixture"]
        name = self.mix_name.get().strip() or "This body's own mix"
        ttk.Label(box, style="Muted.TLabel", wraplength=290, justify="left",
                  text=self._parts_text([(m.name, x) for m, x in mixture.components],
                                        "mole") + " · " + (mixture.phase or "phase not stated")
                       + " · " + g4materialui.density_text(mixture)).pack(anchor="w")
        self._card(box, name, mixture, self.mix_colour.get(), placed)

    def apply_mix(self):
        """The rows as what fills the body, when they read and add up to 100%.
        Rows left as they were shown change nothing. Named, it is a material
        of the study's table - kept in your catalog too while that is ticked;
        blank, a mix of the body's own (M5b)."""
        if self._mix_state() == self._mix_shown:
            self._say("mix", "")
            self._paint_fill("summary")
            return False
        try:
            components, density = self._read_mix()
        except ValueError as e:
            self._say("mix", str(e))
            return False
        if not components:
            self._say("mix", "Name at least one part, pick a material, or empty it.")
            return False
        total = sum(v for _m, v in components)
        if abs(total - 100) > 0.01:
            self._say("mix", f"The parts add up to {total:.4g}%, not 100%.")
            return False
        mixture, note = g4molecule.picked_mixture(self._mix_origin, components, density,
                                                  self.mix_basis.get())
        name = self.mix_name.get().strip()
        if not name:
            return self._set_mixture(mixture, note, self._mix_origin if note else None,
                                     leave=True, phase_chosen=self.mix_phase.get())
        return self._save_named(name, mixture, note)

    def _save_named(self, name, mixture, note):
        """`mixture` as the material `name`: kept in the catalog first while
        that is ticked - refused, and nothing written, where the catalog holds
        another material by that name or changed since this page read it -
        then the study's copy, for every body naming it and this one."""
        region = self._region()
        _i, _v, placed = self._target()
        if region is None:
            return False
        spec = self.ws.spec
        editing = self._mix_editing == name
        if name in spec.materials and not editing:
            self._say("mix", f"This study already holds a material named {name}: pick it "
                             "from your materials, or give this one another name.")
            return False
        said = self._carry_stated(region.mixture, mixture, placed,
                                  None if editing else name,
                                  phase_chosen=self.mix_phase.get())
        if self.mix_phase.get() and getattr(mixture, "stated_phase", None) is None:
            mixture.state_phase(self.mix_phase.get())
        was = spec.materials.get(name) if editing else None
        entry = self._entry_for(name, mixture, was, self.mix_colour.get())
        kept = None
        if self.mix_keep.get():
            catalog, problem = self._read_catalog()
            if catalog is None:
                self._say("mix", problem)
                return False
            read = self._mix_read.get(name)
            on_disk = catalog.entries.get(name)
            if (on_disk or {}).get("digest") != read:
                self._say("mix", str(g4materials.CatalogConflict(
                    name, read, (on_disk or {}).get("digest"))))
                return False
            if on_disk is not None and on_disk["digest"] != entry["digest"] and not editing:
                self._say("mix", f"{name} is already in your catalog as another material: "
                                 "pick it from your materials, or give this one another "
                                 "name.")
                return False
            if on_disk is None or on_disk["digest"] != entry["digest"] \
                    or on_disk.get("colour") != entry["colour"]:
                try:
                    g4materials.keep(entry, self._mix_read)
                except g4materials.CatalogError as e:
                    self._say("mix", str(e))
                    return False
                self._mix_read = g4materials.read_catalog().digests()
                kept = (f"{name} is kept in your materials catalog on this computer, for "
                        "every study.")
        self._say("mix", "")
        held = spec.materials.get(name)
        if getattr(region, "material_name", None) == name and held is not None \
                and held["digest"] == entry["digest"] and held.get("colour") == entry["colour"]:
            if kept:
                self._notes[placed] = kept
            self._paint_fill("summary")
            return bool(kept)
        self.undo_stack.append(self._snapshot())
        if not self._put_named(name, entry, also=region, say="mix"):
            return False
        self._notes[placed] = " ".join(s for s in (note, said, kept) if s) or None
        self._origins[placed] = None
        self.ws._refresh_regions()
        self._paint_fill("summary")
        self._paint_undo()
        return True

    def _set_mixture(self, mixture, note, origin, drop_for=None, leave=False,
                     phase_chosen=_FORM):
        """What fills the body, with Undo; the backend's note, if any, shown.
        What was stated for it - its phase, its values - is kept by a mix edit,
        and dropped when `drop_for` names what takes its place (another
        material picked; a material's measured values taken, Gate's G1);
        either is said by name (review 12, N4: a mix edit dropped a stated
        phase and nothing was said). A body a named material fills: an edit
        of that material, for every body naming it - unless `leave`, when the
        body takes a mixture of its own and leaves the name (M5b)."""
        region = self._region()
        _i, _v, placed = self._target()
        if region is None:
            return False
        said = self._carry_stated(region.mixture, mixture, placed, drop_for, phase_chosen)
        note = " ".join(s for s in (note, said) if s) or None
        self._say("mix", "")
        named = getattr(region, "material_name", None)
        if named and not leave:
            return self._edit_named(region, mixture, note)
        if not named and region.mixture is not None \
                and mixture.to_dict() == region.mixture.to_dict() \
                and self._notes.get(placed) == note:
            self._paint_fill("summary")
            return False
        self.undo_stack.append(self._snapshot())
        region.set_matter(mixture)
        self._notes[placed] = note
        self._origins[placed] = origin
        self.ws._refresh_regions()
        self._paint_fill("summary")
        self._paint_undo()
        return True

    # -- a named material: defined once, in the study's table (M5b, on M5a) -----
    def _bodies_naming(self, name):
        return [region for region in self.ws.spec.regions.values()
                if getattr(region, "material_name", None) == name]

    @staticmethod
    def _joined(names):
        names = list(names)
        if len(names) <= 1:
            return "".join(names)
        return ", ".join(names[:-1]) + " and " + names[-1]

    def _named_copy(self, region):
        """A fresh mixture of the material `region` names, to change and put
        back as that material."""
        return g4materialui.entry_mixture(self.ws.spec.materials[region.material_name],
                                          self.ws.library())

    def _entry_for(self, name, mixture, was=None, colour=None):
        """`mixture` as an entry named `name` (g4materials.entry_of, its
        digest by the rule): the person's own molecules it uses go with it;
        an edit keeps when the material was made."""
        held = dict((was or {}).get("molecules") or {})
        own = self.ws.spec.molecules
        molecules = {}
        for molecule in mixture.molecules():
            if molecule.name in own:
                molecules[molecule.name] = own[molecule.name].to_dict()
            elif molecule.name in held:
                molecules[molecule.name] = held[molecule.name]
        now = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        return g4materials.entry_of(
            name, mixture.to_dict(True), molecules,
            colour if colour is not None else (was or {}).get("colour"),
            made=(was or {}).get("made") or now, changed=now)

    def _put_named(self, name, entry, also=None, say="fill"):
        """`entry` as the study's copy of `name` - every body naming it
        resolved again from it - and `also` named by it, through the
        backend's doors alone (SystemSpec.put_material and name_material,
        Gate's ruling 8; a material no body names is not written, M5a's
        rule). Refused: said by name under `say`, nothing changed, and the
        Undo step the caller took taken back; False."""
        spec = self.ws.spec
        try:
            spec.put_material(name, entry)
        except g4materials.CatalogError as e:
            self.undo_stack.pop()
            self._say(say, str(e))
            return False
        if also is not None:
            spec.name_material(also, name)
        return True

    def _edit_named(self, region, mixture, note=None):
        """`mixture` as the material `region` names, for every body naming
        it; one Undo step."""
        _i, _v, placed = self._target()
        name = region.material_name
        was = self.ws.spec.materials.get(name)
        entry = self._entry_for(name, mixture, was)
        if was is not None and entry["digest"] == was["digest"] \
                and self._notes.get(placed) == note:
            self._paint_fill("summary")
            return False
        self.undo_stack.append(self._snapshot())
        if not self._put_named(name, entry, say="mix"):
            return False
        self._notes[placed] = note
        self.ws._refresh_regions()
        self._paint_fill("summary")
        self._paint_undo()
        return True

    def fill_with_named(self, name):
        """Fill the body with your material `name`: the study's copy where it
        holds one, else the catalog's, kept as the study's own. What was
        stated for the body gives way to the material's, each named."""
        region = self._region()
        _i, _v, placed = self._target()
        if region is None:
            return False
        entry = self.ws.spec.materials.get(name)
        if entry is None:
            catalog, problem = self._read_catalog()
            entry = catalog.entries.get(name) if catalog is not None else None
            if entry is None:
                self._say("pick", problem or f"{name} is not in your catalog now.")
                return False
        if getattr(region, "material_name", None) == name:
            self._paint_fill("summary")
            return False
        said = self._carry_stated(region.mixture, None, placed, drop_for=name)
        self.undo_stack.append(self._snapshot())
        if not self._put_named(name, entry, also=region, say="pick"):
            return False
        self._notes[placed] = said
        self._origins[placed] = None
        self.ws._refresh_regions()
        self._paint_fill("summary")
        self._paint_undo()
        return True

    def _named_lines(self, box, name):
        """Who shares the material, and what this computer's catalog holds of
        it - said, never applied; each way to act on it a button."""
        users = [r.name for r in self._bodies_naming(name)]
        if len(users) > 1:
            ttk.Label(box, style="Muted.TLabel", wraplength=290, justify="left",
                      text=f"{name} fills {self._joined(users)}: a change to it changes "
                           f"{'both' if len(users) == 2 else 'all ' + str(len(users))}."
                      ).pack(anchor="w", pady=(6, 0))
        copy_ = self.ws.spec.materials.get(name)
        catalog, problem = self._read_catalog()
        act = None
        self._shown_version = None
        if catalog is None:
            text = f"{problem}: this study runs on its own copy of {name}."
        elif name not in catalog.entries:
            text = (f"{name} is not in your materials catalog on this computer: the study "
                    "runs on its own copy. Nothing is added to your catalog unasked.")
            act = ("Keep it in my catalog", self.keep_in_catalog)
        elif copy_ is not None and catalog.entries[name]["digest"] != copy_["digest"]:
            text = g4materials.differences_said(name, copy_, catalog.entries[name]) + "."
            act = ("Take the catalog's version", self.take_catalog_version)
            # the version whose differences are said: Take puts this one
            # (review 27, AF2)
            self._shown_version = (name, catalog.entries[name])
        else:
            text = f"{name} is in your materials catalog as this study holds it."
        ttk.Label(box, text=text, style="Muted.TLabel", wraplength=290,
                  justify="left").pack(anchor="w", pady=(6, 0))
        if act is not None:
            ttk.Button(box, text=act[0], style="Small.TButton", command=act[1]).pack(
                anchor="w", pady=(4, 0))

    def keep_in_catalog(self):
        """The study's copy of the material this body names, kept in your
        catalog - asked, never done unasked. The study does not change."""
        region = self._region()
        name = getattr(region, "material_name", None)
        entry = self.ws.spec.materials.get(name) if name else None
        catalog, problem = self._read_catalog()
        if entry is None or catalog is None or name in catalog.entries:
            if problem:
                self._say("fill", problem)
            return False
        try:
            g4materials.keep(entry, catalog.digests())
        except g4materials.CatalogError as e:
            self._say("fill", str(e))
            return False
        self._paint_fill("summary")
        return True

    def take_catalog_version(self):
        """Your catalog's version of the material this body names - the one
        whose differences the body showed - as the study's copy, for every
        body naming it: an edit, with Undo. Changed in the catalog since it
        was shown: said, shown again, nothing taken (review 27, AF2)."""
        region = self._region()
        name = getattr(region, "material_name", None)
        shown = getattr(self, "_shown_version", None)
        if not name or shown is None or shown[0] != name:
            return False
        theirs = shown[1]
        catalog, problem = self._read_catalog()
        now = catalog.entries.get(name) if catalog is not None else None
        if now is None or now["digest"] != theirs["digest"]:
            self._paint_fill("summary")
            self._say("fill", problem or (
                f"{name} is not in your catalog now: nothing was taken." if now is None
                else f"{name} changed in your catalog since it was shown here: nothing "
                     "was taken - what it holds now is shown above."))
            return False
        if theirs["digest"] == self.ws.spec.materials[name]["digest"]:
            return False
        self.undo_stack.append(self._snapshot())
        if not self._put_named(name, theirs):
            return False
        self.ws._refresh_regions()
        self._paint_fill("summary")
        self._paint_undo()
        return True

    def remove_from_catalog(self, name):
        """`name` out of your catalog on this computer, asked first. Studies
        that name it keep their own copy."""
        if not messagebox.askyesno(
                "Remove from my catalog",
                f"Remove {name} from your materials catalog on this computer? Every "
                "study that uses it keeps its own copy.", parent=self):
            return False
        read = getattr(self, "_list_read", None) or {}
        if name not in read:
            self._say("pick", f"{name} is not in your catalog as this list read it.")
            return False
        try:
            g4materials.remove(name, read)
        except g4materials.CatalogError as e:
            self._refresh_library()          # the list as the catalog is now
            self._say("pick", str(e))
            return False
        self._picked = None
        self._refresh_library()
        return True

    @staticmethod
    def _carry_stated(old, new, body, drop_for=None, phase_chosen=_FORM):
        """What was stated for `old` - its phase, each value with its source -
        put on `new`, unless `drop_for` names what takes its place; the
        sentence that says what was kept or dropped, each by name and with
        every digit it has, or None. `phase_chosen`, where the define page
        asked the phase (M5b), is the phase `new` is in: its own word, or ""
        for none stated - kept, changed or dropped, and said."""
        keep = drop_for is None
        phase = getattr(old, "stated_phase", None)
        values = sorted((getattr(old, "stated", None) or {}).items())
        chosen = None if phase_chosen is BodyPanel._FORM else (phase_chosen or None)
        if phase_chosen is not BodyPanel._FORM and keep and chosen:
            same = phase is not None and phase[0] == chosen
            new.state_phase(chosen, phase[1] if same else "stated by you")
        if not phase and not values:
            return None
        kept, dropped = [], []
        if phase_chosen is not BodyPanel._FORM and keep:
            if phase and chosen == phase[0]:
                kept.append(f"phase {chosen}")
            elif chosen and phase:
                kept.append(f"phase {chosen} (was {phase[0]})")
            elif phase:
                dropped.append(f"phase {phase[0]}")
        elif phase:
            if keep:
                new.state_phase(*phase)
            (kept if keep else dropped).append(f"phase {phase[0]}")
        for name, (value, source, when) in values:
            words = f"{name} {value!r}"
            if not keep:
                dropped.append(words)
                continue
            try:
                new.state(name, value, source, when)
                kept.append(words)
            except g4props.PropertyError:
                dropped.append(words)
        said = []
        if kept:
            said.append(f"Kept what was stated for {body}: {', '.join(kept)}.")
        if dropped:
            said.append(f"What was stated for {body} is not carried to "
                        f"{drop_for or 'it'}: "
                        f"{', '.join(dropped)} - state it again if it still holds.")
        return " ".join(said)

    def _section_behaviour(self):
        self._heading("BEHAVIOUR")
        region = self.ws.spec.regions.get(self.current)
        self.flag_vars = {}
        for key, label in (("chemistry", "Reactions run here"),
                           ("fixed_temperature", "Held at its starting temperature"),
                           ("damage", "Collects displacement damage"),
                           ("defect_kinetics", "...and solves vacancy/interstitial kinetics")):
            var = tk.BooleanVar(value=bool(getattr(region, key, False)))
            self.flag_vars[key] = var
            ttk.Checkbutton(self.inner, text=label, variable=var,
                            command=lambda k=key: self.commit(k, self.flag_vars[k].get())
                            ).pack(anchor="w", padx=(22 if key == "defect_kinetics" else 4, 0))

    def _say(self, key, text):
        label = self.messages.get(key)
        if label is not None and label.winfo_exists():
            label.configure(text=text)

    # -- changing --------------------------------------------------------------
    def _snapshot(self):
        # the study's table of named materials goes with its bodies (M5b): an
        # Undo of a fill or of an edit of a material takes back both
        return (copy.deepcopy(self.ws.spec.config), copy.deepcopy(self.ws.spec.regions),
                self.current, dict(self._notes), dict(self._origins),
                copy.deepcopy(self.ws.spec.materials))

    def _paint_undo(self):
        self.undo_button.state(["!disabled"] if self.undo_stack else ["disabled"])

    def undo(self):
        """One step back: the configuration and every body as they were."""
        if not self.undo_stack:
            return
        self._cancel_all()            # a value still waiting is not applied over it
        config, regions, name, self._notes, self._origins, materials = self.undo_stack.pop()
        live = self.ws.spec.config
        live.clear()
        live.update(config)
        # the bodies and the table go back through the backend's door, which
        # derives what reading refused again (Gate's ruling 10)
        self.ws.spec.restore_matter(regions, materials)
        self.ws._geometry_changed()
        if name != self.OUTSIDE:
            self.ws._select_body(name)
        self.show(name, force=True)
        self._paint_undo()

    def commit(self, key, value):
        """Apply one field's value to the model, if it reads and g4gen would
        take it; otherwise say why and change nothing. True if applied."""
        self._cancel(key)
        index, volume, placed = self._target()
        if volume is None:
            return False
        if key in ("chemistry", "fixed_temperature", "damage", "defect_kinetics",
                   "temperature"):
            return self._commit_region(key, value)
        import copy
        new = copy.deepcopy(volume)
        problem = self._change_volume(new, key, value)
        message_key = ("name" if key == "name" else
                       "place" if key in ("mother", "pos_x", "pos_y", "pos_z", "pos_unit")
                       else "size")
        if problem is None and new == volume:
            self._say(message_key, "")
            return False                     # nothing changed
        if problem is None:
            candidate = copy.deepcopy(self.ws.spec.config)
            g4placement.replace_described(candidate, volume["name"], new)
            if new["name"] != volume["name"]:     # as _apply_volume carries it
                for other in g4placement.described(candidate):
                    if other.get("mother") == volume["name"]:
                        other["mother"] = new["name"]
            before = set(g4gen._validate(self.ws.spec.config, writes=False))
            fresh = [e for e in g4gen._validate(candidate, writes=False) if e not in before]
            problem = fresh[0] if fresh else None
        if problem is not None:
            self._say(message_key, problem)
            return False
        self._say(message_key, "")
        self.undo_stack.append(self._snapshot())
        new_name = self.ws._apply_volume(index, new)
        if new_name != volume["name"]:
            placed = (new_name if placed == volume["name"]
                      else new_name + placed[len(volume["name"]):])
        if not self._flushing:
            self.ws._select_body(placed)
            self.show(placed, force=key == "shape")
        self._paint_undo()
        return True

    def _change_volume(self, new, key, value):
        """Write `value` into the copy `new`; the reason it cannot be, or None."""
        params = new.setdefault("params", {})
        if key == "name":
            name = str(value).strip()
            if not name:
                return "A body needs a name."
            if "#" in name:
                return "A name holds no '#': it marks a repeated body's number."
            taken = set(self.ws._volume_names()) | set(
                g4placement.instance_table(self.ws.spec.config))
            if name != new["name"] and (name in taken or name == "World"):
                return f"{name} is taken."
            new["name"] = name
            return None
        if key == "shape":
            if value == new.get("shape"):
                return None
            new["params"] = self._reshaped(new.get("shape"), params, value)
            new["shape"] = value
            return None
        if key in ("unit", "pos_unit", "mother"):
            new[key] = value
            return None
        if key.startswith("pos_"):
            try:
                number = float(value)
            except ValueError:
                return f"{value!r} is not a number."
            if number != number or number in (float("inf"), float("-inf")):
                return f"{value!r} is not a number."
            pos = new.setdefault("pos", {"x": 0.0, "y": 0.0, "z": 0.0})
            if float(pos.get(key[4:], 0.0)) == number:
                return None
            pos[key[4:]] = number
            return None
        lengths = {k: (label, factor) for k, label, factor
                   in self.LENGTHS.get(new.get("shape"), ())}
        if key in lengths:
            label, factor = lengths[key]
            try:
                number = float(value)
            except ValueError:
                return f"{label}: {value!r} is not a number."
            if not (number == number and abs(number) != float("inf")):
                return f"{label}: {value!r} is not a number."
            if key == "rmin":
                if number < 0:
                    return "The inner radius cannot be below 0."
            elif number <= 0:
                return f"{label} must be above 0."
            stored = number / factor
            # An absent key is shown as 0 (an inner radius a file never wrote);
            # passing over it writes nothing, so the file keeps its keys (C1).
            if float(params.get(key, 0.0)) == stored:
                return None
            params[key] = stored
            if float(params.get("rmin", 0.0)) >= float(params.get("rmax", float("inf"))):
                return "The inner radius must be smaller than the outer one."
            return None
        return f"{key} is not edited here."

    @staticmethod
    def _reshaped(old, params, shape):
        """Sizes for a new shape, from the old one's: the body keeps about its size."""
        r = max(float(params.get(k, 0.0)) for k in ("half_x", "half_y", "rmax")) or 5.0
        half_z = float(params.get("half_z", r))
        if shape == "box":
            return {"half_x": r, "half_y": r, "half_z": half_z}
        if shape == "tube":
            return {"rmin": 0.0, "rmax": r, "half_z": half_z}
        return {"rmin": 0.0, "rmax": r}

    def _commit_region(self, key, value):
        region = self.ws.spec.regions.get(self.current)
        if region is None:
            return False
        if key == "temperature":
            try:
                number = float(value)
            except ValueError:
                self._say("fill", f"Temperature: {value!r} is not a number.")
                return False
            if not number > 0 or number == float("inf"):
                self._say("fill", "The temperature must be above 0 K.")
                return False
            if number == region.temperature:
                return False
            self._say("fill", "")
            self.undo_stack.append(self._snapshot())
            region.temperature = number
        else:
            if bool(getattr(region, key)) == bool(value):
                return False
            self.undo_stack.append(self._snapshot())
            setattr(region, key, bool(value))
        self.ws._refresh_regions()
        self._paint_summary()
        self._paint_undo()
        return True

    def empty(self):
        """Nothing in it: no matter, and Geant4 sees vacuum (G4_Galactic)."""
        import copy
        index, volume, placed = self._target()
        region = self.ws.spec.regions.get(placed) if placed else None
        if volume is None or region is None:
            return False
        if region.mixture is None and (volume.get("material") == self.EMPTY
                                       or placed != volume["name"]):
            return False
        self.undo_stack.append(self._snapshot())
        region.set_matter(None)
        self._notes.pop(placed, None)
        self._origins.pop(placed, None)
        if volume.get("material") != self.EMPTY and placed == volume["name"]:
            # A body a repeat places shares its description's material with
            # the others; only what fills this one is emptied.
            new = copy.deepcopy(volume)
            new["material"] = self.EMPTY
            self.ws._apply_volume(index, new)
            self.ws._select_body(placed)
        else:
            self.ws._refresh_regions()
        self.show(placed, force=True)
        self._paint_undo()
        return True

    def focus_fill(self):
        """A double-click on a body: its library, ready to search."""
        if getattr(self, "fill_box", None) is not None and self.fill_box.winfo_exists():
            self._paint_fill("library")
            self.lib_search.focus_set()

    # -- a new part, named first (stage 7b, M5b; the project owner's screen 1) -------------
    NEW = "\x00new"                  # the panel's name for the part being added
    NEW_LENGTHS = {"half_x": 5.0, "half_y": 5.0, "half_z": 5.0, "rmin": 0.0, "rmax": 5.0}
    DRAFT = "(the new part)"          # what the view calls it while its name is not free

    def start_new_part(self, shape="box"):
        """Ask the new part's name first - a ready one offered, typed over or
        kept - then its shape, its size and where it is, drawn as it is
        typed. Nothing is added until Next."""
        self._before_new = self.current if self.current != self.NEW else None
        self.new_name = tk.StringVar(value=self.ws._ready_name())
        self.new_shape = tk.StringVar(value=shape)
        self.new_unit = tk.StringVar(value="cm")
        self.new_lengths = {key: tk.StringVar(value=shown_length(
            value, 2.0 if key.startswith("half_") else 1.0))
            for key, value in self.NEW_LENGTHS.items()}
        self.new_pos = {axis: tk.StringVar(value="0") for axis in ("x", "y", "z")}
        self.new_mother = tk.StringVar(value="World")
        for var in ([self.new_name, self.new_unit, self.new_mother]
                    + list(self.new_lengths.values()) + list(self.new_pos.values())):
            var.trace_add("write", lambda *a: self._soon("draft", self.redraw_draft))
        self.show(self.NEW, force=True)
        self.redraw_draft()

    def _show_new_part(self):
        ttk.Label(self.inner, text="A NEW PART", style="Field.TLabel").pack(
            anchor="w", padx=4, pady=(4, 2))
        ttk.Label(self.inner, text="What do you call it?", style="Heading.TLabel").pack(
            anchor="w", padx=4)
        name = ttk.Entry(self.inner, textvariable=self.new_name, width=28)
        name.pack(anchor="w", padx=4, pady=(4, 0), fill="x")
        name.focus_set()
        name.select_range(0, "end")
        ttk.Label(self.inner, text="A ready name - type over it, or keep it and go on.",
                  style="Muted.TLabel").pack(anchor="w", padx=4)
        self._message("new_name")
        self._heading("ITS SHAPE")
        row = ttk.Frame(self.inner, style="Page.TFrame")
        row.pack(anchor="w", padx=4, fill="x")
        for value, label in (("box", "Box"), ("tube", "Tube"), ("sphere", "Sphere")):
            ttk.Radiobutton(row, text=label, value=value, variable=self.new_shape,
                            command=self._new_shape_changed).pack(side="left", padx=(0, 10))
        ttk.Button(row, text="From a CAD file...", style="Small.TButton",
                   command=self._new_from_cad).pack(side="left")
        self.new_size_box = ttk.Frame(self.inner, style="Page.TFrame")
        self.new_size_box.pack(anchor="w", padx=4, pady=(6, 0))
        self._paint_new_size()
        self._message("new_size")
        self._heading("WHERE IT IS")
        grid = ttk.Frame(self.inner, style="Page.TFrame")
        grid.pack(anchor="w", padx=4)
        for column, axis in enumerate(("x", "y", "z")):
            ttk.Label(grid, text=axis).grid(row=0, column=2 * column, sticky="w")
            ttk.Entry(grid, textvariable=self.new_pos[axis], width=6,
                      style="Data.TEntry").grid(row=0, column=2 * column + 1, sticky="w",
                                                padx=(4, 10), pady=2)
        ttk.Label(grid, text="Inside").grid(row=1, column=0, sticky="w", pady=2)
        ttk.Combobox(grid, textvariable=self.new_mother, state="readonly", width=18,
                     values=["World"] + self.ws._volume_names()).grid(
            row=1, column=1, columnspan=5, sticky="w", padx=(4, 0), pady=2)
        self._message("new_place")
        buttons = ttk.Frame(self.inner, style="Page.TFrame")
        buttons.pack(anchor="w", padx=4, pady=(12, 0))
        ttk.Button(buttons, text="Cancel", style="Small.TButton",
                   command=self.cancel_new_part).pack(side="left")
        ttk.Button(buttons, text="Next: what fills it?", style="Accent.TButton",
                   command=self.next_part).pack(side="left", padx=(8, 0))

    def _paint_new_size(self):
        box = getattr(self, "new_size_box", None)
        if box is None or not box.winfo_exists():
            return
        for child in box.winfo_children():
            child.destroy()
        lengths = self.LENGTHS[self.new_shape.get()]
        for i, (key, label, _factor) in enumerate(lengths):
            ttk.Label(box, text=label).grid(row=i, column=0, sticky="w", pady=2)
            ttk.Entry(box, textvariable=self.new_lengths[key], width=10,
                      style="Data.TEntry").grid(row=i, column=1, sticky="w",
                                                padx=(8, 0), pady=2)
        ttk.Label(box, text="Unit").grid(row=len(lengths), column=0, sticky="w", pady=2)
        ttk.Combobox(box, textvariable=self.new_unit, state="readonly", width=6,
                     values=g4dialogs.UNITS_LENGTH).grid(row=len(lengths), column=1,
                                                         sticky="w", padx=(8, 0), pady=2)
        ttk.Label(box, text="Full lengths, as you would measure them.",
                  style="Muted.TLabel").grid(row=len(lengths) + 1, column=0, columnspan=2,
                                             sticky="w")

    def _new_shape_changed(self):
        self._paint_new_size()
        self.redraw_draft()

    def _new_from_cad(self):
        """A part from a CAD file: the import's own window, as the add menu's."""
        self.cancel_new_part()
        self.ws._import_part()

    def _draft(self):
        """The new part as it would be added, and what stops it: (volume,
        {message key: reason})."""
        problems = {}
        name = self.new_name.get().strip()
        taken = set(self.ws._volume_names()) | set(
            g4placement.instance_table(self.ws.spec.config))
        if not name:
            problems["new_name"] = "A part needs a name."
        elif "#" in name:
            problems["new_name"] = "A name holds no '#': it marks a repeated body's number."
        elif name in taken or name == "World":
            problems["new_name"] = f"{name} is taken."
        shape = self.new_shape.get()
        params = {}
        for key, label, factor in self.LENGTHS[shape]:
            text = self.new_lengths[key].get().strip()
            try:
                number = float(text)
            except ValueError:
                problems.setdefault("new_size", f"{label}: {text!r} is not a number.")
                continue
            if not (number == number and abs(number) != float("inf")):
                problems.setdefault("new_size", f"{label}: {text!r} is not a number.")
            elif key == "rmin" and number < 0:
                problems.setdefault("new_size", "The inner radius cannot be below 0.")
            elif key != "rmin" and number <= 0:
                problems.setdefault("new_size", f"{label} must be above 0.")
            params[key] = number / factor
        if "rmin" in params and "rmax" in params and params["rmin"] >= params["rmax"]:
            problems.setdefault("new_size", "The inner radius must be smaller than the "
                                            "outer one.")
        pos = {}
        for axis, var in self.new_pos.items():
            text = var.get().strip()
            try:
                pos[axis] = float(text)
            except ValueError:
                problems.setdefault("new_place", f"{axis}: {text!r} is not a number.")
                pos[axis] = 0.0
        volume = {"name": name, "shape": shape, "params": params,
                  "unit": self.new_unit.get(), "material": self.EMPTY,
                  "mother": self.new_mother.get() or "World", "pos": pos,
                  "pos_unit": self.new_unit.get(), "color": "0.5 0.5 0.5 0.5",
                  "sensitive": False}
        return volume, problems

    def draft_for_drawing(self):
        """The new part as the view draws it while it is typed, or None
        while a size does not read; a name not free yet is drawn as
        DRAFT."""
        if self.current != self.NEW or not hasattr(self, "new_name"):
            return None
        volume, problems = self._draft()
        if "new_size" in problems or "new_place" in problems:
            return None
        if "new_name" in problems:
            volume = dict(volume, name=self.DRAFT)
        return volume

    def redraw_draft(self):
        self._cancel("draft")
        if self.current == self.NEW:
            _volume, problems = self._draft()
            for key in ("new_name", "new_size", "new_place"):
                self._say(key, problems.get(key, ""))
        self.ws._draw_geometry()

    def next_part(self):
        """Add the part as typed - one Undo step - and ask what fills it.
        Its name, or None where something stops it (said where it is)."""
        self._cancel("draft")
        volume, problems = self._draft()
        if not problems:
            candidate = copy.deepcopy(self.ws.spec.config)
            g4placement.add_described(candidate, volume)
            before = set(g4gen._validate(self.ws.spec.config, writes=False))
            fresh = [e for e in g4gen._validate(candidate, writes=False) if e not in before]
            if fresh:
                problems["new_size"] = fresh[0]
        for key in ("new_name", "new_size", "new_place"):
            self._say(key, problems.get(key, ""))
        if problems:
            return None
        self.current = None
        name = self.ws._add_body(volume["shape"], volume=volume)
        self._paint_fill("library")
        return name

    def cancel_new_part(self):
        """Nothing added; the body shown before, if any."""
        self._cancel("draft")
        back = getattr(self, "_before_new", None)
        self.current = None
        if back is not None and self.ws._select_body(back):
            self.show(back, force=True)
        else:
            self.show(None, force=True)
        self.ws._draw_geometry()

    # -- the outside (M4) -----------------------------------------------------
    OUTSIDE = "\x00outside"          # the panel's name for the World

    def _show_outside(self):
        """The outside: what Geant4 transports through around the bodies, and
        what it does NOT set (Gate's ruling on C7)."""
        config = self.ws.spec.config
        state = read_outside(config)
        self._outside_shown = {}
        ttk.Label(self.inner, text="OUTSIDE", style="Field.TLabel").pack(
            anchor="w", padx=4, pady=(4, 2))
        ttk.Label(self.inner, text="Everything around the bodies, out to the edge of "
                                   "the world.", style="Muted.TLabel", wraplength=290,
                  justify="left").pack(anchor="w", padx=4)
        self._heading("FILLED WITH")
        if not state["known"]:
            ttk.Label(self.inner, wraplength=290, justify="left", foreground=theme.POSITIVE,
                      text=f"Geant4 transports through {state['material']}, a material "
                           "set before the outside was chosen here. Choose a gas to "
                           "replace it.").pack(anchor="w", padx=4)
        self.outside_gas = tk.StringVar(value=state.get("gas", ""))
        gas = ttk.Combobox(self.inner, textvariable=self.outside_gas, state="readonly",
                           width=24, values=list(OUTSIDE_GASES) + [VACUUM])
        gas.pack(anchor="w", padx=4, pady=(4, 0))
        gas.bind("<<ComboboxSelected>>", lambda e: self.commit_outside())
        if state.get("nist"):
            ttk.Label(self.inner, style="Muted.TLabel", wraplength=290, justify="left",
                      text="Geant4's own air (G4_AIR), as NIST gives it at 20 C and one "
                           "atmosphere. Change a value to make it your own.").pack(
                anchor="w", padx=4, pady=(4, 0))
        if state.get("gas") not in (None, VACUUM):
            self._heading("ITS STATE")
            grid = ttk.Frame(self.inner, style="Page.TFrame")
            grid.pack(anchor="w", padx=4)
            shown_t = repr(float(state["temperature"])).removesuffix(".0")
            shown_p = pressure_text(state["pressure"]) if state["pressure"] is not None else ""
            shown_d = f"{state['density']:.10g}" if state["stated"] else ""
            self._outside_shown = {"temperature": shown_t, "pressure": shown_p,
                                   "density": shown_d}
            for row, (key, label, value, unit) in enumerate((
                    ("temperature", "Temperature", shown_t, "K"),
                    ("pressure", "Pressure", shown_p, "kPa"),
                    ("density", "Density", shown_d, "g/cm3"))):
                ttk.Label(grid, text=label).grid(row=row, column=0, sticky="w", pady=2)
                self._entry(grid, f"outside_{key}", value,
                            commit=self.commit_outside).grid(row=row, column=1,
                                                             sticky="w", padx=(8, 0))
                ttk.Label(grid, text=unit, style="Muted.TLabel").grid(
                    row=row, column=2, sticky="w", padx=(6, 0))
            self.outside_density = ttk.Label(self.inner, text="", wraplength=290,
                                             justify="left")
            self.outside_density.pack(anchor="w", padx=4, pady=(4, 0))
            self._paint_outside_density(state)
        self._message("outside")
        self._heading("WHAT IT DOES NOT SET")
        ttk.Label(self.inner, wraplength=290, justify="left",
                  text="This is what radiation travels through (Geant4). It does not set "
                       "the surroundings' temperature for heat: each heat method has its "
                       "own, under Conditions.").pack(anchor="w", padx=4)
        study = getattr(getattr(self.ws.app, "interview", None), "study", None)
        self.outside_ambients = ambient_settings(study) if study is not None else []
        for method, where, label, value, unit in self.outside_ambients:
            ttk.Label(self.inner, style="Muted.TLabel", wraplength=290, justify="left",
                      text=f"{method} in {where}: {label} {value:g} {unit}").pack(
                anchor="w", padx=(14, 4))
        self._heading("SIZE OF THE WORLD")
        world = config.get("world") or {}
        grid = ttk.Frame(self.inner, style="Page.TFrame")
        grid.pack(anchor="w", padx=4)
        for column, axis in enumerate("xyz"):
            self._entry(grid, f"world_{axis}", shown_length(world.get(f"half_{axis}", 0.0), 2.0),
                        width=6, commit=lambda a=axis: self.commit_world(a)).grid(
                row=0, column=column, sticky="w", padx=(0, 4))
        ttk.Label(grid, text=world.get("unit", "m"), style="Muted.TLabel").grid(
            row=0, column=3, sticky="w")
        ttk.Label(self.inner, text="Full lengths; the file keeps half of each.",
                  style="Muted.TLabel").pack(anchor="w", padx=4)
        self._message("world")

    def _paint_outside_density(self, state):
        """How the density was found, and when the ideal gas is not to be trusted."""
        if state.get("stated"):
            self.outside_density.configure(foreground=theme.TEXT, text=(
                "Density: YOURS, stated by hand. The pressure is not worked out from "
                "it; clear the density to work it out from the pressure again."))
            return
        rho = state["density"]
        text = (f"Density, worked out as an ideal gas: {rho * 1000:.4g} kg/m3 "
                f"(trusted while the gas is within {IDEAL_GAS_WITHIN:.0%} of ideal "
                "by its second virial coefficient).")
        colour = theme.TEXT_MUTED
        if not state.get("nist"):
            departure = ideal_gas_departure(state["gas"], state["temperature"],
                                            state["pressure"])
            if abs(departure) > IDEAL_GAS_WITHIN:
                text += (f" At this state it is {abs(departure):.0%} from ideal: too near "
                         "condensation or too dense for this density. State the "
                         "density yourself.")
                colour = theme.POSITIVE
        self.outside_density.configure(foreground=colour, text=text)

    def commit_outside(self):
        """The outside's gas, temperature, pressure or a stated density, when
        they read and g4gen takes them; shown values passed over change nothing."""
        for key in ("outside_temperature", "outside_pressure", "outside_density"):
            self._cancel(key)
        config = self.ws.spec.config
        state = read_outside(config)
        gas = self.outside_gas.get()
        if not gas:
            return False
        fresh_start = state.get("gas") == VACUUM or not state["known"]
        if gas == state.get("gas") and state["known"] and gas != VACUUM:
            typed = {k: getattr(self, f"var_outside_{k}").get().strip()
                     for k in ("temperature", "pressure", "density")}
            if typed == self._outside_shown:
                self._say("outside", "")
                return False
        elif gas == state.get("gas") and gas == VACUUM:
            return False
        import copy
        candidate = copy.deepcopy(config)
        try:
            if gas == VACUUM:
                write_outside(candidate, gas)
            else:
                fields = {k: getattr(self, f"var_outside_{k}", None)
                          for k in ("temperature", "pressure", "density")}
                typed = ({"temperature": "293.15", "pressure": "101.325", "density": ""}
                         if fresh_start else
                         {k: (v.get().strip() if v is not None else "")
                          for k, v in fields.items()})
                temperature = float(typed["temperature"] or G4_AIR_TEMPERATURE)
                if not temperature > 0 or temperature == float("inf"):
                    raise ValueError("The temperature must be above 0 K.")
                density = None
                if typed["density"]:
                    density = float(typed["density"])
                    if not density > 0 or density == float("inf"):
                        raise ValueError("The density must be above 0.")
                pressure = None
                if density is None:
                    pressure = float(typed["pressure"] or 101.325) * 1000.0
                    if not pressure > 0 or pressure == float("inf"):
                        raise ValueError("The pressure must be above 0.")
                write_outside(candidate, gas, temperature, pressure, density)
        except ValueError as e:
            words = str(e)
            self._say("outside", words if words[:1].isupper() else
                      "A value does not read as a number.")
            return False
        before = set(g4gen._validate(config, writes=False))
        fresh = [e for e in g4gen._validate(candidate, writes=False) if e not in before]
        if fresh:
            self._say("outside", fresh[0])
            return False
        self._say("outside", "")
        self.undo_stack.append(self._snapshot())
        config.clear()
        config.update(candidate)
        self.ws._geometry_changed()
        if not self._flushing:
            self.show(self.OUTSIDE, force=True)
        self._paint_undo()
        return True

    def commit_world(self, axis):
        """One full length of the world, halved into the file."""
        self._cancel(f"world_{axis}")
        config = self.ws.spec.config
        world = config.setdefault("world", {})
        text = getattr(self, f"var_world_{axis}").get().strip()
        try:
            number = float(text)
        except ValueError:
            self._say("world", f"{text!r} is not a number.")
            return False
        if not number > 0 or number == float("inf"):
            self._say("world", "The world's lengths must be above 0.")
            return False
        if float(world.get(f"half_{axis}", 0.0)) == number / 2.0:
            self._say("world", "")
            return False
        import copy
        candidate = copy.deepcopy(config)
        candidate["world"][f"half_{axis}"] = number / 2.0
        before = set(g4gen._validate(config, writes=False))
        fresh = [e for e in g4gen._validate(candidate, writes=False) if e not in before]
        if fresh:
            self._say("world", fresh[0])
            return False
        self._say("world", "")
        self.undo_stack.append(self._snapshot())
        world[f"half_{axis}"] = number / 2.0
        self.ws._geometry_changed()
        self._paint_undo()
        return True


class SpatialWorkspace:
    """Builds and drives the System pages inside the main app window."""

    def __init__(self, app):
        self.app = app
        self.fonts = app.fonts
        self.spec = g4regions.SystemSpec.from_config(app.config_data)
        self.path = None
        # Set by whoever embeds these panels. The bodies can change from a
        # dialog at any moment, and a caller whose own controls depend on that
        # has no other way to hear about it.
        self.on_change = None

    # ==================================================================
    def pages(self):
        return [self._page_molecules(), self._page_geometry()]

    def library(self):
        """Built-in molecules plus any this model defines."""
        merged = dict(g4molecule.MOLECULES)
        merged.update(self.spec.molecules)
        return merged

    # ==================================================================
    # Molecules
    # ==================================================================
    def _page_molecules(self):
        page, content = self.app._page_frame(
            "Molecules",
            "The substances your regions are made of. Geant4 sees their atoms; "
            "the chemistry sees the molecules.")
        self.build_molecules(content)
        return page

    def build_molecules(self, content):
        """
        Fill a frame with the molecule library.

        Split out from the page so the System flow can use it as one step in a
        sequence, where the surrounding chrome belongs to the flow rather than
        to a page.
        """
        bar = ttk.Frame(content, style="Page.TFrame")
        bar.pack(fill="x", pady=(0, 10))
        ttk.Button(bar, text="New molecule", style="Accent.TButton",
                   command=self._new_molecule).pack(side="left")
        ttk.Button(bar, text="Edit", style="Small.TButton",
                   command=self._edit_molecule).pack(side="left", padx=(8, 0))
        ttk.Button(bar, text="Delete", style="Small.TButton",
                   command=self._delete_molecule).pack(side="left", padx=(8, 0))
        ttk.Button(bar, text="Reactions and yields...", style="Small.TButton",
                   command=self._edit_reactions).pack(side="left", padx=(24, 0))
        ttk.Label(bar, text="Built-in molecules cannot be deleted, only added to.",
                  style="Muted.TLabel").pack(side="left", padx=(16, 0))

        columns = ("formula", "mass", "density", "phase", "isotopes", "note")
        self.mol_tree = ttk.Treeview(content, columns=columns, show="headings",
                                     selectmode="browse")
        for key, title, width in (("formula", "Formula", 110),
                                  ("mass", "g/mol", 80),
                                  ("density", "g/cm3", 80),
                                  ("phase", "Phase", 70),
                                  ("isotopes", "Isotopes", 210),
                                  ("note", "Notes", 300)):
            self.mol_tree.heading(key, text=title)
            self.mol_tree.column(key, width=width,
                                 anchor="e" if key in ("mass", "density") else "w")
        self.mol_tree.heading("#0", text="Name")
        self.mol_tree.pack(fill="both", expand=True)
        self.mol_tree.tag_configure("enriched", foreground=theme.VIOLET)
        self.mol_tree.bind("<Double-Button-1>", lambda e: self._edit_molecule())
        self._refresh_molecules()

    def _edit_reactions(self):
        """What the substances do to each other, once they are in a body.

        The dialog writes straight onto the spec, which is the same object the
        Geometry page saves - so a reaction set survives a save and load the
        way the mixtures do.
        """
        dialog = ReactionDialog(self.app, self.spec)
        self.app.wait_window(dialog)

    def _refresh_molecules(self):
        tree = getattr(self, "mol_tree", None)
        if tree is None or not tree.winfo_exists():
            return                   # the molecules step is not built yet
        tree.delete(*tree.get_children())
        tree.configure(show="tree headings")
        tree.column("#0", width=190)
        for name, molecule in sorted(self.library().items()):
            custom = name in self.spec.molecules
            enriched = molecule.is_enriched()
            tree.insert("", "end", text=("* " if custom else "") + name,
                        values=(molecule.formula,
                                f"{molecule.molar_mass:.3f}",
                                f"{molecule.density:g}",
                                molecule.phase,
                                molecule.enrichment_text() if enriched
                                else "natural",
                                molecule.description),
                        tags=("enriched",) if enriched else ())

    def _selected_molecule(self):
        selection = self.mol_tree.selection()
        if not selection:
            return None
        label = self.mol_tree.item(selection[0], "text")
        return label[2:] if label.startswith("* ") else label

    def _new_molecule(self):
        dialog = MoleculeDialog(self.app, None)
        self.app.wait_window(dialog)
        if dialog.result:
            self.spec.molecules[dialog.result.name] = dialog.result
            self._refresh_molecules()

    def _edit_molecule(self):
        name = self._selected_molecule()
        if not name:
            return
        molecule = self.library().get(name)
        dialog = MoleculeDialog(self.app, molecule)
        self.app.wait_window(dialog)
        if dialog.result:
            if dialog.result.name != name and name in self.spec.molecules:
                del self.spec.molecules[name]
            self.spec.molecules[dialog.result.name] = dialog.result
            self._refresh_molecules()

    def _delete_molecule(self):
        name = self._selected_molecule()
        if not name:
            return
        if name not in self.spec.molecules:
            messagebox.showinfo("Molecules",
                                f"{name} is built in, so it stays. You can add "
                                "your own version under a different name.")
            return
        del self.spec.molecules[name]
        self._refresh_molecules()

    # ==================================================================
    # Geometry
    # ==================================================================
    def _page_geometry(self):
        page, content = self.app._page_frame(
            "Geometry",
            "The bodies, filled with molecules rather than named materials.")
        self.build_geometry(content)
        return page

    def build_geometry(self, content, with_files=True):
        """
        Fill a frame with the volume table, the contents editor and the preview.

        `with_files` drops the model open/save buttons for callers that put
        those somewhere of their own.
        """
        split = ttk.Frame(content, style="Page.TFrame")
        split.pack(fill="both", expand=True)

        # The project owner's Option A (piece 2, M1): the bodies on the left, the 3-D view
        # in the middle, the selected body edited on the right - no second
        # window. The two sides keep fixed widths and the view takes the rest.
        self.body_panel = BodyPanel(split, self)
        self.body_panel.configure(width=340)
        self.body_panel.pack_propagate(False)
        self.body_panel.pack(side="right", fill="y", padx=(16, 0))

        left = ttk.Frame(split, style="Page.TFrame", width=250)
        left.pack_propagate(False)
        left.pack(side="left", fill="y")

        columns = ("shape", "size", "contents", "volume", "mass", "T", "evolves")
        self.geo_tree = ttk.Treeview(left, columns=columns, show="tree headings",
                                     selectmode="browse", height=13)
        self.geo_tree.heading("#0", text="NAME")
        self.geo_tree.column("#0", width=118)
        for key, title, width, anchor in (
                ("shape", "SHAPE", 62, "w"), ("size", "SIZE", 132, "w"),
                ("contents", "CONTENTS", 260, "w"), ("volume", "CM3", 70, "e"),
                ("mass", "G", 78, "e"), ("T", "T (K)", 62, "e"),
                ("evolves", "EVOLVES", 200, "w")):
            self.geo_tree.heading(key, text=title)
            self.geo_tree.column(key, width=width, anchor=anchor)
        # When the table is narrower than its columns, Tk shrinks every column
        # by the same amount and then takes what is left from the right end.
        # The short columns keep at least their heading's width, so a narrow
        # table cuts its last column rather than its numbers (track S, mend 4).
        style = ttk.Style(self.geo_tree)
        heading = tkfont.Font(font=style.lookup("Treeview.Heading", "font"))
        pad = [int(str(v)) for v in
               style.tk.splitlist(style.lookup("Treeview.Heading", "padding"))]
        pad = pad[0] + (pad[2] if len(pad) > 2 else pad[0])     # left + right
        for key in ("shape", "volume", "mass", "T"):
            self.geo_tree.column(key, minwidth=min(
                self.geo_tree.column(key, "width"),
                heading.measure(self.geo_tree.heading(key, "text")) + pad))
        self.geo_tree.tag_configure("sensitive", foreground=theme.VIOLET)
        self.geo_tree.tag_configure("empty", foreground=theme.TEXT_FAINT)
        # A list of bodies now: the name and what fills it. The other columns
        # are still filled (and read by tests), not shown; the panel shows them.
        self.geo_tree.configure(displaycolumns=("contents",))
        self.geo_tree.column("#0", width=110)
        self.geo_tree.column("contents", width=130)
        self.geo_tree.heading("contents", text="FILLED WITH")
        self.geo_tree.pack(fill="both", expand=True)
        # The outside is a row of its own above the bodies (piece 2, M4): what
        # Geant4 transports through around them.
        self.outside_button = ttk.Button(left, text="Outside", style="Small.TButton",
                                         command=self._select_outside)
        self.outside_button.pack(side="top", fill="x", pady=(0, 6), before=self.geo_tree)
        self.geo_tree.bind("<Double-Button-1>", lambda e: self.body_panel.focus_fill())
        self.geo_tree.bind("<<TreeviewSelect>>", lambda e: self._body_selected())

        # The two rows are packed from the bottom, ahead of the table, so they
        # keep their height when the window is short and the table shows
        # fewer lines; where there is room they sit where they always sat.
        shapes = WrapRow(left, style="Page.TFrame")
        shapes.pack(side="bottom", fill="x", pady=(12, 0), before=self.geo_tree)
        add = ttk.Menubutton(shapes, text="+ Add body", style="Accent.TButton")
        menu = tk.Menu(add, tearoff=False)
        menu.add_command(label="Box", command=lambda: self._new_part("box"))
        menu.add_command(label="Tube", command=lambda: self._new_part("tube"))
        menu.add_command(label="Sphere", command=lambda: self._new_part("sphere"))
        menu.add_separator()
        menu.add_command(label="Layered shape...", command=self._add_layered)
        menu.add_command(label="Import CAD...", command=self._import_mesh)
        # A STEP or BREP file, read as the solid it is (roadmap stage 6): its
        # faces stay faces, which is what a boundary condition needs.
        menu.add_command(label="Import part...", command=self._import_part)
        add.configure(menu=menu)
        self.add_menu = menu
        shapes.add(add)
        self.region_summary = shapes.add(
            ttk.Label(shapes, text="", style="Muted.TLabel"), padx=(12, 0))

        actions = WrapRow(left, style="Page.TFrame")
        actions.pack(side="bottom", fill="x", pady=(8, 0), before=shapes)
        actions.add(ttk.Button(actions, text="Name faces", style="Small.TButton",
                               command=self._name_faces), padx=(0, 6))
        actions.add(ttk.Button(actions, text="Combine", style="Small.TButton",
                               command=self._combine), padx=(0, 6))
        # Parts of separate files placed so that they touch: the face they
        # share, found by OpenCASCADE where they stand (stage 6b).
        actions.add(ttk.Button(actions, text="Where parts touch", style="Small.TButton",
                               command=self._where_parts_touch), padx=(0, 6))
        actions.add(ttk.Button(actions, text="Movement...", style="Small.TButton",
                               command=self._edit_motion), padx=(0, 6))
        actions.add(ttk.Button(actions, text="Delete", style="Small.TButton",
                               command=self._delete_volume), padx=(0, 6))
        if with_files:
            # Saving lived on the Run page, which is out. Without it a model's
            # molecules and contents would not survive closing the app.
            actions.add(ttk.Button(actions, text="Open model", style="Small.TButton",
                                   command=self._open), padx=(0, 6))
            actions.add(ttk.Button(actions, text="Save", style="Small.TButton",
                                   command=self._save), padx=(0, 6))
            actions.add(ttk.Button(actions, text="Save as", style="Small.TButton",
                                   command=self._save_as), padx=(0, 6))

        # The view takes what the list and the panel leave: in Multiphysics
        # it is the only 3-D view before a run (track S, mend 4).
        right = ttk.Frame(split, style="Page.TFrame")
        right.pack(side="left", fill="both", expand=True, padx=(16, 0))

        head = ttk.Frame(right, style="Page.TFrame")
        head.pack(fill="x")
        ttk.Label(head, text="PREVIEW", style="Field.TLabel").pack(side="left")
        ttk.Button(head, text="Reset view", style="Small.TButton",
                   command=lambda: self.geo_preview.reset_view()).pack(side="right")
        self.geo_mode_var = tk.StringVar(value="2d")
        for label, value in (("3D", "3d"), ("2D", "2d")):
            ttk.Radiobutton(head, text=label, variable=self.geo_mode_var,
                            value=value, command=self._set_geo_mode).pack(
                side="right", padx=4)

        self.geo_preview = g4preview.GeometryPreview(right, self.fonts,
                                                     width=430, height=330)
        self.geo_preview.pack(fill="both", expand=True, pady=(4, 0))

        # Scrubbing time is the only way to see whether a motion formula does
        # what its author meant. It appears only once something moves, because
        # a slider on a static geometry is a control that does nothing.
        self.geo_time = 0.0
        self.motion_bar = ttk.Frame(right, style="Page.TFrame")
        top = ttk.Frame(self.motion_bar, style="Page.TFrame")
        top.pack(fill="x")
        ttk.Label(top, text="TIME", style="Field.TLabel").pack(side="left")
        self.motion_time_label = ttk.Label(top, text="0 s", style="Muted.TLabel")
        self.motion_time_label.pack(side="left", padx=(8, 0))
        ttk.Button(top, text="Start", style="Small.TButton",
                   command=lambda: self._set_geo_time(0.0)).pack(side="right")
        self.motion_scale = ttk.Scale(self.motion_bar, from_=0.0, to=3600.0,
                                      orient="horizontal",
                                      command=self._set_geo_time)
        self.motion_scale.pack(fill="x", pady=(2, 0))
        self.motion_note = ttk.Label(self.motion_bar, text="",
                                     style="Muted.TLabel", wraplength=420,
                                     justify="left")
        self.motion_note.pack(anchor="w", pady=(2, 0))

        self.geo_hint = ttk.Label(
            right, text="Drag to pan, wheel to zoom, double-click to reset.",
            style="Muted.TLabel")
        self.geo_hint.pack(anchor="w", pady=(4, 0))

        ttk.Label(right, text="Bodies holding matter are drawn in colour; empty "
                              "ones are ghosted.",
                  style="Muted.TLabel", wraplength=420,
                  justify="left").pack(anchor="w", pady=(2, 0))

        self.interface_label = ttk.Label(right, text="", style="Muted.TLabel",
                                         wraplength=420, justify="left")
        self.interface_label.pack(anchor="w", pady=(10, 0))

        self._refresh_regions()

    def _set_geo_mode(self):
        mode = self.geo_mode_var.get()
        self.geo_preview.set_mode(mode)
        self.geo_hint.configure(
            text=("Drag to orbit, wheel to zoom, double-click to reset. "
                  "Round shapes are drawn assuming symmetry about the beam."
                  if mode == "3d"
                  else "Drag to pan, wheel to zoom, double-click to reset."))

    # -- shape editing, using the same dialogs as the Geant4 project pages --
    def _custom_materials(self):
        """Add, edit or delete the window's custom materials; a rename reaches
        every volume and the world, as on the Geant4 project's Materials page."""
        dialog = g4dialogs.CustomMaterialsDialog(
            self.app, self.app.config_data, on_change=self._geometry_changed)
        self.app.wait_window(dialog)

    def _volume_names(self):
        return [v["name"] for v in g4placement.described(self.spec.config)]

    def _undo_step(self, point=None):
        """What the configuration and the bodies are now, as one Undo step of
        the panel's - before a change made outside it (review 8, H3: Delete,
        Import CAD, Import part and Combine pushed none, so one Undo took back
        the change before them too). `point`, from `_undo_point`, is pushed
        instead: what they were before a dialog that writes the change itself."""
        panel = getattr(self, "body_panel", None)
        if panel is not None:
            if point is None:
                panel._flush()
                point = panel._snapshot()
            panel.undo_stack.append(point)
            panel._paint_undo()

    def _undo_point(self):
        """What the configuration and the bodies are now, with a value waiting
        in the panel applied to its own body first - taken before a dialog
        that writes into the model itself, or a change known to be one only
        once made, and pushed by `_undo_step` if it was (review 10, J2:
        Movement..., Where parts touch and Name faces pushed no step)."""
        panel = getattr(self, "body_panel", None)
        if panel is None:
            return None
        panel._flush()
        return panel._snapshot()

    def _ready_name(self):
        """The name a new part is offered: the first "Body N" no body,
        description or placed instance holds."""
        names = set(self._volume_names()) | set(
            g4placement.instance_table(self.spec.config))
        number = 1
        while f"Body {number}" in names:
            number += 1
        return f"Body {number}"

    def _new_part(self, shape):
        """The add menu's Box, Tube and Sphere: the panel asks the name first
        (stage 7b, M5b)."""
        panel = getattr(self, "body_panel", None)
        if panel is None:
            return self._add_body(shape)
        panel.start_new_part(shape)
        return None

    def _add_body(self, shape="box", volume=None):
        """A new body of `shape`, empty, in the World, selected for the panel -
        or `volume`, as the panel's new part was typed. No window: its sizes,
        place and filling are the panel's."""
        if volume is None:
            params = {"box": {"half_x": 5.0, "half_y": 5.0, "half_z": 5.0},
                      "tube": {"rmin": 0.0, "rmax": 5.0, "half_z": 5.0},
                      "sphere": {"rmin": 0.0, "rmax": 5.0}}[shape]
            volume = {"name": self._ready_name(), "shape": shape, "params": params,
                      "unit": "cm", "material": BodyPanel.EMPTY, "mother": "World",
                      "pos": {"x": 0.0, "y": 0.0, "z": 0.0}, "pos_unit": "cm",
                      "color": "0.5 0.5 0.5 0.5", "sensitive": False}
        panel = getattr(self, "body_panel", None)
        if panel is not None:
            panel.undo_stack.append(panel._snapshot())
            panel._paint_undo()
        g4placement.add_described(self.spec.config, volume)
        self._geometry_changed()
        self._select_body(volume["name"])
        if panel is not None:
            panel.show(volume["name"], force=True)
        return volume["name"]

    def _body_selected(self):
        selection = self.geo_tree.selection()
        name = self.geo_tree.item(selection[0], "text") if selection else None
        panel = getattr(self, "body_panel", None)
        if panel is not None and not (name is None and panel.current == BodyPanel.OUTSIDE):
            panel.show(name)
        self._draw_geometry()

    def _select_outside(self):
        """The outside in the panel; no body selected."""
        self.geo_tree.selection_set(())
        self.body_panel.show(BodyPanel.OUTSIDE)
        self._draw_geometry()

    def _paint_outside_button(self):
        button = getattr(self, "outside_button", None)
        if button is None or not button.winfo_exists():
            return
        state = read_outside(self.spec.config)
        if not state["known"]:
            words = state["material"]
        elif state["gas"] == VACUUM:
            words = "vacuum"
        elif state["pressure"] is None:
            words = f"{state['gas']}, {state['temperature']:g} K, density stated"
        else:
            words = (f"{state['gas']}, {state['temperature']:g} K, "
                     f"{state['pressure'] / 1000:.4g} kPa")
        button.configure(text=f"Outside: {words}")

    def _select_body(self, name):
        """Select the row of placed body `name` (none if it is not there)."""
        tree = self.geo_tree
        for item in tree.get_children():
            if tree.item(item, "text") == name:
                tree.selection_set(item)
                tree.see(item)
                return True
        tree.selection_set(())
        return False

    def _index_of(self, name):
        """Where in the written list placed body `name` is described: a body a
        repeat places is its description (stage 6b, M3c; Gate's C12)."""
        table = g4placement.instance_table(self.spec.config)
        if name in table:
            name = table[name][0]["name"]
        for index, volume in enumerate(g4placement.described(self.spec.config)):
            if volume["name"] == name:
                return index
        return None

    def _mother_choices(self, name):
        """What body `name` can sit inside: the World or any body that is not
        it and not inside it."""
        volumes = g4placement.described(self.spec.config)
        inside = {name}
        grew = True
        while grew:
            grew = False
            for volume in volumes:
                if volume.get("mother") in inside and volume["name"] not in inside:
                    inside.add(volume["name"])
                    grew = True
        return ["World"] + [v["name"] for v in volumes if v["name"] not in inside]

    def _add_layered(self):
        """Concentric layers, each made empty and then filled in the panel:
        Multiphysics' own window, which asks no Geant4 material (piece 2,
        M2b). The shared LayeredShapeDialog stays Radiation Tools'."""
        dialog = LayersDialog(self.app)
        self.app.wait_window(dialog)
        if not dialog.result:
            return
        existing = set(self._volume_names())
        clashes = [v["name"] for v in dialog.result if v["name"] in existing]
        if clashes:
            messagebox.showerror(
                "Names already used",
                f"These already exist: {', '.join(clashes)}.\n"
                "Pick a different name prefix.")
            return
        panel = getattr(self, "body_panel", None)
        if panel is not None:
            panel.undo_stack.append(panel._snapshot())
            panel._paint_undo()
        for volume in dialog.result:
            g4placement.add_described(self.spec.config, volume)
        self._geometry_changed()
        self._select_body(dialog.result[0]["name"])
        if panel is not None:
            panel.show(dialog.result[0]["name"], force=True)
        return [volume["name"] for volume in dialog.result]

    def _import_mesh(self):
        dialog = MeshImportDialog(self.app, self._volume_names())
        self.app.wait_window(dialog)
        if not dialog.result:
            return
        self._undo_step()
        for volume in dialog.result:
            g4placement.add_described(self.spec.config, volume)
        self._geometry_changed()
        names = ", ".join(v["name"] for v in dialog.result)
        self.app._log_write(f"Imported {names} from "
                            f"{os.path.basename(dialog.source)}", "ok")

    def _import_part(self):
        """A body from a STEP or BREP file, then straight on to its faces: a
        part none of whose faces has a name has nothing a condition can hold."""
        import g4cadui
        dialog = g4cadui.PartDialog(self.app, self._volume_names())
        self.app.wait_window(dialog)
        if not dialog.result:
            return
        self._undo_step()
        for volume in dialog.result:
            g4placement.add_described(self.spec.config, volume)
        if dialog.interfaces:
            # The faces the file's solids share: stated once, here, and used
            # by every body that has one.
            self.spec.config.setdefault("interfaces", []).extend(
                dialog.interfaces)
        self._geometry_changed()
        names = ", ".join(v["name"] for v in dialog.result)
        self.app._log_write(
            f"Imported {names} from {os.path.basename(dialog.source)}"
            + ("; they share " + ", ".join(i["name"] for i in dialog.interfaces)
               if dialog.interfaces else ""), "ok")
        if len(dialog.result) == 1:
            self._name_faces(dialog.result[0]["name"], step=False)

    def _combine(self):
        """A body made of two others - cut, fused, or what they share - and
        then straight on to its faces, which are new and have no names."""
        import g4cadui
        shapes = [v for v in g4placement.described(self.spec.config)
                  if v.get("shape") in ("box", "tube", "sphere", "cad")]
        # A recipe takes each operand once, where its pos puts it, so a body a
        # rule repeats is not offered, and that is said in C3's words (review
        # 9, D3: it was taken as one operand, and a cut lost all but one hole)
        left_out = g4placement.refuse_repeated(
            shapes, "a body made of others",
            "takes each operand once, where its own pos puts it")
        instances = g4placement.instance_table(self.spec.config)
        repeated = {by.get("name") for by, _number in instances.values()}
        volumes = [v for v in shapes if v.get("name") not in repeated]
        if left_out:
            self.app._log_write(f"Combine: {left_out}")
        if len(volumes) < 2:
            messagebox.showinfo("Combine", "Combining takes two bodies: boxes, "
                                           "tubes, spheres or CAD parts."
                                + (f"\n\n{left_out}" if left_out else ""))
            return
        by_name = {v["name"]: v for v in g4placement.described(self.spec.config)}
        centres = {v["name"]: g4regions.absolute_centre(v, by_name)
                   for v in volumes}
        dialog = g4cadui.CombineDialog(self.app, volumes, centres)
        self.app.wait_window(dialog)
        if not dialog.result:
            return
        self._undo_step()
        g4placement.add_described(self.spec.config, dialog.result)
        self._geometry_changed()
        recipe = dialog.result["params"]["boolean"]
        self.app._log_write(
            f"{dialog.result['name']}: {recipe['of']['name']} and "
            f"{recipe['with'][0]['name']}, {recipe['op']}", "ok")
        self._name_faces(dialog.result["name"], step=False)

    def _where_parts_touch(self, quiet=False):
        """
        The faces parts of separate files share where they are placed, stated
        once each in the geometry (stage 6b).

        OpenCASCADE places every part that is one solid of its own file and
        fragments them together (`g4cad.describe_placed`); each face two of
        them share becomes the interface named for the two, as Import part
        states one for the solids of one file. An interface already stated for
        two parts that have moved is stated again where they now stand; one
        for two that no longer touch is left as stated, and said. Returns what
        it did, as lines.
        """
        import g4cad
        point = self._undo_point()
        written = g4placement.described(self.spec.config)
        by_name = {v.get("name"): v for v in written}
        parts = [v for v in written if v.get("shape") in g4cad.SHAPES
                 and not (v.get("params") or {}).get("solid")]
        if len(parts) < 2:
            if not quiet:
                messagebox.showinfo(
                    "Where parts touch", "This takes two parts, each imported "
                    "from a file of its own. The solids of one file already "
                    "share what the file says they share.")
            return []
        try:
            found = g4cad.describe_placed(parts, by_name)
        except g4cad.CadError as error:
            if not quiet:
                messagebox.showerror("Where parts touch", str(error))
            return [str(error)]
        stated = self.spec.config.setdefault("interfaces", [])
        said = []
        touching = set()
        changed = False
        for entry in found:
            name = g4cad.interface_name(*entry["between"])
            touching.add(name)
            known = next((i for i in stated if i.get("name") == name), None)
            if known is None:
                stated.append({"name": name, "between": sorted(entry["between"]),
                               "faces": entry["faces"], "conformal": True})
                said.append(f"{name}: stated, the face they share where they stand")
                changed = True
            elif known.get("faces") != entry["faces"]:
                known["faces"] = entry["faces"]
                said.append(f"{name}: stated again, where they now stand")
                changed = True
        if changed:
            self._undo_step(point)
        names = {str(v.get("name")) for v in parts}
        for entry in stated:
            if set(entry.get("between") or ()) <= names \
                    and entry.get("name") not in touching:
                said.append(f"{entry.get('name')}: they no longer touch where "
                            f"they stand; left as stated - take it off, or "
                            f"move them back")
        if said:
            self._geometry_changed()
        for line in said or ["No two of the parts touch where they stand."]:
            self.app._log_write(line, "ok")
        return said

    def _name_faces(self, name=None, step=True):
        """Name the faces of a CAD part: the selected body, or the one named.
        A step of its own on Undo; not when Import part or Combine call it,
        whose step already holds it (`step=False`)."""
        import g4cadui
        point = self._undo_point() if step else None
        volumes = g4placement.described(self.spec.config)
        if name is None:
            index = self._selected_index("naming the faces of")
            volume = volumes[index] if index is not None else None
        else:
            volume = next((v for v in volumes if v.get("name") == name), None)
        if volume is None:
            messagebox.showinfo("Name faces", "Select a body first.")
            return
        if volume.get("shape") != "cad":
            messagebox.showinfo(
                "Name faces",
                f"{volume['name']} is a {volume.get('shape')}, whose faces have "
                f"their names from its shape. Faces are named by hand on a "
                f"part imported from a STEP or BREP file.")
            return
        try:
            dialog = g4cadui.FacePainter(self.app, volume, self.fonts)
        except Exception as error:
            messagebox.showerror("Name faces", str(error))
            return
        self.app.wait_window(dialog)
        if dialog.result is None:
            return
        before = sorted((volume.get("params") or {}).get("faces") or {})
        import g4cad
        try:
            # Measured again from the file as it is: somebody has just looked
            # at the part and said which names stand, so its digest and its
            # size are the file's again and not what they once were.
            params = g4cad.refreshed(volume["params"], dialog.result)
        except g4cad.CadError as error:
            messagebox.showerror("Name faces", str(error))
            return
        if step:
            self._undo_step(point)
        volume["params"] = params
        self._geometry_changed()
        self.app._log_write(
            f"{volume['name']}: faces named "
            f"{', '.join(sorted(dialog.result)) or '(none)'}"
            + (f"; were {', '.join(before)}" if before
               and before != sorted(dialog.result) else ""), "ok")
        self._carry_names(volume["name"], before, sorted(dialog.result),
                          getattr(dialog, "renamed", {}))

    def _carry_names(self, body, before, after, renamed):
        """
        What the engines hold on this body's faces, after its names changed.

        An engine holds a face by its name. A rename is carried through - the
        held value, and the face's place in `edge_precedence` - and said; a
        held face that is simply gone is said too, with where to clear it. The
        engine page used to show the new name insulated while the old one was
        what would run, and nothing said so until the solve refused it (stage
        6, second review, H1). `self.engine_uses` is set by whoever embeds this
        page and has a study; without one there is nothing to carry.
        """
        import g4native
        uses = self.engine_uses() if callable(
            getattr(self, "engine_uses", None)) else []
        gone = [name for name in before if name not in after
                and name not in renamed]
        for use in uses:
            held = (use.params or {}).get("boundary")
            if not isinstance(held, dict):
                continue
            # this body's own faces, by the test every reader of the key asks;
            # a map that mixes the two forms is the connection check's to say
            try:
                faces = held.get(body) if g4native.boundary_by_body(held) else held
            except ValueError:
                continue
            if not isinstance(faces, dict):
                continue
            for was, now in renamed.items():
                if was in faces:
                    faces[now] = faces.pop(was)
                    self.app._log_write(
                        f"{use.engine}: what it held on {body}'s {was} it now "
                        f"holds on {now}", "ok")
            order = use.params.get("edge_precedence")
            order = order.get(body) if isinstance(order, dict) else order
            if isinstance(order, list):
                order[:] = [renamed.get(face, face) for face in order]
            still = [name for name in gone if name in faces]
            if still:
                messagebox.showinfo(
                    "Name faces",
                    f"{use.engine} holds {', '.join(still)} of {body}, which "
                    f"{'is' if len(still) == 1 else 'are'} no longer among its "
                    f"faces. The study will not compile until that is cleared "
                    f"on the engine's page, where the row is marked.")

    def _selected_index(self, doing=None):
        """
        Where in the written list the selected body is - or, for a body a
        repeat's rule places, its DESCRIPTION: an editor is handed what somebody
        wrote, never a body a rule derived (stage 6b, M3c; Gate's C12). The
        table lists the bodies placed, so a pick on Tube#3 is a pick of Tube,
        and `doing` says so in the log.
        """
        selection = self.geo_tree.selection()
        if not selection:
            return None
        name = self.geo_tree.item(selection[0], "text")
        table = g4placement.instance_table(self.spec.config)
        if name in table:
            description = table[name][0]["name"]
            if doing:
                count = sum(1 for by, _n in table.values() if by is table[name][0])
                self.app._log_write(
                    f"{name} is one of the {count} bodies {description}'s rule "
                    f"places: {doing} {description}, which places them all.", "ok")
            name = description
        for index, volume in enumerate(g4placement.described(self.spec.config)):
            if volume["name"] == name:
                return index
        return None

    def _instances_of(self, volume):
        """{number: instance name} for every body `volume`'s rule places."""
        return {number: name for name, (by, number)
                in g4placement.instance_table(self.spec.config).items()
                if by is volume}

    def _apply_volume(self, index, new_volume):
        """
        Put an edited description at `index` of the written list; the name it
        now has. A rename carries every child's mother and every placed body's
        region with it, so a rename never quietly empties a body - every body
        a repeat places, instance by instance (Edit shape's rule, kept when
        the body panel took its place: piece 2, M1).
        """
        volumes = g4placement.described(self.spec.config)
        placed_before = self._instances_of(volumes[index])
        old_name = volumes[index]["name"]
        new_name = new_volume["name"]
        g4placement.replace_described(self.spec.config, old_name, new_volume)
        if new_name != old_name:
            for volume in volumes:
                if volume.get("mother") == old_name:
                    volume["mother"] = new_name
            placed_after = self._instances_of(volumes[index])
            moves = ([(placed_before[n], placed_after[n]) for n in placed_before
                      if n in placed_after] or [(old_name, new_name)])
            for was, now in moves:
                region = self.spec.regions.pop(was, None)
                if region is not None:
                    region.name = now
                    self.spec.regions[now] = region
        self._geometry_changed()
        return new_name

    def _delete_volume(self):
        index = self._selected_index()
        if index is None:
            messagebox.showinfo("Nothing selected", "Select a volume to delete.")
            return
        volumes = g4placement.described(self.spec.config)
        name = volumes[index]["name"]
        placed = self._instances_of(volumes[index])
        if placed and not messagebox.askyesno(
                "Delete a repeated body",
                f"{self.geo_tree.item(self.geo_tree.selection()[0], 'text')} is "
                f"one of the {len(placed)} bodies {name}'s rule places. Delete "
                f"{name}, and all {len(placed)} of them?"):
            return
        children = [v["name"] for v in volumes if v.get("mother") == name]
        if children:
            messagebox.showerror(
                "Still has contents",
                f"{name} is the parent of {', '.join(children)}. Delete or "
                "reparent those first.")
            return
        self._undo_step()
        del volumes[index]
        self.spec.regions.pop(name, None)
        self._geometry_changed()

    def _geometry_changed(self):
        """The shapes changed: resync regions and tell the builder page too."""
        self.spec.sync_regions()
        self._refresh_regions()
        # The window's status counts what this changed; a test's bare window has none.
        if hasattr(self.app, "_refresh_status"):
            self.app._refresh_status()
        if hasattr(self.app, "_refresh_volume_tree"):
            try:
                self.app._refresh_volume_tree()
            except Exception:
                pass          # the builder page may not be built yet

    def _sync_regions(self):
        self.spec.config = self.app.config_data
        self.spec.sync_regions()
        self._refresh_regions()

    def catalog_differs(self, region, catalog=None):
        """True where the material `region` names is held in your catalog
        otherwise than the study's copy - said where it is seen, never
        applied (M5b's review 1, ruling 13's R2). `catalog` as read, or
        read here; one that cannot be read is no difference said."""
        name = getattr(region, "material_name", None) if region is not None else None
        copy_ = self.spec.materials.get(name) if name else None
        if copy_ is None:
            return False
        if catalog is None:
            try:
                catalog = g4materials.read_catalog()
            except g4materials.CatalogError:
                return False
        theirs = catalog.entries.get(name)
        return theirs is not None and theirs.get("digest") != copy_.get("digest")

    def _refresh_regions(self):
        if not hasattr(self, "geo_tree"):
            return
        self.spec.config = self.app.config_data
        self.spec.sync_regions()
        self._paint_outside_button()
        tree = self.geo_tree
        selection = tree.selection()
        keep = tree.item(selection[0], "text") if selection else None
        tree.delete(*tree.get_children())

        try:
            catalog = g4materials.read_catalog()
        except g4materials.CatalogError:
            catalog = None
        for region in self.spec.region_list():
            volume = region.volume
            tags = []
            if region.mixture:
                contents = region.mixture.describe()
                if getattr(region, "material_name", None):
                    # the material a body names, by its name (M5b's drive),
                    # and whether your catalog holds it otherwise (review 1, R2)
                    differs = (catalog is not None
                               and self.catalog_differs(region, catalog))
                    contents = (f"{region.material_name}"
                                f"{' - differs from your catalog' if differs else ''}"
                                f" · {contents}")
                mass = f"{region.mass_kg() * 1000:.4g}"
                evolves = []
                if region.chemistry:
                    evolves.append("chemistry")
                if region.damage:
                    evolves.append("damage")
                if region.fixed_temperature:
                    evolves.append("fixed T")
                elif not evolves:
                    evolves.append("heat")
                if region.motions:
                    evolves.append("moves")
                physics = ", ".join(evolves)
            else:
                contents, mass = "(empty)", "-"
                physics = "moves" if region.motions else "-"
                tags.append("empty")
            if volume.get("sensitive"):
                tags.append("sensitive")
            node = tree.insert("", "end", text=region.name, tags=tuple(tags),
                               values=(volume["shape"],
                                       self._size_text(volume),
                                       contents,
                                       f"{region.volume_m3() * 1e6:.4g}",
                                       mass, f"{region.temperature:g}", physics))
            if region.name == keep:
                tree.selection_set(node)

        active = self.spec.active_regions()
        interfaces = self.spec.interfaces()
        self.region_summary.configure(
            text=f"{len(active)} of {len(self.spec.regions)} bodies hold matter")
        if interfaces:
            lines = [f"{a} - {b}: {area * 1e4:.4g} cm2 across {dist * 1000:.3g} mm"
                     for a, b, area, dist in interfaces[:6]]
            extra = "" if len(interfaces) <= 6 else f"\n(+{len(interfaces) - 6} more)"
            self.interface_label.configure(
                text="Touching bodies, worked out from the shapes - heat and "
                     "species move across these:\n" + "\n".join(lines) + extra)
        else:
            self.interface_label.configure(
                text="No two bodies holding matter touch, so nothing will move "
                     "between them.")
        self._refresh_motion_bar()
        self._draw_geometry()
        if self.on_change:
            self.on_change()

    @staticmethod
    def _size_text(volume):
        p, u = volume["params"], volume["unit"]
        if volume["shape"] == "box":
            return f'{p["half_x"]} x {p["half_y"]} x {p["half_z"]} {u} half'
        if volume["shape"] == "sphere":
            inner = p.get("rmin", 0)
            return f'r {inner}-{p["rmax"]} {u}' if inner else f'r {p["rmax"]} {u}'
        if volume["shape"] == "tube":
            inner = p.get("rmin", 0)
            return f'r {inner}-{p["rmax"]}, hz {p["half_z"]} {u}'
        if volume["shape"] == "cad":
            box, named = p.get("box_m") or [], p.get("faces") or {}
            drawn = p.get("profile") if isinstance(p.get("profile"), dict) else {}
            edged = p.get("edges") if isinstance(p.get("edges"), dict) else {}
            made = ((p.get("boolean") or {}).get("op")
                    or (edged.get("op") if edged.get("op") in ("round", "bevel")
                        else None)
                    or next((how for how in ("pull", "turn") if how in drawn),
                            None))
            if len(box) != 6:
                return "a CAD part"
            return (" x ".join(f"{(box[i + 3] - box[i]) * 1e3:.4g}"
                               for i in range(3))
                    + f" mm, {len(named)} named face"
                    + ("" if len(named) == 1 else "s")
                    + (f", made by {made}" if made else ""))
        if volume["shape"] == "mesh":
            try:
                mesh = g4mesh.cached_for_volume(volume)
            except Exception:
                return "mesh unreadable"
            ex, ey, ez = mesh.extent_mm()
            return f"{ex:.3g} x {ey:.3g} x {ez:.3g} mm, {len(mesh.triangles):,} tri"
        return ""

    def _draw_geometry(self):
        """
        The geometry, with empty bodies ghosted back.

        A copy of the configuration is drawn rather than the configuration
        itself, so changing a colour here cannot leak into the Geant4 project.
        The version that tints bodies by a field value went out with the Results
        page and is kept with it.
        """
        if not hasattr(self, "geo_preview"):
            return
        import copy
        # config_at puts every moving body where its formula says it is at this
        # moment; with nothing moving it hands back the configuration unchanged.
        config = copy.deepcopy(self.spec.config_at(getattr(self, "geo_time", 0.0)))
        # Ghosted body by body as placed: a repeat's body holding no matter is
        # ghosted and its neighbours are not, through the preview's colours by
        # a placed body's name - a colour is written on what somebody wrote,
        # and a repeat's bodies are written nowhere (review 9, D4; it had
        # ghosted a repeat only where none of its bodies held matter).
        try:
            placed = [volume["name"] for volume in g4placement.volumes(config)]
        except g4placement.PlacementError:
            placed = []         # the preview says why, where it would draw
        colours = {name: "0.30 0.34 0.40 0.18" for name in placed
                   if not getattr(self.spec.regions.get(name), "mixture", None)}
        # A body a named material fills is tinted with that material's colour
        # (stage 7b, M5b): drawn here, never written - the volume's own colour
        # is what Geant4's visualisation reads, and it is not touched.
        for name in placed:
            named = getattr(self.spec.regions.get(name), "material_name", None)
            colour = (self.spec.materials.get(named) or {}).get("colour") if named else None
            if colour:
                colours[name] = g4materialui.rgba(colour, 0.55)
        selection = self.geo_tree.selection() if hasattr(self, "geo_tree") else ()
        chosen = self.geo_tree.item(selection[0], "text") if selection else None
        if chosen in placed:
            colours[chosen] = "0.04 0.42 0.45 0.85"     # the body the panel edits
        panel = getattr(self, "body_panel", None)
        draft = panel.draft_for_drawing() if panel is not None else None
        if draft is not None:
            # the part being added, drawn as it is typed and written nowhere
            try:
                g4placement.add_described(config, draft)
                colours[draft["name"]] = "0.04 0.42 0.45 0.85"
            except Exception:
                pass
        self.geo_preview.show(config, colours)

    def _selected_region(self):
        selection = self.geo_tree.selection()
        if not selection:
            return None
        return self.spec.regions.get(self.geo_tree.item(selection[0], "text"))

    def _set_geo_time(self, value):
        self.geo_time = float(value)
        if self.geo_time >= 7200:
            text = f"{self.geo_time / 3600:.2f} h"
        elif self.geo_time >= 120:
            text = f"{self.geo_time / 60:.1f} min"
        else:
            text = f"{self.geo_time:.0f} s"
        self.motion_time_label.configure(text=text)
        self._draw_geometry()

    def _refresh_motion_bar(self):
        """Show the scrubber when anything moves, and say what it can show."""
        if not hasattr(self, "motion_bar"):
            return
        laws = self.spec.motions()
        if not laws:
            self.motion_bar.pack_forget()
            return
        self.motion_bar.pack(fill="x", pady=(10, 0), before=self.geo_hint)
        self.motion_scale.configure(to=float(self.spec.solver.get("t_end", 3600.0)))
        scheduled, driven = [], []
        for name, motions in laws.items():
            for motion in motions:
                (scheduled if motion.is_scheduled() else driven).append(name)
        bits = []
        if scheduled:
            names = sorted(set(scheduled))
            bits.append(", ".join(names) +
                        (" moves" if len(names) == 1 else " move") +
                        " with time - drag to watch.")
        if driven:
            names = sorted(set(driven))
            bits.append(", ".join(names) +
                        (" is" if len(names) == 1 else " are") +
                        " driven by what the run computes, so " +
                        ("it sits" if len(names) == 1 else "they sit") +
                        " at the starting place here until something has run.")
        problems = self.spec.motion_refusals() + self.spec.motion_problems()
        if problems:
            bits.append("Problems: " + "; ".join(problems))
        self.motion_note.configure(
            text="  ".join(bits),
            foreground=theme.DANGER if problems else theme.TEXT_MUTED)

    def _edit_motion(self):
        """Where a body goes while the run happens. The dialog writes the
        movement into the region itself, so the Undo step is what was before
        it opened (review 10, J2)."""
        point = self._undo_point()
        region = self._selected_region()
        if region is None:
            return
        refused = self.spec.motion_refusals([region])
        if refused:
            messagebox.showinfo("Movement", refused[0])
            return
        dialog = MotionDialog(self.app, region, self.spec)
        self.app.wait_window(dialog)
        if dialog.saved:
            self._undo_step(point)
            self._refresh_regions()

    # ==================================================================
    # Files
    # ==================================================================
    def _open(self):
        path = filedialog.askopenfilename(
            title="Open a system model",
            filetypes=[("System model", "*.json"), ("All files", "*.*")])
        if not path:
            return
        try:
            spec = g4regions.SystemSpec.load(path)
        except (OSError, ValueError, g4system.SystemError) as e:
            messagebox.showerror("Open", f"Could not open that file:\n\n{e}")
            return
        self.spec = spec
        self.path = path
        self._refresh_molecules()
        self._refresh_regions()
        self.app._log_write(f"Opened {os.path.basename(path)}", "ok")
        if spec.reactions.strip() or spec.beam.get("mode") != "off":
            self.app._log_write(
                "  This model carries reaction, source and solver settings. "
                "They are kept as they are - the pages that edit them are not "
                "built yet.")

    def _save(self):
        if not self.path:
            return self._save_as()
        self.spec.config = self.app.config_data
        self.spec.save(self.path)
        self.app._log_write(f"Saved {self.path}", "ok")

    def _save_as(self):
        path = filedialog.asksaveasfilename(
            title="Save the system model", defaultextension=".json",
            initialfile="system_model.json",
            filetypes=[("System model", "*.json")])
        if path:
            self.path = path
            self._save()

    # ==================================================================
    def _status(self, text):
        self.app._log_write(text, "warn")

    def is_running(self):
        """
        Nothing in this workspace runs yet - the pages that drove a simulation
        are out. Kept so the app's close handler does not have to know that.
        """
        return False

    def cancel(self):
        pass

    def on_geometry_changed(self):
        """Called by the app when the Geometry page edits a volume."""
        self._refresh_regions()


# ---------------------------------------------------------------------------
# Small text-table helpers, shared by several fields
# ---------------------------------------------------------------------------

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


# ---------------------------------------------------------------------------
# Dialogs
# ---------------------------------------------------------------------------

class ReactionDialog(tk.Toplevel):
    """
    What the substances do to each other, and what radiation makes of them.

    Four settings that live on the model rather than on any one body, and that
    had no editor at all: the reaction set, the species that exist only inside
    it, the radiolysis yields, and how fast each species diffuses between
    bodies. Every one of them was saved and loaded faithfully and could only be
    written from Python.

    They are together because they are one idea. A transient is a species a
    reaction needs and no mixture contains; a G value is how much of one the
    radiation makes; a diffusivity is whether it can leave. Splitting them
    across four screens would hide that a reaction naming a species nothing
    produces is the commonest way to get an answer of zero.
    """

    HELP = "\n".join([
        "One reaction per line.",
        "",
        "    OH + OH -> H2O2          ; k=5.5e9",
        "    H2O2 -> 2 OH             ; A=1e14 Ea=200",
        "    A + B <=> C              ; kf=1e3 kr=2e-2",
        "",
        "Rate constants are in mol/L and seconds. 'A' and 'Ea' give an "
        "Arrhenius form; a reversible step is split into two elementary "
        "ones, because that is what it is.",
    ])

    TRANSIENT_HELP = "\n".join([
        "Species that exist only inside the reactions - a radical, a "
        "quasiparticle, a product nobody put in a bottle. One name per line.",
        "",
        "A reaction naming a species that is in no mixture and is not listed "
        "here is refused before the run rather than quietly producing "
        "nothing.",
    ])

    YIELD_HELP = "\n".join([
        "How much of each species the radiation makes, as molecules per "
        "100 eV deposited. One per line, as 'OH = 2.7'.",
        "",
        "This is the G value. It is what turns a dose into chemistry, and it "
        "is a measurement for that substance under that radiation.",
    ])

    DIFFUSION_HELP = "\n".join([
        "How fast each species crosses between bodies that touch, in m2/s. "
        "One per line, as 'H2 = 5e-9'.",
        "",
        "Anything left out does not move, which is a real answer for most "
        "solids and the wrong one for a gas.",
    ])

    def __init__(self, parent, spec):
        super().__init__(parent)
        self.title("Reactions and yields")
        theme.style_dialog(self)
        self.spec = spec
        self.result = None
        self.fonts = getattr(parent, "fonts", None)
        self.grab_set()

        ttk.Label(self, text="What happens between the substances",
                  style="Heading.TLabel").pack(anchor="w", padx=12,
                                               pady=(12, 2))
        ttk.Label(self, text="These belong to the model rather than to any one "
                             "body, which is why they are not on the geometry.",
                  style="Muted.TLabel", wraplength=560,
                  justify="left").pack(anchor="w", padx=12, pady=(0, 8))

        book = ttk.Notebook(self)
        book.pack(fill="both", expand=True, padx=12)

        self.reactions = self._text_tab(book, "Reactions", self.HELP,
                                        spec.reactions or "")
        self.transients = self._text_tab(
            book, "Transient species", self.TRANSIENT_HELP,
            "\n".join(spec.transients or []))
        self.yields = self._text_tab(
            book, "Radiolysis yields", self.YIELD_HELP,
            self._as_lines(spec.g_values))
        self.diffusivity = self._text_tab(
            book, "Diffusivities", self.DIFFUSION_HELP,
            self._as_lines(spec.diffusivity))

        self.complaint = ttk.Label(self, text="", style="Danger.TLabel",
                                   wraplength=560, justify="left")
        self.complaint.pack(anchor="w", padx=12, pady=(6, 0))

        buttons = ttk.Frame(self)
        buttons.pack(pady=12)
        ttk.Button(buttons, text="Cancel",
                   command=self.destroy).pack(side="left", padx=6)
        ttk.Button(buttons, text="Check", style="Small.TButton",
                   command=self._check).pack(side="left", padx=6)
        ttk.Button(buttons, text="Save", style="Accent.TButton",
                   command=self._save).pack(side="left", padx=6)

    @staticmethod
    def _as_lines(mapping):
        return "\n".join("%s = %g" % (name, value)
                         for name, value in sorted((mapping or {}).items()))

    def _text_tab(self, book, title, help_text, value):
        frame = ttk.Frame(book)
        book.add(frame, text=title)
        ttk.Label(frame, text=help_text, style="Muted.TLabel", wraplength=540,
                  justify="left").pack(anchor="w", padx=10, pady=(10, 6))
        widget = tk.Text(frame, width=68, height=12, wrap="none")
        theme.style_text(widget, self.fonts)
        widget.insert("1.0", value)
        widget.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        return widget

    # -- reading the four boxes ---------------------------------------------
    @staticmethod
    def _lines(widget):
        for line in widget.get("1.0", "end-1c").splitlines():
            text = line.split("#", 1)[0].strip()
            if text:
                yield text

    def _numbers(self, widget, what):
        """`name = value` lines, or a complaint naming the line."""
        out = {}
        for number, line in enumerate(self._lines(widget), 1):
            name, sep, value = line.partition("=")
            if not sep:
                raise ValueError("%s line %d is not 'name = number'"
                                 % (what, number))
            try:
                out[name.strip()] = float(value)
            except ValueError:
                raise ValueError("%s line %d: %r is not a number"
                                 % (what, number, value.strip()))
        return out

    def _gather(self):
        return {
            "reactions": self.reactions.get("1.0", "end-1c"),
            "transients": list(self._lines(self.transients)),
            "g_values": self._numbers(self.yields, "Yields"),
            "diffusivity": self._numbers(self.diffusivity, "Diffusivities"),
        }

    def _known_species(self, transients):
        """Everything the model will actually carry."""
        known = set(transients)
        for region in self.spec.region_list():
            if not region.mixture:
                continue
            for molecule, _amount in region.mixture.components:
                known.add(getattr(molecule, "name", molecule))
        return known

    def _check(self, quiet=False):
        """
        Parse it, and check every species named is one the model will have.

        Checked here rather than at the run, because a reaction naming a
        species nothing carries is the commonest way to get an answer of zero,
        and finding that out on the contract page is finding it out late.
        """
        try:
            settings = self._gather()
            reactions = g4physics.parse_reactions(settings["reactions"])
        except Exception as problem:
            self.complaint.configure(text=str(problem))
            return None

        known = self._known_species(settings["transients"])
        missing = []
        for reaction in reactions:
            for _count, name in (list(reaction.reactants)
                                 + list(reaction.products)):
                if name not in known and name not in missing:
                    missing.append(name)
        for name in list(settings["g_values"]) + list(settings["diffusivity"]):
            if name not in known and name not in missing:
                missing.append(name)
        if missing:
            self.complaint.configure(
                text="No body contains %s, and it is not listed as a transient. "
                     "Add it to a mixture, or list it under transient species."
                     % ", ".join(missing[:4]))
            return None

        self.complaint.configure(text="")
        if not quiet:
            messagebox.showinfo(
                "Reactions",
                "%d reaction%s over %d species, and every name is one the "
                "model will have."
                % (len(reactions), "" if len(reactions) == 1 else "s",
                   len(known)), parent=self)
        return settings

    def _save(self):
        settings = self._check(quiet=True)
        if settings is None:
            return
        self.spec.reactions = settings["reactions"]
        self.spec.transients = settings["transients"]
        self.spec.g_values = settings["g_values"]
        self.spec.diffusivity = settings["diffusivity"]
        self.result = settings
        self.destroy()


class MoleculeDialog(tk.Toplevel):
    """
    Define a substance by its formula; everything else follows from it.

    What is shown is what was READ, not what was typed (piece 2, M3; stage
    7b's formula rule): the atoms of each element as g4molecule.parse_formula
    counted them, the molar mass and each element's share of the mass as the
    Molecule and Mixture work them out - before Save. A formula the reader
    refuses shows the reader's own sentence, and nothing can be saved. The
    isotopes are set in the same window, per element; they are the molecule's
    enrichment, the one isotope system a Multiphysics body reaches (a custom
    Geant4 material's isotopes have no control here: Gate's C12).
    """

    def __init__(self, parent, molecule=None):
        super().__init__(parent)
        self.title("Edit substance" if molecule else "New substance")
        self.resizable(False, False)
        theme.style_dialog(self)
        self.result = None
        self.grab_set()
        fonts = getattr(parent, "fonts", None)

        self.name_var = tk.StringVar(value=molecule.name if molecule else "")
        self.formula_var = tk.StringVar(value=molecule.formula if molecule else "")
        self.density_var = tk.StringVar(
            value=str(molecule.density) if molecule else "1.0")
        self.phase_var = tk.StringVar(
            value=molecule.phase if molecule else "solid")
        self.note_var = tk.StringVar(
            value=molecule.description if molecule else "")
        self.enrichment = dict(molecule.enrichment) if molecule else {}

        form = ttk.Frame(self)
        form.pack(fill="x", padx=12, pady=(12, 0))
        for index, (label, var) in enumerate((("Name", self.name_var),
                                              ("Formula", self.formula_var),
                                              ("Density (g/cm3)", self.density_var),
                                              ("Notes", self.note_var))):
            ttk.Label(form, text=label).grid(row=index, column=0, sticky="w", pady=3)
            ttk.Entry(form, textvariable=var, width=34).grid(row=index, column=1,
                                                             sticky="w", padx=(8, 0))
        ttk.Label(form, text="Phase").grid(row=4, column=0, sticky="w", pady=3)
        ttk.Combobox(form, textvariable=self.phase_var, values=["solid", "liquid", "gas"],
                     state="readonly", width=31).grid(row=4, column=1, sticky="w",
                                                      padx=(8, 0))
        ttk.Label(self, text="Formulas may nest and may be hydrates: Ca(OH)2, "
                             "CuSO4*5H2O, CuSO4.5H2O. A full stop is a decimal point "
                             "unless waters end the formula. Element symbols are "
                             "case sensitive.",
                  style="Muted.TLabel", wraplength=420, justify="left").pack(
            anchor="w", padx=12, pady=(6, 0))

        ttk.Label(self, text="WHAT IT READS AS", style="Field.TLabel").pack(
            anchor="w", padx=12, pady=(10, 2))
        self.read_label = ttk.Label(self, text="", wraplength=420, justify="left")
        self.read_label.pack(anchor="w", padx=12)
        self.read_table = ttk.Frame(self)
        self.read_table.pack(anchor="w", padx=12, pady=(4, 0))

        ttk.Label(self, text="ISOTOPES", style="Field.TLabel").pack(
            anchor="w", padx=12, pady=(10, 2))
        ttk.Label(self, text="One 'El-A = percent' per line; blank is the natural "
                             "composition. What you leave out is the balance, so "
                             "'U-235 = 4.95' is the whole of an enriched fuel.",
                  style="Muted.TLabel", wraplength=420, justify="left").pack(
            anchor="w", padx=12)
        iso = ttk.Frame(self)
        iso.pack(anchor="w", padx=12, pady=(4, 0))
        self.iso_text = tk.Text(iso, height=3, width=34, wrap="none", undo=True)
        if fonts is not None:
            theme.style_text(self.iso_text, fonts)
        self.iso_text.insert("1.0", g4molecule.enrichment_to_text(self.enrichment))
        self.iso_text.pack(side="left")
        ttk.Button(iso, text="Natural", style="Small.TButton",
                   command=self._natural).pack(side="left", anchor="n", padx=(8, 0))
        self.iso_label = ttk.Label(self, text="", style="Muted.TLabel", wraplength=420,
                                   justify="left")
        self.iso_label.pack(anchor="w", padx=12, pady=(4, 0))

        self.message = ttk.Label(self, text="", style="Muted.TLabel",
                                 foreground=theme.DANGER, wraplength=420, justify="left")
        self.message.pack(anchor="w", padx=12, pady=(6, 0))
        buttons = ttk.Frame(self)
        buttons.pack(fill="x", padx=12, pady=12)
        self.save_button = ttk.Button(buttons, text="Save", style="Accent.TButton",
                                      command=self._save)
        self.save_button.pack(side="right")
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="right",
                                                                       padx=(0, 8))
        self.formula_var.trace_add("write", lambda *a: self._show_read())
        self.iso_text.bind("<KeyRelease>", lambda e: self._show_read())
        self._show_read()

    def _natural(self):
        self.iso_text.delete("1.0", "end")
        self._show_read()

    def _read_enrichment(self):
        return g4molecule.normalise_enrichment(
            g4molecule.parse_enrichment(self.iso_text.get("1.0", "end-1c")))

    def _show_read(self):
        """The formula as read, and the isotopes as read; Save only when both read."""
        for child in self.read_table.winfo_children():
            child.destroy()
        self.shown_counts = None
        self.shown_fractions = None
        formula = self.formula_var.get()
        try:
            counts = g4molecule.parse_formula(formula)
        except g4molecule.FormulaError as e:
            self.read_label.configure(text=str(e), foreground=theme.DANGER)
            self.iso_label.configure(text="")
            self.save_button.state(["disabled"])
            return
        iso_error = None
        try:
            enrichment = self._read_enrichment()
            molecule = g4molecule.Molecule("preview", formula, enrichment=enrichment)
        except g4molecule.FormulaError as e:
            iso_error, enrichment = str(e), None
            molecule = g4molecule.Molecule("preview", formula)
        fractions = g4molecule.Mixture([(molecule, 1.0)]).element_mass_fractions()
        self.shown_counts = dict(counts)
        self.shown_fractions = dict(fractions)
        self.read_label.configure(
            foreground=theme.TEXT,
            text=f"{formula.strip()} reads as "
                 + ", ".join(f"{s} {n:g}" for s, n in counts.items())
                 + f"  -  {molecule.molar_mass:.4f} g/mol")
        for column, title in enumerate(("Element", "Atoms", "Share of the mass")):
            ttk.Label(self.read_table, text=title, style="Muted.TLabel").grid(
                row=0, column=column, sticky="w", padx=(0, 14))
        for row, (symbol, n) in enumerate(counts.items(), start=1):
            ttk.Label(self.read_table, text=symbol).grid(row=row, column=0, sticky="w")
            ttk.Label(self.read_table, text=f"{n:g}").grid(row=row, column=1, sticky="w")
            ttk.Label(self.read_table, text=f"{fractions[symbol] * 100:.2f}%").grid(
                row=row, column=2, sticky="w")
        if iso_error is not None:
            self.iso_label.configure(text=iso_error, foreground=theme.DANGER)
            self.save_button.state(["disabled"])
            return
        self.enrichment = enrichment
        stray = [s for s in enrichment if s not in counts]
        if stray:
            self.iso_label.configure(
                text=f"Isotopes given for {', '.join(stray)}, which {formula.strip()} "
                     "does not contain.", foreground=theme.POSITIVE)
        elif molecule.is_enriched():
            natural = g4molecule.Molecule("natural", formula)
            self.iso_label.configure(
                text=f"{molecule.enrichment_text()}; {molecule.molar_mass:.4f} g/mol, "
                     f"against {natural.molar_mass:.4f} natural.", foreground=theme.VIOLET)
        else:
            self.iso_label.configure(text="Natural composition.",
                                     foreground=theme.TEXT_MUTED)
        self.save_button.state(["!disabled"])

    def _save(self):
        name = self.name_var.get().strip()
        if not name:
            self.message.configure(text="Give it a name.")
            return False
        try:
            density = float(self.density_var.get())
        except ValueError:
            self.message.configure(text="The density is not a number.")
            return False
        if not density > 0:
            self.message.configure(text="The density must be above 0.")
            return False
        try:
            enrichment = self._read_enrichment()
            self.result = g4molecule.Molecule(
                name, self.formula_var.get().strip(), density, self.phase_var.get(),
                description=self.note_var.get().strip(), enrichment=enrichment)
        except g4molecule.FormulaError as e:
            self.message.configure(text=str(e))
            return False
        self.destroy()
        return True


class LayersDialog(tk.Toplevel):
    """
    Add a layered shape: concentric shells, innermost first (piece 2, M2b).

    Multiphysics' own: no Geant4 material is asked per layer (the project owner's Option
    A). Every layer is made empty, and each is filled in the body panel like
    any other body. The bodies written are g4gen's make_layered_sphere /
    make_layered_tube, as the shared LayeredShapeDialog makes them - only the
    material differs (G4_Galactic, empty) - so a layered body from an older
    file opens, shows and saves as it always did. Lengths are shown full; the
    file keeps half-lengths, as in the panel.
    """

    def __init__(self, parent):
        super().__init__(parent)
        self.title("Add a layered shape")
        self.resizable(False, False)
        theme.style_dialog(self)
        self.result = None
        self.grab_set()

        form = ttk.Frame(self)
        form.pack(fill="x", padx=12, pady=(12, 4))
        ttk.Label(form, text="Name").grid(row=0, column=0, sticky="w", pady=3)
        self.prefix_var = tk.StringVar(value="Core")
        ttk.Entry(form, textvariable=self.prefix_var, width=18).grid(
            row=0, column=1, columnspan=3, sticky="w", padx=(8, 0))
        ttk.Label(form, text="layers are named <name>_L1, _L2, ...",
                  style="Muted.TLabel").grid(row=1, column=1, columnspan=4, sticky="w",
                                             padx=(8, 0))
        ttk.Label(form, text="Shape").grid(row=2, column=0, sticky="w", pady=3)
        self.shape_var = tk.StringVar(value="sphere")
        shapes = ttk.Frame(form)
        shapes.grid(row=2, column=1, columnspan=4, sticky="w", padx=(8, 0))
        for value, label in (("sphere", "Sphere"), ("tube", "Tube")):
            ttk.Radiobutton(shapes, text=label, value=value, variable=self.shape_var,
                            command=self._paint).pack(side="left", padx=(0, 10))
        self.length_label = ttk.Label(form, text="Length")
        self.length_var = tk.StringVar(value="20")
        self.length_entry = ttk.Entry(form, textvariable=self.length_var, width=8)
        ttk.Label(form, text="Unit").grid(row=4, column=0, sticky="w", pady=3)
        self.unit_var = tk.StringVar(value="cm")
        ttk.Combobox(form, textvariable=self.unit_var, values=g4dialogs.UNITS_LENGTH,
                     state="readonly", width=6).grid(row=4, column=1, sticky="w",
                                                     padx=(8, 0))
        ttk.Label(form, text="Centre at").grid(row=5, column=0, sticky="w", pady=3)
        self.centre_vars = [tk.StringVar(value="0") for _axis in "xyz"]
        for i, var in enumerate(self.centre_vars):
            ttk.Entry(form, textvariable=var, width=6).grid(
                row=5, column=1 + i, sticky="w", padx=(8 if i == 0 else 4, 0))
        self.pos_unit_var = tk.StringVar(value="cm")
        ttk.Combobox(form, textvariable=self.pos_unit_var, values=g4dialogs.UNITS_LENGTH,
                     state="readonly", width=5).grid(row=5, column=4, sticky="w",
                                                     padx=(4, 0))

        ttk.Label(self, text="LAYERS, INNERMOST FIRST", style="Field.TLabel").pack(
            anchor="w", padx=12, pady=(10, 2))
        self.rows_frame = ttk.Frame(self)
        self.rows_frame.pack(anchor="w", padx=12)
        self.thickness_vars = [tk.StringVar(value="1")]
        ttk.Button(self, text="+ Add a layer", style="Small.TButton",
                   command=self._add_layer).pack(anchor="w", padx=12, pady=(4, 0))
        ttk.Label(self, text="Each layer starts empty. Fill each one in the panel "
                             "beside the 3-D view once it is made.",
                  style="Muted.TLabel", wraplength=420, justify="left").pack(
            anchor="w", padx=12, pady=(8, 0))
        self.message = ttk.Label(self, text="", style="Muted.TLabel",
                                 foreground=theme.DANGER, wraplength=420, justify="left")
        self.message.pack(anchor="w", padx=12)
        buttons = ttk.Frame(self)
        buttons.pack(fill="x", padx=12, pady=12)
        ttk.Button(buttons, text="Make the layers", style="Accent.TButton",
                   command=self._on_save).pack(side="right")
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="right",
                                                                       padx=(0, 8))
        self._paint()

    def _add_layer(self):
        self.thickness_vars.append(tk.StringVar(value="1"))
        self._paint()

    def _drop_layer(self, index):
        if len(self.thickness_vars) > 1:
            del self.thickness_vars[index]
        self._paint()

    def _paint(self):
        if self.shape_var.get() == "tube":
            self.length_label.grid(row=3, column=0, sticky="w", pady=3)
            self.length_entry.grid(row=3, column=1, sticky="w", padx=(8, 0))
        else:
            self.length_label.grid_remove()
            self.length_entry.grid_remove()
        for child in self.rows_frame.winfo_children():
            child.destroy()
        ttk.Label(self.rows_frame, text="Layer", style="Muted.TLabel").grid(
            row=0, column=0, sticky="w")
        ttk.Label(self.rows_frame, text="Thickness", style="Muted.TLabel").grid(
            row=0, column=1, sticky="w", padx=(8, 0))
        for i, var in enumerate(self.thickness_vars, start=1):
            ttk.Label(self.rows_frame, text=f"L{i}").grid(row=i, column=0, sticky="w")
            ttk.Entry(self.rows_frame, textvariable=var, width=8).grid(
                row=i, column=1, sticky="w", padx=(8, 0), pady=1)
            ttk.Button(self.rows_frame, text="x", style="Small.TButton", width=2,
                       command=lambda r=i - 1: self._drop_layer(r)).grid(
                row=i, column=2, padx=(4, 0))

    def _number(self, label, text, positive=True):
        try:
            value = float(text)
        except ValueError:
            raise ValueError(f"{label}: {text!r} is not a number.")
        if value != value or abs(value) == float("inf"):
            raise ValueError(f"{label}: {text!r} is not a number.")
        if positive and not value > 0:
            raise ValueError(f"{label} must be above 0.")
        return value

    def _on_save(self):
        prefix = self.prefix_var.get().strip()
        if not prefix:
            self.message.configure(text="The layers need a name.")
            return
        try:
            layers = [{"thickness": self._number(f"Layer L{i}", var.get()),
                       "material": BodyPanel.EMPTY, "sensitive": False}
                      for i, var in enumerate(self.thickness_vars, start=1)]
            centre = {axis: self._number(f"Centre {axis}", var.get(), positive=False)
                      for axis, var in zip("xyz", self.centre_vars)}
            if self.shape_var.get() == "tube":
                length = self._number("Length", self.length_var.get())
                made = g4gen.make_layered_tube(prefix, layers, length / 2.0, center=centre,
                                               pos_unit=self.pos_unit_var.get(),
                                               unit=self.unit_var.get())
            else:
                made = g4gen.make_layered_sphere(prefix, layers, center=centre,
                                                 pos_unit=self.pos_unit_var.get(),
                                                 unit=self.unit_var.get())
        except ValueError as e:
            self.message.configure(text=str(e))
            return
        said = next((said for said in (g4placement.refuse_a_written_name(v["name"])
                                       for v in made) if said), "")
        if said:
            self.message.configure(text=said)
            return
        self.result = made
        self.destroy()


class MeshImportDialog(tk.Toplevel):
    """
    Bring a CAD body in as a shape.

    Everything on this dialog exists because an STL does not carry it: the file
    has no units, no placement and no name worth using. What it does carry -
    volume, extent, whether the surface actually closes - is measured and shown
    before anything is committed, because a mesh that fails those checks will
    give wrong answers rather than obvious ones.
    """

    def __init__(self, parent, existing_names):
        super().__init__(parent)
        self.title("Import a CAD shape")
        self.resizable(False, False)
        theme.style_dialog(self)
        self.result = None
        self.source = ""
        self.existing = list(existing_names)
        self.mesh = None
        self.grab_set()

        row = 0
        ttk.Label(self, text="Exported mesh file", style="Heading.TLabel").grid(
            row=row, column=0, columnspan=3, sticky="w", padx=12, pady=(12, 2))
        row += 1
        ttk.Label(self,
                  text="SolidWorks: File -> Save As -> STL. Set the units to "
                       "millimetres and the resolution to Fine. Native .SLDPRT, "
                       ".SLDASM and Parasolid cannot be read: evaluating them "
                       "needs the CAD kernel itself. A STEP or BREP file is "
                       "read as a solid by Import part, not here.",
                  style="Muted.TLabel", wraplength=470,
                  justify="left").grid(row=row, column=0, columnspan=3,
                                       sticky="w", padx=12)
        row += 1

        self.path_var = tk.StringVar()
        picker = ttk.Frame(self)
        picker.grid(row=row, column=0, columnspan=3, sticky="we", padx=12,
                    pady=(8, 4))
        ttk.Entry(picker, textvariable=self.path_var, width=48).pack(
            side="left", fill="x", expand=True)
        ttk.Button(picker, text="Browse", style="Small.TButton",
                   command=self._browse).pack(side="left", padx=(6, 0))
        row += 1

        fields = ttk.Frame(self)
        fields.grid(row=row, column=0, columnspan=3, sticky="w", padx=12)
        self.name_var = tk.StringVar()
        self.unit_var = tk.StringVar(value="mm")
        self.scale_var = tk.StringVar(value="1.0")
        self.mother_var = tk.StringVar(value="World")

        ttk.Label(fields, text="Name").grid(row=0, column=0, sticky="e", pady=3)
        ttk.Entry(fields, textvariable=self.name_var, width=20).grid(
            row=0, column=1, sticky="w", padx=8)
        ttk.Label(fields, text="File units").grid(row=0, column=2, sticky="e",
                                                  padx=(12, 0))
        unit = ttk.Combobox(fields, textvariable=self.unit_var, width=8,
                            state="readonly",
                            values=["mm", "cm", "m", "in", "ft", "um"])
        unit.grid(row=0, column=3, sticky="w", padx=8)
        unit.bind("<<ComboboxSelected>>", lambda e: self._reload())

        ttk.Label(fields, text="Extra scale").grid(row=1, column=0, sticky="e",
                                                   pady=3)
        ttk.Entry(fields, textvariable=self.scale_var, width=20,
                  style="Data.TEntry").grid(row=1, column=1, sticky="w", padx=8)
        ttk.Label(fields, text="Parent").grid(row=1, column=2, sticky="e",
                                              padx=(12, 0))
        ttk.Combobox(fields, textvariable=self.mother_var, width=8,
                     values=["World"] + self.existing).grid(row=1, column=3,
                                                            sticky="w", padx=8)
        row += 1

        place = ttk.Frame(self)
        place.grid(row=row, column=0, columnspan=3, sticky="w", padx=12,
                   pady=(8, 0))
        ttk.Label(place, text="Position").grid(row=0, column=0, sticky="e")
        self.pos_vars = []
        for index, axis in enumerate("xyz"):
            var = tk.StringVar(value="0")
            self.pos_vars.append(var)
            ttk.Label(place, text=axis).grid(row=0, column=1 + index * 2,
                                             sticky="e", padx=(10, 2))
            ttk.Entry(place, textvariable=var, width=7,
                      style="Data.TEntry").grid(row=0, column=2 + index * 2,
                                                sticky="w")
        self.pos_unit_var = tk.StringVar(value="cm")
        ttk.Combobox(place, textvariable=self.pos_unit_var, width=5,
                     state="readonly", values=["mm", "cm", "m"]).grid(
            row=0, column=7, padx=(10, 0))
        row += 1

        options = ttk.Frame(self)
        options.grid(row=row, column=0, columnspan=3, sticky="w", padx=12,
                     pady=(10, 0))
        self.split_var = tk.BooleanVar(value=False)
        self.centre_var = tk.BooleanVar(value=False)
        self.sensitive_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(options, text="Split an assembly into separate bodies",
                        variable=self.split_var,
                        command=self._describe).pack(anchor="w")
        ttk.Checkbutton(options, text="Move the body onto its own centre of "
                                      "volume", variable=self.centre_var).pack(
            anchor="w")
        ttk.Checkbutton(options, text="Score energy deposited here",
                        variable=self.sensitive_var).pack(anchor="w")
        row += 1

        self.report = ttk.Label(self, text="Pick a file to see what is in it.",
                                style="Muted.TLabel", wraplength=470,
                                justify="left")
        self.report.grid(row=row, column=0, columnspan=3, sticky="w", padx=12,
                         pady=(12, 0))
        row += 1

        buttons = ttk.Frame(self)
        buttons.grid(row=row, column=0, columnspan=3, pady=12)
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="left",
                                                                     padx=6)
        self.ok_button = ttk.Button(buttons, text="Import", style="Accent.TButton",
                                    command=self._import, state="disabled")
        self.ok_button.pack(side="left", padx=6)

    # -- loading -------------------------------------------------------------
    def _browse(self):
        path = filedialog.askopenfilename(
            title="Choose a mesh exported from CAD",
            parent=self,
            filetypes=[("Mesh files", "*.stl *.obj *.ply"),
                       ("STL", "*.stl"), ("All files", "*.*")])
        if path:
            self.path_var.set(path)
            if not self.name_var.get().strip():
                stem = os.path.splitext(os.path.basename(path))[0]
                self.name_var.set(_safe_name(stem))
            self._reload()

    def _reload(self):
        path = self.path_var.get().strip()
        if not path:
            return
        try:
            self.mesh = g4mesh.load(path, self.unit_var.get())
            self.mesh.fix_orientation()
        except g4mesh.MeshError as e:
            self.mesh = None
            self.source = ""
            self.ok_button.configure(state="disabled")
            self.report.configure(text=str(e), foreground=theme.DANGER)
            return
        self.source = path
        self.ok_button.configure(state="normal")
        self._describe()

    def _describe(self):
        if not self.mesh:
            return
        lines = [self.mesh.summary()]
        if self.split_var.get():
            try:
                parts = self.mesh.components()
                lines.append(f"{len(parts)} separate bodies: " +
                             ", ".join(f"{p.volume_mm3() / 1000.0:.3g} cm3"
                                       for p in parts[:6]) +
                             (" ..." if len(parts) > 6 else ""))
            except g4mesh.MeshError as e:
                lines.append(str(e))
        problems = self.mesh.check()
        colour = theme.NEUTRAL if not problems else theme.POSITIVE
        for problem in problems:
            lines.append("! " + problem)
        if not problems:
            lines.append("Closed surface, consistently wound. Compare the volume "
                         "above against the mass properties your CAD reports.")
        self.report.configure(text="\n".join(lines), foreground=colour)

    # -- committing ----------------------------------------------------------
    def _import(self):
        if not self.mesh:
            return
        name = _safe_name(self.name_var.get().strip())
        if not name:
            messagebox.showerror("Import", "Give the body a name.", parent=self)
            return
        try:
            scale = float(self.scale_var.get())
            position = {axis: float(var.get())
                        for axis, var in zip("xyz", self.pos_vars)}
        except ValueError:
            messagebox.showerror("Import", "The scale and position have to be "
                                           "numbers.", parent=self)
            return
        if scale <= 0:
            messagebox.showerror("Import", "The scale has to be positive.",
                                 parent=self)
            return

        meshes = [(name, self.mesh)]
        if self.split_var.get():
            try:
                parts = self.mesh.components()
            except g4mesh.MeshError as e:
                messagebox.showerror("Import", str(e), parent=self)
                return
            if len(parts) > 1:
                meshes = [(f"{name}_{i}", part)
                          for i, part in enumerate(parts, start=1)]

        taken = set(self.existing)
        for candidate, _ in meshes:
            if candidate in taken:
                messagebox.showerror(
                    "Import", f"A volume called {candidate} already exists.",
                    parent=self)
                return

        # Each body gets its own STL beside the original, so the geometry keeps
        # working after a split and the project generator has one file per body.
        folder = os.path.join(os.path.dirname(os.path.abspath(self.source)),
                              "g4_meshes")
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError as e:
            messagebox.showerror("Import", f"Could not write beside the source "
                                           f"file: {e}", parent=self)
            return

        volumes = []
        for body_name, mesh in meshes:
            body = mesh.copy()
            if self.centre_var.get():
                body.centre_on_origin()
            target = os.path.join(folder, f"{body_name}.stl")
            try:
                body.write_binary_stl(target)
            except OSError as e:
                messagebox.showerror("Import", f"Could not write {target}: {e}",
                                     parent=self)
                return
            volumes.append({
                "name": body_name,
                "shape": "mesh",
                # The written file is already in millimetres at the chosen unit,
                # so it is read straight back as mm.
                "params": {"file": target, "unit": "mm", "scale": scale,
                           "stl_name": f"{body_name}.stl",
                           "source": self.source},
                "unit": "mm",
                "material": "G4_Fe",
                "mother": self.mother_var.get() or "World",
                "pos": position,
                "pos_unit": self.pos_unit_var.get(),
                "color": "0.85 0.55 0.30 0.45",
                "sensitive": bool(self.sensitive_var.get()),
            })
        self.result = volumes
        self.destroy()


def _safe_name(text):
    """A name Geant4 and the C++ generator will both accept."""
    cleaned = "".join(ch if ch.isalnum() or ch == "_" else "_" for ch in text)
    cleaned = cleaned.strip("_")
    if cleaned and cleaned[0].isdigit():
        cleaned = "m" + cleaned
    return cleaned


class MotionDialog(tk.Toplevel):
    """
    What moves about one body, and what drives it.

    A formula rather than a list of waypoints, because the interesting motions
    are not waypoints: a rod that withdraws over an hour is one line, and a rod
    that chases the temperature it is controlling cannot be written as waypoints
    at all - the schedule does not exist until the run produces it.
    """

    def __init__(self, parent, region, spec):
        super().__init__(parent)
        self.title(f"Movement of {region.name}")
        self.geometry("760x600")
        theme.style_dialog(self)
        self.region = region
        self.spec = spec
        self.volume = region.volume
        self.motions = [g4motion.Motion.from_dict(m.to_dict())
                        for m in region.motions]
        self.signals = g4motion.available_signals(spec)
        self.saved = False
        self.grab_set()

        ttk.Label(self, text=f"{region.name} - {self.volume.get('shape')}",
                  style="Heading.TLabel").pack(anchor="w", padx=12, pady=(12, 0))
        ttk.Label(self, text="Each line is one thing about this body that "
                             "changes while the run happens. Write it as a "
                             "formula in t (seconds) and anything the model "
                             "computes.",
                  style="Muted.TLabel", wraplength=720,
                  justify="left").pack(anchor="w", padx=12, pady=(2, 8))

        self.tree = ttk.Treeview(self, columns=("law", "kind"),
                                 show="tree headings", selectmode="browse",
                                 height=5)
        for key, title, width in (("#0", "What moves", 150),
                                  ("law", "How", 430), ("kind", "Driven by", 140)):
            self.tree.heading(key, text=title)
            self.tree.column(key, width=width)
        self.tree.tag_configure("bad", foreground=theme.DANGER)
        self.tree.tag_configure("feedback", foreground=theme.VIOLET)
        self.tree.pack(fill="x", padx=12)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._load_selected())

        row = ttk.Frame(self)
        row.pack(fill="x", padx=12, pady=(6, 0))
        ttk.Button(row, text="Remove", style="Small.TButton",
                   command=self._remove).pack(side="left")
        ttk.Button(row, text="Add / update", style="Accent.TButton",
                   command=self._add).pack(side="left", padx=(8, 0))

        form = ttk.Frame(self)
        form.pack(fill="x", padx=12, pady=(10, 0))

        ttk.Label(form, text="What moves").grid(row=0, column=0, sticky="e",
                                                pady=3)
        self.target_var = tk.StringVar()
        targets = g4motion.targets_for(self.volume)
        self.target_combo = ttk.Combobox(form, textvariable=self.target_var,
                                         values=targets, state="readonly",
                                         width=18)
        self.target_combo.grid(row=0, column=1, sticky="w", padx=8)
        self.target_var.set(targets[2] if len(targets) > 2 else targets[0])
        self.target_combo.bind("<<ComboboxSelected>>",
                               lambda e: self._target_changed())
        self.now_label = ttk.Label(form, text="", style="Muted.TLabel")
        self.now_label.grid(row=0, column=2, sticky="w", padx=(8, 0))

        ttk.Label(form, text="Formula").grid(row=1, column=0, sticky="e", pady=3)
        self.expr_var = tk.StringVar(value="0")
        entry = ttk.Entry(form, textvariable=self.expr_var, width=54,
                          style="Data.TEntry")
        entry.grid(row=1, column=1, columnspan=2, sticky="w", padx=8)
        entry.bind("<KeyRelease>", lambda e: self._check())

        limits = ttk.Frame(form)
        limits.grid(row=2, column=1, columnspan=2, sticky="w", padx=8, pady=3)
        self.min_var = tk.StringVar()
        self.max_var = tk.StringVar()
        self.rate_var = tk.StringVar()
        for label, var in (("never below", self.min_var),
                           ("never above", self.max_var),
                           ("drive speed /s", self.rate_var)):
            ttk.Label(limits, text=label, style="Muted.TLabel").pack(side="left")
            ttk.Entry(limits, textvariable=var, width=9,
                      style="Data.TEntry").pack(side="left", padx=(4, 14))

        self.check_label = ttk.Label(self, text="", style="Muted.TLabel",
                                     wraplength=720, justify="left")
        self.check_label.pack(anchor="w", padx=12, pady=(8, 0))

        # -- what a formula is allowed to say ------------------------------
        ttk.Label(self, text="YOU CAN USE", style="Field.TLabel").pack(
            anchor="w", padx=12, pady=(10, 2))
        holder = ttk.Frame(self)
        holder.pack(fill="both", expand=True, padx=12)
        self.signal_list = tk.Listbox(holder, height=6, exportselection=False)
        theme.style_listbox(self.signal_list)
        scroll = ttk.Scrollbar(holder, orient="vertical",
                               command=self.signal_list.yview)
        self.signal_list.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.signal_list.pack(side="left", fill="both", expand=True)
        for name, description in self.signals.items():
            self.signal_list.insert("end", f"{name}   -   {description}")
        self.signal_list.bind("<Double-Button-1>", lambda e: self._insert_signal())
        ttk.Label(self, text="Double-click one to paste it in. Signals other "
                             "than t are produced by the run, so a formula "
                             "using them cannot be previewed until something "
                             "has computed them.",
                  style="Muted.TLabel", wraplength=720,
                  justify="left").pack(anchor="w", padx=12, pady=(4, 0))

        buttons = ttk.Frame(self)
        buttons.pack(pady=12)
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="left",
                                                                     padx=6)
        ttk.Button(buttons, text="Save", style="Accent.TButton",
                   command=self._save).pack(side="left", padx=6)

        self._target_changed()
        self._refresh()

    # -- helpers -------------------------------------------------------------
    def _target_changed(self):
        target = self.target_var.get()
        unit = g4motion.target_unit(self.volume, target)
        now = g4motion.current_value(self.volume, target)
        self.now_label.configure(text=f"now {now:g} {unit}   (formulas read in "
                                      f"{unit})")
        self._check()

    def _insert_signal(self):
        selection = self.signal_list.curselection()
        if not selection:
            return
        name = list(self.signals)[selection[0]]
        self.expr_var.set((self.expr_var.get() + " " + name).strip())
        self._check()

    def _current(self):
        def number(var):
            text = var.get().strip()
            return float(text) if text else None
        return g4motion.Motion(
            target=self.target_var.get(), expression=self.expr_var.get(),
            minimum=number(self.min_var), maximum=number(self.max_var),
            rate_limit=number(self.rate_var))

    def _check(self):
        try:
            motion = self._current()
        except ValueError:
            self.check_label.configure(text="The limits must be numbers.",
                                       foreground=theme.DANGER)
            return None
        problems = motion.problems(self.volume, set(self.signals))
        if problems:
            self.check_label.configure(text="   ".join(problems),
                                       foreground=theme.DANGER)
            return None
        unit = g4motion.target_unit(self.volume, motion.target)
        if motion.is_scheduled():
            span = g4motion.travel(motion, self.volume, self.spec, 0.0,
                                   self.spec.solver.get("t_end", 3600.0))
            text = "A function of time."
            if span:
                text += (f" Over the run it goes from {span[0]:g} to "
                         f"{span[1]:g} {unit}.")
        else:
            text = ("Driven by " + ", ".join(motion.names()) +
                    " - a feedback loop through the geometry. It cannot be "
                    "previewed until a run produces those.")
        self.check_label.configure(text=text, foreground=theme.NEUTRAL)
        return motion

    def _refresh(self):
        self.tree.delete(*self.tree.get_children())
        allowed = set(self.signals)
        for motion in self.motions:
            problems = motion.problems(self.volume, allowed)
            if problems:
                kind, tag = "broken", "bad"
            elif motion.is_scheduled():
                kind, tag = "time", ""
            else:
                kind, tag = ", ".join(motion.names()), "feedback"
            self.tree.insert("", "end", text=motion.target,
                             values=(motion.describe(self.volume), kind),
                             tags=(tag,) if tag else ())

    def _load_selected(self):
        selection = self.tree.selection()
        if not selection:
            return
        motion = self.motions[self.tree.index(selection[0])]
        self.target_var.set(motion.target)
        self.expr_var.set(motion.expression)
        self.min_var.set("" if motion.minimum is None else f"{motion.minimum:g}")
        self.max_var.set("" if motion.maximum is None else f"{motion.maximum:g}")
        self.rate_var.set("" if motion.rate_limit is None
                          else f"{motion.rate_limit:g}")
        self._target_changed()

    def _add(self):
        motion = self._check()
        if motion is None:
            return
        # One law per target: two formulas for the same axis would fight, and
        # whichever ran last would win silently.
        for index, existing in enumerate(self.motions):
            if existing.target == motion.target:
                self.motions[index] = motion
                break
        else:
            self.motions.append(motion)
        self._refresh()

    def _remove(self):
        selection = self.tree.selection()
        if selection:
            del self.motions[self.tree.index(selection[0])]
            self._refresh()

    def _save(self):
        self.region.motions = self.motions
        self.saved = True
        self.destroy()
