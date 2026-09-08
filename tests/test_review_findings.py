"""The defects a review found in stages 1 to 3, each pinned so it stays fixed.

Every one of these passed review of the code and passed the tests that existed,
and every one produced a believable wrong number rather than an error. They
share a cause worth stating plainly: cell measures and curved geometry were
added and then not carried through to every consumer, while the tests leaned on
symmetric pellets, single sources and one body at a time - cases that cannot
tell the difference.

  heating dropped a source     a spatial profile was taken as the whole of
                               `q_in`, so a dose arriving on the same port
                               vanished. The guard added alongside that fix
                               was itself wrong and has since been replaced -
                               see `HeatingKeepsEverySource`
  a fold erased a gradient     `abs(x)` mapped both halves of a body onto one
                               coordinate, turning a 350-450 K ramp into 400 K
                               everywhere
  a flux used the wrong area   a pellet's power was divided by its equivalent
                               slab's cross-section rather than its curved
                               surface, overstating the flux by half
  relaxation lost identity     a damped field was rebuilt from its numbers,
                               dropping measures, axis and body
  faces collided across bodies two tubes both have a `side`, and one key per
                               face meant the second took the first's value
  clearing restored a value    emptying every box dropped the override and
                               exposed the connection file's own boundary
  a fraction ignored volume    cells were weighted by width after they had
                               been given real measures
"""

import math
import unittest

import g4blocks           # noqa: F401  (registers the block types)
import g4engine
import g4system


REGION = "Core"


class HeatingKeepsEverySource(unittest.TestCase):
    """A profile says where its own power went, not where all of it went."""

    def bar(self, cells=2, **params):
        settings = {"n_nodes": cells, "length": 0.01, "geometry": "planar",
                    "area": 1e-4}
        settings.update(params)
        made = g4system.make_block("thermal_bar", "P", settings)
        made.configure()
        return made

    def test_a_profile_plus_a_scalar_delivers_both(self):
        bar = self.bar()
        field = g4engine.Field.uniform([3.0, 7.0], "total")
        bar.field_in = lambda port: field if port == "q_in" else None
        shares = bar.heating({"q_in": 30.0})
        self.assertAlmostEqual(math.fsum(shares), 30.0, places=9)
        # The profile's own 10 W stays where it said, and the other 20 W is
        # spread by volume rather than discarded.
        self.assertAlmostEqual(shares[0], 3.0 + 10.0, places=9)
        self.assertAlmostEqual(shares[1], 7.0 + 10.0, places=9)

    def test_a_profile_that_is_the_whole_source_is_unchanged(self):
        bar = self.bar()
        field = g4engine.Field.uniform([3.0, 7.0], "total")
        bar.field_in = lambda port: field if port == "q_in" else None
        self.assertEqual(bar.heating({"q_in": 10.0}), [3.0, 7.0])

    def test_a_profile_larger_than_the_net_is_cooling_not_an_error(self):
        """This rule was pinned the other way round, and was wrong.

        A profile carrying 100 W against a net of 10 W is a profile wrong by
        a factor of ten, or a body losing 90 W to its coolant. The two
        numbers do not say which, so refusing the second to catch the first
        refused real cooling and caught nothing a wrong profile could not
        also produce with the opposite sign. What the block does now is place
        the difference, of either sign, where it is told to.
        """
        bar = self.bar()
        field = g4engine.Field.uniform([30.0, 70.0], "total")
        bar.field_in = lambda port: field if port == "q_in" else None
        shares = bar.heating({"q_in": 10.0})
        self.assertAlmostEqual(math.fsum(shares), 10.0, places=9)
        # 90 W taken out by volume, over two equal cells of a slab.
        self.assertAlmostEqual(shares[0], 30.0 - 45.0, places=9)
        self.assertAlmostEqual(shares[1], 70.0 - 45.0, places=9)

    def test_heating_and_cooling_combine_to_the_net(self):
        """The case the old rule refused: 10 W in, 2 W out."""
        bar = self.bar()
        field = g4engine.Field.uniform([3.0, 7.0], "total")
        bar.field_in = lambda port: field if port == "q_in" else None
        shares = bar.heating({"q_in": 8.0})
        self.assertAlmostEqual(math.fsum(shares), 8.0, places=9)
        self.assertAlmostEqual(shares[0], 2.0, places=9)
        self.assertAlmostEqual(shares[1], 6.0, places=9)

    def test_where_the_difference_goes_is_stated_not_assumed(self):
        """Convection leaves a surface; decay heat is made in a volume."""
        bar = self.bar(heat_remainder="surface")
        field = g4engine.Field.uniform([3.0, 7.0], "total")
        bar.field_in = lambda port: field if port == "q_in" else None
        shares = bar.heating({"q_in": 8.0})
        self.assertAlmostEqual(math.fsum(shares), 8.0, places=9)
        self.assertAlmostEqual(shares[0], 3.0, places=9)
        self.assertAlmostEqual(shares[1], 5.0, places=9)


class RelaxationKeepsTheFieldItRelaxes(unittest.TestCase):

    def test_an_unchanged_field_keeps_its_mean_and_its_identity(self):
        model = g4system.System.__new__(g4system.System)

        class Block:
            pass

        block = Block()
        make = lambda: g4engine.Field([0, 0.5, 1.0], [300.0, 500.0], "local",
                                      measures=[1.0, 3.0], axis="r",
                                      body="Fuel")
        block.field_out = {"t": make()}
        model.blocks = {"x": block}
        model.solver = {"coupling_relax": 1.0}
        before = model._fields_of(["x"])
        model._relax_fields("x", before, 1.0)
        after = block.field_out["t"]
        self.assertAlmostEqual(after.reduce(), 450.0, places=12)
        self.assertEqual(after.measures, [1.0, 3.0])
        self.assertEqual((after.axis, after.body), ("r", "Fuel"))


class AThresholdFractionWeighsByVolume(unittest.TestCase):

    def field(self):
        return g4engine.Field([0, 0.5, 1.0], [300.0, 500.0], "local",
                              measures=[1.0, 3.0])

    def result(self):
        found = g4system.Result(["x"])
        found.record_fields(0.0, {"t": self.field()})
        return found

    def test_the_hot_cell_counts_for_the_volume_it_is(self):
        self.assertAlmostEqual(self.result().fraction_above("t", 400.0), 0.75)

    def test_the_ends_are_still_none_and_all(self):
        found = self.result()
        self.assertEqual(found.fraction_above("t", 600.0), 0.0)
        self.assertEqual(found.fraction_above("t", 100.0), 1.0)

    def test_without_measures_it_is_the_share_of_the_coordinate(self):
        found = g4system.Result(["x"])
        found.record_fields(0.0, {"t": g4engine.Field.uniform(
            [300.0, 500.0], "local")})
        self.assertAlmostEqual(found.fraction_above("t", 400.0), 0.5)


class ACurvedFaceHasItsOwnArea(unittest.TestCase):
    """A flux is per unit of the surface the power actually crosses."""

    def bar(self, geometry, **params):
        settings = {"n_nodes": 4, "length": 0.0041, "geometry": geometry,
                    "k": 3.0, "area": 1e-4}
        settings.update(params)
        made = g4system.make_block("thermal_bar", "P", settings)
        made.configure()
        return made

    def test_each_shape_reports_the_surface_it_has(self):
        radius, height = 0.0041, 0.0126
        planar = self.bar("planar")
        self.assertAlmostEqual(planar.surface_area("right"), 1e-4)
        cylinder = self.bar("cylindrical", length_z=height)
        self.assertAlmostEqual(cylinder.surface_area("right"),
                               2 * math.pi * radius * height)
        sphere = self.bar("spherical")
        self.assertAlmostEqual(sphere.surface_area("right"),
                               4 * math.pi * radius ** 2)

    def test_a_pellet_is_not_its_equivalent_slab(self):
        """The two differed by half, which is what made this worth a test."""
        cylinder = self.bar("cylindrical", length_z=0.0126)
        self.assertGreater(
            abs(cylinder.surface_area("right") - 1e-4) / 1e-4, 0.5)


class AReductionKeepsBothSidesApart(unittest.TestCase):
    """Signed positions, and a cylinder's radius is not a sphere's."""

    def setUp(self):
        try:
            import gmsh                                    # noqa: F401
        except ImportError:
            self.skipTest("gmsh is not installed in this interpreter")
        import g4volmesh
        self.volmesh = g4volmesh

    def box(self, size=0.02):
        body = self.volmesh.Body.from_volume(
            {"name": "Wall", "shape": "box", "unit": "m",
             "params": {"half_x": 0.05, "half_y": 0.05, "half_z": 0.05}})
        body.mesh(size=size)
        return body

    def test_a_ramp_across_a_body_survives_the_reduction(self):
        body = self.box()
        ramp = {i: 400.0 + 1000.0 * x for i, (x, _y, _z) in body.nodes.items()}
        profile = self.volmesh.to_field(body, ramp, axis="x", cells=5)
        # 350 K at one face and 450 K at the other. Folding the body onto
        # |x| averaged the two halves together and returned 400 K everywhere.
        self.assertLess(profile.values[0], 375.0)
        self.assertGreater(profile.values[-1], 425.0)
        for lower, upper in zip(profile.values, profile.values[1:]):
            self.assertGreater(upper, lower)

    def test_the_two_radii_are_different_measurements(self):
        ball = self.volmesh.Body.from_volume(
            {"name": "Ball", "shape": "sphere", "unit": "m",
             "params": {"rmin": 0.0, "rmax": 0.005}})
        # Fine enough that the innermost shell - which is a thousandth of the
        # ball by volume - still catches elements of its own.
        ball.mesh(size=0.0006)
        spherical = {i: math.sqrt(x * x + y * y + z * z) * 1e5
                     for i, (x, y, z) in ball.nodes.items()}
        # Binned by the spherical radius this is a straight ramp; binned by
        # the cylindrical one it is not, because a shell at fixed hypot(x, y)
        # spans many spherical radii.
        radial = self.volmesh.to_field(ball, spherical, axis="radius", cells=4)
        for lower, upper in zip(radial.values, radial.values[1:]):
            self.assertGreater(upper, lower)
        cylindrical = self.volmesh.to_field(ball, spherical, axis="r", cells=4)
        self.assertNotAlmostEqual(cylindrical.values[0], radial.values[0],
                                  delta=10.0)

    def test_an_unknown_axis_says_what_there_is(self):
        with self.assertRaises(self.volmesh.MeshError) as caught:
            self.volmesh.to_field(self.box(), {}, axis="theta", cells=4)
        self.assertIn("radius", str(caught.exception))


class ABoundaryBelongsToABody(unittest.TestCase):
    """Two tubes both have a `side`, and one key per face lost one of them."""

    def read(self, boundary, region):
        import g4native
        return g4native._boundary_for(boundary, region)

    def test_a_map_naming_its_bodies_is_read_per_body(self):
        boundary = {"Fuel": {"side": 900.0}, "Clad": {"outer": 600.0}}
        self.assertEqual(self.read(boundary, "Fuel"), {"side": 900.0})
        self.assertEqual(self.read(boundary, "Clad"), {"outer": 600.0})
        self.assertEqual(self.read(boundary, "Other"), {})

    def test_a_bare_map_still_covers_the_single_body_it_was_written_for(self):
        self.assertEqual(self.read({"side": 900.0}, "Fuel"), {"side": 900.0})

    def test_a_value_that_names_a_quantity_is_not_mistaken_for_a_body(self):
        boundary = {"side": {"input": "temperature", "region": "Clad"}}
        self.assertEqual(self.read(boundary, "Fuel"), boundary)

    def test_mixing_the_two_shapes_is_refused(self):
        with self.assertRaises(ValueError) as caught:
            self.read({"Fuel": {"side": 900.0}, "outer": 600.0}, "Fuel")
        self.assertIn("mixes", str(caught.exception))

    def test_a_body_with_no_held_face_is_refused_by_the_adapter(self):
        import g4engine as engine
        adapter = engine.make_adapter("meshfem", "m", {})
        usable, why = adapter.check(
            {"mesh_size": 0.001, "where": ["Fuel", "Clad"],
             "boundary": {"Fuel": {"side": 900.0}}}, None)
        self.assertFalse(usable)
        self.assertIn("Clad", why)


if __name__ == "__main__":
    unittest.main(verbosity=2)
