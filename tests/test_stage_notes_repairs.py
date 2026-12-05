"""Regression checks for the stages 1-6 correctness review."""
import math
import unittest
from test_local_composition import adiabatic, slab, model_of, enthalpy, MOLAR_CP
from g4mech import ContactElastic1D

class EnergyConservation(unittest.TestCase):
    def test_zero_reference_reaction_heat_still_conserves_enthalpy(self):
        plan = adiabatic(dh=0, nodes=2, t_end=20, dt=2)
        model = model_of(plan)
        before = enthalpy(model, model.initial_state(), dh=0)
        plan.run()
        after = enthalpy(model, model.last_state, dh=0)
        self.assertLess(abs(after-before)/abs(before), 1e-8)
        self.assertGreater(sum(model.cell_moles(model.last_state, 'Wall', i)[model.species.index('P')] for i in range(2)), 0.01)

    def test_closed_diffusion_conserves_sensible_energy(self):
        plan = slab(nodes=2, initial='1+2*x', transport={'diffusivity': 1e-6},
                    material={'conductivity_by_species': 'Water: 0.6, Ethanol: 0.17',
                              'heat_capacity_by_species': 'Water: 75.3, Ethanol: 112'},
                    t_end=100, dt=10)
        model = model_of(plan)
        reader = model.material_reader('Wall')
        base = model.span('temperature', 'Wall')[0]
        def energy(state):
            return math.fsum(reader.enthalpy_scale('Wall', i) *
                math.fsum(n*MOLAR_CP[s] for n,s in zip(model.cell_moles(state, 'Wall', i), model.species)) *
                (state[base+i]-298.15) for i in range(2))
        initial = model.initial_state()
        before = energy(initial)
        plan.run()
        self.assertLess(abs(energy(model.last_state)-before)/abs(before), 1e-7)
        self.assertGreater(max(abs(a-b) for a,b in zip(initial,model.last_state)), 1e-3)

class SphericalContact(unittest.TestCase):
    def test_solid_sphere_under_pressure_is_hydrostatic(self):
        mesh = {'centres': [0.0, 0.25, 0.75], 'faces': [0.0, 0.5, 1.0]}
        for stress in ContactElastic1D._lame('spherical', mesh, 1e6, True, 1.0):
            for principal in stress:
                self.assertAlmostEqual(principal, -1e6)



class CouplingAndRestart(unittest.TestCase):
    def test_a_reader_before_the_writer_observes_the_accepted_inventory(self):
        import g4engine as e
        import g4system
        from test_review_stage5 import Burner, Reader, REGION, port
        class CoupledBurner(Burner):
            def needs(self):
                return ['temperature']
        model = g4system.System('reader before writer')
        burner = e.EngineBlock('z_burner', CoupledBurner('z_burner'), 'per_step',
                               regions=[REGION], wants=[('heat_source', REGION)])
        reader = e.EngineBlock('a_reader', Reader('a_reader'), 'per_step',
                               regions=[REGION], wants=[('temperature', REGION)])
        reader.snapshot_at = lambda t,u: [e.RegionSnapshot(REGION, volume_m3=1, mass_kg=10)]
        model.add(reader)
        model.add(burner)
        model.connect('z_burner', port('heat_source'), 'a_reader', port('heat_source'))
        model.connect('a_reader', port('temperature'), 'z_burner', port('temperature'))
        model.solver.update(t_end=2, dt=1, coupling='picard', coupling_time='end',
                            coupling_tol=1e-8, coupling_iters=30)
        model.run()
        self.assertEqual(model.materials.composition(REGION)['atom_densities']['U235'], 98)
        self.assertEqual(reader.adapter.seen[-1]['nuclides']['U235'], 98)

    def test_precomputed_coefficients_survive_a_json_restart(self):
        import json
        from types import SimpleNamespace
        import g4engine as e
        import g4blocks
        import g4system
        class Coefficients(e.Adapter):
            def produces(self): return ['heat_source']
            def needs(self): return []
            def evaluate(self, request, ctx=None):
                return e.Response({k: 1 for k in request.wants}, coefficients={'gain': 2})
        class Accumulator(g4blocks.Integrator):
            def derivatives(self, t, y, u):
                return [self.sink.coefficients.get('gain', 0)]
        def build(end):
            model = g4system.System('precomputed coefficients')
            sink = SimpleNamespace(coefficients={})
            source = e.EngineBlock('source', Coefficients('source'), 'precompute',
                                   regions=['Core'], wants=[('heat_source','Core')])
            source.coefficient_sink = sink
            acc = Accumulator('acc')
            acc.sink = sink
            model.add(source)
            model.add(acc)
            model.connect('source', 'heat_source@Core', 'acc', 'in')
            model.solver.update(t_end=end, dt=1)
            return model
        whole = build(4).run().final('acc.out')
        record = json.loads(json.dumps(build(2).run().restart))
        resumed = build(4).run(resume=record).final('acc.out')
        self.assertAlmostEqual(whole, 8)
        self.assertAlmostEqual(resumed, whole)

    def test_restart_rejects_changed_cell_volumes(self):
        import json
        from unittest.mock import patch
        import test_local_composition as helper
        import g4system
        record = json.loads(json.dumps(slab(nodes=2, t_end=1, dt=1).run().restart))
        with patch.object(helper, 'SIDE', helper.SIDE*2):
            changed = slab(nodes=2, t_end=2, dt=1)
        with self.assertRaises(g4system.SystemError):
            changed.run(resume=record)

class LocalSources(unittest.TestCase):
    def test_internal_flow_cools_the_wall_in_either_domain_order(self):
        from test_review_stage6 import wall_study, use, film_of, hot_state
        import g4compile
        base = wall_study(power=0, nodes=6, stress=False)
        use(base.study, 'flow_network', 'resistance', ['Wall'], mass_flow=0.02)
        for reverse in (False, True):
            if reverse: base.study.domains.reverse()
            plan = g4compile.compile_study(base.study, base.spec)
            self.assertTrue(plan.wired(), plan.problems)
            model, film, region = film_of(plan)
            model.configure()
            y = hot_state(model)
            dy = model.derivatives(0, y, {})
            block, offset, count = model._owner[('temperature','Wall')]._blocks['Wall']
            loss = -sum(block.capacity_of(i,y[offset+i])*dy[offset+i] for i in range(count))
            out = model.outputs(0,y,{})
            self.assertGreater(loss, 1000)
            self.assertAlmostEqual(loss, out['interface_power@Wall'], places=6)

    def test_other_region_provider_does_not_hide_an_external_port(self):
        from test_review_stage6 import wall_study, use
        import g4compile
        plan = wall_study(nodes=2, stress=False)
        use(plan.study, 'flow_network', 'resistance', ['Elsewhere'], mass_flow=0.02)
        # Restrict an otherwise valid flow domain after compilation to model an
        # unrelated body without requiring a second thermal problem.
        use(plan.study, 'flow_network', 'resistance', ['Wall'], mass_flow=0.02)
        plan.study.domains.pop(-2)
        model = model_of(g4compile.compile_study(plan.study, plan.spec))
        flow = next(d for d in model.domains if d.ID == 'flow_network.resistance')
        flow.where = ['Elsewhere']
        self.assertFalse(model.supplies('mass_flow', 'Wall'))
        self.assertIn('mass_flow@Wall', model.input_names())


class TemperatureDependentEnthalpy(unittest.TestCase):
    def test_reaction_integrates_temperature_dependent_capacity(self):
        import g4compile
        plan = adiabatic(nodes=2, t_end=20, dt=2)
        next(d for d in plan.study.domains if d.capability == 'heat').params['cp_of_T'] = '4000*T/298.15'
        plan = g4compile.compile_study(plan.study, plan.spec)
        model = model_of(plan)
        reader = model.material_reader('Wall')
        block, base, count = model._owner[('temperature','Wall')]._blocks['Wall']
        def energy(y):
            total = 0
            for i in range(count):
                moles = model.cell_moles(y,'Wall',i)
                capacity = reader.enthalpy_scale('Wall',i)*sum(n*MOLAR_CP[s] for n,s in zip(moles,model.species))
                total += capacity * (4000/block.p('cp')) * (y[base+i]**2-298.15**2)/(2*298.15)
                total -= 120000*moles[model.species.index('P')]
            return total
        before = energy(model.initial_state())
        plan.run()
        self.assertLess(abs(energy(model.last_state)-before)/abs(before),1e-8)

class ContactConsistency(unittest.TestCase):
    def test_zero_gap_floor_uses_the_same_roughness_for_pressure(self):
        from test_contact import pellet, ROUGH
        model = model_of(pellet(compile_only=True))
        model.configure()
        contact = next(d for d in model.domains if d.ID == 'contact.elastic_1d')
        y = model.initial_state()
        zero = contact.pressure_at(model,y,'Fuel','Clad',ROUGH/2,0)
        explicit = contact.pressure_at(model,y,'Fuel','Clad',ROUGH/2,ROUGH)
        self.assertGreater(zero,0)
        self.assertEqual(zero,explicit)

    def test_contact_displacement_matches_the_compressed_cylinder(self):
        from test_contact import pellet, R_FUEL, E_FUEL, NU_FUEL
        model = model_of(pellet(compile_only=True, start=1300))
        model.configure()
        y = model.initial_state()
        contact = next(d for d in model.domains if d.ID == 'contact.elastic_1d')
        pressure = contact._live(model,y,'Fuel','Clad')[0]
        self.assertGreater(pressure,0)
        displacement = contact.displacement(model,y,'Fuel')
        self.assertAlmostEqual(displacement, -pressure*R_FUEL*(1-NU_FUEL)/E_FUEL, places=14)

    def test_restraint_and_gradient_share_one_combined_stress(self):
        from test_review_stage6 import wall_study, use, film_of, hot_state
        import g4compile
        plan = wall_study(nodes=4)
        use(plan.study, 'thermal_stress','constrained_1d',['Wall'],
            expansion=1.7e-5, youngs_modulus=193e9, poisson_ratio=0.3,
            stress_free_temperature=300, constraint=1, biaxial=True)
        model, _, region = film_of(g4compile.compile_study(plan.study,plan.spec))
        model.configure()
        y = hot_state(model)
        gradient = next(d for d in model.domains if d.ID == 'thermal_stress.gradient_1d')
        out = model.outputs(0,y,{})
        field = gradient._profile(model,0,y,{},region)
        expected = 193e9*1.7e-5*300/(1-0.3)
        self.assertAlmostEqual(out['stress_vm@Wall']/expected,1,places=12)
        self.assertAlmostEqual(max(field['von_mises'])/expected,1,places=12)

class OpenMCProfileDirection(unittest.TestCase):
    def test_outgoing_mesh_axis_cannot_be_relabelled(self):
        import sys
        from pathlib import Path
        from types import SimpleNamespace
        from unittest.mock import patch
        import numpy as np
        import g4native
        class RegularMesh:
            dimension = (8,1,1)
        class MeshFilter:
            mesh = RegularMesh()
        class Tally:
            filters = [MeshFilter()]
            def get_values(self, **kw): return np.ones(8)
        class StatePoint:
            run_mode = 'fixed source'
            def __init__(self, point): pass
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def get_tally(self, **kw): return Tally()
        fake = SimpleNamespace(RegularMesh=RegularMesh, MeshFilter=MeshFilter,
                               StatePoint=StatePoint)
        request = {'regions':[{'name':'Core','volume_m3':1}],
                   'wants':[{'quantity':'heat_source','region':'Core'}]}
        options = {'axis':'z','source_rate':1,
                   'regions':{'Core':{'profiles':{'heat_source':1}}}}
        with patch.dict(sys.modules, {'openmc':fake}), patch.object(g4native,'openmc_run',return_value='unused'):
            with self.assertRaisesRegex(ValueError, 'tally mesh runs along x'):
                g4native.solve_openmc(request, options, Path('.'))

class SavedStudiesReachTheUI(unittest.TestCase):
    def test_open_preserves_all_shipped_physics_and_invalidates_old_results(self):
        from pathlib import Path
        from types import SimpleNamespace
        from unittest.mock import patch
        import g4interview
        import g4study
        import g4compile
        app = SimpleNamespace(fonts=None, config_data={}, _log_write=lambda *args: None)
        flow = g4interview.SystemFlow(app, SimpleNamespace(spec=None))
        flow._render = lambda: None
        for path in sorted((Path(__file__).resolve().parents[1]/'studies').glob('*.json')):
            with self.subTest(study=path.name):
                expected = g4study.Study.load(str(path))
                flow._plan = object()
                flow.result = object()
                with patch.object(g4interview.filedialog,'askopenfilename',return_value=str(path)):
                    flow._open_study()
                self.assertIsNone(flow._plan)
                self.assertIsNone(flow.result)
                self.assertTrue(flow._resolved)
                self.assertEqual(flow.current,'review')
                def physics(study):
                    return [(d.capability,d.method,d.where,d.params) for d in study.domains]
                self.assertEqual(physics(flow.study),physics(expected))
                # Stage 5d: kept because a file stated it, by whichever door
                # it was read; the pin mark stays as the file wrote it, since
                # turning it on made every re-save a different file.
                self.assertTrue(all(d.kept() for d in flow.study.domains))
                self.assertEqual([d.pinned for d in flow.study.domains],
                                 [d.pinned for d in expected.domains])
                self.assertTrue(g4compile.compile_study(flow.study,flow.spec()).wired())

class GapReporting(unittest.TestCase):
    def test_both_sides_report_touching_when_the_contact_uses_roughness(self):
        from test_contact import pellet
        import g4compile
        plan = pellet(compile_only=True, start=1300)
        for domain in plan.study.domains:
            if domain.capability == 'heat':
                domain.params['gap_min_width'] = 0
        model = model_of(g4compile.compile_study(plan.study,plan.spec))
        model.configure()
        out = model.outputs(0, model.initial_state(), {})
        self.assertGreater(out['contact_pressure@Fuel'],0)
        self.assertEqual(out['gap_closed@Fuel'],1)
        self.assertEqual(out['gap_closed@Clad'],1)

if __name__ == '__main__':
    unittest.main()
