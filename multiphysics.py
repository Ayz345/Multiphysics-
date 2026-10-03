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

from tkinter import messagebox

import g4gen
import g4interview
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
    CHECKS_CATALOGUE = True

    def __init__(self):
        super().__init__()
        self.title("Multiphysics")
        self.geometry("1200x900")
        self.minsize(1020, 820)
        self._set_app_icon()

        self.fonts = theme.apply(self)

        # This window's own geometry: the System flow fills it with matter.
        # Radiation Tools keeps its own; the two programs share no file.
        self.config_data = g4gen.default_config()

        # The flow and the geometry panel write their notes through
        # _log_write; this window has no log panel of its own.
        self.logs = []
        self.section = "system"

        self._build_chrome()
        self._build_pages()
        self.show_section("system")

        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_pages(self):
        self.pages = []
        self.section_pages = {"system": []}

        # The system workspace builds its own pages; it reads self.config_data
        # for the geometry it fills with matter.
        self.system_workspace = g4spatialpage.SpatialWorkspace(self)

        # The flow reads the same SystemSpec the spatial panels edit, so it is
        # built after them and handed the workspace rather than the config.
        self.interview = g4interview.SystemFlow(self, self.system_workspace)
        flow = self.interview.page()
        self.pages.append(flow)
        self.section_pages["system"].append(flow)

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
