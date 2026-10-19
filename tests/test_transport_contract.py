"""Transport protocol, material-generation and failure semantics without Geant4."""
import copy
import os
import subprocess
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import g4compile
import g4domain
import g4engine as e
import g4field as f
import g4gen
import g4system as s
from test_domain_accuracy import specimen, coupled


def setup_field():
    spec = specimen()
    model = coupled([g4domain.HeatLumped()], spec)
    snapshots = g4compile._live_snapshots(model, 0, {})
    field = f.Geant4Field("field", {"events_per_step": 10, "rate": 1e9})
    field.spec = spec
    field.configure()
    field.set_transport_state(spec.config, snapshots)
    return field, snapshots


class TransportContract(unittest.TestCase):
    def test_adapter_supplies_beam_defaults_and_all_outputs(self):
        field, snapshots = setup_field()
        adapter = e.Geant4Adapter("transport")
        adapter._block = field
        with patch.object(field, "advance", return_value={
                "ok": 1, "dose_Body": 2, "niel_Body": .1, "power_Body": 2}) as advance:
            result = adapter.evaluate(e.Request([], snapshots, field.spec.config))
        self.assertEqual(result.errors, [])
        self.assertEqual(advance.call_args.args[2]["beam_on"], 1)
        self.assertEqual(result.values, {("dose_rate", "Body"): 2,
                                       ("niel_rate", "Body"): .1,
                                       ("heat_source", "Body"): 2})

    def test_adapter_rejects_failed_transport_flag(self):
        field, snapshots = setup_field()
        adapter = e.Geant4Adapter("transport")
        adapter._block = field
        with patch.object(field, "advance", return_value={"ok": 0}):
            result = adapter.evaluate(e.Request([], snapshots))
        self.assertTrue(result.errors)

    def test_missing_required_output_fails(self):
        class Missing(e.Adapter):
            def evaluate(self, request, ctx=None):
                return e.Response()
        model = s.System()
        model.add(e.EngineBlock("missing", Missing("missing"), wants=[("k_eff", None)]))
        with self.assertRaisesRegex(s.SystemError, "missing required output k_eff"):
            model.run(t_end=1)

    def test_nonfinite_or_nonnumeric_response_fails(self):
        for value in [float("nan"), float("inf"), "bad", True]:
            self.assertTrue(e.Response({("k_eff", None): value}).validate())
            self.assertTrue(e.Response(coefficients={"beta": [value]}).validate())
        self.assertEqual(e.Response(coefficients={"beta": [.01], "generation_time": 1e-5}).validate(), [])

    def test_unknown_protocol_fails(self):
        self.assertTrue(e.Response.from_dict({"protocol": "wrong"}).errors)

    def test_parser_distinguishes_measured_zero_from_invalid_deposit(self):
        self.assertEqual(f.parse_volume_edep("    VOL Body : 0"), ({"Body": 0}, []))
        for bad in ("nan", "inf", "-1", "1.2oops"):
            self.assertTrue(f.parse_volume_edep("    VOL Body : " + bad)[1])

    def test_deposition_normalization(self):
        field, _ = setup_field()
        values = field._derive(1e9, {"per_volume": {"Body": 20}, "events": 10})
        expected = 2 * f.MEV_JOULE * 1e9
        self.assertAlmostEqual(values["power_Body"], expected)
        self.assertAlmostEqual(values["dose_Body"], expected)
        self.assertAlmostEqual(values["total_power"], expected)

    def test_off_beam_is_valid_zero_without_external_run(self):
        field, _ = setup_field()
        with patch.object(field, "_prepare", side_effect=AssertionError("must not build")):
            self.assertEqual(field.advance(0, 1, {"beam_on": 0}, None)["dose_Body"], 0)
            self.assertEqual(field.advance(0, 1, {"rate": 0}, None)["ok"], 1)

    def test_material_uses_current_temperature_density_and_fractions(self):
        field, snapshots = setup_field()
        snapshots[0].temperature = 650
        snapshots[0].density = .4
        snapshots[0].elements = {"H": .2, "O": .8}
        config = field._transport_config()
        material = config["custom_materials"][-1]
        self.assertEqual(material["temperature"], 650)
        self.assertEqual(material["density"], .4)
        self.assertEqual([x["mass_fraction"] for x in material["elements"]], [.2, .8])
        generated = "\n".join(g4gen._gen_custom_material_code(config))
        self.assertIn("650.0*kelvin", generated)
        self.assertIn("kStateLiquid", generated)
        self.assertIn("0.4*g/cm3", generated)

    def test_generated_scoring_includes_zero_hit_volumes(self):
        field, _ = setup_field()
        code = g4gen._gen_run_action_cc(field._transport_config())
        self.assertIn('fVolumeEdep["Body"] = 0.', code)
        self.assertIn("setprecision(17)", code)

    def test_cache_identity_changes_for_physics_geometry_and_material(self):
        field, snapshots = setup_field()
        first = field._transport_key(field._transport_config())
        snapshots[0].temperature += 1
        self.assertNotEqual(first, field._transport_key(field._transport_config()))
        config = field._transport_config()
        next_key = field._transport_key(config)
        config["volumes"][0]["params"]["half_z"] *= 2
        self.assertNotEqual(next_key, field._transport_key(config))
        with tempfile.TemporaryDirectory() as directory:
            mesh = os.path.join(directory, "surface.stl")
            config["volumes"][0].update(shape="mesh", params={"file": mesh})
            with open(mesh, "wb") as stream:
                stream.write(b"first mesh")
            first = field._transport_key(config)
            with open(mesh, "wb") as stream:
                stream.write(b"edited mesh")
            self.assertNotEqual(first, field._transport_key(config))

    def test_transport_failure_does_not_become_zero_heat(self):
        outputs = [
            SimpleNamespace(returncode=1, stdout="", stderr="transport failed"),
            SimpleNamespace(returncode=0, stdout="Events simulated : 10", stderr=""),
            SimpleNamespace(returncode=0, stdout="Events simulated : 9\n    VOL Body : 1", stderr=""),
            SimpleNamespace(returncode=0, stdout="Events simulated : 10\n    VOL Other : 1", stderr=""),
        ]
        for output in outputs:
            field, _ = setup_field()
            with patch.object(field, "_prepare", return_value="unused.exe"), \
                 patch.object(field, "_macro", return_value="unused.mac"), \
                 patch("g4field.g4build.build_environment", return_value={}), \
                 patch("g4field.subprocess.run", return_value=output):
                with self.assertRaises(s.SystemError):
                    field.advance(0, 1, {}, None)


def two_bodies(shell_holds_matter=True):
    """A uranium Core inside an iron Shell (or a Shell with no mixture), each volume configured G4_WATER, in a
    Geant4Field with that spec (stage 8, M2-14c)."""
    import g4molecule
    import g4regions
    config = g4gen.default_config()
    config["volumes"] = [
        {"name": name, "shape": "sphere", "mother": "World", "unit": "cm", "params": params,
         "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm", "material": "G4_WATER", "sensitive": True}
        for name, params in (("Core", {"rmin": 0.0, "rmax": 5.0}), ("Shell", {"rmin": 5.0, "rmax": 6.0}))]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions["Core"].mixture = g4molecule.Mixture([(g4molecule.lookup("U"), 1)], density=18.74)
    spec.regions["Shell"].mixture = (g4molecule.Mixture([(g4molecule.lookup("Fe"), 1)], density=7.8)
                                     if shell_holds_matter else None)
    field = f.Geant4Field("field", {})
    field.spec = spec
    return field, spec, config


def handing(field, spec, config, names):
    field.set_transport_state({"volumes": config["volumes"]},
                              [e.RegionSnapshot.from_region(spec.regions[name]) for name in names])
    return field._transport_config()


class EveryBodyWithMatterIsHandedOrRefused(unittest.TestCase):
    """M2-14c (Gate 23:04): a volume whose body holds matter in the study and that the transport was handed no
    snapshot for is refused by name - never filled, silently, with its configured material. On ddd71e8 the Shell,
    iron in the study, was transported as G4_WATER. A body with no mixture keeps its configured material, as a shield
    still shields (g4field's _transport_config)."""

    def test_a_body_with_a_mixture_left_out_is_refused_by_name(self):
        with self.assertRaises(s.SystemError) as refused:
            handing(*two_bodies(), ["Core"])
        self.assertEqual(str(refused.exception),
                         "Shell holds matter in the study, and the transport was handed no body for it, so its volume "
                         "would be filled with its configured material (G4_WATER). Hand every body that holds matter "
                         "(stage 8, M2-14c).")

    def test_a_body_without_a_mixture_keeps_its_configured_material(self):
        config = handing(*two_bodies(shell_holds_matter=False), ["Core"])
        self.assertEqual({v["name"]: v["material"] for v in config["volumes"]},
                         {"Core": "mix_Core", "Shell": "G4_WATER"})

    def test_both_handed_each_at_its_own_density(self):
        config = handing(*two_bodies(), ["Core", "Shell"])
        self.assertEqual({v["name"]: v["material"] for v in config["volumes"]},
                         {"Core": "mix_Core", "Shell": "mix_Shell"})
        self.assertEqual({m["name"]: m["density"] for m in config["custom_materials"]},
                         {"mix_Core": 18.74, "mix_Shell": 7.8})


if __name__ == "__main__":
    unittest.main()
