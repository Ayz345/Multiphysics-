"""
The shipped studies that name external solvers, refined until they say what
their answer is worth.

    python tests/check_qualified_coupled.py

`check_qualified_studies.py` sweeps every shipped study file; this is the same
sweep over the ones that need OpenMC, preCICE and the rest, so the engine tier
can say which part of it is slow and skip it where those are not installed.
Run with no arguments, `check_qualified_studies.py` still covers every file.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import check_qualified_studies      # noqa: E402

if __name__ == "__main__":
    sys.exit(check_qualified_studies.main((), solvers=True))
