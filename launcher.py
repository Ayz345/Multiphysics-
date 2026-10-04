"""
launcher.py - what both double-click launchers do (Geant4Builder.pyw opens
Radiation Tools, Multiphysics.pyw opens Multiphysics).

The .pyw extension makes Windows run a launcher with pythonw.exe, which starts
the GUI with no black console window behind it. Because there's no console, an
unhandled error would otherwise vanish silently - so anything that goes wrong
is shown in a dialog and written to a log file next to this script.

Standard library only, so it can still report when a program's own modules
fail to import.
"""

import importlib
import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))


def _report(exc_text, title):
    """Show the error in a dialog (best effort) and always write it to a file."""
    log_path = os.path.join(HERE, "error_log.txt")
    try:
        with open(log_path, "w", encoding="utf-8") as f:
            f.write(exc_text)
    except OSError:
        log_path = "(could not write log file)"

    try:
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(
            f"{title} - startup error",
            f"{exc_text.strip().splitlines()[-1]}\n\n"
            f"Full details written to:\n{log_path}")
        root.destroy()
    except Exception:
        print(exc_text, file=sys.stderr)


def launch(module_name, title):
    """Import a program's module and run its main(); 0 on a clean exit."""
    try:
        program = importlib.import_module(module_name)
    except ImportError:
        _report(
            f"Could not import {module_name}.py.\n\n"
            f"Make sure {module_name}.py and the g4*.py files that come with it are "
            "all in the same folder as this launcher.\n\n" + traceback.format_exc(), title)
        return 1
    except Exception:
        _report(traceback.format_exc(), title)
        return 1

    try:
        program.main()
    except Exception:
        _report(traceback.format_exc(), title)
        return 1
    return 0
