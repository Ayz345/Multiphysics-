"""Run worker launcher (started by the service's run.start, detached):

    python -I -B desktop/service/mpworker_main.py <run folder>
"""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mpservice.worker import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
