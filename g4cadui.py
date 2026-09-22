"""
g4cadui.py - bringing a CAD part in, and giving names to its faces.

Roadmap stage 6. `g4cad` is the contract: a part is a STEP or BREP file, and a
name on one of its faces is kept by what the face is. This is the window onto
it, and it holds no rule of its own - every handler here calls `g4cad.Naming`
or `g4cad.describe`, so what a person can do by pointing is exactly what a
script can do by calling, and the tests drive these handlers, not a copy.

    PartDialog      choose the file, see what OpenCASCADE found in it - its
                    size in millimetres first, because a wrong unit is a factor
                    of a thousand and a number on this page is the cheapest
                    place to catch it - and place the body
    FacePainter     name its faces: from the list of faces, or by pointing at
                    the part. Everything can be done from the list alone; the
                    picture is the faster way, not the only one
    PartView        the part's outside, each face in the colour of its name
    CombineDialog   a body made of two others - one cut out of the other, the
                    two fused, or what they have in common - by OpenCASCADE,
                    with its size on the page before it is made

A face that answers to another name and is given a new one is *moved*, and the
line under the picture says so. A name left with no face is refused when the
names are used, not dropped behind the person's back.
"""

import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import g4cad
import g4viewui
import g4viz
import theme

MODULE_VERSION = 1

# A face nobody has named, and the face under the pointer's name while another
# is being given: both quieter than any name's own colour.
UNNAMED = "#C9C4B6"


def _shade(colour, light):
    """`colour` lit from one side: a part drawn flat has no shape to point at."""
    return g4viz.mix(colour, "#2B2E33", 0.42 * (1.0 - max(0.0, min(1.0, light))))


class PartView(g4viewui._Plot):
    """A part's outside, each face in the colour of the name it answers to.

    Drag to turn it; a click that did not drag is a pick, and the face under it
    is Tk's to find - every triangle is a canvas item tagged with its face.

    No double-click here. The other views reset on one, but two quick clicks on
    one face are give-then-take-out, and Tk hands the second of them to a
    double-click binding instead of to the press: the pick was swallowed. The
    painter has a button for the view.
    """

    def __init__(self, parent, fonts, on_pick=None, **kw):
        super().__init__(parent, fonts, **kw)
        self.surface = None
        self.naming = None
        self.current = None
        self.on_pick = on_pick
        self.azimuth, self.elevation = 35.0, 22.0
        self._drag = None
        self._lit = None
        self.bind("<ButtonPress-1>", self._grab)
        self.bind("<B1-Motion>", self._turn)
        self.bind("<ButtonRelease-1>", self._release)

    def show(self, surface, naming, current=None):
        self.surface, self.naming, self.current = surface, naming, current
        self._lit = None
        self.redraw()

    def set_current(self, name):
        self.current = name
        self.redraw()

    def reset_view(self):
        self.azimuth, self.elevation = 35.0, 22.0
        self.redraw()

    # -- turning and picking -------------------------------------------------
    def _grab(self, event):
        self._drag = (event.x, event.y, self.azimuth, self.elevation, False)

    def _turn(self, event):
        if not self._drag:
            return
        x0, y0, azimuth, elevation, _moved = self._drag
        if abs(event.x - x0) + abs(event.y - y0) < 4:
            return
        self._drag = (x0, y0, azimuth, elevation, True)
        self.azimuth = (azimuth + (event.x - x0) * 0.6) % 360
        self.elevation = max(-85.0, min(85.0, elevation - (event.y - y0) * 0.5))
        self.redraw()

    def _release(self, event):
        drag, self._drag = self._drag, None
        if drag is None or drag[4]:
            return
        face = self.face_at(event.x, event.y)
        if face is not None and self.on_pick is not None:
            self.on_pick(face)

    def face_at(self, x, y):
        """The face drawn at a canvas point, or None: the topmost item there."""
        for item in reversed(self.find_overlapping(x, y, x, y)):
            for tag in self.gettags(item):
                if tag.startswith("face:"):
                    return int(tag[5:])
        return None

    def centre_of(self, face):
        """A canvas point inside the largest drawn piece of a face, or None."""
        best, where = 0.0, None
        for item in self.find_withtag(f"face:{face}"):
            x1, y1, x2, y2, x3, y3 = self.coords(item)
            area = abs((x2 - x1) * (y3 - y1) - (x3 - x1) * (y2 - y1))
            point = ((x1 + x2 + x3) / 3.0, (y1 + y2 + y3) / 3.0)
            if area > best and self.face_at(*point) == face:
                best, where = area, point
        return where

    # -- drawing ---------------------------------------------------------------
    def colour_of(self, face):
        name = self.naming.owner(face) if self.naming is not None else None
        if name is None:
            return UNNAMED
        colour = g4viz.series_colour(list(self.naming.names).index(name))
        return colour if name == self.current or self.current is None \
            else g4viz.mix(colour, UNNAMED, 0.45)

    def _light(self):
        """How much each triangle faces the light: fixed in the part's frame."""
        if self._lit is None:
            points = self.surface["points"]
            lit = []
            for a, b, c in self.surface["triangles"]:
                p, q, r = points[a], points[b], points[c]
                u = [q[k] - p[k] for k in (0, 1, 2)]
                v = [r[k] - p[k] for k in (0, 1, 2)]
                n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2],
                     u[0] * v[1] - u[1] * v[0])
                length = (n[0] ** 2 + n[1] ** 2 + n[2] ** 2) ** 0.5 or 1.0
                lit.append(0.5 + 0.5 * (0.35 * n[0] - 0.45 * n[1] + 0.82 * n[2])
                           / length)
            self._lit = lit
        return self._lit

    def redraw(self):
        self.delete("all")
        width, height = self.winfo_width(), self.winfo_height()
        if width < 80 or height < 80:
            return
        if self.surface is None:
            self.nothing("no part to show")
            return
        shapes = g4viz.part_shell(self.surface["points"],
                                  self.surface["triangles"], self.azimuth,
                                  self.elevation, self.surface["outward"])
        if not shapes:
            self.nothing("nothing to draw at this angle")
            return
        left, right, top, bottom = 12, width - 12, 30, height - 12
        xs = [p[0] for flat, _i, _d in shapes for p in flat]
        ys = [p[1] for flat, _i, _d in shapes for p in flat]
        extent_x = (max(xs) - min(xs)) or 1e-9
        extent_y = (max(ys) - min(ys)) or 1e-9
        scale = min((right - left) / extent_x, (bottom - top) / extent_y) * 0.92
        origin_x = (left + right) / 2 - scale * (min(xs) + extent_x / 2)
        origin_y = (top + bottom) / 2 - scale * (min(ys) + extent_y / 2)
        lit, owner = self._light(), self.surface["face"]
        colours = {}
        for flat, index, _depth in shapes:
            face = owner[index]
            if face not in colours:
                colours[face] = self.colour_of(face)
            colour = _shade(colours[face], lit[index])
            points = []
            for px, py in flat:
                points += [origin_x + scale * px, origin_y + scale * py]
            self.create_polygon(*points, fill=colour, outline=colour, width=1,
                                tags=(f"face:{face}",))
        note = f"{len(self.surface['faces'])} faces · drag to turn"
        if not self.surface["outward"]:
            note += " · far side shown: the surface did not close as expected"
        self.create_text(12, 12, anchor="nw", text=note,
                         fill=theme.TEXT_MUTED, font=self.fonts.data_sm)


def _face_text(index, sig):
    x, y, z = (c * 1e3 for c in sig["centre"])
    return (str(index + 1), sig["type"].lower(), f"{sig['area'] * 1e6:.4g}",
            f"{x:.4g}, {y:.4g}, {z:.4g}")


class FacePainter(tk.Toplevel):
    """Give names to a part's faces - from the list, or by pointing."""

    def __init__(self, parent, volume, fonts=None):
        super().__init__(parent)
        self.title(f"Faces of {volume.get('name', 'the part')}")
        theme.style_dialog(self)
        self.result = None
        self.volume = volume
        label = volume.get("name", "the part")
        self.fonts = fonts or theme.Fonts(self)
        self.surface = g4cad.surface(volume.get("params") or {}, label)
        self.naming = g4cad.Naming(self.surface["faces"],
                                   (volume.get("params") or {}).get("faces"),
                                   self.surface["size"], label)
        self.grab_set()

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True, padx=12, pady=(12, 0))
        left = ttk.Frame(body)
        left.pack(side="left", fill="y")

        ttk.Label(left, text="Names", style="Heading.TLabel").pack(anchor="w")
        ttk.Label(left, text="What a boundary condition is stated on. Call a "
                             "face what it is for - inlet, bolted, hot.",
                  style="Muted.TLabel", wraplength=300,
                  justify="left").pack(anchor="w")
        self.names_box = tk.Listbox(left, height=6, exportselection=False,
                                    activestyle="none", width=34)
        self.names_box.pack(fill="x", pady=(4, 2))
        self.names_box.bind("<<ListboxSelect>>", lambda e: self._name_chosen())
        row = ttk.Frame(left)
        row.pack(fill="x")
        self.name_var = tk.StringVar()
        entry = ttk.Entry(row, textvariable=self.name_var, width=16)
        entry.pack(side="left")
        entry.bind("<Return>", lambda e: self._add_name())
        ttk.Button(row, text="Add", style="Small.TButton",
                   command=self._add_name).pack(side="left", padx=(6, 0))
        ttk.Button(row, text="Rename", style="Small.TButton",
                   command=self._rename).pack(side="left", padx=(4, 0))
        ttk.Button(row, text="Remove", style="Small.TButton",
                   command=self._remove_name).pack(side="left", padx=(4, 0))

        ttk.Label(left, text="Faces", style="Heading.TLabel").pack(
            anchor="w", pady=(12, 0))
        columns = ("kind", "area", "centre", "name")
        self.faces_tree = ttk.Treeview(left, columns=columns,
                                       show="tree headings", height=11,
                                       selectmode="extended")
        self.faces_tree.heading("#0", text="#")
        self.faces_tree.column("#0", width=34, anchor="e")
        for key, title, width, anchor in (
                ("kind", "SURFACE", 70, "w"), ("area", "MM2", 62, "e"),
                ("centre", "CENTRE, MM", 118, "w"), ("name", "NAME", 80, "w")):
            self.faces_tree.heading(key, text=title)
            self.faces_tree.column(key, width=width, anchor=anchor)
        self.faces_tree.pack(fill="both", expand=True, pady=(4, 2))
        row = ttk.Frame(left)
        row.pack(fill="x")
        ttk.Button(row, text="Give to the selected name", style="Small.TButton",
                   command=self._give_selected).pack(side="left")
        ttk.Button(row, text="Take out", style="Small.TButton",
                   command=self._take_selected).pack(side="left", padx=(6, 0))

        right = ttk.Frame(body)
        right.pack(side="left", fill="both", expand=True, padx=(14, 0))
        self.view = PartView(right, self.fonts, on_pick=self._picked,
                             width=520, height=440)
        self.view.pack(fill="both", expand=True)
        under = ttk.Frame(right)
        under.pack(fill="x", pady=(4, 0))
        ttk.Label(under, text="Click a face to give it to the selected name; "
                              "click it again to take it out.",
                  style="Muted.TLabel").pack(side="left")
        ttk.Button(under, text="Reset view", style="Small.TButton",
                   command=self.view.reset_view).pack(side="right")

        self.status = ttk.Label(self, text="", style="Muted.TLabel",
                                wraplength=860, justify="left")
        self.status.pack(anchor="w", padx=12, pady=(8, 0))
        buttons = ttk.Frame(self)
        buttons.pack(pady=12)
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(
            side="left", padx=6)
        ttk.Button(buttons, text="Use these names", style="Accent.TButton",
                   command=self._save).pack(side="left", padx=6)

        self._refresh()
        self.view.show(self.surface, self.naming, self.current())
        if self.naming.refused:
            self._say("Set aside, because the part is not the one they were "
                      "given on: " + " ".join(self.naming.refused.values()),
                      theme.DANGER)
        else:
            self._say("A face nobody names is insulated and cannot be held.")

    # -- what is selected ------------------------------------------------------
    def current(self):
        chosen = self.names_box.curselection()
        names = list(self.naming.names)
        return names[chosen[0]] if chosen and chosen[0] < len(names) else None

    def _select_name(self, name):
        names = list(self.naming.names)
        self.names_box.selection_clear(0, "end")
        if name in names:
            self.names_box.selection_set(names.index(name))

    def _selected_faces(self):
        return [int(item) for item in self.faces_tree.selection()]

    def _say(self, text, colour=None):
        self.status.configure(text=text, foreground=colour or theme.TEXT_MUTED)

    def _refresh(self, keep=None):
        keep = keep if keep is not None else self.current()
        self.names_box.delete(0, "end")
        for index, (name, members) in enumerate(self.naming.names.items()):
            count = len(members)
            self.names_box.insert(
                "end", f"{name}   ({count} face{'' if count == 1 else 's'})")
            # In the colour its faces are drawn in, so the list is the legend.
            self.names_box.itemconfig(
                index, foreground=g4viz.series_colour(index),
                selectforeground=theme.ON_ACCENT)
        self._select_name(keep)
        chosen = self.faces_tree.selection()
        self.faces_tree.delete(*self.faces_tree.get_children())
        for index, sig in enumerate(self.surface["faces"]):
            number, kind, area, centre = _face_text(index, sig)
            self.faces_tree.insert("", "end", iid=str(index), text=number,
                                   values=(kind, area, centre,
                                           self.naming.owner(index) or ""))
        kept = [item for item in chosen if self.faces_tree.exists(item)]
        if kept:
            self.faces_tree.selection_set(kept)
        self.view.set_current(self.current())

    def _name_chosen(self):
        self.view.set_current(self.current())

    # -- the handlers ------------------------------------------------------------
    def _add_name(self):
        try:
            name = self.naming.add(self.name_var.get())
        except g4cad.CadError as error:
            self._say(str(error), theme.DANGER)
            return
        self.name_var.set("")
        self._refresh(keep=name)
        self._say(f"{name!r} added. Give it faces from the list, or click them "
                  f"on the part.")

    def _rename(self):
        old = self.current()
        if old is None:
            self._say("Select the name to rename, and type the new one.",
                      theme.DANGER)
            return
        try:
            new = self.naming.rename(old, self.name_var.get())
        except g4cad.CadError as error:
            self._say(str(error), theme.DANGER)
            return
        self.name_var.set("")
        self._refresh(keep=new)
        self._say(f"{old!r} is now {new!r}. A boundary condition stated on "
                  f"{old!r} has to be stated again on {new!r}.")

    def _remove_name(self):
        name = self.current()
        if name is None:
            self._say("Select the name to remove.", theme.DANGER)
            return
        self.naming.remove(name)
        self._refresh(keep="")
        self._say(f"{name!r} removed; its faces have no name now.")

    def _give_selected(self):
        name, faces = self.current(), self._selected_faces()
        if name is None or not faces:
            self._say("Select a name above and one or more faces in the list.",
                      theme.DANGER)
            return
        said = [self.naming.give(face, name) for face in faces]
        self._refresh()
        self._say(" ".join(said))

    def _take_selected(self):
        faces = self._selected_faces()
        if not faces:
            self._say("Select the faces to take out of their names.",
                      theme.DANGER)
            return
        said = [self.naming.take(face) for face in faces]
        self._refresh()
        self._say(" ".join(said))

    def _picked(self, face):
        """A click on the part: the face goes to the selected name, or out."""
        name = self.current()
        if name is None:
            self._say("Select or add a name first; then a click gives the "
                      "face to it.", theme.DANGER)
            return
        said = self.naming.toggle(face, name)
        self._refresh()
        if self.faces_tree.exists(str(face)):
            self.faces_tree.selection_set(str(face))
            self.faces_tree.see(str(face))
        self._say(said)

    def _save(self):
        try:
            self.result = self.naming.record()
        except g4cad.CadError as error:
            self._say(str(error), theme.DANGER)
            return
        # For whoever holds a condition on one of these faces by its old word.
        self.renamed = {was: now for was, now in self.naming.renamed.items()
                        if was != now and now in self.result}
        self.destroy()


class PartDialog(tk.Toplevel):
    """Bring a body in from a STEP or BREP file."""

    def __init__(self, parent, existing_names):
        super().__init__(parent)
        self.title("Import a CAD part")
        self.resizable(False, False)
        theme.style_dialog(self)
        self.result = None
        self.source = ""
        self.existing = list(existing_names)
        self.record = None
        self.found = []
        self.bodies = []            # [(name in the file, record, faces)]
        self.shared = []            # the faces two of them share
        self.interfaces = []        # what `_import` makes of `shared`
        self.grab_set()

        ttk.Label(self, text="STEP or BREP file", style="Heading.TLabel").grid(
            row=0, column=0, columnspan=3, sticky="w", padx=12, pady=(12, 2))
        ttk.Label(self,
                  text="Any CAD system writes STEP (File -> Save As -> STEP). "
                       "OpenCASCADE reads it as the solid it is - its faces "
                       "stay faces, so a boundary condition can be put on one. "
                       "A file of several solids comes in as several bodies, "
                       "and the faces they share are named once.",
                  style="Muted.TLabel", wraplength=470, justify="left").grid(
            row=1, column=0, columnspan=3, sticky="w", padx=12)
        self.path_var = tk.StringVar()
        picker = ttk.Frame(self)
        picker.grid(row=2, column=0, columnspan=3, sticky="we", padx=12,
                    pady=(8, 4))
        ttk.Entry(picker, textvariable=self.path_var, width=48).pack(
            side="left", fill="x", expand=True)
        ttk.Button(picker, text="Browse", style="Small.TButton",
                   command=self._browse).pack(side="left", padx=(6, 0))

        fields = ttk.Frame(self)
        fields.grid(row=3, column=0, columnspan=3, sticky="w", padx=12)
        self.name_var = tk.StringVar()
        self.unit_var = tk.StringVar(value="mm")
        self.mother_var = tk.StringVar(value="World")
        ttk.Label(fields, text="Name").grid(row=0, column=0, sticky="e", pady=3)
        ttk.Entry(fields, textvariable=self.name_var, width=20).grid(
            row=0, column=1, sticky="w", padx=8)
        ttk.Label(fields, text="BREP units").grid(row=0, column=2, sticky="e",
                                                  padx=(12, 0))
        self.unit_box = ttk.Combobox(fields, textvariable=self.unit_var,
                                     width=6, state="disabled",
                                     values=list(g4cad.UNIT_M))
        self.unit_box.grid(row=0, column=3, sticky="w", padx=8)
        self.unit_box.bind("<<ComboboxSelected>>", lambda e: self._reload())
        ttk.Label(fields, text="Parent").grid(row=1, column=0, sticky="e",
                                              pady=3)
        ttk.Combobox(fields, textvariable=self.mother_var, width=17,
                     values=["World"] + self.existing).grid(
            row=1, column=1, sticky="w", padx=8)

        place = ttk.Frame(self)
        place.grid(row=4, column=0, columnspan=3, sticky="w", padx=12,
                   pady=(8, 0))
        ttk.Label(place, text="Its origin goes at").grid(row=0, column=0,
                                                         sticky="e")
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
        # Turned about its own origin before it goes there (stage 6b). An
        # angle of 0 writes no turn: nobody has said one.
        ttk.Label(place, text="turned by").grid(row=1, column=0, sticky="e",
                                                pady=(6, 0))
        self.turn_var = tk.StringVar(value="0")
        ttk.Entry(place, textvariable=self.turn_var, width=7,
                  style="Data.TEntry").grid(row=1, column=2, sticky="w",
                                            pady=(6, 0))
        ttk.Label(place, text="degrees about").grid(row=1, column=3,
                                                    columnspan=2, sticky="w",
                                                    padx=(6, 0), pady=(6, 0))
        self.axis_vars = []
        for index, value in enumerate(("0", "0", "1")):
            var = tk.StringVar(value=value)
            self.axis_vars.append(var)
            ttk.Entry(place, textvariable=var, width=4,
                      style="Data.TEntry").grid(row=1, column=5 + index,
                                                sticky="w", padx=(2, 0),
                                                pady=(6, 0))

        self.report = ttk.Label(self, text="Pick a file to see what is in it.",
                                style="Muted.TLabel", wraplength=470,
                                justify="left")
        self.report.grid(row=5, column=0, columnspan=3, sticky="w", padx=12,
                         pady=(12, 0))
        buttons = ttk.Frame(self)
        buttons.grid(row=6, column=0, columnspan=3, pady=12)
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(
            side="left", padx=6)
        self.ok_button = ttk.Button(buttons, text="Import",
                                    style="Accent.TButton",
                                    command=self._import, state="disabled")
        self.ok_button.pack(side="left", padx=6)

    # -- loading -----------------------------------------------------------------
    def _browse(self):
        path = filedialog.askopenfilename(
            title="Choose a STEP or BREP file", parent=self,
            filetypes=[("CAD parts", "*.step *.stp *.brep *.brp"),
                       ("All files", "*.*")])
        if path:
            self.path_var.set(path)
            self._reload()

    def _unitless(self):
        return os.path.splitext(self.path_var.get().strip())[1].lower() \
            in g4cad.UNITLESS

    def _reload(self):
        path = self.path_var.get().strip()
        if not path:
            return
        self.unit_box.configure(state="readonly" if self._unitless()
                                else "disabled")
        try:
            self.bodies, self.shared = g4cad.describe_all(
                path, unit=self.unit_var.get() if self._unitless() else None)
            _said, self.record, self.found = self.bodies[0]
        except g4cad.CadError as error:
            self.record, self.found, self.source = None, [], ""
            self.bodies, self.shared = [], []
            self.ok_button.configure(state="disabled")
            self.report.configure(text=str(error), foreground=theme.DANGER)
            return
        self.source = path
        if not self.name_var.get().strip():
            self.name_var.set(_safe_name(
                os.path.splitext(os.path.basename(path))[0]))
        self.ok_button.configure(state="normal")
        self.report.configure(text=self.summary(), foreground=theme.NEUTRAL)

    def summary(self):
        """What was found, its size first: a wrong unit is a factor on this line."""
        if len(self.bodies) > 1:
            return self._summary_of_several()
        box = self.record["box_m"]
        size = " x ".join(f"{(box[i + 3] - box[i]) * 1e3:.4g}" for i in range(3))
        kinds = {}
        for _tag, sig in self.found:
            kinds[sig["type"].lower()] = kinds.get(sig["type"].lower(), 0) + 1
        said = (f"the file declares {self.record['declared_unit']}s"
                if self.record.get("declared_unit")
                else f"taken as {self.record.get('unit')}, which you stated"
                if self.record.get("unit") else "the file declares no unit")
        return (f"{size} mm - {said}. Check that against the drawing.\n"
                f"One solid, {self.record['volume_m3'] * 1e6:.4g} cm3, "
                f"{len(self.found)} faces: "
                + ", ".join(f"{count} {kind}" for kind, count
                            in sorted(kinds.items()))
                + ".\nNo face has a name yet. Import it, then Name faces.")

    def names(self):
        """What each solid will be called: its name in the file where it has
        one, else the dialog's name and its place in the file."""
        stem = _safe_name(self.name_var.get().strip())
        if len(self.bodies) == 1:
            return [stem]
        return [_safe_name(said) or f"{stem}_{index}"
                for index, (said, _r, _f) in enumerate(self.bodies, start=1)]

    def _summary_of_several(self):
        low = [min(r["box_m"][k] for _n, r, _f in self.bodies) for k in range(3)]
        high = [max(r["box_m"][k + 3] for _n, r, _f in self.bodies)
                for k in range(3)]
        size = " x ".join(f"{(high[k] - low[k]) * 1e3:.4g}" for k in range(3))
        unit = self.record.get("declared_unit")
        said = (f"the file declares {unit}s" if unit else
                f"taken as {self.record.get('unit')}, which you stated")
        names = self.names()
        lines = [f"{size} mm over all - {said}. Check that against the drawing.",
                 f"{len(self.bodies)} solids, each a body: " + ", ".join(
                     f"{name} {record['volume_m3'] * 1e6:.4g} cm3"
                     for name, (_s, record, _f) in zip(names, self.bodies))]
        for entry in self.shared:
            i, j = entry["between"]
            area = sum(sig["area"] for sig in entry["faces"]) * 1e6
            lines.append(f"{g4cad.interface_name(names[i], names[j])}: the "
                         f"face they share, {area:.4g} mm2, named once and on "
                         f"both.")
        if not self.shared:
            lines.append("No two of them share a face: they do not touch.")
        return "\n".join(lines)

    def _import_several(self):
        names = self.names()
        taken = [name for name in names if name in self.existing or not name]
        if taken or len(set(names)) != len(names):
            messagebox.showerror(
                "Import", "The bodies would be called " + ", ".join(names)
                + ", and a name is missing, repeated or already used. Change the "
                  "name above, which names the ones the file does not.",
                parent=self)
            return
        try:
            position = {axis: float(var.get())
                        for axis, var in zip("xyz", self.pos_vars)}
            turn = self._turn()
        except ValueError as error:
            messagebox.showerror("Import", str(error) or "The position has to "
                                 "be numbers.", parent=self)
            return
        # The solids of one file move together - one place, one turn - since
        # the face they share is where the file puts them (stage 6b).
        self.result = [dict({
            "name": name, "shape": "cad", "unit": "m", "params": dict(record),
            "material": "G4_Fe", "mother": self.mother_var.get() or "World",
            "pos": position, "pos_unit": self.pos_unit_var.get(),
            "color": "0.55 0.60 0.66 0.55", "sensitive": False},
            **({"rotation": dict(turn)} if turn else {}))
            for name, (_said, record, _faces) in zip(names, self.bodies)]
        self.interfaces = [
            {"name": g4cad.interface_name(names[i], names[j]),
             "between": sorted((names[i], names[j])),
             "faces": list(entry["faces"]), "conformal": True}
            for entry in self.shared for i, j in [entry["between"]]]
        self.destroy()

    # -- committing ----------------------------------------------------------------
    def _import(self):
        if not self.record:
            return
        if len(self.bodies) > 1:
            return self._import_several()
        name = _safe_name(self.name_var.get().strip())
        if not name:
            messagebox.showerror("Import", "Give the body a name.", parent=self)
            return
        if name in self.existing:
            messagebox.showerror("Import", f"A volume called {name} already "
                                           f"exists.", parent=self)
            return
        try:
            position = {axis: float(var.get())
                        for axis, var in zip("xyz", self.pos_vars)}
            turn = self._turn()
        except ValueError as error:
            messagebox.showerror("Import", str(error) or "The position has to "
                                 "be numbers.", parent=self)
            return
        self.result = [{
            "name": name, "shape": "cad", "unit": "m",
            "params": dict(self.record),
            "material": "G4_Fe",
            "mother": self.mother_var.get() or "World",
            "pos": position, "pos_unit": self.pos_unit_var.get(),
            "color": "0.55 0.60 0.66 0.55", "sensitive": False,
        }]
        if turn:
            self.result[0]["rotation"] = turn
        self.destroy()

    def _turn(self):
        """The turn typed, {"axis": [x, y, z], "angle": degrees}, or None for
        an angle of 0 - nobody has said one. ValueError, with words, for what
        cannot be read or is a turn about no axis."""
        try:
            angle = float(self.turn_var.get())
            axis = [float(var.get()) for var in self.axis_vars]
        except ValueError:
            raise ValueError("The position and the turn have to be numbers.") from None
        if not angle:
            return None
        if not any(axis):
            raise ValueError("A turn is about an axis: give it a direction, not "
                             "0 0 0.")
        return {"axis": axis, "angle": angle}


class CombineDialog(tk.Toplevel):
    """Make a body of two others: cut, fuse, or what they have in common."""

    WORDS = {"cut": "cut the second out of the first",
             "fuse": "fuse the two into one",
             "common": "keep what the two have in common"}

    def __init__(self, parent, volumes, centres):
        super().__init__(parent)
        self.title("Combine two bodies")
        self.resizable(False, False)
        theme.style_dialog(self)
        self.result = None
        self.record = None
        self.volumes = {v["name"]: v for v in volumes}
        self.centres = dict(centres)        # name -> (x, y, z) in metres
        self.grab_set()

        ttk.Label(self, text="A body made of two others",
                  style="Heading.TLabel").grid(row=0, column=0, columnspan=4,
                                               sticky="w", padx=12, pady=(12, 2))
        ttk.Label(self,
                  text="OpenCASCADE does the cutting. The new body keeps the "
                       "recipe - the two bodies as they are now, where they "
                       "are now - so editing or deleting them afterwards does "
                       "not change it. Its faces are new faces: name them "
                       "next.",
                  style="Muted.TLabel", wraplength=470, justify="left").grid(
            row=1, column=0, columnspan=4, sticky="w", padx=12)
        names = list(self.volumes)
        self.first_var = tk.StringVar(value=names[0] if names else "")
        self.second_var = tk.StringVar(value=names[1] if len(names) > 1 else "")
        self.op_var = tk.StringVar(value="cut")
        self.name_var = tk.StringVar()
        for row, (label, var, values) in enumerate((
                ("First", self.first_var, names),
                ("What to do", self.op_var, list(g4cad.OPERATIONS)),
                ("Second", self.second_var, names)), start=2):
            ttk.Label(self, text=label).grid(row=row, column=0, sticky="e",
                                             padx=(12, 6), pady=3)
            box = ttk.Combobox(self, textvariable=var, values=values, width=22,
                               state="readonly")
            box.grid(row=row, column=1, sticky="w")
            box.bind("<<ComboboxSelected>>", lambda e: self._changed())
        ttk.Label(self, text="Call it").grid(row=5, column=0, sticky="e",
                                             padx=(12, 6), pady=3)
        ttk.Entry(self, textvariable=self.name_var, width=24).grid(
            row=5, column=1, sticky="w")
        self.report = ttk.Label(self, text="", style="Muted.TLabel",
                                wraplength=470, justify="left")
        self.report.grid(row=6, column=0, columnspan=4, sticky="w", padx=12,
                         pady=(10, 0))
        buttons = ttk.Frame(self)
        buttons.grid(row=7, column=0, columnspan=4, pady=12)
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(
            side="left", padx=6)
        ttk.Button(buttons, text="Work it out", command=self._work_out).pack(
            side="left", padx=6)
        self.ok_button = ttk.Button(buttons, text="Make it",
                                    style="Accent.TButton", state="disabled",
                                    command=self._make)
        self.ok_button.pack(side="left", padx=6)
        self._changed()

    def _changed(self):
        self.record = None
        self.ok_button.configure(state="disabled")
        self.report.configure(
            text=f"This will {self.WORDS.get(self.op_var.get(), '...')}. "
                 f"Work it out to see what comes of it.",
            foreground=theme.TEXT_MUTED)

    def operand(self, name):
        """A body as the recipe keeps it: whole, and placed where it is now."""
        import json
        volume = json.loads(json.dumps(self.volumes[name]))
        x, y, z = self.centres.get(name, (0.0, 0.0, 0.0))
        volume.update(pos={"x": x, "y": y, "z": z}, pos_unit="m")
        volume.pop("mother", None)
        return volume

    def recipe(self):
        return {"op": self.op_var.get(),
                "of": self.operand(self.first_var.get()),
                "with": [self.operand(self.second_var.get())]}

    def _work_out(self):
        first, second = self.first_var.get(), self.second_var.get()
        if not first or not second or first == second:
            self.report.configure(text="Choose two different bodies.",
                                  foreground=theme.DANGER)
            return
        try:
            self.record, found = g4cad.describe_boolean(
                self.recipe(), self.name_var.get().strip() or "the new body")
        except g4cad.CadError as error:
            self.record = None
            self.ok_button.configure(state="disabled")
            self.report.configure(text=str(error), foreground=theme.DANGER)
            return
        box = self.record["box_m"]
        size = " x ".join(f"{(box[i + 3] - box[i]) * 1e3:.4g}" for i in range(3))
        self.report.configure(
            text=f"One solid, {size} mm, {self.record['volume_m3'] * 1e6:.4g} "
                 f"cm3, {len(found)} faces. No face has a name yet.",
            foreground=theme.NEUTRAL)
        self.ok_button.configure(state="normal")

    def _make(self):
        if not self.record:
            return
        name = _safe_name(self.name_var.get().strip())
        if not name or name in self.volumes:
            messagebox.showerror("Combine", "Give the new body a name no other "
                                            "body has.", parent=self)
            return
        self.result = {
            "name": name, "shape": "cad", "unit": "m",
            "params": dict(self.record), "material": "G4_Fe",
            "mother": "World", "pos": {"x": 0.0, "y": 0.0, "z": 0.0},
            "pos_unit": "m", "color": "0.55 0.60 0.66 0.55", "sensitive": False}
        self.destroy()


def _safe_name(text):
    """A body's name: letters, digits and underscores, not starting on a digit."""
    cleaned = "".join(ch if ch.isalnum() or ch == "_" else "_" for ch in text)
    cleaned = cleaned.strip("_")
    if cleaned and cleaned[0].isdigit():
        cleaned = "m" + cleaned
    return cleaned
