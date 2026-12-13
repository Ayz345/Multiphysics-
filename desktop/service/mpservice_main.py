"""Start the desktop service:

    python -I -B desktop/service/mpservice_main.py

`-I` keeps this folder off sys.path (it implies -P), so it is put there
here, explicitly; `-B` and `sys.dont_write_bytecode` keep bytecode out of
the physics core's folder.

On Windows this process only launches: the service proper runs in a child
whose stdout is stderr, the protocol pipe handed to it (mpservice/launch.py).
"""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mpservice.launch import start  # noqa: E402

if __name__ == "__main__":
    start()
