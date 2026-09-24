"""
g4preview.py - live cross-section preview of the configured geometry.

Draws a Z-X slice through the detector: the beam runs left-to-right along +Z,
transverse extent is vertical. This is the same view every Geant4 detector paper
uses for its geometry figure, and it catches the mistakes that are otherwise
invisible until runtime - a volume poking outside the World, layer radii that
don't chain the way you assumed, a source sitting inside solid material.

The drawing maths lives in module-level functions so it can be tested without a
display; the Canvas widget is a thin shell on top.
"""

import math
import tkinter as tk

import g4placement
import theme

MODULE_VERSION = 3

MM = {"mm": 1.0, "cm": 10.0, "m": 1000.0}


def to_mm(value, unit):
    return float(value) * MM.get(unit, 1.0)


def parse_color(spec, fallback=theme.TEXT_MUTED):
    """
    Geant4 colours are 'R G B [A]' floats in 0-1. Convert to a hex string,
    darkening very pale values so they stay visible on a light panel.

    This used to lift dark colours instead, which was right when the canvas was
    nearly black. On paper the danger runs the other way: a near-white volume
    is the one that disappears, and a near-black one is perfectly legible.
    """
    try:
        parts = [float(p) for p in str(spec).split()]
    except (TypeError, ValueError):
        return fallback
    if len(parts) < 3:
        return fallback
    r, g, b = (max(0.0, min(1.0, c)) for c in parts[:3])
    # Cap the luminance so near-white volumes do not vanish into the page.
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    if lum > 0.74:
        drop = lum - 0.74
        r, g, b = (max(0.0, c - drop) for c in (r, g, b))
    return "#%02X%02X%02X" % (int(r * 255), int(g * 255), int(b * 255))


def volume_extent_mm(vol):
    """
    Half-extent of a volume in (z, x) millimetres, plus its inner radius.
    Returns (half_z, half_x, inner_r) - inner_r is 0 for solid shapes.
    """
    p, u = vol.get("params", {}), vol.get("unit", "cm")
    shape = vol.get("shape")
    if shape == "box":
        return (to_mm(p.get("half_z", 0), u), to_mm(p.get("half_x", 0), u), 0.0)
    if shape == "sphere":
        r = to_mm(p.get("rmax", 0), u)
        return (r, r, to_mm(p.get("rmin", 0), u))
    if shape == "tube":
        return (to_mm(p.get("half_z", 0), u), to_mm(p.get("rmax", 0), u),
                to_mm(p.get("rmin", 0), u))
    return (0.0, 0.0, 0.0)


def mesh_outline(vol):
    """
    A mesh volume's drawable form: half-extents, a cross-section and edges.

    Returns None when the file cannot be read, so a missing STL degrades to a
    body that simply is not drawn rather than taking the whole preview down.
    """
    try:
        import g4mesh
        mesh = g4mesh.cached_for_volume(vol)
    except Exception:
        return None
    (lo_x, lo_y, lo_z), (hi_x, hi_y, hi_z) = mesh.bounds_mm()
    return {
        # Extents measured about the placement point, since that is where the
        # solid's own origin sits once Geant4 places it.
        "hx": max(abs(lo_x), abs(hi_x)),
        "hz": max(abs(lo_z), abs(hi_z)),
        "outline": mesh.slice_segments("y", 0.0),
        "edges": mesh.wireframe_edges(700),
        "triangles": len(mesh.triangles),
    }


def part_outline(vol):
    """
    A CAD part's drawable form: the box OpenCASCADE measured around it.

    From the part's record, so it is drawn on a machine with no mesher and
    without opening the file. A box and not the part's own silhouette, and
    drawn about the placement point like a mesh, since the part's origin is
    wherever its CAD file put it and not its middle. The part itself is seen
    where its faces are named. None for a record with no box.
    """
    box = (vol.get("params") or {}).get("box_m") or []
    if len(box) != 6:
        return None
    lo_x, lo_y, lo_z, hi_x, hi_y, hi_z = (c * 1e3 for c in box)
    corners = [(x, y, z) for x in (lo_x, hi_x) for y in (lo_y, hi_y)
               for z in (lo_z, hi_z)]
    edges = [(a, b) for i, a in enumerate(corners) for b in corners[i + 1:]
             if sum(1 for k in (0, 1, 2) if a[k] != b[k]) == 1]
    return {
        "hx": max(abs(lo_x), abs(hi_x)),
        "hz": max(abs(lo_z), abs(hi_z)),
        "outline": [((lo_z, lo_x), (hi_z, lo_x)), ((hi_z, lo_x), (hi_z, hi_x)),
                    ((hi_z, hi_x), (lo_z, hi_x)), ((lo_z, hi_x), (lo_z, lo_x))],
        "edges": edges,
    }


def volume_center_mm(vol):
    pos, pu = vol.get("pos", {}), vol.get("pos_unit", "cm")
    return (to_mm(pos.get("z", 0), pu), to_mm(pos.get("x", 0), pu))


def compute_scene(config, colours=None):
    """
    Flatten the config into drawable primitives in millimetres.

    Returns a dict with the world half-extents, a list of shapes, the source
    marker, and any warnings worth surfacing (volumes escaping the World).

    `colours`, where given, is {a placed body's name: 'R G B [A]'}: that
    body's colour over the one written on it. The one way to colour a body a
    repeat's rule places, which is written nowhere - a colour written on the
    description paints every instance alike (stage 6b, review 9, D4).
    """
    colours = colours or {}
    w = config.get("world", {})
    wu = w.get("unit", "m")
    world_hz = to_mm(w.get("half_z", 1), wu)
    world_hx = to_mm(w.get("half_x", 1), wu)

    # Absolute placement: a volume's position is relative to its mother.
    by_name = {v.get("name"): v for v in g4placement.volumes(config)}
    abs_center = {}

    def resolve(vol, seen=None):
        name = vol.get("name")
        if name in abs_center:
            return abs_center[name]
        seen = seen or set()
        if name in seen:            # cycle guard; validation catches this too
            return (0.0, 0.0)
        seen.add(name)
        cz, cx = volume_center_mm(vol)
        mother = vol.get("mother", "World")
        if mother != "World" and mother in by_name:
            mz, mx = resolve(by_name[mother], seen)
            cz, cx = cz + mz, cx + mx
        abs_center[name] = (cz, cx)
        return (cz, cx)

    shapes, warnings = [], []
    for vol in g4placement.volumes(config):
        hz, hx, inner = volume_extent_mm(vol)
        cz, cx = resolve(vol)
        entry = {
            "name": vol.get("name", "?"),
            "shape": vol.get("shape"),
            "cz": cz, "cx": cx, "hz": hz, "hx": hx, "inner": inner,
            "color": parse_color(colours.get(vol.get("name"), vol.get("color"))),
            "sensitive": bool(vol.get("sensitive")),
            "material": vol.get("material", ""),
        }
        if vol.get("shape") == "mesh":
            drawn = mesh_outline(vol)
            if drawn is None:
                warnings.append(f"{vol.get('name')}: the mesh file could not "
                                "be read, so it is not drawn")
                continue
            entry.update(drawn)
            hz, hx = entry["hz"], entry["hx"]
        elif vol.get("shape") == "cad":
            drawn = part_outline(vol)
            if drawn is None:
                warnings.append(f"{vol.get('name')}: its part's record holds "
                                "no size, so it is not drawn")
                continue
            entry.update(drawn)
            hz, hx = entry["hz"], entry["hx"]
        shapes.append(entry)
        if g4placement.turned(vol):
            # Drawn, not computed: the outline is the unturned one, and it says so.
            warnings.append(f"{vol.get('name')} is turned; it is drawn here "
                            "unturned, at its place")
        if abs(cz) + hz > world_hz + 1e-6 or abs(cx) + hx > world_hx + 1e-6:
            warnings.append(f"{vol.get('name')} extends outside the World volume")

    src = config.get("source", {})
    spu = src.get("pos_unit", "cm")
    spos = src.get("pos", {})
    sdir = src.get("dir", {})
    source = {
        "z": to_mm(spos.get("z", 0), spu),
        "x": to_mm(spos.get("x", 0), spu),
        "dz": float(sdir.get("z", 1) or 0),
        "dx": float(sdir.get("x", 0) or 0),
        "particle": src.get("particle", ""),
    }
    if abs(source["z"]) > world_hz or abs(source["x"]) > world_hx:
        warnings.append("Source sits outside the World volume")

    return {"world_hz": world_hz, "world_hx": world_hx,
            "shapes": shapes, "source": source, "warnings": warnings}


def nice_scale_length(span_mm):
    """Pick a round number for the scale bar, roughly a quarter of the view."""
    target = span_mm / 4.0
    if target <= 0:
        return 1.0
    for mult in (1, 2, 5):
        power = 1.0
        while power < 1e7:
            for m in (1, 2, 5):
                cand = m * power
                if cand >= target:
                    return cand
            power *= 10
        break
    return target


def format_mm(value):
    if value >= 1000:
        return f"{value / 1000:g} m"
    if value >= 10:
        return f"{value / 10:g} cm"
    return f"{value:g} mm"


# ---------------------------------------------------------------------------
# 3D projection
#
# Orthographic, with a slight perspective divide so depth reads correctly. No
# OpenGL involved: everything is line segments on a Tk canvas, which keeps the
# app dependency-free and works on machines where the Geant4 OpenGL viewer
# itself refuses to start.
# ---------------------------------------------------------------------------

def rotate_point(x, y, z, azimuth, elevation):
    """Rotate world coordinates into camera space."""
    ca, sa = math.cos(azimuth), math.sin(azimuth)
    x1 = x * ca + z * sa
    z1 = -x * sa + z * ca
    ce, se = math.cos(elevation), math.sin(elevation)
    y2 = y * ce - z1 * se
    z2 = y * se + z1 * ce
    return x1, y2, z2


def circle_points(centre, radius, plane, segments=36):
    """
    Points around a circle in a chosen plane.
    plane: 'xy', 'xz' or 'yz', given as world coordinates.
    """
    cx, cy, cz = centre
    pts = []
    for i in range(segments + 1):
        t = 2.0 * math.pi * i / segments
        c, s = math.cos(t), math.sin(t)
        if plane == "xy":
            pts.append((cx + radius * c, cy + radius * s, cz))
        elif plane == "xz":
            pts.append((cx + radius * c, cy, cz + radius * s))
        else:
            pts.append((cx, cy + radius * c, cz + radius * s))
    return pts


def box_edges(centre, hx, hy, hz):
    """The 12 edges of an axis-aligned box, as pairs of world points."""
    cx, cy, cz = centre
    corners = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            for sz in (-1, 1):
                corners.append((cx + sx * hx, cy + sy * hy, cz + sz * hz))
    idx = [(0, 1), (0, 2), (0, 4), (1, 3), (1, 5), (2, 3),
           (2, 6), (3, 7), (4, 5), (4, 6), (5, 7), (6, 7)]
    return [(corners[a], corners[b]) for a, b in idx]


def shade(hex_color, factor):
    """
    Fade a colour toward the canvas, for cheap depth cueing.

    Toward the *canvas* rather than toward black: on a light ground, darkening
    something to push it back makes it stand out more instead, because contrast
    against paper is what draws the eye. Blending into the background is what
    "further away" looks like whichever way round the ground is.
    """
    h = hex_color.lstrip("#")
    if len(h) != 6:
        return hex_color
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    ground = theme.CANVAS.lstrip("#")
    gr, gg, gb = (int(ground[i:i + 2], 16) for i in (0, 2, 4))
    f = max(0.0, min(1.0, factor))
    mix = lambda c, g: int(g + (c - g) * f)
    return "#%02X%02X%02X" % (mix(r, gr), mix(g, gg), mix(b, gb))


class GeometryPreview(tk.Canvas):
    """
    Detector geometry viewer with a 2D cross-section and an orbitable 3D view.

    2D  - drag to pan, wheel to zoom, double-click to reset.
    3D  - drag to orbit, wheel to zoom, double-click to reset.
    """

    PAD = 26

    def __init__(self, parent, fonts, **kw):
        super().__init__(parent, bg=theme.CANVAS, highlightthickness=1,
                         highlightbackground=theme.HAIRLINE, **kw)
        self.fonts = fonts
        self._config_data = None
        self._colours = {}
        self.mode = "2d"

        # 2D view state
        self.zoom = 1.0
        self.pan_x = 0.0
        self.pan_y = 0.0

        # 3D view state
        self.azimuth = math.radians(35.0)
        self.elevation = math.radians(20.0)
        self.zoom3d = 1.0

        self._drag = None

        self.bind("<Configure>", lambda e: self._redraw())
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", lambda e: setattr(self, "_drag", None))
        self.bind("<Double-Button-1>", lambda e: self.reset_view())
        self.bind("<MouseWheel>", self._on_wheel)          # Windows and macOS
        self.bind("<Button-4>", lambda e: self._zoom_by(1.15))   # Linux
        self.bind("<Button-5>", lambda e: self._zoom_by(1 / 1.15))

    # -- public --
    def show(self, config, colours=None):
        """Draw `config`; `colours` as `compute_scene` takes them."""
        self._config_data = config
        self._colours = dict(colours or {})
        self._redraw()

    def set_mode(self, mode):
        self.mode = "3d" if str(mode).lower() == "3d" else "2d"
        self._redraw()

    def reset_view(self):
        self.zoom = 1.0
        self.pan_x = self.pan_y = 0.0
        self.azimuth = math.radians(35.0)
        self.elevation = math.radians(20.0)
        self.zoom3d = 1.0
        self._redraw()

    # -- interaction --
    def _on_press(self, event):
        self._drag = (event.x, event.y, self.pan_x, self.pan_y,
                      self.azimuth, self.elevation)

    def _on_drag(self, event):
        if not self._drag:
            return
        x0, y0, px, py, az, el = self._drag
        dx, dy = event.x - x0, event.y - y0
        if self.mode == "2d":
            self.pan_x = px + dx
            self.pan_y = py + dy
        else:
            self.azimuth = az + dx * 0.01
            # Clamp elevation so the scene never flips over, which is
            # disorienting and makes the axis labels meaningless.
            self.elevation = max(-math.pi / 2 + 0.05,
                                 min(math.pi / 2 - 0.05, el + dy * 0.01))
        self._redraw()

    def _on_wheel(self, event):
        self._zoom_by(1.15 if event.delta > 0 else 1 / 1.15)

    def _zoom_by(self, factor):
        if self.mode == "2d":
            self.zoom = max(0.15, min(60.0, self.zoom * factor))
        else:
            self.zoom3d = max(0.15, min(60.0, self.zoom3d * factor))
        self._redraw()

    # -- drawing --
    def _redraw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 40 or h < 40 or not self._config_data:
            return
        try:
            scene = compute_scene(self._config_data, self._colours)
        except g4placement.PlacementError as error:
            # a geometry that cannot be placed - a rule nobody can read, a
            # name written with the instances' mark - is said where it would
            # have been drawn, in its own words (stage 6b, review 8, B2)
            self.create_text(10, 10, anchor="nw", width=max(w - 20, 40),
                             text="! " + str(error), fill=theme.POSITIVE,
                             font=self.fonts.data_sm)
            return
        if scene["world_hz"] <= 0 or scene["world_hx"] <= 0:
            return
        if self.mode == "2d":
            self._draw_2d(scene, w, h)
        else:
            self._draw_3d(scene, w, h)
        self._draw_overlay(scene, w, h)

    def _draw_overlay(self, scene, w, h):
        label = ("Z-X slice   drag to pan, wheel to zoom" if self.mode == "2d"
                 else "3D   drag to orbit, wheel to zoom")
        self.create_text(w - 10, 8, anchor="ne", text=label,
                         fill=theme.TEXT_FAINT, font=self.fonts.data_sm)
        for i, msg in enumerate(scene["warnings"][:3]):
            self.create_text(10, 10 + i * 15, anchor="nw", text="! " + msg,
                             fill=theme.POSITIVE, font=self.fonts.data_sm)

    # -- 2D --
    def _draw_2d(self, scene, w, h):
        world_hz, world_hx = scene["world_hz"], scene["world_hx"]
        avail_w = w - 2 * self.PAD
        avail_h = h - 2 * self.PAD - 16
        base = min(avail_w / (2 * world_hz), avail_h / (2 * world_hx))
        scale = base * self.zoom
        cx0 = w / 2 + self.pan_x
        cy0 = (h - 16) / 2 + self.pan_y

        def sx(z):
            return cx0 + z * scale

        def sy(x):
            return cy0 - x * scale

        self._grid_2d(w, h, sx, sy, world_hz, world_hx)

        self.create_rectangle(sx(-world_hz), sy(world_hx), sx(world_hz), sy(-world_hx),
                              outline=theme.HAIRLINE, width=1, dash=(4, 3))
        self.create_text(sx(-world_hz) + 4, sy(world_hx) + 2, anchor="nw",
                         text="World", fill=theme.TEXT_FAINT, font=self.fonts.data_sm)

        for s in sorted(scene["shapes"], key=lambda s: -(s["hz"] * s["hx"])):
            self._shape_2d(s, sx, sy)

        self._beam_2d(scene["source"], sx, sy, world_hz)
        self._scalebar(w, h, scale, world_hz)

    def _grid_2d(self, w, h, sx, sy, world_hz, world_hx):
        step = nice_scale_length(2 * world_hz) / 2.0
        if step <= 0:
            return
        n = int(world_hz / step) + 2
        for i in range(-n, n + 1):
            x = sx(i * step)
            if 0 < x < w:
                self.create_line(x, 0, x, h, fill=theme.CANVAS_GRID)
        n = int(world_hx / step) + 2
        for i in range(-n, n + 1):
            y = sy(i * step)
            if 0 < y < h:
                self.create_line(0, y, w, y, fill=theme.CANVAS_GRID)
        self.create_line(0, sy(0), w, sy(0), fill=theme.CANVAS_EDGE)
        self.create_line(sx(0), 0, sx(0), h, fill=theme.CANVAS_EDGE)

    def _shape_2d(self, s, sx, sy):
        color = s["color"]
        outline = theme.VIOLET if s["sensitive"] else color
        width = 2 if s["sensitive"] else 1
        if s["shape"] in ("mesh", "cad"):
            # For a mesh the real cross-section, sliced from the facets, rather
            # than the bounding box - the whole point of importing the CAD
            # body. For a part, the box OpenCASCADE measured (`part_outline`).
            for (z1, x1), (z2, x2) in s.get("outline", ()):
                self.create_line(sx(s["cz"] + z1), sy(s["cx"] + x1),
                                 sx(s["cz"] + z2), sy(s["cx"] + x2),
                                 fill=outline, width=width)
            self.create_text(sx(s["cz"]), sy(s["cx"] + s["hx"]) - 7,
                             text=s["name"], fill=theme.TEXT,
                             font=self.fonts.data_sm)
            return
        if s["shape"] == "sphere":
            self.create_oval(sx(s["cz"] - s["hz"]), sy(s["cx"] + s["hx"]),
                             sx(s["cz"] + s["hz"]), sy(s["cx"] - s["hx"]),
                             outline=outline, width=width, fill=color, stipple="gray25")
            if s["inner"] > 0:
                self.create_oval(sx(s["cz"] - s["inner"]), sy(s["cx"] + s["inner"]),
                                 sx(s["cz"] + s["inner"]), sy(s["cx"] - s["inner"]),
                                 outline=outline, width=1, fill=theme.CANVAS)
        else:
            self.create_rectangle(sx(s["cz"] - s["hz"]), sy(s["cx"] + s["hx"]),
                                  sx(s["cz"] + s["hz"]), sy(s["cx"] - s["hx"]),
                                  outline=outline, width=width, fill=color,
                                  stipple="gray25")
            if s["inner"] > 0:
                self.create_rectangle(sx(s["cz"] - s["hz"]), sy(s["cx"] + s["inner"]),
                                      sx(s["cz"] + s["hz"]), sy(s["cx"] - s["inner"]),
                                      outline=outline, width=1, fill=theme.CANVAS)
        self.create_text(sx(s["cz"]), sy(s["cx"] + s["hx"]) - 7, text=s["name"],
                         fill=theme.TEXT, font=self.fonts.data_sm)

    def _beam_2d(self, src, sx, sy, world_hz):
        dz, dx = src["dz"], src["dx"]
        norm = math.hypot(dz, dx)
        if norm == 0:
            dz, dx, norm = 1.0, 0.0, 1.0
        length = world_hz * 0.5
        x0, y0 = sx(src["z"]), sy(src["x"])
        x1 = sx(src["z"] + dz / norm * length)
        y1 = sy(src["x"] + dx / norm * length)
        self.create_line(x0, y0, x1, y1, fill=theme.BEAM, width=2,
                         arrow="last", arrowshape=(10, 12, 4))
        self.create_oval(x0 - 4, y0 - 4, x0 + 4, y0 + 4, fill=theme.BEAM, outline="")
        if src["particle"]:
            self.create_text(x0, y0 + 14, text=src["particle"],
                             fill=theme.BEAM, font=self.fonts.data_sm)

    def _scalebar(self, w, h, scale, world_hz):
        bar_mm = nice_scale_length(2 * world_hz)
        px = bar_mm * scale
        # Keep the bar a sensible size on screen as the zoom changes.
        while px > w * 0.45 and bar_mm > 1e-6:
            bar_mm /= 2.0
            px = bar_mm * scale
        while px < 30 and bar_mm < 1e9:
            bar_mm *= 2.0
            px = bar_mm * scale
        if px < 10 or px > w - 40:
            return
        x0, y = 14, h - 12
        self.create_line(x0, y, x0 + px, y, fill=theme.TEXT_MUTED, width=2)
        for x in (x0, x0 + px):
            self.create_line(x, y - 4, x, y + 4, fill=theme.TEXT_MUTED)
        self.create_text(x0 + px + 8, y, anchor="w", text=format_mm(bar_mm),
                         fill=theme.TEXT_MUTED, font=self.fonts.data_sm)

    # -- 3D --
    def _draw_3d(self, scene, w, h):
        world_hz, world_hx = scene["world_hz"], scene["world_hx"]
        world_hy = to_mm(self._config_data["world"].get("half_y", world_hx),
                         self._config_data["world"].get("unit", "cm"))
        extent = max(world_hz, world_hx, world_hy)
        if extent <= 0:
            return
        base = min(w - 2 * self.PAD, h - 2 * self.PAD) / (2.6 * extent)
        scale = base * self.zoom3d
        cx0, cy0 = w / 2, h / 2

        def project(p):
            x, y, z = rotate_point(p[0], p[1], p[2], self.azimuth, self.elevation)
            return (cx0 + x * scale, cy0 - y * scale, z)

        segments = []          # (depth, points, colour, width)

        def add(points, colour, width=1, closed=False):
            proj = [project(p) for p in points]
            if closed:
                proj.append(proj[0])
            depth = sum(p[2] for p in proj) / len(proj)
            segments.append((depth, proj, colour, width))

        # World box, drawn faint
        for a, b in box_edges((0, 0, 0), world_hx, world_hy, world_hz):
            add([a, b], theme.CANVAS_EDGE, 1)

        for s in scene["shapes"]:
            colour = theme.VIOLET if s["sensitive"] else s["color"]
            width = 2 if s["sensitive"] else 1
            # The scene is a Z-X slice, so y extent is not carried through;
            # assume rotational symmetry about the beam for round shapes and a
            # square cross-section for boxes.
            cy = 0.0
            centre = (s["cx"], cy, s["cz"])
            if s["shape"] in ("mesh", "cad"):
                for (ax, ay, az), (bx, by, bz) in s.get("edges", ()):
                    add([(s["cx"] + ax, cy + ay, s["cz"] + az),
                         (s["cx"] + bx, cy + by, s["cz"] + bz)], colour, 1)
                continue
            if s["shape"] == "box":
                for a, b in box_edges(centre, s["hx"], s["hx"], s["hz"]):
                    add([a, b], colour, width)
            elif s["shape"] == "sphere":
                for plane in ("xy", "xz", "yz"):
                    add(circle_points(centre, s["hx"], plane), colour, width)
                if s["inner"] > 0:
                    for plane in ("xy", "xz"):
                        add(circle_points(centre, s["inner"], plane),
                            shade(colour, 0.6), 1)
            elif s["shape"] == "tube":
                for zoff in (-s["hz"], s["hz"]):
                    c = (s["cx"], cy, s["cz"] + zoff)
                    add(circle_points(c, s["hx"], "xy"), colour, width)
                    if s["inner"] > 0:
                        add(circle_points(c, s["inner"], "xy"),
                            shade(colour, 0.6), 1)
                for ang in (0, math.pi / 2, math.pi, 3 * math.pi / 2):
                    px = s["cx"] + s["hx"] * math.cos(ang)
                    py = cy + s["hx"] * math.sin(ang)
                    add([(px, py, s["cz"] - s["hz"]), (px, py, s["cz"] + s["hz"])],
                        colour, width)

        # Beam
        src = scene["source"]
        dz, dx = src["dz"], src["dx"]
        norm = math.hypot(dz, dx) or 1.0
        length = world_hz * 0.6
        p0 = (src["x"], 0.0, src["z"])
        p1 = (src["x"] + dx / norm * length, 0.0, src["z"] + dz / norm * length)
        add([p0, p1], theme.BEAM, 2)

        # Painter's algorithm: far things first, so near geometry sits on top.
        segments.sort(key=lambda item: item[0])
        depths = [item[0] for item in segments]
        dmin, dmax = (min(depths), max(depths)) if depths else (0.0, 1.0)
        span = (dmax - dmin) or 1.0

        for depth, proj, colour, width in segments:
            # Fade distant edges so the shape reads as three-dimensional.
            f = 0.62 + 0.38 * ((depth - dmin) / span)
            flat = []
            for x, y, _ in proj:
                flat.extend((x, y))
            if len(flat) >= 4:
                self.create_line(*flat, fill=shade(colour, f), width=width)

        # Labels above each shape, not through it. Using the topmost projected
        # point keeps the text clear of the wireframe at any orientation.
        for s in scene["shapes"]:
            reach = max(s["hx"], s["hz"])
            candidates = [project((s["cx"] + dx * reach, dy * reach,
                                   s["cz"] + dz * reach))
                          for dx, dy, dz in ((0, 1, 0), (0, -1, 0), (1, 0, 0),
                                             (-1, 0, 0), (0, 0, 1), (0, 0, -1))]
            top = min(candidates, key=lambda p: p[1])
            cx_s, _, _ = project((s["cx"], 0.0, s["cz"]))
            self.create_text(cx_s, top[1] - 8, text=s["name"], fill=theme.TEXT,
                             font=self.fonts.data_sm)

        self._axes_3d(w, h, scale)

    def _axes_3d(self, w, h, scale):
        """Small orientation gnomon, so you can tell which way the beam runs."""
        ox, oy = 34, h - 34
        length = 22
        axes = (((1, 0, 0), "X", theme.POSITIVE),
                ((0, 1, 0), "Y", theme.NEUTRAL),
                ((0, 0, 1), "Z", theme.BEAM))
        for vec, label, colour in axes:
            x, y, _ = rotate_point(vec[0], vec[1], vec[2],
                                   self.azimuth, self.elevation)
            ex, ey = ox + x * length, oy - y * length
            self.create_line(ox, oy, ex, ey, fill=colour, width=2)
            self.create_text(ex + 5 * (1 if ex >= ox else -1), ey,
                             text=label, fill=colour, font=self.fonts.data_sm)


class SpectrumPlot(tk.Canvas):
    """
    Log-scale gamma spectrum with zoom and pan.

    Log y is not a preference: peak-to-continuum ratios span five or six
    decades, and on a linear axis everything but the tallest peak collapses
    onto the baseline.

    Drag a box to zoom into an energy range, wheel to zoom about the cursor,
    right-drag to pan, double-click to reset.
    """

    PAD_L = 52
    PAD_R = 12
    PAD_T = 14
    PAD_B = 30

    def __init__(self, parent, fonts, **kw):
        super().__init__(parent, bg=theme.CANVAS, highlightthickness=1,
                         highlightbackground=theme.HAIRLINE, **kw)
        self.fonts = fonts
        self._counts = None
        self._cal = None
        self._marks = []
        self.view_lo = 0.0
        self.view_hi = None          # None means "full range"
        self._sel = None
        self._pan = None

        self.bind("<Configure>", lambda e: self._redraw())
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", lambda e: self.delete("cursor"))
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_select)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<Double-Button-1>", lambda e: self.reset_view())
        self.bind("<ButtonPress-3>", self._on_pan_start)
        self.bind("<B3-Motion>", self._on_pan)
        self.bind("<ButtonRelease-3>", lambda e: setattr(self, "_pan", None))
        self.bind("<MouseWheel>", self._on_wheel)
        self.bind("<Button-4>", lambda e: self._zoom_at(e.x, 1 / 1.25))
        self.bind("<Button-5>", lambda e: self._zoom_at(e.x, 1.25))

    # -- public --
    def show(self, counts, cal, marks=None):
        first = self._cal is None
        self._counts = counts
        self._cal = cal
        self._marks = marks or []
        if first or self.view_hi is None:
            self.view_lo, self.view_hi = 0.0, cal.e_max
        self._redraw()

    def clear(self):
        self._counts = None
        self.delete("all")

    def reset_view(self):
        if self._cal:
            self.view_lo, self.view_hi = 0.0, self._cal.e_max
            self._redraw()

    def zoom_to(self, lo, hi):
        if self._cal and hi > lo:
            self.view_lo = max(0.0, lo)
            self.view_hi = min(self._cal.e_max, hi)
            self._redraw()

    # -- interaction --
    def _plot_box(self):
        w, h = self.winfo_width(), self.winfo_height()
        return w, h, w - self.PAD_L - self.PAD_R, h - self.PAD_T - self.PAD_B

    def _energy_at(self, x):
        _, _, pw, _ = self._plot_box()
        if pw <= 0 or self.view_hi is None:
            return 0.0
        frac = (x - self.PAD_L) / pw
        return self.view_lo + frac * (self.view_hi - self.view_lo)

    def _on_press(self, event):
        self._sel = (event.x, event.x)

    def _on_select(self, event):
        if self._sel:
            self._sel = (self._sel[0], event.x)
            self._redraw()

    def _on_release(self, event):
        if not self._sel:
            return
        x0, x1 = self._sel
        self._sel = None
        if abs(x1 - x0) < 6:            # a click, not a drag
            self._redraw()
            return
        lo = self._energy_at(min(x0, x1))
        hi = self._energy_at(max(x0, x1))
        if hi - lo > 0.5:
            self.zoom_to(lo, hi)
        else:
            self._redraw()

    def _on_pan_start(self, event):
        self._pan = (event.x, self.view_lo, self.view_hi)

    def _on_pan(self, event):
        if not self._pan or self.view_hi is None:
            return
        x0, lo0, hi0 = self._pan
        _, _, pw, _ = self._plot_box()
        if pw <= 0:
            return
        shift = -(event.x - x0) / pw * (hi0 - lo0)
        span = hi0 - lo0
        lo = lo0 + shift
        lo = max(0.0, min(self._cal.e_max - span, lo))
        self.view_lo, self.view_hi = lo, lo + span
        self._redraw()

    def _on_wheel(self, event):
        self._zoom_at(event.x, 1 / 1.25 if event.delta > 0 else 1.25)

    def _zoom_at(self, x, factor):
        """Zoom about the cursor, so the feature under it stays put."""
        if self.view_hi is None or not self._cal:
            return
        pivot = self._energy_at(x)
        span = (self.view_hi - self.view_lo) * factor
        span = max(1.0, min(self._cal.e_max, span))
        frac = ((pivot - self.view_lo) / (self.view_hi - self.view_lo)
                if self.view_hi > self.view_lo else 0.5)
        lo = pivot - frac * span
        lo = max(0.0, min(self._cal.e_max - span, lo))
        self.view_lo, self.view_hi = lo, lo + span
        self._redraw()

    # -- drawing --
    def _redraw(self):
        self.delete("all")
        if not self._counts or not self._cal:
            return
        w, h, pw, ph = self._plot_box()
        if pw < 40 or ph < 30:
            return

        counts, cal = self._counts, self._cal
        lo_e = self.view_lo
        hi_e = self.view_hi if self.view_hi else cal.e_max
        if hi_e <= lo_e:
            return

        ch_lo = max(0, int(cal.channel(lo_e)))
        ch_hi = min(len(counts) - 1, int(cal.channel(hi_e)) + 1)
        if ch_hi <= ch_lo:
            return

        window = counts[ch_lo:ch_hi + 1]
        peak = max(window) if window else 1
        if peak <= 0:
            peak = 1
        lmax = math.log10(peak + 1.0) or 1.0

        def px(energy):
            return self.PAD_L + (energy - lo_e) / (hi_e - lo_e) * pw

        def py(count):
            return self.PAD_T + ph - (math.log10(count + 1.0) / lmax) * ph

        for dec in range(int(lmax) + 1):
            y = self.PAD_T + ph - (dec / lmax) * ph
            self.create_line(self.PAD_L, y, w - self.PAD_R, y, fill=theme.CANVAS_GRID)
            self.create_text(self.PAD_L - 6, y, anchor="e", text=f"1e{dec}",
                             fill=theme.TEXT_FAINT, font=self.fonts.data_sm)

        span = hi_e - lo_e
        for candidate in (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000):
            if span / candidate <= 8:
                step = candidate
                break
        else:
            step = 5000
        e = math.ceil(lo_e / step) * step
        while e <= hi_e:
            x = px(e)
            self.create_line(x, self.PAD_T, x, self.PAD_T + ph, fill=theme.CANVAS_GRID)
            self.create_text(x, self.PAD_T + ph + 6, anchor="n",
                             text=f"{e:g}", fill=theme.TEXT_FAINT,
                             font=self.fonts.data_sm)
            e += step
        self.create_text(self.PAD_L + pw / 2, h - 4, anchor="s", text="keV",
                         fill=theme.TEXT_MUTED, font=self.fonts.data_sm)

        # Trace: one point per pixel column, taking the maximum so narrow peaks
        # survive downsampling.
        pts = []
        cols = max(1, int(pw))
        n = ch_hi - ch_lo + 1
        for col in range(cols + 1):
            i0 = ch_lo + int(col * n / cols)
            i1 = ch_lo + max(int(col * n / cols) + 1, int((col + 1) * n / cols))
            chunk = counts[i0:min(i1, len(counts))]
            if not chunk:
                continue
            pts.append(self.PAD_L + col)
            pts.append(py(max(chunk)))
        if len(pts) >= 4:
            self.create_line(*pts, fill=theme.BEAM, width=1)

        for energy, label in self._marks:
            if energy < lo_e or energy > hi_e:
                continue
            x = px(energy)
            self.create_line(x, self.PAD_T, x, self.PAD_T + 7, fill=theme.POSITIVE)
            if label:
                self.create_text(x, self.PAD_T + 9, anchor="n", text=label,
                                 fill=theme.POSITIVE, font=self.fonts.data_sm)

        if self._sel:
            x0, x1 = self._sel
            self.create_rectangle(min(x0, x1), self.PAD_T, max(x0, x1),
                                  self.PAD_T + ph, outline=theme.BEAM,
                                  fill=theme.BEAM, stipple="gray12")

        zoomed = not (abs(lo_e) < 1e-6 and abs(hi_e - cal.e_max) < 1e-6)
        hint = (f"{lo_e:.0f} - {hi_e:.0f} keV   double-click to reset" if zoomed
                else "drag a box to zoom, right-drag to pan")
        self.create_text(w - self.PAD_R, 4, anchor="ne", text=hint,
                         fill=theme.TEXT_FAINT, font=self.fonts.data_sm)

    def _on_motion(self, event):
        self.delete("cursor")
        if not self._counts or not self._cal or self._sel:
            return
        w, h, pw, ph = self._plot_box()
        if pw < 40 or event.x < self.PAD_L or event.x > self.PAD_L + pw:
            return
        energy = self._energy_at(event.x)
        ch = int(self._cal.channel(energy))
        if ch < 0 or ch >= len(self._counts):
            return
        self.create_line(event.x, self.PAD_T, event.x, self.PAD_T + ph,
                         fill=theme.TEXT_FAINT, dash=(2, 2), tags="cursor")
        text = f"{energy:.1f} keV   ch {ch}   {int(self._counts[ch])} counts"
        anchor = "ne" if event.x > self.PAD_L + pw * 0.6 else "nw"
        x = event.x - 6 if anchor == "ne" else event.x + 6
        self.create_text(x, self.PAD_T + 18, anchor=anchor, text=text,
                         fill=theme.TEXT, font=self.fonts.data_sm, tags="cursor")


class ResponseCurvePlot(tk.Canvas):
    """
    Efficiency and peak-to-total against energy, on log axes.

    Shows the Geant4-measured curve against the parametric one it replaces, so
    the difference between a modelled detector and a simulated one is visible
    rather than asserted.
    """

    PAD_L = 64
    PAD_R = 120
    PAD_T = 18
    PAD_B = 40

    def __init__(self, parent, fonts, **kw):
        super().__init__(parent, bg=theme.CANVAS, highlightthickness=1,
                         highlightbackground=theme.HAIRLINE, **kw)
        self.fonts = fonts
        self._measured = None
        self._model = None
        self.bind("<Configure>", lambda e: self._redraw())
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", lambda e: self.delete("cursor"))

    def show(self, measured, model=None):
        self._measured = measured
        self._model = model
        self._redraw()

    def _redraw(self):
        self.delete("all")
        if not self._measured:
            return
        w, h = self.winfo_width(), self.winfo_height()
        pw, ph = w - self.PAD_L - self.PAD_R, h - self.PAD_T - self.PAD_B
        if pw < 60 or ph < 40:
            return

        det = self._measured
        lo, hi = det.energy_range
        if hi <= lo:
            return
        elo, ehi = math.log10(max(lo, 1.0)), math.log10(hi)

        effs = [det.peak_efficiency(p["energy"]) for p in det.matrix.points]
        effs = [e for e in effs if e > 0]
        if not effs:
            return
        ylo, yhi = math.log10(min(effs)) - 0.2, math.log10(max(effs)) + 0.2

        def px(e):
            return self.PAD_L + (math.log10(max(e, 1.0)) - elo) / (ehi - elo) * pw

        def py(v):
            if v <= 0:
                return self.PAD_T + ph
            return self.PAD_T + ph - (math.log10(v) - ylo) / (yhi - ylo) * ph

        def py_pt(v):
            return self.PAD_T + ph - max(0.0, min(1.0, v)) * ph

        # grids
        for dec in range(int(math.floor(ylo)), int(math.ceil(yhi)) + 1):
            y = py(10 ** dec)
            if self.PAD_T <= y <= self.PAD_T + ph:
                self.create_line(self.PAD_L, y, w - self.PAD_R, y, fill=theme.CANVAS_GRID)
                self.create_text(self.PAD_L - 8, y, anchor="e", text=f"1e{dec}",
                                 fill=theme.BEAM, font=self.fonts.data_sm)
        for e in (30, 50, 100, 200, 500, 1000, 2000, 3000):
            if not (lo <= e <= hi):
                continue
            x = px(e)
            self.create_line(x, self.PAD_T, x, self.PAD_T + ph, fill=theme.CANVAS_GRID)
            self.create_text(x, self.PAD_T + ph + 6, anchor="n", text=str(e),
                             fill=theme.TEXT_FAINT, font=self.fonts.data_sm)
        self.create_text(self.PAD_L + pw / 2, h - 6, anchor="s", text="energy (keV)",
                         fill=theme.TEXT_MUTED, font=self.fonts.data_sm)
        self.create_text(self.PAD_L - 8, self.PAD_T - 6, anchor="e", text="eff",
                         fill=theme.BEAM, font=self.fonts.data_sm)
        # right axis for peak-to-total
        for frac in (0.0, 0.25, 0.5, 0.75, 1.0):
            y = py_pt(frac)
            self.create_text(w - self.PAD_R + 8, y, anchor="w", text=f"{frac:.2f}",
                             fill=theme.POSITIVE, font=self.fonts.data_sm)

        def curve(fn, colour, dash=None, y_of=py):
            pts = []
            steps = 220
            for i in range(steps + 1):
                e = 10 ** (elo + (ehi - elo) * i / steps)
                v = fn(e)
                if v is None:
                    continue
                pts.extend((px(e), y_of(v)))
            if len(pts) >= 4:
                self.create_line(*pts, fill=colour, width=2,
                                 dash=dash or ())

        curve(det.peak_efficiency, theme.BEAM)
        curve(det.peak_to_total, theme.POSITIVE, y_of=py_pt)
        if self._model:
            curve(self._model.peak_efficiency, theme.BEAM, dash=(4, 3))
            curve(self._model.peak_to_total, theme.POSITIVE, dash=(4, 3), y_of=py_pt)

        # the actual simulated points
        for p in det.matrix.points:
            if p["peak_eff"] <= 0:
                continue
            x, y = px(p["energy"]), py(p["peak_eff"])
            self.create_oval(x - 1.5, y - 1.5, x + 1.5, y + 1.5,
                             fill=theme.BEAM, outline="")

        legend = [(theme.BEAM, "peak efficiency (left)"),
                  (theme.POSITIVE, "peak-to-total (right)"),
                  (theme.TEXT_FAINT, "dashed = parametric")]
        for i, (colour, label) in enumerate(legend):
            y = self.PAD_T + 6 + i * 16
            self.create_line(w - self.PAD_R + 8, y, w - self.PAD_R + 26, y,
                             fill=colour, width=2)
            self.create_text(w - self.PAD_R + 30, y, anchor="w", text=label,
                             fill=colour, font=self.fonts.data_sm)

    def _on_motion(self, event):
        self.delete("cursor")
        if not self._measured:
            return
        w, h = self.winfo_width(), self.winfo_height()
        pw = w - self.PAD_L - self.PAD_R
        if pw < 60 or not (self.PAD_L <= event.x <= self.PAD_L + pw):
            return
        det = self._measured
        lo, hi = det.energy_range
        elo, ehi = math.log10(max(lo, 1.0)), math.log10(hi)
        e = 10 ** (elo + (ehi - elo) * (event.x - self.PAD_L) / pw)
        self.create_line(event.x, self.PAD_T, event.x, h - self.PAD_B,
                         fill=theme.TEXT_FAINT, dash=(2, 2), tags="cursor")
        text = (f"{e:.0f} keV   eff {det.peak_efficiency(e):.3e}   "
                f"P/T {det.peak_to_total(e):.3f}")
        anchor = "ne" if event.x > self.PAD_L + pw * 0.55 else "nw"
        x = event.x - 6 if anchor == "ne" else event.x + 6
        self.create_text(x, self.PAD_T + 2, anchor=anchor, text=text,
                         fill=theme.TEXT, font=self.fonts.data_sm, tags="cursor")
