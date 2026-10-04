"""
The isotope, element, material, volume and layer dialogs.

Moved unchanged from app.py (track S): both programs edit bodies with them -
Radiation Tools on its Geant4 pages, Multiphysics in its geometry panel - so
they live where neither program has to import the other to reach them.
"""

import copy
import tkinter as tk
from tkinter import ttk, messagebox

import g4gen
import g4placement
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
# Custom materials and the numbers a page reads (track S, S2b: moved from the
# Geant4 project pages so Multiphysics uses the same copy)
# ---------------------------------------------------------------------------

PHYSICS_NOTES = {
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


def describe_material(m):
    parts = []
    for e in m.get("elements", []):
        if e.get("isotopes"):
            iso = " / ".join(f'{e["symbol"]}-{i["A"]} {i["abundance"]}%'
                             for i in e["isotopes"])
            parts.append(f'{e["symbol"]}x{e.get("natoms", 1)}  [{iso}]')
        else:
            parts.append(f'{e["symbol"]}x{e.get("natoms", 1)} natural')
    return "   ".join(parts)


def add_material(window, config):
    """Ask for a new custom material and keep it; True if one was added."""
    dlg = MaterialDialog(window)
    window.wait_window(dlg)
    if dlg.result:
        if dlg.result["name"] in g4gen.all_material_names(config):
            messagebox.showerror("Name already used",
                                 "A material with that name already exists.")
            return False
        config.setdefault("custom_materials", []).append(dlg.result)
        return True
    return False


def edit_material(window, config, idx, world):
    """Edit custom material `idx`; a rename reaches every volume and the
    world (`world` reads and sets the world's material). True if changed."""
    if idx is None:
        messagebox.showinfo("Nothing selected", "Select a material to edit.")
        return False
    old_name = config["custom_materials"][idx]["name"]
    dlg = MaterialDialog(window, material=config["custom_materials"][idx])
    window.wait_window(dlg)
    if dlg.result:
        new_name = dlg.result["name"]
        if new_name != old_name and new_name in g4gen.all_material_names(config):
            messagebox.showerror("Name already used",
                                 "A material with that name already exists.")
            return False
        config["custom_materials"][idx] = dlg.result
        if new_name != old_name:
            for v in g4placement.described(config):
                if v["material"] == old_name:
                    v["material"] = new_name
            if world.get() == old_name:
                world.set(new_name)
        return True
    return False


def delete_material(config, idx, world):
    """Delete custom material `idx` unless a volume or the world uses it; True if deleted."""
    if idx is None:
        messagebox.showinfo("Nothing selected", "Select a material to delete.")
        return False
    name = config["custom_materials"][idx]["name"]
    used_by = [v["name"] for v in g4placement.described(config)
               if v["material"] == name]
    if world.get() == name:
        used_by.append("World")
    if used_by:
        messagebox.showerror(
            "Material in use",
            f"{name} is used by: {', '.join(used_by)}.\n"
            "Point those at another material first.")
        return False
    del config["custom_materials"][idx]
    return True


def refuse_numbers(error):
    """What is said when a numeric field does not read as a number."""
    messagebox.showerror("Check the numbers",
                         f"One of the numeric fields isn't valid.\n{error}")


# ---------------------------------------------------------------------------
# What Multiphysics hosts so the System can set Geant4 as one of its engines
# (track S, S2b). New UI: the choices and checks are the Geant4 project pages'
# own - g4gen's lists, PHYSICS_NOTES, the helpers above and g4gen._validate.
# ---------------------------------------------------------------------------

class WorldMaterial:
    """The world's material in a configuration, read and set the way a Geant4
    project page reads and sets its world-material variable."""

    def __init__(self, config):
        self.config = config

    def get(self):
        return self.config.get("world", {}).get("material", "")

    def set(self, name):
        self.config.setdefault("world", {})["material"] = name


class CustomMaterialsDialog(tk.Toplevel):
    """The custom materials of a configuration: add, edit, delete.

    The same three helpers the Geant4 project's Materials page uses, so a
    clash, a rename and a material in use are answered the same way.
    `on_change` is called after anything changed."""

    def __init__(self, parent, config, on_change=None):
        super().__init__(parent)
        self.title("Custom materials")
        theme.style_dialog(self)
        self.config_data = config
        self.world = WorldMaterial(config)
        self.on_change = on_change
        self.grab_set()

        page = ttk.Frame(self, style="Page.TFrame")
        page.pack(fill="both", expand=True, padx=16, pady=14)
        ttk.Label(page, text="Built-in NIST materials are always available. Define "
                             "one here when a body needs specific isotope "
                             "abundances and holds no mixture.",
                  style="Muted.TLabel", wraplength=640, justify="left").pack(
            anchor="w", pady=(0, 10))

        cols = ("name", "density", "composition")
        self.mat_tree = ttk.Treeview(page, columns=cols, show="headings", height=9)
        for col, w in (("name", 160), ("density", 100), ("composition", 380)):
            self.mat_tree.heading(col, text=col.upper())
            self.mat_tree.column(col, width=w, anchor="w")
        self.mat_tree.pack(fill="both", expand=True)

        btns = ttk.Frame(page, style="Page.TFrame")
        btns.pack(fill="x", pady=(12, 0))
        ttk.Button(btns, text="Add material", style="Accent.TButton",
                   command=self._add).pack(side="left")
        ttk.Button(btns, text="Edit", command=self._edit).pack(side="left", padx=8)
        ttk.Button(btns, text="Delete", command=self._delete).pack(side="left")
        ttk.Button(btns, text="Close", command=self.destroy).pack(side="right")
        self._refresh()

    def _selected(self):
        sel = self.mat_tree.selection()
        return int(sel[0]) if sel else None

    def _changed(self):
        self._refresh()
        if self.on_change:
            self.on_change()

    def _grab_back(self):
        # The form a button opens takes the grab, and Tk drops it entirely when
        # that form closes; without taking it back, the main window takes
        # clicks while this list is still open (track S, review 1, S4).
        if self.winfo_exists():
            self.grab_set()

    def _add(self):
        try:
            if add_material(self, self.config_data):
                self._changed()
        finally:
            self._grab_back()

    def _edit(self):
        try:
            if edit_material(self, self.config_data, self._selected(), self.world):
                self._changed()
        finally:
            self._grab_back()

    def _delete(self):
        try:
            if delete_material(self.config_data, self._selected(), self.world):
                self._changed()
        finally:
            self._grab_back()

    def _refresh(self):
        self.mat_tree.delete(*self.mat_tree.get_children())
        for idx, m in enumerate(self.config_data.get("custom_materials", [])):
            self.mat_tree.insert("", "end", iid=str(idx),
                                 values=(m["name"], f'{m["density"]} g/cm3',
                                         describe_material(m)))


class Geant4SettingsDialog(tk.Toplevel):
    """What Geant4 is handed when a study uses it as an engine and the Geant4
    project pages are not there to set it: the physics list, the world, the
    particle the beam fires, the beam's start and direction, and the particles
    killed on creation.

    It writes the keys the project pages write (`world`, `physics_list`,
    `source.particle`, `source.pos`, `source.pos_unit`, `source.dir`,
    `run_control.kill_particles`), in the same shapes, and nothing else. The
    particle is offered from the Source page's own list, and typed as there.
    Save refuses what g4gen._validate refuses that the configuration did not
    already have; Cancel changes nothing. `result` is True after a save."""

    def __init__(self, parent, config):
        super().__init__(parent)
        self.title("Geant4 settings")
        self.resizable(False, False)
        theme.style_dialog(self)
        self.config_data = config
        self.result = None
        # A key this configuration lacks is shown, and saved, as the default
        # configuration has it, and is named so: a Save must not write an
        # empty list or a zero direction without a word (track S, review 1, S3).
        self.filled = []
        defaults = g4gen.default_config()

        def given(path):
            here, there = config, defaults
            for part in path.split("."):
                there = there[part]
                here = here.get(part) if isinstance(here, dict) else None
            if here is None:
                self.filled.append(path)
                return copy.deepcopy(there)
            return here

        self.grab_set()
        fonts = getattr(parent.winfo_toplevel(), "fonts", None)

        page = ttk.Frame(self, style="Page.TFrame")
        page.pack(fill="both", expand=True, padx=18, pady=14)
        intro = ttk.Label(page, text="What Geant4 is handed when this study uses it. "
                                     "Kept with the study.",
                          style="Muted.TLabel", justify="left")
        intro.grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 6))

        # Physics list
        ttk.Label(page, text="PHYSICS LIST", style="Field.TLabel").grid(
            row=1, column=0, sticky="w", pady=(10, 2))
        self.physics_var = tk.StringVar(value=given("physics_list"))
        physics = ttk.Combobox(page, textvariable=self.physics_var, state="readonly",
                               values=g4gen.PHYSICS_LISTS, width=18)
        physics.grid(row=1, column=1, sticky="w", padx=(16, 0), pady=(10, 2))
        self.physics_note = ttk.Label(page, text="", style="Muted.TLabel")
        self.physics_note.grid(row=1, column=2, sticky="w", padx=(14, 0), pady=(10, 2))
        physics.bind("<<ComboboxSelected>>", lambda e: self._note_physics())
        self._note_physics()

        # The world
        ttk.Label(page, text="WORLD HALF-SIZE", style="Field.TLabel").grid(
            row=2, column=0, sticky="w", pady=(14, 2))
        wf = ttk.Frame(page, style="Page.TFrame")
        wf.grid(row=2, column=1, columnspan=2, sticky="w", padx=(16, 0), pady=(14, 2))
        self.world = [tk.DoubleVar(value=given(f"world.{k}"))
                      for k in ("half_x", "half_y", "half_z")]
        self._triple(wf, self.world)
        self.world_unit_var = tk.StringVar(value=given("world.unit"))
        ttk.Combobox(wf, textvariable=self.world_unit_var, values=UNITS_LENGTH,
                     state="readonly", width=4).pack(side="left")
        ttk.Label(page, text="WORLD MATERIAL", style="Field.TLabel").grid(
            row=3, column=0, sticky="w", pady=(14, 2))
        self.world_material_var = tk.StringVar(value=given("world.material"))
        ttk.Combobox(page, textvariable=self.world_material_var,
                     values=g4gen.all_material_names(config), width=28).grid(
            row=3, column=1, columnspan=2, sticky="w", padx=(16, 0), pady=(14, 2))

        # The beam: what it fires (track S, review 1, S1 - the Source page set
        # it before the split, and nothing in Multiphysics did), from where,
        # and which way.
        ttk.Label(page, text="PARTICLE", style="Field.TLabel").grid(
            row=4, column=0, sticky="w", pady=(14, 2))
        self.particle_var = tk.StringVar(value=given("source.particle"))
        ttk.Combobox(page, textvariable=self.particle_var,
                     values=g4gen.COMMON_PARTICLES, width=16).grid(
            row=4, column=1, columnspan=2, sticky="w", padx=(16, 0), pady=(14, 2))
        ttk.Label(page, text="BEAM STARTS AT", style="Field.TLabel").grid(
            row=5, column=0, sticky="w", pady=(14, 2))
        pf = ttk.Frame(page, style="Page.TFrame")
        pf.grid(row=5, column=1, columnspan=2, sticky="w", padx=(16, 0), pady=(14, 2))
        self.pos = [tk.DoubleVar(value=given(f"source.pos.{k}")) for k in ("x", "y", "z")]
        self._triple(pf, self.pos)
        self.pos_unit_var = tk.StringVar(value=given("source.pos_unit"))
        ttk.Combobox(pf, textvariable=self.pos_unit_var, values=UNITS_LENGTH,
                     state="readonly", width=4).pack(side="left")
        ttk.Label(page, text="BEAM DIRECTION", style="Field.TLabel").grid(
            row=6, column=0, sticky="w", pady=(14, 2))
        df = ttk.Frame(page, style="Page.TFrame")
        df.grid(row=6, column=1, columnspan=2, sticky="w", padx=(16, 0), pady=(14, 2))
        self.dir = [tk.DoubleVar(value=given(f"source.dir.{k}")) for k in ("x", "y", "z")]
        self._triple(df, self.dir)
        ttk.Label(df, text="A vector, normalised for you",
                  style="Muted.TLabel").pack(side="left", padx=(4, 0))

        # Killed particles
        ttk.Label(page, text="KILL THESE", style="Field.TLabel").grid(
            row=7, column=0, sticky="nw", pady=(14, 2))
        kf = ttk.Frame(page, style="Page.TFrame")
        kf.grid(row=7, column=1, columnspan=2, sticky="w", padx=(16, 0), pady=(14, 2))
        self.kill_list = tk.Listbox(kf, selectmode="multiple", height=7, width=18,
                                    exportselection=False)
        if fonts is not None:
            self.kill_list.configure(font=fonts.data)
        theme.style_listbox(self.kill_list)
        self.kill_list.pack(side="left")
        # A killed particle the list does not offer is shown after it and
        # kept unless it is unticked; the order the study gave is kept.
        self._killed = list(given("run_control.kill_particles"))
        offered = list(g4gen.TRACKABLE_PARTICLES) + [
            p for p in self._killed if p not in g4gen.TRACKABLE_PARTICLES]
        for i, p in enumerate(offered):
            self.kill_list.insert("end", p)
            if p in self._killed:
                self.kill_list.selection_set(i)
        ttk.Label(kf, text="Discarded on creation. Changes your results",
                  style="Muted.TLabel").pack(side="left", anchor="n", padx=(12, 0))

        if self.filled:
            intro.configure(text=intro.cget("text") + "\nNot in this study, so taken "
                            "from the defaults: " + ", ".join(self.filled_labels()) + ".")

        btns = ttk.Frame(page, style="Page.TFrame")
        btns.grid(row=8, column=0, columnspan=3, sticky="e", pady=(18, 0))
        ttk.Button(btns, text="Cancel", command=self.destroy).pack(side="left", padx=6)
        ttk.Button(btns, text="Save", style="Accent.TButton",
                   command=self._on_save).pack(side="left")

    @staticmethod
    def _triple(parent, variables):
        for label, var in zip(("X", "Y", "Z"), variables):
            ttk.Label(parent, text=label, style="Muted.TLabel").pack(side="left", padx=(0, 3))
            ttk.Entry(parent, textvariable=var, width=7,
                      style="Data.TEntry").pack(side="left", padx=(0, 10))

    def _note_physics(self):
        self.physics_note.configure(text=PHYSICS_NOTES.get(self.physics_var.get(), ""))

    FILLED_LABELS = (("physics_list", "physics list"), ("world.", "world"),
                     ("source.particle", "particle"), ("source.pos", "beam start"),
                     ("source.dir", "beam direction"),
                     ("run_control.kill_particles", "kill list"))

    def filled_labels(self):
        """What was taken from the defaults, in words, each once."""
        out = []
        for path in self.filled:
            label = next(w for prefix, w in self.FILLED_LABELS if path.startswith(prefix))
            if label not in out:
                out.append(label)
        return out

    def settings(self):
        """The configuration with this dialog's values written in, as a copy;
        raises tk.TclError where a number does not read as one."""
        c = copy.deepcopy(self.config_data)
        hx, hy, hz = (v.get() for v in self.world)
        c["world"] = {"half_x": hx, "half_y": hy, "half_z": hz,
                      "unit": self.world_unit_var.get(),
                      "material": self.world_material_var.get()}
        c["physics_list"] = self.physics_var.get()
        source = c.setdefault("source", {})
        source["particle"] = self.particle_var.get().strip()
        source["pos"] = dict(zip(("x", "y", "z"), (v.get() for v in self.pos)))
        source["pos_unit"] = self.pos_unit_var.get()
        source["dir"] = dict(zip(("x", "y", "z"), (v.get() for v in self.dir)))
        ticked = {self.kill_list.get(i) for i in self.kill_list.curselection()}
        c.setdefault("run_control", {})["kill_particles"] = (
            [p for p in self._killed if p in ticked]
            + [p for p in self.kill_list.get(0, "end") if p in ticked and p not in self._killed])
        return c

    def _on_save(self):
        try:
            candidate = self.settings()
        except tk.TclError as e:
            refuse_numbers(e)
            return
        # What g4gen._validate lets through and the run would not take: an
        # empty physics list (main.cc's G4PhysListFactory returns nothing) and
        # a beam with no direction (track S, review 1, S3).
        named = []
        if not candidate["physics_list"]:
            named.append("Choose a physics list.")
        if not any(candidate["source"]["dir"].values()):
            named.append("The beam direction is 0 0 0: give it a direction.")
        already = set(g4gen._validate(self.config_data, writes=False))
        new = named + [e for e in g4gen._validate(candidate, writes=False)
                       if e not in already]
        if new:
            messagebox.showerror("Geant4 settings",
                                 "Nothing changed. Fix these first:\n\n  "
                                 + "\n  ".join(new), parent=self)
            return
        for key in ("world", "physics_list", "source", "run_control"):
            self.config_data[key] = candidate[key]
        self.result = True
        self.destroy()
