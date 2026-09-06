"""Manual real-model exercise for a many-body boiling-water reactor.

This is intentionally outside run_all.py: it needs Ollama and is an evaluation,
not a deterministic regression. Run from the project root with

    python tests/manual_complex_autofill.py
"""

import copy
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import g4autofill
import g4gen
import g4llm
import g4molecule
import g4regions
import g4study


def _tube(name, rmin, rmax, half_z, material, mother="World"):
    return {
        "name": name, "shape": "tube",
        "params": {"rmin": rmin, "rmax": rmax, "half_z": half_z},
        "unit": "cm", "material": material, "mother": mother,
        "pos": {"x": 0.0, "y": 0.0, "z": 0.0}, "pos_unit": "cm",
        "color": "0.5 0.5 0.5 0.4", "sensitive": False,
    }


def reactor():
    config = g4gen.default_config()
    config["volumes"] = [
        _tube("Core_Fuel", 0, 180, 190, "G4_UO2"),
        _tube("Moderator", 180, 220, 210, "G4_WATER"),
        _tube("Control_Rods", 0, 25, 180, "G4_B"),
        _tube("Core_Shroud", 220, 230, 240, "G4_STAINLESS-STEEL"),
        _tube("Downcomer", 230, 285, 300, "G4_WATER"),
        _tube("RPV", 285, 305, 360, "G4_STAINLESS-STEEL"),
        _tube("Steam_Dome", 0, 270, 80, "G4_WATER"),
        _tube("Recirculation_Loop", 310, 325, 160, "G4_WATER"),
        _tube("ECCS", 330, 345, 160, "G4_WATER"),
        _tube("Drywell", 350, 500, 500, "G4_AIR"),
        _tube("Suppression_Pool", 500, 620, 180, "G4_WATER"),
        _tube("Biological_Shield", 620, 780, 520, "G4_CONCRETE"),
        _tube("Turbine", 800, 900, 150, "G4_Fe"),
        _tube("Condenser", 920, 1000, 120, "G4_WATER"),
        _tube("Feedwater", 1020, 1040, 160, "G4_WATER"),
        _tube("Spent_Fuel_Pool", 1060, 1180, 220, "G4_WATER"),
    ]
    spec = g4regions.SystemSpec.from_config(config)
    fills = {
        "Core_Fuel": "Uranium dioxide (4.95% enriched)",
        "Moderator": "Water", "Control_Rods": "Boron carbide",
        "Core_Shroud": "Iron", "Downcomer": "Water", "RPV": "Iron",
        "Steam_Dome": "Water", "Recirculation_Loop": "Water",
        "ECCS": "Water", "Drywell": "Air (as N2)",
        "Suppression_Pool": "Water", "Biological_Shield": "Silica",
        "Turbine": "Iron", "Condenser": "Water", "Feedwater": "Water",
        "Spent_Fuel_Pool": "Water",
    }
    for name, material in fills.items():
        spec.regions[name].mixture = g4molecule.Mixture([(material, 1.0)])
    for name in ("Core_Fuel", "Moderator", "Core_Shroud", "Downcomer",
                 "RPV", "Steam_Dome", "Recirculation_Loop"):
        spec.regions[name].temperature = 560.0
    spec.regions["Core_Fuel"].temperature = 900.0
    spec.regions["Core_Fuel"].damage = True
    spec.regions["RPV"].damage = True
    spec.regions["RPV"].notes = "reactor pressure vessel wall"
    spec.regions["Steam_Dome"].notes = "two-phase separator and steam space"
    spec.regions["ECCS"].notes = "emergency core cooling injection"
    return spec


CASES = {
    "scram": (
        "At a rated thermal power of 3 GW with a neutron generation time of "
        "40 microseconds, run a full-power control-rod withdrawal transient "
        "followed by a "
        "scram at 1.2 seconds, show neutron power in Core_Fuel, peak fuel "
        "temperature in Core_Fuel, moderator void fraction in Moderator, and "
        "whether the trip actuates. Run for 60 seconds. This is safety work."),
    "station_blackout": (
        "For a station blackout, recirculation flow coasts down and ECCS starts "
        "after 30 seconds. Over the first two hours, find peak RPV pressure, "
        "peak Core_Fuel temperature, steam void fraction, suppression-pool "
        "temperature, and whether any trip threshold is crossed. Use design "
        "quality numbers. The decay heat is 18 MW at the start."),
    "lifetime": (
        "Over forty years at a fast neutron flux of 1e14 n/cm2/s, determine RPV "
        "embrittlement and transition-temperature shift, wall thinning, Core_" 
        "Shroud fatigue usage, and spent-fuel activity. This is a licensing "
        "study. Do not simulate startup or prompt reactor kinetics."),
}


def main():
    spec = reactor()
    before = copy.deepcopy(spec.to_dict())
    settings = g4llm.load_settings()
    settings.provider = "ollama"
    settings.base_url = "http://127.0.0.1:11434"
    settings.model = settings.model or "qwen2.5:7b-instruct"
    settings.timeout = max(settings.timeout, 600)
    client = g4llm.Client(settings)
    print(client.check()[1])

    wanted = set(sys.argv[1:])
    cases = {name: request for name, request in CASES.items()
             if not wanted or name in wanted}
    for name, request in cases.items():
        print("\n" + "=" * 78)
        print(name.upper())
        print(request)
        draft = g4autofill.Planner(client, spec, log=lambda x: print("  " + x)).run(request)
        for heading, lines in draft.describe():
            print("\n" + heading)
            for line in lines:
                print("  " + line)
        study = g4study.Study()
        g4autofill.apply(draft, study, spec=spec)
        study.resolve(g4autofill.g4catalog.SystemView(spec))
        print("\nRESULT: %d goals, %d domains, %d open (%d blocking)" % (
            len(study.goals), len(study.domains), len(study.open),
            sum(1 for hole in study.open if hole.blocking and not hole.answered())))
        for domain in study.domains:
            key = f"{domain.capability}/{domain.method}"
            stated = draft.method_params.get(key)
            if stated:
                print("STATED SETTINGS LANDED:", key, stated,
                      all(domain.params.get(k) == v for k, v in stated.items()))
        print("GEOMETRY UNTOUCHED:", spec.to_dict() == before)


if __name__ == "__main__":
    main()
