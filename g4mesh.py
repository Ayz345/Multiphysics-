"""
g4mesh.py - triangle meshes from CAD, as bodies the system model can use.

A shape that came out of SolidWorks is not a box, a sphere or a tube, and no
amount of parameters will make it one. This module takes the mesh a CAD package
exports and works out the things the rest of the app needs from a body: how much
volume it encloses, how much surface it has, where its centre is, what its
cross-section looks like, and how to hand it to Geant4.

    mesh = load("bracket.stl", unit="mm")
    mesh.volume_mm3(), mesh.area_mm2(), mesh.centroid_mm()
    mesh.check()                       # closed? consistently wound?
    parts = mesh.components()          # an assembly split into its bodies


About SolidWorks files
----------------------
Native .SLDPRT and .SLDASM cannot be read here, and nothing in this file
pretends otherwise. They are a closed binary format; reading their geometry
needs either SolidWorks itself through its API, or a commercial CAD translator.
STEP and IGES are open but need a full B-rep kernel to evaluate, which is a far
larger dependency than this app carries.

What SolidWorks exports and this module reads:

    File -> Save As -> STL (*.stl)

In the STL options dialog, set the units to millimetres and the resolution to
Fine, or set a custom deviation - that tolerance is the error in your geometry
from here on. For an assembly, ticking "Save all components in a single file"
gives one mesh whose separate solids this module can split apart again.

OBJ and PLY are read too, since plenty of tools export those.


What a mesh costs
-----------------
Geant4 tracks through a tessellated solid far more slowly than through a box or
a sphere - every boundary crossing is a search over facets. A bracket at 200,000
triangles will transport, but not quickly. Export at the coarsest tolerance that
still respects the features that matter, and check the volume this module
reports against the mass properties SolidWorks gives you.

No GUI dependencies. Nothing is written on import.
"""

import math
import os
import struct

MODULE_VERSION = 1

UNIT_MM = {"mm": 1.0, "cm": 10.0, "m": 1000.0, "um": 0.001,
           "in": 25.4, "inch": 25.4, "ft": 304.8}

READABLE = (".stl", ".obj", ".ply")

# Formats people reasonably expect to work, with the reason they do not and the
# thing to do instead. Being specific here saves a support round trip.
UNREADABLE = {
    ".sldprt": "a native SolidWorks part",
    ".sldasm": "a native SolidWorks assembly",
    ".iges": "an IGES file",
    ".igs": "an IGES file",
    ".x_t": "a Parasolid file",
    ".x_b": "a Parasolid file",
    ".sat": "an ACIS file",
    ".3dxml": "a CATIA file",
    ".catpart": "a CATIA part",
}


class MeshError(Exception):
    """A mesh file that could not be read, or could not be trusted."""


_CACHE = {}


def cached(path, unit="mm"):
    """
    Load a mesh, reusing the last read of the same file.

    Keyed on the file's modification time as well as its path, so editing and
    re-exporting a part in SolidWorks is picked up without restarting the app.
    The preview redraws constantly and a CAD mesh is slow to parse; without this
    the geometry page would stutter on every mouse move.
    """
    try:
        stamp = os.path.getmtime(path)
    except OSError as e:
        raise MeshError(f"cannot read {path}: {e}")
    key = (os.path.abspath(path), unit, stamp)
    mesh = _CACHE.get(key)
    if mesh is None:
        mesh = load(path, unit)
        mesh.fix_orientation()
        if len(_CACHE) > 24:
            _CACHE.clear()
        _CACHE[key] = mesh
    return mesh


def cached_for_volume(volume):
    """The mesh behind a 'mesh' geometry volume, scaled as the volume asks."""
    params = volume.get("params", {})
    mesh = cached(params.get("file", ""), params.get("unit", "mm"))
    scale = float(params.get("scale", 1.0) or 1.0)
    if scale != 1.0:
        mesh = mesh.copy().scale(scale)
    return mesh


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------

def load(path, unit="mm", weld=True):
    """
    Read a mesh file. `unit` says what one unit in the file means, because STL
    carries no units and SolidWorks writes whatever the export dialog was set to.
    """
    extension = os.path.splitext(path)[1].lower()
    if extension in (".step", ".stp", ".brep", ".brp"):
        raise MeshError(
            f"{os.path.basename(path)} is a solid, not a surface mesh. Use "
            f"Import part on the geometry page: OpenCASCADE reads it as the "
            f"part it is, with faces a boundary condition can be put on.")
    if extension in UNREADABLE:
        what = UNREADABLE[extension]
        raise MeshError(
            f"{os.path.basename(path)} is {what}, which this app cannot read.\n\n"
            "Native CAD formats need the CAD package itself or a commercial "
            "translator to evaluate their geometry.\n\n"
            "In SolidWorks: File -> Save As -> STL (*.stl), set the units to "
            "millimetres and the resolution to Fine. For an assembly, tick "
            "'Save all components in a single file' and this app can split the "
            "parts apart again.")
    if extension not in READABLE:
        raise MeshError(f"{extension or 'that file'} is not a mesh format this "
                        f"app reads. It reads {', '.join(READABLE)}.")
    if not os.path.isfile(path):
        raise MeshError(f"there is no file at {path}")

    if extension == ".stl":
        meshes = _load_stl(path)
    elif extension == ".obj":
        meshes = [_load_obj(path)]
    else:
        meshes = [_load_ply(path)]

    scale = UNIT_MM.get(unit)
    if scale is None:
        raise MeshError(f"{unit!r} is not a length unit I know")

    merged = Mesh.join(meshes)
    merged.name = os.path.splitext(os.path.basename(path))[0]
    merged.source = path
    merged.scale(scale)
    if weld:
        merged.weld()
    return merged


def _load_stl(path):
    """Binary or ASCII STL. Multiple ASCII solids come back as separate meshes."""
    size = os.path.getsize(path)
    with open(path, "rb") as fh:
        head = fh.read(84)
        if len(head) < 84:
            raise MeshError("that STL file is too short to contain anything")
        count = struct.unpack("<I", head[80:84])[0]
        # The only reliable test: a binary STL is exactly this long. Plenty of
        # binary files start with the word "solid", so the usual check is wrong.
        if size == 84 + 50 * count:
            return [_read_binary_stl(fh, count)]
    return _read_ascii_stl(path)


def _read_binary_stl(fh, count):
    mesh = Mesh()
    data = fh.read(50 * count)
    if len(data) < 50 * count:
        raise MeshError("that STL file ends part way through a facet")
    for i in range(count):
        offset = 50 * i + 12          # skip the normal; it is not trustworthy
        values = struct.unpack_from("<9f", data, offset)
        base = len(mesh.vertices)
        mesh.vertices.append(values[0:3])
        mesh.vertices.append(values[3:6])
        mesh.vertices.append(values[6:9])
        mesh.triangles.append((base, base + 1, base + 2))
    return mesh


def _read_ascii_stl(path):
    meshes = []
    mesh = None
    pending = []
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            parts = line.split()
            if not parts:
                continue
            word = parts[0].lower()
            if word == "solid":
                mesh = Mesh()
                mesh.name = " ".join(parts[1:]) or "solid"
                pending = []
            elif word == "vertex":
                if mesh is None:
                    mesh = Mesh()
                try:
                    pending.append(tuple(float(v) for v in parts[1:4]))
                except (ValueError, IndexError):
                    raise MeshError(f"a vertex line could not be read: {line!r}")
            elif word == "endfacet":
                if mesh is not None and len(pending) == 3:
                    base = len(mesh.vertices)
                    mesh.vertices.extend(pending)
                    mesh.triangles.append((base, base + 1, base + 2))
                pending = []
            elif word == "endsolid":
                if mesh is not None and mesh.triangles:
                    meshes.append(mesh)
                mesh = None
    if mesh is not None and mesh.triangles:
        meshes.append(mesh)
    if not meshes:
        raise MeshError("no facets were found in that STL file")
    return meshes


def _load_obj(path):
    mesh = Mesh()
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            parts = line.split()
            if not parts:
                continue
            if parts[0] == "v":
                mesh.vertices.append(tuple(float(v) for v in parts[1:4]))
            elif parts[0] == "f":
                indices = []
                for token in parts[1:]:
                    # "12", "12/3", "12/3/4" and "12//4" all mean vertex 12.
                    raw = token.split("/")[0]
                    index = int(raw)
                    indices.append(index - 1 if index > 0
                                   else len(mesh.vertices) + index)
                # A polygon becomes a fan. Fine for the convex faces CAD emits.
                for i in range(1, len(indices) - 1):
                    mesh.triangles.append((indices[0], indices[i], indices[i + 1]))
    if not mesh.triangles:
        raise MeshError("no faces were found in that OBJ file")
    return mesh


def _load_ply(path):
    mesh = Mesh()
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        line = fh.readline()
        if not line.lower().startswith("ply"):
            raise MeshError("that does not start like a PLY file")
        n_vertices = n_faces = 0
        element = None
        while True:
            line = fh.readline()
            if not line:
                raise MeshError("the PLY header never ended")
            parts = line.split()
            if not parts:
                continue
            if parts[0] == "format" and "ascii" not in parts[1]:
                raise MeshError("only ASCII PLY files are read here")
            if parts[0] == "element":
                element = parts[1]
                if element == "vertex":
                    n_vertices = int(parts[2])
                elif element == "face":
                    n_faces = int(parts[2])
            if parts[0] == "end_header":
                break
        for _ in range(n_vertices):
            parts = fh.readline().split()
            mesh.vertices.append(tuple(float(v) for v in parts[:3]))
        for _ in range(n_faces):
            parts = fh.readline().split()
            if not parts:
                continue
            count = int(parts[0])
            indices = [int(v) for v in parts[1:count + 1]]
            for i in range(1, len(indices) - 1):
                mesh.triangles.append((indices[0], indices[i], indices[i + 1]))
    if not mesh.triangles:
        raise MeshError("no faces were found in that PLY file")
    return mesh


# ---------------------------------------------------------------------------
# The mesh
# ---------------------------------------------------------------------------

class Mesh:
    """
    A triangle mesh, held in millimetres once loaded.

    Millimetres because that is what the geometry preview works in and what
    SolidWorks exports by default; the conversion happens once, on load.
    """

    def __init__(self, vertices=None, triangles=None, name="mesh"):
        self.vertices = list(vertices or [])
        self.triangles = list(triangles or [])
        self.name = name
        self.source = ""

    # -- construction --------------------------------------------------------
    @classmethod
    def join(cls, meshes):
        if len(meshes) == 1:
            return meshes[0]
        merged = cls()
        for mesh in meshes:
            base = len(merged.vertices)
            merged.vertices.extend(mesh.vertices)
            merged.triangles.extend((a + base, b + base, c + base)
                                    for a, b, c in mesh.triangles)
        return merged

    def copy(self):
        clone = Mesh(list(self.vertices), list(self.triangles), self.name)
        clone.source = self.source
        return clone

    # -- transforms ----------------------------------------------------------
    def scale(self, factor):
        if factor == 1.0:
            return self
        self.vertices = [(x * factor, y * factor, z * factor)
                         for x, y, z in self.vertices]
        return self

    def translate(self, dx, dy, dz):
        self.vertices = [(x + dx, y + dy, z + dz) for x, y, z in self.vertices]
        return self

    def centre_on_origin(self):
        cx, cy, cz = self.centroid_mm()
        return self.translate(-cx, -cy, -cz)

    def weld(self, tolerance=None):
        """
        Merge vertices that sit on top of each other.

        STL stores every facet with its own three vertices, so a loaded mesh has
        no shared edges at all and no topology to speak of. Welding is what makes
        it possible to ask whether the surface is closed, or to split an assembly
        back into its parts.
        """
        if not self.vertices:
            return self
        if tolerance is None:
            (lo_x, lo_y, lo_z), (hi_x, hi_y, hi_z) = self.bounds_mm()
            diagonal = math.dist((lo_x, lo_y, lo_z), (hi_x, hi_y, hi_z))
            tolerance = max(diagonal * 1e-7, 1e-9)
        inverse = 1.0 / tolerance
        lookup = {}
        remap = [0] * len(self.vertices)
        unique = []
        for index, (x, y, z) in enumerate(self.vertices):
            key = (round(x * inverse), round(y * inverse), round(z * inverse))
            found = lookup.get(key)
            if found is None:
                found = len(unique)
                lookup[key] = found
                unique.append((x, y, z))
            remap[index] = found
        self.vertices = unique
        triangles = []
        for a, b, c in self.triangles:
            a, b, c = remap[a], remap[b], remap[c]
            if a != b and b != c and a != c:      # drop collapsed facets
                triangles.append((a, b, c))
        self.triangles = triangles
        return self

    # -- measurements --------------------------------------------------------
    def bounds_mm(self):
        if not self.vertices:
            return (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)
        xs = [v[0] for v in self.vertices]
        ys = [v[1] for v in self.vertices]
        zs = [v[2] for v in self.vertices]
        return (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))

    def extent_mm(self):
        (lo_x, lo_y, lo_z), (hi_x, hi_y, hi_z) = self.bounds_mm()
        return (hi_x - lo_x, hi_y - lo_y, hi_z - lo_z)

    def area_mm2(self):
        total = 0.0
        for a, b, c in self.triangles:
            pa, pb, pc = self.vertices[a], self.vertices[b], self.vertices[c]
            ux, uy, uz = pb[0] - pa[0], pb[1] - pa[1], pb[2] - pa[2]
            vx, vy, vz = pc[0] - pa[0], pc[1] - pa[1], pc[2] - pa[2]
            cx, cy, cz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
            total += 0.5 * math.sqrt(cx * cx + cy * cy + cz * cz)
        return total

    def signed_volume_mm3(self):
        """
        Enclosed volume by the divergence theorem: the signed volumes of the
        tetrahedra from the origin to each facet, summed.

        Exact for a closed, consistently wound surface, and meaningless for one
        that is neither - which is why check() exists.
        """
        total = 0.0
        for a, b, c in self.triangles:
            pa, pb, pc = self.vertices[a], self.vertices[b], self.vertices[c]
            total += (pa[0] * (pb[1] * pc[2] - pb[2] * pc[1]) -
                      pa[1] * (pb[0] * pc[2] - pb[2] * pc[0]) +
                      pa[2] * (pb[0] * pc[1] - pb[1] * pc[0]))
        return total / 6.0

    def volume_mm3(self):
        return abs(self.signed_volume_mm3())

    def centroid_mm(self):
        """Volume centroid for a closed mesh; falls back to the vertex average."""
        volume = 0.0
        cx = cy = cz = 0.0
        for a, b, c in self.triangles:
            pa, pb, pc = self.vertices[a], self.vertices[b], self.vertices[c]
            tet = (pa[0] * (pb[1] * pc[2] - pb[2] * pc[1]) -
                   pa[1] * (pb[0] * pc[2] - pb[2] * pc[0]) +
                   pa[2] * (pb[0] * pc[1] - pb[1] * pc[0])) / 6.0
            volume += tet
            cx += tet * (pa[0] + pb[0] + pc[0]) / 4.0
            cy += tet * (pa[1] + pb[1] + pc[1]) / 4.0
            cz += tet * (pa[2] + pb[2] + pc[2]) / 4.0
        if abs(volume) < 1e-12:
            n = len(self.vertices) or 1
            return (sum(v[0] for v in self.vertices) / n,
                    sum(v[1] for v in self.vertices) / n,
                    sum(v[2] for v in self.vertices) / n)
        return (cx / volume, cy / volume, cz / volume)

    # -- integrity -----------------------------------------------------------
    def check(self):
        """
        Report what is wrong with this mesh, as a list of readable strings.

        A body that is not closed has no well-defined volume, and Geant4 will
        track through the hole. Worth knowing before it silently ruins a result.
        """
        problems = []
        if not self.triangles:
            return ["the mesh has no triangles"]

        edges = {}
        for a, b, c in self.triangles:
            for u, v in ((a, b), (b, c), (c, a)):
                key = (u, v) if u < v else (v, u)
                edges[key] = edges.get(key, 0) + 1
        open_edges = sum(1 for count in edges.values() if count == 1)
        odd_edges = sum(1 for count in edges.values() if count > 2)
        if open_edges:
            problems.append(
                f"{open_edges} edge(s) belong to only one triangle, so the "
                "surface is not closed. Its volume cannot be trusted, and Geant4 "
                "will leak through the gap. Re-export at a finer tolerance, or "
                "repair the model.")
        if odd_edges:
            problems.append(
                f"{odd_edges} edge(s) are shared by more than two triangles - "
                "the surface self-intersects or has internal walls.")
        if self.signed_volume_mm3() < 0:
            problems.append("the facets are wound inwards; this is corrected on "
                            "import.")
        if len(self.triangles) > 200000:
            problems.append(
                f"{len(self.triangles):,} triangles is a lot. Geant4 searches "
                "facets at every boundary crossing, so transport will be slow. "
                "Consider a coarser export.")
        return problems

    def is_closed(self):
        edges = {}
        for a, b, c in self.triangles:
            for u, v in ((a, b), (b, c), (c, a)):
                key = (u, v) if u < v else (v, u)
                edges[key] = edges.get(key, 0) + 1
        return all(count == 2 for count in edges.values())

    def fix_orientation(self):
        """Flip every facet if the surface is wound inside out."""
        if self.signed_volume_mm3() < 0:
            self.triangles = [(a, c, b) for a, b, c in self.triangles]
            return True
        return False

    # -- assemblies ----------------------------------------------------------
    def components(self, limit=64):
        """
        Split into connected pieces - an assembly exported as one file coming
        back apart as its separate bodies.

        Requires welded vertices, which load() does by default; without welding
        every triangle is its own island.
        """
        n = len(self.vertices)
        if not self.triangles:
            return []
        parent = list(range(n))

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        def union(i, j):
            ri, rj = find(i), find(j)
            if ri != rj:
                parent[rj] = ri

        for a, b, c in self.triangles:
            union(a, b)
            union(b, c)

        groups = {}
        for a, b, c in self.triangles:
            groups.setdefault(find(a), []).append((a, b, c))
        if len(groups) <= 1:
            return [self]
        if len(groups) > limit:
            raise MeshError(
                f"that mesh falls into {len(groups)} separate pieces, which is "
                "more than this is meant for. It usually means the vertices did "
                "not weld - check the export tolerance.")

        parts = []
        for index, (root, triangles) in enumerate(
                sorted(groups.items(),
                       key=lambda kv: -len(kv[1])), start=1):
            used = {}
            vertices = []
            remapped = []
            for tri in triangles:
                new = []
                for vertex in tri:
                    if vertex not in used:
                        used[vertex] = len(vertices)
                        vertices.append(self.vertices[vertex])
                    new.append(used[vertex])
                remapped.append(tuple(new))
            part = Mesh(vertices, remapped, f"{self.name}_{index}")
            part.source = self.source
            parts.append(part)
        return parts

    # -- views ---------------------------------------------------------------
    def slice_segments(self, axis="y", position=0.0):
        """
        Intersect the surface with a plane, giving line segments.

        Used for the 2D cross-section: with axis 'y' the result is a list of
        ((z1, x1), (z2, x2)) pairs, matching the preview's z-across, x-up view.
        """
        index = {"x": 0, "y": 1, "z": 2}[axis]
        segments = []
        for a, b, c in self.triangles:
            points = [self.vertices[a], self.vertices[b], self.vertices[c]]
            crossings = []
            for i in range(3):
                p, q = points[i], points[(i + 1) % 3]
                dp, dq = p[index] - position, q[index] - position
                if (dp > 0) == (dq > 0):
                    continue
                if dp == dq:
                    continue
                t = dp / (dp - dq)
                crossings.append(tuple(p[k] + t * (q[k] - p[k]) for k in range(3)))
            if len(crossings) == 2:
                segments.append(((crossings[0][2], crossings[0][0]),
                                 (crossings[1][2], crossings[1][0])))
        return segments

    def wireframe_edges(self, limit=900):
        """
        Unique edges for the 3D view, thinned to a budget.

        A CAD mesh has far more edges than a canvas can usefully draw, so past
        the budget only every nth edge is kept. The silhouette survives; the
        surface tessellation does not, which is the right thing to lose.
        """
        seen = set()
        edges = []
        for a, b, c in self.triangles:
            for u, v in ((a, b), (b, c), (c, a)):
                key = (u, v) if u < v else (v, u)
                if key not in seen:
                    seen.add(key)
                    edges.append(key)
        if len(edges) > limit:
            step = len(edges) // limit + 1
            edges = edges[::step]
        return [(self.vertices[u], self.vertices[v]) for u, v in edges]

    # -- output --------------------------------------------------------------
    def write_binary_stl(self, path):
        """
        Write a binary STL, which is what the generated Geant4 project reads.

        Keeping the mesh in its own file rather than baking it into C++ means a
        200,000 triangle body does not become a 200,000 line source file, and
        the mesh can be swapped without regenerating the project.
        """
        with open(path, "wb") as fh:
            fh.write(b"written by the Geant4 Project Builder".ljust(80, b"\0"))
            fh.write(struct.pack("<I", len(self.triangles)))
            for a, b, c in self.triangles:
                pa, pb, pc = self.vertices[a], self.vertices[b], self.vertices[c]
                ux, uy, uz = pb[0] - pa[0], pb[1] - pa[1], pb[2] - pa[2]
                vx, vy, vz = pc[0] - pa[0], pc[1] - pa[1], pc[2] - pa[2]
                nx, ny, nz = (uy * vz - uz * vy, uz * vx - ux * vz,
                              ux * vy - uy * vx)
                length = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
                fh.write(struct.pack("<12fH", nx / length, ny / length,
                                     nz / length, *pa, *pb, *pc, 0))
        return path

    def summary(self):
        extent = self.extent_mm()
        return (f"{len(self.triangles):,} triangles   "
                f"{self.volume_mm3() / 1000.0:.4g} cm3   "
                f"{extent[0]:.3g} x {extent[1]:.3g} x {extent[2]:.3g} mm")

    def __repr__(self):
        return f"<Mesh {self.name!r} {len(self.triangles)} triangles>"
