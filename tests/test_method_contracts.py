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

    def test_a_box_contact_must_say_which_face_it_touches(self):
        """Two boxes: nothing in the model says which end of either they meet.

        A profile has two faces and heat crossing into the wrong one enters at
        the far side of the body, so this is refused rather than guessed. A
        nested pair answers it from geometry; a box cannot.
        """
        pair = self.touching_boxes()
        plan = self.plan(pair)
        self.assertFalse(plan.ready())
        complaint = ' '.join(plan.problems)
        self.assertIn('which face', complaint)
        self.assertIn('contact_face', complaint)
        view = catalog.SystemView(pair)
        self.assertFalse(catalog.applies('isolated_thermal_profile', view.region('Core'), view))
        pair.conduction = False
        self.assertTrue(self.plan(pair).ready())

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
