#!/usr/bin/env python3
"""
Geant4Builder.pyw - double-click launcher for Radiation Tools (app.py).

Kept under this name because existing shortcuts point at it. What a launcher
does - no console window, errors shown in a dialog and written to
error_log.txt - is in launcher.py, shared with Multiphysics.pyw.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import launcher  # noqa: E402

if __name__ == "__main__":
    sys.exit(launcher.launch("app", "Radiation Tools"))
