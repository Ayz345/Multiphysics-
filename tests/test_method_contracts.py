"""Method selection, persistent engine settings, and thermal-profile physics."""
import copy
import math
import unittest

import g4catalog as catalog
import g4compile
import g4domain
import g4study
from test_backend_connections import body


class MethodContracts(unittest.TestCase):
    def test_only_supported_explicit_engine_contracts_are_buildable(self):
        for method in ('geant4_live', 'geant4_table'):
            self.assertTrue(catalog.is_buildable('radiation_field', method))
        self.assertTrue(catalog.is_buildable('neutronics', 'monte_carlo'))
        for cap, method in [('chemistry', 'equilibrium'), ('shielding_dose', 'geant4_dose')]:
            self.assertFalse(catalog.is_buildable(cap, method))

    def test_adoption_uses_method_outputs(self):
        study = g4study.Study()
        cap = catalog.capability('neutronics')
        use = study._adopt_engine(cap.method('monte_carlo'), cap, 'test')
        self.assertNotIn('neutron_power', use.produces)
        self.assertEqual(set(use.produces), {'neutron_flux', 'k_eff', 'power_density'})

    def test_resolving_pinned_method_preserves_its_connection(self):
        spec = body()
        study = g4study.Study()
        study.domains = [g4study.Domain('radiation_field', 'geant4_live', ['Core'], pinned=True)]
        study.engine_uses = [g4study.EngineUse('geant4', params={'events': 1234, 'nested': {'x': 2}})]
        for _ in range(2):
            study.resolve(catalog.SystemView(spec))
            self.assertEqual(len(study.engine_uses), 1)
            self.assertEqual(study.engine_uses[0].params['events'], 1234)
            self.assertEqual(study.engine_uses[0].params['nested'], {'x': 2})
        restored = g4study.Study.from_dict(study.to_dict())
        restored.resolve(catalog.SystemView(spec))
        self.assertEqual(restored.engine_uses[0].params, study.engine_uses[0].params)

    def test_pinned_method_dependencies_are_resolved(self):
        study = g4study.Study()
        study.domains = [g4study.Domain('heat', 'lumped', ['Core'], pinned=True)]
        study.resolve(catalog.SystemView(body()))
        self.assertTrue(any(h.quantity == 'heat_source' for h in study.open))

    def test_closed_gas_method_is_not_offered_for_water(self):
        study = g4study.Study()
        candidates = study._candidates('temperature', 'Core', catalog.SystemView(body()))
        self.assertNotIn(('chemistry', 'cantera'), [(c.id, m.id) for c, m in candidates])

    def test_missing_engine_outputs_fail_compilation(self):
        study = g4study.Study()
        study.domains = [g4study.Domain('neutronics', 'monte_carlo', ['Core'])]
        study.engine_uses = [g4study.EngineUse('openmc', produces=['k_eff'], params={'formulas': {'k_eff': '1'}})]
        plan = g4compile.compile_study(study, body())
        self.assertFalse(plan.ready())
        self.assertIn('does not request', ' '.join(plan.problems))

    def test_post_result_cannot_drive_transient_heat(self):
        study = g4study.Study()
        study.domains = [g4study.Domain('heat', 'lumped', ['Core'])]
        study.engine_uses = [g4study.EngineUse('fem', usage='post', produces=['heat_source'],
                                             params={'formulas': {'heat_source': '100'}})]
        study.couplings = [g4study.Coupling(quantity='heat_source', source='engine:fem:post',
                                          target='domain:heat', where='Core')]
        plan = g4compile.compile_study(study, body())
        self.assertFalse(plan.ready())
        self.assertIn('only after the run', ' '.join(plan.problems))

    def test_depletion_cannot_restart_its_inventory_each_macro_step(self):
        study = g4study.Study()
        study.engine_uses = [g4study.EngineUse('openmc', produces=['activity'],
                                             params={'depletion': {'timesteps': [1]}})]
        plan = g4compile.compile_study(study, body())
        self.assertFalse(plan.ready())
        self.assertIn('must use post mode', ' '.join(plan.problems))

    def test_saved_transport_method_runs_with_exact_outputs(self):
        study = g4study.Study()
        study.schedule.update(t_end=1, dt=1)
        study.domains = [g4study.Domain('neutronics', 'monte_carlo', ['Core'], pinned=True)]
        cap = catalog.capability('neutronics')
        use = study._adopt_engine(cap.method('monte_carlo'), cap, 'test')
        # A deterministic contract fixture, not a Monte Carlo validation.
        use.params['formulas'] = {'neutron_flux': '3', 'k_eff': '1', 'power_density': '2'}
        restored = g4study.Study.from_dict(study.to_dict())
        plan = g4compile.compile_study(restored, body())
        self.assertTrue(plan.ready(), plan.problems)
        result = plan.run()
        self.assertEqual(result.final('engine_openmc_per_step.k_eff'), 1)
        self.assertEqual(result.final('engine_openmc_per_step.neutron_flux@Core'), 3)


class ThermalStack(unittest.TestCase):
    def plan(self, spec=None, params=None):
        study = g4study.Study()
        study.domains = [g4study.Domain('heat', 'stack_1d', ['Core'], params or {})]
        study.loads = [g4study.Applied('heat_load', ['Core'], 100)]
        study.schedule.update(t_end=10, dt=1)
        return g4compile.compile_study(study, spec or body())

    def test_gui_zero_boundaries_preserve_energy_and_volume(self):
        plan = self.plan(params={'nodes': 10, 'left_temperature': 0, 'right_temperature': 0})
        self.assertTrue(plan.ready(), plan.problems)
        domain = next(d for d in plan.coupled.domains if isinstance(d, g4domain.HeatStack1D))
        block, _, _ = domain._blocks['Core']
        region = plan.coupled.region('Core')
        self.assertAlmostEqual(block.p('length') * block.p('area'), region.volume_m3())
        # Heat capacity is per cell now that cells can differ in size, so the
        # body's capacity is their sum. Same claim, and it has to hold for a
        # pellet as well as for this slab.
        self.assertAlmostEqual(math.fsum(block._cell_c),
                               region.heat_capacity(region.temperature))
        self.assertAlmostEqual(math.fsum(block._volumes), region.volume_m3())
        expected = region.temperature + 1000 / region.heat_capacity(region.temperature)
        result = plan.run()
        self.assertAlmostEqual(result.final('model.temperature@Core'), expected, places=6)
        self.assertAlmostEqual(result.final('model.temperature_back@Core'), expected, places=6)

    def test_negative_face_temperature_fails(self):
        plan = self.plan(params={'left_temperature': -5})
        self.assertFalse(plan.ready())
        self.assertIn('nonnegative', ' '.join(plan.problems))

    def test_linear_profile_is_stationary_between_fixed_faces(self):
        plan = self.plan(params={'nodes': 10, 'left_temperature': 300, 'right_temperature': 400})
        self.assertTrue(plan.ready(), plan.problems)
        domain = next(d for d in plan.coupled.domains if isinstance(d, g4domain.HeatStack1D))
        block, _, _ = domain._blocks['Core']
        profile = [300 + 100 * (i + .5) / 10 for i in range(10)]
        rates = block.derivatives(0, profile, {'T_left': 300, 'T_right': 400, 'q_in': 0})
        self.assertLess(max(abs(rate) for rate in rates), 1e-10)

    def touching_boxes(self):
        spec = body()
        other = copy.deepcopy(spec.config['volumes'][0])
        other['name'] = 'Next'
        other['pos']['x'] = 10
        spec.config['volumes'].append(other)
        # Rebuild the spec so both bodies participate in geometry and matter.
        import g4regions
        pair = g4regions.SystemSpec.from_config(spec.config)
        for region in pair.regions.values():
            region.mixture = copy.deepcopy(spec.regions['Core'].mixture)
        return pair

    def test_two_boxes_that_meet_face_to_face_say_which_face_themselves(self):
        """Roadmap stage 6, the D3b handed over by stage 5d.

        This used to be refused: a box's slab has no direction in the model,
        and a stack recommended between touching boxes then asked for a contact
        face nothing stated - study 11 was refused one added goal away. The
        geometry does say which faces touch (`g4regions.touching_faces`), and a
        contact gives the slab its direction: along the axis it is on, from the
        minus face, the front, to the plus face. It is not guessed silently -
        the plan states the direction, since a held or a cooled end means a
        face of it.
        """
        pair = self.touching_boxes()
        plan = self.plan(pair)
        self.assertTrue(plan.ready(), plan.problems)
        # Core has the profile; Next, beside it on +x, is one temperature.
        domain = next(d for d in plan.coupled.domains
                      if isinstance(d, g4domain.HeatStack1D))
        last = len(domain._blocks['Core'][0]._centres) - 1
        self.assertGreater(last, 0)
        self.assertEqual(plan.coupled.contact_faces,
                         {('Core', 'Next'): last})           # Core's x+ face
        said = [line for line in plan.notes if 'profile runs along x' in line]
        self.assertEqual(len(said), 1, plan.notes)
        self.assertIn("Core's profile runs along x, from its x- face (the "
                      "front", said[0])
        # and seen from the other side, Core's x- face is its front
        mirrored = self.touching_boxes()
        mirrored.config['volumes'][1]['pos']['x'] = -10
        import g4regions
        flipped = g4regions.SystemSpec.from_config(mirrored.config)
        for region in flipped.regions.values():
            region.mixture = copy.deepcopy(pair.regions['Core'].mixture)
        self.assertEqual(self.plan(flipped).coupled.contact_faces,
                         {('Core', 'Next'): 0})
        view = catalog.SystemView(pair)
        self.assertFalse(catalog.applies('isolated_thermal_profile', view.region('Core'), view))

    def test_a_box_given_a_direction_is_as_long_as_it_is_along_it(self):
        """Stage 6, third review, K5.

        A box with no direction is an equivalent slab, volume over surface. A
        box whose contacts gave it one was still measured that way: study 11's
        2 x 2 x 1 cm cell stacked on z resisted heat four times too little,
        and a plate touched edge-on ten thousand times. With a direction, the
        profile is the box's own length along it and its own cross-section.
        """
        import g4regions
        for half, axis in (((1.0, 1.0, 0.5), 'z'), ((50.0, 50.0, 0.5), 'x'),
                           ((0.5, 0.5, 50.0), 'z')):
            pair = self.touching_boxes()
            k = 'xyz'.index(axis)
            for volume, shift in zip(pair.config['volumes'], (0.0, 2 * half[k])):
                volume['params'] = dict(zip(('half_x', 'half_y', 'half_z'), half))
                volume['pos'] = dict({'x': 0, 'y': 0, 'z': 0}, **{axis: shift})
                volume['unit'] = volume['pos_unit'] = 'cm'
            spec = g4regions.SystemSpec.from_config(pair.config)
            for region in spec.regions.values():
                region.mixture = copy.deepcopy(pair.regions['Core'].mixture)
            plan = self.plan(spec)
            self.assertTrue(plan.ready(), plan.problems)
            domain = next(d for d in plan.coupled.domains
                          if isinstance(d, g4domain.HeatStack1D))
            block = domain._blocks['Core'][0]
            length = 2 * half[k] * 1e-2
            across = 1.0
            for j in range(3):
                if j != k:
                    across *= 2 * half[j] * 1e-2
            self.assertAlmostEqual(block.p('length'), length, delta=1e-12)
            self.assertAlmostEqual(block.p('area'), across, delta=1e-12 * across + 1e-15)
            said = [n for n in plan.notes if f'profile runs along {axis}' in n]
            self.assertEqual(len(said), 1, plan.notes)
            self.assertIn(f"the box's own {length:.6g} m long", said[0])

    def test_a_stated_length_wins_and_the_plan_says_that_one(self):
        """Stage 6, fourth review, L1: a stated `length` or `area` overrides,
        as it always did - and the plan went on saying "the box's own 0.1 m
        long", which the block then was not."""
        for stated, word in (({'length': 0.5}, 'length 0.5 m'),
                             ({'area': 2.0}, 'area 2.0 m2')):
            plan = self.plan(self.touching_boxes(), params=stated)
            self.assertTrue(plan.ready(), plan.problems)
            domain = next(d for d in plan.coupled.domains
                          if isinstance(d, g4domain.HeatStack1D))
            block = domain._blocks['Core'][0]
            for knob, value in stated.items():
                self.assertAlmostEqual(block.p(knob), value)
            said = [n for n in plan.notes if 'profile runs along x' in n]
            self.assertEqual(len(said), 1, plan.notes)
            self.assertNotIn("the box's own", said[0])
            self.assertIn('as stated instead', said[0])
            self.assertIn(word, said[0])
            self.assertIn('The box is 0.1 m long on that axis', said[0])
        # and with nothing stated, the sentence it had
        plain = self.plan(self.touching_boxes())
        said = [n for n in plain.notes if 'profile runs along x' in n]
        self.assertIn("the box's own 0.1 m long", said[0])

    def test_a_box_that_touches_nothing_is_the_slab_it_always_was(self):
        """No contact, no direction: volume over surface, as before."""
        plan = self.plan(body())
        domain = next(d for d in plan.coupled.domains
                      if isinstance(d, g4domain.HeatStack1D))
        block = domain._blocks['Core'][0]
        region = plan.coupled.spec.region('Core') if hasattr(
            plan.coupled.spec, 'region') else None
        self.assertEqual(getattr(domain, '_along', {}), {})
        if region is not None:
            self.assertAlmostEqual(
                block.p('length'), 2.0 * g4domain.characteristic_length(region),
                delta=1e-12)

    def test_a_box_touched_on_two_axes_still_has_to_be_told(self):
        """A profile along one line cannot say where the second one's heat
        comes in, so that is refused as it always was, and says why."""
        pair = self.touching_boxes()
        above = copy.deepcopy(pair.config['volumes'][0])
        above['name'] = 'Above'
        above['pos'] = dict(above['pos'], z=10)
        pair.config['volumes'].append(above)
        import g4regions
        three = g4regions.SystemSpec.from_config(pair.config)
        for region in three.regions.values():
            region.mixture = copy.deepcopy(pair.regions['Core'].mixture)
        plan = self.plan(three)
        self.assertFalse(plan.ready())
        complaint = ' '.join(plan.problems)
        self.assertIn('which face of Core', complaint)
        self.assertIn('more than one axis', complaint)
        self.assertIn('contact_face', complaint)

    def test_which_faces_of_two_boxes_touch(self):
        import g4regions
        def box(name, x=0, y=0, z=0, half=5.0):
            return {'name': name, 'shape': 'box', 'unit': 'cm', 'mother': 'World',
                    'params': {'half_x': half, 'half_y': half, 'half_z': half},
                    'pos': {'x': x, 'y': y, 'z': z}, 'pos_unit': 'cm'}
        a = box('A')
        for other, wanted in ((box('B', x=10), ('x+', 'x-')),
                              (box('B', x=-10), ('x-', 'x+')),
                              (box('B', y=10), ('y+', 'y-')),
                              (box('B', z=-10), ('z-', 'z+')),
                              (box('B', x=10, y=3), ('x+', 'x-')),
                              (box('B', x=10.001), None),      # a gap
                              (box('B', x=10, y=10), None),    # an edge, no face
                              (box('B', x=4), None)):          # overlapping
            by_name = {'A': a, 'B': other}
            self.assertEqual(g4regions.touching_faces(a, other, by_name), wanted)
            back = g4regions.touching_faces(other, a, by_name)
            self.assertEqual(back, wanted and wanted[::-1])
        tube = dict(box('T', x=10), shape='tube',
                    params={'rmax': 5.0, 'half_z': 5.0})
        self.assertIsNone(g4regions.touching_faces(a, tube, {'A': a, 'T': tube}))

    def test_naming_the_face_is_what_makes_it_run(self):
        pair = self.touching_boxes()
        plan = self.plan(pair, params={'nodes': 6, 'contact_face': 'back'})
        self.assertTrue(plan.ready(), plan.problems)
        result = plan.run()
        self.assertTrue(result.t)


class AdvertisedQuantities(unittest.TestCase):
    """A capability may not advertise what none of its methods produces.

    `providers_of` uses a method's registered `provides` where it has one and
    falls back to the capability's own list otherwise. The fallback is there
    for capabilities nothing has registered against yet. Where backends *have*
    registered and none of them produces the quantity, the fallback hands the
    resolver a method that cannot answer the goal - so the study resolves,
    compiles, runs, and the quantity the user asked about is simply not among
    the recorded signals. Nothing fails; there is just no answer.

    This is invariant 5 - asked, never declared - applied to `provides`.
    `register_backend` merges what a backend produces into the capability, and
    a merge is a union: it can add a truth but it cannot retract a stale claim.
    """

    def test_no_capability_advertises_what_nothing_produces(self):
        catalog._ensure_registered()
        stale = {}
        for cap in catalog.CAPABILITIES:
            if not any(method.provides for method in cap.methods):
                continue          # nothing registered; the loose list is all there is
            produced = set()
            for method in cap.methods:
                produced.update(method.provides)
            missing = sorted(set(cap.provides) - produced)
            if missing:
                stale[cap.id] = (missing, sorted(produced))
        self.assertEqual(
            stale, {},
            "these capabilities advertise a quantity no method of theirs "
            "produces, so a goal asking for it resolves to a method that "
            "cannot answer it: "
            + "; ".join(
                "%s advertises %s but its methods produce %s"
                % (cap_id, ", ".join(missing), ", ".join(produced))
                for cap_id, (missing, produced) in sorted(stale.items())))


if __name__ == '__main__':
    unittest.main()
