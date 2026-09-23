#!/usr/bin/env python3
"""
Multiphysics System Simulator - a desktop app for describing a physical system
and evolving it in time, with the couplings between domains made explicit.

The System workspace is the app: a geometry filled with real matter, evolving
heat, chemistry, flow, mechanics, transport, damage and the rest on one clock,
solved in-process or handed to a native solver. The Geant4 project and NAA
workspaces are the tooling this grew out of; particle transport is one domain
here and Geant4 one engine among several.

Run with:
    python app.py

Requires Python with tkinter, plus NumPy and SciPy for the integrators
(`pip install -r requirements.txt`). Every solver is optional
and needed only by the studies that call it: generating a Geant4 C++ project
needs no Geant4 install, building and running the result does (see the
README.md inside each generated project).
"""

import copy
import os
import queue
import subprocess
import sys
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, scrolledtext

import g4activation
import g4build
import g4gen
import g4placement
import g4preview
import g4spectrum
import g4interview
import g4spatialpage
import theme

UNITS_LENGTH = ["mm", "cm", "m"]
UNITS_ENERGY = ["eV", "keV", "MeV", "GeV"]


# ---------------------------------------------------------------------------
# Isotope / element / material dialogs
# ---------------------------------------------------------------------------

class IsotopeDialog(tk.Toplevel):
    """Add or edit one isotope (Z, A, atomic mass, abundance)."""

    def __init__(self, parent, isotope=None):
        super().__init__(parent)
        self.title("Edit Isotope" if isotope else "Add Isotope")
        self.resizable(False, False)
        theme.style_dialog(self)
        self.result = None
        self.grab_set()

        iso = isotope or {"Z": 5, "A": 10, "mass": 10.0129, "abundance": 100.0}

        ttk.Label(self, text="Preset:").grid(row=0, column=0, sticky="e", padx=6, pady=6)
        self.preset_var = tk.StringVar()
        preset = ttk.Combobox(self, textvariable=self.preset_var,
                              values=sorted(g4gen.COMMON_ISOTOPES.keys()),
                              state="readonly", width=18)
        preset.grid(row=0, column=1, sticky="w", padx=6)
        preset.bind("<<ComboboxSelected>>", self._apply_preset)

        self.z_var = tk.IntVar(value=int(iso["Z"]))
        self.a_var = tk.IntVar(value=int(iso["A"]))
        self.mass_var = tk.DoubleVar(value=float(iso["mass"]))
        self.abund_var = tk.DoubleVar(value=float(iso["abundance"]))

        rows = [
            ("Z (protons):", self.z_var),
            ("A (nucleons):", self.a_var),
            ("Atomic mass (g/mole):", self.mass_var),
            ("Abundance (%):", self.abund_var),
        ]
        for i, (label, var) in enumerate(rows, start=1):
            ttk.Label(self, text=label).grid(row=i, column=0, sticky="e", padx=6, pady=4)
            ttk.Entry(self, textvariable=var, width=20).grid(row=i, column=1, sticky="w", padx=6)

        ttk.Label(self, text="Abundances across all isotopes\nof an element must total 100%.",
                  style="Muted.TLabel", justify="left").grid(
            row=len(rows) + 1, column=0, columnspan=2, sticky="w", padx=8, pady=(8, 0))

        btns = ttk.Frame(self)
        btns.grid(row=len(rows) + 2, column=0, columnspan=2, pady=10)
        ttk.Button(btns, text="Cancel", command=self.destroy).pack(side="left", padx=6)
        ttk.Button(btns, text="Save", command=self._on_save).pack(side="left", padx=6)

    def _apply_preset(self, _event=None):
        key = self.preset_var.get()
        if key in g4gen.COMMON_ISOTOPES:
            z, a, mass = g4gen.COMMON_ISOTOPES[key]
            self.z_var.set(z)
            self.a_var.set(a)
            self.mass_var.set(mass)

    def _on_save(self):
        try:
            z, a = self.z_var.get(), self.a_var.get()
            mass, ab = self.mass_var.get(), self.abund_var.get()
        except tk.TclError:
            messagebox.showerror("Invalid", "All fields must be numbers.", parent=self)
            return
        if z <= 0 or a <= 0 or mass <= 0:
            messagebox.showerror("Invalid", "Z, A and mass must be positive.", parent=self)
            return
        if not (0 < ab <= 100):
            messagebox.showerror("Invalid", "Abundance must be between 0 and 100.", parent=self)
            return
        self.result = {"Z": z, "A": a, "mass": mass, "abundance": ab}
        self.destroy()


class ElementDialog(tk.Toplevel):
    """Add or edit one element within a custom material."""

    def __init__(self, parent, element=None):
        super().__init__(parent)
        self.title("Edit Element" if element else "Add Element")
        self.resizable(False, False)
        theme.style_dialog(self)
        self.result = None
        self.grab_set()

        el = element or {"symbol": "B", "name": "", "natoms": 1, "isotopes": []}
        self.isotopes = [dict(i) for i in el.get("isotopes", [])]

        ttk.Label(self, text="Chemical symbol:").grid(row=0, column=0, sticky="e", padx=6, pady=5)
        self.symbol_var = tk.StringVar(value=el["symbol"])
        ttk.Entry(self, textvariable=self.symbol_var, width=10).grid(row=0, column=1, sticky="w", padx=6)

        ttk.Label(self, text="Atoms per molecule:").grid(row=1, column=0, sticky="e", padx=6, pady=5)
        self.natoms_var = tk.IntVar(value=int(el.get("natoms", 1)))
        ttk.Entry(self, textvariable=self.natoms_var, width=10).grid(row=1, column=1, sticky="w", padx=6)

        self.natural_var = tk.BooleanVar(value=not self.isotopes)
        ttk.Checkbutton(self, text="Use natural isotopic composition (from NIST)",
                        variable=self.natural_var,
                        command=self._toggle_natural).grid(
            row=2, column=0, columnspan=3, sticky="w", padx=8, pady=6)

        self.iso_frame = ttk.LabelFrame(self, text="Isotopes (custom enrichment)")
        self.iso_frame.grid(row=3, column=0, columnspan=3, sticky="nsew", padx=8, pady=4)

        cols = ("Z", "A", "mass", "abundance")
        self.iso_tree = ttk.Treeview(self.iso_frame, columns=cols, show="headings", height=5)
        for c, w in zip(cols, (50, 50, 110, 100)):
            self.iso_tree.heading(c, text=c.capitalize())
            self.iso_tree.column(c, width=w, anchor="w")
        self.iso_tree.pack(fill="both", expand=True, padx=6, pady=4)

        ibtns = ttk.Frame(self.iso_frame)
        ibtns.pack(fill="x", padx=6, pady=4)
        ttk.Button(ibtns, text="Add", command=self._add_iso).pack(side="left", padx=3)
        ttk.Button(ibtns, text="Edit", command=self._edit_iso).pack(side="left", padx=3)
        ttk.Button(ibtns, text="Delete", command=self._del_iso).pack(side="left", padx=3)
        self.total_label = ttk.Label(ibtns, text="")
        self.total_label.pack(side="right", padx=6)

        ttk.Label(self, text="Element name is auto-generated; leave the symbol standard\n"
                             "(B, U, Li...) so Geant4 recognizes it.",
                  style="Muted.TLabel", justify="left").grid(
            row=4, column=0, columnspan=3, sticky="w", padx=8, pady=(4, 0))

        btns = ttk.Frame(self)
        btns.grid(row=5, column=0, columnspan=3, pady=10)
        ttk.Button(btns, text="Cancel", command=self.destroy).pack(side="left", padx=6)
        ttk.Button(btns, text="Save", command=self._on_save).pack(side="left", padx=6)

        self._refresh_iso()
        self._toggle_natural()

    def _toggle_natural(self):
        state = "disabled" if self.natural_var.get() else "normal"
        for child in self.iso_frame.winfo_children():
            try:
                child.configure(state=state)
            except tk.TclError:
                for sub in child.winfo_children():
                    try:
                        sub.configure(state=state)
                    except tk.TclError:
                        pass

    def _refresh_iso(self):
        self.iso_tree.delete(*self.iso_tree.get_children())
        for idx, i in enumerate(self.isotopes):
            self.iso_tree.insert("", "end", iid=str(idx),
                                 values=(i["Z"], i["A"], i["mass"], f'{i["abundance"]}%'))
        total = sum(float(i["abundance"]) for i in self.isotopes)
        color = theme.NEUTRAL if abs(total - 100.0) < 0.01 else theme.DANGER
        self.total_label.configure(text=f"Total: {total:.2f}%", foreground=color)

    def _add_iso(self):
        dlg = IsotopeDialog(self)
        self.wait_window(dlg)
        if dlg.result:
            self.isotopes.append(dlg.result)
            self._refresh_iso()

    def _edit_iso(self):
        sel = self.iso_tree.selection()
        if not sel:
            messagebox.showinfo("No selection", "Select an isotope first.", parent=self)
            return
        idx = int(sel[0])
        dlg = IsotopeDialog(self, isotope=self.isotopes[idx])
        self.wait_window(dlg)
        if dlg.result:
            self.isotopes[idx] = dlg.result
            self._refresh_iso()

    def _del_iso(self):
        sel = self.iso_tree.selection()
        if not sel:
            return
        del self.isotopes[int(sel[0])]
        self._refresh_iso()

    def _on_save(self):
        symbol = self.symbol_var.get().strip()
        if not symbol:
            messagebox.showerror("Invalid", "A chemical symbol is required.", parent=self)
            return
        try:
            natoms = self.natoms_var.get()
        except tk.TclError:
            messagebox.showerror("Invalid", "Atoms per molecule must be a whole number.", parent=self)
            return
        if natoms <= 0:
            messagebox.showerror("Invalid", "Atoms per molecule must be at least 1.", parent=self)
            return

        if self.natural_var.get():
            isotopes = []
        else:
            isotopes = self.isotopes
            if not isotopes:
                messagebox.showerror(
                    "Invalid",
                    "Add at least one isotope, or tick 'natural composition'.", parent=self)
                return
            total = sum(float(i["abundance"]) for i in isotopes)
            if abs(total - 100.0) > 0.01:
                messagebox.showerror(
                    "Invalid",
                    f"Isotope abundances total {total:.2f}%, but must total 100%.", parent=self)
                return

        self.result = {
            "symbol": symbol,
            "name": f"{symbol}_custom" if isotopes else "",
            "natoms": natoms,
            "isotopes": isotopes,
        }
        self.destroy()


class MaterialDialog(tk.Toplevel):
    """Add or edit a custom material built from elements/isotopes."""

    def __init__(self, parent, material=None):
        super().__init__(parent)
        self.title("Edit Material" if material else "Add Material")
        self.resizable(False, False)
        theme.style_dialog(self)
        self.result = None
        self.grab_set()

        m = material or {"name": "", "density": 1.0, "elements": []}
        self.elements = [copy.deepcopy(e) for e in m.get("elements", [])]

        ttk.Label(self, text="Material name:").grid(row=0, column=0, sticky="e", padx=6, pady=6)
        self.name_var = tk.StringVar(value=m["name"])
        ttk.Entry(self, textvariable=self.name_var, width=26).grid(row=0, column=1, sticky="w", padx=6)

        ttk.Label(self, text="Density (g/cm3):").grid(row=1, column=0, sticky="e", padx=6, pady=6)
        self.density_var = tk.DoubleVar(value=float(m["density"]))
        ttk.Entry(self, textvariable=self.density_var, width=12).grid(row=1, column=1, sticky="w", padx=6)

        frame = ttk.LabelFrame(self, text="Elements")
        frame.grid(row=2, column=0, columnspan=2, sticky="nsew", padx=8, pady=6)

        cols = ("symbol", "natoms", "composition")
        self.el_tree = ttk.Treeview(frame, columns=cols, show="headings", height=7)
        for c, w in zip(cols, (80, 70, 300)):
            self.el_tree.heading(c, text=c.capitalize())
            self.el_tree.column(c, width=w, anchor="w")
        self.el_tree.pack(fill="both", expand=True, padx=6, pady=4)

        ebtns = ttk.Frame(frame)
        ebtns.pack(fill="x", padx=6, pady=4)
        ttk.Button(ebtns, text="Add element...", command=self._add_el).pack(side="left", padx=3)
        ttk.Button(ebtns, text="Edit", command=self._edit_el).pack(side="left", padx=3)
        ttk.Button(ebtns, text="Delete", command=self._del_el).pack(side="left", padx=3)

        ttk.Label(self, text="Example: enriched B4C = element B (96% B-10, 4% B-11, 4 atoms)\n"
                             "plus element C (natural, 1 atom), density 2.52.",
                  style="Muted.TLabel", justify="left").grid(
            row=3, column=0, columnspan=2, sticky="w", padx=8)

        btns = ttk.Frame(self)
        btns.grid(row=4, column=0, columnspan=2, pady=10)
        ttk.Button(btns, text="Cancel", command=self.destroy).pack(side="left", padx=6)
        ttk.Button(btns, text="Save", command=self._on_save).pack(side="left", padx=6)

        self._refresh_el()

    def _describe(self, e):
        if not e.get("isotopes"):
            return "natural composition"
        return ", ".join(f'{e["symbol"]}-{i["A"]} {i["abundance"]}%' for i in e["isotopes"])

    def _refresh_el(self):
        self.el_tree.delete(*self.el_tree.get_children())
        for idx, e in enumerate(self.elements):
            self.el_tree.insert("", "end", iid=str(idx),
                                values=(e["symbol"], e.get("natoms", 1), self._describe(e)))

    def _add_el(self):
        dlg = ElementDialog(self)
        self.wait_window(dlg)
        if dlg.result:
            self.elements.append(dlg.result)
            self._refresh_el()

    def _edit_el(self):
        sel = self.el_tree.selection()
        if not sel:
            messagebox.showinfo("No selection", "Select an element first.", parent=self)
            return
        idx = int(sel[0])
        dlg = ElementDialog(self, element=self.elements[idx])
        self.wait_window(dlg)
        if dlg.result:
            self.elements[idx] = dlg.result
            self._refresh_el()

    def _del_el(self):
        sel = self.el_tree.selection()
        if not sel:
            return
        del self.elements[int(sel[0])]
        self._refresh_el()

    def _on_save(self):
        name = self.name_var.get().strip()
        if not name:
            messagebox.showerror("Invalid", "A material name is required.", parent=self)
            return
        try:
            density = self.density_var.get()
        except tk.TclError:
            messagebox.showerror("Invalid", "Density must be a number.", parent=self)
            return
        if density <= 0:
            messagebox.showerror("Invalid", "Density must be > 0.", parent=self)
            return
        if not self.elements:
            messagebox.showerror("Invalid", "Add at least one element.", parent=self)
            return
        self.result = {"name": name, "density": density, "elements": self.elements}
        self.destroy()


# ---------------------------------------------------------------------------
# Volume dialogs
# ---------------------------------------------------------------------------

class VolumeDialog(tk.Toplevel):
    """Add or edit a single geometry volume."""

    def __init__(self, parent, existing_names, materials, volume=None):
        super().__init__(parent)
        self.title("Edit Volume" if volume else "Add Volume")
        self.resizable(False, False)
        theme.style_dialog(self)
        self.result = None
        self.grab_set()

        v = volume or {
            "name": "", "shape": "box",
            "params": {"half_x": 5.0, "half_y": 5.0, "half_z": 5.0, "rmin": 0.0, "rmax": 5.0},
            "unit": "cm", "material": materials[0], "mother": "World",
            "pos": {"x": 0.0, "y": 0.0, "z": 0.0}, "pos_unit": "cm",
            "color": "0.5 0.5 0.5 0.5", "sensitive": False,
        }

        row = 0
        ttk.Label(self, text="Name:").grid(row=row, column=0, sticky="e", padx=6, pady=4)
        self.name_var = tk.StringVar(value=v["name"])
        ttk.Entry(self, textvariable=self.name_var, width=24).grid(
            row=row, column=1, columnspan=2, sticky="w", padx=6)
        row += 1

        ttk.Label(self, text="Shape:").grid(row=row, column=0, sticky="e", padx=6, pady=4)
        self.shape_var = tk.StringVar(value=v["shape"])
        shape_box = ttk.Combobox(self, textvariable=self.shape_var, values=g4gen.VALID_SHAPES,
                                 state="readonly", width=21)
        shape_box.grid(row=row, column=1, columnspan=2, sticky="w", padx=6)
        shape_box.bind("<<ComboboxSelected>>", lambda e: self._refresh_shape_fields())
        row += 1

        self.dims_frame = ttk.Frame(self)
        self.dims_frame.grid(row=row, column=0, columnspan=3, sticky="w")
        row += 1

        p = v["params"]
        self.dim_vars = {
            "half_x": tk.DoubleVar(value=p.get("half_x", 5.0)),
            "half_y": tk.DoubleVar(value=p.get("half_y", 5.0)),
            "half_z": tk.DoubleVar(value=p.get("half_z", 5.0)),
            "rmin": tk.DoubleVar(value=p.get("rmin", 0.0)),
            "rmax": tk.DoubleVar(value=p.get("rmax", 5.0)),
        }

        ttk.Label(self, text="Dimension unit:").grid(row=row, column=0, sticky="e", padx=6, pady=4)
        self.unit_var = tk.StringVar(value=v["unit"])
        ttk.Combobox(self, textvariable=self.unit_var, values=UNITS_LENGTH, state="readonly",
                     width=21).grid(row=row, column=1, columnspan=2, sticky="w", padx=6)
        row += 1

        ttk.Label(self, text="Material:").grid(row=row, column=0, sticky="e", padx=6, pady=4)
        self.material_var = tk.StringVar(value=v["material"])
        ttk.Combobox(self, textvariable=self.material_var, values=materials,
                     width=21).grid(row=row, column=1, columnspan=2, sticky="w", padx=6)
        row += 1

        ttk.Label(self, text="Mother volume:").grid(row=row, column=0, sticky="e", padx=6, pady=4)
        mother_choices = ["World"] + [n for n in existing_names if n != v["name"]]
        self.mother_var = tk.StringVar(value=v.get("mother", "World"))
        ttk.Combobox(self, textvariable=self.mother_var, values=mother_choices,
                     state="readonly", width=21).grid(
            row=row, column=1, columnspan=2, sticky="w", padx=6)
        row += 1

        ttk.Label(self, text="Position (x, y, z):").grid(row=row, column=0, sticky="e", padx=6, pady=4)
        pos_frame = ttk.Frame(self)
        pos_frame.grid(row=row, column=1, columnspan=2, sticky="w")
        self.pos_x = tk.DoubleVar(value=v["pos"]["x"])
        self.pos_y = tk.DoubleVar(value=v["pos"]["y"])
        self.pos_z = tk.DoubleVar(value=v["pos"]["z"])
        for var in (self.pos_x, self.pos_y, self.pos_z):
            ttk.Entry(pos_frame, textvariable=var, width=6).pack(side="left", padx=2)
        self.pos_unit_var = tk.StringVar(value=v["pos_unit"])
        ttk.Combobox(pos_frame, textvariable=self.pos_unit_var, values=UNITS_LENGTH,
                     state="readonly", width=5).pack(side="left", padx=4)
        row += 1

        # The turn about the body's own origin, before it is moved there
        # (stage 6b): a body is solved where it is drawn.
        turn = v.get("rotation") if isinstance(v.get("rotation"), dict) else {}
        axis = (list(turn.get("axis") or [0.0, 0.0, 1.0]) + [0.0, 0.0, 0.0])[:3]
        ttk.Label(self, text="Turned (degrees, about x y z):").grid(
            row=row, column=0, sticky="e", padx=6, pady=4)
        turn_frame = ttk.Frame(self)
        turn_frame.grid(row=row, column=1, columnspan=2, sticky="w")
        self.turn_angle = tk.DoubleVar(value=float(turn.get("angle") or 0.0))
        ttk.Entry(turn_frame, textvariable=self.turn_angle, width=6).pack(
            side="left", padx=2)
        self.turn_axis = [tk.DoubleVar(value=float(c)) for c in axis]
        for var in self.turn_axis:
            ttk.Entry(turn_frame, textvariable=var, width=5).pack(side="left", padx=2)
        row += 1

        ttk.Label(self, text="Color (R G B A, 0-1):").grid(row=row, column=0, sticky="e", padx=6, pady=4)
        self.color_var = tk.StringVar(value=v.get("color", "0.5 0.5 0.5 0.5"))
        ttk.Entry(self, textvariable=self.color_var, width=24).grid(
            row=row, column=1, columnspan=2, sticky="w", padx=6)
        row += 1

        self.sensitive_var = tk.BooleanVar(value=v.get("sensitive", False))
        ttk.Checkbutton(self, text="Sensitive (record energy deposit here)",
                        variable=self.sensitive_var).grid(
            row=row, column=0, columnspan=3, sticky="w", padx=6, pady=4)
        row += 1

        btns = ttk.Frame(self)
        btns.grid(row=row, column=0, columnspan=3, pady=10)
        ttk.Button(btns, text="Cancel", command=self.destroy).pack(side="left", padx=6)
        ttk.Button(btns, text="Save", command=self._on_save).pack(side="left", padx=6)

        self._refresh_shape_fields()
        # The volume as it came, whole, and every value this dialog showed of
        # it: a save writes what was changed here and keeps the rest - a
        # part's record, a key this dialog has no field for - as it was
        # (stage 6b: saving an imported part unchanged used to leave its
        # params {}, and an unchanged save added a colour, an inner radius and
        # a sensitive flag nobody had set).
        self.original = copy.deepcopy(volume) if volume else None
        self.shown = self._fields()

    # The dimensions each shape has a field for.
    DIMENSIONS = {"box": ("half_x", "half_y", "half_z"),
                  "sphere": ("rmin", "rmax"),
                  "tube": ("rmin", "rmax", "half_z")}

    def _fields(self):
        """Every value on the dialog as it stands; TclError for one that is
        not a number."""
        return {"name": self.name_var.get(), "shape": self.shape_var.get(),
                "dims": {key: var.get() for key, var in self.dim_vars.items()},
                "unit": self.unit_var.get(), "material": self.material_var.get(),
                "mother": self.mother_var.get(),
                "pos": (self.pos_x.get(), self.pos_y.get(), self.pos_z.get()),
                "pos_unit": self.pos_unit_var.get(),
                "color": self.color_var.get(), "sensitive": self.sensitive_var.get(),
                "turn": (self.turn_angle.get(),
                         tuple(var.get() for var in self.turn_axis))}

    def _refresh_shape_fields(self):
        for child in self.dims_frame.winfo_children():
            child.destroy()
        shape = self.shape_var.get()
        if shape == "box":
            fields = [("Half-X:", "half_x"), ("Half-Y:", "half_y"), ("Half-Z:", "half_z")]
        elif shape == "sphere":
            fields = [("Inner radius (0 = solid):", "rmin"), ("Outer radius:", "rmax")]
        elif shape == "tube":
            fields = [("Inner radius (0 = solid):", "rmin"), ("Outer radius:", "rmax"),
                      ("Half-length (Z):", "half_z")]
        else:
            fields = []
        for i, (label, key) in enumerate(fields):
            ttk.Label(self.dims_frame, text=label).grid(row=i, column=0, sticky="e", padx=6, pady=2)
            ttk.Entry(self.dims_frame, textvariable=self.dim_vars[key], width=10).grid(
                row=i, column=1, sticky="w", padx=6, pady=2)

    def _on_save(self):
        name = self.name_var.get().strip()
        if not name:
            messagebox.showerror("Invalid volume", "Please enter a name.", parent=self)
            return
        # the one check every reader of the placed bodies makes, asked before
        # the name is written rather than after (stage 6b, review 8, B2)
        said = g4placement.refuse_a_written_name(name)
        if said:
            messagebox.showerror("Invalid volume", said, parent=self)
            return
        try:
            now = self._fields()
        except tk.TclError:
            messagebox.showerror("Invalid volume", "Dimensions, the position "
                                 "and the turn must be numbers.", parent=self)
            return
        angle, axis = now["turn"]
        if angle and not any(axis):
            messagebox.showerror("Invalid volume", "A turn is about an axis: give "
                                 "it a direction, not 0 0 0.", parent=self)
            return
        turn = {"axis": list(axis), "angle": angle}
        shape = now["shape"]
        if self.original is None:
            # A new volume: every field, as it stands - and a turn only where
            # one was typed.
            self.result = {
                "name": name, "shape": shape,
                "params": {key: now["dims"][key]
                           for key in self.DIMENSIONS.get(shape, ())},
                "unit": now["unit"], "material": now["material"],
                "mother": now["mother"],
                "pos": dict(zip("xyz", now["pos"])), "pos_unit": now["pos_unit"],
                "color": now["color"].strip() or "0.5 0.5 0.5 0.5",
                "sensitive": now["sensitive"],
            }
            if angle:
                self.result["rotation"] = turn
            self.destroy()
            return
        shown, result = self.shown, copy.deepcopy(self.original)
        if now["name"] != shown["name"]:
            result["name"] = name
        for key in ("unit", "material", "mother", "pos_unit", "sensitive"):
            if now[key] != shown[key]:
                result[key] = now[key]
        if now["color"] != shown["color"]:
            result["color"] = now["color"].strip() or "0.5 0.5 0.5 0.5"
        if now["pos"] != shown["pos"]:
            result["pos"] = dict(zip("xyz", now["pos"]))
        if now["turn"] != shown["turn"] and (angle or "rotation" in result):
            # a turn typed here; or a zero typed over a stated turn, which is
            # a stated zero, kept (M1b's rule) - never a turn nobody typed
            result["rotation"] = turn
        if shape != shown["shape"]:
            # Another shape: its dimensions are the fields, and nothing of the
            # old shape's record goes with it.
            result["shape"] = shape
            result["params"] = {key: now["dims"][key]
                                for key in self.DIMENSIONS.get(shape, ())}
        else:
            # The same shape: its own record kept - all of it, for a shape this
            # dialog has no fields for - and a dimension changed here written.
            params = result.setdefault("params", {})
            for key in self.DIMENSIONS.get(shape, ()):
                if now["dims"][key] != shown["dims"][key]:
                    params[key] = now["dims"][key]
        self.result = result
        self.destroy()


class LayerDialog(tk.Toplevel):
    """Add or edit one layer of a layered sphere/cylinder."""

    def __init__(self, parent, materials, layer=None):
        super().__init__(parent)
        self.title("Edit Layer" if layer else "Add Layer")
        self.resizable(False, False)
        theme.style_dialog(self)
        self.result = None
        self.grab_set()

        lay = layer or {"thickness": 1.0, "material": materials[0],
                        "color": "0.5 0.5 0.5 0.4", "sensitive": False}

        ttk.Label(self, text="Thickness:").grid(row=0, column=0, sticky="e", padx=6, pady=6)
        self.thick_var = tk.DoubleVar(value=float(lay["thickness"]))
        ttk.Entry(self, textvariable=self.thick_var, width=12).grid(row=0, column=1, sticky="w", padx=6)

        ttk.Label(self, text="Material:").grid(row=1, column=0, sticky="e", padx=6, pady=6)
        self.mat_var = tk.StringVar(value=lay["material"])
        ttk.Combobox(self, textvariable=self.mat_var, values=materials, width=24).grid(
            row=1, column=1, sticky="w", padx=6)

        ttk.Label(self, text="Color (R G B A):").grid(row=2, column=0, sticky="e", padx=6, pady=6)
        self.color_var = tk.StringVar(value=lay.get("color", "0.5 0.5 0.5 0.4"))
        ttk.Entry(self, textvariable=self.color_var, width=24).grid(row=2, column=1, sticky="w", padx=6)

        self.sens_var = tk.BooleanVar(value=bool(lay.get("sensitive", False)))
        ttk.Checkbutton(self, text="Sensitive (record energy deposit)",
                        variable=self.sens_var).grid(row=3, column=0, columnspan=2,
                                                     sticky="w", padx=8, pady=4)

        ttk.Label(self, text="Thickness is radial: each layer wraps the one before it.",
                  style="Muted.TLabel").grid(row=4, column=0, columnspan=2, sticky="w", padx=8)

        btns = ttk.Frame(self)
        btns.grid(row=5, column=0, columnspan=2, pady=10)
        ttk.Button(btns, text="Cancel", command=self.destroy).pack(side="left", padx=6)
        ttk.Button(btns, text="Save", command=self._on_save).pack(side="left", padx=6)

    def _on_save(self):
        try:
            t = self.thick_var.get()
        except tk.TclError:
            messagebox.showerror("Invalid", "Thickness must be a number.", parent=self)
            return
        if t <= 0:
            messagebox.showerror("Invalid", "Thickness must be > 0.", parent=self)
            return
        self.result = {"thickness": t, "material": self.mat_var.get(),
                       "color": self.color_var.get().strip() or "0.5 0.5 0.5 0.4",
                       "sensitive": self.sens_var.get()}
        self.destroy()


class LayeredShapeDialog(tk.Toplevel):
    """Build a set of concentric shells (layered sphere or cylinder) in one go."""

    def __init__(self, parent, materials):
        super().__init__(parent)
        self.title("Add Layered Shape")
        self.resizable(False, False)
        theme.style_dialog(self)
        self.result = None
        self.materials = materials
        self.layers = []
        self.grab_set()

        ttk.Label(self, text="Name prefix:").grid(row=0, column=0, sticky="e", padx=6, pady=6)
        self.prefix_var = tk.StringVar(value="Core")
        ttk.Entry(self, textvariable=self.prefix_var, width=20).grid(row=0, column=1, sticky="w", padx=6)

        ttk.Label(self, text="Shape:").grid(row=1, column=0, sticky="e", padx=6, pady=6)
        self.shape_var = tk.StringVar(value="sphere")
        shape_box = ttk.Combobox(self, textvariable=self.shape_var,
                                 values=["sphere", "tube"], state="readonly", width=17)
        shape_box.grid(row=1, column=1, sticky="w", padx=6)
        shape_box.bind("<<ComboboxSelected>>", lambda e: self._toggle_halfz())

        self.halfz_label = ttk.Label(self, text="Half-length (Z):")
        self.halfz_var = tk.DoubleVar(value=10.0)
        self.halfz_entry = ttk.Entry(self, textvariable=self.halfz_var, width=12)

        ttk.Label(self, text="Dimension unit:").grid(row=3, column=0, sticky="e", padx=6, pady=6)
        self.unit_var = tk.StringVar(value="cm")
        ttk.Combobox(self, textvariable=self.unit_var, values=UNITS_LENGTH,
                     state="readonly", width=17).grid(row=3, column=1, sticky="w", padx=6)

        ttk.Label(self, text="Center (x, y, z):").grid(row=4, column=0, sticky="e", padx=6, pady=6)
        cf = ttk.Frame(self)
        cf.grid(row=4, column=1, sticky="w", padx=6)
        self.cx = tk.DoubleVar(value=0.0)
        self.cy = tk.DoubleVar(value=0.0)
        self.cz = tk.DoubleVar(value=0.0)
        for var in (self.cx, self.cy, self.cz):
            ttk.Entry(cf, textvariable=var, width=6).pack(side="left", padx=2)
        self.pos_unit_var = tk.StringVar(value="cm")
        ttk.Combobox(cf, textvariable=self.pos_unit_var, values=UNITS_LENGTH,
                     state="readonly", width=5).pack(side="left", padx=4)

        frame = ttk.LabelFrame(self, text="Layers (innermost first)")
        frame.grid(row=5, column=0, columnspan=2, sticky="nsew", padx=8, pady=6)

        cols = ("n", "thickness", "material", "radii", "sensitive")
        self.tree = ttk.Treeview(frame, columns=cols, show="headings", height=7)
        for c, w in zip(cols, (40, 90, 160, 130, 80)):
            self.tree.heading(c, text=c.capitalize())
            self.tree.column(c, width=w, anchor="w")
        self.tree.pack(fill="both", expand=True, padx=6, pady=4)

        lb = ttk.Frame(frame)
        lb.pack(fill="x", padx=6, pady=4)
        ttk.Button(lb, text="Add layer...", command=self._add).pack(side="left", padx=3)
        ttk.Button(lb, text="Edit", command=self._edit).pack(side="left", padx=3)
        ttk.Button(lb, text="Delete", command=self._delete).pack(side="left", padx=3)
        ttk.Button(lb, text="Move up", command=lambda: self._move(-1)).pack(side="left", padx=3)
        ttk.Button(lb, text="Move down", command=lambda: self._move(1)).pack(side="left", padx=3)

        btns = ttk.Frame(self)
        btns.grid(row=6, column=0, columnspan=2, pady=10)
        ttk.Button(btns, text="Cancel", command=self.destroy).pack(side="left", padx=6)
        ttk.Button(btns, text="Create layers", command=self._on_save).pack(side="left", padx=6)

        self._toggle_halfz()
        self._refresh()

    def _toggle_halfz(self):
        if self.shape_var.get() == "tube":
            self.halfz_label.grid(row=2, column=0, sticky="e", padx=6, pady=6)
            self.halfz_entry.grid(row=2, column=1, sticky="w", padx=6)
        else:
            self.halfz_label.grid_remove()
            self.halfz_entry.grid_remove()

    def _refresh(self):
        self.tree.delete(*self.tree.get_children())
        rmin = 0.0
        u = self.unit_var.get()
        for idx, lay in enumerate(self.layers):
            rmax = rmin + float(lay["thickness"])
            self.tree.insert("", "end", iid=str(idx), values=(
                idx + 1, lay["thickness"], lay["material"],
                f"{rmin:g} - {rmax:g} {u}",
                "yes" if lay.get("sensitive") else "no"))
            rmin = rmax

    def _add(self):
        dlg = LayerDialog(self, self.materials)
        self.wait_window(dlg)
        if dlg.result:
            self.layers.append(dlg.result)
            self._refresh()

    def _edit(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("No selection", "Select a layer first.", parent=self)
            return
        idx = int(sel[0])
        dlg = LayerDialog(self, self.materials, layer=self.layers[idx])
        self.wait_window(dlg)
        if dlg.result:
            self.layers[idx] = dlg.result
            self._refresh()

    def _delete(self):
        sel = self.tree.selection()
        if not sel:
            return
        del self.layers[int(sel[0])]
        self._refresh()

    def _move(self, delta):
        sel = self.tree.selection()
        if not sel:
            return
        i = int(sel[0])
        j = i + delta
        if 0 <= j < len(self.layers):
            self.layers[i], self.layers[j] = self.layers[j], self.layers[i]
            self._refresh()
            self.tree.selection_set(str(j))

    def _on_save(self):
        prefix = self.prefix_var.get().strip()
        if not prefix:
            messagebox.showerror("Invalid", "A name prefix is required.", parent=self)
            return
        if not self.layers:
            messagebox.showerror("Invalid", "Add at least one layer.", parent=self)
            return
        center = {"x": self.cx.get(), "y": self.cy.get(), "z": self.cz.get()}
        if self.shape_var.get() == "sphere":
            made = g4gen.make_layered_sphere(
                prefix, self.layers, center=center,
                pos_unit=self.pos_unit_var.get(), unit=self.unit_var.get())
        else:
            try:
                half_z = self.halfz_var.get()
            except tk.TclError:
                messagebox.showerror("Invalid", "Half-length must be a number.", parent=self)
                return
            if half_z <= 0:
                messagebox.showerror("Invalid", "Half-length must be > 0.", parent=self)
                return
            made = g4gen.make_layered_tube(
                prefix, self.layers, half_z, center=center,
                pos_unit=self.pos_unit_var.get(), unit=self.unit_var.get())
        # every name the prefix makes, asked what every reader of the placed
        # bodies asks, before any is written (stage 6b, review 8, B2)
        said = next((said for said in (g4placement.refuse_a_written_name(
            volume["name"]) for volume in made) if said), "")
        if said:
            messagebox.showerror("Invalid", said, parent=self)
            return
        self.result = made
        self.destroy()


# ---------------------------------------------------------------------------
# Main application
# ---------------------------------------------------------------------------
# Required companion module versions. Files are updated together; loading a
# stale one produces confusing AttributeErrors deep in a callback, so check up
# front and say plainly which file is out of date.
GEANT4_PRESET = "Geant4 measured (loaded)"

REQUIRED_VERSIONS = {
    "g4activation": 5,
    "g4spectrum": 6,
    "g4preview": 3,
    "g4system": 6,
    "g4blocks": 5,
    "g4fem": 2,
    "g4physics": 1,
    "g4molecule": 4,
    "g4mesh": 1,
    "g4regions": 3,
    "g4molecule": 4,
    "g4spatialpage": 6,
    "g4catalog": 7,
    "g4motion": 1,
    "g4engine": 7,
    "g4domain": 7,
    "g4compile": 5,
    "g4studytypes": 5,
    "g4qualify": 2,
    "g4props": 2,
    "g4sysui": 4,
    "g4study": 2,
    "g4interview": 13,
    "g4viz": 1,
    "g4viewui": 1,
    "g4vtk": 1,
    "g4report": 1,
}


def check_module_versions():
    """Return a list of human-readable problems, empty if everything matches."""
    problems = []
    try:
        import g4catalog
        import g4domain          # registers what it can build
        problems.extend(g4catalog.drift())
    except Exception:
        pass
    for name, needed in REQUIRED_VERSIONS.items():
        module = sys.modules.get(name)
        if module is None:
            continue
        found = getattr(module, "MODULE_VERSION", 0)
        if found < needed:
            path = getattr(module, "__file__", name + ".py")
            problems.append(
                f"{os.path.basename(path)} is out of date "
                f"(found version {found}, need {needed})")
    return problems


class ElementConcDialog(tk.Toplevel):
    """
    Add or edit one element in the sample.

    Deliberately mirrors the Materials tab's element editor: the same isotope
    table, the same IsotopeDialog, the same natural-versus-custom switch. Here
    the isotope mix overrides natural abundance in the activation calculation,
    so enriched or depleted material gives the right answer instead of silently
    being treated as natural.
    """

    def __init__(self, parent, element=None, entry=None):
        super().__init__(parent)
        self.title("Edit element" if element else "Add element")
        self.resizable(False, False)
        theme.style_dialog(self)
        self.result = None
        self.grab_set()

        ppm = g4activation.entry_ppm(entry) if entry is not None else 100.0
        self.isotopes = [dict(i) for i in (g4activation.entry_isotopes(entry) or [])]

        # --- element picker ---
        ttk.Label(self, text="ELEMENT", style="Field.TLabel").grid(
            row=0, column=0, sticky="w", padx=12, pady=(12, 2))
        pick = ttk.Frame(self, style="Page.TFrame")
        pick.grid(row=0, column=1, sticky="w", padx=12, pady=(12, 2))
        self.el_var = tk.StringVar(value=element or "Na")
        self.el_box = ttk.Combobox(
            pick, textvariable=self.el_var, width=34,
            values=[g4activation.element_label(s) for s in g4activation.ALL_ELEMENTS])
        self.el_box.pack(side="left")
        self.el_box.bind("<<ComboboxSelected>>", self._on_pick)
        self.el_box.bind("<KeyRelease>", self._on_type)
        if element:
            self.el_box.set(g4activation.element_label(element))

        # --- amount ---
        ttk.Label(self, text="AMOUNT", style="Field.TLabel").grid(
            row=1, column=0, sticky="w", padx=12, pady=(10, 2))
        amt = ttk.Frame(self, style="Page.TFrame")
        amt.grid(row=1, column=1, sticky="w", padx=12, pady=(10, 2))
        self.amount_var = tk.DoubleVar(value=ppm)
        ttk.Entry(amt, textvariable=self.amount_var, width=12,
                  style="Data.TEntry").pack(side="left")
        self.unit_var = tk.StringVar(value="ppm")
        ub = ttk.Combobox(amt, textvariable=self.unit_var, values=["ppm", "wt%"],
                          state="readonly", width=6)
        ub.pack(side="left", padx=8)
        ub.bind("<<ComboboxSelected>>", self._on_unit)
        self._last_unit = "ppm"

        # --- what this element will produce ---
        self.routes = ttk.Label(self, text="", style="Muted.TLabel", justify="left")
        self.routes.grid(row=2, column=0, columnspan=2, sticky="w", padx=14,
                         pady=(8, 4))

        # --- isotopes ---
        self.natural_var = tk.BooleanVar(value=not self.isotopes)
        ttk.Checkbutton(self, text="Natural isotopic composition",
                        variable=self.natural_var,
                        command=self._toggle_natural).grid(
            row=3, column=0, columnspan=2, sticky="w", padx=12, pady=(6, 2))

        self.iso_frame = ttk.LabelFrame(self, text="Isotopic composition")
        self.iso_frame.grid(row=4, column=0, columnspan=2, sticky="nsew",
                            padx=12, pady=4)

        cols = ("Z", "A", "mass", "abundance")
        self.iso_tree = ttk.Treeview(self.iso_frame, columns=cols,
                                     show="headings", height=4)
        for c, w in zip(cols, (50, 50, 110, 110)):
            self.iso_tree.heading(c, text=c.upper())
            self.iso_tree.column(c, width=w, anchor="w")
        self.iso_tree.pack(fill="both", expand=True, padx=8, pady=6)

        ib = ttk.Frame(self.iso_frame, style="Page.TFrame")
        ib.pack(fill="x", padx=8, pady=(0, 8))
        ttk.Button(ib, text="Add isotope", style="Small.TButton",
                   command=self._add_iso).pack(side="left")
        ttk.Button(ib, text="Edit", style="Small.TButton",
                   command=self._edit_iso).pack(side="left", padx=6)
        ttk.Button(ib, text="Remove", style="Small.TButton",
                   command=self._del_iso).pack(side="left")
        self.total_label = ttk.Label(ib, text="", style="Muted.TLabel")
        self.total_label.pack(side="right")

        self.effect = ttk.Label(self, text="", style="Muted.TLabel", justify="left")
        self.effect.grid(row=5, column=0, columnspan=2, sticky="w", padx=14,
                         pady=(2, 4))

        btns = ttk.Frame(self, style="Page.TFrame")
        btns.grid(row=6, column=0, columnspan=2, pady=12)
        ttk.Button(btns, text="Cancel", command=self.destroy).pack(side="left", padx=6)
        ttk.Button(btns, text="Save", style="Accent.TButton",
                   command=self._on_save).pack(side="left", padx=6)

        self._refresh_iso()
        self._show_routes()
        self._toggle_natural()

    # -- element picker behaviour --
    def _current_symbol(self):
        raw = self.el_box.get().strip()
        sym = g4activation.element_from_label(raw)
        return sym if sym in g4activation.ELEMENT_DATA else ""

    def _on_pick(self, _e=None):
        self._show_routes()
        self._refresh_iso()

    def _on_type(self, event):
        """Typing a symbol jumps to it, so you needn't scroll 92 entries."""
        if event.keysym in ("Up", "Down", "Return", "Escape"):
            return
        text = self.el_box.get().strip().lower()
        if not text:
            return
        for sym in g4activation.ALL_ELEMENTS:
            if sym.lower() == text or sym.lower().startswith(text):
                self._show_routes(sym)
                return
        self._show_routes("")

    def _on_unit(self, _e=None):
        """Convert the number when the unit changes, rather than silently
        reinterpreting it as a different quantity."""
        new = self.unit_var.get()
        try:
            value = self.amount_var.get()
        except tk.TclError:
            self._last_unit = new
            return
        if new != self._last_unit:
            if new == "wt%":
                self.amount_var.set(round(value / 10000.0, 8))
            else:
                self.amount_var.set(round(value * 10000.0, 6))
        self._last_unit = new

    def _show_routes(self, symbol=None):
        sym = symbol if symbol is not None else self._current_symbol()
        if not sym:
            self.routes.configure(text="Pick an element.")
            return
        rts = g4activation.routes_for(sym)
        z, name, mass = g4activation.ELEMENT_DATA[sym]
        head = f"{name}   Z {z}   {mass} g/mol"
        if not rts:
            self.routes.configure(
                text=head + "\nNo activation route in the bundled table, so this "
                            "element contributes mass but no peaks.")
            return
        lines = [head]
        for r in rts:
            hl = r["half_life_s"]
            if hl >= g4activation.YEAR:
                hs = f'{hl / g4activation.YEAR:.2f} y'
            elif hl >= g4activation.DAY:
                hs = f'{hl / g4activation.DAY:.2f} d'
            elif hl >= g4activation.HOUR:
                hs = f'{hl / g4activation.HOUR:.2f} h'
            else:
                hs = f'{hl / 60:.1f} min'
            top = ", ".join(f"{e:.1f} keV" for e, _ in r["lines"][:3])
            lines.append(f'{sym}-{r["target"]} ({r["abundance"]:g}%) -> '
                         f'{r["product"]}   T1/2 {hs}   {top}')
        self.routes.configure(text="\n".join(lines))

    # -- isotopes --
    def _toggle_natural(self):
        state = "disabled" if self.natural_var.get() else "normal"
        for child in self.iso_frame.winfo_children():
            try:
                child.configure(state=state)
            except tk.TclError:
                for sub in child.winfo_children():
                    try:
                        sub.configure(state=state)
                    except tk.TclError:
                        pass
        self._update_effect()

    def _refresh_iso(self):
        self.iso_tree.delete(*self.iso_tree.get_children())
        for idx, i in enumerate(self.isotopes):
            self.iso_tree.insert("", "end", iid=str(idx),
                                 values=(i["Z"], i["A"], i["mass"],
                                         f'{i["abundance"]}%'))
        total = sum(float(i["abundance"]) for i in self.isotopes)
        ok = abs(total - 100.0) < 0.01
        self.total_label.configure(
            text=f"total {total:.2f}%",
            foreground=theme.NEUTRAL if ok else theme.DANGER)
        self._update_effect()

    def _update_effect(self):
        """Say plainly what the declared mix does to the activation."""
        sym = self._current_symbol()
        if self.natural_var.get() or not self.isotopes or not sym:
            self.effect.configure(text="")
            return
        rts = g4activation.routes_for(sym)
        if not rts:
            self.effect.configure(text="")
            return
        parts = []
        for r in rts:
            nat = r["abundance"]
            cus = g4activation.abundance_for(self.isotopes, r["target"], nat)
            if nat > 0:
                factor = cus / nat
                if cus <= 0:
                    parts.append(f'{sym}-{r["target"]} absent, {r["product"]} '
                                 f'will not be produced')
                else:
                    parts.append(f'{sym}-{r["target"]} {nat:g}% -> {cus:g}%, '
                                 f'{r["product"]} yield x{factor:.2f}')
        self.effect.configure(text="\n".join(parts))

    def _add_iso(self):
        dlg = IsotopeDialog(self)
        self.wait_window(dlg)
        if dlg.result:
            self.isotopes.append(dlg.result)
            self._refresh_iso()

    def _edit_iso(self):
        sel = self.iso_tree.selection()
        if not sel:
            messagebox.showinfo("Nothing selected", "Select an isotope first.",
                                parent=self)
            return
        idx = int(sel[0])
        dlg = IsotopeDialog(self, isotope=self.isotopes[idx])
        self.wait_window(dlg)
        if dlg.result:
            self.isotopes[idx] = dlg.result
            self._refresh_iso()

    def _del_iso(self):
        sel = self.iso_tree.selection()
        if not sel:
            return
        del self.isotopes[int(sel[0])]
        self._refresh_iso()

    # -- save --
    def _on_save(self):
        sym = self._current_symbol()
        if not sym:
            messagebox.showerror("Pick an element",
                                 "Choose an element from the list.", parent=self)
            return
        try:
            amount = self.amount_var.get()
        except tk.TclError:
            messagebox.showerror("Check the number", "Amount must be numeric.",
                                 parent=self)
            return
        if amount <= 0:
            messagebox.showerror("Check the number", "Amount must be above zero.",
                                 parent=self)
            return
        ppm = amount * 10000.0 if self.unit_var.get() == "wt%" else amount
        if ppm > 1e6:
            messagebox.showerror("Too much",
                                 "That is more than 100% of the sample.", parent=self)
            return

        if self.natural_var.get():
            isotopes = None
        else:
            if not self.isotopes:
                messagebox.showerror(
                    "No isotopes",
                    "Add at least one isotope, or tick natural composition.",
                    parent=self)
                return
            total = sum(float(i["abundance"]) for i in self.isotopes)
            if abs(total - 100.0) > 0.01:
                messagebox.showerror(
                    "Abundances must total 100%",
                    f"They currently total {total:.2f}%.", parent=self)
                return
            bad = [i for i in self.isotopes
                   if int(i["Z"]) != g4activation.ELEMENT_DATA[sym][0]]
            if bad:
                messagebox.showerror(
                    "Wrong element",
                    f"{sym} has Z = {g4activation.ELEMENT_DATA[sym][0]}, but an "
                    f"isotope in the list has Z = {bad[0]['Z']}.", parent=self)
                return
            isotopes = self.isotopes

        self.result = (sym, g4activation.make_entry(ppm, isotopes))
        self.destroy()


class RailItem(tk.Frame):
    """
    One entry in the left navigation rail.

    The step number is real information here, not decoration: configuring a
    simulation genuinely runs in this order, and later steps depend on earlier
    ones (you can't pick a material for a volume before defining it).
    """

    def __init__(self, parent, index, label, hint, fonts, command):
        super().__init__(parent, bg=theme.RAIL, cursor="hand2")
        self.command = command
        self.active = False
        self.fonts = fonts

        self.marker = tk.Frame(self, width=3, bg=theme.RAIL)
        self.marker.pack(side="left", fill="y")

        inner = tk.Frame(self, bg=theme.RAIL)
        inner.pack(side="left", fill="both", expand=True, padx=(11, 12), pady=9)

        top = tk.Frame(inner, bg=theme.RAIL)
        top.pack(fill="x")
        self.num = tk.Label(top, text=f"{index:02d}", bg=theme.RAIL,
                            fg=theme.TEXT_FAINT, font=fonts.step_no)
        self.num.pack(side="left")
        self.name = tk.Label(top, text=label, bg=theme.RAIL, fg=theme.TEXT_MUTED,
                             font=fonts.rail)
        self.name.pack(side="left", padx=(9, 0))

        self.hint = tk.Label(inner, text=hint, bg=theme.RAIL, fg=theme.TEXT_FAINT,
                             font=fonts.small, anchor="w", justify="left")
        self.hint.pack(fill="x", padx=(28, 0))

        for widget in (self, inner, top, self.num, self.name, self.hint):
            widget.bind("<Button-1>", lambda e: self.command())
            widget.bind("<Enter>", self._on_enter)
            widget.bind("<Leave>", self._on_leave)

    def _paint(self, bg, num_fg, name_fg, hint_fg, marker):
        self.configure(bg=bg)
        for w in self.winfo_children():
            if w is self.marker:
                continue
            w.configure(bg=bg)
            for sub in w.winfo_children():
                sub.configure(bg=bg)
                for leaf in sub.winfo_children():
                    leaf.configure(bg=bg)
        self.marker.configure(bg=marker)
        self.num.configure(fg=num_fg)
        self.name.configure(fg=name_fg)
        self.hint.configure(fg=hint_fg)

    def _on_enter(self, _e):
        if not self.active:
            self._paint(theme.PANEL_HI, theme.TEXT_MUTED, theme.TEXT,
                        theme.TEXT_FAINT, theme.PANEL_HI)

    def _on_leave(self, _e):
        if not self.active:
            self.set_active(False)

    def set_active(self, active):
        self.active = active
        if active:
            self._paint(theme.PANEL, theme.BEAM, theme.TEXT,
                        theme.TEXT_MUTED, theme.BEAM)
        else:
            self._paint(theme.RAIL, theme.TEXT_FAINT, theme.TEXT_MUTED,
                        theme.TEXT_FAINT, theme.RAIL)


class App(tk.Tk):
    # The System workspace is the app, and it opens first. The Geant4 project
    # builder and the NAA workspace are the tooling it grew out of - kept because
    # they still do their job, and reached from Tools, because a person opening
    # a multiphysics simulator should not land in a neutron-activation spectrum.
    # The two tools share almost nothing with each other either: different
    # inputs, different outputs, one rail each.
    SECTIONS = [
        # No page list: this workspace is a sequence rather than a set of
        # pages, so it owns the whole area and navigates itself. An empty list
        # is what tells show_section to put the rail away.
        ("system", "System model", []),
        ("builder", "Geant4 project", [
            ("Project", "Name and world volume"),
            ("Materials", "Isotopes and enrichment"),
            ("Geometry", "Shapes, layers, placement"),
            ("Source", "Particle, energy, direction"),
            ("Physics", "Interaction models"),
            ("Run control", "Stop conditions, tallies"),
            ("Generate", "Write, build, run"),
        ]),
        ("naa", "NAA simulation", [
            ("Sample", "Composition, flux, schedule"),
            ("Spectrum", "Detector response and output"),
        ]),
    ]
    # The sections reached from the Tools menu rather than from the header.
    TOOLS = ("builder", "naa")

    def __init__(self):
        super().__init__()
        self.title("Multiphysics System Simulator")
        self.geometry("1200x900")
        self.minsize(1020, 820)
        self._set_app_icon()

        self.fonts = theme.apply(self)

        self.config_data = g4gen.default_config()
        self.runner = g4build.BuildRunner()
        self.last_project_dir = None
        self._poll_job = None
        self._g4check_job = None

        # Set before any page is built: pages register their log panels here,
        # and the spectrum page reads the detector state while constructing.
        self.logs = []
        self.g4_detector = None
        self.g4_matrix_path = None
        self.nuclide_library = None
        self.library_path = None
        self.section = "system"

        self._build_chrome()
        self._build_pages()
        self.show_section("system")

        # Data files are expensive to make and there is only one current version
        # of each, so pick them up automatically instead of asking every session.
        self._autoload_data()

        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ---------- window icon ----------
    def _set_app_icon(self):
        here = os.path.dirname(os.path.abspath(__file__))
        ico = os.path.join(here, "app_icon.ico")
        png = os.path.join(here, "app_icon.png")
        try:
            if os.name == "nt" and os.path.exists(ico):
                self.iconbitmap(ico)
                return
            if os.path.exists(png):
                self._icon_image = tk.PhotoImage(file=png)
                self.iconphoto(True, self._icon_image)
        except tk.TclError:
            pass

    # ---------- chrome: header, rail, status bar ----------
    def _build_chrome(self):
        header = tk.Frame(self, bg=theme.RAIL, height=58)
        header.pack(fill="x")
        header.pack_propagate(False)

        mark = tk.Canvas(header, width=26, height=26, bg=theme.RAIL,
                         highlightthickness=0)
        mark.pack(side="left", padx=(18, 10))
        # Miniature of the app icon's motif: a beam striking a vertex.
        mark.create_line(1, 13, 13, 13, fill=theme.BEAM, width=2)
        for dx, dy, col in ((12, -9, theme.POSITIVE), (13, -2, theme.NEUTRAL),
                            (12, 6, theme.POSITIVE), (10, 11, theme.BEAM)):
            mark.create_line(13, 13, 13 + dx, 13 + dy, fill=col, width=1)
        mark.create_oval(10, 10, 16, 16, fill=theme.TEXT, outline="")

        self.header_label = tk.Label(header, text="Multiphysics System Simulator",
                                     bg=theme.RAIL, fg=theme.TEXT,
                                     font=(self.fonts.ui, 13, "bold"))
        self.header_label.pack(side="left", pady=16)
        # The app itself, then its tools: one button for the System workspace,
        # and one menu holding the Geant4 and NAA workspaces.
        switch = tk.Frame(header, bg=theme.RAIL)
        switch.pack(side="left", padx=26)
        self.section_buttons = {}
        for key, label, _pages in self.SECTIONS:
            if key in self.TOOLS:
                continue
            btn = tk.Label(switch, text=label, bg=theme.RAIL, fg=theme.TEXT_MUTED,
                           font=self.fonts.rail, cursor="hand2", padx=14, pady=6)
            btn.pack(side="left", padx=(0, 4))
            btn.bind("<Button-1>", lambda e, k=key: self.show_section(k))
            btn.bind("<Enter>", lambda e, b=btn, k=key: (
                b.configure(fg=theme.TEXT) if self.section != k else None))
            btn.bind("<Leave>", lambda e, b=btn, k=key: self._paint_section_buttons())
            self.section_buttons[key] = btn
        self.tools_menu = tk.Menu(self, tearoff=0)
        for key, label, _pages in self.SECTIONS:
            if key in self.TOOLS:
                self.tools_menu.add_command(
                    label=label, command=lambda k=key: self.show_section(k))
        self.tools_button = tk.Label(switch, text="Tools  \u25be", bg=theme.RAIL,
                                     fg=theme.TEXT_MUTED, font=self.fonts.rail,
                                     cursor="hand2", padx=14, pady=6)
        self.tools_button.pack(side="left", padx=(0, 4))
        self.tools_button.bind("<Button-1>", self._post_tools)
        self.tools_button.bind("<Enter>", lambda e: self.tools_button.configure(
            fg=theme.TEXT))
        self.tools_button.bind("<Leave>", lambda e: self._paint_section_buttons())

        theme.hairline(self).pack(fill="x")

        body = tk.Frame(self, bg=theme.BG)
        body.pack(fill="both", expand=True)

        rail = tk.Frame(body, bg=theme.RAIL, width=214)
        rail.pack(side="left", fill="y")
        rail.pack_propagate(False)

        self.rail = rail
        self.rail_items = []

        self.rail_seam = theme.hairline(body, "vertical")
        self.rail_seam.pack(side="left", fill="y")

        self.page_host = tk.Frame(body, bg=theme.PANEL)
        self.page_host.pack(side="left", fill="both", expand=True)

        theme.hairline(self).pack(fill="x")
        status = tk.Frame(self, bg=theme.RAIL, height=26)
        status.pack(fill="x")
        status.pack_propagate(False)
        self.status_left = tk.Label(status, text="", bg=theme.RAIL,
                                    fg=theme.TEXT_MUTED, font=self.fonts.data_sm)
        self.status_left.pack(side="left", padx=14)
        self.status_right = tk.Label(status, text="", bg=theme.RAIL,
                                     fg=theme.TEXT_FAINT, font=self.fonts.data_sm)
        self.status_right.pack(side="right", padx=14)

    def _page_frame(self, title, subtitle):
        """Create a page shell with a title block; returns the content frame."""
        page = ttk.Frame(self.page_host, style="Page.TFrame")
        page.place(relwidth=1, relheight=1)

        head = ttk.Frame(page, style="Page.TFrame")
        head.pack(fill="x", padx=28, pady=(22, 0))
        ttk.Label(head, text=title, style="Display.TLabel").pack(anchor="w")
        ttk.Label(head, text=subtitle, style="Muted.TLabel").pack(anchor="w", pady=(3, 0))

        theme.hairline(page).pack(fill="x", padx=28, pady=(14, 0))

        content = ttk.Frame(page, style="Page.TFrame")
        content.pack(fill="both", expand=True, padx=28, pady=18)
        return page, content

    def _post_tools(self, event=None):
        """Open the Tools menu under its own button."""
        button = self.tools_button
        self.tools_menu.tk_popup(button.winfo_rootx(),
                                 button.winfo_rooty() + button.winfo_height())

    def _paint_section_buttons(self):
        for key, btn in self.section_buttons.items():
            active = (key == self.section)
            btn.configure(fg=theme.TEXT if active else theme.TEXT_MUTED,
                          bg=theme.PANEL if active else theme.RAIL)
        # The Tools button names the tool that is open, so the header still
        # says where you are when it is not the System workspace.
        tool = next((label for key, label, _pages in self.SECTIONS
                     if key in self.TOOLS and key == self.section), None)
        if getattr(self, "tools_button", None) is not None:
            self.tools_button.configure(
                text=f"Tools: {tool}  \u25be" if tool else "Tools  \u25be",
                fg=theme.TEXT if tool else theme.TEXT_MUTED,
                bg=theme.PANEL if tool else theme.RAIL)

    def show_section(self, key):
        """Switch workspace: rebuild the rail and show that section's first page."""
        if key not in self.section_pages:
            return
        self.section = key
        self._paint_section_buttons()

        for item in self.rail_items:
            item.destroy()
        self.rail_items = []
        labels = dict((k, pages) for k, _l, pages in
                      ((s[0], s[1], s[2]) for s in self.SECTIONS))[key]
        if labels:
            self.rail.pack(side="left", fill="y", before=self.page_host)
            self.rail_seam.pack(side="left", fill="y", before=self.page_host)
            for i, (label, hint) in enumerate(labels):
                item = RailItem(self.rail, i + 1, label, hint, self.fonts,
                                command=lambda idx=i: self.show_page(idx))
                item.pack(fill="x")
                self.rail_items.append(item)
        else:
            self.rail.pack_forget()
            self.rail_seam.pack_forget()
        self.show_page(0)

    def show_page(self, index):
        pages = self.section_pages[self.section]
        if not (0 <= index < len(pages)):
            return
        for i, item in enumerate(self.rail_items):
            item.set_active(i == index)
        pages[index].tkraise()
        # Pages that read state owned elsewhere - the geometry, the study -
        # refresh as they come up rather than trying to observe every change.
        on_show = getattr(pages[index], "on_show", None)
        if callable(on_show):
            on_show()
        if pages[index] is getattr(self, "geometry_page", None):
            self._refresh_preview()
        self._refresh_status()

    # ---------- helpers ----------
    def _materials(self):
        return g4gen.all_material_names(self.config_data)

    def _volume_names(self):
        return [v["name"] for v in g4placement.described(self.config_data)]

    def _refresh_status(self):
        n_vol = len(g4placement.described(self.config_data))
        n_mat = len(self.config_data.get("custom_materials", []))
        sens = sum(1 for v in g4placement.described(self.config_data) if v.get("sensitive"))
        self.status_left.configure(
            text=f"{n_vol} volume{'s' if n_vol != 1 else ''}   "
                 f"{sens} sensitive   {n_mat} custom material{'s' if n_mat != 1 else ''}")
        if hasattr(self, "g4dir_var"):
            g4 = self.g4dir_var.get().strip()
            self.status_right.configure(
                text="Geant4 ready" if g4 else "Geant4 not set")

    def _field(self, parent, label, row, widget_factory, hint=None):
        """Label above control, on a grid. Returns the created widget."""
        ttk.Label(parent, text=label.upper(), style="Field.TLabel").grid(
            row=row, column=0, sticky="w", pady=(10, 2))
        w = widget_factory(parent)
        w.grid(row=row, column=1, sticky="w", padx=(16, 0), pady=(10, 2))
        if hint:
            ttk.Label(parent, text=hint, style="Muted.TLabel").grid(
                row=row, column=2, sticky="w", padx=(14, 0))
        return w

    # ---------- pages ----------
    def _build_pages(self):
        self.pages = []
        builders = [self._page_project, self._page_materials, self._page_geometry,
                    self._page_source, self._page_physics, self._page_runctl,
                    self._page_generate]
        naa = [self._page_activation, self._page_spectrum]

        self.section_pages = {"builder": [], "naa": [], "system": []}
        for fn in builders:
            page = fn()
            self.pages.append(page)
            self.section_pages["builder"].append(page)
        for fn in naa:
            page = fn()
            self.pages.append(page)
            self.section_pages["naa"].append(page)

        # The system workspace builds its own pages; it needs the log panels
        # from the pages above to exist first, since it writes into them, and
        # it reads self.config_data for the geometry it fills with matter.
        self.system_workspace = g4spatialpage.SpatialWorkspace(self)

        # The flow reads the same SystemSpec the spatial panels edit, so it is
        # built after them and handed the workspace rather than the config.
        self.interview = g4interview.SystemFlow(self, self.system_workspace)
        flow = self.interview.page()
        self.pages.append(flow)
        self.section_pages["system"].append(flow)

        # Geometry preview lives on the third builder page.
        self.geometry_page = self.section_pages["builder"][2]

    # -- 01 Project --------------------------------------------------------
    def _page_project(self):
        page, c = self._page_frame(
            "Project", "What the simulation is called, and the box everything sits in.")

        ttk.Label(c, text="PROJECT NAME", style="Field.TLabel").grid(
            row=0, column=0, sticky="w", pady=(4, 2))
        self.project_name_var = tk.StringVar(value=self.config_data["project_name"])
        ttk.Entry(c, textvariable=self.project_name_var, width=30,
                  style="Data.TEntry").grid(row=0, column=1, sticky="w",
                                            padx=(16, 0), pady=(4, 2))
        ttk.Label(c, text="Becomes the folder and executable name",
                  style="Muted.TLabel").grid(row=0, column=2, sticky="w", padx=(14, 0))

        w = self.config_data["world"]
        ttk.Label(c, text="WORLD HALF-SIZE", style="Field.TLabel").grid(
            row=1, column=0, sticky="w", pady=(14, 2))
        wf = ttk.Frame(c, style="Page.TFrame")
        wf.grid(row=1, column=1, sticky="w", padx=(16, 0), pady=(14, 2))
        self.world_x = tk.DoubleVar(value=w["half_x"])
        self.world_y = tk.DoubleVar(value=w["half_y"])
        self.world_z = tk.DoubleVar(value=w["half_z"])
        for lbl, var in (("X", self.world_x), ("Y", self.world_y), ("Z", self.world_z)):
            ttk.Label(wf, text=lbl, style="Muted.TLabel").pack(side="left", padx=(0, 3))
            e = ttk.Entry(wf, textvariable=var, width=7, style="Data.TEntry")
            e.pack(side="left", padx=(0, 10))
            var.trace_add("write", lambda *_: self._refresh_preview())
        self.world_unit_var = tk.StringVar(value=w["unit"])
        ttk.Combobox(wf, textvariable=self.world_unit_var, values=UNITS_LENGTH,
                     state="readonly", width=4).pack(side="left")
        ttk.Label(c, text="Half-lengths, so 1 m gives a 2 m cube",
                  style="Muted.TLabel").grid(row=1, column=2, sticky="w", padx=(14, 0))

        ttk.Label(c, text="WORLD MATERIAL", style="Field.TLabel").grid(
            row=2, column=0, sticky="w", pady=(14, 2))
        self.world_material_var = tk.StringVar(value=w["material"])
        self.world_mat_box = ttk.Combobox(c, textvariable=self.world_material_var,
                                          values=self._materials(), width=28)
        self.world_mat_box.grid(row=2, column=1, sticky="w", padx=(16, 0), pady=(14, 2))
        ttk.Label(c, text="Usually air, or vacuum for beamlines",
                  style="Muted.TLabel").grid(row=2, column=2, sticky="w", padx=(14, 0))

        card = ttk.Frame(c, style="Card.TFrame")
        card.grid(row=3, column=0, columnspan=3, sticky="we", pady=(30, 0))
        ttk.Label(card, text="What this app produces", style="Card.TLabel",
                  font=self.fonts.heading).pack(anchor="w", padx=16, pady=(14, 4))
        ttk.Label(card,
                  text="A complete Geant4 C++ project: geometry, materials, particle\n"
                       "source, run and stacking actions, CMake build files and macros.\n"
                       "Geant4 itself is only needed to compile and run the result.",
                  style="CardMuted.TLabel", justify="left").pack(
            anchor="w", padx=16, pady=(0, 14))
        c.columnconfigure(2, weight=1)
        return page

    # -- 02 Materials ------------------------------------------------------
    def _page_materials(self):
        page, c = self._page_frame(
            "Materials",
            "Built-in NIST materials are always available. Define one here when you "
            "need specific isotope abundances.")

        cols = ("name", "density", "composition")
        self.mat_tree = ttk.Treeview(c, columns=cols, show="headings", height=11)
        for col, w, anchor in (("name", 180, "w"), ("density", 110, "w"),
                               ("composition", 460, "w")):
            self.mat_tree.heading(col, text=col.upper())
            self.mat_tree.column(col, width=w, anchor=anchor)
        self.mat_tree.pack(fill="both", expand=True)

        btns = ttk.Frame(c, style="Page.TFrame")
        btns.pack(fill="x", pady=(12, 0))
        ttk.Button(btns, text="Add material", style="Accent.TButton",
                   command=self._add_mat).pack(side="left")
        ttk.Button(btns, text="Edit", command=self._edit_mat).pack(side="left", padx=8)
        ttk.Button(btns, text="Delete", command=self._del_mat).pack(side="left")

        ttk.Label(c, text="Example: boron carbide enriched to 96% B-10 is element B "
                          "(96/4 isotope split, 4 atoms) plus natural C (1 atom) at "
                          "2.52 g/cm3.",
                  style="Muted.TLabel").pack(anchor="w", pady=(14, 0))

        self._refresh_mat_tree()
        return page

    def _describe_mat(self, m):
        parts = []
        for e in m.get("elements", []):
            if e.get("isotopes"):
                iso = " / ".join(f'{e["symbol"]}-{i["A"]} {i["abundance"]}%'
                                 for i in e["isotopes"])
                parts.append(f'{e["symbol"]}x{e.get("natoms", 1)}  [{iso}]')
            else:
                parts.append(f'{e["symbol"]}x{e.get("natoms", 1)} natural')
        return "   ".join(parts)

    def _refresh_mat_tree(self):
        self.mat_tree.delete(*self.mat_tree.get_children())
        for idx, m in enumerate(self.config_data.get("custom_materials", [])):
            self.mat_tree.insert("", "end", iid=str(idx),
                                 values=(m["name"], f'{m["density"]} g/cm3',
                                         self._describe_mat(m)))
        if hasattr(self, "world_mat_box"):
            self.world_mat_box.configure(values=self._materials())
        self._refresh_status()

    def _add_mat(self):
        dlg = MaterialDialog(self)
        self.wait_window(dlg)
        if dlg.result:
            if dlg.result["name"] in self._materials():
                messagebox.showerror("Name already used",
                                     "A material with that name already exists.")
                return
            self.config_data.setdefault("custom_materials", []).append(dlg.result)
            self._refresh_mat_tree()

    def _edit_mat(self):
        sel = self.mat_tree.selection()
        if not sel:
            messagebox.showinfo("Nothing selected", "Select a material to edit.")
            return
        idx = int(sel[0])
        old_name = self.config_data["custom_materials"][idx]["name"]
        dlg = MaterialDialog(self, material=self.config_data["custom_materials"][idx])
        self.wait_window(dlg)
        if dlg.result:
            self.config_data["custom_materials"][idx] = dlg.result
            new_name = dlg.result["name"]
            if new_name != old_name:
                for v in g4placement.described(self.config_data):
                    if v["material"] == old_name:
                        v["material"] = new_name
                if self.world_material_var.get() == old_name:
                    self.world_material_var.set(new_name)
            self._refresh_mat_tree()
            self._refresh_volume_tree()

    def _del_mat(self):
        sel = self.mat_tree.selection()
        if not sel:
            messagebox.showinfo("Nothing selected", "Select a material to delete.")
            return
        idx = int(sel[0])
        name = self.config_data["custom_materials"][idx]["name"]
        used_by = [v["name"] for v in g4placement.described(self.config_data)
                   if v["material"] == name]
        if self.world_material_var.get() == name:
            used_by.append("World")
        if used_by:
            messagebox.showerror(
                "Material in use",
                f"{name} is used by: {', '.join(used_by)}.\n"
                "Point those at another material first.")
            return
        del self.config_data["custom_materials"][idx]
        self._refresh_mat_tree()

    # -- 03 Activation -----------------------------------------------------
    def _page_activation(self):
        page, c = self._page_frame(
            "Activation",
            "What the sample becomes in the neutron flux, and what it emits while "
            "you count it. Computed analytically, no Geant4 needed.")

        self.composition = {
            el: g4activation.make_entry(ppm) for el, ppm in
            g4activation.SAMPLE_PRESETS["Geological (basalt-like)"].items()}

        split = ttk.Frame(c, style="Page.TFrame")
        split.pack(fill="x")

        # --- left: sample and schedule ---
        left = ttk.Frame(split, style="Page.TFrame")
        left.pack(side="left", fill="both", expand=True)

        top = ttk.Frame(left, style="Page.TFrame")
        top.pack(fill="x")
        ttk.Label(top, text="SAMPLE", style="Field.TLabel").pack(side="left")
        self.preset_var = tk.StringVar(value="Geological (basalt-like)")
        preset = ttk.Combobox(top, textvariable=self.preset_var,
                              values=list(g4activation.SAMPLE_PRESETS.keys()),
                              state="readonly", width=24)
        preset.pack(side="right")
        preset.bind("<<ComboboxSelected>>", lambda e: self._load_preset())

        self.comp_tree = ttk.Treeview(
            left, columns=("element", "amount", "isotopes", "routes"),
            show="headings", height=5)
        for col, w in (("element", 78), ("amount", 92), ("isotopes", 96),
                       ("routes", 120)):
            self.comp_tree.heading(col, text=col.upper())
            self.comp_tree.column(col, width=w, anchor="w")
        self.comp_tree.pack(fill="both", expand=True, pady=(6, 0))
        self.comp_tree.tag_configure("enriched", foreground=theme.VIOLET)

        cbtn = ttk.Frame(left, style="Page.TFrame")
        cbtn.pack(fill="x", pady=(10, 0))
        ttk.Button(cbtn, text="Add element", style="Accent.TButton",
                   command=self._add_element).pack(side="left")
        ttk.Button(cbtn, text="Edit", style="Small.TButton",
                   command=self._edit_element).pack(side="left", padx=8)
        ttk.Button(cbtn, text="Remove", style="Small.TButton",
                   command=self._del_element).pack(side="left")

        # --- right: results ---
        right = ttk.Frame(split, style="Page.TFrame")
        right.pack(side="left", fill="both", expand=True, padx=(20, 0))

        rhead = ttk.Frame(right, style="Page.TFrame")
        rhead.pack(fill="x")
        ttk.Label(rhead, text="EMISSION LINES", style="Field.TLabel").pack(side="left")
        self.act_summary = ttk.Label(rhead, text="", style="Muted.TLabel")
        self.act_summary.pack(side="right")

        self.line_tree = ttk.Treeview(
            right, columns=("energy", "gammas", "product"), show="headings", height=8)
        for col, w in (("energy", 110), ("gammas", 120), ("product", 100)):
            self.line_tree.heading(col, text=col.upper())
            self.line_tree.column(col, width=w, anchor="w")
        self.line_tree.pack(fill="both", expand=True, pady=(6, 0))
        self.line_tree.tag_configure("clash", foreground=theme.POSITIVE)

        abtn = ttk.Frame(right, style="Page.TFrame")
        abtn.pack(fill="x", pady=(10, 0))
        ttk.Button(abtn, text="Compute", style="Go.TButton",
                   command=self._compute_activation).pack(side="left")
        ttk.Button(abtn, text="Export CSV", style="Small.TButton",
                   command=self._export_activation).pack(side="left", padx=8)

        # --- irradiation conditions, as one wide band so the page stays short ---
        sched = ttk.Frame(c, style="Page.TFrame")
        sched.pack(fill="x", pady=(12, 0))

        ttk.Label(sched, text="MASS", style="Field.TLabel").grid(
            row=0, column=0, sticky="w")
        self.mass_var = tk.DoubleVar(value=100.0)
        ttk.Entry(sched, textvariable=self.mass_var, width=8,
                  style="Data.TEntry").grid(row=0, column=1, sticky="w", padx=(8, 2))
        ttk.Label(sched, text="mg", style="Muted.TLabel").grid(row=0, column=2, sticky="w")

        ttk.Label(sched, text="FLUX", style="Field.TLabel").grid(
            row=0, column=3, sticky="w", padx=(20, 0))
        self.flux_var = tk.DoubleVar(value=1.0e13)
        ttk.Entry(sched, textvariable=self.flux_var, width=12,
                  style="Data.TEntry").grid(row=0, column=4, sticky="w", padx=(8, 2))
        ttk.Label(sched, text="n/cm2/s", style="Muted.TLabel").grid(
            row=0, column=5, sticky="w")

        ttk.Label(sched, text="SCHEDULE", style="Field.TLabel").grid(
            row=0, column=6, sticky="w", padx=(20, 0))
        self.sched_var = tk.StringVar(value="Long (8 h, 7 d decay)")
        sb = ttk.Combobox(sched, textvariable=self.sched_var,
                          values=list(g4activation.IRRADIATION_PRESETS.keys()),
                          state="readonly", width=22)
        sb.grid(row=0, column=7, sticky="w", padx=(8, 0))
        sb.bind("<<ComboboxSelected>>", lambda e: self._load_schedule())

        times = ttk.Frame(c, style="Page.TFrame")
        times.pack(fill="x", pady=(8, 0))
        self.time_vars = {}
        for i, (key, label) in enumerate((("irr", "IRRADIATE"),
                                          ("dec", "DECAY"),
                                          ("cnt", "COUNT"))):
            base = i * 4
            ttk.Label(times, text=label, style="Field.TLabel").grid(
                row=0, column=base, sticky="w", padx=(0 if i == 0 else 22, 0))
            val = tk.DoubleVar(value=0.0)
            unit = tk.StringVar(value="h")
            ttk.Entry(times, textvariable=val, width=7,
                      style="Data.TEntry").grid(row=0, column=base + 1,
                                                sticky="w", padx=(8, 4))
            ttk.Combobox(times, textvariable=unit, values=["s", "min", "h", "d", "y"],
                         state="readonly", width=5).grid(row=0, column=base + 2,
                                                         sticky="w")
            self.time_vars[key] = (val, unit)
        self._load_schedule()

        self.activation_rows = []
        self.activation_inventory = []
        self._refresh_composition()
        return page

    # -- NAA: spectrum --------------------------------------------------------
    def _page_spectrum(self):
        page, c = self._page_frame(
            "Spectrum",
            "What the detector records from the activated sample.")

        # --- spectrum ---
        shead = ttk.Frame(c, style="Page.TFrame")
        shead.pack(fill="x")
        ttk.Label(shead, text="SYNTHETIC SPECTRUM", style="Field.TLabel").pack(side="left")
        self.spec_summary = ttk.Label(shead, text="", style="Muted.TLabel")
        self.spec_summary.pack(side="right")

        ctl = ttk.Frame(c, style="Page.TFrame")
        ctl.pack(fill="x", pady=(6, 0))

        ttk.Label(ctl, text="Detector", style="Muted.TLabel").grid(
            row=0, column=0, sticky="w", padx=(0, 6))
        self.det_preset_var = tk.StringVar(value="HPGe coaxial 25%")
        self.det_preset_box = ttk.Combobox(
            ctl, textvariable=self.det_preset_var,
            values=list(g4spectrum.DETECTOR_PRESETS.keys()),
            state="readonly", width=22)
        self.det_preset_box.grid(row=0, column=1, sticky="w")

        ttk.Label(ctl, text="Channels", style="Muted.TLabel").grid(
            row=0, column=2, sticky="w", padx=(16, 6))
        self.channels_var = tk.StringVar(value="4096")
        ttk.Combobox(ctl, textvariable=self.channels_var,
                     values=["1024", "2048", "4096", "8192", "16384"],
                     state="readonly", width=8).grid(row=0, column=3, sticky="w")

        ttk.Label(ctl, text="keV/ch", style="Muted.TLabel").grid(
            row=0, column=4, sticky="w", padx=(16, 6))
        self.gain_var = tk.DoubleVar(value=0.75)
        ttk.Entry(ctl, textvariable=self.gain_var, width=7,
                  style="Data.TEntry").grid(row=0, column=5, sticky="w")

        ttk.Label(ctl, text="Background cps", style="Muted.TLabel").grid(
            row=1, column=0, sticky="w", padx=(0, 6), pady=(8, 0))
        self.bg_var = tk.DoubleVar(value=0.5)
        ttk.Entry(ctl, textvariable=self.bg_var, width=8,
                  style="Data.TEntry").grid(row=1, column=1, sticky="w", pady=(8, 0))

        ttk.Label(ctl, text="Pile-up tau us", style="Muted.TLabel").grid(
            row=1, column=2, sticky="w", padx=(16, 6), pady=(8, 0))
        self.tau_var = tk.DoubleVar(value=0.0)
        ttk.Entry(ctl, textvariable=self.tau_var, width=8,
                  style="Data.TEntry").grid(row=1, column=3, sticky="w", pady=(8, 0))

        ttk.Label(ctl, text="Gain drift %", style="Muted.TLabel").grid(
            row=1, column=4, sticky="w", padx=(16, 6), pady=(8, 0))
        self.drift_var = tk.DoubleVar(value=0.0)
        ttk.Entry(ctl, textvariable=self.drift_var, width=7,
                  style="Data.TEntry").grid(row=1, column=5, sticky="w", pady=(8, 0))

        ttk.Label(ctl, text="Preamp noise keV", style="Muted.TLabel").grid(
            row=2, column=0, sticky="w", padx=(0, 6), pady=(8, 0))
        self.noise_var = tk.DoubleVar(value=0.75)
        ttk.Entry(ctl, textvariable=self.noise_var, width=6,
                  style="Data.TEntry").grid(row=2, column=1, sticky="w", pady=(8, 0))

        g4btn = ttk.Frame(ctl, style="Page.TFrame")
        g4btn.grid(row=2, column=2, columnspan=5, sticky="w", padx=(16, 0), pady=(8, 0))
        ttk.Button(g4btn, text="Load Geant4 response", style="Small.TButton",
                   command=self._load_response).pack(side="left")
        ttk.Button(g4btn, text="Curves", style="Small.TButton",
                   command=self._show_response_curves).pack(side="left", padx=6)
        ttk.Button(g4btn, text="Use parametric", style="Small.TButton",
                   command=self._clear_response).pack(side="left")
        ttk.Button(g4btn, text="Load decay library", style="Small.TButton",
                   command=self._load_library).pack(side="left", padx=(14, 0))

        self.poisson_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(ctl, text="Counting noise",
                        variable=self.poisson_var).grid(row=1, column=6, sticky="w",
                                                        padx=(16, 0), pady=(8, 0))
        self.coincidence_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(ctl, text="Coincidence summing",
                        variable=self.coincidence_var).grid(
            row=1, column=7, sticky="w", padx=(16, 0), pady=(8, 0))

        sbtn = ttk.Frame(ctl, style="Page.TFrame")
        sbtn.grid(row=0, column=6, rowspan=1, sticky="e", padx=(16, 0))
        ttk.Button(sbtn, text="Build spectrum", style="Go.TButton",
                   command=self._build_spectrum).pack(side="left")
        ttk.Button(sbtn, text="Reset zoom", style="Small.TButton",
                   command=lambda: self.spec_plot.reset_view()).pack(side="left", padx=6)
        ttk.Button(sbtn, text="Export", style="Small.TButton",
                   command=self._export_spectrum).pack(side="left")
        ctl.columnconfigure(6, weight=1)

        self.response_status = ttk.Label(
            c, text="No Geant4 response loaded - using the parametric model",
            style="Muted.TLabel")
        self.response_status.pack(anchor="w", pady=(6, 0))

        self.spec_plot = g4preview.SpectrumPlot(c, self.fonts, height=190)
        self.spec_plot.pack(fill="both", expand=True, pady=(8, 0))

        ttk.Label(c, text="Drag a box on the plot to zoom, right-drag to pan, "
                          "double-click to reset.",
                  style="Muted.TLabel").pack(anchor="w", pady=(8, 2))

        self.naa_log = self._make_log(c, height=7)
        self.naa_log.pack(fill="x", pady=(4, 0))

        self.spectrum_counts = None
        self.spectrum_cal = None
        self.spectrum_info = {}
        return page

    # ---------- composition ----------
    def _load_preset(self):
        preset = g4activation.SAMPLE_PRESETS.get(self.preset_var.get(), {})
        # Presets are plain ppm numbers; normalise to entries so the rest of the
        # tab never has to care which form it is looking at.
        self.composition = {el: g4activation.make_entry(ppm)
                            for el, ppm in preset.items()}
        self._refresh_composition()

    def _load_schedule(self):
        preset = g4activation.IRRADIATION_PRESETS.get(self.sched_var.get())
        if not preset:
            return
        for key, seconds in zip(("irr", "dec", "cnt"), preset):
            val, unit = self.time_vars[key]
            if seconds >= g4activation.DAY:
                val.set(round(seconds / g4activation.DAY, 4)); unit.set("d")
            elif seconds >= g4activation.HOUR:
                val.set(round(seconds / g4activation.HOUR, 4)); unit.set("h")
            else:
                val.set(round(seconds / 60.0, 4)); unit.set("min")

    def _refresh_composition(self):
        self.comp_tree.delete(*self.comp_tree.get_children())
        for el in sorted(self.composition,
                         key=lambda s: g4activation.ELEMENT_DATA.get(s, (999,))[0]):
            value = self.composition[el]
            ppm = g4activation.entry_ppm(value)
            isotopes = g4activation.entry_isotopes(value)
            routes = g4activation.routes_for(el)
            label = ", ".join(r["product"] for r in routes) or "no route"
            shown = f"{ppm:g} ppm" if ppm < 10000 else f"{ppm / 10000:g} wt%"
            if isotopes:
                iso = " / ".join(f'{el}-{i["A"]} {i["abundance"]:g}%'
                                 for i in isotopes[:2])
                if len(isotopes) > 2:
                    iso += f" +{len(isotopes) - 2}"
            else:
                iso = "natural"
            self.comp_tree.insert("", "end", iid=el,
                                  values=(el, shown, iso, label),
                                  tags=("enriched",) if isotopes else ())

    def _add_element(self):
        dlg = ElementConcDialog(self)
        self.wait_window(dlg)
        if dlg.result:
            el, entry = dlg.result
            self.composition[el] = entry
            self._refresh_composition()

    def _edit_element(self):
        sel = self.comp_tree.selection()
        if not sel:
            messagebox.showinfo("Nothing selected", "Select an element to edit.")
            return
        el = sel[0]
        dlg = ElementConcDialog(self, element=el, entry=self.composition[el])
        self.wait_window(dlg)
        if dlg.result:
            new_el, entry = dlg.result
            if new_el != el:
                self.composition.pop(el, None)
            self.composition[new_el] = entry
            self._refresh_composition()

    def _del_element(self):
        sel = self.comp_tree.selection()
        if not sel:
            messagebox.showinfo("Nothing selected", "Select an element to remove.")
            return
        self.composition.pop(sel[0], None)
        self._refresh_composition()

    # ---------- compute ----------
    def _schedule_seconds(self):
        mult = {"s": 1.0, "min": 60.0, "h": g4activation.HOUR,
                "d": g4activation.DAY, "y": g4activation.YEAR}
        out = []
        for key in ("irr", "dec", "cnt"):
            val, unit = self.time_vars[key]
            out.append(val.get() * mult[unit.get()])
        return out

    def _compute_activation(self):
        if not self.composition:
            messagebox.showinfo("Empty sample", "Add at least one element first.")
            return
        try:
            mass_mg = self.mass_var.get()
            flux = self.flux_var.get()
            t_irr, t_dec, t_cnt = self._schedule_seconds()
        except tk.TclError:
            messagebox.showerror("Check the numbers",
                                 "Mass, flux and times must be numeric.")
            return
        if mass_mg <= 0 or flux <= 0:
            messagebox.showerror("Check the numbers", "Mass and flux must be above zero.")
            return
        if t_irr <= 0 or t_cnt <= 0:
            messagebox.showerror("Check the times",
                                 "Irradiation and counting times must be above zero.")
            return

        inv = g4activation.activate(self.composition, mass_mg / 1000.0, flux,
                                    t_irr, t_dec, t_cnt)
        rows = g4activation.emission_lines(inv, min_gammas=1.0)
        clashes = g4activation.interferences(rows, window_kev=2.0)
        clashing = {id(r) for pair in clashes for r in pair}

        self.activation_inventory = inv
        self.activation_rows = rows

        self.line_tree.delete(*self.line_tree.get_children())
        for i, r in enumerate(rows):
            self.line_tree.insert(
                "", "end", iid=str(i),
                values=(f'{r["energy_kev"]:.1f} keV', f'{r["gammas"]:.3e}',
                        r["product"]),
                tags=("clash",) if id(r) in clashing else ())

        dead = [i["product"] for i in inv if i["decays_in_count"] < 1.0]
        note = f"{len(rows)} lines, {len(inv)} products"
        if clashes:
            note += f", {len(clashes)} overlap"
        self.act_summary.configure(text=note)

        self._log_write("")
        self._log_write("-" * 72)
        self._log_write(f"Activation: {len(inv)} products, {len(rows)} emission lines")
        positron = [i for i in inv if float(i.get("beta_plus", 0)) > 0]
        for i in positron:
            self._log_write(f'   {i["product"]} emits positrons ({i["beta_plus"]:g}% '
                            f'of decays), feeding the 511 keV annihilation line')
        enriched = [i for i in inv if i.get("enriched")]
        for i in enriched:
            self._log_write(f'   {i["target"]} using declared abundance '
                            f'{i["abundance_pct"]:g}% instead of natural')
        for i in sorted(inv, key=lambda x: -x["activity_at_count_bq"])[:8]:
            self._log_write(f'   {i["product"]:<8} {i["activity_at_count_bq"]:>11.3e} Bq '
                            f'at start of count')
        if dead:
            self._log_write(f"   decayed away before counting: {', '.join(dead)}", "warn")
        for a, b in clashes:
            self._log_write(f'   overlap: {a["energy_kev"]:.1f} {a["product"]} '
                            f'and {b["energy_kev"]:.1f} {b["product"]}', "warn")

    def _export_activation(self):
        if not self.activation_rows:
            messagebox.showinfo("Nothing to export", "Compute the activation first.")
            return
        folder = filedialog.askdirectory(
            initialdir=self.outdir_var.get() if hasattr(self, "outdir_var")
            else os.path.expanduser("~"),
            title="Where should the activation CSVs go?")
        if not folder:
            return
        try:
            t_irr, t_dec, t_cnt = self._schedule_seconds()
            emission = g4activation.write_emission_csv(
                self.activation_rows, os.path.join(folder, "emission.csv"))
            g4activation.write_inventory_csv(
                self.activation_inventory, os.path.join(folder, "inventory.csv"))
            g4activation.write_manifest(
                os.path.join(folder, "activation_manifest.txt"),
                {"sample_mass_mg": self.mass_var.get(),
                 "thermal_flux_n_cm2_s": self.flux_var.get(),
                 "irradiation_s": t_irr, "decay_s": t_dec, "counting_s": t_cnt,
                 "composition_ppm": self.composition},
                self.activation_inventory, self.activation_rows)
        except OSError as e:
            messagebox.showerror("Could not write files", str(e))
            return
        self._log_write(f"Wrote emission.csv, inventory.csv and manifest to {folder}",
                        "ok")
        messagebox.showinfo("Exported",
                            f"emission.csv and inventory.csv written to:\n{folder}")

    # ---------- spectrum ----------
    def _detector_and_cal(self):
        cal = g4spectrum.Calibration(channels=int(self.channels_var.get()),
                                     gain=self.gain_var.get())
        if self.det_preset_var.get() == GEANT4_PRESET and self.g4_detector:
            # Resolution is not measured by Geant4, so keep it live and editable
            # even when everything else comes from the response matrix.
            self.g4_detector.noise_fwhm = self.noise_var.get()
            self.g4_detector._cache.clear()
            return self.g4_detector, cal
        preset = g4spectrum.DETECTOR_PRESETS.get(
            self.det_preset_var.get(), g4spectrum.DETECTOR_PRESETS["HPGe coaxial 25%"])
        det = g4spectrum.DetectorModel(noise_fwhm_kev=self.noise_var.get(),
                                       **{k: v for k, v in preset.items()
                                          if k != "noise_fwhm_kev"})
        return det, cal

    def _build_spectrum(self):
        if not self.activation_rows:
            self._compute_activation()
        if not self.activation_rows:
            messagebox.showinfo("Nothing to build",
                                "Compute the activation first, so there are lines "
                                "to turn into a spectrum.")
            return
        try:
            det, cal = self._detector_and_cal()
            bg = self.bg_var.get()
            tau = self.tau_var.get()
            drift = self.drift_var.get()
            _, _, t_cnt = self._schedule_seconds()
        except tk.TclError:
            messagebox.showerror("Check the numbers",
                                 "Detector settings must be numeric.")
            return
        if cal.gain <= 0:
            messagebox.showerror("Check the gain", "keV per channel must be above zero.")
            return

        self.spec_summary.configure(text="working...")
        self.update_idletasks()

        if self.nuclide_library is not None:
            # Whole-decay spectra already contain summing, annihilation and
            # X-rays, so no line list or cascade correction is involved.
            cascades = None
            _, counts, info = g4spectrum.synthesize_from_library(
                self.activation_inventory, self.nuclide_library, det, cal,
                live_time_s=max(t_cnt, 1.0), background_cps=bg,
                gain_shift_pct=drift, pileup_tau_us=tau,
                poisson=self.poisson_var.get())
        else:
            cascades = (g4activation.cascades_from_inventory(self.activation_inventory)
                        if self.coincidence_var.get() else None)
            _, counts, info = g4spectrum.synthesize(
                self.activation_rows, det, cal,
                live_time_s=max(t_cnt, 1.0), background_cps=bg,
                gain_shift_pct=drift, pileup_tau_us=tau,
                poisson=self.poisson_var.get(), cascades=cascades)

        self.spectrum_counts = counts
        self.spectrum_cal = cal
        self.spectrum_info = info
        self.spectrum_detector = det

        # Label only the strongest lines, or the plot turns into a wall of text.
        top = sorted(self.activation_rows, key=lambda r: -r["gammas"])[:8]
        marks = [(r["energy_kev"], r["product"]) for r in top]
        self.spec_plot.show(counts, cal, marks)

        above = cal.e_max
        dropped = [r for r in self.activation_rows if r["energy_kev"] > above]
        self.spec_summary.configure(
            text=f'{info["gross_counts"]:.3e} counts, '
                 f'{info["count_rate_cps"]:.0f} cps, {cal.channels} ch')

        self._log_write("")
        self._log_write(f"Spectrum: {info['gross_counts']:.4g} counts over "
                        f"{info['live_time_s']:.0f} s live time "
                        f"({info['count_rate_cps']:.0f} cps)")
        self._log_write(f"   {info['channels']} channels at {cal.gain:g} keV/ch, "
                        f"range 0 to {cal.e_max:.0f} keV")
        if isinstance(det, g4spectrum.Geant4Detector):
            self._log_write(f"   detector response: Geant4, "
                            f"{len(det.matrix.points)} measured points", "ok")
        else:
            self._log_write("   detector response: parametric (not measured)", "warn")
        if dropped:
            self._log_write(f"   {len(dropped)} line(s) above the range were skipped: "
                            + ", ".join(f'{r["energy_kev"]:.0f} keV' for r in dropped[:4]),
                            "warn")
        if info.get("source") == "whole-decay library":
            self._log_write(f"   built from simulated decays of "
                            f"{info['nuclides_used']} nuclide(s); "
                            f"coincidence summing is simulated, not corrected", "ok")
            if info.get("missing"):
                self._log_write("   missing from the library: "
                                + ", ".join(info["missing"]), "warn")
        if cascades:
            losses = g4spectrum.coincidence_losses(self.activation_rows, cascades, det)
            if losses:
                worst = sorted(losses.items(), key=lambda kv: -kv[1])[:4]
                self._log_write("   coincidence summing applied: "
                                + ", ".join(f"{e:.0f} keV -{v*100:.1f}%"
                                            for e, v in worst))
            if info.get("sum_peaks"):
                self._log_write(f"   {info['sum_peaks']} sum peak(s) added")
            have, missing = g4activation.cascading_products()
            present = {i["product"] for i in self.activation_inventory}
            uncovered = sorted(present & set(missing))
            if uncovered:
                self._log_write("   no cascade data for "
                                + ", ".join(uncovered)
                                + " - their summing is NOT modelled", "warn")

        if info["count_rate_cps"] > 50000:
            self._log_write("   Count rate is very high. A real detector would show "
                            "serious dead time and pile-up here.", "warn")

    # ---------- finding the data files automatically ----------
    def _data_search_paths(self):
        """
        Where to look for response_matrix.json and nuclide_library.json.

        The app folder comes first because make_response.py writes them next to
        itself, which is the normal case. The rest cover having moved them.
        """
        here = os.path.dirname(os.path.abspath(__file__))
        paths = [here, os.getcwd()]
        try:
            paths.append(os.path.expanduser("~"))
            paths.append(os.path.join(os.path.expanduser("~"), "Desktop"))
        except Exception:
            pass
        if hasattr(self, "outdir_var"):
            try:
                out = self.outdir_var.get().strip()
                if out:
                    paths.append(os.path.expanduser(out))
            except Exception:
                pass
        seen, ordered = set(), []
        for p in paths:
            p = os.path.normpath(p)
            if p not in seen and os.path.isdir(p):
                seen.add(p)
                ordered.append(p)
        return ordered

    def _find_data_file(self, patterns):
        """Newest matching file across the search paths, or None."""
        found = []
        for folder in self._data_search_paths():
            try:
                names = os.listdir(folder)
            except OSError:
                continue
            for name in names:
                low = name.lower()
                if any(low.startswith(p) and low.endswith(".json")
                       for p in patterns):
                    full = os.path.join(folder, name)
                    if os.path.isfile(full):
                        try:
                            found.append((os.path.getmtime(full), full))
                        except OSError:
                            pass
        if not found:
            return None
        found.sort(reverse=True)
        return found[0][1]

    def _autoload_data(self):
        """
        Load whatever detector data is sitting next to the app, at startup.

        Both files are expensive to produce and there is only ever one current
        version of each, so making the user hunt for them every session is
        friction with no upside. Anything found is reported in the log, and the
        Load buttons still work for picking a different file.
        """
        loaded = []

        path = self._find_data_file(("response_matrix",))
        if path:
            try:
                det = g4spectrum.load_geant4_detector(
                    path, noise_fwhm_kev=self.noise_var.get())
                self.g4_detector = det
                self.g4_matrix_path = path
                self.det_preset_box.configure(
                    values=[GEANT4_PRESET] + list(g4spectrum.DETECTOR_PRESETS.keys()))
                self.det_preset_var.set(GEANT4_PRESET)
                lo, hi = det.energy_range
                loaded.append(f"{os.path.basename(path)}: "
                              f"{len(det.matrix.points)} points, "
                              f"{lo:.0f}-{hi:.0f} keV")
            except Exception as e:
                loaded.append(f"{os.path.basename(path)} could not be read: {e}")

        path = self._find_data_file(("nuclide_library", "nuclide_lib"))
        if path:
            try:
                import g4sweep
                lib = g4sweep.NuclideLibrary.load(path)
                if lib.nuclides:
                    self.nuclide_library = lib
                    self.library_path = path
                    loaded.append(f"{os.path.basename(path)}: "
                                  f"{len(lib.nuclides)} nuclides, "
                                  f"{lib.meta.get('coincidence_window_us', '?')} us window")
            except Exception as e:
                loaded.append(f"{os.path.basename(path)} could not be read: {e}")

        self._update_response_status()

        if loaded:
            self._log_write("Found detector data next to the app:", "ok")
            for line in loaded:
                self._log_write("   " + line)
            if self.nuclide_library is not None:
                self._log_write("   Spectra will use simulated whole decays, so "
                                "coincidence summing is included.", "ok")
        else:
            self._log_write("No response_matrix.json or nuclide_library.json found "
                            "next to the app. Generate them with make_response.py, "
                            "or use the Load buttons.")

    def _update_response_status(self):
        """One line describing which detector model is actually in use."""
        if self.nuclide_library is not None:
            n = len(self.nuclide_library.nuclides)
            window = self.nuclide_library.meta.get("coincidence_window_us", "?")
            self.response_status.configure(
                text=f"Whole-decay library: {n} nuclides, {window} us coincidence "
                     f"window" + ("  +  Geant4 response matrix"
                                  if self.g4_detector else ""),
                foreground=theme.NEUTRAL)
        elif self.g4_detector is not None:
            lo, hi = self.g4_detector.energy_range
            self.response_status.configure(
                text=f"Geant4 response: {len(self.g4_detector.matrix.points)} points, "
                     f"{lo:.0f}-{hi:.0f} keV",
                foreground=theme.NEUTRAL)
        else:
            self.response_status.configure(
                text="No Geant4 data loaded - using the parametric model",
                foreground=theme.TEXT_MUTED)

    # ---------- Geant4 response matrix ----------
    def _load_response(self):
        """Load a response_matrix.json produced by make_response.py."""
        start = self.outdir_var.get() if hasattr(self, "outdir_var") else "~"
        path = filedialog.askopenfilename(
            title="Select response_matrix.json",
            initialdir=os.path.expanduser(start),
            filetypes=[("Response matrix", "response_matrix*.json"),
                       ("JSON", "*.json"), ("All files", "*.*")])
        if not path:
            return
        try:
            det = g4spectrum.load_geant4_detector(
                path, noise_fwhm_kev=self.noise_var.get())
        except Exception as e:
            messagebox.showerror("Could not load that matrix",
                                 f"{os.path.basename(path)}\n\n{type(e).__name__}: {e}")
            return

        self.g4_detector = det
        self.g4_matrix_path = path
        lo, hi = det.energy_range
        n = len(det.matrix.points)
        meta = det.matrix.meta or {}
        geom = meta.get("detector", {})

        self.det_preset_var.set(GEANT4_PRESET)
        self.det_preset_box.configure(
            values=[GEANT4_PRESET] + list(g4spectrum.DETECTOR_PRESETS.keys()))
        self._update_response_status()

        self._log_write("")
        self._log_write(f"Loaded Geant4 response from {os.path.basename(path)}", "ok")
        self._log_write(f"   {n} energy points spanning {lo:.0f} to {hi:.0f} keV")
        if geom:
            self._log_write(f"   crystal {geom.get('crystal_radius', 0)*2:g} mm dia, "
                            f"sample {geom.get('sample_distance', '?')} mm away, "
                            f"{geom.get('sample_material', '?')}")
        self._log_write(f"   efficiency at 662 keV: {det.peak_efficiency(661.7):.4e} "
                        f"(parametric model said "
                        f"{g4spectrum.DetectorModel().peak_efficiency(661.7):.4e})")
        self._log_write("   Resolution is still applied here, not from Geant4: "
                        "it reports energy deposited, not pulse height.")
        self._check_line_coverage()

    def _check_line_coverage(self):
        """Warn if emission lines fall outside the measured energy range."""
        if not self.g4_detector or not self.activation_rows:
            return
        lo, hi = self.g4_detector.energy_range
        outside = [r for r in self.activation_rows
                   if r["energy_kev"] < lo or r["energy_kev"] > hi]
        if outside:
            self._log_write(
                f"   {len(outside)} emission line(s) lie outside the measured "
                f"range and will be extrapolated: "
                + ", ".join(f'{r["energy_kev"]:.0f} keV' for r in outside[:5]), "warn")

    def _load_library(self):
        """Load nuclide_library.json: whole-decay spectra from Geant4."""
        start = self.outdir_var.get() if hasattr(self, "outdir_var") else "~"
        path = filedialog.askopenfilename(
            title="Select nuclide_library.json",
            initialdir=os.path.expanduser(start),
            filetypes=[("Nuclide library", "nuclide_library*.json"),
                       ("JSON", "*.json"), ("All files", "*.*")])
        if not path:
            return
        try:
            import g4sweep
            lib = g4sweep.NuclideLibrary.load(path)
        except Exception as e:
            messagebox.showerror("Could not load that library",
                                 f"{os.path.basename(path)}\n\n{type(e).__name__}: {e}")
            return
        if not lib.nuclides:
            messagebox.showerror("Empty library", "That file has no nuclides in it.")
            return

        self.nuclide_library = lib
        self.library_path = path
        window = lib.meta.get("coincidence_window_us", "?")
        self._update_response_status()
        self._log_write("")
        self._log_write(f"Loaded decay library from {os.path.basename(path)}", "ok")
        self._log_write(f"   {len(lib.nuclides)} nuclides: "
                        + ", ".join(lib.nuclides[:10])
                        + (" ..." if len(lib.nuclides) > 10 else ""))
        self._log_write(f"   coincidence window {window} us, "
                        f"{lib.meta.get('decays_per_nuclide', '?')} decays each")
        self._log_write("   Coincidence summing, annihilation and daughter X-rays "
                        "are all simulated, not modelled.", "ok")
        self._check_library_coverage()

    def _check_library_coverage(self):
        if not self.nuclide_library or not self.activation_inventory:
            return
        missing = sorted({i["product"] for i in self.activation_inventory}
                         - set(self.nuclide_library.nuclides))
        if missing:
            self._log_write(f"   not in the library, so they will be missing from "
                            f"the spectrum: {', '.join(missing)}", "warn")

    def _clear_response(self):
        self.g4_detector = None
        self.g4_matrix_path = None
        self.nuclide_library = None
        self.library_path = None
        if self.det_preset_var.get() == GEANT4_PRESET:
            self.det_preset_var.set("HPGe coaxial 25%")
        self.det_preset_box.configure(values=list(g4spectrum.DETECTOR_PRESETS.keys()))
        self.response_status.configure(
            text="No Geant4 response loaded - using the parametric model",
            foreground=theme.TEXT_MUTED)

    def _show_response_curves(self):
        """Efficiency and peak-to-total, measured versus parametric."""
        if not self.g4_detector:
            messagebox.showinfo("Nothing to show",
                                "Load a Geant4 response matrix first.")
            return
        win = tk.Toplevel(self)
        win.title("Detector response curves")
        win.geometry("860x560")
        theme.style_dialog(win)

        head = ttk.Frame(win, style="Page.TFrame")
        head.pack(fill="x", padx=16, pady=(14, 0))
        ttk.Label(head, text="Measured detector response", style="Display.TLabel").pack(anchor="w")
        lo, hi = self.g4_detector.energy_range
        ttk.Label(head, text=f"{len(self.g4_detector.matrix.points)} Geant4 points, "
                             f"{lo:.0f} to {hi:.0f} keV. Dashed line is the "
                             f"parametric model it replaces.",
                  style="Muted.TLabel").pack(anchor="w", pady=(2, 0))

        plot = ResponseCurvePlot(win, self.fonts, height=380)
        plot.pack(fill="both", expand=True, padx=16, pady=12)
        plot.show(self.g4_detector, g4spectrum.DetectorModel(
            **g4spectrum.DETECTOR_PRESETS["HPGe coaxial 25%"]))

        ttk.Button(win, text="Close", command=win.destroy).pack(pady=(0, 14))

    def _export_spectrum(self):
        if not self.spectrum_counts:
            messagebox.showinfo("Nothing to export", "Build the spectrum first.")
            return
        folder = filedialog.askdirectory(
            initialdir=self.outdir_var.get() if hasattr(self, "outdir_var")
            else os.path.expanduser("~"),
            title="Where should the spectrum go?")
        if not folder:
            return
        try:
            cal = self.spectrum_cal
            g4spectrum.write_spectrum_csv(
                list(range(cal.channels)), self.spectrum_counts,
                os.path.join(folder, "spectrum.csv"), cal)
            labels = g4spectrum.peak_labels(self.activation_rows, cal,
                                            self.spectrum_detector)
            g4spectrum.write_labels_csv(labels, os.path.join(folder, "peak_labels.csv"))
            with open(os.path.join(folder, "spectrum_manifest.txt"), "w",
                      encoding="ascii") as f:
                f.write("# Synthetic HPGe spectrum\n")
                f.write("# Detector response is PARAMETRIC, not from Geant4 transport.\n")
                f.write("# Nuclear data is provisional. Verify before publishing.\n\n")
                f.write(f"detector_preset = {self.det_preset_var.get()}\n")
                f.write(f"channels = {cal.channels}\n")
                f.write(f"gain_kev_per_channel = {cal.gain}\n")
                f.write(f"offset_kev = {cal.offset}\n")
                f.write(f"background_cps = {self.bg_var.get()}\n")
                f.write(f"pileup_tau_us = {self.tau_var.get()}\n")
                f.write(f"gain_drift_pct = {self.drift_var.get()}\n")
                f.write(f"counting_noise = {bool(self.poisson_var.get())}\n")
                for k, v in self.spectrum_info.items():
                    f.write(f"{k} = {v}\n")
        except OSError as e:
            messagebox.showerror("Could not write files", str(e))
            return
        self._log_write(f"Wrote spectrum.csv and peak_labels.csv to {folder}", "ok")
        messagebox.showinfo("Exported",
                            f"spectrum.csv and peak_labels.csv written to:\n{folder}")

    # -- 04 Geometry -------------------------------------------------------
    def _page_geometry(self):
        page, c = self._page_frame(
            "Geometry",
            "Volumes are placed in the World unless you give them a parent. "
            "The preview updates as you go.")

        split = ttk.Frame(c, style="Page.TFrame")
        split.pack(fill="both", expand=True)

        left = ttk.Frame(split, style="Page.TFrame")
        left.pack(side="left", fill="both", expand=True)

        cols = ("name", "shape", "size", "material", "parent")
        self.tree = ttk.Treeview(left, columns=cols, show="headings", height=12)
        for col, w in (("name", 120, ), ("shape", 70, ), ("size", 150, ),
                       ("material", 130, ), ("parent", 90, )):
            self.tree.heading(col, text=col.upper())
            self.tree.column(col, width=w, anchor="w")
        self.tree.pack(fill="both", expand=True)
        self.tree.tag_configure("sensitive", foreground=theme.VIOLET)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._refresh_preview())

        btns = ttk.Frame(left, style="Page.TFrame")
        btns.pack(fill="x", pady=(12, 0))
        ttk.Button(btns, text="Add volume", style="Accent.TButton",
                   command=self._add_volume).pack(side="left")
        ttk.Button(btns, text="Add layered shape",
                   command=self._add_layered).pack(side="left", padx=8)
        ttk.Button(btns, text="Edit", style="Small.TButton",
                   command=self._edit_volume).pack(side="left")
        ttk.Button(btns, text="Delete", style="Small.TButton",
                   command=self._delete_volume).pack(side="left", padx=8)

        right = ttk.Frame(split, style="Page.TFrame")
        right.pack(side="left", fill="both", padx=(20, 0))

        head = ttk.Frame(right, style="Page.TFrame")
        head.pack(fill="x")
        ttk.Label(head, text="PREVIEW", style="Field.TLabel").pack(side="left")
        ttk.Button(head, text="Reset view", style="Small.TButton",
                   command=lambda: self.preview.reset_view()).pack(side="right")
        self.view_mode_var = tk.StringVar(value="2d")
        for label, value in (("3D", "3d"), ("2D", "2d")):
            ttk.Radiobutton(head, text=label, variable=self.view_mode_var,
                            value=value,
                            command=self._set_preview_mode).pack(side="right", padx=4)

        self.preview = g4preview.GeometryPreview(right, self.fonts,
                                                 width=430, height=340)
        self.preview.pack(fill="both", expand=True, pady=(4, 0))

        self.preview_hint = ttk.Label(
            right, text="Drag to pan, wheel to zoom, double-click to reset.",
            style="Muted.TLabel")
        self.preview_hint.pack(anchor="w", pady=(4, 0))

        legend = ttk.Frame(right, style="Page.TFrame")
        legend.pack(fill="x", pady=(8, 0))
        for color, label in ((theme.BEAM, "beam"), (theme.VIOLET, "sensitive"),
                             (theme.POSITIVE, "warning")):
            chip = tk.Canvas(legend, width=9, height=9, bg=theme.PANEL,
                             highlightthickness=0)
            chip.create_rectangle(0, 0, 9, 9, fill=color, outline="")
            chip.pack(side="left", padx=(0, 5))
            ttk.Label(legend, text=label, style="Muted.TLabel").pack(
                side="left", padx=(0, 14))

        self._refresh_volume_tree()
        return page

    def _set_preview_mode(self):
        mode = self.view_mode_var.get()
        self.preview.set_mode(mode)
        self.preview_hint.configure(
            text=("Drag to orbit, wheel to zoom, double-click to reset. "
                  "Round shapes are drawn assuming symmetry about the beam."
                  if mode == "3d"
                  else "Drag to pan, wheel to zoom, double-click to reset."))

    def _size_text(self, v):
        p, u = v["params"], v["unit"]
        if v["shape"] == "box":
            return f'{p["half_x"]} x {p["half_y"]} x {p["half_z"]} {u} half'
        if v["shape"] == "sphere":
            inner = p.get("rmin", 0)
            return (f'r {inner}-{p["rmax"]} {u}' if inner
                    else f'r {p["rmax"]} {u}')
        if v["shape"] == "tube":
            inner = p.get("rmin", 0)
            return f'r {inner}-{p["rmax"]}, hz {p["half_z"]} {u}'
        return ""

    def _refresh_volume_tree(self):
        self.tree.delete(*self.tree.get_children())
        for idx, v in enumerate(g4placement.described(self.config_data)):
            self.tree.insert("", "end", iid=str(idx),
                             values=(v["name"], v["shape"], self._size_text(v),
                                     v["material"], v["mother"]),
                             tags=("sensitive",) if v.get("sensitive") else ())
        self._refresh_preview()
        self._refresh_status()

    def _refresh_preview(self):
        if not hasattr(self, "preview"):
            return
        try:
            snapshot = dict(self.config_data)
            snapshot["world"] = {
                "half_x": self.world_x.get(), "half_y": self.world_y.get(),
                "half_z": self.world_z.get(), "unit": self.world_unit_var.get(),
                "material": self.world_material_var.get(),
            }
            if hasattr(self, "src_z"):
                snapshot["source"] = dict(self.config_data["source"])
                snapshot["source"].update({
                    "pos": {"x": self.src_x.get(), "y": self.src_y.get(),
                            "z": self.src_z.get()},
                    "pos_unit": self.src_pos_unit_var.get(),
                    "dir": {"x": self.dir_x.get(), "y": self.dir_y.get(),
                            "z": self.dir_z.get()},
                    "particle": self.particle_var.get(),
                })
        except (tk.TclError, AttributeError):
            return    # a field is mid-edit and not a valid number yet
        self.preview.show(snapshot)

    def _add_volume(self):
        dlg = VolumeDialog(self, self._volume_names(), self._materials())
        self.wait_window(dlg)
        if dlg.result:
            if dlg.result["name"] in self._volume_names():
                messagebox.showerror("Name already used",
                                     "A volume with that name already exists.")
                return
            g4placement.described(self.config_data).append(dlg.result)
            self._refresh_volume_tree()

    def _add_layered(self):
        dlg = LayeredShapeDialog(self, self._materials())
        self.wait_window(dlg)
        if dlg.result:
            existing = set(self._volume_names())
            clashes = [v["name"] for v in dlg.result if v["name"] in existing]
            if clashes:
                messagebox.showerror(
                    "Names already used",
                    f"These already exist: {', '.join(clashes)}.\n"
                    "Pick a different name prefix.")
                return
            g4placement.described(self.config_data).extend(dlg.result)
            self._refresh_volume_tree()

    def _edit_volume(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Nothing selected", "Select a volume to edit.")
            return
        idx = int(sel[0])
        current = copy.deepcopy(g4placement.described(self.config_data)[idx])
        old_name = current["name"]
        dlg = VolumeDialog(self, self._volume_names(), self._materials(),
                           volume=current)
        self.wait_window(dlg)
        if dlg.result:
            new_name = dlg.result["name"]
            if new_name != old_name and new_name in self._volume_names():
                messagebox.showerror("Name already used",
                                     "A volume with that name already exists.")
                return
            g4placement.described(self.config_data)[idx] = dlg.result
            if new_name != old_name:
                for v in g4placement.described(self.config_data):
                    if v.get("mother") == old_name:
                        v["mother"] = new_name
            self._refresh_volume_tree()

    def _delete_volume(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Nothing selected", "Select a volume to delete.")
            return
        idx = int(sel[0])
        name = g4placement.described(self.config_data)[idx]["name"]
        children = [v["name"] for v in g4placement.described(self.config_data)
                    if v.get("mother") == name]
        if children:
            messagebox.showerror(
                "Volume has children",
                f"{name} is the parent of: {', '.join(children)}.\n"
                "Reassign or delete those first.")
            return
        del g4placement.described(self.config_data)[idx]
        self._refresh_volume_tree()

    # -- 05 Source ---------------------------------------------------------
    def _page_source(self):
        page, c = self._page_frame(
            "Source", "One particle per event, fired from a fixed point.")
        s = self.config_data["source"]

        ttk.Label(c, text="PARTICLE", style="Field.TLabel").grid(
            row=0, column=0, sticky="w", pady=(4, 2))
        self.particle_var = tk.StringVar(value=s["particle"])
        ttk.Combobox(c, textvariable=self.particle_var,
                     values=g4gen.COMMON_PARTICLES, width=16).grid(
            row=0, column=1, sticky="w", padx=(16, 0), pady=(4, 2))

        ttk.Label(c, text="ENERGY", style="Field.TLabel").grid(
            row=1, column=0, sticky="w", pady=(14, 2))
        ef = ttk.Frame(c, style="Page.TFrame")
        ef.grid(row=1, column=1, sticky="w", padx=(16, 0), pady=(14, 2))
        self.energy_var = tk.DoubleVar(value=s["energy"])
        ttk.Entry(ef, textvariable=self.energy_var, width=10,
                  style="Data.TEntry").pack(side="left")
        self.energy_unit_var = tk.StringVar(value=s["energy_unit"])
        ttk.Combobox(ef, textvariable=self.energy_unit_var, values=UNITS_ENERGY,
                     state="readonly", width=5).pack(side="left", padx=8)
        ttk.Label(c, text="Pions need roughly 300 MeV or more to appear at all",
                  style="Muted.TLabel").grid(row=1, column=2, sticky="w", padx=(14, 0))

        ttk.Label(c, text="START POSITION", style="Field.TLabel").grid(
            row=2, column=0, sticky="w", pady=(14, 2))
        pf = ttk.Frame(c, style="Page.TFrame")
        pf.grid(row=2, column=1, sticky="w", padx=(16, 0), pady=(14, 2))
        self.src_x = tk.DoubleVar(value=s["pos"]["x"])
        self.src_y = tk.DoubleVar(value=s["pos"]["y"])
        self.src_z = tk.DoubleVar(value=s["pos"]["z"])
        for lbl, var in (("X", self.src_x), ("Y", self.src_y), ("Z", self.src_z)):
            ttk.Label(pf, text=lbl, style="Muted.TLabel").pack(side="left", padx=(0, 3))
            ttk.Entry(pf, textvariable=var, width=7,
                      style="Data.TEntry").pack(side="left", padx=(0, 10))
            var.trace_add("write", lambda *_: self._refresh_preview())
        self.src_pos_unit_var = tk.StringVar(value=s["pos_unit"])
        ttk.Combobox(pf, textvariable=self.src_pos_unit_var, values=UNITS_LENGTH,
                     state="readonly", width=4).pack(side="left")

        ttk.Label(c, text="DIRECTION", style="Field.TLabel").grid(
            row=3, column=0, sticky="w", pady=(14, 2))
        df = ttk.Frame(c, style="Page.TFrame")
        df.grid(row=3, column=1, sticky="w", padx=(16, 0), pady=(14, 2))
        self.dir_x = tk.DoubleVar(value=s["dir"]["x"])
        self.dir_y = tk.DoubleVar(value=s["dir"]["y"])
        self.dir_z = tk.DoubleVar(value=s["dir"]["z"])
        for lbl, var in (("X", self.dir_x), ("Y", self.dir_y), ("Z", self.dir_z)):
            ttk.Label(df, text=lbl, style="Muted.TLabel").pack(side="left", padx=(0, 3))
            ttk.Entry(df, textvariable=var, width=7,
                      style="Data.TEntry").pack(side="left", padx=(0, 10))
            var.trace_add("write", lambda *_: self._refresh_preview())
        ttk.Label(c, text="A vector, normalised for you", style="Muted.TLabel").grid(
            row=3, column=2, sticky="w", padx=(14, 0))

        card = ttk.Frame(c, style="Card.TFrame")
        card.grid(row=4, column=0, columnspan=3, sticky="we", pady=(28, 0))
        ttk.Label(card, text="Changing the beam without rebuilding",
                  style="Card.TLabel", font=self.fonts.heading).pack(
            anchor="w", padx=16, pady=(14, 4))
        ttk.Label(card,
                  text="Particle, energy, position and direction can all be changed at\n"
                       "runtime with /gun/ commands. See macros/cheatsheet.mac in the\n"
                       "generated project. Only geometry and run logic need a rebuild.",
                  style="CardMuted.TLabel", justify="left").pack(
            anchor="w", padx=16, pady=(0, 14))
        c.columnconfigure(2, weight=1)
        return page

    # -- 06 Physics --------------------------------------------------------
    def _page_physics(self):
        page, c = self._page_frame(
            "Physics", "Which interaction models Geant4 uses. Pick one reference list.")

        self.physics_var = tk.StringVar(value=self.config_data["physics_list"])
        notes = {
            "FTFP_BERT": "General purpose. The usual starting point.",
            "QBBC": "General purpose, tuned for medical and space work.",
            "QGSP_BERT": "Older general-purpose alternative.",
            "QGSP_BERT_HP": "Adds high-precision neutron transport. Slower.",
            "QGSP_BIC": "Better for light-ion and proton therapy energies.",
            "QGSP_BIC_HP": "Binary cascade plus precise neutrons.",
            "FTFP_BERT_HP": "FTFP_BERT with precise low-energy neutrons.",
            "FTFP_INCLXX": "Spallation and nuclear fragmentation.",
            "QGSP_BERT_EMV": "Faster electromagnetic physics, less precise.",
            "QGSP_BERT_EMZ": "Most precise electromagnetic physics. Slowest.",
        }

        grid = ttk.Frame(c, style="Page.TFrame")
        grid.pack(fill="both", expand=True)
        for i, name in enumerate(g4gen.PHYSICS_LISTS):
            row = ttk.Frame(grid, style="Page.TFrame")
            row.grid(row=i, column=0, sticky="we", pady=1)
            ttk.Radiobutton(row, text=name, variable=self.physics_var,
                            value=name).pack(side="left")
            ttk.Label(row, text=notes.get(name, ""), style="Muted.TLabel").pack(
                side="left", padx=(14, 0))
        grid.columnconfigure(0, weight=1)
        return page

    # -- 07 Run control ----------------------------------------------------
    def _page_runctl(self):
        page, c = self._page_frame(
            "Run control",
            "Conditions and tallies. Geant4 macros can't express these, so they "
            "become C++ in the generated project.")
        rc = self.config_data["run_control"]

        ttk.Label(c, text="STOP WHEN", style="Field.TLabel").pack(anchor="w")

        self.mode_var = tk.StringVar(value=rc.get("mode", "fixed"))

        r1 = ttk.Frame(c, style="Page.TFrame")
        r1.pack(fill="x", pady=(6, 0))
        ttk.Radiobutton(r1, text="A set number of events have run",
                        variable=self.mode_var, value="fixed",
                        command=self._toggle_mode).pack(side="left")
        self.fixed_frame = ttk.Frame(c, style="Page.TFrame")
        self.fixed_frame.pack(fill="x", padx=(24, 0), pady=(4, 0))
        ttk.Label(self.fixed_frame, text="Events", style="Muted.TLabel").pack(side="left")
        self.n_events_var = tk.IntVar(value=self.config_data.get("n_events", 1000))
        ttk.Entry(self.fixed_frame, textvariable=self.n_events_var, width=10,
                  style="Data.TEntry").pack(side="left", padx=8)

        r2 = ttk.Frame(c, style="Page.TFrame")
        r2.pack(fill="x", pady=(16, 0))
        ttk.Radiobutton(r2, text="A particle of a given type is produced",
                        variable=self.mode_var, value="until_particle",
                        command=self._toggle_mode).pack(side="left")
        self.until_frame = ttk.Frame(c, style="Page.TFrame")
        self.until_frame.pack(fill="x", padx=(24, 0), pady=(4, 0))
        ttk.Label(self.until_frame, text="Particle", style="Muted.TLabel").pack(side="left")
        self.target_var = tk.StringVar(value=rc.get("target_particle", "pi0"))
        ttk.Combobox(self.until_frame, textvariable=self.target_var,
                     values=g4gen.TRACKABLE_PARTICLES, width=10).pack(side="left", padx=8)
        ttk.Label(self.until_frame, text="Give up after", style="Muted.TLabel").pack(
            side="left", padx=(16, 0))
        self.max_events_var = tk.IntVar(value=rc.get("max_events", 100000))
        ttk.Entry(self.until_frame, textvariable=self.max_events_var, width=10,
                  style="Data.TEntry").pack(side="left", padx=8)
        ttk.Label(self.until_frame, text="events", style="Muted.TLabel").pack(side="left")

        theme.hairline(c).pack(fill="x", pady=20)

        lists = ttk.Frame(c, style="Page.TFrame")
        lists.pack(fill="both", expand=True)

        left = ttk.Frame(lists, style="Page.TFrame")
        left.pack(side="left", fill="both", expand=True)
        ttk.Label(left, text="COUNT THESE", style="Field.TLabel").pack(anchor="w")
        ttk.Label(left, text="Totals appear in the run summary",
                  style="Muted.TLabel").pack(anchor="w", pady=(0, 6))
        self.count_list = tk.Listbox(left, selectmode="multiple", height=9,
                                     exportselection=False, font=self.fonts.data)
        theme.style_listbox(self.count_list)
        self.count_list.pack(fill="both", expand=True)

        right = ttk.Frame(lists, style="Page.TFrame")
        right.pack(side="left", fill="both", expand=True, padx=(20, 0))
        ttk.Label(right, text="KILL THESE", style="Field.TLabel").pack(anchor="w")
        ttk.Label(right, text="Discarded on creation. Changes your results",
                  style="Muted.TLabel").pack(anchor="w", pady=(0, 6))
        self.kill_list = tk.Listbox(right, selectmode="multiple", height=9,
                                    exportselection=False, font=self.fonts.data)
        theme.style_listbox(self.kill_list)
        self.kill_list.pack(fill="both", expand=True)

        for p in g4gen.TRACKABLE_PARTICLES:
            self.count_list.insert("end", p)
            self.kill_list.insert("end", p)
        for i, p in enumerate(g4gen.TRACKABLE_PARTICLES):
            if p in rc.get("count_particles", []):
                self.count_list.selection_set(i)
            if p in rc.get("kill_particles", []):
                self.kill_list.selection_set(i)

        ttk.Label(c, text="Stopping on a particle runs single-threaded, so the stop "
                          "point is exact and repeatable.",
                  style="Muted.TLabel").pack(anchor="w", pady=(12, 0))

        self._toggle_mode()
        return page

    def _toggle_mode(self):
        fixed = self.mode_var.get() == "fixed"
        for child in self.fixed_frame.winfo_children():
            try:
                child.configure(state="normal" if fixed else "disabled")
            except tk.TclError:
                pass
        for child in self.until_frame.winfo_children():
            try:
                child.configure(state="disabled" if fixed else "normal")
            except tk.TclError:
                pass

    # -- 08 Generate -------------------------------------------------------
    def _page_generate(self):
        page, c = self._page_frame(
            "Generate", "Write the project, compile it, and run it.")

        form = ttk.Frame(c, style="Page.TFrame")
        form.pack(fill="x")

        ttk.Label(form, text="OUTPUT FOLDER", style="Field.TLabel").grid(
            row=0, column=0, sticky="w", pady=(0, 2))
        self.outdir_var = tk.StringVar(value=os.path.expanduser("~"))
        ttk.Entry(form, textvariable=self.outdir_var, style="Data.TEntry").grid(
            row=0, column=1, sticky="we", padx=(16, 8), pady=(0, 2))
        ttk.Button(form, text="Browse", style="Small.TButton",
                   command=self._browse_outdir).grid(row=0, column=2, pady=(0, 2))

        ttk.Label(form, text="GEANT4 INSTALL", style="Field.TLabel").grid(
            row=1, column=0, sticky="w", pady=(12, 2))
        detected = g4build.find_geant4_cmake_dir()
        self.g4dir_var = tk.StringVar(value=detected or "")
        ttk.Entry(form, textvariable=self.g4dir_var, style="Data.TEntry").grid(
            row=1, column=1, sticky="we", padx=(16, 8), pady=(12, 2))
        ttk.Button(form, text="Browse", style="Small.TButton",
                   command=self._browse_g4dir).grid(row=1, column=2, pady=(12, 2))

        self.g4status = ttk.Label(form, text="", style="Muted.TLabel")
        self.g4status.grid(row=2, column=1, sticky="w", padx=(16, 0), pady=(4, 0))
        form.columnconfigure(1, weight=1)

        self.g4dir_var.trace_add("write", lambda *_: self._schedule_g4_check())
        self._update_g4_status(detected, auto=True)

        actions = ttk.Frame(c, style="Page.TFrame")
        actions.pack(fill="x", pady=(20, 12))
        self.gen_btn = ttk.Button(actions, text="Write project",
                                  style="Accent.TButton", command=self._generate)
        self.gen_btn.pack(side="left")
        self.build_btn = ttk.Button(actions, text="Compile", state="disabled",
                                    command=lambda: self._build_and_run(False))
        self.build_btn.pack(side="left", padx=8)
        self.run_btn = ttk.Button(actions, text="Compile and run", style="Go.TButton",
                                  state="disabled",
                                  command=lambda: self._build_and_run(True))
        self.run_btn.pack(side="left")
        self.cancel_btn = ttk.Button(actions, text="Stop", style="Stop.TButton",
                                     state="disabled", command=self._cancel_build)
        self.cancel_btn.pack(side="left", padx=8)
        self.open_btn = ttk.Button(actions, text="Open folder", style="Small.TButton",
                                   state="disabled", command=self._open_project_folder)
        self.open_btn.pack(side="right")

        self.log = self._make_log(c, height=16)
        scroll = ttk.Scrollbar(c, orient="vertical", command=self.log.yview)
        self.log.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.log.pack(fill="both", expand=True)

        self._log_write("Ready. Configure the steps on the left, then write the project.")
        return page

    # ---------- generate / build plumbing ----------
    def _browse_outdir(self):
        chosen = filedialog.askdirectory(initialdir=self.outdir_var.get())
        if chosen:
            self.outdir_var.set(chosen)

    def _schedule_g4_check(self):
        if self._g4check_job is not None:
            try:
                self.after_cancel(self._g4check_job)
            except tk.TclError:
                pass
        self._g4check_job = self.after(400, self._run_g4_check)

    def _run_g4_check(self):
        self._g4check_job = None
        raw = self.g4dir_var.get().strip().strip('"').strip("'")
        if not raw:
            self._update_g4_status(None, empty=True)
            self._refresh_status()
            return
        expanded = os.path.expanduser(raw)
        if not os.path.isdir(expanded):
            self.g4status.configure(text="That folder doesn't exist.",
                                    foreground=theme.DANGER)
            self._refresh_status()
            return
        self._update_g4_status(g4build.find_geant4_cmake_dir(expanded))
        self._refresh_status()

    def _update_g4_status(self, resolved, auto=False, empty=False):
        if empty:
            self.g4status.configure(
                text="Set this to build from here. Writing the project works without it.",
                foreground=theme.TEXT_MUTED)
        elif resolved:
            suffix = "  (found automatically)" if auto else ""
            self.g4status.configure(text=f"Geant4 at {resolved}{suffix}",
                                    foreground=theme.NEUTRAL)
        else:
            self.g4status.configure(text="No Geant4Config.cmake anywhere under there.",
                                    foreground=theme.DANGER)

    def _browse_g4dir(self):
        start = self.g4dir_var.get() or os.path.expanduser("~")
        chosen = filedialog.askdirectory(
            initialdir=start, title="Select your Geant4 install folder")
        if chosen:
            self.g4dir_var.set(g4build.find_geant4_cmake_dir(chosen) or chosen)

    def _open_project_folder(self):
        if not self.last_project_dir or not os.path.isdir(self.last_project_dir):
            return
        try:
            if os.name == "nt":
                os.startfile(self.last_project_dir)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", self.last_project_dir])
            else:
                subprocess.Popen(["xdg-open", self.last_project_dir])
        except OSError as e:
            messagebox.showerror("Could not open folder", str(e))

    def _make_log(self, parent, height=14):
        """
        A log panel. Both workspaces get one, and messages go to both, so
        switching sections never hides what just happened.
        """
        box = tk.Text(parent, height=height, wrap="none", state="disabled")
        theme.style_text(box, self.fonts)
        for name, colour in (("err", theme.DANGER), ("ok", theme.NEUTRAL),
                             ("warn", theme.POSITIVE), ("cmd", theme.BEAM),
                             ("head", theme.TEXT)):
            box.tag_configure(name, foreground=colour)
        self.logs.append(box)
        return box

    def _log_write(self, text, tag=None):
        if tag is None:
            low = text.lower()
            if low.startswith("$ "):
                tag = "cmd"
            elif "error" in low or "failed" in low or low.startswith("fatal"):
                tag = "err"
            elif low.startswith("!") or "warning" in low:
                tag = "warn"
            elif "=== done" in low or "geant4 found" in low:
                tag = "ok"
        for box in self.logs:
            try:
                box.configure(state="normal")
                box.insert("end", text + "\n", tag or "")
                box.configure(state="disabled")
                box.see("end")
            except tk.TclError:
                pass

    def _set_busy(self, busy):
        self.gen_btn.configure(state="disabled" if busy else "normal")
        have = bool(self.last_project_dir)
        for btn in (self.build_btn, self.run_btn):
            btn.configure(state="disabled" if busy or not have else "normal")
        self.open_btn.configure(state="normal" if have else "disabled")
        self.cancel_btn.configure(state="normal" if busy else "disabled")

    def _collect_config(self):
        c = self.config_data
        c["project_name"] = self.project_name_var.get().strip()
        c["world"] = {
            "half_x": self.world_x.get(), "half_y": self.world_y.get(),
            "half_z": self.world_z.get(), "unit": self.world_unit_var.get(),
            "material": self.world_material_var.get(),
        }
        c["n_events"] = self.n_events_var.get()
        c["source"] = {
            "particle": self.particle_var.get().strip(),
            "energy": self.energy_var.get(),
            "energy_unit": self.energy_unit_var.get(),
            "pos": {"x": self.src_x.get(), "y": self.src_y.get(), "z": self.src_z.get()},
            "pos_unit": self.src_pos_unit_var.get(),
            "dir": {"x": self.dir_x.get(), "y": self.dir_y.get(), "z": self.dir_z.get()},
        }
        c["physics_list"] = self.physics_var.get()
        c["run_control"] = {
            "mode": self.mode_var.get(),
            "target_particle": self.target_var.get().strip(),
            "max_events": self.max_events_var.get(),
            "count_particles": [self.count_list.get(i)
                                for i in self.count_list.curselection()],
            "kill_particles": [self.kill_list.get(i)
                               for i in self.kill_list.curselection()],
        }
        return c

    def _generate(self):
        try:
            config = self._collect_config()
        except tk.TclError as e:
            messagebox.showerror("Check the numbers",
                                 f"One of the numeric fields isn't valid.\n{e}")
            return

        outdir = self.outdir_var.get().strip().strip('"').strip("'")
        if not outdir:
            messagebox.showerror("No output folder", "Choose where to write the project.")
            return
        outdir = os.path.normpath(os.path.expanduser(outdir))

        parent = os.path.dirname(outdir.rstrip(os.sep)) or outdir
        if not os.path.isdir(outdir) and not os.path.isdir(parent):
            messagebox.showerror(
                "Folder not found",
                f"{outdir}\n\nCheck the path, or use Browse to pick it.")
            return

        try:
            ok, messages = g4gen.generate_project(config, outdir)
        except PermissionError:
            messagebox.showerror(
                "Windows blocked that folder",
                f"{outdir}\n\nChoose somewhere inside your user folder.")
            return
        except OSError as e:
            messagebox.showerror("Could not write the project", f"{outdir}\n\n{e}")
            return

        self._log_write("")
        self._log_write("-" * 72)
        if not ok:
            self._log_write("Nothing written. Fix these first:", "err")
            for m in messages:
                self._log_write(f"   {m}", "err")
            return

        for m in messages:
            self._log_write(m, "ok")
        rc = config["run_control"]
        rows = [
            ("physics", config["physics_list"]),
            ("source", f'{config["source"]["particle"]} at '
                       f'{config["source"]["energy"]} {config["source"]["energy_unit"]}'),
            ("volumes", ", ".join(v["name"] for v in g4placement.described(config)) or "none"),
        ]
        customs = [m["name"] for m in config.get("custom_materials", [])]
        if customs:
            rows.append(("materials", ", ".join(customs)))
        if rc["mode"] == "until_particle":
            rows.append(("stops when", f'{rc["target_particle"]} is produced, '
                                       f'cap {rc["max_events"]} events'))
        else:
            rows.append(("stops after", f'{config["n_events"]} events'))
        if rc["count_particles"]:
            rows.append(("counting", ", ".join(rc["count_particles"])))
        if rc["kill_particles"]:
            rows.append(("killing", ", ".join(rc["kill_particles"])))
        for k, v in rows:
            self._log_write(f"   {k:<12} {v}")

        self.last_project_dir = os.path.join(outdir, config["project_name"])
        self._set_busy(False)
        if self.g4dir_var.get().strip():
            self._log_write("\nReady to compile.", "ok")
        else:
            self._log_write("\nSet the Geant4 install path above to compile from here, "
                            "or follow README.md in the project.", "warn")

    def _build_and_run(self, run_after):
        if not self.last_project_dir:
            messagebox.showinfo("Write it first", "Write the project before compiling.")
            return
        if self.runner.is_running():
            return

        cmake_dir = g4build.find_geant4_cmake_dir(self.g4dir_var.get().strip() or None)
        if not cmake_dir:
            messagebox.showerror(
                "Geant4 not found",
                "No Geant4Config.cmake under that path.\n\n"
                "Point 'Geant4 install' at the folder containing bin, lib and share.")
            return
        self.g4dir_var.set(cmake_dir)

        self._log_write("")
        self._log_write("=" * 72)
        self._log_write(("Compiling and running " if run_after else "Compiling ")
                        + os.path.basename(self.last_project_dir), "head")
        self._set_busy(True)
        self.runner.start(self.last_project_dir, self.config_data["project_name"],
                          cmake_dir, run_after=run_after)
        self._poll_runner()

    def _poll_runner(self):
        drained = 0
        try:
            while drained < 200:
                self._log_write(self.runner.output.get_nowait())
                drained += 1
        except queue.Empty:
            pass
        if self.runner.is_running() or not self.runner.output.empty():
            self._poll_job = self.after(80, self._poll_runner)
        else:
            self._set_busy(False)
            self._poll_job = None

    def _cancel_build(self):
        if self.runner.is_running():
            self._log_write("Stopping.", "warn")
            self.runner.cancel()

    def _on_close(self):
        workspace = getattr(self, "system_workspace", None)
        if workspace and workspace.is_running():
            if not messagebox.askyesno(
                    "Still running",
                    "A system simulation is still going. Stop it and quit?"):
                return
            workspace.cancel()
        if self.runner.is_running():
            if not messagebox.askyesno(
                    "Still running",
                    "A compile or simulation is still going. Stop it and quit?"):
                return
            self.runner.cancel()
        if self._poll_job is not None:
            try:
                self.after_cancel(self._poll_job)
            except tk.TclError:
                pass
        self.destroy()


def main():
    stale = check_module_versions()
    if stale:
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(
            "Files are out of step",
            "These files are older than app.py expects:\n\n  "
            + "\n  ".join(stale)
            + "\n\nDownload the matching versions and put them in the same "
              "folder as app.py, then start again.")
        root.destroy()
        return

    app = App()

    # Without a console (the .pyw launcher), an exception inside a button
    # callback would otherwise vanish silently and leave the UI stuck. Show it.
    def report(exc, val, tb):
        import traceback
        text = "".join(traceback.format_exception(exc, val, tb))
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                   "error_log.txt"), "a", encoding="utf-8") as f:
                f.write(text + "\n")
        except OSError:
            pass
        try:
            app._log_write("Internal error: " + str(val), "err")
        except Exception:
            pass
        messagebox.showerror("Something went wrong",
                             f"{type(val).__name__}: {val}\n\n"
                             "Details were written to error_log.txt next to app.py.")

    app.report_callback_exception = report
    app.mainloop()


if __name__ == "__main__":
    main()
