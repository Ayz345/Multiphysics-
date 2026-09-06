"""
theme.py - visual identity for the Geant4 Project Builder.

Design direction: a paper lab notebook with instruments set into it. Warm light
ground, graphite text, hairline seams, monospace for anything numeric, and a
small set of accent hues that each mean one thing.

Why warm, and why several hues
------------------------------
The old palette was cyan on blue-black, and every neutral in it was blue-tinted
as well - so a page of tables, labels and separators all leaned the same way and
the whole app read as one colour. The fix is not a brighter accent. It is a
ground that is deliberately *not* blue, so colour on top of it registers as a
signal rather than as more of the same, and enough distinct hues that a warning
does not look like a heading.

Five accents, one job each:

    teal    what you press, where the focus is, and the beam itself
    moss    it worked, it was measured, it is settled
    ochre   caution - an estimate, a default, a thing worth checking
    brick   an error, or a limit exceeded
    plum    sensitive volumes, and anything external to the model

Instrument surfaces - the geometry preview, the plots, the log panels - sit on a
slightly cooler and slightly darker ground than the paper around them, so they
read as inset panels rather than as more page.

Tkinter note: only the 'clam' ttk theme honours background colours on most
platforms. The native Windows themes silently ignore them, which is why every
style here is built on top of clam rather than the platform default.
"""

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

# --- palette -------------------------------------------------------------
# Neutrals carry a slight warm bias on purpose. A pure grey beside a teal accent
# reads as cold and unconsidered; a warm one reads as paper.
BG          = "#EDEAE3"   # window ground
PANEL       = "#FBFAF7"   # cards and page surfaces
PANEL_HI    = "#E4E0D7"   # raised rows, inputs, hover
RAIL        = "#E0DBCF"   # navigation rail and header
HAIRLINE    = "#CFCABE"   # 1px separators

TEXT        = "#23262A"   # primary text, warm graphite
TEXT_MUTED  = "#61656C"   # labels, help text
TEXT_FAINT  = "#8B8F96"   # disabled

BEAM        = "#0B6B74"   # teal  - primary action, beam axis, focus
POSITIVE    = "#96590F"   # ochre - caution, secondary action
NEUTRAL     = "#37702F"   # moss  - success, "found", measured
DANGER      = "#B23A32"   # brick - errors
VIOLET      = "#65479B"   # plum  - sensitive volumes, external things

# Pressed and hovered states, and the wash behind a selection.
HOVER       = "#DAD5C9"   # a control under the pointer
SELECT_BG   = "#CFE3E5"   # selected row or selected text: a teal wash
ACCENT_SOFT = "#DDEAEB"   # a panel tinted by the accent, for emphasis
ON_ACCENT   = "#FBFAF7"   # text sitting on a filled accent

# Instrument surfaces: the preview, the plots, the log panels.
CANVAS      = "#F2F0E9"   # the drawing surface itself
CANVAS_GRID = "#DFDACE"   # gridlines, faint structure
CANVAS_EDGE = "#B9B3A3"   # axes, frames, the World box

# --- fonts ---------------------------------------------------------------
_UI_STACK   = ["Segoe UI", "Inter", "Helvetica Neue", "DejaVu Sans", "Arial"]
_MONO_STACK = ["Cascadia Mono", "Consolas", "SF Mono", "DejaVu Sans Mono", "Courier New"]


def _pick(root, candidates, fallback):
    available = set(tkfont.families(root))
    for name in candidates:
        if name in available:
            return name
    return fallback


class Fonts:
    """Resolved font tuples. Built once, after a root window exists."""

    def __init__(self, root):
        ui = _pick(root, _UI_STACK, "TkDefaultFont")
        mono = _pick(root, _MONO_STACK, "TkFixedFont")
        self.ui = ui
        self.mono = mono

        self.display = (ui, 17, "bold")     # page titles
        self.heading = (ui, 11, "bold")     # section headings
        self.body    = (ui, 10)
        self.small   = (ui, 9)
        self.label   = (ui, 9)              # field labels
        self.data    = (mono, 10)           # numeric entries, readouts
        self.data_sm = (mono, 9)
        self.log     = (mono, 9)
        self.step_no = (mono, 9, "bold")    # step numbers in the rail
        self.rail    = (ui, 10)


def apply(root):
    """Style every ttk widget class. Returns the resolved Fonts object."""
    fonts = Fonts(root)
    root.configure(bg=BG)

    style = ttk.Style(root)
    style.theme_use("clam")

    # Containers
    style.configure("TFrame", background=PANEL)
    style.configure("Page.TFrame", background=PANEL)
    style.configure("Rail.TFrame", background=RAIL)
    style.configure("Card.TFrame", background=PANEL_HI)
    style.configure("Bar.TFrame", background=RAIL)

    # Text
    style.configure("TLabel", background=PANEL, foreground=TEXT, font=fonts.body)
    style.configure("Display.TLabel", background=PANEL, foreground=TEXT,
                    font=fonts.display)
    style.configure("Heading.TLabel", background=PANEL, foreground=TEXT,
                    font=fonts.heading)
    style.configure("Muted.TLabel", background=PANEL, foreground=TEXT_MUTED,
                    font=fonts.small)
    style.configure("Field.TLabel", background=PANEL, foreground=TEXT_MUTED,
                    font=fonts.label)
    # For a field that will not parse. DANGER is already one of the five
    # accents and already means exactly this everywhere else.
    style.configure("Danger.TLabel", background=PANEL, foreground=DANGER,
                    font=fonts.small)
    style.configure("Card.TLabel", background=PANEL_HI, foreground=TEXT,
                    font=fonts.body)
    style.configure("CardMuted.TLabel", background=PANEL_HI, foreground=TEXT_MUTED,
                    font=fonts.small)
    style.configure("Status.TLabel", background=RAIL, foreground=TEXT_MUTED,
                    font=fonts.small)

    # Entries
    style.configure("TEntry",
                    fieldbackground=PANEL_HI, background=PANEL_HI,
                    foreground=TEXT, insertcolor=BEAM,
                    bordercolor=HAIRLINE, lightcolor=HAIRLINE, darkcolor=HAIRLINE,
                    borderwidth=1, padding=5)
    style.map("TEntry",
              bordercolor=[("focus", BEAM)],
              lightcolor=[("focus", BEAM)],
              darkcolor=[("focus", BEAM)])
    style.configure("Data.TEntry", font=fonts.data)

    # Combobox
    style.configure("TCombobox",
                    fieldbackground=PANEL_HI, background=PANEL_HI,
                    foreground=TEXT, arrowcolor=TEXT_MUTED,
                    bordercolor=HAIRLINE, lightcolor=HAIRLINE, darkcolor=HAIRLINE,
                    borderwidth=1, padding=4)
    style.map("TCombobox",
              fieldbackground=[("readonly", PANEL_HI), ("disabled", PANEL)],
              foreground=[("disabled", TEXT_FAINT)],
              bordercolor=[("focus", BEAM)],
              arrowcolor=[("active", BEAM)])
    root.option_add("*TCombobox*Listbox.background", PANEL_HI)
    root.option_add("*TCombobox*Listbox.foreground", TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", BEAM)
    root.option_add("*TCombobox*Listbox.selectForeground", ON_ACCENT)

    # Buttons
    style.configure("TButton",
                    background=PANEL_HI, foreground=TEXT,
                    bordercolor=HAIRLINE, lightcolor=PANEL_HI, darkcolor=PANEL_HI,
                    focuscolor=BEAM, borderwidth=1, padding=(12, 7),
                    font=fonts.body)
    style.map("TButton",
              background=[("active", HOVER), ("disabled", BG)],
              foreground=[("disabled", TEXT_FAINT)],
              bordercolor=[("active", BEAM)])

    style.configure("Accent.TButton",
                    background=BEAM, foreground=ON_ACCENT,
                    lightcolor=BEAM, darkcolor=BEAM, bordercolor=BEAM,
                    font=(fonts.ui, 10, "bold"), padding=(14, 8))
    style.map("Accent.TButton",
              background=[("active", "#0E838E"), ("disabled", PANEL_HI)],
              foreground=[("disabled", TEXT_FAINT)],
              lightcolor=[("disabled", PANEL_HI)],
              darkcolor=[("disabled", PANEL_HI)],
              bordercolor=[("disabled", PANEL_HI)])

    style.configure("Go.TButton",
                    background=NEUTRAL, foreground=ON_ACCENT,
                    lightcolor=NEUTRAL, darkcolor=NEUTRAL, bordercolor=NEUTRAL,
                    font=(fonts.ui, 10, "bold"), padding=(14, 8))
    style.map("Go.TButton",
              background=[("active", "#428A38"), ("disabled", PANEL_HI)],
              foreground=[("disabled", TEXT_FAINT)],
              lightcolor=[("disabled", PANEL_HI)],
              darkcolor=[("disabled", PANEL_HI)],
              bordercolor=[("disabled", PANEL_HI)])

    style.configure("Stop.TButton",
                    background=PANEL_HI, foreground=DANGER,
                    bordercolor=HAIRLINE, lightcolor=PANEL_HI, darkcolor=PANEL_HI,
                    padding=(12, 7))
    style.map("Stop.TButton",
              background=[("active", "#F4E1DE"), ("disabled", BG)],
              foreground=[("disabled", TEXT_FAINT)],
              bordercolor=[("active", DANGER)])

    style.configure("Small.TButton", padding=(9, 5), font=fonts.small)

    # Checkbutton / Radiobutton
    for cls in ("TCheckbutton", "TRadiobutton"):
        style.configure(cls, background=PANEL, foreground=TEXT,
                        font=fonts.body, focuscolor=BEAM,
                        indicatorcolor=PANEL_HI, indicatorbackground=PANEL_HI,
                        bordercolor=HAIRLINE)
        style.map(cls,
                  background=[("active", PANEL)],
                  foreground=[("disabled", TEXT_FAINT)],
                  indicatorcolor=[("selected", BEAM), ("disabled", PANEL)])
    style.configure("Card.TCheckbutton", background=PANEL_HI)

    # Treeview
    style.configure("Treeview",
                    background=PANEL_HI, fieldbackground=PANEL_HI,
                    foreground=TEXT, bordercolor=HAIRLINE, borderwidth=0,
                    rowheight=26, font=fonts.body)
    style.configure("Treeview.Heading",
                    background=PANEL, foreground=TEXT_MUTED,
                    font=(fonts.ui, 9, "bold"), relief="flat", padding=(8, 6),
                    bordercolor=HAIRLINE)
    style.map("Treeview.Heading", background=[("active", PANEL_HI)])
    style.map("Treeview",
              background=[("selected", SELECT_BG)],
              foreground=[("selected", TEXT)])

    # Scrollbars
    style.configure("Vertical.TScrollbar",
                    background=PANEL_HI, troughcolor=BG, bordercolor=BG,
                    arrowcolor=TEXT_MUTED, width=12)
    style.map("Vertical.TScrollbar", background=[("active", HOVER)])
    style.configure("Horizontal.TScrollbar",
                    background=PANEL_HI, troughcolor=BG, bordercolor=BG,
                    arrowcolor=TEXT_MUTED)

    # Separators, notebooks, labelframes
    style.configure("TSeparator", background=HAIRLINE)
    style.configure("TLabelframe", background=PANEL, bordercolor=HAIRLINE,
                    lightcolor=PANEL, darkcolor=PANEL)
    style.configure("TLabelframe.Label", background=PANEL, foreground=TEXT_MUTED,
                    font=(fonts.ui, 9, "bold"))
    style.configure("TProgressbar", background=BEAM, troughcolor=PANEL_HI,
                    bordercolor=HAIRLINE, lightcolor=BEAM, darkcolor=BEAM)

    return fonts


# --- small helpers -------------------------------------------------------

def hairline(parent, orient="horizontal"):
    """A 1px separator that reads as a panel seam rather than a border."""
    if orient == "horizontal":
        return tk.Frame(parent, height=1, bg=HAIRLINE)
    return tk.Frame(parent, width=1, bg=HAIRLINE)


def style_listbox(widget):
    widget.configure(
        bg=PANEL_HI, fg=TEXT,
        selectbackground=BEAM, selectforeground=ON_ACCENT,
        highlightthickness=1, highlightbackground=HAIRLINE, highlightcolor=BEAM,
        borderwidth=0, activestyle="none")


def style_text(widget, fonts):
    widget.configure(
        bg=CANVAS, fg=TEXT, insertbackground=BEAM,
        selectbackground=SELECT_BG, selectforeground=TEXT,
        highlightthickness=1, highlightbackground=HAIRLINE, highlightcolor=HAIRLINE,
        borderwidth=0, font=fonts.log, padx=10, pady=8)


def style_dialog(win):
    win.configure(bg=PANEL)
