"""
The window shell both programs are built on: header, rail, page host,
status bar, the page frame, the log panels and the small helpers the pages
share.

Moved unchanged from app.py's App (track S). A program subclasses Shell and
supplies SECTIONS, TOOLS, HEADER, fonts, config_data and logs, as App always
did; run(app_class) starts one, after checking its modules are in step.
"""

import os
import sys
import tkinter as tk
from tkinter import ttk, messagebox

import g4gen
import g4placement
import theme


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


class Shell(tk.Tk):
    """The chrome and helpers shared by every window; see the module docstring."""

    # What a program sets: its sections (key, label, rail pages), the ones it
    # keeps under a Tools menu rather than on the header, and the header's words.
    SECTIONS = []
    TOOLS = ()
    HEADER = ""
    # Whether start-up checks the catalogue against what the domains can build.
    # Only a program that uses the catalogue says yes: checking it imports the
    # whole engine, and a program that does not use it must start without it.
    CHECKS_CATALOGUE = False

    def __init__(self):
        super().__init__()
        # Built withdrawn, and shown by run() once it is whole. On Windows,
        # setting the icon (wm iconbitmap) maps a window that is not withdrawn,
        # so every test that made a window put it on the desktop for a moment,
        # before its own withdraw() (track S, review 1).
        self.withdraw()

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
        self.header = header

        mark = tk.Canvas(header, width=26, height=26, bg=theme.RAIL,
                         highlightthickness=0)
        mark.pack(side="left", padx=(18, 10))
        # Miniature of the app icon's motif: a beam striking a vertex.
        mark.create_line(1, 13, 13, 13, fill=theme.BEAM, width=2)
        for dx, dy, col in ((12, -9, theme.POSITIVE), (13, -2, theme.NEUTRAL),
                            (12, 6, theme.POSITIVE), (10, 11, theme.BEAM)):
            mark.create_line(13, 13, 13 + dx, 13 + dy, fill=col, width=1)
        mark.create_oval(10, 10, 16, 16, fill=theme.TEXT, outline="")

        self.header_label = tk.Label(header, text=self.HEADER,
                                     bg=theme.RAIL, fg=theme.TEXT,
                                     font=(self.fonts.ui, 13, "bold"))
        self.header_label.pack(side="left", pady=16)
        # One button per section on the header, and a Tools menu holding the
        # sections a program keeps under it (TOOLS) - no menu when there are none.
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
        if self.TOOLS:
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

    # what the status bar counts: the configuration's Geant4 custom materials
    CUSTOM_MATERIALS_WORD = "custom material"

    def _refresh_status(self):
        n_vol = len(g4placement.described(self.config_data))
        n_mat = len(self.config_data.get("custom_materials", []))
        sens = sum(1 for v in g4placement.described(self.config_data) if v.get("sensitive"))
        self.status_left.configure(
            text=f"{n_vol} volume{'s' if n_vol != 1 else ''}   "
                 f"{sens} sensitive   {n_mat} {self.CUSTOM_MATERIALS_WORD}"
                 f"{'s' if n_mat != 1 else ''}")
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


# Required companion module versions. Files are updated together; loading a
# stale one produces confusing AttributeErrors deep in a callback, so check up
# front and say plainly which file is out of date.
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


def check_module_versions(catalogue=True):
    """Return a list of human-readable problems, empty if everything matches."""
    problems = []
    if catalogue:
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


def program_file(app_class):
    """The file a program was started from - multiphysics.py or app.py - so
    what start-up says names the program it is in (track S, review 1, S5)."""
    module = sys.modules.get(app_class.__module__)
    return os.path.basename(getattr(module, "__file__", "") or "") or "app.py"


def run(app_class):
    program = program_file(app_class)
    stale = check_module_versions(catalogue=app_class.CHECKS_CATALOGUE)
    if stale:
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(
            "Files are out of step",
            f"These files are older than {program} expects:\n\n  "
            + "\n  ".join(stale)
            + "\n\nDownload the matching versions and put them in the same "
              f"folder as {program}, then start again.")
        root.destroy()
        return

    app = app_class()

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
                             f"Details were written to error_log.txt next to {program}.")

    app.report_callback_exception = report
    app.deiconify()
    app.mainloop()
