"""
g4viz.py - what a run looks like.

A run already knows far more than it shows. `Result` carries scalar histories,
`g4engine.Field` profiles, `g4meshfield.MeshField` values on real meshes, the
conservation residuals, the coupling residual at every boundary and the
provenance of the code that produced all of it. Until this module there were
two pictures of any of that: a time-series plot, and bodies tinted by one
number each. A pellet solved on 4,665 tetrahedra arrived on screen as two
digits.

This is the drawing layer for the rest of it. It has no dependencies, it does
not import tkinter, and nothing in it touches application state - a figure is a
function of data. That buys three things at once:

    the app          `g4viewui` draws the same figures on a tk.Canvas, using
                     the ramps and the mesh geometry worked out here, so the
                     window and the exported file cannot disagree
    a headless run   a scenario script, a check in `tests/`, or a batch on a
                     machine with no display can write the same pictures
    a file to keep   SVG is text, it scales, it diffs, and it opens in a
                     browser without this app installed

What it deliberately does not do is own a 3-D viewer. A slice and a surface
view are here because a question like "where is it hottest" should be
answerable without leaving the app; anything past that is what ParaView is
for, and `g4vtk` writes the file it opens.

Colour
------
The four jobs colour does here are kept apart, because mixing them is how a
chart lies:

    identity    which signal a line is - `SERIES`, eight inks in a fixed
                order, never cycled and never re-assigned when a filter
                changes which signals are shown
    magnitude   how much - `SEQUENTIAL`, one hue running light to dark
    polarity    which side of zero - `DIVERGING`, two hues about a neutral
                grey, for residuals and for one run minus another
    state       converged, open, refused - the theme's own accents

`SERIES` is checked, not chosen by eye. All eight sit inside the OKLCH
lightness band, clear the chroma floor, hold at least 3:1 against the plot
surface, and no two neighbours collapse under simulated protanopia or
deuteranopia - the worst adjacent pair is dE 10.6 against a target of 8, where
the palette these replace had a pair at 2.9 and was unreadable to a red-green
colourblind reader. Re-derive any of that with the command in VISUALS.md
rather than trusting this paragraph.

`SEQUENTIAL` is one hue with monotone lightness on purpose. The ramp it
replaces ran blue-teal-green-olive-ochre-red, which is a rainbow: it invents
boundaries where the data is smooth, it is not ordered without its legend, and
it collapses in greyscale. Its light end is lighter than a 2:1 contrast floor
would allow for a thin mark, which is fine for the one job it has - filling
areas large enough to read, beside a colour bar that states the numbers - and
is the reason nothing thin is ever drawn in it.
"""

import math

MODULE_VERSION = 1


# ---------------------------------------------------------------------------
# Colour
# ---------------------------------------------------------------------------

# Identity. Fixed order: ochre, teal, brick, plum, moss, blue, olive, magenta.
# The order is the colourblind-safety mechanism, so it does not get sorted.
SERIES = ["#b0660c", "#029897", "#bb584d", "#8c64b7",
          "#4d8c3e", "#347ec4", "#877d00", "#b35682"]

# Magnitude. One hue, light to dark, eight steps with an even lightness tread.
SEQUENTIAL = ["#f2c7ad", "#f1ab80", "#e99057", "#de7629",
              "#c96100", "#ae5300", "#934500", "#793800"]

# Polarity. Two hues about a neutral grey; the grey is the zero and the arms
# are symmetric, so a residual's sign is visible before its size is read.
DIVERGING = ["#0465af", "#3284d0", "#67a3e0", "#9cc2ea", "#E9E7E0",
             "#e8ada5", "#da8378", "#c65a4f", "#a43c33"]

# The instrument surfaces, repeated here rather than imported: this module
# stays free of tkinter so that it runs where there is no display.
SURFACE = "#F2F0E9"
GRID = "#DFDACE"
EDGE = "#B9B3A3"
HAIRLINE = "#CFCABE"
INK = "#23262A"
INK_MUTED = "#61656C"
INK_FAINT = "#8B8F96"
PANEL = "#FBFAF7"


def _hex_to_rgb(colour):
    colour = colour.lstrip("#")
    return tuple(int(colour[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def _rgb_to_hex(rgb):
    return "#" + "".join(f"{max(0, min(255, round(c * 255))):02x}" for c in rgb)


def sample(ramp, fraction):
    """A colour from a ramp at 0..1, interpolated between its steps.

    Interpolation is in sRGB rather than a perceptual space on purpose: the
    steps are already evenly spaced in OKLCH lightness, so the tread between
    two of them is short enough that the difference does not show, and this
    way the module needs no colour-space machinery to draw a legend.
    """
    if fraction != fraction:                                   # NaN
        return "#b8b2a6"
    fraction = min(max(float(fraction), 0.0), 1.0)
    position = fraction * (len(ramp) - 1)
    low = min(int(position), len(ramp) - 2)
    blend = position - low
    a, b = _hex_to_rgb(ramp[low]), _hex_to_rgb(ramp[low + 1])
    return _rgb_to_hex(tuple(x * (1 - blend) + y * blend for x, y in zip(a, b)))


def ramp_colour(fraction, alpha=0.62):
    """A magnitude colour as the 'r g b a' string the geometry preview wants.

    The preview speaks a different colour dialect to the plots, so the one
    ramp is converted here rather than defined twice. A body tinted in the
    3-D view and a cell in a slice are then the same colour for the same
    number, which is the only reason the two views can be read together.
    """
    if fraction != fraction:
        return "0.4 0.4 0.4 0.35"
    rgb = _hex_to_rgb(sample(SEQUENTIAL, fraction))
    return " ".join(f"{c:.3f}" for c in rgb) + f" {alpha:g}"


def mix(colour, into, amount):
    """`amount` of `into` blended into `colour`, both as #rrggbb.

    Tk has no alpha channel on a canvas item, so a fill that wants to sit
    lightly on the surface has to be mixed against it rather than made
    transparent. The alternative tk offers is a stipple, which is a dither
    pattern: at any size it reads as a texture carrying meaning, and it
    carries none.
    """
    a, b = _hex_to_rgb(colour), _hex_to_rgb(into)
    amount = min(max(float(amount), 0.0), 1.0)
    return _rgb_to_hex(tuple(x * (1 - amount) + y * amount
                             for x, y in zip(a, b)))


def series_colour(index):
    """The ink for the nth signal. Assigned, never cycled into a ninth hue."""
    return SERIES[index % len(SERIES)]


# ---------------------------------------------------------------------------
# Reading a signal's name
# ---------------------------------------------------------------------------

# The rank suffixes `g4system` puts between a quantity and its body. A scalar
# port has none; the other two say what shape the value on the wire is.
RANK_SUFFIXES = {"profile": "profile", "mesh": "mesh_field"}


def read_signal(name):
    """Pull a signal name apart: (block, quantity, rank, body).

    Signals arrive as `block.quantity@body` for a scalar, with `.profile` or
    `.mesh` in front of the `@` for the other two ranks, and as `block:state`
    for a state. Every caller that wants to label a figure was otherwise
    guessing at this with `split(".")[-1]`, which turns
    `engine_meshfem_per_step.temperature.mesh@Fuel` into `mesh` and puts the
    wrong word on the colour bar.

    Anything unrecognised comes back whole as the quantity, because a label
    that is too long is a nuisance and a label that is confidently wrong is a
    defect.
    """
    text = str(name)
    if ":" in text and "." not in text.split(":", 1)[0]:
        block, state = text.split(":", 1)
        return block, state, "state", None
    body = None
    if "@" in text:
        text, body = text.rsplit("@", 1)
    parts = text.split(".")
    rank = "scalar"
    if len(parts) > 1 and parts[-1] in RANK_SUFFIXES:
        rank = RANK_SUFFIXES[parts.pop()]
    if len(parts) >= 2:
        return ".".join(parts[:-1]), parts[-1], rank, body
    return None, parts[0] if parts else text, rank, body


# Port names that say nothing about what is on the wire. A block with one
# output calls it this, so the block's own name is the informative half.
GENERIC_PORTS = {"out", "value", "result"}


def label_of(name):
    """The short, readable form of a signal name, for a legend or an axis."""
    block, quantity, rank, body = read_signal(name)
    if quantity in GENERIC_PORTS and block:
        quantity = block.replace("_", " ")
    where = f" in {body}" if body else ""
    shape = "" if rank in ("scalar", "state") else f" ({rank.replace('_', ' ')})"
    return f"{quantity}{where}{shape}"


# ---------------------------------------------------------------------------
# Numbers on an axis
# ---------------------------------------------------------------------------

def fmt(value, places=4):
    """Compact enough for an axis, honest enough for a readout."""
    if value is None:
        return "-"
    try:
        value = float(value)
    except (TypeError, ValueError):
        return str(value)
    if value != value:
        return "nan"
    if value in (float("inf"), float("-inf")):
        return "inf" if value > 0 else "-inf"
    size = abs(value)
    if size == 0:
        return "0"
    if size >= 1e5 or size < 1e-3:
        return f"{value:.{places - 1}g}"
    if size >= 100:
        return f"{value:.1f}"
    return f"{value:.{places}g}"


def time_text(seconds):
    """A duration in whatever unit makes it readable."""
    if seconds >= 86400:
        return f"{seconds / 86400:.3g} d"
    if seconds >= 3600:
        return f"{seconds / 3600:.3g} h"
    if seconds >= 120:
        return f"{seconds / 60:.3g} min"
    return f"{seconds:.4g} s"


def nice_ticks(low, high, count=5):
    """Round numbers spanning a range, the way a ruler is divided."""
    if not (math.isfinite(low) and math.isfinite(high)) or high <= low:
        return [low] if math.isfinite(low) else [0.0]
    raw = (high - low) / max(count, 1)
    magnitude = 10 ** math.floor(math.log10(raw))
    for step in (1, 2, 2.5, 5, 10):
        if raw <= step * magnitude:
            spacing = step * magnitude
            break
    else:                                                      # pragma: no cover
        spacing = 10 * magnitude
    first = math.ceil(low / spacing) * spacing
    ticks, value = [], first
    while value <= high + spacing * 1e-9:
        ticks.append(0.0 if abs(value) < spacing * 1e-9 else value)
        value += spacing
    return ticks


def log_ticks(low, high):
    """Decade marks across a positive range, thinned when there are many."""
    low = max(low, 1e-300)
    if high <= low:
        return [low]
    first, last = math.floor(math.log10(low)), math.ceil(math.log10(high))
    decades = list(range(int(first), int(last) + 1))
    stride = max(1, len(decades) // 6)
    return [10.0 ** d for d in decades[::stride]]


class Scale:
    """One axis: a range of values, a range of pixels, and log or not.

    Kept as an object because every figure here needs two of them and the
    same three mistakes - an empty range, a log axis reaching zero, an
    inverted screen axis - are worth making impossible once.
    """

    def __init__(self, low, high, pixel_low, pixel_high, log=False):
        self.log = bool(log)
        if self.log:
            low = max(low, 1e-300)
            high = max(high, low * 10)
        if not math.isfinite(low) or not math.isfinite(high):
            low, high = 0.0, 1.0
        if high <= low:
            pad = abs(low) * 0.1 or 1.0
            low, high = low - pad, high + pad
        self.low, self.high = low, high
        self.pixel_low, self.pixel_high = pixel_low, pixel_high

    def __call__(self, value):
        """Pixels for a value, or None where it cannot be drawn."""
        try:
            value = float(value)
        except (TypeError, ValueError):
            return None
        if value != value or value in (float("inf"), float("-inf")):
            return None
        if self.log:
            if value <= 0:
                return None
                                                               # unreachable pad
            fraction = ((math.log10(value) - math.log10(self.low))
                        / (math.log10(self.high) - math.log10(self.low)))
        else:
            fraction = (value - self.low) / (self.high - self.low)
        return self.pixel_low + fraction * (self.pixel_high - self.pixel_low)

    def invert(self, pixel):
        """The value at a pixel - what a cursor is pointing at."""
        span = self.pixel_high - self.pixel_low
        fraction = 0.0 if span == 0 else (pixel - self.pixel_low) / span
        if self.log:
            decades = math.log10(self.high) - math.log10(self.low)
            return 10 ** (math.log10(self.low) + fraction * decades)
        return self.low + fraction * (self.high - self.low)

    def ticks(self, count=5):
        return (log_ticks(self.low, self.high) if self.log
                else nice_ticks(self.low, self.high, count))


def span_of(values, pad=0.06, log=False):
    """The range a set of numbers wants an axis to cover."""
    usable = [v for v in values
              if isinstance(v, (int, float)) and math.isfinite(v)
              and (not log or v > 0)]
    if not usable:
        return (1e-3, 1.0) if log else (0.0, 1.0)
    low, high = min(usable), max(usable)
    if log:
        return low, high
    if low == high:
        margin = abs(low) * 0.1 or 1.0
        return low - margin, high + margin
    margin = (high - low) * pad
    return low - margin, high + margin


# ---------------------------------------------------------------------------
# Mesh geometry - shared by every renderer, so a slice is cut once
# ---------------------------------------------------------------------------

# Which corners of a cell make each of its faces. Only the shapes whose
# boundary can be walked are listed; anything else falls back to its points.
_FACES = {
    "tetra": ((0, 1, 2), (0, 1, 3), (0, 2, 3), (1, 2, 3)),
    "hexahedron": ((0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4),
                   (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)),
    "wedge": ((0, 1, 2), (3, 4, 5), (0, 1, 4, 3), (1, 2, 5, 4), (2, 0, 3, 5)),
    "triangle": ((0, 1, 2),),
    "quad": ((0, 1, 2, 3),),
}

# The six edges of a tetrahedron, as corner pairs. Marching a plane through
# one is a matter of which of these the plane crosses.
_TET_EDGES = ((0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3))


def boundary_facets(mesh):
    """The outside of a mesh: faces belonging to exactly one cell.

    A tetrahedral mesh of a pellet is a few thousand cells and a few hundred
    of its faces are on the surface. Drawing all four faces of every cell
    would be twenty times the work for a picture in which nineteen twentieths
    of it is hidden, so the interior is dropped here, once, and every view
    downstream draws a shell.

    Returns [(corner indices, the cell it belongs to)].
    """
    pattern = _FACES.get(mesh.cell_type)
    if pattern is None:
        return []
    seen = {}
    for index, cell in enumerate(mesh.cells):
        for face in pattern:
            corners = tuple(cell[i] for i in face)
            key = tuple(sorted(corners))
            if key in seen:
                seen[key] = None                      # shared: an interior face
            else:
                seen[key] = (corners, index)
    return [v for v in seen.values() if v is not None]


# The order a value's components are stored in, as `g4meshfield` defines it.
# Repeated rather than imported so this module keeps no dependencies.
VECTOR_ORDER = ("x", "y", "z")
TENSOR_ORDER = ("xx", "yy", "zz", "xy", "yz", "xz")


def _scalar_only(field, what):
    """Refuse a field with more than one number per place.

    A stress tensor from CalculiX is six numbers at every node, stored as one
    flat list six times as long as the mesh has points. Read as one number per
    point, the first sixth of that list is drawn at the nodes - xx of one node
    beside xy of another - and the picture that results looks exactly as
    convincing as a right one. So nothing here draws such a field directly:
    it is read as a named scalar first, with `as_scalar`, and the name goes on
    the picture.
    """
    components = getattr(field, "components", 1)
    if components != 1:
        raise ValueError(
            f"{what} needs one number per place, and this field has "
            f"{components}; read it as one of "
            f"{', '.join(scalar_views(field))} with as_scalar() first")


def scalar_views(field, quantity=""):
    """The single numbers a field can be read as, the default first.

    A vector reads as its length or a component. A symmetric tensor reads as
    a component, or its mean normal value - a third of the trace, which means
    the same thing for any tensor - and, for stress, the von Mises equivalent.
    Von Mises is offered only for stress: the equivalent strain has a
    different factor and a different treatment of the shear terms, and a
    formula applied to the wrong tensor gives a number with the wrong meaning
    and the right units.
    """
    components = getattr(field, "components", 1)
    if components == 1:
        return ["value"]
    if components == 3:
        return ["magnitude"] + list(VECTOR_ORDER)
    if components == 6:
        views = ["mean normal"] + list(TENSOR_ORDER)
        if str(quantity).startswith("stress"):
            views.insert(0, "von Mises")
        return views
    return [f"component {i}" for i in range(components)]


def as_scalar(field, how=None, quantity=""):
    """A multi-component field read as one named number per place.

    Returns (a one-component field on the same mesh, the name of what it is).
    The field it returns is a derived quantity at each place, not a reduction
    over the body: every point keeps its own value, and nothing about where
    anything happened is lost.
    """
    components = getattr(field, "components", 1)
    views = scalar_views(field, quantity)
    how = how or views[0]
    if components == 1:
        return field, ""
    if how not in views:
        raise ValueError(f"a {components}-component field reads as one of "
                         f"{', '.join(views)}, not {how!r}")
    values = field.values
    rows = [values[i:i + components] for i in range(0, len(values), components)]
    if how == "magnitude":
        out = [math.sqrt(sum(c * c for c in row)) for row in rows]
    elif how == "von Mises":
        out = []
        for xx, yy, zz, xy, yz, xz in rows:
            out.append(math.sqrt(0.5 * ((xx - yy) ** 2 + (yy - zz) ** 2
                                        + (zz - xx) ** 2)
                                 + 3.0 * (xy * xy + yz * yz + xz * xz)))
    elif how == "mean normal":
        out = [(row[0] + row[1] + row[2]) / 3.0 for row in rows]
    else:
        names = (VECTOR_ORDER if components == 3 else
                 TENSOR_ORDER if components == 6 else
                 [f"component {i}" for i in range(components)])
        index = list(names).index(how)
        out = [row[index] for row in rows]
    derived = type(field)(field.mesh, out, field.kind, location=field.location,
                          components=1, body=field.body)
    return derived, how


def _point_values(field):
    """This field's value at each point, whatever it is located at.

    A cell-located field has no value at a point; the mean of the cells
    touching it is the honest reading and is what every renderer here wants,
    so the averaging happens once rather than in three places.
    """
    _scalar_only(field, "drawing a mesh field")
    mesh = field.mesh
    if field.location == "point":
        return list(field.values)
    totals = [0.0] * len(mesh.points)
    counts = [0] * len(mesh.points)
    for value, cell in zip(field.values, mesh.cells):
        for corner in cell:
            totals[corner] += value
            counts[corner] += 1
    return [t / c if c else float("nan") for t, c in zip(totals, counts)]


def bounds(mesh):
    """(low corner, high corner) of everything in the mesh, in metres."""
    xs = [p[0] for p in mesh.points]
    ys = [p[1] for p in mesh.points]
    zs = [p[2] for p in mesh.points]
    return (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))


def cut(field, axis=2, position=None):
    """Slice a mesh field with a plane, into flat polygons carrying a value.

    `axis` is 0, 1 or 2 for a plane of constant x, y or z; `position` is where
    it sits, defaulting to the middle of the body. The result is a list of
    (points in the plane, value), where each point is the (u, v) pair left
    after the sliced axis is dropped.

    Only tetrahedra are cut exactly - the marching cases for one are four
    lines long and the mesher this app drives produces them. A mesh of
    anything else is answered with the cells whose centres are near the
    plane, which is a coarser picture and says so by being drawn as squares.
    """
    mesh = field.mesh
    low, high = bounds(mesh)
    if position is None:
        position = (low[axis] + high[axis]) / 2.0
    other = [i for i in (0, 1, 2) if i != axis]
    if mesh.cell_type != "tetra":
        return _cut_by_centre(field, axis, position, other)

    values = _point_values(field)
    polygons = []
    for cell in mesh.cells:
        corners = [mesh.points[i] for i in cell]
        distance = [p[axis] - position for p in corners]
        if min(distance) > 0 or max(distance) < 0:
            continue                                   # wholly on one side
        crossings = []
        for a, b in _TET_EDGES:
            da, db = distance[a], distance[b]
            if (da > 0) == (db > 0) or da == db:
                continue
            blend = da / (da - db)
            point = tuple(corners[a][i] + blend * (corners[b][i] - corners[a][i])
                          for i in (0, 1, 2))
            value = values[cell[a]] + blend * (values[cell[b]] - values[cell[a]])
            crossings.append(((point[other[0]], point[other[1]]), value))
        if len(crossings) < 3:
            continue
        centre = (sum(c[0][0] for c in crossings) / len(crossings),
                  sum(c[0][1] for c in crossings) / len(crossings))
        crossings.sort(key=lambda c: math.atan2(c[0][1] - centre[1],
                                                c[0][0] - centre[0]))
        polygons.append(([c[0] for c in crossings],
                         sum(c[1] for c in crossings) / len(crossings)))
    return polygons


def _cut_by_centre(field, axis, position, other):
    """The fallback slice: cells near the plane, drawn at their own size."""
    mesh = field.mesh
    low, high = bounds(mesh)
    thickness = (high[axis] - low[axis]) / 40.0 or 1e-9
    values = (list(field.values) if field.location == "cell"
              else _cell_means(field))
    polygons = []
    for value, cell in zip(values, mesh.cells):
        corners = [mesh.points[i] for i in cell]
        centre = sum(p[axis] for p in corners) / len(corners)
        if abs(centre - position) > thickness:
            continue
        flat = [(p[other[0]], p[other[1]]) for p in corners]
        middle = (sum(p[0] for p in flat) / len(flat),
                  sum(p[1] for p in flat) / len(flat))
        flat.sort(key=lambda p: math.atan2(p[1] - middle[1], p[0] - middle[0]))
        polygons.append((flat, value))
    return polygons


def _cell_means(field):
    """A point-located field read as one value per cell - the mean of its
    corners, `g4meshfield.cell_values`, the one copy of that rule (stage 7)."""
    _scalar_only(field, "averaging a field over its cells")
    import g4meshfield
    return g4meshfield.cell_values(field)


def project(points, azimuth=35.0, elevation=22.0):
    """Points seen from a direction, orthographically.

    Orthographic rather than perspective because this is an instrument: two
    cells of equal size should be equally big on screen wherever they sit,
    and a foreshortened mesh is harder to compare against a colour bar than
    it is impressive. Returns [(x, y, depth)] with depth increasing towards
    the viewer, which is what the painter's sort downstream wants.
    """
    a = math.radians(azimuth)
    e = math.radians(elevation)
    ca, sa, ce, se = math.cos(a), math.sin(a), math.cos(e), math.sin(e)
    out = []
    for x, y, z in points:
        right = x * ca + y * sa
        back = -x * sa + y * ca
        # The second coordinate is already in screen sense - down is positive -
        # because every renderer downstream draws into a screen. Handing back
        # the mathematical up here and negating it in three places is how a
        # body ends up standing on its head in one view and not the others.
        out.append((right, back * se - z * ce, back * ce + z * se))
    return out


def shell(field, azimuth=35.0, elevation=22.0):
    """The visible outside of a mesh field, ready to paint back to front.

    Returns [(polygon in view coordinates, value, depth)] sorted so that
    drawing them in order leaves the near ones on top. Facets turned away from
    the viewer are dropped, judged by which side of the facet its own cell is
    on rather than by the winding of its corners, which a mesher does not
    promise.
    """
    mesh = field.mesh
    values = _point_values(field)
    seen = project(mesh.points, azimuth, elevation)
    facets = boundary_facets(mesh)
    if not facets:
        return []

    # Which way the viewer is, in the body's own coordinates. A facet whose
    # outward normal leans away from this is on the far side of the body and
    # is dropped: sorting alone leaves the far cap of a short cylinder
    # fighting the near wall for the same depth and showing through it.
    a, e = math.radians(azimuth), math.radians(elevation)
    towards = (-math.sin(a) * math.cos(e), math.cos(a) * math.cos(e),
               math.sin(e))

    drawn = []
    for corners, cell in facets:
        points = [mesh.points[i] for i in corners]
        # Outward is away from the centre of the one cell this facet belongs
        # to, which is known; the winding of the cell's corners is not, and a
        # cull that trusts winding drops patches of a perfectly good mesh.
        inside = mesh.cells[cell]
        centre = tuple(sum(mesh.points[i][k] for i in inside) / len(inside)
                       for k in (0, 1, 2))
        edge1 = tuple(points[1][k] - points[0][k] for k in (0, 1, 2))
        edge2 = tuple(points[2][k] - points[0][k] for k in (0, 1, 2))
        normal = (edge1[1] * edge2[2] - edge1[2] * edge2[1],
                  edge1[2] * edge2[0] - edge1[0] * edge2[2],
                  edge1[0] * edge2[1] - edge1[1] * edge2[0])
        outward = sum(normal[k] * (points[0][k] - centre[k]) for k in (0, 1, 2))
        if outward < 0:
            normal = tuple(-n for n in normal)
        if sum(normal[k] * towards[k] for k in (0, 1, 2)) <= 0:
            continue
        flat = [(seen[i][0], seen[i][1]) for i in corners]
        depth = sum(seen[i][2] for i in corners) / len(corners)
        value = sum(values[i] for i in corners) / len(corners)
        drawn.append((flat, value, depth))
    drawn.sort(key=lambda item: item[2])
    return drawn


def part_shell(points, triangles, azimuth=35.0, elevation=22.0, outward=True):
    """The visible outside of a part's surface triangles, back to front.

    Returns [(polygon in view coordinates, triangle index, depth)]. What
    `shell` does for a mesh field, for a surface with no cells behind it: the
    far side is dropped by the triangles' own winding, which the caller says is
    outward or not (`g4cad.surface` checks it against the part's volume rather
    than trusting a mesher's habit). Where it is not, nothing is dropped and the
    sort alone decides, which is right for a convex part and merely untidy for
    any other.
    """
    seen = project(points, azimuth, elevation)
    a, e = math.radians(azimuth), math.radians(elevation)
    towards = (-math.sin(a) * math.cos(e), math.cos(a) * math.cos(e),
               math.sin(e))
    drawn = []
    for index, corners in enumerate(triangles):
        if outward:
            p, q, r = (points[i] for i in corners)
            edge1 = tuple(q[k] - p[k] for k in (0, 1, 2))
            edge2 = tuple(r[k] - p[k] for k in (0, 1, 2))
            normal = (edge1[1] * edge2[2] - edge1[2] * edge2[1],
                      edge1[2] * edge2[0] - edge1[0] * edge2[2],
                      edge1[0] * edge2[1] - edge1[1] * edge2[0])
            if sum(normal[k] * towards[k] for k in (0, 1, 2)) <= 0:
                continue
        flat = [(seen[i][0], seen[i][1]) for i in corners]
        depth = sum(seen[i][2] for i in corners) / len(corners)
        drawn.append((flat, index, depth))
    drawn.sort(key=lambda item: item[2])
    return drawn


def value_span(field_series, pad=0.0):
    """The range one signal covers across every moment it was recorded.

    A colour that means 900 K at one instant and 1,400 K at the next is not
    an encoding, it is an animation of the colour bar. So a field played
    through time is scaled once, over the whole run.
    """
    low, high = float("inf"), float("-inf")
    for _t, field in field_series:
        _scalar_only(field, "a colour range")
        for value in field.values:
            if value == value:
                low, high = min(low, value), max(high, value)
    if low > high:
        return 0.0, 1.0
    if low == high:
        margin = abs(low) * 0.05 or 1.0
        return low - margin, high + margin
    margin = (high - low) * pad
    return low - margin, high + margin


def identity(field):
    """What this field *is*, for telling two names of one thing apart.

    A quantity is published on its scalar port and on its profile port under
    two signal names, and both carry the same object. A report that groups by
    name draws it twice; one that groups by this draws it once and says what
    else it was called.
    """
    if hasattr(field, "digest"):
        return ("mesh", field.digest())
    return ("profile", field.kind, field.axis, field.body,
            tuple(field.edges), tuple(field.values))


def volume_histogram(field, bins=24, low=None, high=None):
    """How much of the body sits at each value, weighted by cell measure.

    The distribution a field's own values would give is a distribution over
    cells, and a mesh with small cells where the gradient is steep has more
    of them exactly where the values are extreme. Weighting by measure is
    what turns that into "how much material", which is the question a limit
    is checked against.

    Returns (edges, weight per bin), the weights in the mesh's own measure -
    cubic metres for a solid.
    """
    _scalar_only(field, "weighing a field by volume")
    values = (list(field.values) if field.location == "cell"
              else _cell_means(field))
    weights = list(field.mesh.measures)
    if low is None or high is None:
        found = [v for v in values if v == v]
        low = min(found) if found else 0.0
        high = max(found) if found else 1.0
    if high <= low:
        high = low + 1.0
    edges = [low + (high - low) * i / bins for i in range(bins + 1)]
    counts = [0.0] * bins
    for value, weight in zip(values, weights):
        if value != value:
            continue
        index = int((value - low) / (high - low) * bins)
        counts[min(max(index, 0), bins - 1)] += weight
    return edges, counts


def volume_above(field, limit):
    """How much of the body is over `limit`, by measure, cell by cell.

    Counted from the cells rather than from a histogram's bins: a bin that
    straddles the limit is neither all over it nor all under, and the figure
    that states this share sits beside a histogram whose bins do not line up
    with any particular limit.
    """
    _scalar_only(field, "weighing a field by volume")
    import g4meshfield
    # The one copy (stage 7), which also refuses what this used to count
    # without a word: an amount per cell against a limit, a value not a number.
    return g4meshfield.over(field, limit)[0]


# ---------------------------------------------------------------------------
# SVG
# ---------------------------------------------------------------------------

def _escape(text):
    return (str(text).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


class Canvas:
    """An SVG document being written, with the few shapes these figures need.

    Not a general SVG library. It exists so the figures below read as drawing
    instructions rather than as string formatting, and so that every one of
    them gets the same fonts, the same hairlines and the same clipping
    without repeating it.
    """

    FONT = ("ui-sans-serif, 'Segoe UI', Inter, 'Helvetica Neue', "
            "system-ui, sans-serif")
    MONO = ("ui-monospace, 'Cascadia Mono', Consolas, 'SF Mono', "
            "'DejaVu Sans Mono', monospace")

    def __init__(self, width, height, background=SURFACE, title=None):
        self.width, self.height = width, height
        self.background = background
        self.title = title
        self.parts = []
        self._clips = 0

    # -- shapes --
    def rect(self, x, y, w, h, fill="none", stroke="none", width=1,
             opacity=None, rx=0):
        if w <= 0 or h <= 0:
            return
        extra = "" if opacity is None else f' opacity="{opacity:g}"'
        radius = f' rx="{rx:g}"' if rx else ""
        self.parts.append(
            f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}"'
            f' fill="{fill}" stroke="{stroke}" stroke-width="{width:g}"'
            f'{radius}{extra}/>')

    def line(self, x1, y1, x2, y2, stroke=HAIRLINE, width=1, dash=None):
        pattern = f' stroke-dasharray="{dash}"' if dash else ""
        self.parts.append(
            f'<line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}"'
            f' stroke="{stroke}" stroke-width="{width:g}"{pattern}/>')

    def path(self, points, stroke, width=2, fill="none", dash=None,
             opacity=None, cap="round"):
        if len(points) < 2 and fill == "none":
            return
        d = "M " + " L ".join(f"{x:.2f},{y:.2f}" for x, y in points)
        if fill != "none":
            d += " Z"
        pattern = f' stroke-dasharray="{dash}"' if dash else ""
        extra = "" if opacity is None else f' opacity="{opacity:g}"'
        self.parts.append(
            f'<path d="{d}" fill="{fill}" stroke="{stroke}"'
            f' stroke-width="{width:g}" stroke-linejoin="round"'
            f' stroke-linecap="{cap}"{pattern}{extra}/>')

    def polygon(self, points, fill, stroke="none", width=0.5):
        if len(points) < 3:
            return
        pts = " ".join(f"{x:.2f},{y:.2f}" for x, y in points)
        self.parts.append(
            f'<polygon points="{pts}" fill="{fill}" stroke="{stroke}"'
            f' stroke-width="{width:g}"/>')

    def circle(self, x, y, radius, fill, stroke="none", width=1):
        self.parts.append(
            f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{radius:g}" fill="{fill}"'
            f' stroke="{stroke}" stroke-width="{width:g}"/>')

    def text(self, x, y, content, size=11, fill=INK, anchor="start",
             mono=False, weight="normal", baseline="middle", opacity=None):
        family = self.MONO if mono else self.FONT
        extra = "" if opacity is None else f' opacity="{opacity:g}"'
        self.parts.append(
            f'<text x="{x:.2f}" y="{y:.2f}" font-family="{family}"'
            f' font-size="{size:g}" fill="{fill}" text-anchor="{anchor}"'
            f' font-weight="{weight}" dominant-baseline="{baseline}"'
            f'{extra}>{_escape(content)}</text>')

    def clip(self, x, y, w, h):
        """Open a clipping group. Close it with `end()`."""
        self._clips += 1
        name = f"clip{self._clips}"
        self.parts.append(
            f'<clipPath id="{name}"><rect x="{x:.2f}" y="{y:.2f}"'
            f' width="{max(w, 0):.2f}" height="{max(h, 0):.2f}"/></clipPath>'
            f'<g clip-path="url(#{name})">')
        return self

    def end(self):
        self.parts.append("</g>")

    # -- output --
    def to_svg(self):
        head = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.width}"'
                f' height="{self.height}" viewBox="0 0 {self.width}'
                f' {self.height}" role="img">')
        label = (f"<title>{_escape(self.title)}</title>" if self.title else "")
        ground = (f'<rect width="{self.width}" height="{self.height}"'
                  f' fill="{self.background}"/>')
        return head + label + ground + "".join(self.parts) + "</svg>"

    def write(self, path):
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(self.to_svg())
        return path


# The margins every framed figure uses. Left is wide enough for a five
# character number plus its tick, bottom for a label under the axis.
PAD_L, PAD_R, PAD_T, PAD_B = 64, 18, 34, 42


def _frame(canvas, x_scale, y_scale, x_label, y_label, title=None,
           x_ticks=None, y_ticks=None, grid=True):
    """Axes, ticks, gridlines and the two labels. Every figure wears the same."""
    left, right = x_scale.pixel_low, x_scale.pixel_high
    bottom, top = y_scale.pixel_low, y_scale.pixel_high
    if title:
        canvas.text(left, PAD_T - 18, title, size=12, weight="600", fill=INK)
    for value in (x_ticks if x_ticks is not None else x_scale.ticks()):
        x = x_scale(value)
        if x is None or not (left - 0.5 <= x <= right + 0.5):
            continue
        if grid:
            canvas.line(x, top, x, bottom, stroke=GRID, width=1)
        canvas.line(x, bottom, x, bottom + 4, stroke=EDGE)
        canvas.text(x, bottom + 14, fmt(value), size=10, fill=INK_MUTED,
                    anchor="middle", mono=True)
    for value in (y_ticks if y_ticks is not None else y_scale.ticks()):
        y = y_scale(value)
        if y is None or not (top - 0.5 <= y <= bottom + 0.5):
            continue
        if grid:
            canvas.line(left, y, right, y, stroke=GRID, width=1)
        canvas.line(left - 4, y, left, y, stroke=EDGE)
        canvas.text(left - 8, y, fmt(value), size=10, fill=INK_MUTED,
                    anchor="end", mono=True)
    canvas.rect(left, top, right - left, bottom - top, stroke=EDGE, width=1)
    if x_label:
        canvas.text((left + right) / 2, bottom + 32, x_label, size=10,
                    fill=INK_FAINT, anchor="middle")
    if y_label:
        canvas.parts.append(
            f'<text transform="translate(14,{(top + bottom) / 2:.1f}) '
            f'rotate(-90)" font-family="{Canvas.FONT}" font-size="10"'
            f' fill="{INK_FAINT}" text-anchor="middle"'
            f'>{_escape(y_label)}</text>')


def colour_bar(canvas, x, y, width, height, low, high, ramp=SEQUENTIAL,
               label="", steps=64, vertical=True):
    """A ramp with its numbers on it. Never a ramp without them.

    A field drawn in colour and left without this is unreadable: the picture
    shows where, and only the bar says how much.
    """
    for i in range(steps):
        fraction = i / (steps - 1)
        colour = sample(ramp, fraction)
        if vertical:
            band = height / steps
            canvas.rect(x, y + height - (i + 1) * band, width, band + 0.6,
                        fill=colour)
        else:
            band = width / steps
            canvas.rect(x + i * band, y, band + 0.6, height, fill=colour)
    canvas.rect(x, y, width, height, stroke=EDGE, width=1)
    if vertical:
        for fraction in (0.0, 0.5, 1.0):
            value = low + (high - low) * fraction
            canvas.text(x + width + 5, y + height - fraction * height,
                        fmt(value), size=10, fill=INK_MUTED, mono=True)
        if label:
            # Turned on its side and run down beside the bar. Along the top it
            # would need room the figure does not have, and a label that has
            # been cut in half to fit says nothing about what is on the bar.
            canvas.parts.append(
                f'<text transform="translate({x - 7:.1f},'
                f'{y + height / 2:.1f}) rotate(-90)"'
                f' font-family="{Canvas.FONT}" font-size="10"'
                f' fill="{INK_FAINT}" text-anchor="middle"'
                f'>{_escape(label)}</text>')
    else:
        for fraction in (0.0, 0.5, 1.0):
            value = low + (high - low) * fraction
            canvas.text(x + fraction * width, y + height + 12, fmt(value),
                        size=10, fill=INK_MUTED, mono=True,
                        anchor="middle" if fraction == 0.5
                        else ("start" if fraction == 0 else "end"))
        if label:
            canvas.text(x, y - 8, label, size=10, fill=INK_FAINT)



def _heading(canvas, title, note):
    """A title and the line under it, for the figures that have no axes.

    A framed plot gets its title from `_frame`; a slice or a surface has no
    frame, and went out with only a muted note about the cutting plane. What
    the picture is of belongs on the picture, not in the filename.
    """
    if title:
        canvas.text(16, 18, title, size=12, weight="600", fill=INK)
    if note:
        canvas.text(16, 34, note, size=10, fill=INK_MUTED, mono=True)


def _legend(canvas, names, x, y, width, colours=None, note=None):
    """Which ink is which signal. Present whenever there are two or more.

    Identity is never carried by colour alone here: the swatch sits beside
    the name, so a reader who cannot separate two hues still has the list.
    """
    colours = colours or [series_colour(i) for i in range(len(names))]
    # Characters that fit, at ten point, in what is left of the column after
    # the swatch. Measured off the average advance of the UI stack rather than
    # guessed, because the cost of guessing is a name sliced off mid-word.
    room = max(6, int((width - 24) / 5.9))
    for index, name in enumerate(names):
        row = y + index * 15
        canvas.rect(x, row - 4, 18, 3, fill=colours[index], rx=1.5)
        canvas.text(x + 24, row - 2, _ellipsis(name, room), size=10,
                    fill=INK_MUTED)
    if note:
        canvas.text(x, y + len(names) * 15 + 2,
                    _ellipsis(note, max(6, int(width / 5.4))), size=9,
                    fill=INK_FAINT)


def _ellipsis(text, limit):
    text = str(text)
    return text if len(text) <= limit else text[:max(1, limit - 1)] + "…"


# ---------------------------------------------------------------------------
# Figures
#
# Each takes data and returns a Canvas. Nothing here reads a file, writes one,
# or knows what a window is; `g4report` arranges them and `g4viewui` draws the
# same geometry live.
# ---------------------------------------------------------------------------

def series(result, names, width=760, height=320, log_y=False, normalise=False,
           title=None, marker=None):
    """Signals against time - the picture the app already had, as a file.

    `normalise` maps each signal onto its own range because a system's
    signals routinely differ by ten orders of magnitude, and a concentration
    of 1e-9 mol/L plotted against a temperature of 600 K is a flat line at
    the bottom of the frame. The axis then reads in fractions and says so,
    rather than labelling itself with one series' units and implying the
    others share them.
    """
    names = [n for n in names if n in result.data]
    canvas = Canvas(width, height, title=title or "signals against time")
    left, right = PAD_L, width - PAD_R - 150
    top, bottom = PAD_T, height - PAD_B
    if not result.t or not names:
        canvas.text(width / 2, height / 2, "nothing recorded", size=11,
                    fill=INK_FAINT, anchor="middle")
        return canvas

    x = Scale(result.t[0], result.t[-1], left, right)
    shared = not (normalise and len(names) > 1)
    if shared:
        pool = [v for n in names for v in result.data[n]]
        low, high = span_of(pool, log=log_y)
        y = Scale(low, high, bottom, top, log=log_y)
        label = "value"
    else:
        y = Scale(0.0, 1.0, bottom, top)
        label = "fraction of each signal's own range"

    _frame(canvas, x, y, "time (s)", label, title)

    canvas.clip(left, top, right - left, bottom - top)
    for index, name in enumerate(names):
        colour = series_colour(index)
        if shared:
            place = y
        else:
            own_low, own_high = span_of(result.data[name], log=log_y)
            place = Scale(own_low, own_high, bottom, top, log=log_y)
        run = []
        for moment, value in zip(result.t, result.data[name]):
            py = place(value)
            px = x(moment)
            if py is None or px is None:
                if len(run) > 1:
                    canvas.path(run, colour, width=2)
                run = []
                continue
            run.append((px, py))
        if len(run) > 1:
            canvas.path(run, colour, width=2)
    canvas.end()

    if marker is not None and result.t[0] <= marker <= result.t[-1]:
        px = x(marker)
        canvas.line(px, top, px, bottom, stroke=INK, width=1, dash="2 3")
        canvas.text(px + 4, top + 8, time_text(marker), size=9, fill=INK,
                    mono=True)

    if len(names) >= 2:
        _legend(canvas, names, right + 16, top + 10, 140,
                note=None if shared else "each scaled to its own range")
    elif names:
        canvas.text(right + 16, top + 8, _ellipsis(names[0], 24), size=10,
                    fill=series_colour(0))
    return canvas


def profile(field, width=520, height=300, title=None, quantity="", unit="",
            low=None, high=None, limit=None):
    """One `Field` - a quantity's distribution along one direction of a body.

    Drawn as steps rather than as a line through cell centres, because that
    is what the value is: a number standing for a whole cell, not a sample at
    its middle. Cell width carries information too - a pellet cut into equal
    radial steps has an outer cell holding hundreds of times the material of
    its centre - so the steps are drawn at their real widths.
    """
    canvas = Canvas(width, height, title=title or "a profile through a body")
    left, right = PAD_L, width - PAD_R - 10
    top, bottom = PAD_T, height - PAD_B
    values = list(field.values)
    if not values:
        canvas.text(width / 2, height / 2, "an empty field", size=11,
                    fill=INK_FAINT, anchor="middle")
        return canvas

    if low is None or high is None:
        low, high = span_of(values)
    x = Scale(0.0, 1.0, left, right)
    y = Scale(low, high, bottom, top)
    sense = "amount in each cell" if field.kind == "total" else "value there"
    along = f" along {field.axis}" if field.axis else ""
    _frame(canvas, x, y, f"across the body{along} (0 to 1)",
           f"{quantity or 'value'}{f' ({unit})' if unit else ''}", title)

    canvas.clip(left, top, right - left, bottom - top)
    # The filled steps, then their outline on top. The fill is the magnitude
    # ramp rather than an ink, so a profile and a slice of the same body read
    # as the same quantity.
    span = (high - low) or 1.0
    outline = []
    for index, value in enumerate(values):
        x0, x1 = x(field.edges[index]), x(field.edges[index + 1])
        py = y(value)
        if py is None:
            continue
        outline += [(x0, py), (x1, py)]
        canvas.rect(x0, min(py, bottom), max(x1 - x0 - 1.0, 0.6),
                    abs(bottom - py),
                    fill=sample(SEQUENTIAL, (value - low) / span),
                    opacity=0.55)
    if len(outline) > 1:
        canvas.path(outline, SEQUENTIAL[5], width=2, cap="butt")
    if limit is not None:
        py = y(limit)
        if py is not None:
            canvas.line(left, py, right, py, stroke="#B23A32", width=1.5,
                        dash="5 3")
            canvas.text(right - 4, py - 8, f"limit {fmt(limit)}", size=9,
                        fill="#B23A32", anchor="end", mono=True)
    canvas.end()

    canvas.text(left, height - 10, f"{len(values)} cells, each a {sense}",
                size=9, fill=INK_FAINT)
    return canvas


def carpet(field_series, width=700, height=300, title=None, quantity="",
           unit="", low=None, high=None):
    """A profile's whole history at once: time across, position up, value in colour.

    A profile played back one moment at a time shows the shape but hides the
    story - when the peak arrived, whether it moved, how long it stayed. This
    is the same data with time made into an axis, so the run is one picture
    instead of a film nobody watches twice.
    """
    canvas = Canvas(width, height, title=title or "a profile through time")
    left, right = PAD_L, width - PAD_R - 92
    top, bottom = PAD_T, height - PAD_B
    if len(field_series) < 2:
        canvas.text(width / 2, height / 2,
                    "one moment only - nothing to draw across time", size=11,
                    fill=INK_FAINT, anchor="middle")
        return canvas

    if low is None or high is None:
        low, high = value_span(field_series)
    times = [t for t, _f in field_series]
    x = Scale(times[0], times[-1], left, right)
    y = Scale(0.0, 1.0, bottom, top)
    _frame(canvas, x, y, "time (s)", "across the body (0 to 1)", title,
           grid=False)

    canvas.clip(left, top, right - left, bottom - top)
    span = (high - low) or 1.0
    for index, (moment, field) in enumerate(field_series):
        # Each column spans to the next sample; the last repeats the previous
        # width so the strip ends where the run ended rather than short of it.
        x0 = x(moment)
        if index + 1 < len(times):
            x1 = x(times[index + 1])
        else:
            # The last sample has no next one to reach, so it is given the
            # width of the one before and then held at the frame: a strip that
            # ends short of the axis reads as a run that stopped early.
            x1 = min(x(times[-1]) + (x(times[-1]) - x(times[-2])), right)
        for cell, value in enumerate(field.values):
            y0, y1 = y(field.edges[cell + 1]), y(field.edges[cell])
            canvas.rect(x0, y0, max(x1 - x0, 0.8) + 0.4,
                        max(y1 - y0, 0.8) + 0.4,
                        fill=sample(SEQUENTIAL, (value - low) / span))
    canvas.end()
    canvas.rect(left, top, right - left, bottom - top, stroke=EDGE)
    colour_bar(canvas, right + 22, top + 6, 13, bottom - top - 12, low, high,
               label=f"{quantity or 'value'}{f' ({unit})' if unit else ''}")
    return canvas


def mesh_slice(field, axis=2, position=None, width=460, height=420,
               title=None, quantity="", unit="", low=None, high=None,
               outline=True):
    """A plane cut through a mesh field, at real proportions.

    The slice is the answer to "what is going on inside", and it is the one
    view where a finite-element result stays a field all the way to the eye:
    every polygon here is a cell of the mesh that was solved, carrying the
    value that was computed on it.
    """
    names = "xyz"
    canvas = Canvas(width, height,
                    title=title or f"a slice at constant {names[axis]}")
    mesh = field.mesh
    corner_low, corner_high = bounds(mesh)
    if position is None:
        position = (corner_low[axis] + corner_high[axis]) / 2.0
    polygons = cut(field, axis, position)
    other = [i for i in (0, 1, 2) if i != axis]

    left, right = 52, width - 112
    top, bottom = 48, height - 40
    if not polygons:
        canvas.text(width / 2, height / 2, "the plane misses the body",
                    size=11, fill=INK_FAINT, anchor="middle")
        return canvas
    if low is None or high is None:
        low, high = span_of([v for _p, v in polygons], pad=0.0)

    # One scale for both directions, so a round body is drawn round.
    extent_u = corner_high[other[0]] - corner_low[other[0]] or 1e-9
    extent_v = corner_high[other[1]] - corner_low[other[1]] or 1e-9
    scale = min((right - left) / extent_u, (bottom - top) / extent_v)
    origin_u = (left + right) / 2 - scale * (corner_low[other[0]] + extent_u / 2)
    origin_v = (top + bottom) / 2 + scale * (corner_low[other[1]] + extent_v / 2)

    span = (high - low) or 1.0
    for points, value in polygons:
        flat = [(origin_u + scale * u, origin_v - scale * v) for u, v in points]
        colour = sample(SEQUENTIAL, (value - low) / span)
        # A hairline in the fill's own colour closes the seam between
        # neighbouring cells without drawing a mesh nobody asked to see.
        canvas.polygon(flat, colour, stroke=colour if outline else "none",
                       width=0.6)

    _heading(canvas, title or f"a cut at constant {names[axis]}",
             f"{names[axis]} = {fmt(position)} m, {len(polygons)} cells cut")
    canvas.text(left, height - 18,
                f"{names[other[0]]} →   {fmt(extent_u)} m across",
                size=9, fill=INK_FAINT)
    colour_bar(canvas, width - 94, top + 10, 13, bottom - top - 20, low, high,
               label=f"{quantity or 'value'}{f' ({unit})' if unit else ''}")
    return canvas


def mesh_surface(field, width=460, height=420, azimuth=35.0, elevation=22.0,
                 title=None, quantity="", unit="", low=None, high=None):
    """The outside of a meshed body, coloured by the field on it.

    Flat colour, no shading. A shaded surface is easier to recognise as a
    solid and harder to read as data - the light would multiply into every
    value and the colour bar would stop being true. Depth is carried by the
    silhouette and by the painter's order instead.
    """
    canvas = Canvas(width, height, title=title or "the surface of the body")
    facets = shell(field, azimuth, elevation)
    left, right = 34, width - 112
    top, bottom = 48, height - 34
    if not facets:
        canvas.text(width / 2, height / 2,
                    "this mesh has no surface to draw", size=11,
                    fill=INK_FAINT, anchor="middle")
        return canvas
    if low is None or high is None:
        low, high = span_of([v for _p, v, _d in facets], pad=0.0)

    xs = [p[0] for flat, _v, _d in facets for p in flat]
    ys = [p[1] for flat, _v, _d in facets for p in flat]
    extent_x = (max(xs) - min(xs)) or 1e-9
    extent_y = (max(ys) - min(ys)) or 1e-9
    scale = min((right - left) / extent_x, (bottom - top) / extent_y) * 0.94
    origin_x = (left + right) / 2 - scale * (min(xs) + extent_x / 2)
    origin_y = (top + bottom) / 2 - scale * (min(ys) + extent_y / 2)

    span = (high - low) or 1.0
    for flat, value, _depth in facets:
        points = [(origin_x + scale * px, origin_y + scale * py)
                  for px, py in flat]
        colour = sample(SEQUENTIAL, (value - low) / span)
        canvas.polygon(points, colour, stroke=colour, width=0.5)

    _heading(canvas, title or "the surface of the body",
             f"{len(facets)} surface facets of {len(field.mesh.cells)} "
             f"{field.mesh.cell_type} cells")
    canvas.text(left, height - 14,
                f"seen from {azimuth:g}° round, {elevation:g}° up",
                size=9, fill=INK_FAINT)
    colour_bar(canvas, width - 94, top + 10, 13, bottom - top - 20, low, high,
               label=f"{quantity or 'value'}{f' ({unit})' if unit else ''}")
    return canvas


def histogram(field, width=520, height=280, title=None, quantity="", unit="",
              limit=None, bins=24):
    """How much of the body sits at each value, by volume rather than by cell.

    This is the figure a limit is actually checked against. "The peak is
    1,412 K" says nothing about whether that is one node or a third of the
    fuel, and the difference between those two is the whole question.
    """
    canvas = Canvas(width, height, title=title or "how much is at each value")
    edges, weights = volume_histogram(field, bins=bins)
    left, right = PAD_L + 6, width - PAD_R - 10
    top, bottom = PAD_T, height - PAD_B
    total = math.fsum(weights)
    if total <= 0:
        canvas.text(width / 2, height / 2, "nothing to weigh", size=11,
                    fill=INK_FAINT, anchor="middle")
        return canvas

    shares = [w / total for w in weights]
    x = Scale(edges[0], edges[-1], left, right)
    y = Scale(0.0, max(shares) * 1.12, bottom, top)
    _frame(canvas, x, y,
           f"{quantity or 'value'}{f' ({unit})' if unit else ''}",
           "share of the body's volume", title)

    span = (edges[-1] - edges[0]) or 1.0
    for index, share in enumerate(shares):
        if share <= 0:
            continue
        x0, x1 = x(edges[index]), x(edges[index + 1])
        py = y(share)
        middle = (edges[index] + edges[index + 1]) / 2
        canvas.rect(x0 + 1, py, max(x1 - x0 - 2, 1.0), bottom - py,
                    fill=sample(SEQUENTIAL, (middle - edges[0]) / span), rx=1.5)
    if limit is not None:
        px = x(limit)
        if px is not None and left <= px <= right:
            canvas.line(px, top, px, bottom, stroke="#B23A32", width=1.5,
                        dash="5 3")
            canvas.text(px + 5, top + 8,
                        f"{volume_above(field, limit) / total * 100:.1f}% of "
                        f"the volume is over {fmt(limit)}", size=9,
                        fill="#B23A32")
    return canvas


def coupling(result, width=700, height=260, title=None):
    """What the coupled solve cost, and what it left open, at every boundary.

    A coupled answer without its residual is an assertion. The sweeps say how
    hard the boundary was to satisfy; the residual says how far from satisfied
    it was when the solver moved on, and that second number is the one that
    decides whether the answer means anything.
    """
    canvas = Canvas(width, height, title=title or "the coupling, step by step")
    entries = list(result.coupling)
    left, right = PAD_L, width - PAD_R - 118
    top, bottom = PAD_T, height - PAD_B
    if not entries:
        canvas.text(width / 2, height / 2, "nothing was coupled in this run",
                    size=11, fill=INK_FAINT, anchor="middle")
        return canvas

    times = [t for t, _s, _r in entries]
    residuals = [r for _t, _s, r in entries]
    sweeps = [s for _t, s, _r in entries]
    positive = [r for r in residuals if r > 0]
    log = bool(positive) and max(positive) / min(positive) > 100

    low, high = span_of(residuals, log=log)
    x = Scale(times[0], times[-1], left, right)
    y = Scale(low, high, bottom, top, log=log)
    _frame(canvas, x, y, "time (s)", "residual left at the boundary", title)

    canvas.clip(left, top, right - left, bottom - top)
    run = []
    for moment, residual in zip(times, residuals):
        px, py = x(moment), y(residual)
        if px is None or py is None:
            if len(run) > 1:
                canvas.path(run, SERIES[2], width=2)
            run = []
            continue
        run.append((px, py))
    if len(run) > 1:
        canvas.path(run, SERIES[2], width=2)

    # Sweeps ride the same frame as marks rather than a second y axis: two
    # scales on one plot is the mistake this module refuses to make, and what
    # matters about sweeps is where they spiked, not their exact height.
    most = max(sweeps) or 1
    for moment, sweep in zip(times, sweeps):
        if sweep <= 1:
            continue
        px = x(moment)
        canvas.circle(px, bottom - (sweep / most) * 8 - 3,
                      2.0 + 2.0 * sweep / most, SERIES[5])
    canvas.end()

    worst_sweeps, worst_residual = result.coupling_effort()
    _legend(canvas, ["residual left", f"sweeps (worst {worst_sweeps})"],
            right + 16, top + 10, 110, colours=[SERIES[2], SERIES[5]],
            note=f"worst residual {fmt(worst_residual)}")
    return canvas


def balances(result, width=560, height=None, title=None):
    """Every conservation residual the run reported, against rounding.

    Drawn on a log axis against the scale a residual should sit at, because
    the only thing worth seeing is the distance between "at rounding" and
    "not". A bar that stops inside the marked band is an answer whose books
    balance; one that runs past it is an answer converged onto the wrong
    thing, and no amount of mesh refinement under it helps.
    """
    items = sorted(result.balances.items(), key=lambda kv: -abs(kv[1]))
    height = height or max(120, 68 + 26 * len(items))
    canvas = Canvas(width, height, title=title or "conservation residuals")
    left, right = 250, width - PAD_R - 44
    if not items:
        canvas.text(width / 2, height / 2,
                    "no conservation residual was reported", size=11,
                    fill=INK_FAINT, anchor="middle")
        return canvas

    floor = 1e-16
    worst = max(max(abs(v) for _n, v in items), 1e-12)
    x = Scale(floor, max(worst * 4, 1e-6), left, right, log=True)
    canvas.text(16, 22, "conservation residual, relative", size=11,
                weight="600", fill=INK)

    for value in x.ticks():
        px = x(value)
        if px is None:
            continue
        canvas.line(px, 34, px, height - 22, stroke=GRID)
        canvas.text(px, height - 12, fmt(value), size=9, fill=INK_MUTED,
                    anchor="middle", mono=True)

    # Where a residual ought to sit: double-precision rounding, widened by
    # the number of operations a solve of this size takes.
    band_low, band_high = x(1e-16), x(1e-10)
    canvas.rect(band_low, 34, max(band_high - band_low, 1), height - 56,
                fill="#4d8c3e", opacity=0.10)
    canvas.text(band_high + 4, 42, "at rounding", size=9, fill="#4d8c3e")

    for index, (name, value) in enumerate(items):
        row = 50 + index * 26
        size = abs(value)
        px = x(max(size, floor)) or left
        settled = size <= 1e-10
        colour = "#4d8c3e" if settled else ("#b0660c" if size <= 1e-6
                                            else "#bb584d")
        canvas.rect(left, row - 5, max(px - left, 2), 11, fill=colour, rx=2)
        canvas.text(left - 10, row, _ellipsis(name, 34), size=10,
                    fill=INK_MUTED, anchor="end", mono=True)
        canvas.text(min(px + 8, right + 40), row, fmt(value), size=9,
                    fill=colour, mono=True)
    return canvas


def run_quality(result, width=760, height=150, title=None):
    """The run's own account of itself, as figures rather than a paragraph.

    Steps taken against steps thrown away, how the Jacobian was built, and
    what the wall clock said. A rejection rate is the honest measure of
    whether the integrator was fighting the problem, and it is invisible in
    any plot of the answer.
    """
    canvas = Canvas(width, height, background=PANEL,
                    title=title or "how the run went")
    accepted = max(result.steps - result.rejected, 0)
    jac = result.jacobian or {}
    cells = [
        ("steps accepted", f"{accepted:,}", None),
        ("steps rejected", f"{result.rejected:,}",
         "#bb584d" if result.rejected > accepted * 0.1 else None),
        ("wall clock", f"{result.wall_time:.2f} s", None),
        ("samples kept", f"{len(result.t):,}", None),
        ("jacobian", str(jac.get("structure", "-")), None),
        ("model evaluations", f"{jac.get('evaluations', 0):,}", None),
    ]
    column = (width - 32) / len(cells)
    for index, (label, value, colour) in enumerate(cells):
        x = 16 + index * column
        canvas.text(x, 34, label.upper(), size=9, fill=INK_FAINT)
        canvas.text(x, 58, value, size=17, mono=True, fill=colour or INK,
                    weight="600")
        if index:
            canvas.line(x - 12, 24, x - 12, 72, stroke=HAIRLINE)

    # The rejection bar, because a rate reads faster than two counts do.
    bar_y = 100
    canvas.text(16, bar_y - 14, "STEPS", size=9, fill=INK_FAINT)
    total = max(result.steps, 1)
    full = width - 32
    canvas.rect(16, bar_y, full, 10, fill="#4d8c3e", opacity=0.75, rx=2)
    canvas.rect(16 + full * accepted / total, bar_y,
                max(full * result.rejected / total, 0), 10, fill="#bb584d",
                rx=2)
    canvas.text(16, bar_y + 26,
                f"{result.rejected:,} of {result.steps:,} attempted steps were "
                f"thrown away ({result.rejected / total * 100:.1f}%)",
                size=10, fill=INK_MUTED)
    if result.stiff_warning:
        canvas.text(width - 16, bar_y + 26,
                    "the integrator reported stiffness", size=10,
                    fill="#b0660c", anchor="end")
    return canvas
