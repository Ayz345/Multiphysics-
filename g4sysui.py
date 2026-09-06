"""
g4sysui.py - the time-series plot the system workspace draws its results with.

A plain tk.Canvas subclass that owns no application state, following the same
drawing convention as the geometry preview: dark instrument background, hairline
separators, monospace for anything numeric.
"""

import math
import tkinter as tk

import theme

MODULE_VERSION = 3


def _ellipsis(text, limit):
    return text if len(text) <= limit else text[:max(1, limit - 1)] + "…"


def _time_text(seconds):
    """A duration in whatever unit makes it readable."""
    if seconds >= 86400:
        return f"{seconds / 86400:.3g} d"
    if seconds >= 3600:
        return f"{seconds / 3600:.3g} h"
    if seconds >= 120:
        return f"{seconds / 60:.3g} min"
    return f"{seconds:.4g} s"


# Blue through red, for tinting bodies by a value. Kept here with the rest of
# the results drawing, since a colour ramp is a reading aid rather than physics.
HEAT_RAMP = ["#2B5C86", "#3E90A8", "#5CA898", "#96B657", "#D2A128",
             "#CE7526", "#B33A2C"]


def ramp_colour(fraction):
    """A colour from the ramp, as the 'r g b a' string the preview wants."""
    if fraction != fraction:                       # NaN
        return "0.4 0.4 0.4 0.35"
    fraction = min(max(fraction, 0.0), 1.0)
    position = fraction * (len(HEAT_RAMP) - 1)
    low = int(position)
    high = min(low + 1, len(HEAT_RAMP) - 1)
    blend = position - low
    a = HEAT_RAMP[low].lstrip("#")
    b = HEAT_RAMP[high].lstrip("#")
    parts = []
    for i in (0, 2, 4):
        channel = (int(a[i:i + 2], 16) * (1 - blend)
                   + int(b[i:i + 2], 16) * blend) / 255.0
        parts.append(f"{channel:.3f}")
    return " ".join(parts) + " 0.62"


# ---------------------------------------------------------------------------
# Time series
# ---------------------------------------------------------------------------

# Inks rather than signals: eight hues that stay distinguishable on paper
# and keep enough contrast to read as thin lines.
SERIES_COLORS = ["#0B6B74", "#B4671A", "#3F7A3A", "#65479B", "#B23A32",
                 "#1F6091", "#9C3A72", "#6E6A18"]


class TimeSeriesPlot(tk.Canvas):
    """
    Several signals against time, with a shared x axis.

    Signals in one system routinely differ by ten orders of magnitude - a
    concentration of 1e-9 mol/L beside a temperature of 600 K - so each series
    can be normalised to its own range instead of being flattened against the
    largest. Log y is offered for the usual reason: kinetics.

    Drag a box to zoom, right-drag to pan, wheel to zoom about the cursor,
    double-click to reset.
    """

    PAD_L = 62
    PAD_R = 14
    PAD_T = 14
    PAD_B = 34

    def __init__(self, parent, fonts, **kw):
        super().__init__(parent, bg=theme.CANVAS, highlightthickness=1,
                         highlightbackground=theme.HAIRLINE, **kw)
        self.fonts = fonts
        self.result = None
        self.names = []
        self.marker = None
        self.log_y = False
        self.normalise = False
        self.view = None                # (t_lo, t_hi) or None for everything
        self._sel = None
        self._pan = None

        self.bind("<Configure>", lambda e: self._redraw())
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_select)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<Double-Button-1>", lambda e: self.reset_view())
        self.bind("<ButtonPress-3>", self._on_pan_start)
        self.bind("<B3-Motion>", self._on_pan)
        self.bind("<ButtonRelease-3>", lambda e: setattr(self, "_pan", None))
        self.bind("<MouseWheel>", self._on_wheel)
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", lambda e: self.delete("cursor"))

    # -- public --
    def show(self, result, names, log_y=None, normalise=None):
        self.result = result
        self.names = [n for n in names if result and n in result.data]
        if log_y is not None:
            self.log_y = log_y
        if normalise is not None:
            self.normalise = normalise
        self._redraw()

    def set_marker(self, t):
        """Put the time cursor somewhere, or nowhere with None."""
        self.marker = t
        self._redraw()

    def clear(self):
        self.result = None
        self.names = []
        self.delete("all")

    def reset_view(self):
        self.view = None
        self._redraw()

    # -- interaction --
    def _box(self):
        w, h = self.winfo_width(), self.winfo_height()
        return w, h, w - self.PAD_L - self.PAD_R, h - self.PAD_T - self.PAD_B

    def _range(self):
        if not self.result or not self.result.t:
            return 0.0, 1.0
        if self.view:
            return self.view
        return self.result.t[0], self.result.t[-1]

    def _time_at(self, x):
        _, _, pw, _ = self._box()
        lo, hi = self._range()
        if pw <= 0:
            return lo
        return lo + (x - self.PAD_L) / pw * (hi - lo)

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
        if abs(x1 - x0) < 6:
            self._redraw()
            return
        lo, hi = self._time_at(min(x0, x1)), self._time_at(max(x0, x1))
        if hi > lo:
            self.view = (lo, hi)
        self._redraw()

    def _on_pan_start(self, event):
        self._pan = (event.x, self._range())

    def _on_pan(self, event):
        if not self._pan or not self.result or not self.result.t:
            return
        x0, (lo0, hi0) = self._pan
        _, _, pw, _ = self._box()
        if pw <= 0:
            return
        shift = -(event.x - x0) / pw * (hi0 - lo0)
        self.view = (lo0 + shift, hi0 + shift)
        self._redraw()

    def _on_wheel(self, event):
        if not self.result or not self.result.t:
            return
        factor = 1 / 1.25 if event.delta > 0 else 1.25
        pivot = self._time_at(event.x)
        lo, hi = self._range()
        span = (hi - lo) * factor
        frac = (pivot - lo) / (hi - lo) if hi > lo else 0.5
        self.view = (pivot - frac * span, pivot + (1 - frac) * span)
        self._redraw()

    def _on_motion(self, event):
        self.delete("cursor")
        if not self.result or not self.names:
            return
        w, h, pw, ph = self._box()
        if not (self.PAD_L <= event.x <= self.PAD_L + pw):
            return
        t = self._time_at(event.x)
        self.create_line(event.x, self.PAD_T, event.x, self.PAD_T + ph,
                         fill=theme.CANVAS_EDGE, dash=(2, 3), tags="cursor")
        lines = [f"t = {_fmt(t)} s"]
        for i, name in enumerate(self.names[:8]):
            lines.append(f"{name} = {_fmt(self.result.at(name, t))}")
        text = "\n".join(lines)
        anchor_x = event.x + 10 if event.x < w * 0.6 else event.x - 10
        self.create_text(anchor_x, self.PAD_T + 4,
                         anchor="nw" if event.x < w * 0.6 else "ne",
                         text=text, fill=theme.TEXT, font=self.fonts.data_sm,
                         tags="cursor")

    # -- drawing --
    def _series_range(self, name):
        lo, hi = self._range()
        values = [v for t, v in zip(self.result.t, self.result.data[name])
                  if lo <= t <= hi and not math.isnan(v) and not math.isinf(v)]
        if not values:
            return 0.0, 1.0
        vmin, vmax = min(values), max(values)
        if self.log_y:
            positive = [v for v in values if v > 0]
            if not positive:
                return 1e-12, 1.0
            return min(positive), max(positive)
        if vmin == vmax:
            pad = abs(vmin) * 0.1 or 1.0
            return vmin - pad, vmax + pad
        pad = (vmax - vmin) * 0.06
        return vmin - pad, vmax + pad

    def _redraw(self):
        self.delete("all")
        w, h, pw, ph = self._box()
        if pw < 50 or ph < 40:
            return
        if not self.result or not self.result.t or not self.names:
            self.create_text(w / 2, h / 2, text="No results yet",
                             fill=theme.TEXT_MUTED, font=(self.fonts.ui, 11))
            return

        t_lo, t_hi = self._range()
        if t_hi <= t_lo:
            t_hi = t_lo + 1.0

        # One shared vertical range unless the series are normalised, in which
        # case each is mapped onto 0..1 and the axis shows fractions.
        if self.normalise or len(self.names) == 1:
            ranges = {n: self._series_range(n) for n in self.names}
        else:
            merged = [self._series_range(n) for n in self.names]
            lo = min(r[0] for r in merged)
            hi = max(r[1] for r in merged)
            ranges = {n: (lo, hi) for n in self.names}

        self.create_rectangle(self.PAD_L, self.PAD_T, self.PAD_L + pw,
                              self.PAD_T + ph, outline=theme.HAIRLINE)

        def sx(t):
            return self.PAD_L + (t - t_lo) / (t_hi - t_lo) * pw

        def sy(value, name):
            lo, hi = ranges[name]
            if self.log_y:
                if value <= 0:
                    return None
                lo = max(lo, 1e-300)
                span = math.log10(hi) - math.log10(lo)
                if span <= 0:
                    return self.PAD_T + ph / 2
                frac = (math.log10(value) - math.log10(lo)) / span
            else:
                if hi <= lo:
                    return self.PAD_T + ph / 2
                frac = (value - lo) / (hi - lo)
            return self.PAD_T + ph - frac * ph

        # x axis
        for i in range(6):
            t = t_lo + (t_hi - t_lo) * i / 5
            x = sx(t)
            self.create_line(x, self.PAD_T + ph, x, self.PAD_T + ph + 4,
                             fill=theme.HAIRLINE)
            self.create_text(x, self.PAD_T + ph + 8, anchor="n", text=_fmt(t),
                             fill=theme.TEXT_MUTED, font=self.fonts.data_sm)
        self.create_text(self.PAD_L + pw / 2, h - 4, anchor="s", text="time (s)",
                         fill=theme.TEXT_FAINT, font=self.fonts.small)

        # y axis, labelled from the first series when they share a scale
        axis_name = self.names[0]
        lo, hi = ranges[axis_name]
        for i in range(6):
            frac = i / 5
            y = self.PAD_T + ph - frac * ph
            if self.normalise and len(self.names) > 1:
                label = f"{frac:.1f}"
            elif self.log_y:
                lo_safe = max(lo, 1e-300)
                value = lo_safe * (hi / lo_safe) ** frac if hi > lo_safe else lo_safe
                label = _fmt(value)
            else:
                label = _fmt(lo + (hi - lo) * frac)
            self.create_line(self.PAD_L - 4, y, self.PAD_L, y, fill=theme.HAIRLINE)
            self.create_line(self.PAD_L, y, self.PAD_L + pw, y, fill=theme.CANVAS_GRID)
            self.create_text(self.PAD_L - 7, y, anchor="e", text=label,
                             fill=theme.TEXT_MUTED, font=self.fonts.data_sm)

        for index, name in enumerate(self.names):
            color = SERIES_COLORS[index % len(SERIES_COLORS)]
            points = []
            runs = []
            for t, value in zip(self.result.t, self.result.data[name]):
                if t < t_lo - 1e-12 or t > t_hi + 1e-12:
                    continue
                if math.isnan(value) or math.isinf(value):
                    if len(points) > 1:
                        runs.append(points)
                    points = []
                    continue
                y = sy(value, name)
                if y is None:            # non-positive on a log axis
                    if len(points) > 1:
                        runs.append(points)
                    points = []
                    continue
                points += [sx(t), y]
            if len(points) > 1:
                runs.append(points)
            for run in runs:
                self.create_line(*run, fill=color, width=1.7, smooth=False)

        # Where the 3D view is standing, so the two read as one instrument
        # rather than two pictures of the same run.
        if self.marker is not None and t_lo <= self.marker <= t_hi:
            x = sx(self.marker)
            self.create_line(x, self.PAD_T, x, self.PAD_T + ph,
                             fill=theme.TEXT, width=1, dash=(2, 3))
            self.create_text(x + 4, self.PAD_T + 4, anchor="nw",
                             text=_time_text(self.marker), fill=theme.TEXT,
                             font=self.fonts.data_sm)

        self._draw_legend(w, ranges)

        if self._sel:
            x0, x1 = self._sel
            self.create_rectangle(min(x0, x1), self.PAD_T, max(x0, x1),
                                  self.PAD_T + ph, outline=theme.BEAM,
                                  dash=(3, 2))

    def _draw_legend(self, w, ranges):
        y = self.PAD_T + 6
        for index, name in enumerate(self.names[:10]):
            color = SERIES_COLORS[index % len(SERIES_COLORS)]
            x = w - self.PAD_R - 8
            self.create_text(x, y, anchor="ne", text=_ellipsis(name, 30),
                             fill=color, font=self.fonts.data_sm)
            y += 13
        if self.normalise and len(self.names) > 1:
            self.create_text(w - self.PAD_R - 8, y + 2, anchor="ne",
                             text="each scaled to its own range",
                             fill=theme.TEXT_FAINT, font=self.fonts.small)


def _fmt(value):
    """Compact number formatting for axes and readouts."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "-"
    a = abs(value)
    if a == 0:
        return "0"
    if a >= 1e5 or a < 1e-3:
        return f"{value:.3g}"
    if a >= 100:
        return f"{value:.1f}"
    if a >= 1:
        return f"{value:.3g}"
    return f"{value:.4g}"
