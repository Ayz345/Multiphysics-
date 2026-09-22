"""
g4placement.py - the bodies a geometry holds, as written and as placed.

Roadmap stage 6b. A study's geometry lists its volumes once, the way somebody
wrote them. Two kinds of reader want that list, and they want different things
of it:

    described(config)   the list as written - the list object itself, so an
                        editor's change (a body added, renamed, removed) is the
                        file's change. The Geometry page, the dialogs and the
                        drafts read this.
    volumes(config)     the bodies as placed - what is meshed, drawn, solved
                        and handed to a solver. Everything downstream of the
                        editors reads this.

Today the two are the same list: nothing yet describes a body once and places
it several times, so every body placed is a body written. They are kept apart
now, in their own commit, so that the day a volume can be repeated by a rule
the editors keep editing the one entry somebody wrote and everything else sees
every instance of it - and not one reader has to be found again then. A test
reads the source for any reader that goes around these two.

What is placed is read, never written into. Code that writes into the entries
- a copy's positions at a moment, the colours a preview draws, the materials a
transport run is given - reads `described`, of its own copy: once the placed
bodies are built from a rule, a write into one would be lost without a word.
A test reads the source for that too.

A geometry with no volume list reads as empty to both. An editor that adds the
first body makes the list (`config.setdefault("volumes", [])`), as it did.

Nothing here computes geometry. No imports beyond the standard library, so a
solver's worker, which runs without NumPy, can read a geometry the same way.
"""


def described(config):
    """The volume list as written: the list itself, or [] where there is none."""
    found = (config or {}).get("volumes")
    return [] if found is None else found


def volumes(config):
    """The bodies as placed. Until a body can be placed more than once, the
    volume list as written - the same list."""
    return described(config)
