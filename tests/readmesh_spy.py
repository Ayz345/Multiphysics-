"""
Gap 21's rule, watched (stage 7b, M2; Gate's ruling of 11 October 2026): no
code reads a mesh read back off the wire - a `g4wire.ReadMesh` - before
`g4meshfield.Mesh.from_dict` consumes it.

Why a rule and not a structure: a point moved inside a read-back mesh's own
list is not seen by its verdict key (M1b's review 14), and closing that in
g4wire - the lists as tuples - costs more per read than the key saves (M2's
step 0, gap21_cost.json). So the read-back mesh goes straight to `from_dict`,
which builds the immutable Mesh, and this spy is what holds every reader to it.

    with ReadMeshSpy() as spy:
        ... read things off the wire ...
    spy.early     # [(what was asked, where)] - reads before from_dict, by any code

Every way of reading a dict is watched: an item, `get`, `in`, its length, its
keys, values or items, iterating it, copying it, comparing it. A read inside
`Mesh.from_dict` (and what it calls) is its consumption; one made by g4wire
while it builds the mesh is the maker's; one made after the mesh was consumed
is of a mesh nobody will read again through the key. Anything else is early.
"""
import os
import sys

import g4meshfield
import g4wire

WATCHED = ("__getitem__", "get", "keys", "values", "items", "__iter__",
           "__contains__", "__len__", "copy", "keyed", "__eq__", "__ne__")
HERE = os.path.abspath(__file__)
MAKER = os.path.abspath(g4wire.__file__)


class ReadMeshSpy:
    def __init__(self):
        self.early = []
        self.consumed = []
        self.inside = 0
        self._saved = {}

    # -- what is watched -----------------------------------------------------
    def _check(self, mesh, what):
        if self.inside or any(c is mesh for c in self.consumed):
            return
        frame = sys._getframe(2)
        while frame is not None and os.path.abspath(frame.f_code.co_filename) == HERE:
            frame = frame.f_back
        if frame is None:
            return
        where = os.path.abspath(frame.f_code.co_filename)
        if where == MAKER:
            return
        self.early.append((what, f"{os.path.relpath(where)}:{frame.f_lineno} in "
                                 f"{frame.f_code.co_name}"))

    def __enter__(self):
        spy = self
        cls = g4wire.ReadMesh
        for name in WATCHED:
            own = cls.__dict__.get(name)
            self._saved[name] = own
            original = own if own is not None else getattr(dict, name)

            def reader(mesh, *args, _name=name, _original=original, **kwargs):
                spy._check(mesh, _name)
                return _original(mesh, *args, **kwargs)
            setattr(cls, name, reader)
        consume = g4meshfield.Mesh.__dict__["from_dict"].__func__
        self._saved["from_dict"] = g4meshfield.Mesh.__dict__["from_dict"]

        def spied(klass, data):
            spy.inside += 1
            try:
                return consume(klass, data)
            finally:
                spy.inside -= 1
                if isinstance(data, g4wire.ReadMesh):
                    spy.consumed.append(data)
        g4meshfield.Mesh.from_dict = classmethod(spied)
        return self

    def __exit__(self, *_exc):
        cls = g4wire.ReadMesh
        for name in WATCHED:
            if self._saved[name] is None:
                delattr(cls, name)
            else:
                setattr(cls, name, self._saved[name])
        g4meshfield.Mesh.from_dict = self._saved["from_dict"]
        return False
