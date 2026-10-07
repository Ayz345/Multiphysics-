"""
g4gen.py - Geant4 C++ project generator.

Takes a plain-Python configuration (dicts/lists - no GUI dependencies) and writes
a complete, buildable Geant4 project.

Supported features:
  * Geometry: box, sphere (with inner radius -> shells), tube (with inner radius).
    Volumes can be nested via a "mother" volume, and helper functions build
    concentric layered spheres/cylinders.
  * Materials: NIST database materials, plus custom materials defined from
    elements built out of specific isotopes with user-set abundances (i.e.
    enrichment / isotope concentration).
  * Physics: reference physics lists via G4PhysListFactory.
  * Source: G4ParticleGun.
  * Run control: fixed number of events, OR "run until particle X is produced"
    (implemented with a G4UserStackingAction that inspects secondaries and
    soft-aborts the run). Also supports counting and killing named particles.

Call generate_project(config, outdir). Nothing is written on import.
"""

import os
import math
import re
import shutil
import textwrap

import g4placement

VALID_SHAPES = ("box", "sphere", "tube", "mesh")

NIST_MATERIALS = [
    "G4_AIR", "G4_Galactic", "G4_WATER", "G4_Pb", "G4_Fe", "G4_Cu", "G4_Al",
    "G4_Au", "G4_W", "G4_Si", "G4_CONCRETE", "G4_BONE_COMPACT_ICRU",
    "G4_TISSUE_SOFT_ICRU", "G4_POLYETHYLENE", "G4_PLEXIGLASS", "G4_STAINLESS-STEEL",
    "G4_Graphite", "G4_SODIUM_IODIDE", "G4_BGO", "G4_Ge", "G4_Ar", "G4_He",
    "G4_U", "G4_B", "G4_Li", "G4_Be", "G4_Cd", "G4_Gd", "G4_PARAFFIN",
]

# These must be reference physics list names that G4PhysListFactory recognizes.
# EM constructor names (e.g. G4EmStandardPhysics_option4) are NOT valid here:
# passing one returns nullptr and crashes at startup.
PHYSICS_LISTS = [
    "FTFP_BERT", "QBBC", "QGSP_BERT", "QGSP_BERT_HP", "QGSP_BIC",
    "QGSP_BIC_HP", "FTFP_BERT_HP", "FTFP_INCLXX", "QGSP_BERT_EMV", "QGSP_BERT_EMZ",
]

COMMON_PARTICLES = [
    "e-", "e+", "gamma", "proton", "neutron", "mu-", "mu+",
    "alpha", "pi+", "pi-", "pi0", "kaon+", "kaon-", "kaon0L", "deuteron",
    "triton", "He3", "geantino",
]

# Particles worth offering as "stop when this is created" / "count this" targets.
TRACKABLE_PARTICLES = [
    "pi0", "pi+", "pi-", "gamma", "neutron", "proton", "e-", "e+",
    "mu-", "mu+", "kaon+", "kaon-", "kaon0L", "alpha", "deuteron", "triton",
]

# A few isotopes users commonly want to enrich, as GUI presets:
# name -> (Z, A, atomic mass in g/mole)
COMMON_ISOTOPES = {
    "U-235":  (92, 235, 235.0439),
    "U-238":  (92, 238, 238.0508),
    "B-10":   (5, 10, 10.0129),
    "B-11":   (5, 11, 11.0093),
    "Li-6":   (3, 6, 6.0151),
    "Li-7":   (3, 7, 7.0160),
    "Gd-155": (64, 155, 154.9226),
    "Gd-157": (64, 157, 156.9240),
    "H-1":    (1, 1, 1.0078),
    "H-2":    (1, 2, 2.0141),
    "C-12":   (6, 12, 12.0000),
    "C-13":   (6, 13, 13.0034),
    "Pu-239": (94, 239, 239.0522),
    "Cd-113": (48, 113, 112.9044),
}


def default_config():
    """A small but complete example configuration."""
    return {
        "project_name": "MySimulation",
        "world": {"half_x": 1.0, "half_y": 1.0, "half_z": 1.0, "unit": "m", "material": "G4_AIR"},
        "custom_materials": [],
        "volumes": [
            {
                "name": "Target",
                "shape": "box",
                "params": {"half_x": 5.0, "half_y": 5.0, "half_z": 1.0},
                "unit": "cm",
                "material": "G4_WATER",
                "mother": "World",
                "pos": {"x": 0.0, "y": 0.0, "z": 0.0},
                "pos_unit": "cm",
                "color": "0.2 0.5 1.0 0.5",
                "sensitive": True,
            }
        ],
        "source": {
            "particle": "e-",
            "energy": 6.0,
            "energy_unit": "MeV",
            "pos": {"x": 0.0, "y": 0.0, "z": -10.0},
            "pos_unit": "cm",
            "dir": {"x": 0.0, "y": 0.0, "z": 1.0},
        },
        "physics_list": "FTFP_BERT",
        "n_events": 1000,
        "run_control": {
            "mode": "fixed",          # "fixed" or "until_particle"
            "target_particle": "pi0",  # used when mode == "until_particle"
            "max_events": 100000,      # safety cap for until_particle mode
            "count_particles": [],     # names to tally per run
            "kill_particles": [],      # names to kill on creation (saves CPU)
        },
    }


# ---------------------------------------------------------------------------
# Helpers for building layered geometry (used by the GUI).
# ---------------------------------------------------------------------------

def make_layered_sphere(prefix, layers, center=None, pos_unit="cm", unit="cm",
                        mother="World"):
    """
    Build a list of volume dicts forming concentric spherical shells.

    `layers` is a list of dicts: {"thickness": float, "material": str,
                                  "color": str, "sensitive": bool}
    The first layer is a solid core (inner radius 0); each subsequent layer is a
    shell wrapped around the previous one. Shells are siblings placed in the same
    mother (they don't overlap), which keeps the geometry simple and valid.

    Returns a list of volume dicts ready to append to config["volumes"].
    """
    center = center or {"x": 0.0, "y": 0.0, "z": 0.0}
    volumes = []
    rmin = 0.0
    for i, layer in enumerate(layers, start=1):
        rmax = rmin + float(layer["thickness"])
        volumes.append({
            "name": f"{prefix}_L{i}",
            "shape": "sphere",
            "params": {"rmin": rmin, "rmax": rmax},
            "unit": unit,
            "material": layer["material"],
            "mother": mother,
            "pos": dict(center),
            "pos_unit": pos_unit,
            "color": layer.get("color", "0.5 0.5 0.5 0.4"),
            "sensitive": bool(layer.get("sensitive", False)),
        })
        rmin = rmax
    return volumes


def make_layered_tube(prefix, layers, half_z, center=None, pos_unit="cm",
                      unit="cm", mother="World"):
    """Same idea as make_layered_sphere, but concentric cylindrical shells."""
    center = center or {"x": 0.0, "y": 0.0, "z": 0.0}
    volumes = []
    rmin = 0.0
    for i, layer in enumerate(layers, start=1):
        rmax = rmin + float(layer["thickness"])
        volumes.append({
            "name": f"{prefix}_L{i}",
            "shape": "tube",
            "params": {"rmin": rmin, "rmax": rmax, "half_z": float(half_z)},
            "unit": unit,
            "material": layer["material"],
            "mother": mother,
            "pos": dict(center),
            "pos_unit": pos_unit,
            "color": layer.get("color", "0.5 0.5 0.5 0.4"),
            "sensitive": bool(layer.get("sensitive", False)),
        })
        rmin = rmax
    return volumes


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _sanitize(name):
    """Turn an arbitrary name into a safe C++ identifier fragment."""
    return re.sub(r"\W", "_", name)


def _mat_var(name):
    return "mat_" + _sanitize(name)


def _custom_material_names(config):
    return [m["name"] for m in config.get("custom_materials", [])]


def all_material_names(config):
    """Every material name selectable for a volume (NIST + user-defined)."""
    return list(NIST_MATERIALS) + _custom_material_names(config)


def _app_shapes():
    """The shapes the app places that this generator has no solid for: a CAD
    part's (`g4cad.SHAPES`)."""
    import g4cad
    return tuple(g4cad.SHAPES)


def _validate(config, writes=True):
    """Why this generator cannot write `config` as a Geant4 project: a list of
    reasons, [] where it can.

    With `writes` False, what is wrong with the geometry itself and nothing
    this generator refuses for being this generator: a body a rule repeats
    (it writes each body once), a turned body (it places every body unturned)
    and a shape it has no solid for (a CAD part) are the generator's own, not
    faults of a geometry. That is the check the "describe it in words" door
    holds a proposal to (`g4modeldraft`), which had been discarding every
    change to a geometry holding any of the three (stage 6b, review 8, B8)."""
    errors = []
    name = (config.get("project_name") or "").strip()
    if not name:
        errors.append("Project name is required.")
    elif not name.replace("_", "").isalnum():
        errors.append("Project name should be alphanumeric/underscore only.")

    w = config.get("world", {})
    for key in ("half_x", "half_y", "half_z"):
        if float(w.get(key, 0)) <= 0:
            errors.append(f"World {key} must be > 0.")

    known_materials = set(all_material_names(config))

    # Custom materials
    seen_mat = set()
    for m in config.get("custom_materials", []):
        mname = m.get("name", "").strip()
        if not mname:
            errors.append("Every custom material needs a name.")
            continue
        if mname in seen_mat:
            errors.append(f"Duplicate custom material name: {mname}")
        seen_mat.add(mname)
        try:
            density = float(m.get("density", 0))
            if not math.isfinite(density) or density <= 0:
                raise ValueError()
        except (TypeError, ValueError):
            errors.append(f"Material '{mname}': density must be finite and > 0.")
        if "temperature" in m:
            try:
                temperature = float(m["temperature"])
                if not math.isfinite(temperature) or temperature <= 0:
                    raise ValueError()
            except (TypeError, ValueError):
                errors.append(f"Material '{mname}': temperature must be finite and > 0 K.")
        if m.get("phase", "undefined") not in ("solid", "liquid", "gas", "undefined"):
            errors.append(f"Material '{mname}': phase must be solid, liquid, gas or undefined.")
        elements = m.get("elements", [])
        if not elements:
            errors.append(f"Material '{mname}' needs at least one element.")
        if any("mass_fraction" in element for element in elements):
            try:
                fractions = [float(element["mass_fraction"]) for element in elements]
                if not all(math.isfinite(f) and f > 0 for f in fractions) or \
                        not math.isclose(sum(fractions), 1.0, rel_tol=1e-8, abs_tol=1e-12):
                    raise ValueError()
            except (KeyError, ValueError, TypeError):
                errors.append(f"Material '{mname}': all element mass fractions must be "
                              "finite, positive and sum to one.")
        for e in elements:
            if not e.get("symbol"):
                errors.append(f"Material '{mname}': every element needs a symbol.")
            elif "mass_fraction" not in e and "natoms" not in e:
                # Refused here, before anything is made, as well as where the
                # code is written (Reviewer's G1 on M0c, stage 7b M1a).
                errors.append(f"Material '{mname}', element '{e['symbol']}' states no "
                              "amount - give natoms or mass_fraction.")
            isotopes = e.get("isotopes", [])
            if isotopes:
                total = sum(float(i.get("abundance", 0)) for i in isotopes)
                if abs(total - 100.0) > 0.01:
                    errors.append(
                        f"Material '{mname}', element '{e.get('symbol')}': isotope "
                        f"abundances sum to {total:.2f}%, must total 100%.")
                for i in isotopes:
                    if int(i.get("Z", 0)) <= 0 or int(i.get("A", 0)) <= 0:
                        errors.append(f"Material '{mname}': isotope needs valid Z and A.")

    # Volumes. A body a rule repeats is refused by the name somebody wrote,
    # once, and the rest checked as written (stage 6b, M3c; Gate's C3).
    repeated = (g4placement.refuse_repeated(
        g4placement.described(config), "the Geant4 generator",
        "writes each body once, as a volume of its own") if writes else "")
    if repeated:
        errors.append(repeated)
    try:
        bodies = (g4placement.described(config) if repeated
                  else g4placement.volumes(config))
    except g4placement.PlacementError as error:
        # a geometry that cannot be placed says so in its own words
        errors.append(str(error))
        bodies = g4placement.described(config)
    shapes = VALID_SHAPES if writes else VALID_SHAPES + _app_shapes()
    names_seen = {"World"}
    volume_names = [v.get("name") for v in bodies]
    for v in bodies:
        vname = v.get("name")
        if not vname:
            errors.append("Every volume needs a name.")
            continue
        if vname in names_seen:
            errors.append(f"Duplicate volume name: {vname}")
        names_seen.add(vname)
        refused = (g4placement.refuse_turned(
            [v], "the Geant4 generator", "places every body unturned")
            if writes else "")
        if refused:
            errors.append(refused)

        shape = v.get("shape")
        if shape not in shapes:
            errors.append(f"Volume '{vname}' has unsupported shape '{shape}'.")
        else:
            p = v.get("params", {})
            if shape == "box":
                for k in ("half_x", "half_y", "half_z"):
                    if float(p.get(k, 0)) <= 0:
                        errors.append(f"Volume '{vname}': {k} must be > 0.")
            elif shape == "sphere":
                rmin, rmax = float(p.get("rmin", 0)), float(p.get("rmax", 0))
                if rmax <= 0:
                    errors.append(f"Volume '{vname}': outer radius must be > 0.")
                if rmin < 0:
                    errors.append(f"Volume '{vname}': inner radius cannot be negative.")
                if rmin >= rmax:
                    errors.append(f"Volume '{vname}': inner radius must be < outer radius.")
            elif shape == "tube":
                rmin, rmax = float(p.get("rmin", 0)), float(p.get("rmax", 0))
                if rmax <= 0:
                    errors.append(f"Volume '{vname}': outer radius must be > 0.")
                if rmin < 0:
                    errors.append(f"Volume '{vname}': inner radius cannot be negative.")
                if rmin >= rmax:
                    errors.append(f"Volume '{vname}': inner radius must be < outer radius.")
                if float(p.get("half_z", 0)) <= 0:
                    errors.append(f"Volume '{vname}': half-length must be > 0.")
            elif shape == "mesh":
                if not p.get("file"):
                    errors.append(f"Volume '{vname}': no mesh file given.")
                elif not os.path.isfile(p["file"]):
                    errors.append(f"Volume '{vname}': the mesh file is missing "
                                  f"({p['file']}).")
                if float(p.get("scale", 1.0)) <= 0:
                    errors.append(f"Volume '{vname}': the mesh scale must be > 0.")

        if v.get("material") not in known_materials:
            errors.append(f"Volume '{vname}' uses unknown material '{v.get('material')}'.")

        mother = v.get("mother", "World")
        if mother != "World" and mother not in volume_names:
            errors.append(f"Volume '{vname}' has unknown mother volume '{mother}'.")
        if mother == vname:
            errors.append(f"Volume '{vname}' cannot be its own mother.")

    if w.get("material") not in known_materials:
        errors.append(f"World uses unknown material '{w.get('material')}'.")

    src = config.get("source", {})
    if not src.get("particle"):
        errors.append("A source particle is required.")
    if float(src.get("energy", 0)) <= 0:
        errors.append("Source energy must be > 0.")

    rc = config.get("run_control", {})
    if rc.get("mode") == "until_particle":
        if not rc.get("target_particle"):
            errors.append("Stop-on-particle mode needs a target particle.")
        if int(rc.get("max_events", 0)) <= 0:
            errors.append("Max events (safety cap) must be > 0.")
    else:
        if int(config.get("n_events", 0)) <= 0:
            errors.append("Number of events must be > 0.")

    return errors


def _solid_decl(vol):
    """Return the G4VSolid constructor line for one volume."""
    name, shape, p = vol["name"], vol["shape"], vol["params"]
    u = vol["unit"]
    if shape == "box":
        return (f'auto* solid{name} = new G4Box("{name}", '
                f'{p["half_x"]}*{u}, {p["half_y"]}*{u}, {p["half_z"]}*{u});')
    if shape == "sphere":
        return (f'auto* solid{name} = new G4Sphere("{name}", '
                f'{p.get("rmin", 0.0)}*{u}, {p["rmax"]}*{u}, '
                f'0., 360.*deg, 0., 180.*deg);')
    if shape == "tube":
        return (f'auto* solid{name} = new G4Tubs("{name}", '
                f'{p.get("rmin", 0.0)}*{u}, {p["rmax"]}*{u}, '
                f'{p["half_z"]}*{u}, 0., 360.*deg);')
    if shape == "mesh":
        # The facets live in an STL file beside the binary rather than in this
        # source: a CAD body runs to hundreds of thousands of triangles, which
        # would make an unusable source file and a very slow compile.
        stl = os.path.basename(p.get("stl_name") or (_sanitize(name) + ".stl"))
        return (f'auto* solid{name} = LoadMeshSolid("{name}", '
                f'"meshes/{stl}", {float(p.get("scale", 1.0))}*mm);')
    raise ValueError(f"Unsupported shape: {shape}")


# ---------------------------------------------------------------------------
# Detector construction
# ---------------------------------------------------------------------------

def _gen_custom_material_code(config):
    """C++ lines defining user-specified materials from isotopes/elements."""
    lines = []
    for m in config.get("custom_materials", []):
        mname = m["name"]
        mvar = _mat_var(mname)
        tag = _sanitize(mname)
        lines.append(f'  // ---- Custom material: {mname} ----')

        el_vars = []
        for idx, e in enumerate(m.get("elements", []), start=1):
            sym = e["symbol"]
            el_var = f"el_{tag}_{_sanitize(sym)}{idx}"
            isotopes = e.get("isotopes", [])
            if isotopes:
                el_name = e.get("name") or f"{mname}_{sym}"
                for iso in isotopes:
                    iso_var = f"iso_{tag}_{_sanitize(sym)}{idx}_{int(iso['A'])}"
                    lines.append(
                        f'  auto* {iso_var} = new G4Isotope("{sym}{int(iso["A"])}", '
                        f'{int(iso["Z"])}, {int(iso["A"])}, {float(iso["mass"])}*g/mole);')
                lines.append(
                    f'  auto* {el_var} = new G4Element("{el_name}", "{sym}", '
                    f'{len(isotopes)});')
                for iso in isotopes:
                    iso_var = f"iso_{tag}_{_sanitize(sym)}{idx}_{int(iso['A'])}"
                    lines.append(
                        f'  {el_var}->AddIsotope({iso_var}, '
                        f'{float(iso["abundance"])}*perCent);')
            else:
                # Natural isotopic composition straight from the NIST database.
                lines.append(f'  auto* {el_var} = nist->FindOrBuildElement("{sym}");')
            if "mass_fraction" not in e and "natoms" not in e:
                # Never one atom by default (stage 7b, the C7 mends): the app's
                # own writers always state natoms, so only a hand-made config
                # gets here.
                raise ValueError(
                    f"element {sym} of material {mname} states no amount - give "
                    f"natoms or mass_fraction")
            amount = (repr(float(e["mass_fraction"])) if "mass_fraction" in e
                      else str(int(e["natoms"])))
            el_vars.append((el_var, amount))

        state = {"solid": "kStateSolid", "liquid": "kStateLiquid", "gas": "kStateGas",
                 "undefined": "kStateUndefined"}[m.get("phase", "undefined")]
        thermodynamic = ""
        if "phase" in m or "temperature" in m:
            thermodynamic = f', {state}, {float(m.get("temperature", 293.15))}*kelvin'
        lines.append(
            f'  auto* {mvar} = new G4Material("{mname}", '
            f'{float(m["density"])}*g/cm3, {len(el_vars)}{thermodynamic});')
        for el_var, amount in el_vars:
            lines.append(f'  {mvar}->AddElement({el_var}, {amount});')
        lines.append("")
    return lines


def _mesh_volumes(config):
    return [v for v in g4placement.volumes(config) if v.get("shape") == "mesh"]


def _gen_mesh_loader_hh():
    return textwrap.dedent("""\
        #ifndef MESH_LOADER_HH
        #define MESH_LOADER_HH

        #include "G4VSolid.hh"
        #include "globals.hh"

        /// Build a tessellated solid from a binary STL file.
        ///
        /// The file holds millimetres by convention - the exporter's units were
        /// applied when it was written - and `unit` scales them into Geant4's
        /// internal length. Returns a solid with no facets if the file cannot be
        /// read, and says so on stderr, so a missing mesh fails loudly at
        /// construction rather than quietly becoming a hole in the geometry.
        G4VSolid* LoadMeshSolid(const G4String& name, const G4String& path,
                                G4double unit);

        #endif
        """)


def _gen_mesh_loader_cc():
    return textwrap.dedent("""\
        #include "MeshLoader.hh"
        #include "G4TessellatedSolid.hh"
        #include "G4TriangularFacet.hh"
        #include "G4ThreeVector.hh"
        #include "G4Exception.hh"
        #include <cstdint>
        #include <fstream>
        #include <iostream>

        // Binary STL: an 80 byte header, a 32-bit facet count, then 50 bytes per
        // facet - a normal and three vertices as floats, plus two spare bytes.
        // The stored normal is ignored; plenty of exporters get it wrong, and
        // G4TriangularFacet works it out from the winding anyway.

        G4VSolid* LoadMeshSolid(const G4String& name, const G4String& path,
                                G4double unit)
        {
          // Where the mesh sits depends on which generator built the project, so
          // try the places it can reasonably be before giving up.
          const G4String candidates[] = {path, "../" + path, "../../" + path};
          std::ifstream in;
          G4String used;
          for (const auto& candidate : candidates) {
            in.open(candidate, std::ios::binary);
            if (in) { used = candidate; break; }
            in.clear();
          }
          if (!in) {
            G4Exception("LoadMeshSolid", "MeshMissing", FatalException,
                        ("cannot open the mesh file " + path).c_str());
            return nullptr;
          }

          auto* solid = new G4TessellatedSolid(name);

          char header[80];
          in.read(header, 80);
          std::uint32_t facets = 0;
          in.read(reinterpret_cast<char*>(&facets), 4);
          if (!in) {
            G4Exception("LoadMeshSolid", "MeshFormat", FatalException,
                        (used + " is not a binary STL").c_str());
            return nullptr;
          }

          std::uint32_t added = 0;
          for (std::uint32_t i = 0; i < facets; ++i) {
            float v[12];
            in.read(reinterpret_cast<char*>(v), sizeof(float) * 12);
            char spare[2];
            in.read(spare, 2);
            if (!in) break;

            G4ThreeVector a(v[3] * unit, v[4] * unit, v[5] * unit);
            G4ThreeVector b(v[6] * unit, v[7] * unit, v[8] * unit);
            G4ThreeVector c(v[9] * unit, v[10] * unit, v[11] * unit);

            // A facet with two coincident corners has no area. Geant4 rejects
            // it anyway; skipping it here keeps the warning stream readable.
            if ((a - b).mag2() == 0 || (b - c).mag2() == 0 || (a - c).mag2() == 0)
              continue;

            solid->AddFacet(new G4TriangularFacet(a, b, c, ABSOLUTE));
            ++added;
          }
          // An empty tessellated solid does not merely give wrong answers -
          // Geant4 walks off the end of its facet list the first time anything
          // asks for its extent. Stop here instead.
          if (added == 0) {
            G4Exception("LoadMeshSolid", "MeshEmpty", FatalException,
                        (used + " contains no usable facets").c_str());
            return nullptr;
          }
          solid->SetSolidClosed(true);

          std::cout << "  Mesh " << name << ": " << added << " of " << facets
                    << " facets from " << used << "\\n";
          return solid;
        }
        """)


def _gen_detector_hh(config):
    return textwrap.dedent(f"""\
        #ifndef DETECTOR_CONSTRUCTION_HH
        #define DETECTOR_CONSTRUCTION_HH

        #include "G4VUserDetectorConstruction.hh"
        #include "globals.hh"

        class G4VPhysicalVolume;

        /// Builds the geometry described in the {config['project_name']} configuration.
        /// Generated by the Geant4 Project Builder - edit freely, this is your code now.
        class DetectorConstruction : public G4VUserDetectorConstruction
        {{
          public:
            DetectorConstruction() = default;
            ~DetectorConstruction() override = default;

            G4VPhysicalVolume* Construct() override;
        }};

        #endif
        """)


def _gen_detector_cc(config):
    lines = [
        '#include "DetectorConstruction.hh"',
        '#include "G4NistManager.hh"',
        '#include "G4Material.hh"',
        '#include "G4Element.hh"',
        '#include "G4Isotope.hh"',
        '#include "G4Box.hh"',
        '#include "G4Sphere.hh"',
        '#include "G4Tubs.hh"',
    ]
    if _mesh_volumes(config):
        lines.append('#include "MeshLoader.hh"')
    lines += [
        '#include "G4LogicalVolume.hh"',
        '#include "G4PVPlacement.hh"',
        '#include "G4SystemOfUnits.hh"',
        '#include "G4VisAttributes.hh"',
        '#include "G4Colour.hh"',
        "",
        "G4VPhysicalVolume* DetectorConstruction::Construct()",
        "{",
        "  G4NistManager* nist = G4NistManager::Instance();",
        "",
    ]

    custom_names = set(_custom_material_names(config))
    custom_lines = _gen_custom_material_code(config)
    if custom_lines:
        lines.extend(custom_lines)

    w = config["world"]
    used = {w["material"]} | {v["material"] for v in g4placement.volumes(config)}
    nist_used = sorted(n for n in used if n not in custom_names)
    if nist_used:
        lines.append("  // ---- NIST database materials ----")
        for m in nist_used:
            lines.append(f'  auto* {_mat_var(m)} = nist->FindOrBuildMaterial("{m}");')
        lines.append("")

    lines.append("  // ---- World volume ----")
    lines.append(f'  auto* solidWorld = new G4Box("World", '
                 f'{w["half_x"]}*{w["unit"]}, {w["half_y"]}*{w["unit"]}, '
                 f'{w["half_z"]}*{w["unit"]});')
    lines.append(f'  auto* logicWorld = new G4LogicalVolume(solidWorld, '
                 f'{_mat_var(w["material"])}, "World");')
    lines.append('  auto* physWorld = new G4PVPlacement(nullptr, G4ThreeVector(), '
                 'logicWorld, "World", nullptr, false, 0, true);')
    lines.append("")

    for v in g4placement.volumes(config):
        name, pu = v["name"], v["pos_unit"]
        mother_logic = "logicWorld" if v["mother"] == "World" else f'logic{v["mother"]}'
        lines.append(f'  // ---- Volume: {name} ----')
        lines.append(f"  {_solid_decl(v)}")
        lines.append(f'  auto* logic{name} = new G4LogicalVolume(solid{name}, '
                     f'{_mat_var(v["material"])}, "{name}");')
        pos = v["pos"]
        lines.append(f'  new G4PVPlacement(nullptr, G4ThreeVector({pos["x"]}*{pu}, '
                     f'{pos["y"]}*{pu}, {pos["z"]}*{pu}), logic{name}, "{name}", '
                     f'{mother_logic}, false, 0, true);')
        if v.get("color"):
            rgba = ", ".join(str(v["color"]).split())
            lines.append(f'  logic{name}->SetVisAttributes('
                         f'new G4VisAttributes(G4Colour({rgba})));')
        lines.append("")

    lines.append("  return physWorld;")
    lines.append("}")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Primary generator
# ---------------------------------------------------------------------------

def _gen_primary_generator_hh():
    return textwrap.dedent("""\
        #ifndef PRIMARY_GENERATOR_ACTION_HH
        #define PRIMARY_GENERATOR_ACTION_HH

        #include "G4VUserPrimaryGeneratorAction.hh"
        #include "globals.hh"

        class G4ParticleGun;
        class G4Event;

        class PrimaryGeneratorAction : public G4VUserPrimaryGeneratorAction
        {
          public:
            PrimaryGeneratorAction();
            ~PrimaryGeneratorAction() override;

            void GeneratePrimaries(G4Event* event) override;

          private:
            G4ParticleGun* fParticleGun = nullptr;
        };

        #endif
        """)


def _gen_primary_generator_cc(config):
    s = config["source"]
    return textwrap.dedent(f"""\
        #include "PrimaryGeneratorAction.hh"
        #include "G4ParticleGun.hh"
        #include "G4ParticleTable.hh"
        #include "G4ParticleDefinition.hh"
        #include "G4SystemOfUnits.hh"
        #include "G4ThreeVector.hh"
        #include "G4Event.hh"

        PrimaryGeneratorAction::PrimaryGeneratorAction()
        {{
          fParticleGun = new G4ParticleGun(1);

          G4ParticleTable* table = G4ParticleTable::GetParticleTable();
          G4ParticleDefinition* particle = table->FindParticle("{s['particle']}");
          fParticleGun->SetParticleDefinition(particle);

          fParticleGun->SetParticleEnergy({s['energy']}*{s['energy_unit']});
          fParticleGun->SetParticlePosition(G4ThreeVector(
              {s['pos']['x']}*{s['pos_unit']}, {s['pos']['y']}*{s['pos_unit']},
              {s['pos']['z']}*{s['pos_unit']}));
          fParticleGun->SetParticleMomentumDirection(G4ThreeVector(
              {s['dir']['x']}, {s['dir']['y']}, {s['dir']['z']}));
        }}

        PrimaryGeneratorAction::~PrimaryGeneratorAction()
        {{
          delete fParticleGun;
        }}

        void PrimaryGeneratorAction::GeneratePrimaries(G4Event* event)
        {{
          fParticleGun->GeneratePrimaryVertex(event);
        }}
        """)


# ---------------------------------------------------------------------------
# Run / Event / Stepping / Stacking actions
# ---------------------------------------------------------------------------

def _gen_run_action_hh():
    return textwrap.dedent("""\
        #ifndef RUN_ACTION_HH
        #define RUN_ACTION_HH

        #include "G4UserRunAction.hh"
        #include "globals.hh"
        #include <map>

        class G4Run;

        /// Accumulates energy deposited and per-particle production tallies over a
        /// run, then prints a summary. Extend this to write ROOT/CSV output.
        class RunAction : public G4UserRunAction
        {
          public:
            RunAction() = default;
            ~RunAction() override = default;

            void BeginOfRunAction(const G4Run* run) override;
            void EndOfRunAction(const G4Run* run) override;

            void AddEdep(G4double edep) { fTotalEdep += edep; }
            void AddCounts(const std::map<G4String, G4int>& counts);
            void NotifyTargetFound(G4int eventID);

            /// Per-volume deposits. A system model needs to know where the
            /// energy landed, not just how much of it there was.
            void AddVolumeEdep(const G4String& volume, G4double edep)
            { fVolumeEdep[volume] += edep; }

          private:
            G4double fTotalEdep = 0.;
            std::map<G4String, G4double> fVolumeEdep;
            std::map<G4String, G4int> fCounts;
            G4int fTargetEvents = 0;
            G4int fFirstTargetEvent = -1;
        };

        #endif
        """)


def _gen_run_action_cc(config):
    rc = config.get("run_control", {})
    until = rc.get("mode") == "until_particle"
    target = rc.get("target_particle", "")
    volume_init = ""
    if config.get("per_volume_scoring"):
        # Emit measured zeros explicitly so missing scoring is distinguishable
        # from a valid run in which no energy reached a particular volume.
        volume_init = "\n".join(f'  fVolumeEdep["{v["name"]}"] = 0.;'
                                for v in g4placement.volumes(config))

    if until:
        target_block = textwrap.dedent(f"""\
              if (fFirstTargetEvent >= 0) {{
                std::cout << "  STOP CONDITION MET: '{target}' first produced in event "
                          << fFirstTargetEvent << "\\n"
                          << "  (run stopped early; events with '{target}': "
                          << fTargetEvents << ")\\n";
              }} else {{
                std::cout << "  STOP CONDITION NOT MET: no '{target}' was produced in "
                          << nEvents << " events.\\n"
                          << "  Try a higher beam energy, or raise the event cap.\\n";
              }}
            """)
    else:
        target_block = ""

    return textwrap.dedent("""\
        #include "RunAction.hh"
        #include "G4Run.hh"
        #include "G4SystemOfUnits.hh"
        #include <iostream>
        #include <iomanip>

        void RunAction::BeginOfRunAction(const G4Run*)
        {
          fTotalEdep = 0.;
          fVolumeEdep.clear();
        __VOLUME_INIT__
          fCounts.clear();
          fTargetEvents = 0;
          fFirstTargetEvent = -1;
        }

        void RunAction::AddCounts(const std::map<G4String, G4int>& counts)
        {
          for (const auto& kv : counts) {
            fCounts[kv.first] += kv.second;
          }
        }

        void RunAction::NotifyTargetFound(G4int eventID)
        {
          ++fTargetEvents;
          if (fFirstTargetEvent < 0) fFirstTargetEvent = eventID;
        }

        void RunAction::EndOfRunAction(const G4Run* run)
        {
          G4int nEvents = run->GetNumberOfEvent();
          if (nEvents == 0) return;

          std::cout << std::setprecision(17)
                    << "\\n--------------------- Run Summary ---------------------\\n"
                    << "  Events simulated : " << nEvents << "\\n"
                    << "  Total energy deposited in sensitive volume(s): "
                    << fTotalEdep / MeV << " MeV\\n"
                    << "  Mean energy deposited per event: "
                    << (fTotalEdep / nEvents) / MeV << " MeV\\n";

          if (!fVolumeEdep.empty()) {
            std::cout << "  Energy deposited per volume (MeV):\\n";
            for (const auto& kv : fVolumeEdep) {
              std::cout << "    VOL " << kv.first << " : "
                        << kv.second / MeV << "\\n";
            }
          }

          if (!fCounts.empty()) {
            std::cout << "  Particles produced (total over run):\\n";
            for (const auto& kv : fCounts) {
              std::cout << "    " << kv.first << " : " << kv.second << "\\n";
            }
          }

        __TARGET_BLOCK__
          std::cout << "---------------------------------------------------------\\n";
        }
        """).replace("__TARGET_BLOCK__", textwrap.indent(target_block, "  ").rstrip()) \
            .replace("__VOLUME_INIT__", volume_init)


def _gen_event_action_hh():
    return textwrap.dedent("""\
        #ifndef EVENT_ACTION_HH
        #define EVENT_ACTION_HH

        #include "G4UserEventAction.hh"
        #include "globals.hh"
        #include <map>

        class RunAction;

        class EventAction : public G4UserEventAction
        {
          public:
            explicit EventAction(RunAction* runAction);
            ~EventAction() override = default;

            void BeginOfEventAction(const G4Event*) override;
            void EndOfEventAction(const G4Event*) override;

            void AddEdep(G4double edep) { fEdep += edep; }
            void CountParticle(const G4String& name) { ++fCounts[name]; }
            void FlagTargetFound() { fTargetFound = true; }

          private:
            RunAction* fRunAction = nullptr;
            G4double fEdep = 0.;
            std::map<G4String, G4int> fCounts;
            G4bool fTargetFound = false;
        };

        #endif
        """)


def _gen_event_action_cc(config):
    rc = config.get("run_control", {})
    until = rc.get("mode") == "until_particle"

    if until:
        abort_block = textwrap.dedent("""\
              // Stop condition: the target particle appeared in this event. Soft-abort
              // the run so the current event finishes cleanly, then no more are thrown.
              if (fTargetFound) {
                fRunAction->NotifyTargetFound(event->GetEventID());
                G4RunManager::GetRunManager()->AbortRun(true);
              }
            """)
    else:
        abort_block = ""

    return textwrap.dedent("""\
        #include "EventAction.hh"
        #include "RunAction.hh"
        #include "G4Event.hh"
        #include "G4RunManager.hh"

        EventAction::EventAction(RunAction* runAction) : fRunAction(runAction) {}

        void EventAction::BeginOfEventAction(const G4Event*)
        {
          fEdep = 0.;
          fCounts.clear();
          fTargetFound = false;
        }

        void EventAction::EndOfEventAction(const G4Event* event)
        {
          fRunAction->AddEdep(fEdep);
          fRunAction->AddCounts(fCounts);

        __ABORT_BLOCK__
        }
        """).replace("__ABORT_BLOCK__", textwrap.indent(abort_block, "  ").rstrip())


def _gen_stepping_action_hh():
    return textwrap.dedent("""\
        #ifndef STEPPING_ACTION_HH
        #define STEPPING_ACTION_HH

        #include "G4UserSteppingAction.hh"
        #include "globals.hh"

        class EventAction;

        /// Sums energy deposit for steps inside volumes marked "sensitive".
        class SteppingAction : public G4UserSteppingAction
        {
          public:
            explicit SteppingAction(EventAction* eventAction);
            ~SteppingAction() override = default;

            void UserSteppingAction(const G4Step* step) override;

          private:
            EventAction* fEventAction = nullptr;
        };

        #endif
        """)


def _gen_stepping_action_cc(config):
    sensitive = [v["name"] for v in g4placement.volumes(config) if v.get("sensitive")]
    checks = " || ".join(f'volName == "{n}"' for n in sensitive) if sensitive else "false"
    listed = ", ".join(sensitive) if sensitive else "(none marked)"

    # Per-volume scoring is opt-in, and exists for the system model: it needs to
    # know which region each joule landed in, not just the total over the
    # volumes marked sensitive. The RunAction is reached directly rather than
    # through the EventAction because this is a whole-run tally. That is only
    # safe because a project generated with this flag is run single-threaded -
    # the accumulating map has no locking, and per-worker fragments would be
    # worse than useless.
    # Both fragments carry the template's own indentation, so that the dedent
    # below still sees a common prefix and strips it from every line.
    if config.get("per_volume_scoring"):
        extra = ('\n        #include "RunAction.hh"'
                 '\n        #include "G4RunManager.hh"')
        per_volume = (
            '\n          G4double stepEdep = step->GetTotalEnergyDeposit();'
            '\n          if (stepEdep > 0.) {'
            '\n            auto* runAction = const_cast<RunAction*>('
            '\n                static_cast<const RunAction*>('
            '\n                    G4RunManager::GetRunManager()'
            '->GetUserRunAction()));'
            '\n            if (runAction) runAction->AddVolumeEdep(volName, '
            'stepEdep);'
            '\n          }\n')
    else:
        per_volume = ""
        extra = ""

    return textwrap.dedent(f"""\
        #include "SteppingAction.hh"
        #include "EventAction.hh"
        #include "G4Step.hh"
        #include "G4LogicalVolume.hh"{extra}

        SteppingAction::SteppingAction(EventAction* eventAction)
          : fEventAction(eventAction) {{}}

        void SteppingAction::UserSteppingAction(const G4Step* step)
        {{
          G4LogicalVolume* volume = step->GetPreStepPoint()->GetTouchableHandle()
                                       ->GetVolume()->GetLogicalVolume();
          G4String volName = volume->GetName();
{per_volume}
          // Sensitive volumes marked in the project generator: {listed}
          if ({checks}) {{
            G4double edep = step->GetTotalEnergyDeposit();
            if (edep > 0.) fEventAction->AddEdep(edep);
          }}
        }}
        """)


def _stacking_needed(config):
    rc = config.get("run_control", {})
    return bool(rc.get("mode") == "until_particle"
                or rc.get("count_particles")
                or rc.get("kill_particles"))


def _gen_stacking_action_hh():
    return textwrap.dedent("""\
        #ifndef STACKING_ACTION_HH
        #define STACKING_ACTION_HH

        #include "G4UserStackingAction.hh"
        #include "globals.hh"

        class EventAction;

        /// Inspects every newly created secondary track. This is where "run until
        /// particle X is produced", per-particle tallies, and particle killing are
        /// implemented - all things that are awkward to express as UI macro commands.
        class StackingAction : public G4UserStackingAction
        {
          public:
            explicit StackingAction(EventAction* eventAction);
            ~StackingAction() override = default;

            G4ClassificationOfNewTrack ClassifyNewTrack(const G4Track* track) override;

          private:
            EventAction* fEventAction = nullptr;
        };

        #endif
        """)


def _gen_stacking_action_cc(config):
    rc = config.get("run_control", {})
    until = rc.get("mode") == "until_particle"
    target = rc.get("target_particle", "")
    counts = list(rc.get("count_particles", []))
    kills = list(rc.get("kill_particles", []))

    # The target particle is always tallied too, so the summary is meaningful.
    if until and target and target not in counts:
        counts.append(target)

    body = []

    if kills:
        kill_check = " || ".join(f'name == "{k}"' for k in kills)
        body.append(textwrap.dedent(f"""\
              // Kill list (set in the project generator): {", ".join(kills)}
              // Killing particles you don't care about can speed up a run a lot.
              if ({kill_check}) {{
                return fKill;
              }}
            """))

    if counts:
        count_check = " || ".join(f'name == "{c}"' for c in counts)
        body.append(textwrap.dedent(f"""\
              // Tally list: {", ".join(counts)}
              if ({count_check}) {{
                fEventAction->CountParticle(name);
              }}
            """))

    if until and target:
        body.append(textwrap.dedent(f"""\
              // Stop condition: flag the event as soon as '{target}' is created.
              // EventAction aborts the run at the end of this event.
              if (name == "{target}") {{
                fEventAction->FlagTargetFound();
              }}
            """))

    body_text = ("\n".join(body) if body
                 else "// No stacking rules configured.\n")
    body_text = textwrap.indent(body_text, "  ")

    return textwrap.dedent("""\
        #include "StackingAction.hh"
        #include "EventAction.hh"
        #include "G4Track.hh"
        #include "G4ParticleDefinition.hh"

        StackingAction::StackingAction(EventAction* eventAction)
          : fEventAction(eventAction) {}

        G4ClassificationOfNewTrack
        StackingAction::ClassifyNewTrack(const G4Track* track)
        {
          // ParentID 0 means this is a primary particle from the gun, not something
          // the physics produced - skip those so tallies count real secondaries.
          if (track->GetParentID() == 0) return fUrgent;

          const G4String name = track->GetDefinition()->GetParticleName();

        __BODY__
          return fUrgent;
        }
        """).replace("__BODY__", body_text)


def _gen_action_init_hh():
    return textwrap.dedent("""\
        #ifndef ACTION_INITIALIZATION_HH
        #define ACTION_INITIALIZATION_HH

        #include "G4VUserActionInitialization.hh"

        class ActionInitialization : public G4VUserActionInitialization
        {
          public:
            ActionInitialization() = default;
            ~ActionInitialization() override = default;

            void BuildForMaster() const override;
            void Build() const override;
        };

        #endif
        """)


def _gen_action_init_cc(config):
    use_stacking = _stacking_needed(config)
    text = textwrap.dedent("""\
        #include "ActionInitialization.hh"
        #include "PrimaryGeneratorAction.hh"
        #include "RunAction.hh"
        #include "EventAction.hh"
        #include "SteppingAction.hh"
        __STACK_INCLUDE__
        void ActionInitialization::BuildForMaster() const
        {
          SetUserAction(new RunAction());
        }

        void ActionInitialization::Build() const
        {
          SetUserAction(new PrimaryGeneratorAction());

          auto* runAction = new RunAction();
          SetUserAction(runAction);

          auto* eventAction = new EventAction(runAction);
          SetUserAction(eventAction);

          SetUserAction(new SteppingAction(eventAction));__STACK_LINE__
        }
        """)
    # Replace after dedent: interpolating multi-line text before dedent destroys
    # the common indent prefix and leaves the whole file mis-indented.
    stack_include = '#include "StackingAction.hh"\n' if use_stacking else ""
    stack_line = ("\n  SetUserAction(new StackingAction(eventAction));"
                  if use_stacking else "")
    return (text.replace("__STACK_INCLUDE__", stack_include)
                .replace("__STACK_LINE__", stack_line))


# ---------------------------------------------------------------------------
# main(), CMake, macros, README
# ---------------------------------------------------------------------------

def _gen_main_cc(config):
    project = config["project_name"]
    phys = config["physics_list"]
    rc = config.get("run_control", {})
    until = rc.get("mode") == "until_particle"

    if until:
        rm_type = "G4RunManagerType::Serial"
        rm_note = (
            '  // Serial (single-threaded) on purpose: the "stop when particle X\n'
            "  // appears\" condition aborts the run from inside an event. In\n"
            "  // multithreaded mode each worker thread would abort only its own event\n"
            "  // loop, so the total number of events thrown would depend on thread\n"
            "  // timing and vary run to run. Serial keeps the stop point exact.\n"
        )
    else:
        rm_type = "G4RunManagerType::Default"
        rm_note = ""

    return textwrap.dedent(f"""\
        // {project}.cc - entry point, generated by the Geant4 Project Builder.
        //
        // Usage:
        //   ./{project}                 -> interactive session with visualization
        //   ./{project} macros/run1.mac -> batch mode, runs the macro and exits

        #include "G4RunManagerFactory.hh"
        #include "G4UImanager.hh"
        #include "G4UIExecutive.hh"
        #include "G4VisExecutive.hh"
        #include "G4PhysListFactory.hh"
        #include "DetectorConstruction.hh"
        #include "ActionInitialization.hh"
        #include <iostream>

        int main(int argc, char** argv)
        {{
          // Interactive only when no macro argument was given.
          G4UIExecutive* ui = nullptr;
          if (argc == 1) {{
            ui = new G4UIExecutive(argc, argv);
          }}

        __RM_NOTE__  auto* runManager = G4RunManagerFactory::CreateRunManager({rm_type});

          runManager->SetUserInitialization(new DetectorConstruction());

          // GetReferencePhysList() returns nullptr for an unrecognized name, so check
          // before using it - passing nullptr to SetUserInitialization() crashes with
          // an access violation and no error message.
          G4PhysListFactory physListFactory;
          G4VModularPhysicsList* physicsList =
              physListFactory.GetReferencePhysList("{phys}");
          if (physicsList == nullptr) {{
            std::cerr << "\\nFATAL: physics list \\"{phys}\\" was not recognized by "
                      << "G4PhysListFactory.\\nAvailable reference lists:\\n";
            for (const auto& name : physListFactory.AvailablePhysLists()) {{
              std::cerr << "  " << name << "\\n";
            }}
            delete runManager;
            return 1;
          }}
          runManager->SetUserInitialization(physicsList);

          runManager->SetUserInitialization(new ActionInitialization());

          // Only start visualization for interactive sessions. In batch mode it isn't
          // needed, and initializing graphics drivers on machines with limited or
          // problematic OpenGL support can hang or crash.
          G4VisExecutive* visManager = nullptr;
          if (ui) {{
            visManager = new G4VisExecutive();
            visManager->Initialize();
          }}

          G4UImanager* UImanager = G4UImanager::GetUIpointer();

          if (!ui) {{
            G4String command = "/control/execute ";
            G4String fileName = argv[1];
            UImanager->ApplyCommand(command + fileName);
          }}
          else {{
            UImanager->ApplyCommand("/control/execute macros/vis.mac");
            ui->SessionStart();
            delete ui;
          }}

          delete visManager;
          delete runManager;
          return 0;
        }}
        """).replace("__RM_NOTE__", rm_note)


def _gen_cmakelists(config):
    project = config["project_name"]
    return textwrap.dedent(f"""\
        # Generated by the Geant4 Project Builder.
        cmake_minimum_required(VERSION 3.16...3.27)
        project({project})

        find_package(Geant4 REQUIRED ui_all vis_all)
        include(${{Geant4_USE_FILE}})

        file(GLOB sources ${{PROJECT_SOURCE_DIR}}/src/*.cc)
        file(GLOB headers ${{PROJECT_SOURCE_DIR}}/include/*.hh)

        include_directories(${{PROJECT_SOURCE_DIR}}/include ${{Geant4_INCLUDE_DIR}})

        add_executable({project} {project}.cc ${{sources}} ${{headers}})
        target_link_libraries({project} ${{Geant4_LIBRARIES}})
        # Geant4 tls.hh tests WIN32, whereas MSVC itself guarantees _WIN32.
        # Supply the platform definition explicitly for generated consumers.
        if(WIN32)
          target_compile_definitions({project} PRIVATE WIN32)
        endif()

        # Copy macros next to the built binary so `./{project} macros/run1.mac`
        # works from the build directory too. Meshes go with them, because the
        # generated code opens them by a path relative to the binary.
        file(COPY ${{PROJECT_SOURCE_DIR}}/macros DESTINATION ${{PROJECT_BINARY_DIR}})

        # Visual Studio and other multi-config generators put the binary in a
        # per-configuration subdirectory, so the copy above lands one level above
        # the working directory. This one follows the target wherever it goes.
        add_custom_command(TARGET {project} POST_BUILD
          COMMAND ${{CMAKE_COMMAND}} -E copy_directory
                  ${{PROJECT_SOURCE_DIR}}/macros
                  $<TARGET_FILE_DIR:{project}>/macros)

        if(EXISTS ${{PROJECT_SOURCE_DIR}}/meshes)
          file(COPY ${{PROJECT_SOURCE_DIR}}/meshes DESTINATION ${{PROJECT_BINARY_DIR}})
          add_custom_command(TARGET {project} POST_BUILD
            COMMAND ${{CMAKE_COMMAND}} -E copy_directory
                    ${{PROJECT_SOURCE_DIR}}/meshes
                    $<TARGET_FILE_DIR:{project}>/meshes)
        endif()
        """)


def _gen_run_macro(config):
    rc = config.get("run_control", {})
    project = config["project_name"]
    if rc.get("mode") == "until_particle":
        n = int(rc.get("max_events", 100000))
        note = (
            f"# Stop condition mode: the run ends as soon as "
            f"'{rc.get('target_particle')}' is\n"
            "# produced. The number below is only a safety cap - if the particle is\n"
            "# never produced, the run stops after this many events."
        )
    else:
        n = int(config.get("n_events", 1000))
        note = "# Fixed-length run."

    # Built by concatenation rather than dedent+interpolation: Geant4's macro
    # parser expects commands at the start of the line, and interpolating a
    # multi-line note into a dedent block silently leaves the whole file indented.
    return (
        "# run1.mac - batch run macro, generated by the Geant4 Project Builder.\n"
        f"# Usage: ./{project} macros/run1.mac\n"
        "\n"
        f"{note}\n"
        "\n"
        "/run/initialize\n"
        f"/run/beamOn {n}\n"
    )


def _gen_vis_macro():
    return textwrap.dedent("""\
        # vis.mac - interactive visualization macro.
        #
        # If the viewer window hangs or crashes on your machine, the OpenGL driver is
        # usually the cause. Try swapping the /vis/open line below for one of:
        #   /vis/open OGLIWin
        #   /vis/open TSG
        #   /vis/open VRML2FILE     (writes a file instead of opening a window)

        /run/initialize
        /vis/open OGL 600x600-0+0
        /vis/viewer/set/autoRefresh false
        /vis/verbose errors
        /vis/drawVolume
        /vis/viewer/set/viewpointThetaPhi 90 0
        /vis/viewer/set/style surface
        /vis/viewer/set/auxiliaryEdge true
        /vis/viewer/set/lineSegmentsPerCircle 100
        /vis/scene/add/trajectories smooth
        /vis/modeling/trajectories/create/drawByCharge
        /vis/modeling/trajectories/drawByCharge-0/default/setDrawStepPts true
        /vis/scene/endOfEventAction accumulate
        /vis/viewer/set/autoRefresh true
        /vis/viewer/flush
        """)


def _gen_cheatsheet_macro():
    """A reference macro of the commands people most often need, with comments."""
    return textwrap.dedent("""\
        # cheatsheet.mac - NOT meant to be run as-is.
        #
        # A reference of the Geant4 UI commands you'll actually reach for, so you
        # don't have to hunt through the manual. Copy lines you want into your own
        # macro, or paste them at the Idle> prompt in an interactive session.

        # ---------------- Running ----------------
        # /run/initialize            # required once before beamOn
        # /run/beamOn 100            # throw 100 events
        # /run/printProgress 10      # print a line every 10 events

        # ---------------- Changing the beam without recompiling ----------------
        # /gun/particle proton
        # /gun/energy 150 MeV
        # /gun/position 0 0 -20 cm
        # /gun/direction 0 0 1

        # ---------------- Verbosity (0 = quiet, higher = more detail) ----------
        # /run/verbose 1
        # /event/verbose 0
        # /tracking/verbose 1        # prints every step of every track: very noisy,
        #                            # but the fastest way to see what physics happens

        # ---------------- Physics cuts ----------------
        # /run/setCut 0.1 mm         # production threshold for secondaries
        # /process/list              # show all active physics processes
        # /process/inactivate msc    # switch a process off (e.g. multiple scattering)

        # ---------------- Visualization ----------------
        # /vis/viewer/set/style wireframe
        # /vis/viewer/set/style surface
        # /vis/viewer/zoomTo 2
        # /vis/viewer/set/viewpointThetaPhi 70 20
        # /vis/scene/endOfEventAction accumulate 100   # keep 100 events on screen
        # /vis/scene/endOfEventAction refresh          # one event at a time

        # ---------------- Scoring a mesh (energy deposit map) ------------------
        # /score/create/boxMesh myMesh
        # /score/mesh/boxSize 10 10 10 cm
        # /score/mesh/nBin 30 30 30
        # /score/quantity/energyDeposit eDep
        # /score/close
        # /run/beamOn 1000
        # /score/dumpQuantityToFile myMesh eDep edep.csv

        # ---------------- Notes on what macros CANNOT do -----------------------
        # Conditional logic ("stop as soon as a pi0 appears", "kill all neutrons",
        # "count how many gammas were made") is not expressible in the macro
        # language. That logic lives in C++ user actions. The project generator
        # writes a StackingAction for exactly this - configure it in the app's
        # "Run Control" tab and regenerate.
        """)


def _gen_readme(config):
    project = config["project_name"]
    rc = config.get("run_control", {})
    until = rc.get("mode") == "until_particle"

    if until:
        run_desc = (f"Runs until a `{rc.get('target_particle')}` is produced "
                    f"(safety cap: {rc.get('max_events')} events), then stops.")
    else:
        run_desc = f"Runs a fixed {config.get('n_events')} events."

    custom = config.get("custom_materials", [])
    if custom:
        mat_lines = "\n".join(
            f"  - `{m['name']}` ({m['density']} g/cm3): "
            + ", ".join(
                (e['symbol'] + " [" + ", ".join(
                    f"{e['symbol']}-{int(i['A'])} {i['abundance']}%" for i in e['isotopes']
                ) + "]") if e.get("isotopes") else f"{e['symbol']} (natural)"
                for e in m.get("elements", []))
            for m in custom)
        mat_section = "### Custom materials\n\n" + mat_lines + "\n\n"
    else:
        mat_section = ""

    counts = rc.get("count_particles", [])
    kills = rc.get("kill_particles", [])
    extras = []
    if counts:
        extras.append(f"- Counting production of: {', '.join(counts)}")
    if kills:
        extras.append(f"- Killing on creation (saves CPU): {', '.join(kills)}")
    extras_section = "\n".join(extras) + "\n\n" if extras else ""

    return textwrap.dedent(f"""\
        # {project}

        A Geant4 simulation project generated by the Geant4 Project Builder.

        ## Build

        ```bash
        mkdir build && cd build
        cmake ..
        # If Geant4 isn't found automatically, point CMake at it:
        # cmake .. -DGeant4_DIR=/path/to/geant4-install/lib/Geant4-11.x.x
        cmake --build . --config Release
        ```

        ## Run

        Batch mode (no graphics, prints the run summary):
        ```bash
        ./{project} macros/run1.mac          # Linux/macOS
        .\\Release\\{project}.exe macros\\run1.mac   # Windows
        ```

        Interactive with visualization:
        ```bash
        ./{project}
        ```

        On Windows, remember Geant4's DLLs must be on your PATH:
        ```powershell
        $env:PATH = "C:\\path\\to\\geant4\\install\\bin;$env:PATH"
        ```

        ## What this simulation does

        - **Physics list**: `{config['physics_list']}`
        - **Primary particle**: `{config['source']['particle']}` at
          {config['source']['energy']} {config['source']['energy_unit']}
        - **Geometry**: World ({config['world']['material']}) containing
          {len(g4placement.volumes(config))} volume(s)
        - **Run control**: {run_desc}
        __EXTRAS__
        __MATSECTION__
        ## Files

        - `src/DetectorConstruction.cc` - geometry and materials.
        - `src/PrimaryGeneratorAction.cc` - the particle gun.
        - `src/SteppingAction.cc` - sums energy deposit in sensitive volumes.
        - `src/StackingAction.cc` - per-particle rules: stop conditions, tallies,
          killing. This is where logic lives that macros can't express.
        - `src/RunAction.cc` / `src/EventAction.cc` - accumulate and print results.
        - `macros/run1.mac` - the batch run.
        - `macros/vis.mac` - interactive visualization setup.
        - `macros/cheatsheet.mac` - reference of common UI commands (not run directly).

        ## Where to go from here

        This is plain Geant4 C++ that you own and can edit:
        - Swap `G4ParticleGun` for `G4GeneralParticleSource` for angular/energy spectra.
        - Add histograms/ntuples via Geant4's analysis manager in `RunAction`.
        - Add more shapes (`G4Cons`, `G4Trd`, boolean solids) in `DetectorConstruction`.

        Regenerating from the app overwrites these files, so copy your project folder
        before making hand edits you want to keep.
        """).replace("__EXTRAS__\n", extras_section).replace("__MATSECTION__\n", mat_section)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def generate_project(config, outdir):
    """
    Write a complete Geant4 project to `outdir`.
    Returns (ok: bool, messages: list[str]).
    """
    errors = _validate(config)
    if errors:
        return False, errors

    project_dir = os.path.join(outdir, config["project_name"])
    include_dir = os.path.join(project_dir, "include")
    src_dir = os.path.join(project_dir, "src")
    macros_dir = os.path.join(project_dir, "macros")
    for d in (project_dir, include_dir, src_dir, macros_dir):
        os.makedirs(d, exist_ok=True)

    files = {
        os.path.join(project_dir, "CMakeLists.txt"): _gen_cmakelists(config),
        os.path.join(project_dir, "README.md"): _gen_readme(config),
        os.path.join(project_dir, f'{config["project_name"]}.cc'): _gen_main_cc(config),
        os.path.join(include_dir, "DetectorConstruction.hh"): _gen_detector_hh(config),
        os.path.join(src_dir, "DetectorConstruction.cc"): _gen_detector_cc(config),
        os.path.join(include_dir, "PrimaryGeneratorAction.hh"): _gen_primary_generator_hh(),
        os.path.join(src_dir, "PrimaryGeneratorAction.cc"): _gen_primary_generator_cc(config),
        os.path.join(include_dir, "RunAction.hh"): _gen_run_action_hh(),
        os.path.join(src_dir, "RunAction.cc"): _gen_run_action_cc(config),
        os.path.join(include_dir, "EventAction.hh"): _gen_event_action_hh(),
        os.path.join(src_dir, "EventAction.cc"): _gen_event_action_cc(config),
        os.path.join(include_dir, "SteppingAction.hh"): _gen_stepping_action_hh(),
        os.path.join(src_dir, "SteppingAction.cc"): _gen_stepping_action_cc(config),
        os.path.join(include_dir, "ActionInitialization.hh"): _gen_action_init_hh(),
        os.path.join(src_dir, "ActionInitialization.cc"): _gen_action_init_cc(config),
        os.path.join(macros_dir, "run1.mac"): _gen_run_macro(config),
        os.path.join(macros_dir, "vis.mac"): _gen_vis_macro(),
        os.path.join(macros_dir, "cheatsheet.mac"): _gen_cheatsheet_macro(),
    }

    meshes = _mesh_volumes(config)
    if meshes:
        files[os.path.join(include_dir, "MeshLoader.hh")] = _gen_mesh_loader_hh()
        files[os.path.join(src_dir, "MeshLoader.cc")] = _gen_mesh_loader_cc()
    else:
        for stale in (os.path.join(include_dir, "MeshLoader.hh"),
                      os.path.join(src_dir, "MeshLoader.cc")):
            if os.path.exists(stale):
                os.remove(stale)

    if _stacking_needed(config):
        files[os.path.join(include_dir, "StackingAction.hh")] = _gen_stacking_action_hh()
        files[os.path.join(src_dir, "StackingAction.cc")] = _gen_stacking_action_cc(config)
    else:
        # Remove stale files from a previous generation that used stacking, or the
        # build would compile a StackingAction nothing constructs.
        for stale in (os.path.join(include_dir, "StackingAction.hh"),
                      os.path.join(src_dir, "StackingAction.cc")):
            if os.path.exists(stale):
                os.remove(stale)

    # Write everything as strict ASCII. Non-ASCII characters (e.g. a stray em dash
    # in a comment) get mangled by encoding mismatches on Windows and can break
    # compilation, so replace anything outside ASCII rather than emit it.
    for path, content in files.items():
        safe = content.encode("ascii", "replace").decode("ascii")
        with open(path, "w", encoding="ascii", newline="\n") as f:
            f.write(safe)

    messages = [f"Generated {len(files)} files into: {project_dir}"]

    # Meshes are copied rather than generated: they are the CAD geometry itself,
    # and the project has to be able to build without the app that wrote it.
    if meshes:
        meshes_dir = os.path.join(project_dir, "meshes")
        os.makedirs(meshes_dir, exist_ok=True)
        copied = 0
        for volume in meshes:
            params = volume["params"]
            source = params.get("file")
            target_name = os.path.basename(
                params.get("stl_name") or (_sanitize(volume["name"]) + ".stl"))
            target = os.path.join(meshes_dir, target_name)
            try:
                shutil.copyfile(source, target)
                copied += 1
            except OSError as e:
                return False, [f"Could not copy the mesh for "
                               f"{volume['name']}: {e}"]
        messages.append(f"Copied {copied} mesh file(s) into: {meshes_dir}")

    return True, messages
