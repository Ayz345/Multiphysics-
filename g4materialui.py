"""
What a material looks like in Multiphysics' window (stage 7b, M5b; the project owner's
design of 12 October): its swatch and phase, a composition bar by mass, a
periodic table lit for its elements, and a card of its numbers, each with
where it comes from.

Drawn, never written: nothing here changes a mixture, a study or the catalog.
Every number is the backend's (g4props, the reader the engines use) and every
tier word is the backend's (g4props.tier_word, and the value's own tier
beside it - Gate's condition on M5's plan: a `derived` value is never shown
as measured without the word "derived"). Every colour comes from theme.py,
and no colour carries a meaning alone: each element is named in text beside
its colour.
"""

import math
import tkinter as tk
from tkinter import ttk

import g4molecule
import g4props
import theme

# ---------------------------------------------------------------------------
# What is drawn, worked out without a window
# ---------------------------------------------------------------------------

# The periodic table as the design lays it out: (symbol, row, column), rows
# 1-7 the periods, 9 and 10 the lanthanides and actinides.
_PERIODS = [("H", 1, 1), ("He", 1, 18),
            ("Li", 2, 1), ("Be", 2, 2), ("B", 2, 13), ("C", 2, 14), ("N", 2, 15),
            ("O", 2, 16), ("F", 2, 17), ("Ne", 2, 18),
            ("Na", 3, 1), ("Mg", 3, 2), ("Al", 3, 13), ("Si", 3, 14), ("P", 3, 15),
            ("S", 3, 16), ("Cl", 3, 17), ("Ar", 3, 18)]
for _row, _symbols in ((4, "K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn Ga Ge As Se Br Kr"),
                       (5, "Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe"),
                       (6, "Cs Ba La Hf Ta W Re Os Ir Pt Au Hg Tl Pb Bi Po At Rn"),
                       (7, "Fr Ra Ac Rf Db Sg Bh Hs Mt Ds Rg Cn Nh Fl Mc Lv Ts Og")):
    _PERIODS += [(s, _row, c) for c, s in enumerate(_symbols.split(), start=1)]
for _row, _symbols in ((9, "Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu"),
                       (10, "Th Pa U Np Pu Am Cm Bk Cf Es Fm Md No Lr")):
    _PERIODS += [(s, _row, c) for c, s in enumerate(_symbols.split(), start=4)]
TABLE = tuple(_PERIODS)


def element_colour(symbol):
    return theme.ELEMENT_COLOURS.get(symbol, theme.ELEMENT_UNKNOWN)


def percent(fraction):
    return f"{fraction * 100:.1f}%"


def bar_segments(fractions, width):
    """The composition bar: one segment per element by mass, largest first,
    from x 0 to `width`; each with its colour and its text ("Fe 68.0%")."""
    total = sum(fractions.values()) or 1.0
    ranked = sorted(fractions.items(), key=lambda item: (-item[1], item[0]))
    out, done = [], 0.0
    for index, (symbol, amount) in enumerate(ranked):
        share = amount / total
        x0 = round(done * width)
        done += share
        x1 = width if index == len(ranked) - 1 else round(done * width)
        out.append({"symbol": symbol, "fraction": share, "x0": x0, "x1": x1,
                    "colour": element_colour(symbol),
                    "text": f"{symbol} {percent(share)}"})
    return out


def _rgb(colour):
    colour = colour.lstrip("#")
    return tuple(int(colour[i:i + 2], 16) for i in (0, 2, 4))


def blend(colour, level, ground=theme.CANVAS):
    """`colour` laid over `ground` at opacity `level` (0..1), as a hex colour -
    Tk draws no transparency."""
    top, under = _rgb(colour), _rgb(ground)
    mixed = (round(t * level + u * (1 - level)) for t, u in zip(top, under))
    return "#" + "".join(f"{c:02X}" for c in mixed)


def _luminance(colour):
    def channel(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (channel(c) for c in _rgb(colour))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def ink_on(colour):
    """The text colour that reads best on `colour`: graphite or paper."""
    return (theme.TEXT if contrast(theme.TEXT, colour) >= contrast(theme.ON_ACCENT, colour)
            else theme.ON_ACCENT)


def table_cells(fractions):
    """Every cell of the periodic table: lit where the material holds the
    element, `level` brighter for more (the design's 0.45 + 0.55 sqrt(f / the
    largest)), its fill the element's colour at that level over the canvas."""
    total = sum(fractions.values()) or 1.0
    shares = {s: f / total for s, f in fractions.items()}
    most = max(shares.values(), default=1.0) or 1.0
    cells = []
    for symbol, row, column in TABLE:
        share = shares.get(symbol)
        if share is None:
            cells.append({"symbol": symbol, "row": row, "column": column, "lit": False,
                          "level": 0.0, "fill": theme.ELEMENT_ABSENT,
                          "ink": theme.TEXT_FAINT, "fraction": 0.0})
            continue
        level = 0.45 + 0.55 * math.sqrt(share / most)
        fill = blend(element_colour(symbol), level)
        cells.append({"symbol": symbol, "row": row, "column": column, "lit": True,
                      "level": level, "fill": fill, "ink": ink_on(fill),
                      "fraction": share})
    return cells


def label_of(name):
    return name.replace("_", " ").capitalize()


def number_rows(mixture, names, temperature=None):
    """One row per property `names` asks of `mixture`: its value as the
    engines are handed it (g4props.mixture_property), the backend's group
    word (g4props.tier_word) and the value's own tier beside it."""
    rows = []
    for name in names:
        try:
            value = g4props.mixture_property(name, mixture, temperature)
        except Exception:
            value = None
        group = g4props.tier_word(value)
        text = (f"{float(value.value):.4g} {value.unit}".strip()
                if group != "NOT KNOWN" else "-")
        tier = getattr(value, "tier", None) or "none"
        rows.append({"name": name, "label": label_of(name), "text": text,
                     "group": group, "tier": tier})
    return rows


def entry_mixture(entry, library=None):
    """The mixture a catalog or table entry defines, read with the entry's
    own molecules beside `library` - as g4regions reads a named material."""
    own = dict(library or g4molecule.MOLECULES)
    for key, data in (entry.get("molecules") or {}).items():
        own[key] = g4molecule.Molecule.from_dict(data)
    return g4molecule.Mixture.from_dict(entry["mixture"], own)


def phase_of(mixture):
    """The phase a mixture is shown in: the one stated or its material's;
    else its largest part's."""
    if mixture is None:
        return None
    try:
        return mixture.phase or mixture.dominant_phase()
    except Exception:
        return None


def density_text(mixture):
    density = mixture.effective_density()
    return (f"{density:.4g} g/cm3"
            + ("" if mixture.density else " worked out from its parts"))


def rgba(colour, alpha):
    """A hex colour as the preview's "r g b a" (0..1)."""
    return " ".join(f"{c / 255:.6f}" for c in _rgb(colour)) + f" {alpha:g}"


def default_swatch(taken):
    """The first swatch no material in `taken` (colours) wears; the first
    one again when all are worn."""
    for colour in theme.MATERIAL_SWATCHES:
        if colour not in taken:
            return colour
    return theme.MATERIAL_SWATCHES[len(taken) % len(theme.MATERIAL_SWATCHES)]


# ---------------------------------------------------------------------------
# Drawn
# ---------------------------------------------------------------------------

def swatch(parent, colour, phase, size=26, selected=False):
    """A material's colour with its phase's mark: solid plain, liquid two
    waves, gas dots."""
    canvas = tk.Canvas(parent, width=size, height=size, bg=theme.PANEL,
                       highlightthickness=0)
    edge = theme.TEXT if selected else theme.CANVAS_EDGE
    canvas.create_rectangle(1, 1, size - 1, size - 1, fill=colour or theme.ELEMENT_ABSENT,
                            outline=edge, width=2 if selected else 1)
    mark = ink_on(colour or theme.ELEMENT_ABSENT)
    if phase == "liquid":
        for y in (size * 0.42, size * 0.68):
            points = []
            for i in range(9):
                x = 4 + i * (size - 8) / 8
                points += [x, y + (2 if i % 2 else -2)]
            canvas.create_line(*points, fill=mark, smooth=True)
    elif phase == "gas":
        for x, y in ((0.3, 0.3), (0.7, 0.35), (0.45, 0.6), (0.25, 0.75), (0.72, 0.72)):
            canvas.create_oval(x * size - 1.5, y * size - 1.5, x * size + 1.5,
                               y * size + 1.5, fill=mark, outline="")
    return canvas


def bar(parent, fractions, fonts, width=290, height=14):
    """The composition bar and, under it, every element named beside its
    colour."""
    frame = ttk.Frame(parent, style="Page.TFrame")
    canvas = tk.Canvas(frame, width=width, height=height, bg=theme.PANEL,
                       highlightthickness=0)
    canvas.pack(anchor="w")
    segments = bar_segments(fractions, width - 1)
    for s in segments:
        canvas.create_rectangle(s["x0"], 0, max(s["x1"], s["x0"] + 1), height - 1,
                                fill=s["colour"], outline=theme.CANVAS_EDGE)
    legend = ttk.Frame(frame, style="Page.TFrame")
    legend.pack(anchor="w", pady=(3, 0))
    for index, s in enumerate(segments):
        cell = ttk.Frame(legend, style="Page.TFrame")
        cell.grid(row=index // 4, column=index % 4, sticky="w", padx=(0, 10))
        dot = tk.Canvas(cell, width=10, height=10, bg=theme.PANEL, highlightthickness=0)
        dot.create_rectangle(0, 0, 9, 9, fill=s["colour"], outline=theme.CANVAS_EDGE)
        dot.pack(side="left")
        ttk.Label(cell, text=s["text"], style="Muted.TLabel").pack(side="left", padx=(3, 0))
    frame.segments = segments
    return frame


def periodic_table(parent, fractions, fonts, cell=16, high=12):
    """The material's elements lit in the periodic table, brighter for
    more; the symbol written in every cell."""
    width, height = 18 * cell, 10 * high + 4
    canvas = tk.Canvas(parent, width=width, height=height, bg=theme.PANEL,
                       highlightthickness=0)
    font = (fonts.mono, 6) if fonts is not None else ("TkFixedFont", 6)
    cells = table_cells(fractions)
    for c in cells:
        x = (c["column"] - 1) * cell
        y = (c["row"] - 1) * high + (4 if c["row"] >= 9 else 0)
        canvas.create_rectangle(x + 1, y + 1, x + cell - 1, y + high - 1, fill=c["fill"],
                                outline=theme.TEXT if c["lit"] else "")
        canvas.create_text(x + cell / 2, y + high / 2, text=c["symbol"], fill=c["ink"],
                           font=font + (("bold",) if c["lit"] else ()))
    canvas.cells = cells
    return canvas


def number_card(parent, rows, fonts):
    """Each number with its group's badge and the tier's own word beside it;
    and what each group means, in words."""
    grid = ttk.Frame(parent, style="Page.TFrame")
    for index, row in enumerate(rows):
        ttk.Label(grid, text=row["label"]).grid(row=index, column=0, sticky="w",
                                                padx=(0, 8), pady=1)
        ttk.Label(grid, text=row["text"], font=fonts.data_sm if fonts else None).grid(
            row=index, column=1, sticky="e", padx=(0, 8))
        badge = theme.TIER_BADGES[row["group"]]
        tk.Label(grid, text=row["group"], bg=badge, fg=theme.ON_ACCENT, padx=4,
                 font=(fonts.ui, 7, "bold") if fonts else None, width=10).grid(
            row=index, column=2, sticky="w")
        ttk.Label(grid, text=row["tier"], style="Muted.TLabel").grid(
            row=index, column=3, sticky="w", padx=(6, 0))
    return grid


TIER_WORDS = ("MEASURED: measured, or derived from a measurement. ESTIMATE: mixed from "
              "its parts, estimated, or a class's value. YOURS: stated by you. NOT KNOWN: "
              "no value - nothing that needs it can use this material.")
