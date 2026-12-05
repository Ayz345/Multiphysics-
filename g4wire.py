"""
The arrays of a mesh on the wire to an engine's worker, and back (roadmap
stage 7, milestone 3).

A request or a response that holds a mesh - its points, cells and named faces
- or a field on one has those numbers in ONE file beside its JSON, in VTK's
own HDF5 layout (VTKHDF, a PartitionedDataSetCollection with one
UnstructuredGrid block per mesh, the mesh stored once however many fields
name it). The JSON keeps the description: names, units, frame, kind, location,
the face areas, and the file's name and its sha256. Measured before it was
chosen (stage 7, Gate's C7): written and read back bit for bit, and by VTK's
own vtkHDFReader, at 1e4 to 1e6 points. On the wire itself - one snapshot, to
a worker and back, on the app's own path - it is 1.24 times faster than the
JSON was (52.1 s against 64.6 at 1e6) and about the same size: what is left
is the mesh classes' own lists and the mesh's validation on the parent's read
(16.6 s of its 26.0 at 1e6), and integer cells take the room short numbers
took as text. Stage 7's milestone 3 record (the stage notes, in the history at 6540e22) has the table, and says what each
clock held.

One format, and no size below which the arrays stay in the JSON: a wire with
a mesh on it has its file, and a wire without one has none. What is wrong is
refused by name and never read around - the file missing, a digest missing or
not the file's, a reference to an array the file does not hold, or a side
that has no h5py to read or write it with: none of those falls back to arrays
in the JSON, which is how two halves of one exchange end up describing two
different meshes.

`dehydrate(payload, path)` takes the arrays out of a payload's "meshes" and
"mesh_fields" (the request's and the response's alike) into the file at
`path`, and returns the payload that names it; `hydrate(payload, folder)`
puts them back, so every reader after it sees the payload it always saw.

The file is written with h5py's defaults - h5py.File(path, "w"), no libver
and no other format argument, contiguous datasets, no compression, no
chunking, groups that keep their links' creation order (VTK's reader
walks them in it; HDF5 1.8 and later) - so a reader with an older HDF5 can
open it (Gate's condition: the
wire is shared by h5py 3.16 on HDF5 2.0 and WSL's h5py 3.10 on HDF5 1.10).
"""

import hashlib
import os

FORMAT = "VTKHDF PartitionedDataSetCollection, g4wire/1"
VTK_TYPES = {"vertex": 1, "triangle": 5, "quad": 9, "tetra": 10,
             "hexahedron": 12, "wedge": 13}
MESH_KEYS = ("points", "cell_type", "geometry", "frame")
PREFIX = "VTKHDF"
APP = "G4"          # the app's own arrays, which VTK's layout has no place for


class ReadMesh(dict):
    """
    A mesh read back: the dict it always was - it compares and is written as
    that dict - and, as an attribute and never an item, the verdict key made
    of the arrays it was read from (`g4meshfield.verdict_key`; stage 7b, M1b).
    A copy that is a plain dict has no key, and is checked whole.

    Read it; do not edit it. An item set, removed or replaced drops the key
    (M1b's review: a changed mesh kept the key of the one read, and a hit then
    handed back the old content's measures). A change INSIDE an item - a
    point moved in its list - is not seen here: make a plain copy (`dict`,
    with its lists copied) to change a mesh read back. And the rule that
    holds that gap (HANDOFF gap 21, stage 7b M2): nothing reads one before
    `g4meshfield.Mesh.from_dict` consumes it - tests/readmesh_spy.py watches.
    """
    verdict_key = None

    def keyed(self):
        """A copy that keeps the key."""
        copy = ReadMesh(self)
        copy.verdict_key = self.verdict_key
        return copy

    def _changed(self):
        self.verdict_key = None

    def __setitem__(self, key, value):
        self._changed()
        super().__setitem__(key, value)

    def __delitem__(self, key):
        self._changed()
        super().__delitem__(key)

    def __ior__(self, other):
        self._changed()
        return super().__ior__(other)

    def update(self, *args, **kwargs):
        self._changed()
        super().update(*args, **kwargs)

    def pop(self, *args):
        self._changed()
        return super().pop(*args)

    def popitem(self):
        self._changed()
        return super().popitem()

    def setdefault(self, key, default=None):
        if key not in self:
            self._changed()
        return super().setdefault(key, default)

    def clear(self):
        self._changed()
        super().clear()


class WireError(ValueError):
    """An exchange whose arrays cannot be read as written, and why."""


#: Where h5py comes from, for each kind of Python a side can run - the words
#: every refusal for a missing h5py ends with (milestone 3's review, K4).
INSTALL = ("install h5py in the Python that side runs: a Python of the app's "
           "own takes it from requirements.txt (pip install h5py); a "
           "distribution's system Python from its packages - on Ubuntu, "
           "sudo apt-get install python3-h5py, which brings NumPy "
           "(ENGINE_INTEGRATIONS.md, 'Where the worker runs')")


def _h5py(side):
    try:
        import h5py
    except ImportError:
        raise WireError(
            f"{side} needs h5py to {'read' if 'read' in side else 'write'} the "
            f"mesh's arrays, which travel in their own file beside the JSON - "
            f"{INSTALL}") from None
    return h5py


def _digest(path):
    sha = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            sha.update(block)
    return sha.hexdigest()


def holds_arrays(payload):
    """Whether this payload has a mesh or a field on one to carry."""
    return bool(payload.get("meshes") or payload.get("mesh_fields"))


def _is_mesh(entry):
    return isinstance(entry, dict) and all(k in entry for k in MESH_KEYS)


def _points(mesh, np):
    """A mesh's points as an (n, 3) float64 array - or its refusal by name.

    Before stage 7b's M1b the wire took any points and made `reshape(-1, 3)` of
    them, so three points of two coordinates went out and came back as two
    points of three - a different mesh, with no word (stage 7's defect, found
    for M1b's verdicts: a verdict kept for the mesh sent must never be found
    for one the wire changed)."""
    try:
        points = np.asarray(mesh["points"], dtype=np.float64)
    except (TypeError, ValueError):
        points = None
    if points is not None and points.size == 0:
        return points.reshape(0, 3)
    if points is None or points.ndim != 2 or points.shape[1] != 3:
        lengths = sorted({len(p) for p in mesh["points"]
                          if isinstance(p, (list, tuple))})
        raise WireError(
            f"a mesh's points go on the wire as three coordinates each, and "
            f"these have {' or '.join(str(n) for n in lengths) or 'no'} - the "
            f"wire would read them as other points (it did, before stage 7b), "
            f"so this mesh is not sent")
    return points


def _verdict_key(words, points, cells, measures, faces, face_cells):
    from g4meshfield import verdict_key
    return verdict_key(words, points, cells, measures, faces, face_cells)


def _words(mesh):
    """What `g4meshfield.Mesh` will hold for the words its verdict reads."""
    return (mesh.get("geometry"), mesh.get("frame"), mesh.get("support", "body"),
            mesh.get("cell_type", "tetra"))


def dehydrate(payload, path, keys=None):
    """
    The payload with its mesh arrays moved into the file at `path`, which
    this writes; the payload itself is not changed. A payload without a mesh
    is returned as it is, and no file is written.

    Where `keys` is a dict it is filled with each mesh's verdict key
    (`g4meshfield.verdict_key`), made from the arrays this writes: under
    ("meshes", name) and ("mesh_fields", quantity, region) - so the sender can
    keep the verdict of a mesh it has already checked (stage 7b, M1b). None
    for a mesh that has no key.
    """
    if not holds_arrays(payload):
        return payload
    h5py = _h5py("this side, writing")
    import numpy as np
    out = dict(payload)
    keys = {} if keys is None else keys
    blocks = {}                 # digest of a mesh's arrays -> block name
    with h5py.File(path, "w") as f:
        # VTK's reader walks a collection's links in the order they were
        # made, so the groups keep that order (an HDF5 1.8 feature, which
        # every reader on this wire has).
        root = f.create_group(PREFIX, track_order=True)
        root.attrs["Version"] = np.array([2, 2], dtype=np.int64)
        _text(h5py, root, "Type", "PartitionedDataSetCollection")
        assembly = root.create_group("Assembly", track_order=True)
        app = f.create_group(APP)

        def mesh_block(mesh):
            points = _points(mesh, np)
            cells = (np.asarray(mesh["cells"], dtype=np.int64)
                     if "cells" in mesh else None)
            # The verdict's key, from these same arrays (stage 7b, M1b). Not
            # the block's digest below: that one takes the faces as sorted and
            # an absent measure as an empty one, and either would give one
            # mesh another's verdict.
            verdict = _verdict_key(
                _words(mesh), points, cells,
                np.asarray(mesh["measures"], np.float64) if "measures" in mesh else None,
                [(face, np.asarray(ids, np.int64))
                 for face, ids in (mesh.get("faces") or {}).items()],
                [(face, np.asarray(ids, np.int64))
                 for face, ids in (mesh.get("face_cells") or {}).items()])
            # Two meshes are one block only where every array and every word
            # of them is the same.
            sha = hashlib.sha256(points.tobytes())
            sha.update(b"|" if cells is None else cells.tobytes())
            sha.update(np.asarray(mesh.get("measures") or [], np.float64).tobytes())
            for what in ("faces", "face_cells"):
                for face, ids in sorted((mesh.get(what) or {}).items()):
                    sha.update(f"|{what}|{face}|".encode())
                    sha.update(np.asarray(ids, np.int64).tobytes())
            sha.update(repr(sorted((k, v) for k, v in mesh.items()
                                   if k not in ("points", "cells", "measures",
                                                "faces", "face_cells"))).encode())
            # ... and what the digest above folds: a measure absent or stated
            # empty, the cells' shape, the faces in their own order (M1b's
            # review, U2: a second mesh differing only there came back as the
            # first). The verdict key holds all of it where there is one.
            sha.update(repr(("measures" in mesh,
                             None if cells is None else cells.shape,
                             [list(mesh.get(what) or {}) for what in ("faces", "face_cells")],
                             verdict)).encode())
            key = sha.hexdigest()
            if key in blocks:
                return blocks[key], None, verdict
            name = f"block{len(blocks)}"
            blocks[key] = name
            group = root.create_group(name, track_order=True)
            group.attrs["Index"] = np.int64(len(blocks) - 1)
            _text(h5py, group, "Type", "UnstructuredGrid")
            group.attrs["Version"] = np.array([2, 2], dtype=np.int64)
            kind = mesh["cell_type"]
            if cells is None:              # a vertex mesh: its cells are its points
                cells_vtk = np.arange(len(points), dtype=np.int64).reshape(-1, 1)
            else:
                cells_vtk = cells.reshape(len(cells), -1) if len(cells) else \
                    cells.reshape(0, 1)
            arity = cells_vtk.shape[1] if len(cells_vtk) else 1
            group.create_dataset("NumberOfPoints", data=np.array([len(points)], np.int64))
            group.create_dataset("NumberOfCells", data=np.array([len(cells_vtk)], np.int64))
            group.create_dataset("NumberOfConnectivityIds",
                                 data=np.array([cells_vtk.size], np.int64))
            group.create_dataset("Points", data=points)
            group.create_dataset("Connectivity", data=cells_vtk.ravel())
            group.create_dataset("Offsets", data=np.arange(
                0, arity * len(cells_vtk) + 1, arity, dtype=np.int64))
            group.create_dataset("Types", data=np.full(
                len(cells_vtk), VTK_TYPES.get(kind, 0), dtype=np.uint8))
            group.create_group("PointData", track_order=True)
            group.create_group("CellData", track_order=True)
            assembly[name] = h5py.SoftLink(f"/{PREFIX}/{name}")
            own = app.create_group(name)
            description = {k: v for k, v in mesh.items()
                           if k not in ("points", "cells", "measures", "faces",
                                        "face_cells")}
            description["$block"] = name
            description["$cells"] = cells is not None
            if "measures" in mesh:
                own.create_dataset("measures", data=np.asarray(mesh["measures"],
                                                               dtype=np.float64))
                description["$measures"] = True
            for what in ("faces", "face_cells"):
                if mesh.get(what):
                    sub = own.create_group(what)
                    names = []
                    for index, (face, ids) in enumerate(mesh[what].items()):
                        sub.create_dataset(str(index), data=np.asarray(ids, dtype=np.int64))
                        names.append(face)
                    description["$" + what] = names
            return name, description, verdict

        def described_mesh(mesh, where):
            name, description, verdict = mesh_block(mesh)
            if description is not None:
                described[name] = description
            keys[where] = verdict
            return dict(described[name])

        described = {}
        if payload.get("meshes"):
            out["meshes"] = {key: described_mesh(mesh, ("meshes", key))
                             if _is_mesh(mesh) else mesh
                             for key, mesh in payload["meshes"].items()}
        if payload.get("mesh_fields"):
            fields, count = {}, 0
            for quantity, per_region in payload["mesh_fields"].items():
                fields[quantity] = {}
                for region, entry in per_region.items():
                    entry = dict(entry)
                    mesh = entry.get("mesh")
                    if _is_mesh(mesh):
                        entry["mesh"] = described_mesh(mesh, ("mesh_fields", quantity,
                                                              region))
                        block = entry["mesh"]["$block"]
                    elif isinstance(mesh, str) and isinstance(
                            out.get("meshes", {}).get(mesh), dict):
                        block = out["meshes"][mesh].get("$block")
                        keys[("mesh_fields", quantity, region)] = keys.get(("meshes", mesh))
                    else:
                        block = None
                    values = np.asarray(entry.get("values") or [], dtype=np.float64)
                    if block is None:
                        raise WireError(f"mesh_fields.{quantity}.{region} has no "
                                        f"mesh on the wire to hold its values")
                    where = "PointData" if entry.get("location") == "point" else "CellData"
                    components = int(entry.get("components", 1) or 1)
                    data_name = f"f{count}_{quantity}"
                    count += 1
                    root[block][where].create_dataset(
                        data_name, data=values.reshape(-1, components)
                        if components > 1 else values)
                    entry["values"] = {"$array": f"{block}/{where}/{data_name}",
                                       "$count": int(values.size)}
                    fields[quantity][region] = entry
            out["mesh_fields"] = fields
    out["sidecar"] = {"file": os.path.basename(path), "sha256": _digest(path),
                      "format": FORMAT}
    return out


def _text(h5py, node, name, value):
    data = value.encode("ascii")
    node.attrs.create(name, data, dtype=h5py.string_dtype("ascii", len(data)))


def _refers(payload):
    """Whether anything in the payload's meshes or fields names the file."""
    for mesh in (payload.get("meshes") or {}).values():
        if isinstance(mesh, dict) and "$block" in mesh:
            return True
    for per_region in (payload.get("mesh_fields") or {}).values():
        for entry in (per_region or {}).values():
            if isinstance(entry, dict) and (
                    isinstance(entry.get("values"), dict)
                    or (isinstance(entry.get("mesh"), dict) and "$block" in entry["mesh"])):
                return True
    return False


def hydrate(payload, folder, what="the exchange"):
    """
    The payload with the arrays its file holds put back, so that it reads as
    the payload that was written; `folder` is where its file is. Refused by
    name - never read around - where the file is not there, its digest is
    not the one written, or the payload names arrays and no file.
    """
    sidecar = payload.get("sidecar")
    if sidecar is None:
        if _refers(payload):
            raise WireError(f"{what} names arrays in a file beside it, and "
                            f"says no file: it cannot be read as written")
        return payload
    if not isinstance(sidecar, dict) or not sidecar.get("file") or not sidecar.get("sha256"):
        raise WireError(f"{what} names its arrays' file without a name and a "
                        f"sha256 for it, so the file it means cannot be known")
    path = os.path.join(str(folder), os.path.basename(str(sidecar["file"])))
    if not os.path.exists(path):
        raise WireError(f"{what} names its arrays' file {sidecar['file']}, and "
                        f"there is none in {folder}")
    found = _digest(path)
    if found != sidecar["sha256"]:
        raise WireError(f"{what}'s arrays' file {sidecar['file']} has sha256 "
                        f"{found[:16]}..., and {what} was written with "
                        f"{str(sidecar['sha256'])[:16]}...: it is not the file "
                        f"this was written with")
    h5py = _h5py("this side, reading")
    out = {k: v for k, v in payload.items() if k != "sidecar"}
    try:
        f = h5py.File(path, "r")
    except OSError as error:
        raise WireError(f"{what}'s arrays' file {sidecar['file']} cannot be "
                        f"opened by this side's HDF5 "
                        f"({h5py.version.hdf5_version}): {error}") from None
    try:
        with f:
            return _read_back(payload, f, out, what, h5py)
    except WireError:
        raise
    except Exception as error:      # what this side's HDF5 cannot decode
        raise WireError(f"{what}'s arrays' file {sidecar['file']} cannot be "
                        f"read whole by this side's HDF5 "
                        f"({h5py.version.hdf5_version}): "
                        f"{type(error).__name__}: {error}") from None


def _read_back(payload, f, out, what, h5py):
    """The payload's arrays read back from the open file `f` into `out`."""
    cache = {}

    def mesh_back(description):
        name = description["$block"]
        if name in cache:
            return cache[name].keyed()
        try:
            block = f[PREFIX][name]
            own = f[APP][name]
        except KeyError:
            raise WireError(f"{what} names mesh {name}, which its arrays' "
                            f"file does not hold") from None
        import numpy as np
        mesh = {k: v for k, v in description.items() if not k.startswith("$")}
        points = block["Points"][()]
        mesh["points"] = points.tolist()
        cells = measures = None
        if description.get("$cells"):
            arity = int(block["Offsets"][1]) if len(block["Offsets"]) > 1 else 0
            conn = block["Connectivity"][()]
            cells = conn.reshape(-1, arity) if arity else np.zeros(0, np.int64)
            mesh["cells"] = cells.tolist()
        if description.get("$measures"):
            measures = own["measures"][()]
            mesh["measures"] = measures.tolist()
        named = {}
        for what_ in ("faces", "face_cells"):
            names = description.get("$" + what_)
            named[what_] = [(face, own[what_][str(i)][()])
                            for i, face in enumerate(names or ())]
            if names:
                mesh[what_] = {face: ids.tolist() for face, ids in named[what_]}
        # The verdict's key, from the arrays as they were read (stage 7b,
        # M1b): the same mesh sent and read back keys the same, a mesh the
        # other side changed does not.
        mesh = ReadMesh(mesh)
        mesh.verdict_key = _verdict_key(_words(mesh), points, cells, measures,
                                        named["faces"], named["face_cells"])
        cache[name] = mesh
        return mesh.keyed()

    if payload.get("meshes"):
        out["meshes"] = {key: mesh_back(m) if isinstance(m, dict) and "$block" in m
                         else m for key, m in payload["meshes"].items()}
    if payload.get("mesh_fields"):
        fields = {}
        for quantity, per_region in payload["mesh_fields"].items():
            fields[quantity] = {}
            for region, entry in per_region.items():
                entry = dict(entry)
                if isinstance(entry.get("mesh"), dict) and "$block" in entry["mesh"]:
                    entry["mesh"] = mesh_back(entry["mesh"])
                ref = entry.get("values")
                if isinstance(ref, dict):
                    try:
                        data = f[PREFIX][ref["$array"]][()]
                    except (KeyError, TypeError):
                        raise WireError(
                            f"{what}'s mesh_fields.{quantity}.{region} names "
                            f"array {ref.get('$array')!r}, which its file "
                            f"does not hold") from None
                    if data.size != int(ref.get("$count", -1)):
                        raise WireError(
                            f"{what}'s mesh_fields.{quantity}.{region} holds "
                            f"{data.size} numbers in its file and was written "
                            f"with {ref.get('$count')}")
                    entry["values"] = data.ravel().tolist()
                fields[quantity][region] = entry
        out["mesh_fields"] = fields
    return out
