#!/usr/bin/env python3
"""
Geant4Builder.pyw - double-click launcher.

The .pyw extension makes Windows run this with pythonw.exe, which starts the
GUI with no black console window behind it. On Linux/macOS you can run it the
same way as app.py.

Because there's no console, an unhandled error would otherwise vanish silently -
so anything that goes wrong is shown in a dialog and written to a log file next
to this script.
"""

import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def _report(exc_text):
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
            "Geant4 Project Builder - startup error",
            f"{exc_text.strip().splitlines()[-1]}\n\n"
            f"Full details written to:\n{log_path}")
        root.destroy()
    except Exception:
        print(exc_text, file=sys.stderr)


def main():
    try:
        import app
    except ImportError:
        _report(
            "Could not import app.py.\n\n"
            "Make sure app.py, g4gen.py and g4build.py are all in the same "
            "folder as this launcher.\n\n" + traceback.format_exc())
        return 1
    except Exception:
        _report(traceback.format_exc())
        return 1

    try:
        app.main()
    except Exception:
        _report(traceback.format_exc())
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
