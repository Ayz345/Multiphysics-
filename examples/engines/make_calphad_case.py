"""Write a CALPHAD connection against a database pycalphad already has.

The Al-Zn assessment used here belongs to NIMS and is not redistributed with
this app, so the connection points at the copy inside the installed pycalphad
rather than a file kept in this folder. Run it with the interpreter that has
pycalphad:

    .venv-engines/Scripts/python.exe examples/engines/make_calphad_case.py

Point `database` at your own .tdb to connect a real alloy system. Nothing here
is a calibrated materials model: it is a connection example.
"""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent


def bundled_database():
    import pycalphad
    path = Path(pycalphad.__file__).parent / "tests/databases/alzn_mey.tdb"
    if not path.is_file():
        raise SystemExit(f"no database at {path}; supply your own .tdb instead")
    return path


def main():
    database = bundled_database()
    connection = {
        "database": str(database),
        "where": ["Body"],
        "regions": {
            "Body": {
                # An alloy stated as mole fractions. Set follow_composition
                # instead to equilibrate whatever the body actually holds.
                "components": {"AL": 0.7, "ZN": 0.3},
                "phases": ["FCC_A1", "HCP_A3", "LIQUID"],
                "liquid_phases": ["LIQUID"],
                "phase": "FCC_A1",
                "pressure": 101325.0,
            }
        },
    }
    out = HERE / "calphad.json"
    out.write_text(json.dumps(connection, indent=2), encoding="utf-8")
    print(f"wrote {out}")
    print(f"database: {database}")
    print("Al-Zn assessment by Sabine an Mey, Z. Metallkd. 84 (1993) 451-455;")
    print("TDB by T. Abe, K. Hashimoto and Y. Sawada, NIMS. Not redistributed here.")


if __name__ == "__main__":
    sys.exit(main())
