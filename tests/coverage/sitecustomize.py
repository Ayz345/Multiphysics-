"""Stage 7, Gate's G1-B, measured before any use: which functions of the tree
a process runs. Active only when G4_COVERAGE_OUT names a folder; each process
writes one file there at exit. sys.monitoring's PY_START, disabled at each
code object after its first call, so a function costs one callback."""
import os
import sys

_OUT = os.environ.get("G4_COVERAGE_OUT")
_ROOT = os.environ.get("G4_COVERAGE_ROOT")
if _OUT and _ROOT and hasattr(sys, "monitoring"):
    import atexit
    import json

    _root = os.path.normcase(os.path.abspath(_ROOT))
    _seen = set()
    _mon = sys.monitoring
    _TOOL = 4

    def _start(code, offset):
        name = os.path.normcase(code.co_filename)
        if name.startswith(_root):
            _seen.add((os.path.relpath(code.co_filename, _ROOT),
                       code.co_qualname, code.co_firstlineno))
        return _mon.DISABLE

    try:
        _mon.use_tool_id(_TOOL, "g4coverage")
        _mon.register_callback(_TOOL, _mon.events.PY_START, _start)
        _mon.set_events(_TOOL, _mon.events.PY_START)
    except ValueError:
        pass

    def _write():
        os.makedirs(_OUT, exist_ok=True)
        path = os.path.join(_OUT, f"{os.getpid()}.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(sorted(_seen), handle)

    atexit.register(_write)
