"""
g4viewui.py - the field views, live in the window.

`g4sysui` draws the scalar traces; this draws everything a scalar cannot hold.
A profile along a body, that profile's whole history as one picture, a mesh
field cut open or seen from outside, and the run's own account of how well it
solved - each on a plain `tk.Canvas`, in the same instrument idiom as the
geometry preview.

Every one of these draws from `g4viz`. The ramps, the scales, the marching
tetrahedra and the back-face cull all live there, and these widgets are the
second renderer over the same arithmetic. That is the point: the slice on
screen and the slice in the exported report are the same cut of the same mesh
in the same colours, because there is one implementation of the cut and one
definition of the colours. Two implementations would agree on the day they
were written and drift by the following month.

Nothing here owns application state. A widget is handed a field, or a series
of them, and draws it; what to hand it is the caller's business.
"""

import math
import tkinter as tk

import g4viz
import theme

MODULE_VERSION = 1

PAD_L, PAD_R, PAD_T, PAD_B = 78, 16, 26, 44


class _Plot(tk.Canvas):
    """Shared frame-drawing for the framed views.

    Not a general plotting widget - just the parts every one of these needs
    and would otherwise each get slightly wrong: a plot box that survives
    being resized to nothing, axes with round numbers on them, and a redraw
    that is bound to `<Configure>` so the picture follows the window.
    """

    def __init__(self, parent, fonts, **kw):
        super().__init__(parent, bg=theme.CANVAS, highlightthickness=1,
                         highlightbackground=theme.HAIRLINE, **kw)
        self.fonts = fonts
        self.bind("<Configure>", lambda e: self.redraw())
        # And on being shown. A widget on a notebook page nobody has opened
        # yet has a width of one pixel, so anything handed to it before then
        # draws nothing; <Configure> usually rescues that when the page is
        # first displayed, but a page opened at exactly the size it was built
        # for never fires one.
        self.bind("<Map>", lambda e: self.redraw())

    # -- geometry --
    def box(self):
        width, height = self.winfo_width(), self.winfo_height()
        return (width, height, width - PAD_L - PAD_R, height - PAD_T - PAD_B)

    def too_small(self):
        _w, _h, plot_w, plot_h = self.box()
        return plot_w < 60 or plot_h < 50

    def nothing(self, message):
        width, height = self.winfo_width(), self.winfo_height()
        self.create_text(width / 2, height / 2, text=message,
                         fill=theme.TEXT_MUTED, font=(self.fonts.ui, 11))

    def frame(self, x_scale, y_scale, x_label="", y_label="", grid=True):
        left, right = x_scale.pixel_low, x_scale.pixel_high
        bottom, top = y_scale.pixel_low, y_scale.pixel_high
        for value in x_scale.ticks():
            x = x_scale(value)
            if x is None or not (left - 0.5 <= x <= right + 0.5):
                continue
            if grid:
                self.create_line(x, top, x, bottom, fill=theme.CANVAS_GRID)
            self.create_line(x, bottom, x, bottom + 4, fill=theme.CANVAS_EDGE)
            self.create_text(x, bottom + 7, anchor="n", text=g4viz.fmt(value),
                             fill=theme.TEXT_MUTED, font=self.fonts.data_sm)
        for value in y_scale.ticks():
            y = y_scale(value)
            if y is None or not (top - 0.5 <= y <= bottom + 0.5):
                continue
            if grid:
                self.create_line(left, y, right, y, fill=theme.CANVAS_GRID)
            self.create_line(left - 4, y, left, y, fill=theme.CANVAS_EDGE)
            self.create_text(left - 7, y, anchor="e", text=g4viz.fmt(value),
                             fill=theme.TEXT_MUTED, font=self.fonts.data_sm)
        self.create_rectangle(left, top, right, bottom,
                              outline=theme.CANVAS_EDGE)
        if x_label:
            self.create_text((left + right) / 2, bottom + 22, anchor="n",
                             text=x_label, fill=theme.TEXT_FAINT,
                             font=self.fonts.small)
        if y_label:
            self.create_text(11, (top + bottom) / 2, anchor="center",
                             text=y_label, fill=theme.TEXT_FAINT,
                             font=self.fonts.small, angle=90)

    def colour_bar(self, x, y, width, height, low, high, label=""):
        """The ramp with its numbers, drawn in bands because tk has no gradient."""
        steps = 48
        for index in range(steps):
            fraction = index / (steps - 1)
            band = height / steps
            self.create_rectangle(x, y + height - (index + 1) * band, x + width,
                                  y + height - index * band + 1,
                                  fill=g4viz.sample(g4viz.SEQUENTIAL, fraction),
                                  outline="")
        self.create_rectangle(x, y, x + width, y + height,
                              outline=theme.CANVAS_EDGE)
        for fraction in (0.0, 0.5, 1.0):
            value = low + (high - low) * fraction
            self.create_text(x + width + 4, y + height - fraction * height,
                             anchor="w", text=g4viz.fmt(value),
                             fill=theme.TEXT_MUTED, font=self.fonts.data_sm)
        if label:
            self.create_text(x - 4, y + height / 2, anchor="center",
                             text=label, fill=theme.TEXT_FAINT,
                             font=self.fonts.small, angle=90)

    def redraw(self):                                          # overridden
        raise NotImplementedError


class ProfileView(_Plot):
    """A `Field` at one instant: steps at their real widths, filled by value.

    Held to the range the field covers over the whole run rather than over
    the instant on screen, so that scrubbing the time bar moves the profile
    and not the axis underneath it. A profile that always fills the frame
    tells you nothing about whether anything happened.
    """

    def __init__(self, parent, fonts, **kw):
        super().__init__(parent, fonts, **kw)
        self.series = []
        self.moment = 0.0
        self.quantity = ""
        self.unit = ""
        self.limit = None
        self._span = None
        self.bind("<Motion>", self._hover)
        self.bind("<Leave>", lambda e: self.delete("cursor"))

    def show(self, series, moment=None, quantity="", unit="", limit=None):
        self.series = list(series or [])
        self.quantity, self.unit, self.limit = quantity, unit, limit
        self._span = g4viz.value_span(self.series) if self.series else None
        if moment is not None:
            self.moment = float(moment)
        self.redraw()

    def set_moment(self, moment):
        self.moment = float(moment)
        self.redraw()

    def _at(self):
        if not self.series:
            return None
        return min(self.series, key=lambda pair: abs(pair[0] - self.moment))[1]

    def _scales(self):
        _w, _h, plot_w, plot_h = self.box()
        low, high = self._span
        margin = (high - low) * 0.06 or 1.0
        return (g4viz.Scale(0.0, 1.0, PAD_L, PAD_L + plot_w),
                g4viz.Scale(low - margin, high + margin,
                            PAD_T + plot_h, PAD_T))

    def redraw(self):
        self.delete("all")
        if self.too_small():
            return
        field = self._at()
        if field is None:
            self.nothing("no field recorded")
            return
        x, y = self._scales()
        low, high = self._span
        span = (high - low) or 1.0
        self.frame(x, y,
                   f"across the body{f' along {field.axis}' if field.axis else ''}"
                   f"  (0 to 1)",
                   f"{self.quantity or 'value'}"
                   f"{f' ({self.unit})' if self.unit else ''}")

        bottom = y.pixel_low
        for index, value in enumerate(field.values):
            x0, x1 = x(field.edges[index]), x(field.edges[index + 1])
            py = y(value)
            if py is None:
                continue
            colour = g4viz.sample(g4viz.SEQUENTIAL, (value - low) / span)
            self.create_rectangle(x0, min(py, bottom), max(x1 - 1, x0 + 1),
                                  bottom,
                                  fill=g4viz.mix(colour, theme.CANVAS, 0.45),
                                  outline="")
            self.create_line(x0, py, x1, py, fill=g4viz.SEQUENTIAL[5], width=2)
            if index:
                previous = y(field.values[index - 1])
                if previous is not None:
                    self.create_line(x0, previous, x0, py,
                                     fill=g4viz.SEQUENTIAL[5], width=2)
        if self.limit is not None:
            py = y(self.limit)
            if py is not None:
                self.create_line(x.pixel_low, py, x.pixel_high, py,
                                 fill=theme.DANGER, width=1, dash=(5, 3))

    def _hover(self, event):
        self.delete("cursor")
        field = self._at()
        if field is None or self.too_small():
            return
        x, _y = self._scales()
        if not (x.pixel_low <= event.x <= x.pixel_high):
            return
        place = x.invert(event.x)
        for index in range(len(field.values)):
            if field.edges[index] <= place <= field.edges[index + 1]:
                self.create_line(event.x, PAD_T, event.x,
                                 self.winfo_height() - PAD_B,
                                 fill=theme.CANVAS_EDGE, dash=(2, 3),
                                 tags="cursor")
                self.create_text(
                    event.x + 8, PAD_T + 6, anchor="nw",
                    text=f"at {place:.3f}: {g4viz.fmt(field.values[index])} "
                         f"{self.unit}",
                    fill=theme.TEXT, font=self.fonts.data_sm, tags="cursor")
                return


class CarpetView(_Plot):
    """A profile's whole run: time across, position up, value in colour.

    The one view that answers "when" without being played. Everything else
    here shows an instant and needs the time bar dragged to become a story.
    """

    def __init__(self, parent, fonts, **kw):
        super().__init__(parent, fonts, **kw)
        self.series = []
        self.marker = None
        self.quantity = ""
        self.unit = ""
        self._span = None

    def show(self, series, quantity="", unit=""):
        self.series = list(series or [])
        self.quantity, self.unit = quantity, unit
        self._span = g4viz.value_span(self.series) if self.series else None
        self.redraw()

    def set_marker(self, moment):
        self.marker = None if moment is None else float(moment)
        self.redraw()

    def redraw(self):
        self.delete("all")
        if self.too_small():
            return
        if len(self.series) < 2:
            self.nothing("one moment only - nothing to draw across time")
            return
        _w, _h, plot_w, plot_h = self.box()
        bar = 92
        times = [t for t, _f in self.series]
        low, high = self._span
        span = (high - low) or 1.0
        x = g4viz.Scale(times[0], times[-1], PAD_L, PAD_L + plot_w - bar)
        y = g4viz.Scale(0.0, 1.0, PAD_T + plot_h, PAD_T)
        self.frame(x, y, "time (s)", "across the body (0 to 1)", grid=False)

        for index, (moment, field) in enumerate(self.series):
            x0 = x(moment)
            if index + 1 < len(times):
                x1 = x(times[index + 1])
            else:
                x1 = min(x(times[-1]) + (x(times[-1]) - x(times[-2])),
                         x.pixel_high)
            for cell, value in enumerate(field.values):
                y0, y1 = y(field.edges[cell + 1]), y(field.edges[cell])
                self.create_rectangle(
                    x0, y0, max(x1, x0 + 1), max(y1, y0 + 1), outline="",
                    fill=g4viz.sample(g4viz.SEQUENTIAL, (value - low) / span))
        self.create_rectangle(x.pixel_low, y.pixel_high, x.pixel_high,
                              y.pixel_low, outline=theme.CANVAS_EDGE)
        if self.marker is not None:
            px = x(self.marker)
            if px is not None and x.pixel_low <= px <= x.pixel_high:
                self.create_line(px, y.pixel_high, px, y.pixel_low,
                                 fill=theme.TEXT, width=1, dash=(2, 3))
        self.colour_bar(PAD_L + plot_w - bar + 34, PAD_T + 4, 12, plot_h - 8,
                        low, high,
                        f"{self.quantity}{f' ({self.unit})' if self.unit else ''}")


class MeshView(_Plot):
    """A mesh field: its outside, or a plane cut through it.

    Drag to turn it. The two modes answer different questions and neither
    replaces the other - the surface says what the boundary is doing, which
    is where the boundary condition is and where a thermocouple would go,
    and the cut says what is happening inside, which is the reason the body
    was meshed at all.
    """

    MODES = ("surface", "slice")

    def __init__(self, parent, fonts, **kw):
        super().__init__(parent, fonts, **kw)
        self.field = None
        self.mode = "surface"
        self.axis = 2
        self.position = None
        self.azimuth, self.elevation = 35.0, 22.0
        self.quantity, self.unit = "", ""
        self._span = None
        self._drag = None
        self.bind("<ButtonPress-1>", self._grab)
        self.bind("<B1-Motion>", self._turn)
        self.bind("<ButtonRelease-1>", lambda e: setattr(self, "_drag", None))
        self.bind("<Double-Button-1>", lambda e: self.reset_view())

    def show(self, field, quantity="", unit="", span=None):
        self.field = field
        self.quantity, self.unit = quantity, unit
        if span is not None:
            self._span = span
        elif field is not None:
            self._span = g4viz.span_of(field.values, pad=0.0)
        self.redraw()

    def set_mode(self, mode):
        if mode in self.MODES:
            self.mode = mode
            self.redraw()

    def set_cut(self, axis=None, fraction=None):
        """Which plane to cut on, and where along it as a fraction of the body."""
        if axis is not None:
            self.axis = int(axis)
        if fraction is not None and self.field is not None:
            low, high = g4viz.bounds(self.field.mesh)
            self.position = (low[self.axis]
                             + (high[self.axis] - low[self.axis]) * fraction)
        self.redraw()

    def reset_view(self):
        self.azimuth, self.elevation = 35.0, 22.0
        self.redraw()

    def _grab(self, event):
        self._drag = (event.x, event.y, self.azimuth, self.elevation)

    def _turn(self, event):
        if not self._drag:
            return
        x0, y0, azimuth, elevation = self._drag
        self.azimuth = (azimuth + (event.x - x0) * 0.6) % 360
        # Stopped short of the poles: at ninety degrees the projection is flat
        # on and the body has no silhouette, which looks like a bug.
        self.elevation = max(-85.0, min(85.0, elevation - (event.y - y0) * 0.5))
        self.redraw()

    def redraw(self):
        self.delete("all")
        if self.too_small():
            return
        if self.field is None:
            self.nothing("no mesh field recorded")
            return
        width, height = self.winfo_width(), self.winfo_height()
        # Room for the bar, its rotated label and the widest number that can
        # sit beside it. Measured off the label rather than assumed, because
        # a temperature in kelvin and a dose in grays are not the same width.
        bar = 108
        left, right = 14, width - bar
        top, bottom = 34, height - 20
        low, high = self._span
        span = (high - low) or 1.0

        if self.mode == "surface":
            shapes = [(flat, value) for flat, value, _d
                      in g4viz.shell(self.field, self.azimuth, self.elevation)]
            note = (f"{len(shapes)} facets, seen from {self.azimuth:.0f}° "
                    f"round and {self.elevation:.0f}° up · drag to turn")
        else:
            polygons = g4viz.cut(self.field, self.axis, self.position)
            other = [i for i in (0, 1, 2) if i != self.axis]
            shapes = [([(p[0], -p[1]) for p in points], value)
                      for points, value in polygons]
            corner_low, corner_high = g4viz.bounds(self.field.mesh)
            place = (self.position if self.position is not None
                     else (corner_low[self.axis] + corner_high[self.axis]) / 2)
            note = (f"{'xyz'[self.axis]} = {g4viz.fmt(place)} m · "
                    f"{len(polygons)} cells cut · "
                    f"{'xyz'[other[0]]} across, {'xyz'[other[1]]} up")

        if not shapes:
            self.nothing("nothing to draw at this angle")
            return

        xs = [p[0] for flat, _v in shapes for p in flat]
        ys = [p[1] for flat, _v in shapes for p in flat]
        extent_x = (max(xs) - min(xs)) or 1e-9
        extent_y = (max(ys) - min(ys)) or 1e-9
        scale = min((right - left) / extent_x, (bottom - top) / extent_y) * 0.94
        origin_x = (left + right) / 2 - scale * (min(xs) + extent_x / 2)
        origin_y = (top + bottom) / 2 - scale * (min(ys) + extent_y / 2)

        for flat, value in shapes:
            points = []
            for px, py in flat:
                points += [origin_x + scale * px, origin_y + scale * py]
            colour = g4viz.sample(g4viz.SEQUENTIAL, (value - low) / span)
            self.create_polygon(*points, fill=colour, outline=colour,
                                width=1)

        self.create_text(12, 14, anchor="nw", text=note,
                         fill=theme.TEXT_MUTED, font=self.fonts.data_sm)
        self.colour_bar(width - bar + 26, top, 12, bottom - top, low, high,
                        f"{self.quantity}"
                        f"{f' ({self.unit})' if self.unit else ''}")


class QualityView(_Plot):
    """What the run did and what it left open, at a glance.

    The counters across the top, then every conservation residual against the
    band a residual ought to sit in. A coupled answer without its residual is
    an assertion, and this is where the app stops making one.
    """

    def __init__(self, parent, fonts, **kw):
        super().__init__(parent, fonts, **kw)
        self.result = None

    def show(self, result):
        self.result = result
        self.redraw()

    def redraw(self):
        self.delete("all")
        result = self.result
        width = self.winfo_width()
        if width < 200:
            return
        if result is None:
            self.nothing("no run yet")
            return

        accepted = max(result.steps - result.rejected, 0)
        jac = result.jacobian or {}
        cells = [("steps accepted", f"{accepted:,}", theme.TEXT),
                 ("steps rejected", f"{result.rejected:,}",
                  theme.DANGER if result.rejected > accepted * 0.1
                  else theme.TEXT),
                 ("wall clock", f"{result.wall_time:.2f} s", theme.TEXT),
                 ("samples", f"{len(result.t):,}", theme.TEXT),
                 ("jacobian", str(jac.get("structure", "-")), theme.TEXT)]
        column = (width - 24) / len(cells)
        for index, (label, value, colour) in enumerate(cells):
            x = 14 + index * column
            self.create_text(x, 16, anchor="w", text=label.upper(),
                             fill=theme.TEXT_FAINT, font=self.fonts.small)
            self.create_text(x, 36, anchor="w", text=value, fill=colour,
                             font=(self.fonts.mono, 14, "bold"))

        row = 66
        self.create_text(14, row, anchor="w", text="CONSERVATION RESIDUALS",
                         fill=theme.TEXT_FAINT, font=self.fonts.small)
        row += 16
        if not result.balances:
            self.create_text(14, row + 6, anchor="w",
                             text="none reported - nothing here checked that "
                                  "what went in came out",
                             fill=theme.TEXT_MUTED, font=self.fonts.data_sm)
            row += 26
        else:
            items = sorted(result.balances.items(), key=lambda kv: -abs(kv[1]))
            left = min(260, width * 0.45)
            scale = g4viz.Scale(1e-16, max(max(abs(v) for _n, v in items) * 4,
                                           1e-6), left, width - 60, log=True)
            band = scale(1e-10)
            self.create_rectangle(scale(1e-16), row - 2, band, row + 20 * len(items),
                                  fill=theme.ACCENT_SOFT, outline="")
            self.create_text(band + 4, row - 6, anchor="w", text="at rounding",
                             fill=theme.NEUTRAL, font=self.fonts.small)
            for name, value in items:
                size = abs(value)
                px = scale(max(size, 1e-16)) or left
                colour = (theme.NEUTRAL if size <= 1e-10 else
                          theme.POSITIVE if size <= 1e-6 else theme.DANGER)
                self.create_rectangle(left, row + 3, max(px, left + 2), row + 13,
                                      fill=colour, outline="")
                self.create_text(left - 8, row + 8, anchor="e",
                                 text=_short(name, 34), fill=theme.TEXT_MUTED,
                                 font=self.fonts.data_sm)
                self.create_text(min(px + 6, width - 56), row + 8, anchor="w",
                                 text=g4viz.fmt(value), fill=colour,
                                 font=self.fonts.data_sm)
                row += 20
            row += 10

        if result.coupling:
            sweeps, residual = result.coupling_effort()
            self.create_text(14, row, anchor="w", text="COUPLING",
                             fill=theme.TEXT_FAINT, font=self.fonts.small)
            self.create_text(14, row + 18, anchor="w",
                             text=f"{len(result.coupling):,} exchanges, worst "
                                  f"{sweeps} sweeps, worst residual left "
                                  f"{g4viz.fmt(residual)}",
                             fill=theme.TEXT, font=self.fonts.data_sm)
            row += 40

        if result.provenance:
            self.create_text(14, row, anchor="w", text="WHAT ANSWERED",
                             fill=theme.TEXT_FAINT, font=self.fonts.small)
            row += 16
            for block, facts in sorted(result.provenance.items()):
                said = ", ".join(f"{k} {v}" for k, v in sorted(facts.items()))
                self.create_text(14, row + 6, anchor="w",
                                 text=_short(f"{block}: {said}", 96),
                                 fill=theme.TEXT_MUTED, font=self.fonts.data_sm)
                row += 18

        self.configure(scrollregion=(0, 0, width, row + 10))


def _short(text, limit):
    text = str(text)
    return text if len(text) <= limit else text[:max(1, limit - 1)] + "…"
