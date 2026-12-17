"""A part written as a STEP file, in a process of its own (started by the service's part.export):

    python -I -B desktop/service/mpcad_main.py <job.json>

OpenCASCADE's STEP writer prints its transfer statistics on stdout, which in the service is the protocol; here
stdout goes nowhere. The job names the core, the recipe, the file to write and where the result is said.
"""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mpservice.cadwrite import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
