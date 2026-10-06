"""
The geometry panel's preview has room at every size the window can take.

    python tests/test_geometry_preview_room.py

Track S, mend 4 (a defect of main, made total by S2b). The panel packed its
table side first, and that side asks for the width of its row of buttons. At
the default 1200x900 the preview kept 92 px on main, too few for its 3D switch,
which was never placed; S2b's "Materials..." widened the row past the window
and the preview was not placed at all. In Multiphysics this preview is the only
3-D view before a run. It is now packed first, on the right; the two button
rows start a new line where the next control does not fit, and they are packed
from the bottom ahead of the table, so a short window shortens the table, not
the rows. The table's short columns keep at least their heading's width.

The minimum is the window's own, 1120x820 (mend 5: below 1120 px the flow's
wide card ran past the window whatever this panel did).

Each size is the window's first: a withdrawn window takes only the first size
it is given, so the program's own geometry("1200x900") is answered with the
size under test. Nothing is shown on screen.
"""

import ctypes
import os
import sys
import tkinter as tk
import unittest
from tkinter import font as tkfont, ttk
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import g4interview
import g4spatialpage
import multiphysics


def maximised():
    """The work area less a title bar: near enough what a maximised window gets."""
    try:
        from ctypes import wintypes
        rect = wintypes.RECT()
        ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(rect), 0)
        return rect.right - rect.left, rect.bottom - rect.top - 31
    except (AttributeError, OSError):
        return 1707, 988


SIZES = {"minimum": (1120, 820), "default": (1200, 900),
         "between": (1450, 950), "maximised": maximised()}


def buttons(widget):
    """The buttons under a widget that are meant to be seen: a frame no
    geometry manager holds (the motion bar, until a body moves) is skipped."""
    found = []
    for child in widget.winfo_children():
        if not child.winfo_manager():
            continue
        if isinstance(child, (ttk.Button, ttk.Radiobutton, ttk.Menubutton)):
            found.append(child)
        found.extend(buttons(child))
    return found


class ThePreviewHasRoom(unittest.TestCase):

    def open_at(self, size):
        geometry = tk.Wm.wm_geometry

        def sized(window, spec=None):
            if spec == "1200x900" and isinstance(window, tk.Tk):
                spec = "%dx%d" % size
            return geometry(window, spec)

        with patch.object(tk.Wm, "wm_geometry", sized), patch.object(tk.Wm, "geometry", sized):
            app = multiphysics.MultiphysicsApp()
        app.withdraw()
        self.addCleanup(app.destroy)
        for kind in ("showerror", "showinfo", "showwarning"):
            p = patch(f"tkinter.messagebox.{kind}")
            p.start()
            self.addCleanup(p.stop)
        path = os.path.join(ROOT, "examples", "engines", "wall_placed_study.json")
        with patch.object(g4interview.filedialog, "askopenfilename", return_value=path):
            app.interview._open_study()
        app.interview.current = "geometry"
        app.interview._render()
        app.update()
        self.assertEqual((app.winfo_width(), app.winfo_height()), size)
        return app

    def place(self, app, widget):
        """Where the widget sits in the window, and its size; 1x1 if never placed.

        Summed parent by parent: a withdrawn window's canvas reports a root
        position of 0, so winfo_rootx cannot be trusted here."""
        x = y = 0
        w = widget
        while w is not app:
            x, y = x + w.winfo_x(), y + w.winfo_y()
            w = w.nametowidget(w.winfo_parent())
        return x, y, widget.winfo_width(), widget.winfo_height()

    def assertInside(self, app, widget, name):
        x, y, w, h = self.place(app, widget)
        self.assertGreater(w, 1, f"{name} is not placed")
        self.assertGreater(h, 1, f"{name} is not placed")
        self.assertGreaterEqual(x, 0, f"{name} starts left of the window")
        self.assertLessEqual(x + w, app.winfo_width(), f"{name} runs past the window's right edge")
        self.assertLessEqual(y + h, app.winfo_height(), f"{name} runs past the window's bottom")

    def test_the_preview_and_its_3d_switch_are_placed(self):
        for label, size in SIZES.items():
            with self.subTest(size=label):
                app = self.open_at(size)
                preview = app.system_workspace.geo_preview
                frame = preview.master
                self.assertInside(app, frame, "the PREVIEW frame")
                self.assertGreaterEqual(frame.winfo_width(), 400, "the PREVIEW frame is narrow")
                self.assertInside(app, preview, "the preview canvas")
                switch = [b for b in buttons(frame) if b.cget("text") == "3D"]
                self.assertEqual(len(switch), 1)
                self.assertInside(app, switch[0], "the 3D switch")

    def test_every_control_of_the_panel_is_inside_the_window(self):
        for label, size in SIZES.items():
            with self.subTest(size=label):
                app = self.open_at(size)
                ws = app.system_workspace
                ws._select_body(ws.geo_tree.item(ws.geo_tree.get_children()[0], "text"))
                app.update()
                panel = ws.geo_preview.master.master
                # Piece 2, M1: the body's own controls moved into the body
                # panel, which scrolls (test_the_body_panel_scrolls_to_every_control
                # holds them); the rest are held here. Old: 16 or more controls
                # of the table side -> new: 10 or more outside the panel's scroll.
                inner = str(ws.body_panel.inner)
                controls = [c for c in buttons(panel) if not str(c).startswith(inner)]
                self.assertGreaterEqual(len(controls), 10)
                for control in controls:
                    self.assertInside(app, control, repr(control.cget("text")))

    def test_the_body_panel_scrolls_to_every_control(self):
        # Piece 2, M1: the selected body is edited in a panel beside the view;
        # it is placed inside the window, and its scroll reaches all it holds.
        for label, size in SIZES.items():
            with self.subTest(size=label):
                app = self.open_at(size)
                ws = app.system_workspace
                for item in ws.geo_tree.get_children():
                    ws.geo_tree.selection_set(item)
                    app.update()
                    body = ws.body_panel
                    self.assertInside(app, body, "the body panel")
                    self.assertGreater(body.canvas.winfo_height(), 200)
                    self.assertEqual(body.current, ws.geo_tree.item(item, "text"))
                    region = [float(v) for v in body.canvas.cget("scrollregion").split()]
                    self.assertGreaterEqual(region[3] - region[1],
                                            body.inner.winfo_reqheight())
                    for control in buttons(body.inner):
                        x, _y, w, _h = self.place(app, control)
                        canvas_x = self.place(app, body.canvas)[0]
                        self.assertLessEqual(x + w, canvas_x + body.canvas.winfo_width(),
                                             repr(control.cget("text")))

    def test_a_row_wraps_only_where_it_does_not_fit(self):
        for label, size in SIZES.items():
            with self.subTest(size=label):
                app = self.open_at(size)
                tree = app.system_workspace.geo_tree
                rows = [r for r in tree.master.pack_slaves() if isinstance(r, g4spatialpage.WrapRow)]
                self.assertEqual(len(rows), 2)
                for row in rows:
                    kids = [c for c in buttons(row)]
                    # A line is told by its controls' middles: pack centres
                    # controls of different heights on one line.
                    lines = len({self.place(app, c)[1] + c.winfo_height() // 2 for c in kids})
                    need = sum(c.winfo_reqwidth() for c in kids)
                    if need + 8 * len(kids) <= row.winfo_width():
                        self.assertEqual(lines, 1, f"{label}: a row that fits was wrapped")
                    elif need > row.winfo_width():
                        self.assertGreater(lines, 1, f"{label}: a row that does not fit was not wrapped")

    def test_the_wrap_settles(self):
        # A wrap changes the row's height, which raises another <Configure>:
        # the layout must come to rest, not run again on every event.
        for label, size in SIZES.items():
            with self.subTest(size=label):
                app = self.open_at(size)
                tree = app.system_workspace.geo_tree
                rows = [r for r in tree.master.pack_slaves() if isinstance(r, g4spatialpage.WrapRow)]
                settled = [getattr(r, "layouts", None) for r in rows]
                self.assertNotIn(None, settled, "the rows do not wrap")
                for count in settled:
                    self.assertLessEqual(count, 3)
                for _ in range(5):
                    app.event_generate("<Configure>")
                    for row in rows:
                        row.event_generate("<Configure>")
                    app.update()
                self.assertEqual([r.layouts for r in rows], settled)


    def test_the_short_columns_keep_their_heading(self):
        # Tk shrinks a narrow table's columns evenly, then takes the rest from
        # the right end; a short column must not shrink past its heading.
        app = self.open_at(SIZES["default"])
        tree = app.system_workspace.geo_tree
        heading = tkfont.Font(font=ttk.Style(tree).lookup("Treeview.Heading", "font"))
        for key in ("shape", "volume", "mass", "T"):
            with self.subTest(column=key):
                text = tree.heading(key, "text")
                self.assertGreaterEqual(int(tree.column(key, "minwidth")),
                                        heading.measure(text), text)
                self.assertLessEqual(int(tree.column(key, "minwidth")),
                                     int(tree.column(key, "width")), text)
        self.assertEqual(len(tree["columns"]), 7, "a column was dropped")


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    outcome = unittest.TextTestRunner(verbosity=2).run(suite)
    if outcome.wasSuccessful():
        print("THE PREVIEW HAS ROOM AT EVERY SIZE")
    sys.exit(0 if outcome.wasSuccessful() else 1)
