"""Real OpenMC Python API verification, deliberately not a transport test."""
import json
from pathlib import Path
import runpy
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import openmc
import g4engine
import g4native


class StopBeforeTransport(Exception):
    pass


def main():
    runpy.run_path(str(ROOT / "examples/engines/make_openmc_case.py"))
    adapter = g4engine.make_adapter("openmc", "mc", {"config": str(ROOT / "examples/engines/openmc.json")})
    options = adapter.options()
    body = g4engine.RegionSnapshot("Body", 4.18879020478639e-6, .00376991118430775, .9, 350)
    request = g4engine.Request([("neutron_flux", "Body")], [body]).to_dict()
    with tempfile.TemporaryDirectory() as d:
        folder = Path(d)
        with patch.object(g4native, "run_command", side_effect=StopBeforeTransport):
            try:
                g4native.solve_openmc(request, options, folder)
            except StopBeforeTransport:
                pass
            else:
                raise AssertionError("test did not reach native transport invocation")
        updated = openmc.Model.from_model_xml(folder / "model.xml")
        material = updated.geometry.get_all_materials()[1]
        cell = updated.geometry.get_all_cells()[1]
        assert material.density_units == "g/cm3" and material.density == .9
        assert material.temperature == 350 and cell.temperature == 350
        assert set(material.get_nuclides()) == {"H1", "O16"}
        assert updated.settings.batches == 10 and updated.settings.run_mode == "fixed source"
        assert updated.tallies[0].scores == ["flux"]
    print(f"PASS: OpenMC {openmc.__version__} native XML roundtrip, material density, temperature, nuclides and tally API")
    print("NOT RUN: C++ transport. This check is the Python model/file API only; "
          "tests/check_openmc_transport.py and tests/check_openmc_criticality.py "
          "run the solver itself through a Linux runtime.")
    config = json.loads((ROOT / "examples/engines/openmc.json").read_text())
    config.update(runtime="docker", image="openmc/openmc:latest")
    (ROOT / "examples/engines/openmc_docker.json").write_text(json.dumps(config, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
