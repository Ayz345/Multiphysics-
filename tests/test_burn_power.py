"""
A burn that is told its power by the study, and nothing else.

The contract under `tests/check_coupled_burn.py`, checked without OpenMC.
A depletion used to state its power in the engine's configuration file, and
that was a second copy of a number the study already had: the heat balance
read the power from the model while the burn read it from the connection, and
nothing required the two to agree. `power_from` names the quantity instead,
and these are the ways that can go wrong before any transport runs:

  * two powers - the connection's and the study's - with one silently ignored
  * a power named but never delivered, which reads as zero and burns nothing:
    a decay-only run presented as a burn
  * a power that follows the study on a burn that does not
  * a body outside the burn contributing its watts to it

Each is refused by name or made impossible, and the one legitimate zero - a
reactor that is shut down, which decays - is kept.
"""

import os
import tempfile
import unittest

import g4compile
import g4engine
import g4native
import g4study

from check_coupled_burn import CONNECTION, spec


def request(powers):
    return {"regions": [{"name": name} for name in powers],
            "inputs": {"heat_source": dict(powers)}}


def options(depletion, bodies=("Fuel",)):
    return {"depletion": dict(depletion),
            "regions": {name: {} for name in bodies}}


class TheStudySaysWhatItBurnsAt(unittest.TestCase):

    def test_the_power_is_the_burned_bodies_and_only_those(self):
        """A moderator heated by gammas is not fissioning, and its watts are
        not the fuel's."""
        driving = g4native.depletion_driving(
            request({"Fuel": 6000.0, "Clad": 12.0, "Water": 900.0}),
            options({"power_from": "heat_source"}, bodies=("Fuel", "Clad")),
            carry=True)
        self.assertEqual(driving, {"power": 6012.0})

    def test_a_shut_down_reactor_decays_rather_than_being_refused(self):
        driving = g4native.depletion_driving(
            request({"Fuel": 0.0}), options({"power_from": "heat_source"}),
            carry=True)
        self.assertEqual(driving, {"power": 0.0})

    def test_a_stated_power_still_means_what_it_always_did(self):
        driving = g4native.depletion_driving(
            request({"Fuel": 6000.0}), options({"power": 250.0}), carry=False)
        self.assertEqual(driving, {"power": 250.0})


class ItIsToldOnce(unittest.TestCase):
    """Refusals, each with what to do instead."""

    def refused(self, depletion, carry=True, powers=None):
        with self.assertRaises(ValueError) as caught:
            g4native.depletion_driving(request(powers or {"Fuel": 100.0}),
                                       options(depletion), carry=carry)
        return str(caught.exception)

    def test_a_power_from_the_study_and_one_from_the_file(self):
        """Whichever was ignored, the inventory would claim the other."""
        said = self.refused({"power_from": "heat_source", "power": 250.0})
        self.assertIn("told its power twice", said)

    def test_following_the_study_on_a_burn_that_does_not_follow_its_clock(self):
        said = self.refused({"power_from": "heat_source"}, carry=False)
        self.assertIn("carry_state", said)

    def test_a_power_nothing_can_burn_at(self):
        said = self.refused({"power_from": "heat_source"},
                            powers={"Fuel": -5.0})
        self.assertIn("not a power", said)

    def test_and_a_burn_that_names_no_power_at_all(self):
        said = self.refused({})
        self.assertIn("power_from", said)


class ThePowerHasAPortToArriveOn(unittest.TestCase):
    """An undeclared read is worse than useless.

    A depletion naming `power_from` without also listing it in `needs` would
    have no port for the power to arrive on, read zero, and burn nothing - so
    the adapter declares it from the name alone.
    """

    def test_the_adapter_asks_for_what_the_burn_was_told_to_follow(self):
        adapter = g4engine.make_adapter("openmc", "depletion", {
            "config": CONNECTION, "workdir": "tests/openmc_wsl",
            "carry_state": True})
        self.assertIn("heat_source", adapter.needs())

    def test_and_the_compiler_connects_the_model_power_to_it(self):
        study = g4study.Study("a pin")
        study.goals = [g4study.Goal(quantity="activity", where=["Fuel"])]
        study.domains = [
            g4study.Domain(capability="heat", method="lumped", where=["Fuel"],
                           params={}, why="x"),
            g4study.Domain(capability="heat_load", method="profile",
                           where=["Fuel"],
                           params={"shape": "table",
                                   "points": [[0, 250.0], [3e5, 250.0]]},
                           why="x")]
        study.engine_uses = [g4study.EngineUse(
            "openmc", usage="per_step", produces=["activity", "decay_heat"],
            params={"config": CONNECTION, "workdir": "tests/openmc_wsl",
                    "carry_state": True})]
        study.schedule.update(t_start=0.0, t_end=2 * 86400.0, dt=86400.0)
        plan = g4compile.compile_study(study, spec())
        engine = next(iter(plan.engines.values()))
        into = {(c.src_port, c.dst_port) for c in plan.model.connections
                if c.dst == engine.name}
        self.assertIn(("heat_source@Fuel", "heat_source@Fuel"), into)


try:
    import openmc.data  # noqa: F401
    HAVE_OPENMC = True
except ImportError:
    HAVE_OPENMC = False


@unittest.skipUnless(HAVE_OPENMC, "OpenMC's Python API is not installed here")
class ABurnedFuelIsTransportedAsWhatCanBe(unittest.TestCase):
    """After one burn step the fuel holds every fission product the chain made.

    The library on this machine has neutron data for five nuclides and the
    chain has about a thousand, so the second transport of a carried burn was
    handed hydrogen-2 and stopped. OpenMC's own depletion leaves chain-only
    nuclides out of its transport; `transportable` is the same rule for every
    place this app builds a transport material from a burned inventory.
    """

    LIBRARY = """<?xml version='1.0' encoding='utf-8'?>
<cross_sections>
  <library materials="U235" path="U235.h5" type="neutron" />
  <library materials="U238" path="U238.h5" type="neutron" />
  <library materials="O16" path="O16.h5" type="neutron" />
  <library materials="c_H_in_H2O" path="c_H_in_H2O.h5" type="thermal" />
</cross_sections>
"""

    def setUp(self):
        folder = tempfile.mkdtemp()
        self.path = os.path.join(folder, "cross_sections.xml")
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write(self.LIBRARY)

    def test_only_the_neutron_libraries_count(self):
        """A thermal scattering table is not a nuclide that can be burned."""
        self.assertEqual(g4native.transportable(self.path),
                         {"U235", "U238", "O16"})

    def test_and_a_fission_product_with_no_data_is_left_out(self):
        keep = g4native.transportable(self.path)
        burned = {"U235": 1e-3, "U238": 2e-2, "O16": 4e-2, "H2": 1.7e-12,
                  "Xe135": 3e-9, "Cs137": 1e-7}
        self.assertEqual({n for n in burned if n in keep},
                         {"U235", "U238", "O16"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
