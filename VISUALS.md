# Visual output

Stage numbers on this page are those of [Process and results](docs/PROCESS_AND_RESULTS.md).

What a run can be looked at, and what it can be written out as.

This covers four modules added together:

| | |
|---|---|
| `g4viz.py` | the figures, and the colour and mesh arithmetic under them. No dependencies, no tkinter, runs headless |
| `g4viewui.py` | the same figures on a `tk.Canvas`, live in the window |
| `g4vtk.py` | `.vtu` / `.pvd` / `.csv` for ParaView, VisIt and spreadsheets |
| `g4report.py` | one self-contained HTML file per run |

---

## The problem this solves

A run records far more than it used to show. `Result` carries scalar
histories, `g4engine.Field` profiles, `g4meshfield.MeshField` values on real
meshes, the conservation residuals, the coupling residual at every boundary,
the Monte Carlo noise and the provenance of the code that produced all of it.

Before this, two of those were visible: a time-series plot, and bodies tinted
by one number each. So the pellet in `examples/engines/meshfem_fem_study.json`
— solved on 4,665 tetrahedra, 1,116 nodal temperatures, faces named, energy
balance closed to 1.1e-16 — arrived on screen as two digits.

The work spent stages 2 to 5 stopping the app from throwing a dimension
away at each handoff on the way *in*. This is the same argument at the other
end of the pipe.

---

## What you can look at now

### In the app

The results step is three pages under one clock. Dragging the time bar moves
all three together.

- **Playback** — the bodies in 3-D and the traces, as before.
- **Fields** — whatever the run recorded that a single number cannot hold. A
  mesh field gets a surface view and a cut, with drag-to-turn and a plane you
  can slide along any axis. A profile gets its steps at their real widths, and
  a carpet plot of its whole history: time across, position up, value in
  colour.
- **How it went** — steps accepted against steps thrown away, how the Jacobian
  was built, every conservation residual against the band one ought to sit in,
  the coupling effort, and what answered.

### As files

Two buttons on the results bar:

- **Report…** writes one HTML file with every figure inside it as SVG. No
  stylesheet, no image folder, no network request — copying the file copies
  the report. It opens on a machine that has never had this app installed.
- **For ParaView…** writes every mesh field as `.vtu` per instant plus the
  `.pvd` collection that gives ParaView a working play button. Profiles go out
  as CSV instead, because a profile is cells along one direction of a body in
  its own 0-to-1 coordinate and has no place in space — inventing one would be
  exactly the reduction the port work removed.

### Headless

Nothing in `g4viz`, `g4vtk` or `g4report` imports tkinter or touches
application state, so a scenario script or a check in `tests/` can write the
same pictures on a machine with no display:

```python
import g4report, g4viz, g4vtk

g4report.write("run.html", result, study=opened, limits={"temperature": 1200.0})
g4vtk.write_result("paraview/", result)
g4viz.mesh_slice(field, axis=1, quantity="temperature", unit="K").write("cut.svg")
```

---

## Where the line is drawn

`g4viz` draws a slice and a surface so that *where is it hottest* is
answerable without leaving the app. It does not own a 3-D viewer, and it
should not grow into one.

ParaView and VisIt exist, they are thirty years better at this than anything
written here would be, and the project's rule about not rebuilding adopted
software applies to viewers exactly as it does to solvers. `g4vtk` writes the
file they open, and stops. **The moment anyone finds themselves writing a
camera controller, a transfer-function editor or a streamline integrator, this
is the paragraph to reread.**

---

## Colour

Four jobs, kept apart, because mixing them is how a chart lies.

| Job | What it encodes | What it is here |
|---|---|---|
| identity | which signal a line is | `SERIES`, 8 inks, fixed order, never cycled |
| magnitude | how much | `SEQUENTIAL`, one hue, light to dark |
| polarity | which side of zero | `DIVERGING`, two hues about a neutral grey |
| state | converged, open, refused | the theme's own accents |

One ramp for the whole app: `g4sysui.HEAT_RAMP` *is* `g4viz.SEQUENTIAL`, and
`g4sysui.SERIES_COLORS` *is* `g4viz.SERIES`, so a body tinted in the 3-D view
and a cell in a slice of that body are the same colour for the same number.
They were two ramps before, which meant the two views could disagree.

### What was wrong with what these replaced

**The identity palette had a pair no red-green colourblind reader could
separate.** Moss `#3F7A3A` beside ochre `#B4671A` measured ΔE 2.9 under
simulated protanopia, against a target of 8. Two of the eight also fell below
the chroma floor and read as grey.

**The magnitude ramp was a rainbow** — blue, teal, green, olive, ochre, red.
A rainbow invents boundaries where the data is smooth, cannot be ordered
without its legend, and collapses in greyscale.

### The current values

```
SERIES      #b0660c  #029897  #bb584d  #8c64b7  #4d8c3e  #347ec4  #877d00  #b35682
            ochre    teal     brick    plum     moss     blue     olive    magenta

SEQUENTIAL  #f2c7ad  #f1ab80  #e99057  #de7629  #c96100  #ae5300  #934500  #793800

DIVERGING   #0465af  #3284d0  #67a3e0  #9cc2ea  #E9E7E0  #e8ada5  #da8378  #c65a4f  #a43c33
```

The hues are the app's own five accents plus three, so the identity of the
theme is unchanged; what moved is the lightness and chroma of each step, and
the order.

### Re-deriving it rather than trusting this page

Against the plot surface `#F2F0E9`, with the `dataviz` skill's validator:

```bash
node scripts/validate_palette.js "#b0660c,#029897,#bb584d,#8c64b7,#4d8c3e,#347ec4,#877d00,#b35682" --mode light --surface "#F2F0E9"
```

At the time of writing that reports:

| Check | Result |
|---|---|
| Lightness band | all 8 inside OKLCH L 0.43–0.77 |
| Chroma floor | all 8 ≥ 0.10 |
| CVD separation | worst adjacent `#bb584d`↔`#029897` ΔE **10.6** (deutan), target 8 |
| Normal-vision floor | worst adjacent ΔE **17.3**, floor 15 |
| Contrast vs surface | all 8 ≥ 3:1 |

**The order is the colourblind-safety mechanism.** Adding a hue, reordering
the list, or letting a chart sort its series by value breaks the property the
validator measured. `series_colour(n)` assigns slot *n* and folds a ninth
signal back onto the first rather than inventing a hue nothing has checked.

`SEQUENTIAL`'s lightness is strictly monotone — `tests/test_visuals.py`
recomputes OKLCH L for every step *and* for 61 interpolated samples and fails
if the ramp brightens anywhere. Its light end is lighter than a 2:1 contrast
floor would allow for a thin mark. That is deliberate and bounded: the ramp's
only job is filling areas large enough to read, beside a colour bar that
states the numbers, and nothing thin is ever drawn in it.

---

## What the tests pin

`tests/test_visuals.py`, 67 checks, no solver needed — the meshes are built by
hand from Kuhn's six-tetrahedron decomposition of the unit cube.

The interesting ones are the geometric ones, because a viewer that draws the
wrong solid looks exactly like one that draws the right solid:

- **A plane through a known solid cuts a known area.** Cutting the unit cube
  on each axis at three depths gives 1.0 to twelve places. This is what says
  the slice is the mesh rather than an impression of it.
- **Values on a cut are interpolated to the plane**, not taken from the cell.
- **The outside of a closed mesh** is the twelve triangles belonging to one
  cell each, and every one of them lies on a face of the cube.
- **The back-face cull keeps exactly the faces turned towards the viewer** —
  six of twelve at the default angle. Without it the far cap of a short
  cylinder fought the near wall for the same depth and showed through it.
- **The body is drawn the right way up.** It was upside down once: the
  projection returned mathematical up and used it as a screen coordinate.
- **Nothing is drawn outside its figure**, except inside a declared clipping
  group. A mark past the edge is invisible until somebody crops the figure.
- **A `.vtu` reads back as the same numbers, exactly.** Values are written
  with `repr`, which is the shortest string that round-trips. Nine significant
  figures were tried first and lost five parts in a billion off a temperature
  — nothing a picture would show, and precisely the quiet loss this work
  exists to stop.
- **No label runs off the right edge.** Every text element's end is
  estimated from its length, on figures redrawn with numbers as wide as a
  stress in pascals. A colour bar printed `2.37e+0` for 2.37e+08 Pa before this
  check existed: temperatures in kelvin are narrow enough to hide it.
- **Cell measures go out with the field**, and still sum to the mesh volume.
  Every weighted question asked downstream — the mean over the body, how much
  of it is over a limit — depends on them.
- **A CSV reads back as the same numbers too.** The tables beside the `.vtu`
  were written to nine figures, which is the loss the `.vtu` was fixed for.
- **The share of the body over a limit is counted from the cells**, not from
  the histogram's bins: a bin straddling the limit put a cell at 4.05 against
  a limit of 4 on the wrong side, and printed a third where half was over.

---

## Several numbers per place

CalculiX returns stress as a symmetric tensor: six numbers at every node,
`xx yy zz xy yz xz`, in one flat list six times as long as the mesh has
points. Read one number per point, the first sixth of that list lands on the
nodes - `xx` of one node beside `xy` of another - and the picture is exactly
as convincing as a right one.

So nothing in `g4viz` draws such a field directly. The cut, the shell,
`value_span` and the volume functions refuse it, and every view reads it
through `as_scalar` first, as one named number per place:

| The field | Read as | Default |
|---|---|---|
| a vector | `magnitude`, `x`, `y`, `z` | magnitude |
| stress | `von Mises`, `mean normal`, any of the six components | von Mises |
| any other symmetric tensor | `mean normal`, any of the six components | mean normal |

Von Mises is offered for stress only: the equivalent strain uses a different
factor and treats the shear terms differently, and one formula on the wrong
tensor gives a number with the wrong meaning and the right units. The name of
what was drawn goes on the picture - the report's heading reads *stress in
Tube, read as its von Mises*, and in the app a **READ AS** choice appears
beside the field. The ParaView export carries the whole tensor, with
`ComponentName` attributes in VTK's own symmetric-tensor order, so ParaView
can take any reading of it.

The formulas are checked against closed forms: uniaxial stress σ has von
Mises σ, pure shear τ has √3·τ, and a hydrostatic stress has none.

## Known limits

- **One theme.** The report is the paper notebook the rest of the app is. A
  figure's colours are baked into its SVG, so a second theme means drawing
  every figure twice. The surface colour is a parameter, so it is an argument
  rather than a rewrite when somebody wants it.
- **Tetrahedra are cut exactly; other cell types are not.** `cut()` marches a
  plane through a tetrahedron properly, which is what the mesher this app
  drives produces. A hexahedral or wedge mesh falls back to the cells whose
  centres are near the plane — a coarser picture, and it says so by being
  drawn at cell size.
- **No shading on the surface view, on purpose.** A shaded surface is easier
  to recognise as a solid and harder to read as data: the light would multiply
  into every value and the colour bar would stop being true.
- **A report is not a validation report.** It says what this run did, not
  whether that is right. Measuring an answer against an experiment is
  stage 9, and the language for it — ASME V&V 20, the four error sources kept
  apart — belongs to `g4qualify`.
