"""
The pictures a run makes of itself, and the files it writes for other tools.

    python tests/test_visuals.py

`g4viz` draws, `g4vtk` exports and `g4report` arranges; `g4viewui` is the same
arithmetic on a tk.Canvas and is exercised only where it needs no display.
What is pinned here is the part that is quietly wrong rather than loudly
broken - a picture that renders beautifully and lies:

1. **The colour means what it claims.** The magnitude ramp is one hue with
   lightness that only ever decreases, so it is ordered without its legend and
   survives greyscale; the identity palette keeps eight distinguishable inks in
   a fixed order. The ramp these replaced was a rainbow and the palette had a
   pair at dE 2.9 under simulated protanopia, which is invisible to a
   red-green colourblind reader.
2. **The geometry is the mesh's, not an impression of it.** A plane through a
   known solid cuts a known area; the outside of a closed mesh is the faces
   belonging to one cell; a back-face cull at a known angle keeps a known set.
   These are the three places a viewer silently draws the wrong solid.
3. **Nothing overflows its frame.** Every figure's marks stay inside the
   canvas it declares, so a figure that is cropped or re-scaled downstream
   does not lose data off its edge.
4. **A file written for another tool reads back as what went in.** The .vtu
   values round-trip exactly, and its cell measures still sum to the mesh's
   volume - which is what every weighted question asked in ParaView depends on.

Needs nothing installed: the meshes here are built by hand, so this tier runs
where no solver does.
"""

import math
import os
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import g4report
import g4viz
import g4vtk
from g4engine import Field
from g4meshfield import Mesh, MeshField
from g4system import Result


# ---------------------------------------------------------------------------
# Things to draw, built by hand so this tier needs no solver
# ---------------------------------------------------------------------------

# Kuhn's decomposition of the unit cube: six tetrahedra, all sharing the
# diagonal from corner 0 to corner 6, each holding exactly a sixth of it.
CUBE_POINTS = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0),
               (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
CUBE_TETS = [(0, 1, 2, 6), (0, 2, 3, 6), (0, 3, 7, 6),
             (0, 7, 4, 6), (0, 4, 5, 6), (0, 5, 1, 6)]


def cube_mesh(name="Block"):
    return Mesh(geometry=name, frame="body", points=CUBE_POINTS,
                cell_type="tetra", cells=CUBE_TETS)


def cube_field(values=None, location="point", kind="local"):
    mesh = cube_mesh()
    if values is None:
        # A value that rises with height, so "where is it hottest" has an
        # answer a picture can be checked against.
        values = [300.0 + 100.0 * point[2] for point in mesh.points]
    return MeshField(mesh, values, kind, location=location, body="Block")


def a_profile(values=(500.0, 400.0, 300.0, 250.0), kind="local"):
    edges = [i / len(values) for i in range(len(values) + 1)]
    return Field(edges, list(values), kind, axis="r", body="Pin")


def a_result(points=24):
    """A small run with two signals, a profile history and a balance."""
    result = Result(["model.temperature@Pin", "model.power@Pin"])
    for index in range(points):
        moment = index * 10.0
        result.record(moment, {
            "model.temperature@Pin": 300.0 + 200.0 * index / (points - 1),
            "model.power@Pin": 1000.0 * math.exp(-index / 8.0)})
        cooling = 1.0 - 0.3 * index / (points - 1)
        result.record_fields(moment, {
            "model.temperature.profile@Pin":
                a_profile([500 * cooling, 400 * cooling,
                           300 * cooling, 250 * cooling])})
        result.note_coupling(moment, 1 + index % 3, 1e-9 * (index + 1))
    result.balances["model.energy_balance@Pin"] = 4.2e-15
    result.steps, result.rejected, result.wall_time = 240, 6, 1.75
    result.jacobian = {"structure": "sparse", "states": 4, "evaluations": 2}
    result.provenance = {"model": {"solver": "the app's own core"}}
    return result


# ---------------------------------------------------------------------------
# Colour
# ---------------------------------------------------------------------------

def _oklch_lightness(hex_colour):
    """OKLCH L for a hex colour, so the ramp is checked rather than admired."""
    def to_linear(channel):
        return (channel / 12.92 if channel <= 0.04045
                else ((channel + 0.055) / 1.055) ** 2.4)
    text = hex_colour.lstrip("#")
    r, g, b = (to_linear(int(text[i:i + 2], 16) / 255.0) for i in (0, 2, 4))
    l = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    return 0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s


class Colour(unittest.TestCase):

    def test_magnitude_ramp_only_ever_darkens(self):
        """One hue, lightness strictly down: ordered without a legend.

        This is the property a rainbow ramp does not have, and the reason the
        ramp it replaced could not be read in greyscale or by a reader who
        had lost the key.
        """
        lightness = [_oklch_lightness(step) for step in g4viz.SEQUENTIAL]
        for earlier, later in zip(lightness, lightness[1:]):
            self.assertGreater(earlier, later,
                               f"the ramp brightens somewhere: {lightness}")
        self.assertGreater(lightness[0] - lightness[-1], 0.35,
                           "the ramp does not cover enough lightness to "
                           "separate its ends")

    def test_interpolating_the_ramp_is_also_monotone(self):
        """Between the steps as well as on them - the steps are not the ramp."""
        sampled = [_oklch_lightness(g4viz.sample(g4viz.SEQUENTIAL, i / 60))
                   for i in range(61)]
        for earlier, later in zip(sampled, sampled[1:]):
            self.assertGreaterEqual(earlier + 1e-9, later)

    def test_diverging_ramp_is_symmetric_about_a_neutral(self):
        middle = len(g4viz.DIVERGING) // 2
        low = _oklch_lightness(g4viz.DIVERGING[0])
        high = _oklch_lightness(g4viz.DIVERGING[-1])
        self.assertAlmostEqual(low, high, delta=0.05,
                               msg="the two arms are not the same weight")
        neutral = g4viz.DIVERGING[middle].lstrip("#")
        r, g, b = (int(neutral[i:i + 2], 16) for i in (0, 2, 4))
        self.assertLess(max(r, g, b) - min(r, g, b), 14,
                        "the midpoint of a diverging ramp is a hue, not a grey")

    def test_identity_palette_is_eight_fixed_inks(self):
        self.assertEqual(len(g4viz.SERIES), 8)
        self.assertEqual(len(set(g4viz.SERIES)), 8)
        # Assigned in order and never re-assigned: the ninth signal reuses the
        # first rather than inventing a hue nothing has validated.
        self.assertEqual(g4viz.series_colour(8), g4viz.SERIES[0])

    def test_a_missing_value_is_not_a_colour_on_the_ramp(self):
        """NaN has to look like absence, not like the bottom of the scale."""
        absent = g4viz.sample(g4viz.SEQUENTIAL, float("nan"))
        self.assertNotIn(absent, g4viz.SEQUENTIAL)
        self.assertEqual(g4viz.ramp_colour(float("nan")), "0.4 0.4 0.4 0.35")

    def test_the_ramp_is_clamped_at_both_ends(self):
        self.assertEqual(g4viz.sample(g4viz.SEQUENTIAL, -3.0),
                         g4viz.SEQUENTIAL[0])
        self.assertEqual(g4viz.sample(g4viz.SEQUENTIAL, 4.0),
                         g4viz.SEQUENTIAL[-1])

    def test_the_preview_and_the_plots_use_one_ramp(self):
        """The tint on a body and the colour in a slice mean the same number.

        They were two ramps once. A body shown warm in the 3-D view and cool
        in a slice of itself is not a rendering difference, it is two answers.
        """
        import g4sysui
        self.assertIs(g4sysui.HEAT_RAMP, g4viz.SEQUENTIAL)
        self.assertIs(g4sysui.SERIES_COLORS, g4viz.SERIES)
        self.assertEqual(g4sysui.ramp_colour(0.5), g4viz.ramp_colour(0.5))

    def test_mixing_toward_the_surface_stays_in_range(self):
        self.assertEqual(g4viz.mix("#000000", "#ffffff", 0.0), "#000000")
        self.assertEqual(g4viz.mix("#000000", "#ffffff", 1.0), "#ffffff")
        self.assertEqual(g4viz.mix("#000000", "#ffffff", 0.5), "#808080")


# ---------------------------------------------------------------------------
# Scales and names
# ---------------------------------------------------------------------------

class Axes(unittest.TestCase):

    def test_a_scale_maps_its_ends_onto_its_pixels(self):
        scale = g4viz.Scale(0.0, 10.0, 100.0, 300.0)
        self.assertAlmostEqual(scale(0.0), 100.0)
        self.assertAlmostEqual(scale(10.0), 300.0)
        self.assertAlmostEqual(scale(5.0), 200.0)

    def test_a_screen_axis_may_run_downwards(self):
        """Bottom to top, which is how every y axis here is built."""
        scale = g4viz.Scale(0.0, 1.0, 300.0, 100.0)
        self.assertAlmostEqual(scale(0.0), 300.0)
        self.assertAlmostEqual(scale(1.0), 100.0)

    def test_what_cannot_be_drawn_comes_back_as_nothing(self):
        scale = g4viz.Scale(1.0, 100.0, 0.0, 100.0, log=True)
        self.assertIsNone(scale(0.0), "zero has no place on a log axis")
        self.assertIsNone(scale(-5.0))
        self.assertIsNone(scale(float("nan")))
        self.assertIsNone(scale(float("inf")))

    def test_an_empty_range_is_widened_rather_than_dividing_by_zero(self):
        scale = g4viz.Scale(7.0, 7.0, 0.0, 100.0)
        self.assertLess(scale.low, 7.0)
        self.assertGreater(scale.high, 7.0)
        self.assertAlmostEqual(scale(7.0), 50.0)

    def test_inverting_a_scale_returns_the_value(self):
        for log in (False, True):
            scale = g4viz.Scale(1.0, 1000.0, 40.0, 440.0, log=log)
            for value in (2.0, 17.0, 500.0):
                self.assertAlmostEqual(scale.invert(scale(value)), value,
                                       places=6)

    def test_ticks_are_round_numbers_inside_the_range(self):
        ticks = g4viz.nice_ticks(0.0, 97.0)
        self.assertTrue(all(0.0 <= t <= 97.0 for t in ticks), ticks)
        self.assertGreaterEqual(len(ticks), 3)
        self.assertTrue(all(abs(t / 20.0 - round(t / 20.0)) < 1e-9
                            for t in ticks), ticks)

    def test_a_span_ignores_what_cannot_be_plotted(self):
        low, high = g4viz.span_of([1.0, float("nan"), 5.0, float("inf")])
        self.assertLess(low, 1.0)
        self.assertGreater(high, 5.0)
        low, high = g4viz.span_of([-4.0, 0.0, 10.0], log=True)
        self.assertEqual((low, high), (10.0, 10.0))


class SignalNames(unittest.TestCase):
    """Pulling a signal name apart, which every label depends on."""

    def test_each_rank_is_recognised(self):
        cases = {
            "engine.temperature@Fuel": ("engine", "temperature", "scalar", "Fuel"),
            "engine.temperature.profile@Fuel":
                ("engine", "temperature", "profile", "Fuel"),
            "engine.temperature.mesh@Fuel":
                ("engine", "temperature", "mesh_field", "Fuel"),
        }
        for name, expected in cases.items():
            self.assertEqual(g4viz.read_signal(name), expected, name)

    def test_a_state_is_not_read_as_a_port(self):
        block, quantity, rank, body = g4viz.read_signal("model:Fuel:UO2")
        self.assertEqual((block, rank, body), ("model", "state", None))
        self.assertEqual(quantity, "Fuel:UO2")

    def test_a_quantity_containing_a_dot_survives(self):
        """`model.moles.Uranium dioxide@Fuel` is one substance, not two parts."""
        block, quantity, _rank, body = g4viz.read_signal(
            "model.moles.Uranium dioxide (depleted)@Fuel")
        self.assertEqual(quantity, "Uranium dioxide (depleted)")
        self.assertEqual(body, "Fuel")
        self.assertEqual(block, "model.moles")

    def test_the_rank_never_becomes_the_label(self):
        """It did: `.split('.')[-1]` put the word 'mesh' on a colour bar."""
        self.assertNotIn("mesh", g4viz.label_of("engine.temperature.mesh@Fuel")
                         .split()[0])
        self.assertTrue(
            g4viz.label_of("engine.temperature.mesh@Fuel")
            .startswith("temperature in Fuel"))

    def test_a_generic_port_borrows_its_blocks_name(self):
        self.assertEqual(g4viz.label_of("stated_heat_source_Fuel.out"),
                         "stated heat source Fuel")


# ---------------------------------------------------------------------------
# Mesh geometry - the part that would draw the wrong solid
# ---------------------------------------------------------------------------

def _area(polygon):
    """The shoelace area of a polygon given in order."""
    total = 0.0
    for (x0, y0), (x1, y1) in zip(polygon, polygon[1:] + polygon[:1]):
        total += x0 * y1 - x1 * y0
    return abs(total) / 2.0


class MeshGeometry(unittest.TestCase):

    def test_the_cube_is_a_cube(self):
        """The fixture itself, before anything is concluded from it."""
        mesh = cube_mesh()
        self.assertEqual(mesh.problems(), [])
        self.assertAlmostEqual(math.fsum(mesh.measures), 1.0, places=12)

    def test_the_outside_is_the_faces_belonging_to_one_cell(self):
        facets = g4viz.boundary_facets(cube_mesh())
        self.assertEqual(len(facets), 12,
                         "a cube of six tetrahedra has twelve outer triangles")
        # And every one of them is on the surface: a boundary triangle of an
        # axis-aligned cube has all three corners on one face of it.
        points = CUBE_POINTS
        for corners, _cell in facets:
            on_a_face = any(
                all(abs(points[i][axis] - plane) < 1e-12 for i in corners)
                for axis in (0, 1, 2) for plane in (0.0, 1.0))
            self.assertTrue(on_a_face, corners)

    def test_a_plane_cuts_the_area_the_solid_actually_has(self):
        """The check that a slice is the mesh and not an impression of it."""
        field = cube_field()
        for axis in (0, 1, 2):
            for where in (0.25, 0.5, 0.75):
                polygons = g4viz.cut(field, axis=axis, position=where)
                area = math.fsum(_area(points) for points, _v in polygons)
                self.assertAlmostEqual(
                    area, 1.0, places=9,
                    msg=f"cutting the unit cube at {'xyz'[axis]}={where} gave "
                        f"{area:.9f}, not 1")

    def test_a_plane_that_misses_the_body_cuts_nothing(self):
        self.assertEqual(g4viz.cut(cube_field(), axis=2, position=2.5), [])

    def test_the_values_on_a_cut_are_interpolated_to_the_plane(self):
        """Not the cell's own value - the value where the plane actually is."""
        field = cube_field()                    # 300 K at z=0, 400 K at z=1
        for where, expected in ((0.25, 325.0), (0.5, 350.0), (0.75, 375.0)):
            polygons = g4viz.cut(field, axis=2, position=where)
            for _points, value in polygons:
                self.assertAlmostEqual(value, expected, places=9)

    def test_the_cull_keeps_exactly_the_faces_turned_towards_the_viewer(self):
        """A closed convex solid shows half of itself and no more.

        Without this the far cap of a short cylinder fought the near wall for
        the same depth and showed through it.
        """
        field = cube_field()
        visible = g4viz.shell(field, azimuth=35.0, elevation=22.0)
        self.assertEqual(len(visible), 6,
                         "three faces of a cube face this direction, and each "
                         "is two triangles")
        self.assertEqual(len(g4viz.boundary_facets(field.mesh)), 12)

    def test_turning_right_round_never_empties_or_doubles_the_shell(self):
        field = cube_field()
        for azimuth in range(0, 360, 15):
            for elevation in (-80.0, -35.0, 0.0, 35.0, 80.0):
                facets = g4viz.shell(field, azimuth, elevation)
                self.assertGreater(len(facets), 0, (azimuth, elevation))
                self.assertLessEqual(len(facets), 12, (azimuth, elevation))

    def test_the_body_is_drawn_the_right_way_up(self):
        """Higher z is higher on the screen. It was upside down once."""
        low, high = g4viz.project([(0, 0, 0), (0, 0, 1)], 35.0, 22.0)
        self.assertLess(high[1], low[1],
                        "the top of the body is being drawn below its bottom")

    def test_a_cell_field_is_averaged_onto_the_points_it_touches(self):
        field = cube_field(values=[1.0] * 6, location="cell", kind="local")
        self.assertEqual(g4viz._point_values(field), [1.0] * 8)

    def test_the_histogram_weighs_the_body_and_not_its_cells(self):
        """Its weights are volumes, so they add up to the volume."""
        field = cube_field()
        _edges, weights = g4viz.volume_histogram(field)
        self.assertAlmostEqual(math.fsum(weights), 1.0, places=12)

    def test_the_share_over_a_limit_counts_the_cells_not_the_bins(self):
        """A bin that straddles the limit is neither all over it nor all under.

        Six cells of a sixth each, one of them at 4.05 against a limit of 4:
        half the body is over. Counting whole bins from the limit up missed
        the cell sharing a bin with the limit and printed a third.
        """
        field = cube_field(values=[1.0, 2.0, 3.0, 4.05, 5.0, 6.0],
                           location="cell")
        self.assertAlmostEqual(g4viz.volume_above(field, 4.0), 0.5, places=12)
        drawn = g4viz.histogram(field, limit=4.0).to_svg()
        self.assertIn("50.0% of the volume is over", drawn)

    def test_one_field_under_two_names_is_one_field(self):
        first, second = cube_field(), cube_field()
        self.assertEqual(g4viz.identity(first), g4viz.identity(second))
        other = cube_field(values=[1.0] * 8)
        self.assertNotEqual(g4viz.identity(first), g4viz.identity(other))

    def test_a_field_is_scaled_over_the_whole_run_not_one_instant(self):
        series = [(0.0, a_profile([1, 2, 3, 4])),
                  (1.0, a_profile([5, 6, 7, 9]))]
        self.assertEqual(g4viz.value_span(series), (1.0, 9.0))


def stress_field(row):
    """The same six-component stress at every node of the cube."""
    mesh = cube_mesh()
    return MeshField(mesh, list(row) * len(mesh.points), "local",
                     location="point", components=6, body="Block")


class SeveralNumbersPerPlace(unittest.TestCase):
    """A tensor or a vector is never drawn as though it were one number.

    CalculiX returns stress as six numbers at every node, in one flat list six
    times as long as the mesh has points. Read one-per-point, the first sixth
    of it lands on the nodes - xx of one node beside xy of another - and the
    picture is exactly as convincing as a right one.
    """

    def test_drawing_a_tensor_directly_is_refused(self):
        field = stress_field((1e6, 0, 0, 0, 0, 0))
        for attempt in (lambda: g4viz.cut(field, axis=2),
                        lambda: g4viz.shell(field),
                        lambda: g4viz.volume_histogram(field),
                        lambda: g4viz.volume_above(field, 0.0),
                        lambda: g4viz.value_span([(0.0, field)])):
            with self.assertRaises(ValueError) as caught:
                attempt()
            self.assertIn("as_scalar", str(caught.exception))

    def test_von_mises_of_uniaxial_stress_is_that_stress(self):
        field, how = g4viz.as_scalar(stress_field((2.5e8, 0, 0, 0, 0, 0)),
                                     quantity="stress")
        self.assertEqual(how, "von Mises")
        self.assertEqual(field.components, 1)
        self.assertEqual(len(field.values), len(field.mesh.points))
        for value in field.values:
            self.assertAlmostEqual(value, 2.5e8, delta=1e-3)

    def test_von_mises_of_pure_shear_is_root_three_times_it(self):
        field, _how = g4viz.as_scalar(stress_field((0, 0, 0, 4e7, 0, 0)),
                                      quantity="stress")
        for value in field.values:
            self.assertAlmostEqual(value, math.sqrt(3.0) * 4e7, delta=1e-3)

    def test_a_hydrostatic_stress_has_no_von_mises_and_its_own_mean(self):
        row = (-3e6, -3e6, -3e6, 0, 0, 0)
        mises, _ = g4viz.as_scalar(stress_field(row), "von Mises", "stress")
        mean, _ = g4viz.as_scalar(stress_field(row), "mean normal", "stress")
        self.assertTrue(all(abs(v) < 1e-6 for v in mises.values))
        self.assertTrue(all(abs(v + 3e6) < 1e-6 for v in mean.values))

    def test_each_component_is_read_from_its_own_slot(self):
        row = (1.0, 2.0, 3.0, 4.0, 5.0, 6.0)
        for index, name in enumerate(g4viz.TENSOR_ORDER):
            field, _ = g4viz.as_scalar(stress_field(row), name, "stress")
            self.assertTrue(all(v == row[index] for v in field.values), name)

    def test_von_mises_is_offered_for_stress_only(self):
        """Its formula on a strain tensor is a number with the wrong meaning."""
        tensor = stress_field((1, 0, 0, 0, 0, 0))
        self.assertEqual(g4viz.scalar_views(tensor, "stress")[0], "von Mises")
        self.assertNotIn("von Mises", g4viz.scalar_views(tensor, "strain"))
        with self.assertRaises(ValueError):
            g4viz.as_scalar(tensor, "von Mises", "strain")

    def test_a_vector_reads_as_its_length(self):
        mesh = cube_mesh()
        field = MeshField(mesh, [3.0, 4.0, 0.0] * len(mesh.points), "local",
                          location="point", components=3, body="Block")
        length, how = g4viz.as_scalar(field)
        self.assertEqual(how, "magnitude")
        self.assertTrue(all(abs(v - 5.0) < 1e-12 for v in length.values))

    def test_a_derived_scalar_draws(self):
        field, _ = g4viz.as_scalar(stress_field((1e6, 2e6, 0, 3e5, 0, 0)),
                                   quantity="stress")
        self.assertTrue(g4viz.cut(field, axis=2))
        self.assertTrue(g4viz.shell(field))

    def test_the_report_names_what_it_drew_a_tensor_as(self):
        result = a_result()
        field = stress_field((2e8, 0, 0, 0, 0, 0))
        result.record_fields(0.0, {"ccx.stress.mesh@Block": field})
        page = g4report.build(result).to_html()
        self.assertIn("read as its von Mises", page)
        self.assertIn("6-component", page)

    def test_the_vtu_carries_the_whole_tensor_with_its_component_names(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "stress.vtu")
            g4vtk.write_vtu(path, {"ccx.stress.mesh@Block":
                                   stress_field((1, 2, 3, 4, 5, 6))})
            array = next(a for a in ET.parse(path).findall(".//DataArray")
                         if (a.get("Name") or "").startswith("stress"))
            self.assertEqual(array.get("NumberOfComponents"), "6")
            self.assertEqual([array.get(f"ComponentName{i}") for i in range(6)],
                             list(g4viz.TENSOR_ORDER))
            self.assertEqual(len(array.text.split()), 6 * 8)


# ---------------------------------------------------------------------------
# The figures
# ---------------------------------------------------------------------------

def _svg_of(canvas):
    return ET.fromstring(canvas.to_svg())


def _numbers_in(element, attribute):
    try:
        return float(element.get(attribute))
    except (TypeError, ValueError):
        return None


class Figures(unittest.TestCase):
    """Every figure, on real shapes, checked for the faults a picture hides."""

    def every_figure(self):
        result = a_result()
        field = cube_field()
        profile_series = result.field_series("model.temperature.profile@Pin")
        return {
            "series": g4viz.series(result, list(result.data)),
            "series normalised": g4viz.series(result, list(result.data),
                                              normalise=True),
            "series on a log axis": g4viz.series(result, list(result.data),
                                                 log_y=True),
            "profile": g4viz.profile(profile_series[-1][1], limit=300.0),
            "carpet": g4viz.carpet(profile_series),
            "slice": g4viz.mesh_slice(field, axis=2),
            "surface": g4viz.mesh_surface(field),
            "histogram": g4viz.histogram(field, limit=350.0),
            "coupling": g4viz.coupling(result),
            "balances": g4viz.balances(result),
            "run quality": g4viz.run_quality(result),
        }

    def test_every_figure_is_well_formed_and_says_what_it_is(self):
        for name, canvas in self.every_figure().items():
            with self.subTest(figure=name):
                root = _svg_of(canvas)
                self.assertTrue(root.tag.endswith("svg"))
                title = root.find("{http://www.w3.org/2000/svg}title")
                self.assertIsNotNone(title, "a figure with no accessible name")
                self.assertTrue((title.text or "").strip())

    def test_every_figure_actually_draws_something(self):
        for name, canvas in self.every_figure().items():
            with self.subTest(figure=name):
                marks = [e for e in _svg_of(canvas).iter()
                         if e.tag.split("}")[-1] in
                         ("rect", "path", "polygon", "circle", "line")]
                self.assertGreater(len(marks), 4,
                                   f"{name} came out nearly empty")

    def test_nothing_is_drawn_outside_the_figure(self):
        """Except where it is clipped on purpose, which is declared.

        A mark past the edge is invisible until somebody crops or re-scales
        the figure, and then it is data appearing from nowhere.
        """
        namespace = "{http://www.w3.org/2000/svg}"
        for name, canvas in self.every_figure().items():
            with self.subTest(figure=name):
                root = _svg_of(canvas)
                # Anything inside a clipping group is allowed to overrun: the
                # clip is what keeps it inside the frame.
                clipped = set()
                for group in root.iter(namespace + "g"):
                    if group.get("clip-path"):
                        clipped.update(id(child) for child in group.iter())
                for element in root.iter():
                    if id(element) in clipped:
                        continue
                    for axis, limit in (("x", canvas.width),
                                        ("y", canvas.height)):
                        value = _numbers_in(element, axis)
                        if value is None:
                            continue
                        extent = _numbers_in(
                            element, "width" if axis == "x" else "height") or 0
                        self.assertGreaterEqual(value, -1.0, (name, element.tag))
                        self.assertLessEqual(
                            value + extent, limit + 1.0,
                            f"{name}: a {element.tag.split('}')[-1]} reaches "
                            f"{value + extent:.1f} on a figure {limit} wide")

    def test_no_text_runs_off_the_right_edge(self):
        """Where a label ends, not only where it starts.

        A colour bar printed `2.37e+0` for a stress of 2.37e+08 Pa: it started
        inside the figure and its last character fell off. Temperatures in
        kelvin are narrow enough to hide that. So the figures are drawn again
        here with numbers as wide as a stress in pascals, and every label's
        width is estimated from its length - 0.62 em a character for the
        monospace the numbers use, 0.56 for the proportional face of the
        labels, both on the generous side.
        """
        namespace = "{http://www.w3.org/2000/svg}"
        wide = stress_field((-2.37e8, 0, 0, 0, 0, 0))
        wide, _ = g4viz.as_scalar(wide, "xx", "stress")
        wide_profile = [(t, a_profile([-2.37e8, -1.1e8, -6.58e7, -1e7]))
                        for t in (0.0, 5.0, 10.0)]
        figures = dict(self.every_figure())
        figures.update({
            "slice of a stress": g4viz.mesh_slice(wide, axis=2),
            "surface of a stress": g4viz.mesh_surface(wide),
            "carpet of a stress": g4viz.carpet(wide_profile),
            "profile of a stress": g4viz.profile(wide_profile[-1][1]),
        })
        for name, canvas in figures.items():
            root = _svg_of(canvas)
            clipped = set()
            for group in root.iter(namespace + "g"):
                if group.get("clip-path"):
                    clipped.update(id(child) for child in group.iter())
            for element in root.iter(namespace + "text"):
                if id(element) in clipped or element.get("transform"):
                    continue
                x = _numbers_in(element, "x")
                size = _numbers_in(element, "font-size") or 10.0
                mono = "monospace" in (element.get("font-family") or "")
                width = len(element.text or "") * size * (0.62 if mono else 0.56)
                anchor = element.get("text-anchor", "start")
                end = x + (width if anchor == "start" else
                           width / 2 if anchor == "middle" else 0.0)
                with self.subTest(figure=name, text=element.text):
                    self.assertLessEqual(
                        end, canvas.width + 1.0,
                        f"{name}: {element.text!r} ends near {end:.0f} on a "
                        f"figure {canvas.width} wide")

    def test_a_figure_of_nothing_says_so_instead_of_failing(self):
        empty = Result(["a"])
        for canvas in (g4viz.series(empty, ["a"]),
                       g4viz.coupling(empty),
                       g4viz.balances(empty),
                       g4viz.carpet([])):
            text = " ".join(e.text or "" for e in _svg_of(canvas).iter()
                            if e.tag.endswith("text"))
            self.assertTrue(text.strip(), "an empty figure with no explanation")

    def test_two_series_always_carry_a_legend(self):
        """Identity is never colour alone."""
        result = a_result()
        canvas = g4viz.series(result, list(result.data))
        text = " ".join(e.text or "" for e in _svg_of(canvas).iter()
                        if e.tag.endswith("text"))
        for name in result.data:
            self.assertIn(name.split("@")[0].split(".")[-1], text)

    def test_a_colour_bar_always_carries_its_numbers(self):
        """A field in colour without a bar shows where, never how much."""
        for canvas in (g4viz.mesh_slice(cube_field(), axis=2),
                       g4viz.mesh_surface(cube_field()),
                       g4viz.carpet(a_result().field_series(
                           "model.temperature.profile@Pin"))):
            text = [e.text for e in _svg_of(canvas).iter()
                    if e.tag.endswith("text") and e.text]
            self.assertTrue(any(any(c.isdigit() for c in t) for t in text),
                            "a colour bar with no numbers on it")

    def test_the_declared_size_is_the_size(self):
        canvas = g4viz.mesh_slice(cube_field(), axis=1, width=333, height=222)
        root = _svg_of(canvas)
        self.assertEqual(root.get("width"), "333")
        self.assertEqual(root.get("height"), "222")


# ---------------------------------------------------------------------------
# The files other tools read
# ---------------------------------------------------------------------------

class VtkFiles(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def _arrays(self, path):
        tree = ET.parse(path)
        return {a.get("Name"): a for a in tree.findall(".//DataArray")}

    def test_a_field_reads_back_as_the_same_numbers(self):
        """Exactly. A viewer is allowed to round; the file is not."""
        field = cube_field(values=[300.0 + i / 7.0 for i in range(8)])
        path = os.path.join(self.tmp.name, "one.vtu")
        g4vtk.write_vtu(path, {"engine.temperature.mesh@Block": field})
        arrays = self._arrays(path)
        name = next(n for n in arrays if n and n.startswith("temperature"))
        read = [float(v) for v in arrays[name].text.split()]
        self.assertEqual(read, list(field.values))

    def test_the_mesh_goes_out_whole(self):
        field = cube_field()
        path = os.path.join(self.tmp.name, "one.vtu")
        g4vtk.write_vtu(path, {"engine.temperature.mesh@Block": field})
        piece = ET.parse(path).find(".//Piece")
        self.assertEqual(int(piece.get("NumberOfPoints")), 8)
        self.assertEqual(int(piece.get("NumberOfCells")), 6)
        arrays = self._arrays(path)
        self.assertEqual([int(v) for v in arrays["types"].text.split()],
                         [10] * 6, "a tetrahedron is VTK cell type 10")
        self.assertEqual([int(v) for v in arrays["offsets"].text.split()],
                         [4, 8, 12, 16, 20, 24])

    def test_the_measures_go_with_it(self):
        """Every weighted question asked downstream depends on these."""
        field = cube_field()
        path = os.path.join(self.tmp.name, "one.vtu")
        g4vtk.write_vtu(path, {"engine.temperature.mesh@Block": field})
        measures = [float(v) for v in
                    self._arrays(path)["cell measure"].text.split()]
        self.assertAlmostEqual(math.fsum(measures), 1.0, places=12)

    def test_the_name_in_the_file_is_the_quantity(self):
        field = cube_field()
        path = os.path.join(self.tmp.name, "one.vtu")
        g4vtk.write_vtu(path, {"engine.temperature.mesh@Block": field})
        names = [n for n in self._arrays(path) if n]
        self.assertTrue(any(n.startswith("temperature") for n in names), names)
        self.assertFalse(any(n.startswith("mesh") for n in names), names)

    def test_two_meshes_in_one_file_are_refused(self):
        """There is one set of points in a .vtu and no honest way round it."""
        with self.assertRaises(g4vtk.VtkError):
            g4vtk.write_vtu(
                os.path.join(self.tmp.name, "no.vtu"),
                {"a": cube_field(),
                 "b": MeshField(
                     Mesh(geometry="Other", frame="body",
                          points=[(0, 0, 0), (2, 0, 0), (0, 2, 0), (0, 0, 2)],
                          cell_type="tetra", cells=[(0, 1, 2, 3)]),
                     [1.0, 2.0, 3.0, 4.0], "local", location="point")})

    def test_a_collection_names_every_instant_and_every_file(self):
        series = [(0.0, cube_field()), (5.0, cube_field([1.0] * 8)),
                  (9.0, cube_field([2.0] * 8))]
        collection = g4vtk.write_series(self.tmp.name,
                                        "engine.temperature.mesh@Block", series)
        entries = ET.parse(collection).findall(".//DataSet")
        self.assertEqual([float(e.get("timestep")) for e in entries],
                         [0.0, 5.0, 9.0])
        for entry in entries:
            self.assertTrue(os.path.exists(
                os.path.join(self.tmp.name, entry.get("file"))))

    def test_a_profile_is_written_as_a_table_not_invented_into_space(self):
        """It has no place in space. Giving it one would be the old reduction."""
        result = a_result()
        written = g4vtk.write_result(self.tmp.name, result)
        self.assertTrue(written)
        self.assertTrue(all(path.endswith(".csv") for path in written), written)
        with open(written[0], encoding="utf-8") as handle:
            rows = handle.read().splitlines()
        self.assertTrue(rows[0].startswith("time_s,cell,from,to,centre"))
        self.assertEqual(len(rows) - 1, len(result.t) * 4)

    def test_a_table_reads_back_as_the_same_numbers(self):
        """The .vtu keeps every digit, and so does the CSV beside it.

        Nine significant figures lost the last parts in a billion of a value
        like 1000/3 - the loss the .vtu was fixed for, left in the tables.
        """
        values = [1000.0 / 3.0, 300.0 + 1.0 / 7.0, 2.0 ** 0.5, 600.0]
        path = os.path.join(self.tmp.name, "profile.csv")
        g4vtk.write_profile_csv(path, [(0.1 + 0.2, a_profile(values))])
        with open(path, encoding="utf-8") as handle:
            rows = [line.split(",") for line in handle.read().splitlines()[1:]]
        self.assertEqual([float(row[6]) for row in rows], values)
        self.assertEqual(float(rows[0][0]), 0.1 + 0.2)

        result = Result(["a"])
        result.record(0.1 + 0.2, {"a": 1000.0 / 3.0})
        path = os.path.join(self.tmp.name, "signals.csv")
        g4vtk.write_series_csv(path, result)
        with open(path, encoding="utf-8") as handle:
            moment, value = handle.read().splitlines()[1].split(",")
        self.assertEqual((float(moment), float(value)), (0.1 + 0.2, 1000.0 / 3.0))

    def test_one_field_under_two_names_is_written_once(self):
        """A folder with two identical files leaves a reader asking which."""
        result = a_result()
        for moment, field in result.field_series("model.temperature.profile@Pin"):
            result.fields.setdefault("model.temperature@Pin", []).append(
                (moment, field))
        written = g4vtk.write_result(self.tmp.name, result)
        self.assertEqual(len(written), 1, written)
        self.assertIn("profile", os.path.basename(written[0]),
                      "the name that says what rank it is should be kept")

    def test_the_signal_table_keeps_a_gap_as_a_gap(self):
        result = Result(["a"])
        result.record(0.0, {"a": 1.0})
        result.record(1.0, {})                       # nothing published: NaN
        path = os.path.join(self.tmp.name, "signals.csv")
        g4vtk.write_series_csv(path, result)
        with open(path, encoding="utf-8") as handle:
            rows = handle.read().splitlines()
        self.assertEqual(rows[-1], "1,",
                         "a missing sample became a number")


class TheReport(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_a_run_writes_one_file_that_needs_nothing_else(self):
        path = os.path.join(self.tmp.name, "run.html")
        g4report.write(path, a_result(), title="A run")
        with open(path, encoding="utf-8") as handle:
            page = handle.read()
        self.assertIn("<svg", page)
        self.assertNotIn("<img", page, "a report that depends on a file "
                                       "beside it is not one file")
        self.assertNotIn("http://", page.replace(
            "http://www.w3.org/2000/svg", ""))
        self.assertIn("A run", page)

    def test_the_report_says_what_produced_the_numbers(self):
        result = a_result()
        result.provenance = {"engine": {"solver": "CalculiX 2.22"}}
        page = g4report.build(result).to_html()
        self.assertIn("CalculiX 2.22", page)

    def test_an_open_balance_is_not_reported_as_a_balanced_one(self):
        result = a_result()
        result.balances["model.energy_balance@Pin"] = 3.0e-3
        state, said = g4report._balance_verdict(result)
        self.assertEqual(state, "bad")
        self.assertIn("converged onto something other", said)

        result.balances["model.energy_balance@Pin"] = 1e-15
        self.assertEqual(g4report._balance_verdict(result)[0], "ok")

        result.balances.clear()
        self.assertEqual(g4report._balance_verdict(result)[0], "warn",
                         "no balance at all is not the same as a good one")

    def test_one_field_under_two_names_is_drawn_once(self):
        result = a_result()
        same = result.field_series("model.temperature.profile@Pin")
        for moment, field in same:
            result.fields.setdefault("model.temperature@Pin", []).append(
                (moment, field))
        folded = g4report._one_per_field(result)
        self.assertEqual(len(folded), 1)
        name, aliases = folded[0]
        self.assertEqual(name, "model.temperature.profile@Pin",
                         "the name that says what rank it is should win")
        self.assertEqual(aliases, ["model.temperature@Pin"])

    def test_a_cancelled_run_is_reported_as_one(self):
        result = a_result()
        result.cancelled = True
        self.assertIn("stopped", g4report.build(result).to_html())

    def test_the_page_is_escaped(self):
        result = a_result()
        result.messages.append("<script>alert('x')</script> & more")
        page = g4report.build(result).to_html()
        self.assertNotIn("<script>alert", page)
        self.assertIn("&lt;script&gt;", page)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    outcome = unittest.TextTestRunner(verbosity=2).run(suite)
    if outcome.wasSuccessful():
        print("\nTHE PICTURES ARE THE DATA")
    sys.exit(0 if outcome.wasSuccessful() else 1)
