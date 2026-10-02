"""
g4report.py - a run, in one file you can send somebody.

The app can show a run to the person sitting in front of it. This writes the
same run down: one HTML file with every figure in it, the numbers the study
asked for, what the solver was, what the books balanced to, and what the run
warned about. No stylesheet to lose, no image directory to forget, no network
request - the figures are SVG written straight into the page, so the file is
the report and copying it copies everything.

Why a file at all, when the app has a window
--------------------------------------------
Three jobs the window cannot do. A run made on the machine with the solvers
installed has to be readable on the machine without them. A result kept for
six months has to still be readable when the app has moved on four versions.
And a number quoted in a meeting has to be traceable back to the code that
produced it, which is why the provenance block is not optional and sits near
the top rather than in an appendix nobody opens.

What it is not is a validation report. It says what this run did; it does not
say whether that is right. Stage 9 of the roadmap is where a result gets
measured against an experiment, and the language for that - ASME V&V 20, the
four error sources kept apart - belongs to `g4qualify`, not here.

Light only, on purpose: it is the paper notebook the rest of the app is, and
a figure whose colours are baked into its SVG cannot follow a reader's theme
without being drawn twice. The surface colour is a parameter, so a second
theme is an argument rather than a rewrite.
"""

import datetime
import html
import math
import os

import g4viz

MODULE_VERSION = 1

# How many signals go in the overview plot before it stops being readable.
# Past this the legend is taller than the frame and every line is a hairline
# in a thicket; the rest are still in the table and in the CSV.
OVERVIEW_LIMIT = 6

STYLE = """
:root {
  --bg: #EDEAE3; --panel: #FBFAF7; --rail: #E0DBCF; --hairline: #CFCABE;
  --ink: #23262A; --muted: #61656C; --faint: #8B8F96;
  --teal: #0B6B74; --moss: #37702F; --ochre: #96590F; --brick: #B23A32;
  --ui: ui-sans-serif, "Segoe UI", Inter, "Helvetica Neue", system-ui, sans-serif;
  --mono: ui-monospace, "Cascadia Mono", Consolas, "SF Mono", "DejaVu Sans Mono", monospace;
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--ink);
       font-family: var(--ui); font-size: 15px; line-height: 1.55; }
.page { max-width: 1040px; margin: 0 auto; padding: 32px 20px 96px; }
header { border-bottom: 2px solid var(--ink); padding-bottom: 14px;
         margin-bottom: 8px; }
h1 { font-size: 26px; margin: 0 0 4px; letter-spacing: -0.01em; }
.sub { color: var(--muted); font-size: 13px; }
h2 { font-size: 17px; margin: 34px 0 4px; padding-bottom: 6px;
     border-bottom: 1px solid var(--hairline); }
h3 { font-size: 14px; margin: 22px 0 6px; color: var(--muted);
     font-weight: 600; }
p { margin: 8px 0; max-width: 72ch; }
.note { color: var(--muted); font-size: 13px; max-width: 74ch; }
.card { background: var(--panel); border: 1px solid var(--hairline);
        border-radius: 6px; padding: 14px 16px; margin: 12px 0; }
.figure { background: var(--panel); border: 1px solid var(--hairline);
          border-radius: 6px; padding: 10px; margin: 12px 0;
          overflow-x: auto; }
.figure svg { display: block; max-width: 100%; height: auto; }
.row { display: flex; flex-wrap: wrap; gap: 12px; }
.row > .figure { flex: 1 1 380px; margin: 0; }
table { border-collapse: collapse; width: 100%; font-size: 13px;
        margin: 10px 0; }
th, td { text-align: left; padding: 6px 10px;
         border-bottom: 1px solid var(--hairline); }
th { font-size: 11px; letter-spacing: 0.04em; text-transform: uppercase;
     color: var(--faint); font-weight: 600; }
td.n, th.n { text-align: right; font-family: var(--mono); }
code, .mono { font-family: var(--mono); font-size: 12.5px; }
.tag { display: inline-block; font-size: 11px; padding: 1px 7px;
       border-radius: 10px; border: 1px solid currentColor; }
.ok { color: var(--moss); } .warn { color: var(--ochre); }
.bad { color: var(--brick); }
.kv { display: grid; grid-template-columns: max-content 1fr; gap: 2px 18px;
      font-size: 13px; }
.kv dt { color: var(--faint); }
.kv dd { margin: 0; font-family: var(--mono); }
ul.messages { padding-left: 18px; }
ul.messages li { margin: 6px 0; color: var(--muted); font-size: 13px;
                 max-width: 78ch; }
footer { margin-top: 48px; padding-top: 12px; border-top: 1px solid var(--hairline);
         color: var(--faint); font-size: 12px; }
@media print {
  body { background: #fff; }
  .figure, .card { break-inside: avoid; }
}
"""


def _e(text):
    return html.escape(str(text), quote=False)


class Report:
    """The page being built. Sections are appended in the order they read."""

    def __init__(self, title, subtitle=""):
        self.title = title
        self.subtitle = subtitle
        self.parts = []

    def heading(self, text, level=2):
        self.parts.append(f"<h{level}>{_e(text)}</h{level}>")
        return self

    def note(self, text):
        self.parts.append(f'<p class="note">{_e(text)}</p>')
        return self

    def figure(self, canvas, caption=None):
        block = f'<div class="figure">{canvas.to_svg()}'
        if caption:
            block += f'<p class="note" style="margin:6px 2px 0">{_e(caption)}</p>'
        self.parts.append(block + "</div>")
        return self

    def row(self, canvases):
        """Figures side by side, wrapping on a narrow screen."""
        inner = "".join(f'<div class="figure">{c.to_svg()}</div>'
                        for c in canvases if c is not None)
        self.parts.append(f'<div class="row">{inner}</div>')
        return self

    def table(self, columns, rows, numeric=()):
        head = "".join(
            f'<th class="n">{_e(c)}</th>' if i in numeric else f"<th>{_e(c)}</th>"
            for i, c in enumerate(columns))
        body = []
        for row in rows:
            cells = "".join(
                f'<td class="n">{cell}</td>' if i in numeric else f"<td>{cell}</td>"
                for i, cell in enumerate(row))
            body.append(f"<tr>{cells}</tr>")
        self.parts.append(f"<table><thead><tr>{head}</tr></thead>"
                          f"<tbody>{''.join(body)}</tbody></table>")
        return self

    def definitions(self, pairs):
        items = "".join(f"<dt>{_e(k)}</dt><dd>{_e(v)}</dd>" for k, v in pairs)
        self.parts.append(f'<dl class="kv">{items}</dl>')
        return self

    def card(self, inner_html):
        self.parts.append(f'<div class="card">{inner_html}</div>')
        return self

    def messages(self, lines):
        if not lines:
            return self
        items = "".join(f"<li>{_e(line)}</li>" for line in lines)
        self.parts.append(f'<ul class="messages">{items}</ul>')
        return self

    def to_html(self):
        when = datetime.datetime.now().strftime("%d %B %Y, %H:%M")
        return (
            "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width,"
            "initial-scale=1\">"
            f"<title>{_e(self.title)}</title><style>{STYLE}</style></head>"
            f'<body><div class="page"><header><h1>{_e(self.title)}</h1>'
            f'<div class="sub">{_e(self.subtitle)}</div></header>'
            + "".join(self.parts)
            + f'<footer>Written by g4report {MODULE_VERSION} on {_e(when)}. '
              f'The figures are SVG inside this file; there is nothing else to '
              f'keep with it.</footer></div></body></html>')

    def write(self, path):
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(self.to_html())
        return path


# ---------------------------------------------------------------------------
# Building one from a run
# ---------------------------------------------------------------------------

def _quantity_unit(quantity):
    """The unit the catalogue gives a quantity, without depending on it."""
    try:
        import g4catalog
        spec = g4catalog.quantity(quantity)
        return spec.unit if spec else ""
    except Exception:
        return ""


def _goal_rows(result, study):
    """What the study asked, and the number this run answers with."""
    if study is None or not getattr(study, "goals", None):
        return []
    try:
        import g4studytypes
    except Exception:
        return []
    rows = []
    for goal in study.goals:
        try:
            value = g4studytypes.goal_value(result, goal)
        except Exception:
            value = None
        try:
            unit = g4studytypes.goal_unit(goal)
        except Exception:
            unit = _quantity_unit(goal.quantity)
        asked = goal.ask or goal.describe()
        rows.append((_e(asked),
                     f'<span class="mono">{g4viz.fmt(value)}</span>',
                     _e(unit or "")))
        # Where its extreme was, the bracket around a share, how long it stood
        # beyond its criterion - the words the results page uses (stage 7).
        for region in (goal.where or _bodies(result, goal)):
            try:
                account = g4studytypes.goal_account(result, goal, region)
            except Exception:
                account = []
            for what, said in account:
                rows.append((_e(f"   {region}, {what}"), _e(said), ""))
    return rows


def _bodies(result, goal):
    """The bodies a goal that names none has an answer recorded for."""
    import g4studytypes
    found = []
    for name in sorted(result.data):
        if "@" in name:
            body = name.rsplit("@", 1)[1].split(".")[0]
            if body not in found and g4studytypes.goal_signal(result, goal, body):
                found.append(body)
    return found


def _pick_overview(result, study):
    """Which signals go in the first plot: the ones the study asked about.

    Falling back to whatever was recorded is how a report opens on a picture
    of a solver's internal state instead of the answer. The goals name the
    quantities and the bodies; those signals go first, and the rest only make
    up the numbers if there are not enough.
    """
    names = [n for n in sorted(result.data) if not n.startswith("_")]
    wanted = []
    for goal in (getattr(study, "goals", None) or []):
        for name in names:
            _block, quantity, rank, body = g4viz.read_signal(name)
            if rank != "scalar" or quantity != goal.quantity:
                continue
            if goal.where and body not in goal.where:
                continue
            if name not in wanted:
                wanted.append(name)
    for name in names:
        if len(wanted) >= OVERVIEW_LIMIT:
            break
        if name not in wanted:
            wanted.append(name)
    return wanted[:OVERVIEW_LIMIT]


def _provenance_rows(result):
    rows = []
    for block, facts in sorted(result.provenance.items()):
        for what, which in sorted(facts.items()):
            rows.append((_e(block), _e(what),
                         f'<span class="mono">{_e(which)}</span>'))
    return rows


def _balance_verdict(result):
    """One line on whether the books closed, and how badly if not."""
    if not result.balances:
        return "warn", ("No conservation residual was reported. Nothing here "
                        "checked that what went in came out.")
    worst_name, worst = max(result.balances.items(), key=lambda kv: abs(kv[1]))
    size = abs(worst)
    if size <= 1e-10:
        return "ok", (f"Every conservation residual sits at rounding; the "
                      f"worst is {g4viz.fmt(worst)} on {worst_name}.")
    if size <= 1e-6:
        return "warn", (f"The worst conservation residual is "
                        f"{g4viz.fmt(worst)} on {worst_name} - above rounding, "
                        f"and worth understanding before the number is quoted.")
    return "bad", (f"The worst conservation residual is {g4viz.fmt(worst)} on "
                   f"{worst_name}. A balance this open means the run converged "
                   f"onto something other than the problem posed.")


def build(result, study=None, title=None, fields=True, limits=None):
    """The whole report for one run. Returns a `Report`, unwritten.

    `limits` is {quantity: value} - a line drawn on the profiles and the
    histograms at a number that matters, and the share of the body past it.
    Nothing here invents one: a limit is a fact about the material and the
    duty, and this module does not know either.
    """
    limits = limits or {}
    title = title or getattr(study, "title", None) or "A run"
    span = f"{g4viz.time_text(result.t[-1])} simulated" if result.t else "no time"
    subtitle = (f"{span} · {len(result.data)} signals · "
                f"{len(result.fields)} fields · "
                f"{result.wall_time:.2f} s of wall clock")
    report = Report(title, subtitle)

    # -- how the run went ---------------------------------------------------
    report.heading("How the run went")
    report.figure(g4viz.run_quality(result, width=980))

    state, verdict = _balance_verdict(result)
    report.card(f'<span class="tag {state}">'
                f'{"balanced" if state == "ok" else "check this"}</span> '
                f'<span style="margin-left:8px">{_e(verdict)}</span>')

    if result.cancelled:
        report.card('<span class="tag bad">cancelled</span>'
                    '<span style="margin-left:8px">This run was stopped '
                    'before it finished. Everything below is what it had '
                    'reached, not an answer.</span>')

    provenance = _provenance_rows(result)
    if provenance:
        report.heading("What produced these numbers", 3)
        report.note("A number without the version of the code that made it is "
                    "not a reproducible result.")
        report.table(["block", "what", "which"], provenance)

    # -- the answer ---------------------------------------------------------
    goals = _goal_rows(result, study)
    if goals:
        report.heading("What was asked, and the answer")
        report.table(["the question", "this run", "unit"], goals, numeric=(1,))

    # -- the signals --------------------------------------------------------
    chosen = _pick_overview(result, study)
    if chosen:
        report.heading("Signals")
        report.figure(
            g4viz.series(result, chosen, width=980, height=340,
                         normalise=len(chosen) > 1,
                         title="the signals this study asked about"),
            caption=("Each signal is scaled to its own range: a system's "
                     "signals differ by orders of magnitude and a shared axis "
                     "would flatten all but the largest."
                     if len(chosen) > 1 else None))
        report.table(
            ["signal", "first", "last", "least", "most"],
            [(_e(g4viz.label_of(n)),
              f'<span class="mono">{g4viz.fmt(result.data[n][0])}</span>',
              f'<span class="mono">{g4viz.fmt(result.final(n))}</span>',
              f'<span class="mono">{g4viz.fmt(result.minimum(n))}</span>',
              f'<span class="mono">{g4viz.fmt(result.maximum(n))}</span>')
             for n in chosen],
            numeric=(1, 2, 3, 4))

    # -- the fields ---------------------------------------------------------
    if fields and result.fields:
        report.heading("Fields")
        report.note("A field is the part of the answer a single number cannot "
                    "carry: where it happened, how much of the body it "
                    "reached, and how long it stayed.")
        for name, aliases in _one_per_field(result):
            _field_section(report, result, name, limits, aliases)

    # -- the coupling -------------------------------------------------------
    if result.coupling:
        report.heading("The coupling")
        report.figure(g4viz.coupling(result, width=980),
                      caption="Every exchange at a coupling boundary: what it "
                              "cost in sweeps, and what it left unsatisfied.")
    if result.balances:
        report.figure(g4viz.balances(result, width=980))

    # -- what it warned about ----------------------------------------------
    if result.messages:
        report.heading("What the run reported")
        report.messages(result.messages)
    if result.invalid_signals:
        report.card(
            f'<span class="tag bad">not finite</span>'
            f'<span style="margin-left:8px">'
            f'{len(result.invalid_signals)} signals went to NaN or infinity at '
            f'some point: '
            f'{_e(", ".join(sorted(result.invalid_signals)[:8]))}'
            f'{"…" if len(result.invalid_signals) > 8 else ""}</span>')
    return report


def _one_per_field(result):
    """The recorded fields, with names that carry the same field folded together.

    A quantity published at two ranks appears under two signal names holding
    one object - `temperature@Fuel` and `temperature.profile@Fuel` are the
    same cells with the same numbers. Drawing both puts the same picture on
    the page twice and invites the reader to look for a difference that is not
    there. Returns [(the name to use, the other names it went by)].
    """
    groups = {}
    order = []
    for name in result.field_names():
        series = result.field_series(name)
        if not series:
            continue
        key = g4viz.identity(series[-1][1])
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(name)
    folded = []
    for key in order:
        names = groups[key]
        # The explicitly ranked name is the informative one: `.mesh` and
        # `.profile` say what the value's shape is, where the bare name is
        # only distinguishable from the scalar port by what it turned out to
        # hold.
        best = min(names, key=lambda n: (
            0 if g4viz.read_signal(n)[2] in ("mesh_field", "profile") else 1,
            len(n)))
        folded.append((best, [n for n in names if n != best]))
    return folded


def _field_section(report, result, name, limits, aliases=()):
    """One field: whichever pictures its rank can actually support."""
    series = result.field_series(name)
    if not series:
        return
    _block, quantity, rank, body = g4viz.read_signal(name)
    unit = _quantity_unit(quantity)
    limit = limits.get(quantity)
    components = getattr(series[-1][1], "components", 1)
    read_as = ""
    if components != 1:
        # A tensor or a vector is drawn as one named number per place - von
        # Mises for stress, length for a vector - and the name goes in the
        # heading. Drawn raw it would put six numbers' worth of values at one
        # node's worth of places, and look just as convincing.
        converted = [(t, g4viz.as_scalar(f, quantity=quantity))
                     for t, f in series]
        read_as = converted[-1][1][1]
        series = [(t, pair[0]) for t, pair in converted]
    last = series[-1][1]
    low, high = g4viz.value_span(series)

    where = f" in {body}" if body else ""
    report.heading(f"{quantity}{where}"
                   + (f", read as its {read_as}" if read_as else ""), 3)
    if read_as:
        whole = result.field_series(name)[-1][1]
        others = [v for v in g4viz.scalar_views(whole, quantity)
                  if v != read_as]
        report.note(f"A {components}-component value at every place. It is "
                    f"drawn as its {read_as}; the other readings - "
                    f"{', '.join(others)} - are all in the ParaView export, "
                    f"which carries the whole value.")
    if aliases:
        report.note(f"Published as {name}, and on "
                    f"{'; '.join(aliases)} - the same field, carried at more "
                    f"than one rank, so it is drawn once.")

    if hasattr(last, "mesh"):
        mesh = last.mesh
        report.note(
            f"On {len(mesh.cells):,} {mesh.cell_type} cells over "
            f"{len(mesh.points):,} points, in the {mesh.frame} frame"
            f"{', faces ' + ', '.join(sorted(mesh.faces)) if mesh.faces else ''}."
            f" Scaled across the whole run, {g4viz.fmt(low)} to "
            f"{g4viz.fmt(high)} {unit}.")
        report.row([
            g4viz.mesh_surface(last, quantity=quantity, unit=unit,
                               low=low, high=high, width=460, height=420,
                               title="the outside"),
            g4viz.mesh_slice(last, axis=1, quantity=quantity, unit=unit,
                             low=low, high=high, width=460, height=420,
                             title="cut down the middle"),
        ])
        report.row([
            g4viz.mesh_slice(last, axis=2, quantity=quantity, unit=unit,
                             low=low, high=high, width=460, height=420,
                             title="cut across"),
            g4viz.histogram(last, quantity=quantity, unit=unit, limit=limit,
                            width=460, height=420,
                            title="how much is at each value"),
        ])
    else:
        report.note(
            f"{len(last.values)} cells along "
            f"{last.axis or 'one direction'} of the body, as a "
            f"{'total in each cell' if last.kind == 'total' else 'value there'}."
            f" Scaled across the whole run, {g4viz.fmt(low)} to "
            f"{g4viz.fmt(high)} {unit}.")
        report.row([
            g4viz.profile(last, quantity=quantity, unit=unit, low=low,
                          high=high, limit=limit, width=470, height=320,
                          title="at the end of the run"),
            g4viz.carpet(series, quantity=quantity, unit=unit, low=low,
                         high=high, width=470, height=320,
                         title="through the whole run"),
        ])
        _profile_facts(report, result, name, last, unit, limit)


def _profile_facts(report, result, name, field, unit, limit):
    """The questions a profile exists to answer, answered."""
    facts = []
    try:
        moment, place, value = result.hottest(name)
        facts.append(("highest anywhere",
                      f"{g4viz.fmt(value)} {unit} at {place:.3f} across the "
                      f"body, {g4viz.time_text(moment)} in"))
    except Exception:
        pass
    facts.append(("its one number",
                  f"{g4viz.fmt(field.reduce())} {unit} "
                  f"({'sum over the cells' if field.kind == 'total' else 'mean by measure'})"))
    if limit is not None:
        try:
            share = result.fraction_above(name, limit)
            held = result.time_above(name, limit)
            facts.append((f"over {g4viz.fmt(limit)} {unit}",
                          f"{share * 100:.1f}% of the body at the end, and "
                          f"some part of it for {g4viz.time_text(held)}"))
        except Exception:
            pass
    if facts:
        report.definitions(facts)


def write(path, result, study=None, title=None, limits=None, fields=True):
    """Build the report and write it. Returns the path."""
    report = build(result, study=study, title=title, fields=fields,
                   limits=limits)
    directory = os.path.dirname(os.path.abspath(path))
    if directory:
        os.makedirs(directory, exist_ok=True)
    return report.write(path)
