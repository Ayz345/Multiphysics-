"""App-to-executor configuration and boundary inputs reaching external solvers."""
import queue
import types
import unittest
from unittest.mock import patch

import g4compile
import g4domain
import g4gen
import g4interview
import g4molecule
import g4regions
import g4study


def body():
    config = g4gen.default_config()
    config['volumes'] = [{
        'name': 'Core', 'shape': 'box', 'mother': 'World', 'unit': 'cm',
        'params': {'half_x': 5, 'half_y': 5, 'half_z': 5},
        'pos': {'x': 0, 'y': 0, 'z': 0}, 'pos_unit': 'cm',
        'material': 'G4_WATER', 'sensitive': True}]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions['Core'].mixture = g4molecule.material('Light water').mixture()
    return spec


def engine_study(needed='heat_source'):
    study = g4study.Study('Boundary connection')
    study.schedule.update(t_end=1, dt=1)
    study.engine_uses.append(g4study.EngineUse(
        engine='fem', usage='per_step', produces=['temperature'],
        params={'needs': [needed], 'formulas': {'temperature': f'300 + {needed}'}}))
    return study


class BackendConnections(unittest.TestCase):
    def temperature(self, study):
        plan = g4compile.compile_study(study, body())
        self.assertTrue(plan.ready(), plan.problems)
        return plan.run().final('engine_fem_per_step.temperature@Core')

    def test_applied_load_reaches_engine_without_internal_consumer(self):
        study = engine_study()
        study.loads.append(g4study.Applied('heat_load', where=['Core'], value=25))
        self.assertAlmostEqual(self.temperature(study), 325)

    def test_answer_reaches_engine_including_explicit_zero(self):
        for value in (0, 12):
            with self.subTest(value=value):
                study = engine_study()
                study.open.append(g4study.Open(quantity='heat_source', where='Core', answer=value))
                self.assertAlmostEqual(self.temperature(study), 300 + value)

    def test_global_answer_has_no_region_suffix(self):
        study = engine_study('reactivity')
        study.open.append(g4study.Open(quantity='reactivity', where='*', answer=5))
        self.assertAlmostEqual(self.temperature(study), 305)

    def test_stated_method_reaches_engine(self):
        import g4catalog
        cap, method = next((c, m) for c in g4catalog.CAPABILITIES
                           for m in c.methods if m.backend in g4compile.STATED_BACKENDS
                           and 'dose_rate' in c.provides)
        study = engine_study('dose_rate')
        study.domains.append(g4study.Domain(cap.id, method.id, where=['Core'], params={'value': 7}))
        self.assertAlmostEqual(self.temperature(study), 307)

    def test_missing_or_nonfinite_input_blocks_run(self):
        study = engine_study()
        self.assertFalse(g4compile.compile_study(study, body()).ready())
        study.loads.append(g4study.Applied('heat_load', value=float('nan')))
        plan = g4compile.compile_study(study, body())
        self.assertFalse(plan.ready())
        self.assertIn('finite', ' '.join(plan.problems))

    def test_bad_wrapped_configuration_is_not_silently_omitted(self):
        study = g4study.Study('Bad stack')
        study.domains.append(g4study.Domain('heat', 'stack_1d', params={'nodes': 0}))
        plan = g4compile.compile_study(study, body())
        self.assertFalse(plan.ready())
        self.assertIn('heat.stack_1d in Core', ' '.join(plan.problems))

    def test_which_backend_solves_it_is_settable_on_the_page(self):
        """A bridge that offers a choice of solver offers it in the app.

        `meshfem` can write a CalculiX deck or solve in process with the app's
        own finite-element backend, and until stage 5's review that choice
        lived only inside the connection file. The dialog reads the choices
        from the adapter and writes the chosen one into the study's own
        settings, which override the file - the same way a held face does.
        No window is opened here: what is checked is the two ends, which is
        where it went wrong.
        """
        use = g4study.EngineUse(
            engine='meshfem', usage='per_step', produces=['temperature'],
            params={'config': 'examples/engines/meshfem.json'})
        offered = g4interview.UsageDialog._backends(use)
        self.assertEqual(sorted(offered), ['calculix', 'g4fem'])
        dialog = types.SimpleNamespace(
            params=dict(use.params),
            backend_var=types.SimpleNamespace(get=lambda: 'g4fem'),
            boundary_vars={},
            config_var=types.SimpleNamespace(get=lambda: ''),
            var=types.SimpleNamespace(get=lambda: 'per_step'),
            destroy=lambda: None,
            _read_boundaries=lambda: {})
        g4interview.UsageDialog._save(dialog)
        self.assertEqual(dialog.params['backend'], 'g4fem')
        # And the adapter takes it: the study's setting wins over the file's.
        import g4engine
        adapter = g4engine.make_adapter(
            'meshfem', 'check',
            {'config': 'examples/engines/meshfem.json', 'backend': 'g4fem'})
        self.assertEqual(adapter.backend(adapter.options()), 'g4fem')
        self.assertEqual(adapter.needed_executable(adapter.options()), '')

    def test_a_backend_nobody_wrote_is_refused_by_name(self):
        import g4engine
        adapter = g4engine.make_adapter(
            'meshfem', 'check',
            {'config': 'examples/engines/meshfem.json', 'backend': 'nastran'})
        usable, why = adapter.available()
        self.assertFalse(usable)
        self.assertIn('nastran', why)

    def test_run_dialog_preserves_runtime_through_executor(self):
        runtime = {'geant4_dir': 'selected-runtime', 'nested': {'value': 1}}
        plan = g4compile.compile_study(engine_study(), body(), runtime)
        runtime['nested']['value'] = 2
        dialog = types.SimpleNamespace(plan=plan, _queue=queue.Queue(), _cancelled=False)
        with patch('g4interview.g4studytypes.run_study', return_value='outcome') as run:
            g4interview.RunDialog._work(dialog)
        self.assertEqual(run.call_args.kwargs['runtime']['nested']['value'], 1)
        self.assertEqual(dialog._queue.get_nowait(), ('done', 'outcome'))


if __name__ == '__main__':
    unittest.main()
