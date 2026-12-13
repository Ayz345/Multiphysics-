"""Start the helper (the model loop) on stdin/stdout:

    python -I -B desktop/assistant/helper_main.py --provider perfect --set <directives.json>

`-I` keeps this folder off sys.path, so it is put there here, explicitly.
"""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mphelper.__main__ import main  # noqa: E402

if __name__ == "__main__":
    main()
