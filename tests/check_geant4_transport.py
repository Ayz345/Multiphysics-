"""Optional installed-Geant4 integration check; builds only in the given directory.

python tests/check_geant4_transport.py tests/transport_validation

This checks code generation, transport invocation, energy normalization and a
material-triggered rebuild. It is not an experimental validation benchmark.
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import g4compile
import g4domain
import g4engine
import g4field
import g4system
from test_domain_accuracy import specimen, coupled


def main(directory):
    spec = specimen()
    spec.config["project_name"] = "TransportVerification"
    spec.config["source"]["pos"] = {"x": 0, "y": 0, "z": 0}
    model = coupled([g4domain.HeatLumped()], spec)
    adapter = g4engine.Geant4Adapter("transport", {
        "workdir": os.path.abspath(directory), "events_per_step": 1000,
        "rate": 1e9, "particle": "e-", "energy_MeV": 1.0,
    })
    adapter.spec = spec
    adapter.runtime_config = spec.config
    usable, why = adapter.available()
    if not usable:
        raise g4system.SystemError(why)
    context = g4system.RunContext(log=lambda message: print(message, flush=True),
                                 workdir=os.path.abspath(directory))
    states = []
    for temperature in (293.15, 350.0):
        model.last_state[model.find("temperature", "Body")] = temperature
        snapshots = g4compile._live_snapshots(model, 0, {})
        request = g4engine.Request(
            [("dose_rate", "Body"), ("heat_source", "Body")], snapshots,
            geometry=spec.config, t0=0, t1=1)
        response = adapter.evaluate(request, context)
        problems = response.validate(request.wants)
        if problems:
            raise AssertionError(problems)
        power = response.get("heat_source", "Body")
        dose = response.get("dose_rate", "Body")
        mean_energy = power / 1e9 / g4field.MEV_JOULE
        if not .85 <= mean_energy <= 1.001:
            raise AssertionError(f"1 MeV electrons deposited {mean_energy} MeV/event")
        if not math.isclose(dose * snapshots[0].mass_kg, power, rel_tol=1e-12):
            raise AssertionError("dose-to-power normalization disagrees")
        states.append(adapter._block._built_state)
        print(f"Verified {temperature:g} K: {mean_energy:.10g} MeV/event, "
              f"{dose:.10g} Gy/s, {power:.10g} W", flush=True)
    if states[0] == states[1]:
        raise AssertionError("changing material temperature did not rebuild transport")
    adapter.finish(context)
    print("GEANT4 TRANSPORT VERIFIED", flush=True)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "tests/transport_validation")
