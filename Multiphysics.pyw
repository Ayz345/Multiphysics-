#!/usr/bin/env python3
"""
Multiphysics.pyw - double-click launcher for Multiphysics (multiphysics.py).

What a launcher does - no console window, errors shown in a dialog and written
to error_log.txt - is in launcher.py, shared with Geant4Builder.pyw.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import launcher  # noqa: E402

if __name__ == "__main__":
    sys.exit(launcher.launch("multiphysics", "Multiphysics"))
