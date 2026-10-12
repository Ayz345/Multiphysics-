"""
One kept worker request replayed through its engine's real solve, in the
worker's own Python, with each body's dict recording every key read of it
(stage 7b, M1a; run by tests/check_engine_body_reads.py). It imports g4native
from the repository and calls the bridge's SOLVE as g4native.main does, in a
copy of the request's folder.

    <worker python> replay_body_reads.py <repository root> <copied folder>/request.json

Writes body_reads.json beside the request: {"engine", "reads": {key: count},
"iterated": count, "errors": [...], "early_mesh_reads": [[what, where]]} -
the last, every read of a mesh read back off the wire before Mesh.from_dict
consumed it (gap 21's rule, stage 7b M2: `readmesh_spy.py`).
"""
import json
import sys
import time
import traceback

root, request_path = sys.argv[1], sys.argv[2]
sys.path.insert(0, root)
import g4native  # noqa: E402
import g4wire  # noqa: E402
from readmesh_spy import ReadMeshSpy  # noqa: E402

READS = {}
ITERATED = [0]


class Recording(dict):
    def _saw(self, key):
        if key != "name":
            READS[key] = READS.get(key, 0) + 1

    def __getitem__(self, key):
        self._saw(key)
        return dict.__getitem__(self, key)

    def get(self, key, default=None):
        self._saw(key)
        return dict.get(self, key, default)

    def __contains__(self, key):
        self._saw(key)
        return dict.__contains__(self, key)

    def setdefault(self, key, default=None):
        self._saw(key)
        return dict.setdefault(self, key, default)

    def pop(self, key, *default):
        self._saw(key)
        return dict.pop(self, key, *default)

    def __iter__(self):
        ITERATED[0] += 1
        return dict.__iter__(self)

    def keys(self):
        ITERATED[0] += 1
        return dict.keys(self)

    def items(self):
        ITERATED[0] += 1
        return dict.items(self)

    def values(self):
        ITERATED[0] += 1
        return dict.values(self)

    def copy(self):
        ITERATED[0] += 1
        return dict.copy(self)


from pathlib import Path  # noqa: E402
path = Path(request_path)
payload = json.loads(path.read_text(encoding="utf-8"))
errors = []
spy = ReadMeshSpy()
try:
    g4native._deadline = time.monotonic() + 3000
    bridge = g4native.NATIVE[payload["engine"]]
    with spy:
        request = g4wire.hydrate(payload["request"], path.parent, "the request")
        request["regions"] = [Recording(r) for r in request.get("regions", [])]
        result = bridge.SOLVE(request, payload["options"], path.parent)
    errors = list(result.get("errors") or [])
except Exception as error:
    errors = [f"{type(error).__name__}: {error}", traceback.format_exc()[-1500:]]
(path.parent / "body_reads.json").write_text(json.dumps(
    {"engine": payload["engine"], "reads": READS, "iterated": ITERATED[0], "errors": errors,
     "early_mesh_reads": [list(e) for e in spy.early]}),
    encoding="utf-8")
print("replayed", payload["engine"], sorted(READS), "iterated", ITERATED[0], "errors", len(errors))
