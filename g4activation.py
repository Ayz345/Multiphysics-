"""
g4activation.py - neutron activation and decay maths for NAA.

Computes what a sample becomes after sitting in a neutron flux, and what gammas
it emits while being counted afterwards. This is deliberately analytic rather
than Monte Carlo: activation is a closed-form problem, so simulating it would be
slower, harder to validate, and no more accurate.

The output is an emission line list - energy plus number of gammas emitted
during the counting window - which is exactly the vector a detector response
matrix multiplies to give a spectrum.

    inventory = activate(composition, mass_g, flux, t_irr, t_decay, t_count)
    lines     = emission_lines(inventory)

No GUI dependencies. Nothing is written on import.


IMPORTANT - about the bundled nuclear data
------------------------------------------
NUCLIDES below is a working table for the ~20 reactions most used in INAA. The
values are drawn from standard references and are good enough to develop and
test a pipeline against, but they are NOT a substitute for an evaluated library.

Before publishing anything based on this, replace or verify every entry against:
  * cross sections     - IRDFF-II, or ENDF/B-VIII
  * half-lives, lines  - ENSDF / NuDat
  * k0 factors         - the IAEA k0 database, if you go the k0-NAA route

Each entry carries a "checked" flag, all False on purpose, so an unverified
table can't quietly end up in a published dataset. verify_report() lists what
still needs checking.
"""

import csv
import math

# Bumped whenever the interface this module exposes changes, so a stale copy is
# reported as a version mismatch rather than a bare AttributeError somewhere.
MODULE_VERSION = 5

AVOGADRO = 6.02214076e23
ANNIHILATION_KEV = 511.0
PHOTONS_PER_POSITRON = 2      # a positron annihilates into two 511 keV photons

# What the annihilation model does NOT include, so nobody has to guess:
#
#  * The two 511 keV photons leave back to back. A single detector therefore
#    almost never records both, so no 1022 keV sum peak is generated. That is
#    correct here and would be wrong for a coincidence setup.
#  * Positrons are assumed to annihilate inside the sample. Their range in a
#    packed powder is well under a millimetre at these energies, so this holds
#    for anything but the thinnest samples.
#  * Annihilation in flight, which produces a small continuum rather than a
#    line, is not modelled. It is a fraction of a percent.
BARN_CM2 = 1e-24

# Time helpers, so the table below reads in the units the literature uses.
MINUTE = 60.0
HOUR = 3600.0
DAY = 86400.0
YEAR = 365.25 * DAY


def _hl(value, unit):
    return value * {"s": 1.0, "min": MINUTE, "h": HOUR, "d": DAY, "y": YEAR}[unit]


# ---------------------------------------------------------------------------
# Nuclear data
#
# Each entry describes one (n,gamma) route:
#   element      target element symbol
#   target       mass number of the target isotope
#   abundance    natural isotopic abundance of that target, percent
#   molar_mass   molar mass of the natural element, g/mol
#   sigma_b      thermal (2200 m/s) capture cross section, barns
#   product      the nuclide actually counted
#   half_life_s  its half-life
#   lines        [(energy_keV, intensity_percent), ...] gammas per 100 decays
#   beta_plus    positron branch, percent of decays. Each positron annihilates
#                into TWO 511 keV photons, so the annihilation line intensity
#                is twice this number. Omit or set 0 for pure beta-minus or
#                electron-capture decay.
#   cascades     gamma sequences emitted together within a detector's shaping
#                time, as [{"prob": fraction of decays, "gammas": [E1, E2]}].
#                Only sequences that genuinely cascade belong here: two lines
#                from ALTERNATIVE branches are never coincident and must not be
#                listed. Nuclides whose decay scheme I could not confirm are
#                left out rather than guessed.
#   note         anything a user needs to know to interpret the result
# ---------------------------------------------------------------------------

NUCLIDES = [
    {"element": "Na", "target": 23, "abundance": 100.0, "molar_mass": 22.990,
     "sigma_b": 0.53, "product": "Na-24", "half_life_s": _hl(14.997, "h"),
     "lines": [(1368.6, 100.0), (2754.0, 99.9)], "cascades": [{"prob": 0.999, "gammas": [1368.6, 2754.0]}],
     "checked": False,
     "note": "Workhorse line. Often dominates a spectrum and can mask others."},

    {"element": "Al", "target": 27, "abundance": 100.0, "molar_mass": 26.982,
     "sigma_b": 0.231, "product": "Al-28", "half_life_s": _hl(2.245, "min"),
     "lines": [(1778.9, 100.0)], "checked": False,
     "note": "Very short lived. Needs decay times of minutes, not hours."},

    {"element": "Cl", "target": 37, "abundance": 24.22, "molar_mass": 35.45,
     "sigma_b": 0.433, "product": "Cl-38", "half_life_s": _hl(37.24, "min"),
     "lines": [(1642.7, 31.9), (2167.4, 42.4)], "checked": False, "note": ""},

    {"element": "K", "target": 41, "abundance": 6.73, "molar_mass": 39.098,
     "sigma_b": 1.46, "product": "K-42", "half_life_s": _hl(12.355, "h"),
     "lines": [(1524.6, 18.1)], "checked": False, "note": ""},

    {"element": "Sc", "target": 45, "abundance": 100.0, "molar_mass": 44.956,
     "sigma_b": 27.2, "product": "Sc-46", "half_life_s": _hl(83.79, "d"),
     "lines": [(889.3, 99.98), (1120.5, 99.99)], "cascades": [{"prob": 0.9998, "gammas": [889.3, 1120.5]}],
     "checked": False,
     "note": "Long lived. Good for long-decay counting schedules."},

    {"element": "Ti", "target": 50, "abundance": 5.18, "molar_mass": 47.867,
     "sigma_b": 0.179, "product": "Ti-51", "half_life_s": _hl(5.76, "min"),
     "lines": [(320.1, 93.1)], "checked": False,
     "note": "320 keV overlaps Cr-51. Watch for interference."},

    {"element": "V", "target": 51, "abundance": 99.75, "molar_mass": 50.942,
     "sigma_b": 4.9, "product": "V-52", "half_life_s": _hl(3.743, "min"),
     "lines": [(1434.1, 100.0)], "checked": False, "note": ""},

    {"element": "Cr", "target": 50, "abundance": 4.345, "molar_mass": 51.996,
     "sigma_b": 15.9, "product": "Cr-51", "half_life_s": _hl(27.704, "d"),
     "lines": [(320.1, 9.91)], "checked": False,
     "note": "Weak line, long half-life. Needs long counts."},

    {"element": "Mn", "target": 55, "abundance": 100.0, "molar_mass": 54.938,
     "sigma_b": 13.3, "product": "Mn-56", "half_life_s": _hl(2.5789, "h"),
     "lines": [(846.8, 98.9), (1810.7, 27.2), (2113.1, 14.3)], "cascades": [{"prob": 0.272, "gammas": [1810.7, 846.8]},
                  {"prob": 0.143, "gammas": [2113.1, 846.8]}],
     "checked": False,
     "note": ""},

    {"element": "Fe", "target": 58, "abundance": 0.282, "molar_mass": 55.845,
     "sigma_b": 1.15, "product": "Fe-59", "half_life_s": _hl(44.495, "d"),
     "lines": [(1099.2, 56.5), (1291.6, 43.2)], "checked": False,
     "note": "Low abundance target. Needs high Fe content to see."},

    {"element": "Co", "target": 59, "abundance": 100.0, "molar_mass": 58.933,
     "sigma_b": 37.2, "product": "Co-60", "half_life_s": _hl(5.2712, "y"),
     "lines": [(1173.2, 99.85), (1332.5, 99.98)], "cascades": [{"prob": 0.9985, "gammas": [1173.2, 1332.5]}],
     "checked": False,
     "note": "Cascade pair. True coincidence summing matters in close geometry."},

    {"element": "Cu", "target": 63, "abundance": 69.15, "molar_mass": 63.546,
     "sigma_b": 4.5, "product": "Cu-64", "half_life_s": _hl(12.701, "h"),
     "lines": [(1345.8, 0.475)], "beta_plus": 17.6, "checked": False,
     "note": "Decays three ways: EC, beta-minus and beta-plus. The 1345.8 keV "
             "gamma is very weak, so copper is measured on the 511 keV "
             "annihilation line instead."},

    {"element": "Zn", "target": 64, "abundance": 49.17, "molar_mass": 65.38,
     "sigma_b": 0.76, "product": "Zn-65", "half_life_s": _hl(243.93, "d"),
     "lines": [(1115.5, 50.04)], "beta_plus": 1.42, "checked": False,
     "note": "Mostly electron capture, with a small positron branch that "
             "contributes to the 511 keV line."},

    {"element": "As", "target": 75, "abundance": 100.0, "molar_mass": 74.922,
     "sigma_b": 4.5, "product": "As-76", "half_life_s": _hl(26.32, "h"),
     "lines": [(559.1, 45.0), (657.1, 6.2)], "checked": False, "note": ""},

    {"element": "Br", "target": 81, "abundance": 49.31, "molar_mass": 79.904,
     "sigma_b": 2.36, "product": "Br-82", "half_life_s": _hl(35.28, "h"),
     "lines": [(776.5, 83.5), (554.3, 70.8), (619.1, 43.4)], "checked": False,
     "note": "Multi-line cascade. Summing-sensitive."},

    {"element": "Sb", "target": 121, "abundance": 57.21, "molar_mass": 121.760,
     "sigma_b": 6.0, "product": "Sb-122", "half_life_s": _hl(2.7238, "d"),
     "lines": [(564.2, 70.7)], "checked": False, "note": ""},

    {"element": "La", "target": 139, "abundance": 99.911, "molar_mass": 138.905,
     "sigma_b": 9.0, "product": "La-140", "half_life_s": _hl(40.28, "h"),
     "lines": [(1596.2, 95.4), (487.0, 45.5), (815.8, 23.3)], "checked": False,
     "note": ""},

    {"element": "Sm", "target": 152, "abundance": 26.75, "molar_mass": 150.36,
     "sigma_b": 206.0, "product": "Sm-153", "half_life_s": _hl(46.284, "h"),
     "lines": [(103.2, 29.3)], "checked": False,
     "note": "Low energy line. Very sensitive to the HPGe dead layer."},

    {"element": "Eu", "target": 151, "abundance": 47.81, "molar_mass": 151.964,
     "sigma_b": 9200.0, "product": "Eu-152", "half_life_s": _hl(13.517, "y"),
     "lines": [(121.8, 28.6), (344.3, 26.6), (1408.0, 21.0), (964.1, 14.6)],
     "checked": False,
     "note": "Huge cross section, and a standard efficiency-calibration source."},

    {"element": "W", "target": 186, "abundance": 28.43, "molar_mass": 183.84,
     "sigma_b": 38.1, "product": "W-187", "half_life_s": _hl(23.72, "h"),
     "lines": [(685.7, 27.3), (479.5, 21.8)], "checked": False, "note": ""},

    {"element": "Au", "target": 197, "abundance": 100.0, "molar_mass": 196.967,
     "sigma_b": 98.7, "product": "Au-198", "half_life_s": _hl(2.6947, "d"),
     "lines": [(411.8, 95.6)], "checked": False,
     "note": "The standard flux monitor. Single clean line."},

    {"element": "Hf", "target": 180, "abundance": 35.08, "molar_mass": 178.49,
     "sigma_b": 13.0, "product": "Hf-181", "half_life_s": _hl(42.39, "d"),
     "lines": [(482.2, 80.5), (133.0, 43.3)], "checked": False, "note": ""},

    {"element": "Th", "target": 232, "abundance": 100.0, "molar_mass": 232.038,
     "sigma_b": 7.35, "product": "Pa-233", "half_life_s": _hl(26.975, "d"),
     "lines": [(311.9, 38.5), (300.1, 6.6)], "checked": False,
     "note": "Counted via the Pa-233 daughter. Th-233 (22 min) treated as instant."},

    {"element": "U", "target": 238, "abundance": 99.274, "molar_mass": 238.029,
     "sigma_b": 2.68, "product": "Np-239", "half_life_s": _hl(2.356, "d"),
     "lines": [(277.6, 14.4), (228.2, 11.4)], "checked": False,
     "note": "Counted via the Np-239 daughter. U-239 (23 min) treated as instant. "
             "Fission products are not modelled."},
]

ELEMENTS = sorted({n["element"] for n in NUCLIDES})


def routes_for(element):
    return [n for n in NUCLIDES if n["element"] == element]


def verify_report():
    """Which table entries still need checking against an evaluated library."""
    unchecked = [f'{n["element"]}-{n["target"]} -> {n["product"]}'
                 for n in NUCLIDES if not n.get("checked")]
    return unchecked


# ---------------------------------------------------------------------------
# Activation maths
# ---------------------------------------------------------------------------

def decay_constant(half_life_s):
    return math.log(2.0) / half_life_s


def saturation_factor(half_life_s, t_irr_s):
    """Fraction of saturation activity reached after irradiating for t_irr."""
    lam = decay_constant(half_life_s)
    return 1.0 - math.exp(-lam * t_irr_s)


def decay_factor(half_life_s, t_decay_s):
    """Surviving fraction after cooling for t_decay."""
    return math.exp(-decay_constant(half_life_s) * t_decay_s)


def counting_factor(half_life_s, t_count_s):
    """
    Integral of the decay over the counting window, expressed as the number of
    decays per unit activity at the start of the count:  (1 - e^(-lam*t))/lam.
    """
    lam = decay_constant(half_life_s)
    return (1.0 - math.exp(-lam * t_count_s)) / lam


def target_atoms(mass_g, concentration_ppm, molar_mass, abundance_pct):
    """Number of target-isotope nuclei in the sample."""
    element_mass_g = mass_g * concentration_ppm * 1e-6
    element_moles = element_mass_g / molar_mass
    return element_moles * AVOGADRO * (abundance_pct / 100.0)


def activate(composition, mass_g, flux, t_irr_s, t_decay_s, t_count_s,
             elements=None):
    """
    Run every known route for the elements present.

    composition   {element_symbol: concentration_ppm}
    mass_g        total sample mass in grams
    flux          thermal neutron flux, n/cm2/s
    t_irr_s       irradiation time
    t_decay_s     cooling time between end of irradiation and start of count
    t_count_s     live counting time
    elements      optional whitelist of element symbols

    Returns a list of dicts, one per activation route that produced anything.
    """
    results = []
    for route in NUCLIDES:
        el = route["element"]
        if el not in composition:
            continue
        if elements is not None and el not in elements:
            continue
        value = composition[el]
        ppm = entry_ppm(value)
        if ppm <= 0:
            continue
        isotopes = entry_isotopes(value)

        # A declared isotope mix overrides the natural abundance, and shifts the
        # molar mass with it. Both matter: enrichment changes how many target
        # nuclei a given sample mass contains.
        molar = effective_molar_mass(el, isotopes, route["molar_mass"])
        abundance = abundance_for(isotopes, route["target"], route["abundance"])
        if abundance <= 0:
            continue

        n_target = target_atoms(mass_g, ppm, molar, abundance)
        # Reaction rate assumes a thin sample: no neutron self-shielding, and
        # negligible burn-up of the target. Both hold for trace elements.
        rate = n_target * route["sigma_b"] * BARN_CM2 * flux

        hl = route["half_life_s"]
        a_eoi = rate * saturation_factor(hl, t_irr_s)          # Bq at end of irradiation
        a_start = a_eoi * decay_factor(hl, t_decay_s)          # Bq when counting starts
        decays = a_start * counting_factor(hl, t_count_s)      # total decays in the window

        results.append({
            "element": el,
            "target": f'{el}-{route["target"]}',
            "product": route["product"],
            "concentration_ppm": ppm,
            "abundance_pct": abundance,
            "enriched": isotopes is not None,
            "half_life_s": hl,
            "n_target": n_target,
            "activity_eoi_bq": a_eoi,
            "activity_at_count_bq": a_start,
            "decays_in_count": decays,
            "lines": route["lines"],
            "beta_plus": float(route.get("beta_plus", 0.0)),
            "cascades": route.get("cascades", []),
            "note": route.get("note", ""),
        })
    return results


def emission_lines(inventory, min_gammas=1.0, merge_kev=0.0,
                   include_annihilation=True):
    """
    Flatten an inventory into the gamma emission list.

    Returns rows of {energy_kev, gammas, product, element, intensity_pct},
    sorted by energy. `gammas` is the number emitted into 4-pi over the whole
    counting window - detector efficiency is NOT applied here, that is the
    response matrix's job.

    Positron emitters contribute a 511 keV annihilation line. It is built here
    rather than stored in the table because it is not a nuclear transition: the
    positron leaves the nucleus, slows down, and annihilates with an atomic
    electron, giving two photons. Every beta-plus emitter in the sample feeds
    the same line, so their contributions are summed into one row.

    min_gammas drops lines too weak to matter. merge_kev, if set, combines lines
    closer together than that, which is useful when the detector could not
    resolve them anyway.
    """
    rows = []
    annihilation = 0.0
    contributors = []
    for item in inventory:
        for energy, intensity in item["lines"]:
            gammas = item["decays_in_count"] * (intensity / 100.0)
            if gammas < min_gammas:
                continue
            rows.append({
                "energy_kev": float(energy),
                "gammas": gammas,
                "product": item["product"],
                "element": item["element"],
                "intensity_pct": float(intensity),
            })
        bp = float(item.get("beta_plus", 0.0))
        if include_annihilation and bp > 0:
            n = item["decays_in_count"] * (bp / 100.0) * PHOTONS_PER_POSITRON
            if n > 0:
                annihilation += n
                contributors.append((item["product"], n))

    if annihilation >= min_gammas:
        contributors.sort(key=lambda c: -c[1])
        rows.append({
            "energy_kev": ANNIHILATION_KEV,
            "gammas": annihilation,
            "product": "annihilation",
            "element": "+".join(c[0] for c in contributors),
            "intensity_pct": 0.0,          # not a per-decay branching ratio
            "annihilation": True,
            "contributors": contributors,
        })

    rows.sort(key=lambda r: r["energy_kev"])

    if merge_kev > 0 and rows:
        merged = [rows[0]]
        for row in rows[1:]:
            last = merged[-1]
            if abs(row["energy_kev"] - last["energy_kev"]) <= merge_kev:
                total = last["gammas"] + row["gammas"]
                last["energy_kev"] = (
                    last["energy_kev"] * last["gammas"] + row["energy_kev"] * row["gammas"]
                ) / total if total > 0 else last["energy_kev"]
                last["gammas"] = total
                if row["product"] not in last["product"]:
                    last["product"] += "+" + row["product"]
            else:
                merged.append(row)
        rows = merged
    return rows


def cascades_from_inventory(inventory):
    """
    Absolute cascade rates for the counting window.

    Returns [{"product", "gammas": [E...], "events": n}] where events is how
    many times that full sequence was emitted. A detector cannot resolve the
    members in time, so this is what drives coincidence summing.
    """
    out = []
    for item in inventory:
        for c in item.get("cascades", []):
            n = item["decays_in_count"] * float(c["prob"])
            if n > 0:
                out.append({"product": item["product"],
                            "gammas": [float(g) for g in c["gammas"]],
                            "events": n})
    return out


def cascading_products():
    """Which nuclides have cascade data, for reporting what is and is not covered."""
    have, missing = [], []
    for n in NUCLIDES:
        if n.get("cascades"):
            have.append(n["product"])
        elif len(n["lines"]) > 1:
            missing.append(n["product"])
    return have, missing


def interferences(rows, window_kev=2.0):
    """
    Find lines from different products that sit within window_kev of each other.
    These are the cases where a naive peak-area analysis will misattribute
    counts, and they are worth labelling in a benchmark dataset.
    """
    clashes = []
    for i, a in enumerate(rows):
        for b in rows[i + 1:]:
            if b["energy_kev"] - a["energy_kev"] > window_kev:
                break
            if a["product"] != b["product"]:
                clashes.append((a, b))
    return clashes


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

def write_emission_csv(rows, path):
    with open(path, "w", newline="", encoding="ascii") as f:
        w = csv.writer(f)
        w.writerow(["energy_kev", "gammas_emitted", "product", "element",
                    "intensity_pct"])
        for r in rows:
            w.writerow([f'{r["energy_kev"]:.2f}', f'{r["gammas"]:.6g}',
                        r["product"], r["element"], f'{r["intensity_pct"]:.4g}'])
    return path


def write_inventory_csv(inventory, path):
    with open(path, "w", newline="", encoding="ascii") as f:
        w = csv.writer(f)
        w.writerow(["element", "target", "product", "concentration_ppm",
                    "half_life_s", "activity_eoi_bq", "activity_at_count_bq",
                    "decays_in_count"])
        for i in inventory:
            w.writerow([i["element"], i["target"], i["product"],
                        f'{i["concentration_ppm"]:.6g}', f'{i["half_life_s"]:.6g}',
                        f'{i["activity_eoi_bq"]:.6g}',
                        f'{i["activity_at_count_bq"]:.6g}',
                        f'{i["decays_in_count"]:.6g}'])
    return path


def write_manifest(path, params, inventory, rows):
    """Record exactly what produced this emission list, for reproducibility."""
    with open(path, "w", encoding="ascii") as f:
        f.write("# NAA activation run\n")
        f.write("# Generated by Geant4 Project Builder, activation module.\n")
        f.write("#\n")
        f.write("# WARNING: the bundled nuclear data is unverified. Check every\n")
        f.write("# cross section, half-life and branching ratio against an\n")
        f.write("# evaluated library before publishing results.\n\n")
        for k, v in params.items():
            f.write(f"{k} = {v}\n")
        f.write(f"\nroutes_activated = {len(inventory)}\n")
        f.write(f"emission_lines = {len(rows)}\n")
        unchecked = verify_report()
        f.write(f"unverified_data_entries = {len(unchecked)}\n")
    return path


# ---------------------------------------------------------------------------
# Presets
# ---------------------------------------------------------------------------

# Rough elemental compositions, in ppm, for developing against. These are
# indicative only - for validation work use the certified values that come with
# whatever reference material you actually count.
SAMPLE_PRESETS = {
    "Geological (basalt-like)": {
        "Na": 18000, "K": 4000, "Sc": 35, "Ti": 8000, "V": 300, "Cr": 200,
        "Mn": 1500, "Fe": 80000, "Co": 45, "Zn": 100, "As": 2, "La": 15,
        "Sm": 5, "Eu": 1.5, "Hf": 4, "Th": 2, "U": 0.5,
    },
    "Biological (plant-like)": {
        "Na": 200, "Cl": 3000, "K": 20000, "Mn": 50, "Fe": 200, "Co": 0.2,
        "Cu": 10, "Zn": 30, "As": 0.1, "Br": 10, "Sb": 0.05,
    },
    "Steel-like alloy": {
        "Cr": 180000, "Mn": 10000, "Fe": 700000, "Co": 500, "Cu": 3000,
        "V": 500, "W": 1000,
    },
    "Gold flux monitor": {"Au": 1000000},
    "Empty": {},
}

IRRADIATION_PRESETS = {
    "Short (1 min, 5 min decay)": (1 * MINUTE, 5 * MINUTE, 5 * MINUTE),
    "Medium (1 h, 1 d decay)": (1 * HOUR, 1 * DAY, 1 * HOUR),
    "Long (8 h, 7 d decay)": (8 * HOUR, 7 * DAY, 4 * HOUR),
    "Long (8 h, 30 d decay)": (8 * HOUR, 30 * DAY, 8 * HOUR),
}


# ---------------------------------------------------------------------------
# Full element list
#
# Sample composition is not limited to elements that activate: the matrix
# elements still carry mass, and they matter for self-shielding and gamma
# attenuation later. So the element picker offers the whole table, and simply
# marks which ones have an activation route.
#
# Standard atomic weights, rounded. For elements with no stable isotope the
# mass number of the longest-lived one is used.
# ---------------------------------------------------------------------------

ELEMENT_DATA = {
    "H": (1, "Hydrogen", 1.008), "He": (2, "Helium", 4.0026),
    "Li": (3, "Lithium", 6.94), "Be": (4, "Beryllium", 9.0122),
    "B": (5, "Boron", 10.81), "C": (6, "Carbon", 12.011),
    "N": (7, "Nitrogen", 14.007), "O": (8, "Oxygen", 15.999),
    "F": (9, "Fluorine", 18.998), "Ne": (10, "Neon", 20.180),
    "Na": (11, "Sodium", 22.990), "Mg": (12, "Magnesium", 24.305),
    "Al": (13, "Aluminium", 26.982), "Si": (14, "Silicon", 28.085),
    "P": (15, "Phosphorus", 30.974), "S": (16, "Sulfur", 32.06),
    "Cl": (17, "Chlorine", 35.45), "Ar": (18, "Argon", 39.95),
    "K": (19, "Potassium", 39.098), "Ca": (20, "Calcium", 40.078),
    "Sc": (21, "Scandium", 44.956), "Ti": (22, "Titanium", 47.867),
    "V": (23, "Vanadium", 50.942), "Cr": (24, "Chromium", 51.996),
    "Mn": (25, "Manganese", 54.938), "Fe": (26, "Iron", 55.845),
    "Co": (27, "Cobalt", 58.933), "Ni": (28, "Nickel", 58.693),
    "Cu": (29, "Copper", 63.546), "Zn": (30, "Zinc", 65.38),
    "Ga": (31, "Gallium", 69.723), "Ge": (32, "Germanium", 72.630),
    "As": (33, "Arsenic", 74.922), "Se": (34, "Selenium", 78.971),
    "Br": (35, "Bromine", 79.904), "Kr": (36, "Krypton", 83.798),
    "Rb": (37, "Rubidium", 85.468), "Sr": (38, "Strontium", 87.62),
    "Y": (39, "Yttrium", 88.906), "Zr": (40, "Zirconium", 91.224),
    "Nb": (41, "Niobium", 92.906), "Mo": (42, "Molybdenum", 95.95),
    "Tc": (43, "Technetium", 98.0), "Ru": (44, "Ruthenium", 101.07),
    "Rh": (45, "Rhodium", 102.91), "Pd": (46, "Palladium", 106.42),
    "Ag": (47, "Silver", 107.87), "Cd": (48, "Cadmium", 112.41),
    "In": (49, "Indium", 114.82), "Sn": (50, "Tin", 118.71),
    "Sb": (51, "Antimony", 121.76), "Te": (52, "Tellurium", 127.60),
    "I": (53, "Iodine", 126.90), "Xe": (54, "Xenon", 131.29),
    "Cs": (55, "Caesium", 132.91), "Ba": (56, "Barium", 137.33),
    "La": (57, "Lanthanum", 138.91), "Ce": (58, "Cerium", 140.12),
    "Pr": (59, "Praseodymium", 140.91), "Nd": (60, "Neodymium", 144.24),
    "Pm": (61, "Promethium", 145.0), "Sm": (62, "Samarium", 150.36),
    "Eu": (63, "Europium", 151.96), "Gd": (64, "Gadolinium", 157.25),
    "Tb": (65, "Terbium", 158.93), "Dy": (66, "Dysprosium", 162.50),
    "Ho": (67, "Holmium", 164.93), "Er": (68, "Erbium", 167.26),
    "Tm": (69, "Thulium", 168.93), "Yb": (70, "Ytterbium", 173.05),
    "Lu": (71, "Lutetium", 174.97), "Hf": (72, "Hafnium", 178.49),
    "Ta": (73, "Tantalum", 180.95), "W": (74, "Tungsten", 183.84),
    "Re": (75, "Rhenium", 186.21), "Os": (76, "Osmium", 190.23),
    "Ir": (77, "Iridium", 192.22), "Pt": (78, "Platinum", 195.08),
    "Au": (79, "Gold", 196.97), "Hg": (80, "Mercury", 200.59),
    "Tl": (81, "Thallium", 204.38), "Pb": (82, "Lead", 207.2),
    "Bi": (83, "Bismuth", 208.98), "Po": (84, "Polonium", 209.0),
    "At": (85, "Astatine", 210.0), "Rn": (86, "Radon", 222.0),
    "Fr": (87, "Francium", 223.0), "Ra": (88, "Radium", 226.0),
    "Ac": (89, "Actinium", 227.0), "Th": (90, "Thorium", 232.04),
    "Pa": (91, "Protactinium", 231.04), "U": (92, "Uranium", 238.03),
}

ALL_ELEMENTS = sorted(ELEMENT_DATA, key=lambda s: ELEMENT_DATA[s][0])


def element_label(symbol):
    """'Na  11  Sodium  [Na-24]' - what the picker shows."""
    z, name, _ = ELEMENT_DATA.get(symbol, (0, symbol, 0.0))
    products = [r["product"] for r in routes_for(symbol)]
    tail = "  -> " + ", ".join(products) if products else "  (no route)"
    return f"{symbol:<3} {z:>3}  {name}{tail}"


def element_from_label(label):
    return label.split()[0] if label else ""


def activates(symbol):
    return bool(routes_for(symbol))


# ---------------------------------------------------------------------------
# Composition entries with optional isotopic enrichment
#
# A composition value may be either a bare number (ppm, natural abundances) or
# a dict {"ppm": float, "isotopes": [...]}. The dict form overrides the natural
# abundance in the nuclide table, which is the whole point of being able to
# specify enrichment: 90% Li-6 activates very differently from natural lithium.
# ---------------------------------------------------------------------------

def make_entry(ppm, isotopes=None):
    return {"ppm": float(ppm), "isotopes": list(isotopes) if isotopes else None}


def entry_ppm(value):
    return float(value["ppm"]) if isinstance(value, dict) else float(value)


def entry_isotopes(value):
    return value.get("isotopes") if isinstance(value, dict) else None


def effective_molar_mass(symbol, isotopes, fallback):
    """
    Molar mass implied by a custom isotope mix. Enrichment shifts it - lithium
    enriched to 90% Li-6 is measurably lighter than natural lithium, and that
    changes how many atoms a given mass contains.
    """
    if not isotopes:
        return fallback
    total = sum(float(i["abundance"]) for i in isotopes)
    if total <= 0:
        return fallback
    return sum(float(i["abundance"]) * float(i["mass"]) for i in isotopes) / total


def abundance_for(isotopes, mass_number, natural):
    """Abundance of one isotope in a custom mix, or the natural value."""
    if not isotopes:
        return natural
    for iso in isotopes:
        if int(iso["A"]) == int(mass_number):
            return float(iso["abundance"])
    return 0.0      # explicitly absent from the declared mix
