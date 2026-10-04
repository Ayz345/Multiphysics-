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

import os
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from tkinter import font as tkfont

import g4dialogs
import g4mesh
import g4molecule
import g4motion
import g4physics
import g4placement
import g4preview
import g4regions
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
        tree = self.mol_tree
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

        left = ttk.Frame(split, style="Page.TFrame")
        left.pack(side="left", fill="both", expand=True)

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
        self.geo_tree.pack(fill="both", expand=True)
        self.geo_tree.bind("<Double-Button-1>", lambda e: self._edit_contents())
        self.geo_tree.bind("<<TreeviewSelect>>", lambda e: self._draw_geometry())

        # The two rows are packed from the bottom, ahead of the table, so they
        # keep their height when the window is short and the table shows
        # fewer lines; where there is room they sit where they always sat.
        shapes = WrapRow(left, style="Page.TFrame")
        shapes.pack(side="bottom", fill="x", pady=(12, 0), before=self.geo_tree)
        shapes.add(ttk.Button(shapes, text="Add volume", style="Accent.TButton",
                              command=self._add_volume))
        shapes.add(ttk.Button(shapes, text="Add layered shape",
                              command=self._add_layered), padx=8)
        shapes.add(ttk.Button(shapes, text="Import CAD",
                              command=self._import_mesh), padx=(0, 8))
        # A STEP or BREP file, read as the solid it is (roadmap stage 6): its
        # faces stay faces, which is what a boundary condition needs. The
        # button beside it reads a surface mesh, for transport.
        shapes.add(ttk.Button(shapes, text="Import part",
                              command=self._import_part), padx=(0, 8))
        shapes.add(ttk.Button(shapes, text="Name faces", style="Small.TButton",
                              command=self._name_faces), padx=(0, 8))
        shapes.add(ttk.Button(shapes, text="Combine", style="Small.TButton",
                              command=self._combine), padx=(0, 8))
        # Parts of separate files placed so that they touch: the face they
        # share, found by OpenCASCADE where they stand (stage 6b).
        shapes.add(ttk.Button(shapes, text="Where parts touch", style="Small.TButton",
                              command=self._where_parts_touch), padx=(0, 8))
        shapes.add(ttk.Button(shapes, text="Edit shape", style="Small.TButton",
                              command=self._edit_shape))
        # The materials a shape's material is picked from, beyond NIST's:
        # where the Geant4 project's Materials page used to be the only door
        # (track S, S2b).
        shapes.add(ttk.Button(shapes, text="Materials...", style="Small.TButton",
                              command=self._custom_materials), padx=(8, 0))
        shapes.add(ttk.Button(shapes, text="Delete", style="Small.TButton",
                              command=self._delete_volume), padx=8)

        contents_row = WrapRow(left, style="Page.TFrame")
        contents_row.pack(side="bottom", fill="x", pady=(8, 0), before=shapes)
        contents_row.add(ttk.Button(contents_row, text="Set contents", style="Go.TButton",
                                    command=self._edit_contents))
        contents_row.add(ttk.Button(contents_row, text="Empty it", style="Small.TButton",
                                    command=self._clear_region), padx=8)
        contents_row.add(ttk.Button(contents_row, text="Set movement", style="Small.TButton",
                                    command=self._edit_motion), padx=(0, 8))
        if with_files:
            # Saving lived on the Run page, which is out. Without it a model's
            # molecules and contents would not survive closing the app.
            contents_row.add(ttk.Button(contents_row, text="Open model", style="Small.TButton",
                                        command=self._open), padx=(16, 0))
            contents_row.add(ttk.Button(contents_row, text="Save", style="Small.TButton",
                                        command=self._save), padx=(6, 0))
            contents_row.add(ttk.Button(contents_row, text="Save as", style="Small.TButton",
                                        command=self._save_as), padx=(6, 0))
        self.region_summary = contents_row.add(
            ttk.Label(contents_row, text="", style="Muted.TLabel"), padx=(16, 0))

        # Packed before the table side, so the preview keeps its width at
        # every size the window can take: in Multiphysics it is the only 3-D
        # view before a run (track S, mend 4).
        right = ttk.Frame(split, style="Page.TFrame")
        right.pack(side="right", fill="both", padx=(20, 0), before=left)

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
    def _dialogs(self):
        return g4dialogs

    def _custom_materials(self):
        """Add, edit or delete the window's custom materials; a rename reaches
        every volume and the world, as on the Geant4 project's Materials page."""
        dialog = g4dialogs.CustomMaterialsDialog(
            self.app, self.app.config_data, on_change=self._geometry_changed)
        self.app.wait_window(dialog)

    def _volume_names(self):
        return [v["name"] for v in g4placement.described(self.spec.config)]

    def _add_volume(self):
        app = self._dialogs()
        dialog = app.VolumeDialog(self.app, self._volume_names(),
                                  self.app._materials())
        self.app.wait_window(dialog)
        if not dialog.result:
            return
        if dialog.result["name"] in self._volume_names():
            messagebox.showerror("Name already used",
                                 "A volume with that name already exists.")
            return
        self.spec.config.setdefault("volumes", []).append(dialog.result)
        self._geometry_changed()

    def _add_layered(self):
        app = self._dialogs()
        dialog = app.LayeredShapeDialog(self.app, self.app._materials())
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
        self.spec.config.setdefault("volumes", []).extend(dialog.result)
        self._geometry_changed()

    def _import_mesh(self):
        dialog = MeshImportDialog(self.app, self._volume_names())
        self.app.wait_window(dialog)
        if not dialog.result:
            return
        self.spec.config.setdefault("volumes", []).extend(dialog.result)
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
        self.spec.config.setdefault("volumes", []).extend(dialog.result)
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
            self._name_faces(dialog.result[0]["name"])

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
        self.spec.config.setdefault("volumes", []).append(dialog.result)
        self._geometry_changed()
        recipe = dialog.result["params"]["boolean"]
        self.app._log_write(
            f"{dialog.result['name']}: {recipe['of']['name']} and "
            f"{recipe['with'][0]['name']}, {recipe['op']}", "ok")
        self._name_faces(dialog.result["name"])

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
        for entry in found:
            name = g4cad.interface_name(*entry["between"])
            touching.add(name)
            known = next((i for i in stated if i.get("name") == name), None)
            if known is None:
                stated.append({"name": name, "between": sorted(entry["between"]),
                               "faces": entry["faces"], "conformal": True})
                said.append(f"{name}: stated, the face they share where they stand")
            elif known.get("faces") != entry["faces"]:
                known["faces"] = entry["faces"]
                said.append(f"{name}: stated again, where they now stand")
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

    def _name_faces(self, name=None):
        """Name the faces of a CAD part: the selected body, or the one named."""
        import g4cadui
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
            volume["params"] = g4cad.refreshed(volume["params"], dialog.result)
        except g4cad.CadError as error:
            messagebox.showerror("Name faces", str(error))
            return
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

    def _edit_shape(self):
        import copy
        index = self._selected_index("editing")
        if index is None:
            messagebox.showinfo("Nothing selected", "Select a volume to edit.")
            return
        app = self._dialogs()
        volumes = g4placement.described(self.spec.config)
        placed_before = self._instances_of(volumes[index])
        current = copy.deepcopy(volumes[index])
        old_name = current["name"]
        dialog = app.VolumeDialog(self.app, self._volume_names(),
                                  self.app._materials(), volume=current)
        self.app.wait_window(dialog)
        if not dialog.result:
            return
        new_name = dialog.result["name"]
        if new_name != old_name and new_name in self._volume_names():
            messagebox.showerror("Name already used",
                                 "A volume with that name already exists.")
            return
        volumes[index] = dialog.result
        if new_name != old_name:
            for volume in volumes:
                if volume.get("mother") == old_name:
                    volume["mother"] = new_name
            # Regions are keyed by name, so carry the contents across rather
            # than letting a rename quietly empty the body - every body a
            # repeat places, instance by instance, where it is repeated.
            placed_after = self._instances_of(volumes[index])
            moves = ([(placed_before[n], placed_after[n]) for n in placed_before
                      if n in placed_after] or [(old_name, new_name)])
            for was, now in moves:
                region = self.spec.regions.pop(was, None)
                if region is not None:
                    region.name = now
                    self.spec.regions[now] = region
        self._geometry_changed()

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

    def _refresh_regions(self):
        if not hasattr(self, "geo_tree"):
            return
        self.spec.config = self.app.config_data
        self.spec.sync_regions()
        tree = self.geo_tree
        selection = tree.selection()
        keep = tree.item(selection[0], "text") if selection else None
        tree.delete(*tree.get_children())

        for region in self.spec.region_list():
            volume = region.volume
            tags = []
            if region.mixture:
                contents = region.mixture.describe()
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
            made = (p.get("boolean") or {}).get("op")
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
        self.geo_preview.show(config, colours)

    def _selected_region(self):
        selection = self.geo_tree.selection()
        if not selection:
            return None
        return self.spec.regions.get(self.geo_tree.item(selection[0], "text"))

    def _edit_contents(self):
        region = self._selected_region()
        if not region:
            messagebox.showinfo("Contents", "Pick a body first.")
            return
        dialog = RegionDialog(self.app, region, self.library())
        self.app.wait_window(dialog)
        if dialog.changed:
            self._refresh_regions()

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
        """Where a body goes while the run happens."""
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
            self._refresh_regions()

    def _clear_region(self):
        region = self._selected_region()
        if region:
            region.mixture = None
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
    """Define a molecule by formula; everything else follows from it."""

    def __init__(self, parent, molecule=None):
        super().__init__(parent)
        self.title("Edit molecule" if molecule else "New molecule")
        self.resizable(False, False)
        theme.style_dialog(self)
        self.result = None
        self.grab_set()

        self.name_var = tk.StringVar(value=molecule.name if molecule else "")
        self.formula_var = tk.StringVar(value=molecule.formula if molecule else "")
        self.density_var = tk.StringVar(
            value=str(molecule.density) if molecule else "1.0")
        self.phase_var = tk.StringVar(
            value=molecule.phase if molecule else "solid")
        self.note_var = tk.StringVar(
            value=molecule.description if molecule else "")

        rows = [("Name", self.name_var), ("Formula", self.formula_var),
                ("Density (g/cm3)", self.density_var), ("Notes", self.note_var)]
        for index, (label, var) in enumerate(rows):
            ttk.Label(self, text=label).grid(row=index, column=0, sticky="e",
                                             padx=8, pady=5)
            entry = ttk.Entry(self, textvariable=var, width=34)
            entry.grid(row=index, column=1, sticky="w", padx=8)
            if label == "Formula":
                entry.bind("<KeyRelease>", lambda e: self._show_mass())

        ttk.Label(self, text="Phase").grid(row=4, column=0, sticky="e", padx=8,
                                           pady=5)
        ttk.Combobox(self, textvariable=self.phase_var,
                     values=["solid", "liquid", "gas"], state="readonly",
                     width=31).grid(row=4, column=1, sticky="w", padx=8)

        # Enrichment lives on the molecule rather than on the region, so that
        # "UO2 at 4.95%" is one substance you can name and reuse rather than a
        # setting to get right again in every body it appears in.
        self.enrichment = dict(molecule.enrichment) if molecule else {}
        ttk.Label(self, text="Isotopes").grid(row=5, column=0, sticky="e",
                                              padx=8, pady=5)
        iso = ttk.Frame(self)
        iso.grid(row=5, column=1, sticky="w", padx=8)
        ttk.Button(iso, text="Set isotopes...", style="Small.TButton",
                   command=self._edit_isotopes).pack(side="left")
        self.iso_label = ttk.Label(iso, text="", style="Muted.TLabel")
        self.iso_label.pack(side="left", padx=(10, 0))

        self.mass_label = ttk.Label(self, text="", style="Muted.TLabel",
                                    wraplength=330, justify="left")
        self.mass_label.grid(row=6, column=0, columnspan=2, sticky="w", padx=10,
                             pady=(8, 0))
        ttk.Label(self, text="Formulas may nest and may be hydrates: Ca(OH)2, "
                             "CuSO4*5H2O. Element symbols are case sensitive.",
                  style="Muted.TLabel", wraplength=330,
                  justify="left").grid(row=7, column=0, columnspan=2, sticky="w",
                                       padx=10, pady=(4, 0))

        buttons = ttk.Frame(self)
        buttons.grid(row=8, column=0, columnspan=2, pady=12)
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="left",
                                                                     padx=6)
        ttk.Button(buttons, text="Save", style="Accent.TButton",
                   command=self._save).pack(side="left", padx=6)
        self._show_mass()

    def _edit_isotopes(self):
        dialog = EnrichmentDialog(self, self.formula_var.get().strip(),
                                  self.enrichment)
        self.wait_window(dialog)
        if dialog.saved:
            self.enrichment = dialog.result or {}
            self._show_mass()

    def _show_mass(self):
        formula = self.formula_var.get()
        try:
            counts = g4molecule.parse_formula(formula)
            molecule = g4molecule.Molecule("preview", formula,
                                           enrichment=self.enrichment)
        except g4molecule.FormulaError as e:
            self.mass_label.configure(text=str(e), foreground=theme.DANGER)
            self.iso_label.configure(text="")
            return
        breakdown = "  ".join(f"{s}{n:g}" for s, n in sorted(counts.items()))
        # An enrichment naming an element the formula does not contain is a
        # typo that would otherwise sit there doing nothing.
        stray = [s for s in self.enrichment if s not in counts]
        if molecule.is_enriched():
            self.iso_label.configure(text=molecule.enrichment_text(),
                                     foreground=theme.VIOLET)
        else:
            self.iso_label.configure(text="natural composition",
                                     foreground=theme.TEXT_MUTED)
        text = f"{molecule.molar_mass:.4f} g/mol     {breakdown}"
        if stray:
            text += f"     isotopes given for {', '.join(stray)}, "                     f"which {formula} does not contain"
        self.mass_label.configure(
            text=text,
            foreground=theme.POSITIVE if stray else theme.NEUTRAL)

    def _save(self):
        name = self.name_var.get().strip()
        if not name:
            messagebox.showerror("Molecule", "Give it a name.", parent=self)
            return
        try:
            density = float(self.density_var.get())
        except ValueError:
            messagebox.showerror("Molecule", "The density is not a number.",
                                 parent=self)
            return
        try:
            self.result = g4molecule.Molecule(
                name, self.formula_var.get().strip(), density,
                self.phase_var.get(), description=self.note_var.get().strip(),
                enrichment=self.enrichment)
        except g4molecule.FormulaError as e:
            messagebox.showerror("Molecule", str(e), parent=self)
            return
        self.destroy()


class RegionDialog(tk.Toplevel):
    """What one region holds, and which physics it takes part in."""

    def __init__(self, parent, region, library):
        super().__init__(parent)
        self.title(f"Contents of {region.name}")
        self.resizable(False, False)
        theme.style_dialog(self)
        self.region = region
        self.library = library
        self.changed = False
        self.grab_set()

        ttk.Label(self, text=region.name, style="Heading.TLabel").grid(
            row=0, column=0, columnspan=3, sticky="w", padx=10, pady=(10, 0))
        ttk.Label(self, text=f"{region.volume['shape']}   "
                             f"{region.volume_m3() * 1e6:.4g} cm3",
                  style="Muted.TLabel").grid(row=1, column=0, columnspan=3,
                                             sticky="w", padx=10)

        start = ttk.Frame(self)
        start.grid(row=2, column=0, columnspan=3, sticky="w", padx=10,
                   pady=(10, 0))
        ttk.Button(start, text="Pick a material...", style="Accent.TButton",
                   command=self._pick_material).pack(side="left")
        self.picked_label = ttk.Label(start, text="or write the composition "
                                                  "yourself, below",
                                      style="Muted.TLabel")
        self.picked_label.pack(side="left", padx=(10, 0))

        ttk.Label(self, text="Contents - one 'molecule = amount' per line. "
                             "Amounts are relative, and are read as mole "
                             "fractions unless you switch to mass below.",
                  style="Muted.TLabel", wraplength=430,
                  justify="left").grid(row=21, column=0, columnspan=3, sticky="w",
                                       padx=10, pady=(10, 4))
        self.text = tk.Text(self, height=8, width=52, wrap="none", undo=True)
        theme.style_text(self.text, parent.fonts)
        if region.mixture:
            self.text.insert("1.0", "\n".join(
                f"{m.name} = {x:g}" for m, x in region.mixture.components))
        self.text.grid(row=22, column=0, columnspan=3, padx=10)

        self.basis_var = tk.StringVar(value="mole")
        basis = ttk.Frame(self)
        basis.grid(row=23, column=0, columnspan=3, sticky="w", padx=10, pady=6)
        for value, label in (("mole", "mole fractions"), ("mass", "mass fractions")):
            ttk.Radiobutton(basis, text=label, value=value,
                            variable=self.basis_var).pack(side="left", padx=(0, 12))

        known = ", ".join(sorted(library)[:14])
        ttk.Label(self, text=f"Available: {known} and more - see the Molecules "
                             "page.", style="Muted.TLabel", wraplength=430,
                  justify="left").grid(row=24, column=0, columnspan=3, sticky="w",
                                       padx=10)

        fields = ttk.Frame(self)
        fields.grid(row=25, column=0, columnspan=3, sticky="w", padx=10, pady=(10, 0))
        self.density_var = tk.StringVar(
            value=str(region.mixture.density) if region.mixture and
            region.mixture.density else "")
        self.temp_var = tk.StringVar(value=str(region.temperature))
        for index, (label, var, note) in enumerate([
                ("Density (g/cm3)", self.density_var,
                 "blank works it out from the components"),
                ("Temperature (K)", self.temp_var, "")]):
            ttk.Label(fields, text=label).grid(row=index, column=0, sticky="e",
                                               pady=3)
            ttk.Entry(fields, textvariable=var, width=14,
                      style="Data.TEntry").grid(row=index, column=1, sticky="w",
                                                padx=8)
            if note:
                ttk.Label(fields, text=note, style="Muted.TLabel").grid(
                    row=index, column=2, sticky="w")

        self.chem_var = tk.BooleanVar(value=region.chemistry)
        self.fixed_var = tk.BooleanVar(value=region.fixed_temperature)
        self.damage_var = tk.BooleanVar(value=region.damage)
        self.defects_var = tk.BooleanVar(value=region.defect_kinetics)
        toggles = ttk.Frame(self)
        toggles.grid(row=26, column=0, columnspan=3, sticky="w", padx=10, pady=8)
        ttk.Checkbutton(toggles, text="Run the reaction set here",
                        variable=self.chem_var).pack(anchor="w")
        ttk.Checkbutton(toggles, text="Hold at its starting temperature "
                                      "(a boundary, a coolant)",
                        variable=self.fixed_var).pack(anchor="w")
        ttk.Checkbutton(toggles, text="Accumulate displacement damage",
                        variable=self.damage_var).pack(anchor="w")
        ttk.Checkbutton(toggles, text="...and solve vacancy/interstitial kinetics",
                        variable=self.defects_var).pack(anchor="w", padx=(18, 0))

        self.preview = ttk.Label(self, text="", style="Muted.TLabel",
                                 wraplength=430, justify="left")
        self.preview.grid(row=27, column=0, columnspan=3, sticky="w", padx=10)

        buttons = ttk.Frame(self)
        buttons.grid(row=28, column=0, columnspan=3, pady=12)
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="left",
                                                                     padx=6)
        ttk.Button(buttons, text="Preview", style="Small.TButton",
                   command=self._preview).pack(side="left", padx=6)
        ttk.Button(buttons, text="Save", style="Accent.TButton",
                   command=self._save).pack(side="left", padx=6)

    def _pick_material(self):
        """Write the composition lines for a ready-made material."""
        dialog = MaterialPicker(self)
        self.wait_window(dialog)
        entry = dialog.result
        if entry is None:
            return
        self.text.delete("1.0", "end")
        self.text.insert("1.0", "\n".join(
            f"{name} = {amount:g}" for name, amount in entry.components))
        self.basis_var.set(entry.basis)
        if entry.density:
            self.density_var.set(f"{entry.density:g}")
        note = entry.name
        if entry.is_enriched():
            note += "  (enriched - see the Molecules step)"
        self.picked_label.configure(text=note)
        self._preview()

    def _build_mixture(self):
        components = []
        for raw in self.text.get("1.0", "end-1c").splitlines():
            line = raw.split("#", 1)[0].strip()
            if not line:
                continue
            name, _, amount = line.partition("=")
            name = name.strip()
            if not name:
                continue
            molecule = self.library.get(name)
            if molecule is None:
                molecule = g4molecule.lookup(name)
            try:
                components.append((molecule, float(amount or 1.0)))
            except ValueError:
                raise ValueError(f"{amount.strip()!r} is not an amount")
        if not components:
            return None
        density = self.density_var.get().strip()
        return g4molecule.Mixture(components,
                                  float(density) if density else None,
                                  self.basis_var.get())

    def _preview(self):
        try:
            mixture = self._build_mixture()
        except (ValueError, g4molecule.FormulaError) as e:
            self.preview.configure(text=str(e), foreground=theme.DANGER)
            return
        if mixture is None:
            self.preview.configure(text="empty", foreground=theme.TEXT_MUTED)
            return
        volume = self.region.volume_m3() * 1000.0
        moles = mixture.initial_moles(volume)
        elements = mixture.element_mass_fractions()
        self.preview.configure(
            foreground=theme.NEUTRAL,
            text=(f"{mixture.describe()}\n"
                  f"as atoms: " +
                  "  ".join(f"{s} {f * 100:.1f}%" for s, f in elements.items()) +
                  "\ncontains: " +
                  "  ".join(f"{n} {v:.4g} mol" for n, v in moles.items())))

    def _save(self):
        try:
            mixture = self._build_mixture()
            temperature = float(self.temp_var.get())
        except (ValueError, g4molecule.FormulaError) as e:
            messagebox.showerror("Region", str(e), parent=self)
            return
        self.region.mixture = mixture
        self.region.temperature = temperature
        self.region.chemistry = self.chem_var.get()
        self.region.fixed_temperature = self.fixed_var.get()
        self.region.damage = self.damage_var.get()
        self.region.defect_kinetics = self.defects_var.get()
        self.changed = True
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


class MaterialPicker(tk.Toplevel):
    """
    Fill a body from a ready-made material.

    Composing "316 stainless" out of six element lines is the right description
    and the wrong thing to ask of somebody who just wants a pipe. So the usual
    substances are listed here, and the picker writes the lines for you - which
    you can then edit, because it is only ever a starting point.

    Enriched materials are marked, because that is the difference nobody should
    have to squint at: natural boron carbide and 90% B-10 boron carbide look
    identical in a table of elements and behave nothing alike.
    """

    def __init__(self, parent):
        super().__init__(parent)
        self.title("Pick a material")
        self.geometry("720x560")
        theme.style_dialog(self)
        self.result = None
        self.grab_set()

        top = ttk.Frame(self)
        top.pack(fill="x", padx=12, pady=(12, 6))
        ttk.Label(top, text="Search").pack(side="left")
        self.query_var = tk.StringVar()
        entry = ttk.Entry(top, textvariable=self.query_var, width=34)
        entry.pack(side="left", padx=(8, 0))
        entry.bind("<KeyRelease>", lambda e: self._refresh())
        entry.focus_set()
        self.count_label = ttk.Label(top, text="", style="Muted.TLabel")
        self.count_label.pack(side="left", padx=(12, 0))

        self.tree = ttk.Treeview(self, columns=("density", "parts", "iso"),
                                 show="tree headings", selectmode="browse")
        for key, title, width in (("#0", "Material", 240),
                                  ("density", "g/cm3", 80),
                                  ("parts", "Made of", 260),
                                  ("iso", "Isotopes", 120)):
            self.tree.heading(key, text=title)
            self.tree.column(key, width=width,
                             anchor="e" if key == "density" else "w")
        self.tree.tag_configure("enriched", foreground=theme.VIOLET)
        self.tree.pack(fill="both", expand=True, padx=12)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._show())
        self.tree.bind("<Double-Button-1>", lambda e: self._save())

        self.detail = ttk.Label(self, text="", style="Muted.TLabel",
                                wraplength=680, justify="left")
        self.detail.pack(anchor="w", padx=12, pady=(8, 0))

        buttons = ttk.Frame(self)
        buttons.pack(pady=12)
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="left",
                                                                     padx=6)
        ttk.Button(buttons, text="Use this material", style="Accent.TButton",
                   command=self._save).pack(side="left", padx=6)
        self._refresh()

    def _refresh(self):
        self.tree.delete(*self.tree.get_children())
        matches = g4molecule.search_materials(self.query_var.get())
        self.rows = []
        by_category = {}
        for entry in matches:
            by_category.setdefault(entry.category, []).append(entry)
        for category, entries in by_category.items():
            parent = self.tree.insert("", "end", text=category, open=True,
                                      values=("", "", ""))
            for entry in entries:
                enriched = entry.is_enriched()
                node = self.tree.insert(
                    parent, "end", text=entry.name,
                    values=(f"{entry.density:g}" if entry.density else "-",
                            entry.summary(),
                            "enriched" if enriched else ""),
                    tags=("enriched",) if enriched else ())
                self.rows.append((node, entry))
        self.count_label.configure(
            text=f"{len(matches)} of {len(g4molecule.MATERIALS)}")

    def _selected(self):
        selection = self.tree.selection()
        if not selection:
            return None
        for node, entry in self.rows:
            if node == selection[0]:
                return entry
        return None

    def _show(self):
        entry = self._selected()
        if entry is None:
            self.detail.configure(text="")
            return
        try:
            mixture = entry.mixture()
        except Exception as e:
            self.detail.configure(text=str(e))
            return
        bits = []
        if entry.note:
            bits.append(entry.note)
        basis = "mass" if entry.basis == "mass" else "mole"
        bits.append("Composition (" + basis + " basis): " + ", ".join(
            f"{name} {amount:g}" for name, amount in entry.components) + ".")
        enrichment = mixture.enrichment()
        if enrichment:
            for symbol, parts in enrichment.items():
                shown = ", ".join(f"{p:.4g}% {symbol}-{a}"
                                  for a, p in sorted(parts.items()))
                bits.append(f"Isotopes - {shown}. Geant4 gets these explicitly "
                            f"rather than the natural composition.")
        else:
            bits.append("Natural isotopic composition throughout.")
        self.detail.configure(text="  ".join(bits))

    def _save(self):
        entry = self._selected()
        if entry is not None:
            self.result = entry
            self.destroy()


class EnrichmentDialog(tk.Toplevel):
    """
    Which isotopes this molecule is made of.

    Blank means the natural composition, which is what Geant4 would have used
    anyway. Anything you leave out becomes the balance, so a fuel is one line.
    """

    def __init__(self, parent, formula, enrichment):
        super().__init__(parent)
        self.title("Isotopes")
        self.resizable(False, False)
        theme.style_dialog(self)
        self.formula = formula
        self.result = None
        self.saved = False
        self.grab_set()

        try:
            self.symbols = list(g4molecule.parse_formula(formula))
        except g4molecule.FormulaError:
            self.symbols = []

        ttk.Label(self, text=f"Isotopes in {formula}",
                  style="Heading.TLabel").pack(anchor="w", padx=12, pady=(12, 2))
        ttk.Label(self, text="One 'El-A = percent' per line. Leave this blank "
                             "for the natural composition. Anything you leave "
                             "out becomes the balance, so 'U-235 = 4.95' is the "
                             "whole of an enriched fuel.",
                  style="Muted.TLabel", wraplength=460,
                  justify="left").pack(anchor="w", padx=12, pady=(0, 8))

        self.text = tk.Text(self, height=6, width=44, wrap="none", undo=True)
        theme.style_text(self.text, parent.fonts)
        self.text.insert("1.0", g4molecule.enrichment_to_text(enrichment))
        self.text.pack(padx=12)
        self.text.bind("<KeyRelease>", lambda e: self._preview())

        available = []
        for symbol in self.symbols:
            known = g4molecule.isotopes_of(symbol)
            if known:
                available.append(f"{symbol}: " + ", ".join(
                    f"{symbol}-{a}" for a, _mass, _pct in known))
        ttk.Label(self, text=("Tabulated here - " + "   ".join(available))
                  if available else
                  "None of these elements has an isotope table here, so they "
                  "will use their natural composition.",
                  style="Muted.TLabel", wraplength=460,
                  justify="left").pack(anchor="w", padx=12, pady=(8, 0))

        self.preview = ttk.Label(self, text="", style="Muted.TLabel",
                                 wraplength=460, justify="left")
        self.preview.pack(anchor="w", padx=12, pady=(8, 0))

        buttons = ttk.Frame(self)
        buttons.pack(pady=12)
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="left",
                                                                     padx=6)
        ttk.Button(buttons, text="Natural", style="Small.TButton",
                   command=self._natural).pack(side="left", padx=6)
        ttk.Button(buttons, text="Save", style="Accent.TButton",
                   command=self._save).pack(side="left", padx=6)
        self._preview()

    def _read(self):
        return g4molecule.normalise_enrichment(
            g4molecule.parse_enrichment(self.text.get("1.0", "end-1c")))

    def _preview(self):
        try:
            enrichment = self._read()
        except g4molecule.FormulaError as e:
            self.preview.configure(text=str(e), foreground=theme.DANGER)
            return
        if not enrichment:
            self.preview.configure(text="Natural composition.",
                                   foreground=theme.TEXT_MUTED)
            return
        try:
            molecule = g4molecule.Molecule("preview", self.formula,
                                           enrichment=enrichment)
        except g4molecule.FormulaError as e:
            self.preview.configure(text=str(e), foreground=theme.DANGER)
            return
        natural = g4molecule.Molecule("natural", self.formula)
        self.preview.configure(
            text=f"{molecule.enrichment_text()}\n"
                 f"{molecule.molar_mass:.4f} g/mol, against "
                 f"{natural.molar_mass:.4f} natural.",
            foreground=theme.NEUTRAL)

    def _natural(self):
        self.text.delete("1.0", "end")
        self._preview()

    def _save(self):
        try:
            self.result = self._read()
        except g4molecule.FormulaError as e:
            messagebox.showerror("Isotopes", str(e), parent=self)
            return
        self.saved = True
        self.destroy()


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
