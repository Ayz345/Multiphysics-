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

# --- materials (stage 7b, M5b) ------------------------------------------------
# How a value is known: the badge colours the backend's group (g4props.tier_word);
# the tier's own word is always written beside it. Each is one of the accents
# above, meaning what it means everywhere; NOT KNOWN is the muted text colour,
# as on the project owner's approved design.
TIER_BADGES = {"MEASURED": NEUTRAL, "ESTIMATE": POSITIVE, "YOURS": BEAM,
               "NOT KNOWN": TEXT_MUTED}

# A material's swatch, picked by the person: g4viz.SERIES, the validated
# categorical palette, in its order (VISUALS.md; the order is what the
# colour-blind check measured). A test holds the two equal.
MATERIAL_SWATCHES = ("#b0660c", "#029897", "#bb584d", "#8c64b7",
                     "#4d8c3e", "#347ec4", "#877d00", "#b35682")

# The standard element colours (Jmol's CPK table), as the project owner's design draws
# the composition bar and the periodic table. They are a published convention,
# not a palette: several are near-white and some pairs a colour-blind reader
# cannot tell apart, so no colour here carries a meaning alone - every element
# is named in text beside its colour, and each mark is outlined.
ELEMENT_COLOURS = {
    "H": "#FFFFFF", "He": "#D9FFFF", "Li": "#CC80FF", "Be": "#C2FF00", "B": "#FFB5B5",
    "C": "#909090", "N": "#3050F8", "O": "#FF0D0D", "F": "#90E050", "Ne": "#B3E3F5",
    "Na": "#AB5CF2", "Mg": "#8AFF00", "Al": "#BFA6A6", "Si": "#F0C8A0", "P": "#FF8000",
    "S": "#FFFF30", "Cl": "#1FF01F", "Ar": "#80D1E3", "K": "#8F40D4", "Ca": "#3DFF00",
    "Sc": "#E6E6E6", "Ti": "#BFC2C7", "V": "#A6A6AB", "Cr": "#8A99C7", "Mn": "#9C7AC7",
    "Fe": "#E06633", "Co": "#F090A0", "Ni": "#50D050", "Cu": "#C88033", "Zn": "#7D80B0",
    "Ga": "#C28F8F", "Ge": "#668F8F", "As": "#BD80E3", "Se": "#FFA100", "Br": "#A62929",
    "Kr": "#5CB8D1", "Rb": "#702EB0", "Sr": "#00FF00", "Y": "#94FFFF", "Zr": "#94E0E0",
    "Nb": "#73C2C9", "Mo": "#54B5B5", "Tc": "#3B9E9E", "Ru": "#248F8F", "Rh": "#0A7D8C",
    "Pd": "#006985", "Ag": "#C0C0C0", "Cd": "#FFD98F", "In": "#A67573", "Sn": "#668080",
    "Sb": "#9E63B5", "Te": "#D47A00", "I": "#940094", "Xe": "#429EB0", "Cs": "#57178F",
    "Ba": "#00C900", "La": "#70D4FF", "Ce": "#FFFFC7", "Pr": "#D9FFC7", "Nd": "#C7FFC7",
    "Pm": "#A3FFC7", "Sm": "#8FFFC7", "Eu": "#61FFC7", "Gd": "#45FFC7", "Tb": "#30FFC7",
    "Dy": "#1FFFC7", "Ho": "#00FF9C", "Er": "#00E675", "Tm": "#00D452", "Yb": "#00BF38",
    "Lu": "#00AB24", "Hf": "#4DC2FF", "Ta": "#4DA6FF", "W": "#2194D6", "Re": "#267DAB",
    "Os": "#266696", "Ir": "#175487", "Pt": "#D0D0E0", "Au": "#FFD123", "Hg": "#B8B8D0",
    "Tl": "#A6544D", "Pb": "#575961", "Bi": "#9E4FB5", "Po": "#AB5C00", "At": "#754F45",
    "Rn": "#428296", "Fr": "#420066", "Ra": "#007D00", "Ac": "#70ABFA", "Th": "#00BAFF",
    "Pa": "#00A1FF", "U": "#008FFF", "Np": "#0080FF", "Pu": "#006BFF", "Am": "#545CF2",
    "Cm": "#785CE3", "Bk": "#8A4FE3", "Cf": "#A136D4", "Es": "#B31FD4", "Fm": "#B31FBA",
    "Md": "#B30DA6", "No": "#BD0D87", "Lr": "#C70066", "Rf": "#CC0059", "Db": "#D1004F",
    "Sg": "#D90045", "Bh": "#E00038", "Hs": "#E6002E", "Mt": "#EB0026",
}
ELEMENT_UNKNOWN = "#8B8F96"   # an element the table has no colour for: TEXT_FAINT
ELEMENT_ABSENT = "#E4E0D7"    # a cell of the periodic table the material lacks: PANEL_HI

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
