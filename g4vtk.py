"""
g4vtk.py - handing a field to the tools that already read fields.

`g4viz` draws a slice and a surface so that "where is it hottest" can be
answered without leaving the app. Past that point the honest answer is that
ParaView and VisIt exist, they are better at this than anything written here
would be, and the roadmap's rule about not rebuilding adopted software applies
to viewers as much as to solvers. So this module writes the file they open and
stops.

What it writes
--------------
    .vtu    one mesh field at one instant, as a VTK unstructured grid: the
            points, the cells, and every field that lives on that same mesh,
            so one file carries temperature and stress together rather than
            one file each
    .pvd    a collection naming the .vtu of every recorded instant against its
            time, which is what makes ParaView's play button work
    .csv    a profile, or the scalar histories, for a spreadsheet or a plot in
            somebody else's tool

XML rather than the legacy format, and ASCII rather than base64, on purpose.
The files are larger and they are also readable, diffable and repairable, and
a mesh this app produces is thousands of cells rather than millions. If that
ever stops being true the encoding is one function.

Nothing here is a dependency. VTK's XML is a documented format; writing it
needs no VTK installed, and a machine running the checks in `tests/` has
neither VTK nor ParaView on it.
"""

import math
import os
import xml.sax.saxutils as _sax

MODULE_VERSION = 1

# The cell type numbers VTK gives the shapes this app meshes. From the VTK
# file format specification; do not guess at one that is not here, because a
# wrong number produces a file that opens and shows the wrong solid.
VTK_CELL_TYPES = {
    "vertex": 1,
    "triangle": 5,
    "quad": 9,
    "tetra": 10,
    "hexahedron": 12,
    "wedge": 13,
}

# The names VTK uses for a value with more than one component, so a vector
# arrives in ParaView as a vector and not as three unrelated scalars.
COMPONENT_NAMES = {1: ("",), 3: ("x", "y", "z"),
                   6: ("xx", "yy", "zz", "xy", "yz", "xz")}


class VtkError(ValueError):
    """A field that cannot be written, said in terms of the field."""


def _number(value):
    """One number, written so that reading it back gives the same number.

    Python's float repr is the shortest string that round-trips, so this is
    exact and still about as short as an exact answer can be. A fixed number
    of significant figures was tried first and lost five parts in a billion
    off a temperature - nothing a picture would show, and precisely the kind
    of quiet loss the port work spent five roadmap stages removing from the
    other end of this pipe.
    """
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    value = float(value)
    if value != value:
        return "nan"
    if value in (float("inf"), float("-inf")):
        return "inf" if value > 0 else "-inf"
    return repr(value)


def _cell(value):
    """A number for a CSV cell: exact, like the .vtu, and no longer than that.

    A table is what somebody re-plots or differences against another run, so
    it keeps every digit the .vtu keeps. Only a whole number's trailing `.0`
    is dropped, since `600` and `600.0` are the same number to anything that
    reads the file.
    """
    text = _number(value)
    return text[:-2] if text.endswith(".0") else text


def _numbers(values, per_line=6):
    """Numbers laid out so a human can read the file and a diff is small."""
    out, row = [], []
    for value in values:
        row.append(_number(value))
        if len(row) == per_line:
            out.append(" ".join(row))
            row = []
    if row:
        out.append(" ".join(row))
    return "\n          ".join(out)


def _data_array(name, values, components=1, kind="Float64", named=False):
    label = f' Name="{_sax.quoteattr(name)[1:-1]}"' if name else ""
    # Component names for a vector or a tensor, in the order `g4meshfield`
    # stores them - which is VTK's own order for a symmetric tensor, so a
    # stress arrives in ParaView as a tensor it can take von Mises of rather
    # than as six unrelated columns. Not on the points' own coordinates.
    if named and components > 1 and components in COMPONENT_NAMES:
        label += "".join(f' ComponentName{i}="{n}"'
                         for i, n in enumerate(COMPONENT_NAMES[components]))
    return (f'        <DataArray type="{kind}"{label} '
            f'NumberOfComponents="{components}" format="ascii">\n'
            f'          {_numbers(values)}\n        </DataArray>\n')


def write_vtu(path, fields, mesh=None):
    """One instant on one mesh, with every field that lives on it.

    `fields` is {name: MeshField}. They must share a mesh - not merely an
    equal one, an equal one is fine, but the same discretisation - because a
    .vtu has exactly one set of points and cells and there is no honest way
    to put two meshes in it. Handing in fields from two meshes is refused
    rather than silently writing the first one's geometry under the second
    one's numbers.
    """
    if not fields:
        raise VtkError("nothing to write: no fields were given")
    fields = dict(fields)
    mesh = mesh or next(iter(fields.values())).mesh
    for name, field in fields.items():
        if field.mesh.fingerprint() != mesh.fingerprint():
            raise VtkError(
                f"{name!r} is on a different mesh from the others; a .vtu "
                f"holds one mesh, so write it to its own file or map it onto "
                f"this mesh first")
    cell_type = VTK_CELL_TYPES.get(mesh.cell_type)
    if cell_type is None:
        raise VtkError(f"no VTK cell type for {mesh.cell_type!r} cells; "
                       f"known: {', '.join(sorted(VTK_CELL_TYPES))}")

    points = [c for point in mesh.points for c in point]
    connectivity = [i for cell in mesh.cells for i in cell]
    offsets, running = [], 0
    for cell in mesh.cells:
        running += len(cell)
        offsets.append(running)

    at_points = {n: f for n, f in fields.items() if f.location == "point"}
    at_cells = {n: f for n, f in fields.items() if f.location == "cell"}

    out = ['<?xml version="1.0"?>\n',
           '<VTKFile type="UnstructuredGrid" version="1.0" '
           'byte_order="LittleEndian">\n',
           '  <UnstructuredGrid>\n',
           f'    <Piece NumberOfPoints="{len(mesh.points)}" '
           f'NumberOfCells="{len(mesh.cells)}">\n',
           '      <Points>\n',
           _data_array("", points, components=3),
           '      </Points>\n',
           '      <Cells>\n',
           _data_array("connectivity", connectivity, kind="Int64"),
           _data_array("offsets", offsets, kind="Int64"),
           _data_array("types", [cell_type] * len(mesh.cells), kind="UInt8"),
           '      </Cells>\n']

    if at_points:
        out.append('      <PointData>\n')
        for name, field in at_points.items():
            out.append(_data_array(_vtk_name(name, field), field.values,
                                   components=field.components, named=True))
        out.append('      </PointData>\n')

    # Cell data always exists, because the measures go out whether or not any
    # field lives on the cells. Every question worth asking of a field in
    # ParaView - the mean over the body, how much of it is over a limit - is a
    # measure-weighted one, and its calculator cannot weight by something the
    # file does not carry.
    out.append('      <CellData>\n')
    for name, field in at_cells.items():
        out.append(_data_array(_vtk_name(name, field), field.values,
                               components=field.components, named=True))
    out.append(_data_array("cell measure", mesh.measures))
    out.append('      </CellData>\n')

    out.append('    </Piece>\n  </UnstructuredGrid>\n</VTKFile>\n')
    text = "".join(out)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path


def _vtk_name(name, field):
    """A field's name with its units of meaning attached, not its signal path.

    ParaView shows this in a menu, so `temperature [local] on Fuel` is worth
    more than `engine_meshfem_per_step.temperature.mesh@Fuel`, and
    the kind matters: a reader who averages a 'total' field has the wrong
    number and nothing in the file would have told them.
    """
    import g4viz
    _block, quantity, _rank, body = g4viz.read_signal(name)
    where = f" on {field.body or body}" if (field.body or body) else ""
    return f"{quantity} [{field.kind}]{where}"


def write_series(directory, name, field_series, stem=None):
    """Every recorded instant of one field, plus the .pvd that plays them.

    Returns the path of the collection file. Open that one in ParaView and
    the run is a time series with a working play button; open a single .vtu
    and it is one frame.
    """
    os.makedirs(directory, exist_ok=True)
    stem = stem or _safe(name)
    entries = []
    for index, (moment, field) in enumerate(field_series):
        leaf = f"{stem}_{index:04d}.vtu"
        write_vtu(os.path.join(directory, leaf), {name: field})
        entries.append((moment, leaf))

    collection = os.path.join(directory, f"{stem}.pvd")
    with open(collection, "w", encoding="utf-8") as handle:
        handle.write('<?xml version="1.0"?>\n<VTKFile type="Collection" '
                     'version="1.0" byte_order="LittleEndian">\n'
                     '  <Collection>\n')
        for moment, leaf in entries:
            handle.write(f'    <DataSet timestep="{moment:.9g}" group="" '
                         f'part="0" file="{leaf}"/>\n')
        handle.write('  </Collection>\n</VTKFile>\n')
    return collection


def write_result(directory, result, names=None):
    """Every mesh field in a run, each as its own playable collection.

    Fields that are profiles rather than mesh fields are written as CSV
    beside them: a profile is cells along a line in the body's own 0-to-1
    coordinate and has no place in space to put in a .vtu, and inventing one
    would be the reduction this app spent five roadmap stages removing.
    """
    import g4viz
    os.makedirs(directory, exist_ok=True)
    written = []
    seen = set()
    for name in (names or result.field_names()):
        series = result.field_series(name)
        if not series:
            continue
        # One quantity published at two ranks is one field under two signal
        # names. Writing both gives a folder with two identical files in it
        # and a reader wondering which one is right.
        key = g4viz.identity(series[-1][1])
        if key in seen:
            continue
        seen.add(key)
        first = series[0][1]
        if hasattr(first, "mesh"):
            written.append(write_series(directory, name, series))
        else:
            leaf = os.path.join(directory, f"{_safe(name)}.csv")
            write_profile_csv(leaf, series)
            written.append(leaf)
    return written


def write_profile_csv(path, field_series):
    """A profile's whole history as one table: a row per cell per instant.

    Long rather than wide, because the cells of a profile can be renumbered
    between instants by a solver that refined them, and a wide table quietly
    puts two different places in one column when that happens.
    """
    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write("time_s,cell,from,to,centre,measure,value,kind\n")
        for moment, field in field_series:
            widths = field.widths()
            measures = field.measures or widths
            for index, value in enumerate(field.values):
                centre = field.edges[index] + widths[index] / 2.0
                handle.write(
                    f"{_cell(moment)},{index},{_cell(field.edges[index])},"
                    f"{_cell(field.edges[index + 1])},{_cell(centre)},"
                    f"{_cell(measures[index])},{_cell(value)},{field.kind}\n")
    return path


def write_series_csv(path, result, names=None):
    """The scalar histories, wide: a column per signal, a row per instant."""
    names = list(names or sorted(n for n in result.data
                                 if not n.startswith("_")))
    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write("time_s," + ",".join(_quote(n) for n in names) + "\n")
        for index, moment in enumerate(result.t):
            row = [_cell(moment)]
            for name in names:
                value = result.data[name][index]
                row.append("" if value != value else _cell(value))
            handle.write(",".join(row) + "\n")
    return path


def _quote(text):
    text = str(text)
    if any(c in text for c in ',"\n'):
        return '"' + text.replace('"', '""') + '"'
    return text


def _safe(name):
    """A signal name made into something a filesystem will accept."""
    keep = []
    for character in str(name):
        keep.append(character if (character.isalnum() or character in "-_.")
                    else "_")
    stem = "".join(keep).strip("._") or "field"
    return stem[:90]
