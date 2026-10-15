#!/usr/bin/env python3
"""
Multiphysics - a desktop app for describing a physical system and evolving it
in time, with the couplings between domains made explicit.

A geometry filled with real matter, evolving heat, chemistry, flow, mechanics,
transport, damage and the rest on one clock, solved in-process or handed to a
native solver. Particle transport is one domain here and Geant4 one engine
among several. The Geant4 project builder and the NAA workspace it grew out
of are a program of their own, Radiation Tools (app.py); the two share the
dialogs (g4dialogs) and the window shell (g4shell), and neither imports the
other.

Run with:
    python multiphysics.py

Requires Python with tkinter, plus NumPy and SciPy for the integrators
(`pip install -r requirements.txt`). Every solver is optional and needed only
by the studies that call it.
"""

import tkinter as tk
from tkinter import ttk, messagebox

import g4gen
import g4interview
import g4molecule
import g4spatialpage
import theme
from g4shell import Shell, run


class MultiphysicsApp(Shell):
    SECTIONS = [
        # No page list: this workspace is a sequence rather than a set of
        # pages, so it owns the whole area and navigates itself. An empty list
        # is what tells show_section to put the rail away.
        ("system", "System model", []),
    ]
    TOOLS = ()
    HEADER = "Multiphysics System Simulator"
    # never read as your materials catalog (M5b's drive, Gate's ruling 12)
    CUSTOM_MATERIALS_WORD = "Geant4 custom material"
    CHECKS_CATALOGUE = True

    def __init__(self):
        super().__init__()
        self.title("Multiphysics")
        self.geometry("1200x900")
        # No narrower than the flow's widest step: g4interview._layout gives a
        # wide step's card 1120 px, and below that its right side ran past the
        # window (track S, mend 5).
        self.minsize(1120, 820)
        self._set_app_icon()

        self.fonts = theme.apply(self)

        # This window's own geometry: the System flow fills it with matter.
        # Radiation Tools keeps its own; the two programs share no file.
        self.config_data = g4gen.default_config()

        # The flow and the geometry panel write their notes through
        # _log_write. Before track S those landed only on the Geant4 and NAA
        # pages' log panels; here they go to the Notes window, made before any
        # page so nothing said while building is lost.
        self.logs = []
        self.section = "system"
        self._unread_notes = 0

        self._build_chrome()
        self._build_notes()
        self._build_pages()
        self.show_section("system")

        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_pages(self):
        self.pages = []
        self.section_pages = {"system": []}

        # The system workspace builds its own pages; it reads self.config_data
        # for the geometry it fills with matter.
        self.system_workspace = g4spatialpage.SpatialWorkspace(self)
        # A fresh start's one body states what fills it: the library's water,
        # not a Geant4 material set before fillings were chosen (piece 2,
        # Gate's routing of 6 Oct). A study opened later brings its own.
        target = self.system_workspace.spec.regions.get("Target")
        if target is not None and target.mixture is None:
            water = g4molecule.material("Light water")
            target.mixture, _note = g4molecule.picked_mixture(
                water.name, water.components, water.density, water.basis)

        # The flow reads the same SystemSpec the spatial panels edit, so it is
        # built after them and handed the workspace rather than the config.
        self.interview = g4interview.SystemFlow(self, self.system_workspace)
        flow = self.interview.page()
        self.pages.append(flow)
        self.section_pages["system"].append(flow)

    # ---------- notes ----------
    def _build_notes(self):
        """The Notes window, hidden until asked for, and its button on the header.

        Some of what the flow and the geometry panel say is said nowhere else:
        a study opened without a model runs on the geometry already loaded,
        Combine leaves bodies out, parts that no longer touch, an edit to one
        body that a rule repeats. The window keeps all of it; the button counts
        what has arrived since it was last opened.
        """
        win = tk.Toplevel(self)
        win.withdraw()
        win.title("Notes")
        win.geometry("760x420")
        theme.style_dialog(win)
        win.protocol("WM_DELETE_WINDOW", win.withdraw)
        page = ttk.Frame(win, style="Page.TFrame")
        page.pack(fill="both", expand=True, padx=16, pady=14)
        ttk.Label(page, text="Notes", style="Display.TLabel").pack(anchor="w")
        ttk.Label(page, text="What the flow and the geometry panel said as they "
                             "worked: files opened and saved, parts imported, "
                             "and warnings.",
                  style="Muted.TLabel").pack(anchor="w", pady=(2, 10))
        box = ttk.Frame(page, style="Page.TFrame")
        box.pack(fill="both", expand=True)
        self.notes_log = self._make_log(box, height=16)
        scroll = ttk.Scrollbar(box, orient="vertical", command=self.notes_log.yview)
        self.notes_log.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.notes_log.pack(fill="both", expand=True)
        self.notes_window = win

        self.notes_button = tk.Label(self.header, text="Notes", bg=theme.RAIL,
                                     fg=theme.TEXT_MUTED, font=self.fonts.rail,
                                     cursor="hand2", padx=14, pady=6)
        self.notes_button.pack(side="right", padx=(0, 18))
        self.notes_button.bind("<Button-1>", lambda e: self.show_notes())
        self.notes_button.bind("<Enter>", lambda e: self.notes_button.configure(
            fg=theme.TEXT))
        self.notes_button.bind("<Leave>", lambda e: self._paint_notes_button())

    def _paint_notes_button(self):
        unread = self._unread_notes
        self.notes_button.configure(
            text=f"Notes ({unread})" if unread else "Notes",
            fg=theme.BEAM if unread else theme.TEXT_MUTED)

    def show_notes(self):
        self.notes_window.deiconify()
        self.notes_window.lift()
        self._unread_notes = 0
        self._paint_notes_button()

    def _log_write(self, text, tag=None):
        super()._log_write(text, tag)
        if self.notes_window.state() != "normal":
            self._unread_notes += 1
            self._paint_notes_button()

    def _on_close(self):
        workspace = getattr(self, "system_workspace", None)
        if workspace and workspace.is_running():
            if not messagebox.askyesno(
                    "Still running",
                    "A system simulation is still going. Stop it and quit?"):
                return
            workspace.cancel()
        self.destroy()


def main():
    run(MultiphysicsApp)


if __name__ == "__main__":
    main()
