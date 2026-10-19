"""
g4openmc_app.py - an OpenMC model built from the app's own geometry (stage 8, M1b; Gate's ruling 3).

OpenMC's cells have always been wherever a connection's model file put them, written by hand by a case script, so a
body the app placed or a body that grew could not be followed. Here the cells are made from the bodies themselves:
each body of the geometry by constructive solid geometry - a box by six planes, a tube by its cylinders and two planes,
a sphere by its spheres - at the place the app puts it (`g4placement.absolute_centre`), a body nested in its mother cut
out of it, and the whole inside a void box whose faces are vacuum. Nothing here is physics: the materials, their
nuclides and the transport are the connection's and OpenMC's.

Every built point is one cell's: a body's cell is cut by every body below it (a child in a hollow mother's bore lies in
no region of the mother, so its grandmother and the void are cut by it too), and the void by every body (M1's review
33, AI1: the rod in a bore had been held by its cell and the void).

Refused by name: a turned body (no rotation in M1), a shape that is not a box, a tube or a sphere (a mesh or a CAD part
has no CSG here - that is DAGMC's, on Casper's word), a child that sticks out of its mother's outer surface (review 33,
AI2 - the compile cuts it by its part inside and says so, a Geant4 engine refuses it, and built whole it overlapped the
void), a body of the geometry the connection gives no material, and two bodies naming one cell. Standard library and
OpenMC only; imported by the OpenMC worker.
"""

import math

import g4placement

UNIT_CM = {"mm": 0.1, "cm": 1.0, "m": 100.0}
SHAPES = ("box", "tube", "sphere")
SCORES = {"neutron_flux": "flux", "heat_source": "heating-local", "power_density": "heating-local"}


class AppGeometryError(ValueError):
    """Why this geometry cannot be built as CSG here, in words the person can act on."""


def bodies(geometry):
    """[(name, shape, centre_cm, dims_cm, mother)] for every placed body, or a refusal. dims: box (hx, hy, hz); tube
    (rmax, rmin, half_z); sphere (rmax, rmin) - in cm."""
    volumes = list(g4placement.volumes(geometry))
    by_name = {v.get("name"): v for v in volumes}
    out = []
    for v in volumes:
        name = v.get("name")
        if g4placement.turned(v):
            raise AppGeometryError(f"{name} is turned; the transport geometry the app describes holds no rotation yet "
                                   f"(stage 8, M1) - state the body unturned")
        shape = v.get("shape")
        if shape not in SHAPES:
            raise AppGeometryError(f"{name} is a {shape}; the transport geometry is built from boxes, tubes and spheres, "
                                   f"and a {shape} has no constructive description here")
        s = UNIT_CM.get(v.get("unit", "cm"))
        if s is None:
            raise AppGeometryError(f"{name}: unit {v.get('unit')!r} is not mm, cm or m")
        p = v.get("params") or {}
        x, y, z = g4placement.absolute_centre(v, by_name)
        centre = (x * 100.0, y * 100.0, z * 100.0)
        if shape == "box":
            dims = (float(p["half_x"]) * s, float(p["half_y"]) * s, float(p["half_z"]) * s)
        elif shape == "tube":
            dims = (float(p["rmax"]) * s, float(p.get("rmin", 0.0)) * s, float(p["half_z"]) * s)
        else:
            dims = (float(p["rmax"]) * s, float(p.get("rmin", 0.0)) * s)
        mother = v.get("mother", "World")
        out.append((name, shape, centre, dims, mother if mother in by_name else None))
    found = {b[0]: b for b in out}
    for v in volumes:
        for target in g4placement.cuts_of(v):
            if target not in found:
                raise AppGeometryError(f"{v.get('name')} names {target} as a body it is cut out of, and there is no "
                                       f"such body")
            mine, theirs = found[v.get("name")], found[target]
            if (mine[1], theirs[1]) != ("tube", "tube") or mine[3][1]:
                raise AppGeometryError(f"{v.get('name')} names {target} as a body it is cut out of; a cut is built "
                                       f"here only for a solid tube out of a tube")
            if g4placement.tube_cut_volume(mine[2] + (mine[3][0], 0.0, mine[3][2]),
                                           theirs[2] + (theirs[3][0], theirs[3][1], theirs[3][2])) <= 0.0:
                raise AppGeometryError(f"{v.get('name')} names {target} as a body it is cut out of, and it does not "
                                       f"touch it")
    sticking = [f"{name} sticks out of {mother}" for name, shape, centre, dims, mother in out
                if mother is not None and not within(shape, centre, dims, *found[mother][1:4])]
    if sticking:
        raise AppGeometryError(f"{'; '.join(sticking)}: the transport geometry takes a body wholly inside its mother's "
                               f"outer surface - place it beside, or inside wholly")
    return out


def within(shape, centre, dims, m_shape, m_centre, m_dims, tolerance=1e-9):
    """Whether a body lies wholly inside its mother's OUTER surface (its bore, if any, is the mother's to leave empty
    or to hold a child): exact for every pair of box, tube and sphere, all unturned with the z axis as the tubes'."""
    eps = tolerance * max([abs(c) for c in centre + m_centre] + list(dims) + list(m_dims) + [1.0])
    if shape == "box":
        hx, hy, hz = dims
        # A box is convex, and so is every mother's outer surface: its eight corners inside is the box inside.
        corners = [(centre[0] + sx * hx, centre[1] + sy * hy, centre[2] + sz * hz)
                   for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
        return all(_inside_point(p, m_shape, m_centre, m_dims, eps) for p in corners)
    if shape == "tube":
        r, hz = dims[0], dims[2]
        z_low, z_high = centre[2] - hz, centre[2] + hz
        if m_shape == "box":
            return (all(abs(centre[k] - m_centre[k]) + r <= m_dims[k] + eps for k in (0, 1))
                    and z_low >= m_centre[2] - m_dims[2] - eps and z_high <= m_centre[2] + m_dims[2] + eps)
        d = math.hypot(centre[0] - m_centre[0], centre[1] - m_centre[1])
        if m_shape == "tube":
            return (d + r <= m_dims[0] + eps and z_low >= m_centre[2] - m_dims[2] - eps
                    and z_high <= m_centre[2] + m_dims[2] + eps)
        # sphere: the farthest points are on the end rims, at (d + r) across and the farther end along
        along = max(abs(z_low - m_centre[2]), abs(z_high - m_centre[2]))
        return math.hypot(d + r, along) <= m_dims[0] + eps
    r = dims[0]
    if m_shape == "box":
        return all(abs(centre[k] - m_centre[k]) + r <= m_dims[k] + eps for k in range(3))
    if m_shape == "tube":
        d = math.hypot(centre[0] - m_centre[0], centre[1] - m_centre[1])
        return (d + r <= m_dims[0] + eps and centre[2] - r >= m_centre[2] - m_dims[2] - eps
                and centre[2] + r <= m_centre[2] + m_dims[2] + eps)
    return math.dist(centre, m_centre) + r <= m_dims[0] + eps


def _inside_point(p, shape, centre, dims, eps):
    if shape == "box":
        return all(abs(p[k] - centre[k]) <= dims[k] + eps for k in range(3))
    if shape == "tube":
        return (math.hypot(p[0] - centre[0], p[1] - centre[1]) <= dims[0] + eps
                and abs(p[2] - centre[2]) <= dims[2] + eps)
    return math.dist(p, centre) <= dims[0] + eps


def _region(openmc, shape, centre, dims):
    x0, y0, z0 = centre
    if shape == "box":
        hx, hy, hz = dims
        return (+openmc.XPlane(x0 - hx) & -openmc.XPlane(x0 + hx) & +openmc.YPlane(y0 - hy)
                & -openmc.YPlane(y0 + hy) & +openmc.ZPlane(z0 - hz) & -openmc.ZPlane(z0 + hz))
    if shape == "tube":
        rmax, rmin, hz = dims
        region = -openmc.ZCylinder(x0=x0, y0=y0, r=rmax) & +openmc.ZPlane(z0 - hz) & -openmc.ZPlane(z0 + hz)
        return region & +openmc.ZCylinder(x0=x0, y0=y0, r=rmin) if rmin > 0 else region
    rmax, rmin = dims
    region = -openmc.Sphere(x0=x0, y0=y0, z0=z0, r=rmax)
    return region & +openmc.Sphere(x0=x0, y0=y0, z0=z0, r=rmin) if rmin > 0 else region


def _extent(shape, centre, dims):
    if shape == "box":
        return [(centre[k] - dims[k], centre[k] + dims[k]) for k in range(3)]
    r = dims[0]
    if shape == "tube":
        return [(centre[0] - r, centre[0] + r), (centre[1] - r, centre[1] + r),
                (centre[2] - dims[2], centre[2] + dims[2])]
    return [(centre[k] - r, centre[k] + r) for k in range(3)]


def build_model(openmc, geometry, options):
    """The openmc.Model of the app's bodies, with the connection's materials (by material_id, filled later by the
    bridge as for a model file), cells, a vacuum-bounded void around them, eigenvalue settings with a point source at
    the first transported body's centre, and the connection's tallies by id on each body's cell."""
    mapping = options.get("regions") or {}
    described = bodies(geometry)
    names = [b[0] for b in described]
    unmapped = [n for n in names if n not in mapping]
    if unmapped:
        raise AppGeometryError(f"{', '.join(unmapped)}: a body of the geometry the connection gives no material - name "
                               f"each body under regions, with its material_id")
    materials, cells, by_cell = {}, {}, {}
    regions = {}
    for name, shape, centre, dims, _mother in described:
        regions[name] = _region(openmc, shape, centre, dims)
    # The bodies each body is cut out of beyond its mother (stage 8, M2-6 (b)), by their solid shape.
    cut_by = {}
    for v in g4placement.volumes(geometry):
        for target in g4placement.cuts_of(v):
            cut_by.setdefault(target, []).append(v.get("name"))
    for name, shape, centre, dims, mother in described:
        entry = mapping[name]
        if entry.get("void"):
            # A body that holds nothing - a heat pipe's vapour space (stage 8, M2-6 (g)): its own cell, no material.
            if any(k in entry for k in ("material_id", "nuclides", "elements")):
                raise AppGeometryError(f"{name} is stated void and given matter: state one or the other")
            region = regions[name]
            for below in _below(name, described):
                region = region & ~regions[below]
            for cutter in cut_by.get(name, ()):
                region = region & ~regions[cutter]
            cell_id = int(entry.get("cell_id", len(cells) + 1))
            if cell_id in by_cell:
                raise AppGeometryError(f"{name} and {by_cell[cell_id]} both name cell {cell_id}")
            by_cell[cell_id] = name
            cells[name] = openmc.Cell(cell_id=cell_id, name=name, fill=None, region=region)
            continue
        mid = int(entry["material_id"])
        if mid not in materials:
            # The connection's own nuclides or elements, and a stated 1 g/cm3, so the model is whole on its own - a
            # volume measurement runs it before any transport (cells_volume). The transport's model is rebuilt with
            # the body's live density and composition by the bridge (openmc_model), as for a model file.
            material = openmc.Material(material_id=mid, name=name)
            for nuclide, fraction in (entry.get("nuclides") or {}).items():
                material.add_nuclide(str(nuclide), float(fraction), "ao")
            for element, fraction in (entry.get("elements") or {}).items():
                material.add_element(str(element), float(fraction), "ao")
            material.set_density("g/cm3", 1.0)
            materials[mid] = material
        region = regions[name]
        for below in _below(name, described):
            region = region & ~regions[below]
        for cutter in cut_by.get(name, ()):
            region = region & ~regions[cutter]
        cell_id = int(entry.get("cell_id", len(cells) + 1))
        if cell_id in by_cell:
            raise AppGeometryError(f"{name} and {by_cell[cell_id]} both name cell {cell_id}")
        by_cell[cell_id] = name
        cells[name] = openmc.Cell(cell_id=cell_id, name=name, fill=materials[mid], region=region)
    # A nuclide the library does not hold is refused here, by name, before anything runs - the volume measurement
    # and the transport both build through this (Gate's C2(d)): never left for OpenMC to stop on.
    library = options.get("cross_sections")
    if library:
        for mid, material in sorted(materials.items()):
            short = lacking(material.get_nuclides(), library)
            if short:
                raise AppGeometryError(f"{material.name} needs {', '.join(short)}, which the nuclear data library "
                                       f"{library} does not hold; it is refused rather than approximated by a neighbour")
    lows, highs = [min(e[k][0] for e in (_extent(*b[1:4]) for b in described)) for k in range(3)], \
                  [max(e[k][1] for e in (_extent(*b[1:4]) for b in described)) for k in range(3)]
    margin = max(h - l for l, h in zip(lows, highs)) * 0.05 + 1.0
    box = (+openmc.XPlane(lows[0] - margin, boundary_type="vacuum") & -openmc.XPlane(highs[0] + margin, boundary_type="vacuum")
           & +openmc.YPlane(lows[1] - margin, boundary_type="vacuum") & -openmc.YPlane(highs[1] + margin, boundary_type="vacuum")
           & +openmc.ZPlane(lows[2] - margin, boundary_type="vacuum") & -openmc.ZPlane(highs[2] + margin, boundary_type="vacuum"))
    void = box
    for name in names:
        # Every body, not the top-level ones alone: a child in a hollow mother's bore lies in no region of its mother.
        void = void & ~regions[name]
    void_id = max(by_cell) + 1
    universe = openmc.Universe(cells=list(cells.values()) + [openmc.Cell(cell_id=void_id, name="void", region=void)])
    settings = openmc.Settings()
    settings.run_mode = "eigenvalue"
    first = (options.get("where") or names)[0]
    centre = next(b[2] for b in described if b[0] == first)
    settings.source = openmc.IndependentSource(space=openmc.stats.Point(centre))
    tallies, made = [], set()
    for name in names:
        for quantity, tally_id in (mapping[name].get("tallies") or {}).items():
            tally_id = int(tally_id)
            if quantity not in SCORES:
                raise AppGeometryError(f"{name}: no tally is made here for {quantity}")
            if tally_id in made:
                continue
            made.add(tally_id)
            tally = openmc.Tally(tally_id=tally_id)
            tally.filters = [openmc.CellFilter(cells[name])]
            tally.scores = [SCORES[quantity]]
            tallies.append(tally)
    return openmc.Model(openmc.Geometry(universe), openmc.Materials(list(materials.values())), settings,
                        openmc.Tallies(tallies))


def _below(name, described):
    """Every body whose chain of mothers passes through `name`, nearest first: the bodies its cell is cut by."""
    mothers = {b[0]: b[4] for b in described}
    out = []
    for other in mothers:
        up = mothers[other]
        while up is not None:
            if up == name:
                out.append(other)
                break
            up = mothers.get(up)
    return out


def held_temperatures(material_nuclides, cross_sections):
    """{nuclide: [kelvin, ...]} - the temperature points the library's own file for each nuclide holds (its kTs
    group), the file found where the library's cross_sections.xml says it is (stage 8, M2-6 (c))."""
    import os
    import xml.etree.ElementTree as ET
    import h5py
    root = ET.parse(cross_sections).getroot()
    stated = root.findtext("directory")
    base = stated if stated and os.path.isabs(stated) else os.path.join(os.path.dirname(cross_sections), stated or "")
    paths = {}
    for entry in root.iter("library"):
        if entry.get("type") == "neutron":
            for name in (entry.get("materials") or "").split():
                path = entry.get("path")
                paths[name] = path if os.path.isabs(path) else os.path.join(base, path)
    out = {}
    for nuclide in material_nuclides:
        with h5py.File(paths[nuclide], "r") as h:
            out[nuclide] = sorted(float(k.rstrip("K")) for k in h[nuclide]["kTs"].keys())
    return out


def thermal_table(table, cross_sections):
    """{"path", "nuclides", "kelvins"} of an S(alpha,beta) table the library's xml lists (type thermal) - the nuclides
    it is for and the temperatures it holds, read from its own file (stage 8, M2-6 (f)) - or a refusal by name."""
    import os
    import xml.etree.ElementTree as ET
    import h5py
    root = ET.parse(cross_sections).getroot()
    stated = root.findtext("directory")
    base = stated if stated and os.path.isabs(stated) else os.path.join(os.path.dirname(cross_sections), stated or "")
    for entry in root.iter("library"):
        if entry.get("type") == "thermal" and table in (entry.get("materials") or "").split():
            path = entry.get("path")
            path = path if os.path.isabs(path) else os.path.join(base, path)
            with h5py.File(path, "r") as h:
                group = h[table]
                nuclides = [n.decode() if isinstance(n, bytes) else str(n) for n in group.attrs["nuclides"]]
                kelvins = sorted(float(k.rstrip("K")) for k in group["kTs"].keys())
            return {"path": path, "nuclides": nuclides, "kelvins": kelvins}
    raise AppGeometryError(f"thermal_scattering names {table}, which the library {cross_sections} does not hold")


def lacking(material_nuclides, cross_sections):
    """The nuclides a model needs that the library at `cross_sections` does not hold, sorted (C2(d))."""
    import xml.etree.ElementTree as ET
    held = set()
    for entry in ET.parse(cross_sections).getroot():
        if entry.get("type") == "neutron":
            held.update((entry.get("materials") or "").split())
    return sorted(set(material_nuclides) - held)
