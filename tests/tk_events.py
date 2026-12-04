"""
Mouse events for a test, delivered without a window on the screen.

Tk delivers a generated mouse event (event_generate) only to a window that is
mapped, and no test maps a window on the project owner's desktop (rule 14 of the Frontend
brief; track S, review 1). So a test runs the widget's own binding for the
event instead, as Tk runs it: each Python command in the binding script is
called with the event's 19 fields, and a "break" stops the rest.

    fire(widget, "<ButtonPress-1>", x, y)

And a Toplevel that is never mapped is never laid out, nor told its size: give
it one with sized(window, "980x640") before reading where things are drawn.

What the no-window guard cannot see (Reviewer, track S round 2): a Toplevel
dialog whose master is withdrawn is MAPPED as soon as idle tasks run - the
Geant4 settings, the custom materials list and the material form, after
update_idletasks or update - without any deiconify for guard_wrap to catch. So
a test with a dialog up does not process events, or withdraws the dialog
first; and a GUI change is judged by the desktop watch (run_gui_guarded.py,
which asks Windows what became visible), not by the guard alone.
"""

import re

TYPES = {"ButtonPress": "4", "ButtonRelease": "5", "Motion": "6"}


def fire(widget, sequence, x=4, y=4):
    """Run `widget`'s binding for a mouse `sequence` at canvas point (x, y)."""
    script = widget.bind(sequence)
    commands = re.findall(r"\[(\S+) %#", script)
    assert commands, f"no {sequence} binding on {widget}: {script!r}"
    kind = ("Motion" if "Motion" in sequence else
            "ButtonRelease" if "Release" in sequence else "ButtonPress")
    button = "??" if kind == "Motion" else "1"
    state = "256" if kind == "Motion" else "0"          # button 1 held while it moves
    # %# %b %f %h %k %s %t %w %x %y %A %E %K %N %W %T %X %Y %D
    fields = ["0", button, "0", "0", "0", state, "0", "0", str(int(x)), str(int(y)),
              "", "0", "??", "0", str(widget), TYPES[kind], str(int(x)), str(int(y)), "0"]
    for command in commands:
        if widget.tk.call(command, *fields) == "break":
            break


def sized(window, geometry):
    """Lay a withdrawn Toplevel out at `geometry` ("WxH"): withdrawn, Tk takes
    the size but tells no child of it until a <Configure> reaches the window."""
    window.withdraw()
    window.geometry(geometry)
    window.update()
    window.event_generate("<Configure>")
    window.update()
