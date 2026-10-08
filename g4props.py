"""
g4props.py - where the constants come from.

A model needs a great many numbers nobody wants to be asked for: a thermal
conductivity, a specific heat, an elastic modulus, a melting point, an
absorption cross section. There is no way to derive most of them - they are
measurements - so the only honest answers are to have them written down, to
combine ones that are, or to say plainly that a number is an estimate.

This module does all three, in that order, and never asks:

    stated      the user set it on the mixture. Nothing overrules that.
    measured    a value for that substance is in the table below.
    mixed       combined from the components by the property's own rule.
    derived     computed exactly from composition - cross sections are the
                real case, since a macroscopic one genuinely is the sum of its
                parts and enrichment is already known.
    estimated   a correlation from something else that is known.
    class       a placeholder for the kind of material it is. Better than
                nothing, and worse than everything else here.

Every answer carries which of those it was, so a run can report that it took
the conductivity of a polymer from a class average without stopping to ask.
That is the whole point: the user is not interrupted, and the model does not
pretend the number was measured.

Mixing rules
------------
Only some properties combine linearly, and using the wrong rule is a quiet way
to be wrong:

    mass        specific heat. Additive per kilogram, which is Kopp's rule.
    volume      thermal expansion, emissivity.
    geometric   thermal conductivity. The arithmetic mean is the parallel
                bound and the harmonic mean the series bound; with the
                microstructure unknown the geometric mean sits between them,
                and both bounds are reported so the spread is visible.
    hill        elastic moduli. The mean of the Voigt and Reuss bounds.
    lowest      melting point. What matters is the first thing to melt.
    additive    macroscopic cross sections, per unit volume.

Provenance, not precision
-------------------------
None of this makes a number right. It makes it traceable, which is the part a
user cannot recover afterwards. Values are conventional room-temperature ones
and several are strongly temperature dependent - the conductivity of UO2 halves
between 300 K and 1500 K - so a model that turns on one of these should be
given a measured value rather than trusting the table.
"""

import math
import os

MODULE_VERSION = 2

GAS_CONSTANT = 8.314462618
LORENZ = 2.44e-8            # W ohm / K^2, for Wiedemann-Franz
AVOGADRO = 6.02214076e23
BARN_M2 = 1e-28

TIERS = ("stated", "measured", "derived", "mixed", "estimated", "class", "n/a")


class PropertyError(ValueError):
    """A name that is no property this app holds - asked for, it is refused
    by name rather than answered with zero (stage 7b, M0c (3))."""


def not_a_property(name):
    return (f"{name!r} is not a material property this app holds; it holds "
            + ", ".join(PROPERTIES) + ".")


def tier_word(value):
    """
    The one word a person is shown for how a property is known (stage 7b,
    M0c (B3)): MEASURED (measured or derived from a measurement), ESTIMATE
    (mixed from its parts, estimated, or a class's value), YOURS (stated by
    a person for this material), NOT KNOWN (n/a, or nothing at all).
    """
    if value is None or not value.known():
        return "NOT KNOWN"
    if value.tier == "stated":
        return "YOURS"
    if value.tier in ("measured", "derived"):
        return "MEASURED"
    return "ESTIMATE"


class Value:
    """One property, with where it came from."""

    __slots__ = ("name", "value", "unit", "tier", "source", "note", "bounds")

    def __init__(self, name, value, unit="", tier="class", source="",
                 note="", bounds=None):
        self.name = name
        self.value = value
        self.unit = unit
        self.tier = tier
        self.source = source
        self.note = note
        self.bounds = bounds        # (low, high) where a rule gives a spread

    def trustworthy(self):
        """Mixed counts: it is only ever called mixed when every component
        behind it was stated or measured. n/a does not: it is no value at all,
        so nothing may compute on it, and a property a method needs that is
        n/a for this material is one to give (stage 7b, M0c (4))."""
        return self.tier in ("stated", "measured", "derived", "mixed")

    def known(self):
        return self.tier != "n/a" and not (self.tier == "class"
                                           and self.value == 0.0)

    def describe(self):
        text = f"{self.value:.4g} {self.unit}".strip()
        text += f"   [{self.tier}]"
        if self.source:
            text += f" {self.source}"
        if self.bounds and self.bounds[0] != self.bounds[1]:
            text += f"   (between {self.bounds[0]:.4g} and {self.bounds[1]:.4g})"
        return text

    def __float__(self):
        return float(self.value)

    def __repr__(self):
        return f"<{self.name} {self.value:.4g} {self.unit} {self.tier}>"


class Property:
    """One thing that can be asked about a material."""

    def __init__(self, name, unit, label, mixing="mass", note="",
                 phases=("solid", "liquid", "gas")):
        self.name = name
        self.unit = unit
        self.label = label
        self.mixing = mixing
        self.note = note
        # Where the question means anything. A liquid has no Young's modulus
        # and a solid has no viscosity, and reporting those as missing data
        # buries the gaps that are real among a pile of non-questions.
        self.phases = tuple(phases)

    def applies_to(self, phase):
        return phase in self.phases


PROPERTIES = {p.name: p for p in [
    Property("conductivity", "W/m/K", "Thermal conductivity", "geometric",
             "Strongly temperature dependent in ceramics and in UO2."),
    Property("specific_heat", "J/kg/K", "Specific heat", "mass",
             "Additive per kilogram - Kopp's rule - which is exact enough."),
    Property("melting_point", "K", "Melting point", "mass",
             "Mass weighted, with the lowest-melting component as the lower "
             "bound - right for an alloy, optimistic for a laminate where the "
             "weakest layer really does decide."),
    Property("expansion", "1/K", "Linear thermal expansion", "volume"),
    Property("youngs_modulus", "Pa", "Young's modulus", "hill",
             phases=("solid",)),
    Property("poisson_ratio", "", "Poisson ratio", "volume", phases=("solid",)),
    Property("yield_strength", "Pa", "Yield strength", "mass",
             "Mass weighted, with the weakest component as the lower bound. "
             "The bound is the right answer for a laminate, the mean for an "
             "alloy, and the truth is usually nearer the bound.",
             phases=("solid",)),
    Property("emissivity", "", "Surface emissivity", "dominant",
             "A surface property. A steel shell around polystyrene radiates "
             "like steel, so the majority phase is used rather than a blend - "
             "and if the surface is not what the bulk is, state it.",
             phases=("solid", "liquid")),
    Property("resistivity", "ohm.m", "Electrical resistivity", "geometric"),
    Property("viscosity", "Pa.s", "Dynamic viscosity", "geometric",
             phases=("liquid", "gas")),
    Property("displacement_energy", "eV", "Displacement threshold", "mass",
             phases=("solid",)),
]}


# What any material can have, property by property: (low, low included, high,
# high included, the words). A value outside is refused by name - by
# `Mixture.state`, and at compile (`g4study.properties_out_of_range`,
# `Domain.check_reads`) - never run to a meaningless number (stage 7b;
# Reviewer's H2 on piece 2's merge, Gate's contract: a stated conductivity of
# 0 ran study 02 to 1.02e9 K). Measured before they were set: every value the
# library, a recipe and the 51 shipped files hold is inside
# (stage7b_measurements/h2/measure_ranges.out); a melting point 159 K
# (ethanol) to 3800 K, an emissivity of 0 the gases' class value.
INFINITY = float("inf")
ABOVE_ZERO = (0.0, False, INFINITY, False, "above 0")
RANGES = {
    "conductivity": ABOVE_ZERO,
    "specific_heat": ABOVE_ZERO,
    "melting_point": ABOVE_ZERO,
    # negative expansion is real (a few ceramics, water below 4 C)
    "expansion": (-INFINITY, False, INFINITY, False, "any finite value, of either sign"),
    "youngs_modulus": ABOVE_ZERO,
    "poisson_ratio": (-1.0, True, 0.5, True, "between -1 and 0.5"),
    "yield_strength": ABOVE_ZERO,
    "emissivity": (0.0, True, 1.0, True, "between 0 and 1"),
    "resistivity": ABOVE_ZERO,
    "viscosity": ABOVE_ZERO,
    "displacement_energy": ABOVE_ZERO,
}


def range_refusal(name, value):
    """The sentence that refuses `value` for property `name` - "<property>
    <value> <unit> is outside what any material has: <range>", the words the
    window shows - or None where it is inside, or `name` is no property."""
    rule = RANGES.get(name)
    if rule is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        number = float("nan")
    low, low_included, high, high_included, words = rule
    if math.isfinite(number) and (number > low or (low_included and number == low)) \
            and (number < high or (high_included and number == high)):
        return None
    unit = PROPERTIES[name].unit
    return (f"{name} {_as_given(number)}" + (f" {unit}" if unit else "")
            + f" is outside what any material has: {words}")


def _as_given(number):
    """A number as it was given: short where the short form is the same
    number (-5, -2e+11), every digit where it is not - 0.5000001 is not 0.5
    (Reviewer's J3 on the merge)."""
    short = f"{number:g}"
    return short if not math.isfinite(number) or float(short) == number else repr(number)


# ===========================================================================
# Measured values, by substance
#
# Conventional room-temperature values for the substances in the molecule
# library. Blank entries fall through to an estimate or a class average rather
# than to a fabricated number - a gap here is a gap the model will report.
# ===========================================================================

def _p(k=None, cp=None, tm=None, alpha=None, E=None, nu=None, sy=None,
       eps=None, rho_e=None, mu=None, ed=None):
    return {name: value for name, value in (
        ("conductivity", k), ("specific_heat", cp), ("melting_point", tm),
        ("expansion", alpha), ("youngs_modulus", E), ("poisson_ratio", nu),
        ("yield_strength", sy), ("emissivity", eps), ("resistivity", rho_e),
        ("viscosity", mu), ("displacement_energy", ed)) if value is not None}


SUBSTANCES = {
    # -- metals ------------------------------------------------------------
    "Iron": _p(k=80.4, cp=449, tm=1811, alpha=11.8e-6, E=211e9, nu=0.29,
               sy=1.4e8, eps=0.31, rho_e=9.7e-8, ed=40.0),
    "Chromium": _p(k=93.9, cp=449, tm=2180, alpha=4.9e-6, E=279e9, nu=0.21,
                   rho_e=1.25e-7, ed=40.0),
    "Nickel": _p(k=90.9, cp=444, tm=1728, alpha=13.4e-6, E=200e9, nu=0.31,
                 sy=1.4e8, rho_e=6.99e-8, ed=40.0),
    "Zirconium": _p(k=22.6, cp=278, tm=2128, alpha=5.7e-6, E=88e9, nu=0.34,
                    sy=2.3e8, rho_e=4.21e-7, ed=40.0),
    "Aluminium": _p(k=237, cp=897, tm=933, alpha=23.1e-6, E=70e9, nu=0.35,
                    sy=3.5e7, eps=0.09, rho_e=2.65e-8, ed=25.0),
    "Copper": _p(k=401, cp=385, tm=1358, alpha=16.5e-6, E=130e9, nu=0.34,
                 sy=7e7, eps=0.04, rho_e=1.68e-8, ed=30.0),
    "Lead": _p(k=35.3, cp=129, tm=600.6, alpha=28.9e-6, E=16e9, nu=0.44,
               rho_e=2.08e-7, ed=25.0),
    "Tungsten": _p(k=173, cp=132, tm=3695, alpha=4.5e-6, E=411e9, nu=0.28,
                   sy=5.5e8, rho_e=5.6e-8, ed=90.0),
    "Titanium": _p(k=21.9, cp=523, tm=1941, alpha=8.6e-6, E=116e9, nu=0.32,
                   sy=2.4e8, rho_e=4.2e-7, ed=30.0),
    "Molybdenum": _p(k=138, cp=251, tm=2896, alpha=4.8e-6, E=329e9, nu=0.31,
                     rho_e=5.34e-8, ed=60.0),
    "Manganese": _p(k=7.81, cp=479, tm=1519, alpha=21.7e-6, rho_e=1.44e-6),
    "Niobium": _p(k=53.7, cp=265, tm=2750, alpha=7.3e-6, E=105e9, nu=0.4,
                  rho_e=1.52e-7, ed=60.0),
    "Tin": _p(k=66.8, cp=228, tm=505, alpha=22.0e-6, E=50e9, nu=0.36,
              rho_e=1.09e-7),
    "Magnesium": _p(k=156, cp=1023, tm=923, alpha=24.8e-6, E=45e9, nu=0.29,
                    rho_e=4.39e-8),
    "Calcium": _p(k=201, cp=647, tm=1115, alpha=22.3e-6, E=20e9, nu=0.31),
    "Sodium": _p(k=142, cp=1228, tm=371, alpha=71e-6, rho_e=4.77e-8,
                 mu=7.0e-4),
    "Beryllium": _p(k=200, cp=1825, tm=1560, alpha=11.3e-6, E=287e9, nu=0.032,
                    rho_e=3.56e-8, ed=31.0),
    "Graphite": _p(k=100, cp=709, tm=3800, alpha=4.9e-6, E=10e9, nu=0.2,
                   eps=0.8, rho_e=1e-5, ed=31.0),
    "Boron": _p(k=27.0, cp=1026, tm=2349, E=320e9, nu=0.21),
    "Lithium": _p(k=84.8, cp=3582, tm=453, alpha=46e-6, rho_e=9.28e-8),
    "Cadmium": _p(k=96.6, cp=232, tm=594, alpha=30.8e-6, E=50e9, nu=0.30,
                  rho_e=7.27e-8),
    "Gadolinium": _p(k=10.6, cp=236, tm=1585, alpha=9.4e-6, E=54.8e9, nu=0.26,
                     rho_e=1.31e-6),
    "Hafnium": _p(k=23.0, cp=144, tm=2506, alpha=5.9e-6, E=78e9, nu=0.37,
                  rho_e=3.31e-7),
    "Silver": _p(k=429, cp=235, tm=1235, alpha=18.9e-6, E=83e9, nu=0.37,
                 rho_e=1.59e-8),
    "Indium": _p(k=81.8, cp=233, tm=430, alpha=32.1e-6, rho_e=8.0e-8),
    "Germanium": _p(k=60.2, cp=320, tm=1211, alpha=5.8e-6, E=103e9, nu=0.26,
                    rho_e=4.6e-1, ed=15.0),
    "Silicon": _p(k=149, cp=705, tm=1687, alpha=2.6e-6, E=165e9, nu=0.22,
                  rho_e=6.4e2, ed=21.0),
    "Uranium": _p(k=27.5, cp=116, tm=1405, alpha=13.9e-6, E=208e9, nu=0.23,
                  ed=40.0),

    # -- ceramics and oxides ----------------------------------------------
    "Uranium dioxide": _p(k=8.0, cp=235, tm=3138, alpha=10.0e-6, E=200e9,
                          nu=0.32, ed=40.0,
                          eps=0.85),
    "Silica": _p(k=1.4, cp=740, tm=1983, alpha=0.55e-6, E=73e9, nu=0.17),
    "Alumina": _p(k=30.0, cp=880, tm=2345, alpha=8.1e-6, E=370e9, nu=0.22),
    "Zirconia": _p(k=2.0, cp=460, tm=2988, alpha=10.3e-6, E=200e9, nu=0.30),
    "Iron oxide": _p(k=6.0, cp=650, tm=1839, E=200e9, nu=0.25),
    "Calcium carbonate": _p(k=2.2, cp=850, tm=1612),
    "Calcium oxide": _p(k=15.0, cp=750, tm=2886),
    "Magnesium oxide": _p(k=45.0, cp=935, tm=3125, alpha=13.5e-6, E=250e9),
    "Boron carbide": _p(k=30.0, cp=950, tm=2723, alpha=5.0e-6, E=450e9,
                        nu=0.17, ed=30.0),
    "Boron carbide (90% B-10)": _p(k=30.0, cp=950, tm=2723, alpha=5.0e-6,
                                   E=450e9, nu=0.17, ed=30.0),
    "Gadolinia": _p(k=1.5, cp=280, tm=2693),
    "Boric acid": _p(k=0.5, cp=1000, tm=443, E=20e9, nu=0.25),
    "Lithium fluoride": _p(k=11.3, cp=1562, tm=1121, alpha=37e-6),
    "Lithium fluoride (Li-7)": _p(k=11.3, cp=1562, tm=1121, alpha=37e-6),
    "Beryllium fluoride": _p(k=1.0, cp=1200, tm=825),
    "Sodium iodide": _p(k=1.9, cp=350, tm=933),
    "Bismuth germanate": _p(k=2.7, cp=310, tm=1323),

    # -- polymers ----------------------------------------------------------
    "Polyethylene": _p(k=0.40, cp=1900, tm=403, alpha=2.0e-4, E=1.0e9,
                       nu=0.42, sy=2.5e7),
    "PMMA": _p(k=0.19, cp=1470, tm=433, alpha=7.5e-5, E=3.2e9, nu=0.37,
               sy=7.0e7),
    "PTFE": _p(k=0.25, cp=1000, tm=600, alpha=1.2e-4, E=0.5e9, nu=0.46,
               sy=2.3e7),
    "Polystyrene": _p(k=0.14, cp=1300, tm=513, alpha=8.0e-5, E=3.2e9,
                      nu=0.34, sy=4.5e7),
    "Kapton": _p(k=0.12, cp=1090, alpha=2.0e-5, E=2.5e9, nu=0.34, sy=2.3e8),
    "Epoxy": _p(k=0.20, cp=1100, alpha=6.0e-5, E=3.0e9, nu=0.35, sy=7.0e7),

    # -- liquids -----------------------------------------------------------
    "Water": _p(k=0.606, cp=4182, tm=273.15, alpha=2.1e-4, eps=0.95,
                mu=1.0e-3),
    "Heavy water": _p(k=0.595, cp=4220, tm=276.97, mu=1.25e-3),
    "Hydrogen peroxide": _p(k=0.60, cp=2620, tm=272.7, mu=1.24e-3),
    "Ethanol": _p(k=0.171, cp=2440, tm=159, mu=1.2e-3),
    "Nitric acid": _p(k=0.44, cp=1750, tm=231, mu=8.9e-4),
    "Sulfuric acid": _p(k=0.34, cp=1420, tm=283, mu=2.4e-2),

    # -- gases -------------------------------------------------------------
    "Helium": _p(k=0.152, cp=5193, mu=1.99e-5),
    "Hydrogen": _p(k=0.181, cp=14300, mu=8.9e-6),
    "Nitrogen": _p(k=0.026, cp=1040, mu=1.78e-5),
    "Air (as N2)": _p(k=0.026, cp=1005, mu=1.81e-5),
    "Argon": _p(k=0.0177, cp=520, mu=2.23e-5),
    "Carbon dioxide": _p(k=0.0166, cp=846, mu=1.48e-5),
    "Dissolved oxygen": _p(k=0.0266, cp=918, mu=2.05e-5),
    "Chloride": _p(k=0.0089, cp=479, mu=1.34e-5),
}

# Everything enriched shares its parent's mechanical and thermal behaviour:
# isotopes change the nuclear answer, not the elastic modulus.
for _parent, _children in [
        ("Uranium dioxide", ["Uranium dioxide (3.2% enriched)",
                             "Uranium dioxide (4.95% enriched)",
                             "Uranium dioxide (depleted)"])]:
    for _child in _children:
        SUBSTANCES.setdefault(_child, dict(SUBSTANCES[_parent]))


# Last resort, by the kind of material. Openly a placeholder.
CLASS_DEFAULTS = {
    "metal": _p(k=60.0, cp=450, tm=1700, alpha=14e-6, E=150e9, nu=0.30,
                eps=0.3, rho_e=5e-7, ed=40.0),
    "ceramic": _p(k=3.0, cp=800, tm=2200, alpha=8e-6, E=200e9, nu=0.22,
                  eps=0.8, rho_e=1e8, ed=40.0),
    "polymer": _p(k=0.3, cp=1800, tm=450, alpha=1e-4, E=2e9, nu=0.40,
                  eps=0.9, rho_e=1e14, ed=25.0),
    "liquid": _p(k=0.6, cp=4180, tm=273, alpha=2e-4, eps=0.95, mu=1e-3),
    "gas": _p(k=0.03, cp=1000, alpha=3.4e-3, eps=0.0, mu=1.8e-5),
}


# ===========================================================================
# Temperature
#
# Almost everything here moves with temperature, and several move enough to
# change the answer: the conductivity of UO2 falls by two thirds between room
# temperature and a thousand kelvin, while stainless rises by half. A model
# that runs to 900 K on a 293 K number is not slightly wrong.
#
# None of that is derivable, so it is data. Curves are piecewise linear in
# temperature, carry the range they were fitted over, and say where they came
# from. `load_file` adds more from JSON, which is how a measurement of your own
# material - or the output of a simulation, or a table off a datasheet - gets
# in without touching this file.
#
#   (substance, property) -> {"T": [...], "values": [...], "source": ...}
# ===========================================================================

TEMPERATURE = {}


def _curve(substance, prop, temps, values, source="", note=""):
    TEMPERATURE[(substance, prop)] = {
        "T": list(temps), "values": list(values), "source": source, "note": note}
    # A substance that has just gained a curve is temperature-dependent from
    # here on, and anything already cached for it was cached on the promise
    # that it was not.
    _invalidate()


def _interpolate(curve, temperature):
    """Piecewise linear, clamped at the ends. Returns (value, inside range)."""
    # The one place in this module where an answer reads the temperature. The
    # caches upstream watch this counter rather than trying to predict which
    # branch will be taken: an answer computed without touching it provably
    # does not depend on temperature, whatever route it came by.
    _CURVE_READS[0] += 1
    temps, values = curve["T"], curve["values"]
    if not temps:
        return 0.0, False
    if temperature <= temps[0]:
        return values[0], temperature >= temps[0]
    if temperature >= temps[-1]:
        return values[-1], temperature <= temps[-1]
    for index in range(1, len(temps)):
        if temperature <= temps[index]:
            low, high = temps[index - 1], temps[index]
            a, b = values[index - 1], values[index]
            blend = (temperature - low) / (high - low)
            return a + (b - a) * blend, True
    return values[-1], True


def load_file(path):
    """
    Add property data from a JSON file.

    Two shapes, both optional in one file - a flat value, or a curve:

        {"format": "g4props/1",
         "source": "measured on our own material, March 2026",
         "substances": {
           "Zircaloy-4": {
             "conductivity": {"T": [300, 600, 900], "values": [12.7, 16.5, 20.3]},
             "poisson_ratio": 0.37
           }}}

    Anything loaded outranks the bundled table, because somebody who took the
    trouble to measure their own material knows more about it than this file
    does.
    """
    import json
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    source = data.get("source") or os.path.basename(path)
    added = 0
    for substance, properties in (data.get("substances") or {}).items():
        for name, entry in properties.items():
            if isinstance(entry, dict) and "T" in entry:
                _curve(substance, name, entry["T"], entry["values"],
                       entry.get("source", source), entry.get("note", ""))
            else:
                SUBSTANCES.setdefault(substance, {})[name] = float(entry)
            added += 1
    # Everything cached was cached against the bundled table, which this file
    # has just outranked.
    _invalidate()
    return added


def load_directory(folder):
    """Every .json in a folder, so dropping a file in is all it takes."""
    total = 0
    if not os.path.isdir(folder):
        return 0
    for name in sorted(os.listdir(folder)):
        if name.endswith(".json"):
            try:
                total += load_file(os.path.join(folder, name))
            except Exception:
                continue
    return total


# ===========================================================================
# Neutron data
#
# The one family of constants that genuinely is derivable: a macroscopic cross
# section is the sum over what is actually there, and the isotopic composition
# is already known because a molecule may carry its enrichment. So a boron
# carbide at 90% B-10 gets the right answer without anybody typing one.
#
# Thermal (2200 m/s) values in barns, absorption then scattering. Conventional
# evaluated values; check against a current ENDF release before publishing a
# number that turns on them.
# ===========================================================================

NEUTRON_ELEMENT = {
    "H": (0.3326, 20.5), "He": (0.00747, 1.34), "Li": (70.5, 1.4),
    "Be": (0.0076, 6.15), "B": (767.0, 4.27), "C": (0.0035, 4.75),
    "N": (1.90, 10.0), "O": (0.00019, 3.76), "F": (0.0096, 3.64),
    "Na": (0.53, 3.28), "Mg": (0.063, 3.6), "Al": (0.231, 1.5),
    "Si": (0.171, 2.17), "P": (0.172, 3.5), "S": (0.53, 1.0),
    "Cl": (33.5, 16.0), "Ar": (0.675, 0.65), "K": (2.1, 2.0),
    "Ca": (0.43, 3.0), "Ti": (6.1, 4.4), "V": (5.08, 5.0),
    "Cr": (3.05, 3.4), "Mn": (13.3, 2.2), "Fe": (2.56, 11.6),
    "Co": (37.2, 6.0), "Ni": (4.49, 18.5), "Cu": (3.78, 8.0),
    "Zn": (1.11, 4.1), "Zr": (0.185, 6.4), "Nb": (1.15, 6.3),
    "Mo": (2.48, 5.7), "Ag": (63.3, 4.7), "Cd": (2520.0, 6.5),
    "In": (193.8, 2.6), "Sn": (0.626, 4.9), "I": (6.2, 3.6),
    "Xe": (23.9, 4.3), "Gd": (48890.0, 172.0), "Hf": (104.1, 10.2),
    "W": (18.3, 4.6), "Au": (98.65, 7.75), "Pb": (0.171, 11.1),
    "Bi": (0.0338, 9.3), "Ge": (2.20, 8.60), "Th": (7.4, 12.7),
    "U": (7.57, 8.9),
    "Pu": (1017.0, 7.8),
}

# Where an isotope differs enough from its element to be the whole point.
NEUTRON_ISOTOPE = {
    ("H", 1): (0.3326, 30.0), ("H", 2): (0.000519, 4.25),
    ("He", 3): (5333.0, 3.0), ("He", 4): (0.0, 0.76),
    ("Li", 6): (940.0, 0.97), ("Li", 7): (0.0454, 1.4),
    ("B", 10): (3835.0, 2.14), ("B", 11): (0.0055, 5.07),
    ("C", 12): (0.00353, 4.75), ("C", 13): (0.00137, 4.19),
    ("Cd", 113): (20600.0, 12.1),
    ("Gd", 155): (60900.0, 66.0), ("Gd", 157): (254000.0, 1044.0),
    ("U", 233): (574.7, 12.2), ("U", 235): (680.9, 14.0),
    ("U", 238): (2.68, 9.38),
    ("Pu", 239): (1017.0, 7.8), ("Pu", 240): (289.6, 1.5),
    ("Pu", 241): (1380.0, 11.0),
}

# The part of absorption that is fission, for the fissile isotopes.
NEUTRON_FISSION = {("U", 233): 531.1, ("U", 235): 582.6, ("U", 238): 1.2e-5,
                   ("Pu", 239): 747.9, ("Pu", 241): 1012.0}

# Reference temperature of the tabulated values: 2200 m/s is the most probable
# speed of a Maxwellian at 293.6 K.
NEUTRON_T0 = 293.6

# Nuclides whose absorption is NOT 1/v anywhere near thermal, because a
# resonance sits in or beside the thermal range. Scaling these by 1/sqrt(T)
# is not approximately right, it is wrong in the wrong direction - the Cd-113
# resonance at 0.18 eV means a hotter spectrum sees *more* of it, not less.
NON_1V = {("Cd", 113), ("Gd", 155), ("Gd", 157), ("Pu", 239), ("Pu", 241),
          ("U", 235), ("U", 233), ("Xe", 135), ("Sm", 149)}
NON_1V_ELEMENTS = {"Cd", "Gd", "Pu", "Xe", "Sm"}


def thermal_scale(temperature, symbol=None, mass_number=None):
    """
    How a thermal cross section moves with temperature.

    For a 1/v absorber the cross section goes as one over the neutron speed,
    and the most probable speed of a Maxwellian goes as the square root of the
    temperature - so the cross section falls as 1/sqrt(T). That much really is
    derivable, and it is worth having: a cross section quoted at 293 K is 36%
    too high for a coolant at 550 K.

    Two honesty notes. The Maxwellian-average factor of sqrt(pi)/2 is *not*
    applied, so this stays the cross section at the most probable speed and the
    reference value is untouched at 293.6 K. And a resonance absorber is not
    scaled at all, because for those this correction has the wrong sign.
    """
    if temperature is None or temperature <= 0:
        return 1.0, ""
    if mass_number is not None and (symbol, mass_number) in NON_1V:
        return 1.0, f"{symbol}-{mass_number} is not 1/v near thermal"
    if mass_number is None and symbol in NON_1V_ELEMENTS:
        return 1.0, f"{symbol} is not 1/v near thermal"
    return math.sqrt(NEUTRON_T0 / temperature), ""


# ===========================================================================
# Working the answer out
# ===========================================================================

def _material_class(molecule):
    """Which class of matter this behaves like, for a last-resort default."""
    phase = getattr(molecule, "phase", "solid")
    if phase == "gas":
        return "gas"
    if phase == "liquid":
        return "liquid"
    elements = getattr(molecule, "elements", {}) or {}
    metals = {"Fe", "Cr", "Ni", "Al", "Cu", "Zr", "Ti", "W", "Mo", "Nb", "Ta",
              "V", "Mn", "Co", "Sn", "Pb", "Ag", "Au", "Mg", "Be", "Zn", "Na",
              "K", "Li", "Cd", "Gd", "Hf", "In", "U", "Th", "Pu", "Ca"}
    if len(elements) == 1 and next(iter(elements)) in metals:
        return "metal"
    if "C" in elements and "H" in elements:
        return "polymer"
    return "ceramic"


def for_molecule(name, molecule=None):
    """Everything measured for one substance, or an empty dict."""
    return dict(SUBSTANCES.get(name, {}))


def _estimate(name, molecule, known):
    """
    A correlation, when there is one worth trusting more than a class average.

    Only two are used, both textbook and both stated as estimates: Dulong and
    Petit for the specific heat of a solid, and Wiedemann-Franz for the thermal
    conductivity of a metal. Anything else falls through to the class default
    rather than to a formula nobody would defend.
    """
    if name == "specific_heat":
        molar = getattr(molecule, "molar_mass", 0.0)
        atoms = molecule.atoms_per_molecule() if molecule else 1
        if molar > 0 and getattr(molecule, "phase", "") == "solid":
            value = 3.0 * GAS_CONSTANT * atoms / (molar * 1e-3)
            return Value(name, value, "J/kg/K", "estimated",
                         "Dulong-Petit",
                         "3R per atom. Within about a fifth for most solids "
                         "above room temperature, and badly low for light "
                         "elements below it.")
    if name == "conductivity":
        resistivity = known.get("resistivity")
        if resistivity and _material_class(molecule) == "metal":
            value = LORENZ * 293.15 / float(resistivity)
            return Value(name, value, "W/m/K", "estimated",
                         "Wiedemann-Franz",
                         "From the electrical resistivity, assuming electrons "
                         "carry the heat. Good for pure metals, poor for "
                         "alloys and meaningless for anything else.")
    return None


# ---------------------------------------------------------------------------
# Caching
#
# A property lookup is pure: the same substance at the same temperature gives
# the same answer with the same provenance. Inside the solver it is asked for
# millions of times - every derivative evaluation asks every body for its heat
# capacity and its conductivity, and the numerical Jacobian repeats that once
# per state variable per step. Profiling a five-second run found 246 000 calls
# to `of` and 96 000 to `mixture_property`, together about half the run time.
#
# Nothing here quantises temperature. Rounding it to a bin would be faster
# still and would be wrong twice over: it would perturb the answer, and it
# would flatten the numerical Jacobian, whose whole method is to move one state
# by 1e-7 of itself and look at what changed. A temperature step that small
# lands inside any bin worth having, so d(property)/dT would read as exactly
# zero and the solver would lose the coupling it exists to find.
#
# What is cached instead is the far larger set of lookups that cannot depend on
# temperature at all. A substance only has a temperature model if somebody
# supplied a curve for it, and about ten have; for every other substance and
# property the answer is a table entry, a correlation or a class default, and
# is the same at 300 K as at 3000 K. Those are cached on identity and returned
# as the same object - no caller mutates a Value, and `describe` and the review
# page read the provenance off it exactly as before.
#
# The cache is dropped whenever the data underneath it changes: loading a file
# from properties/ outranks the bundled table, and a mixture that has been
# edited hashes differently and simply misses.
# ---------------------------------------------------------------------------

_OF_CACHE = {}          # (property, id(molecule), asked without T) -> Value
_MIX_CACHE = {}         # (property, signature, asked without T) -> Value
_FRACTION_CACHE = {}    # (rule, mixture signature) -> {molecule: weight}
_ALIVE = []             # molecules the caches key on, kept so ids stay unique
_CURVE_READS = [0]      # bumped by _interpolate; see the note there


def curve_reads():
    """How many times a temperature curve has been read so far: asked before
    and after one answer, it says whether that answer read a curve (a saved
    run's row says so, stage 7b M1a)."""
    return _CURVE_READS[0]

# One run asks for a few hundred distinct answers. Editing a mixture in the
# geometry page makes a new signature every time the composition changes, so an
# afternoon of adjusting one alloy would otherwise accumulate entries nobody
# will ask for again - and, worse, hold every molecule they mention alive so
# that `id` stays unique. Well above what any model needs, and bounded.
_CACHE_LIMIT = 20000


def _invalidate():
    """Forget every cached property. Called when the data behind them moves."""
    _OF_CACHE.clear()
    _MIX_CACHE.clear()
    _FRACTION_CACHE.clear()
    del _ALIVE[:]


def _room_to_keep():
    """Whether there is space to remember another answer. Empties if not."""
    if (len(_OF_CACHE) + len(_MIX_CACHE) + len(_FRACTION_CACHE)
            < _CACHE_LIMIT):
        return True
    _invalidate()
    return True


def _signature(mixture):
    """
    What a mixture's properties depend on, as a hashable value.

    Content rather than identity, so a mixture edited in the geometry page
    misses the cache instead of answering with what it used to be made of.
    """
    return (getattr(mixture, "label", None),
            tuple(mixture.components),
            frozenset(getattr(mixture, "properties", None) or {}),
            tuple(sorted((getattr(mixture, "stated", None) or {}).items())))


def of(name, molecule, temperature=None):
    """
    One property of one substance, with its provenance.

    `temperature` in kelvin asks for the value there rather than at room
    temperature, which only changes the answer where a temperature model has
    been supplied for that substance - see TEMPERATURE and load_file.
    """
    key = (name, id(molecule), temperature is None)
    hit = _OF_CACHE.get(key)
    if hit is not None:
        return hit
    before = _CURVE_READS[0]
    value = _of(name, molecule, temperature)
    if _CURVE_READS[0] == before and _room_to_keep():
        # It got there without reading a curve, so no temperature could have
        # changed it and every later call may have this same answer.
        _OF_CACHE[key] = value
        _ALIVE.append(molecule)
    return value


def _of(name, molecule, temperature=None):
    """`of` without the cache in front of it."""
    spec = PROPERTIES.get(name)
    unit = spec.unit if spec else ""
    label = getattr(molecule, "name", str(molecule))

    phase = getattr(molecule, "phase", "solid")
    if spec is not None and not spec.applies_to(phase):
        return Value(name, 0.0, unit, "n/a", f"not a {phase} property",
                     f"A {phase} has no {spec.label.lower()}.")

    if temperature is not None:
        curve = TEMPERATURE.get((label, name))
        if curve is not None:
            value, inside = _interpolate(curve, temperature)
            note = curve.get("note", "")
            if not inside:
                note = (note + " " if note else "") + (
                    f"{temperature:.0f} K is outside the range this curve "
                    f"covers; the nearest end was used.")
            return Value(name, value, unit, "measured",
                         curve.get("source", "bundled temperature curve"), note)

    measured = SUBSTANCES.get(label, {})
    if name in measured:
        return Value(name, measured[name], unit, "measured",
                     "bundled property table")

    estimated = _estimate(name, molecule, measured)
    if estimated is not None:
        return estimated

    kind = _material_class(molecule)
    defaults = CLASS_DEFAULTS.get(kind, {})
    if name in defaults:
        return Value(name, defaults[name], unit, "class",
                     f"typical {kind}",
                     f"No measured value for {label}. This is what that class "
                     f"of material usually does, and should be replaced if the "
                     f"answer turns on it.")
    return Value(name, 0.0, unit, "class", "nothing known",
                 f"Nothing here knows the {spec.label.lower() if spec else name} "
                 f"of {label}.")


# -- mixing -----------------------------------------------------------------

def _volume_fractions(mixture):
    """Volume fractions, since most mixing rules are volumetric."""
    volumes, total = [], 0.0
    for molecule, x in mixture.components:
        density = getattr(molecule, "density", 0.0) or 1.0
        volume = x * molecule.molar_mass / density
        volumes.append((molecule, volume))
        total += volume
    if total <= 0:
        return [(m, 1.0 / max(len(mixture.components), 1))
                for m, _x in mixture.components]
    return [(m, v / total) for m, v in volumes]


def _mass_fractions(mixture):
    grams, total = [], 0.0
    for molecule, x in mixture.components:
        mass = x * molecule.molar_mass
        grams.append((molecule, mass))
        total += mass
    if total <= 0:
        return [(m, 1.0 / max(len(mixture.components), 1))
                for m, _x in mixture.components]
    return [(m, g / total) for m, g in grams]


def _weights(rule, mixture):
    """
    How much of the mixture each component speaks for, under one mixing rule.

    Composition does not move with temperature, so this is the same dict for
    the life of the mixture - and it was being rebuilt, list and dict both, on
    every one of the hundred thousand property lookups a run makes.
    """
    key = (rule, _signature(mixture))
    hit = _FRACTION_CACHE.get(key)
    if hit is None:
        hit = dict(_mass_fractions(mixture) if rule == "mass"
                   else _volume_fractions(mixture))
        if _room_to_keep():
            _FRACTION_CACHE[key] = hit
            _ALIVE.extend(m for m, _x in mixture.components)
    return hit


def mixture_property(name, mixture, temperature=None):
    """
    One property of a whole mixture, combined by that property's own rule.

    A single-component mixture is not "mixed" - it is whatever its one
    substance was, and saying otherwise would hide a measured value behind a
    weaker word.
    """
    # Temperature can reach this answer through a curve for the whole material
    # or through a curve on any one component, and several of the routes here
    # return before a component is ever looked at. Rather than predict which,
    # the answer is worked out and then asked whether it read a curve on the
    # way - which is the same question and cannot fall out of step with the
    # branches above it.
    key = (name, _signature(mixture), temperature is None)
    hit = _MIX_CACHE.get(key)
    if hit is not None:
        return hit
    before = _CURVE_READS[0]
    value = _mixture_property(name, mixture, temperature)
    if _CURVE_READS[0] == before and _room_to_keep():
        _MIX_CACHE[key] = value
        _ALIVE.extend(m for m, _x in mixture.components)
    return value


def _mixture_property(name, mixture, temperature=None):
    """`mixture_property` without the cache in front of it."""
    spec = PROPERTIES.get(name)
    if spec is None:
        raise PropertyError(not_a_property(name))
    unit = spec.unit
    # What a person stated for this material beats every other source, and
    # says it is theirs (stage 7b, M0c (B2)).
    stated = (getattr(mixture, "stated", None) or {}).get(name)
    if stated is not None:
        value, source, when = stated
        return Value(name, value, unit, "stated",
                     source + (f", {when}" if when else ""))
    if not mixture.components:
        return Value(name, 0.0, unit, "class", "nothing there")

    # A measured value for the whole thing beats any rule for combining its
    # parts, and for an alloy it is not close.
    # A curve for the whole material, at the temperature asked for.
    label = getattr(mixture, "label", None)
    if label and temperature is not None and (label, name) in TEMPERATURE:
        curve = TEMPERATURE[(label, name)]
        value, inside = _interpolate(curve, temperature)
        note = curve.get("note", "")
        if not inside:
            note = (note + " " if note else "") + (
                f"{temperature:.0f} K is outside the range this curve covers.")
        return Value(name, value, unit, "measured",
                     curve.get("source", "bundled temperature curve"), note)

    # A flat value for the material by name. Anything load_file brought in
    # lands here, which is what lets a file in properties/ override a bundled
    # value for a whole material and not only for a molecule.
    if label:
        loaded = SUBSTANCES.get(label, {})
        if name in loaded:
            return Value(name, loaded[name], unit, "measured",
                         "property file for this material")

    own = getattr(mixture, "properties", None) or {}
    if name in own:
        return Value(name, own[name], unit, "measured",
                     "measured for this material")

    if spec is not None and not spec.applies_to(mixture.dominant_phase()):
        return Value(name, 0.0, unit, "n/a",
                     f"not a {mixture.dominant_phase()} property")

    parts = [(molecule, of(name, molecule, temperature)) for molecule, _x in
             mixture.components]
    if len(parts) == 1:
        return parts[0][1]

    rule = spec.mixing if spec else "mass"
    weights = _weights(rule, mixture)
    values = [(v.value, weights.get(m, 0.0), v) for m, v in parts]
    usable = [(value, weight) for value, weight, _v in values
              if value > 0 and weight > 0]

    worst = min((v.tier for _m, v in parts),
                key=lambda t: TIERS.index(t) if t in TIERS else 99)
    tier = "mixed" if worst in ("stated", "measured") else worst
    bounds = None

    if rule == "dominant":
        # A surface property: whichever component there is most of decides,
        # rather than a blend of things that are not all on the surface.
        best = max(values, key=lambda row: row[1])
        result = best[0]
        bounds = (min(v for v, _w, _o in values), max(v for v, _w, _o in values))
    elif rule == "lowest":
        result = min(v for v, _w, _o in values if v > 0) if usable else 0.0
    elif not usable:
        result = 0.0
    elif rule == "geometric":
        total = sum(w for _v, w in usable)
        result = math.exp(sum(w * math.log(v) for v, w in usable) / total)
        high = sum(v * w for v, w in usable) / total
        low = total / sum(w / v for v, w in usable)
        bounds = (low, high)
    elif rule == "hill":
        total = sum(w for _v, w in usable)
        voigt = sum(v * w for v, w in usable) / total
        reuss = total / sum(w / v for v, w in usable)
        result = 0.5 * (voigt + reuss)
        bounds = (reuss, voigt)
    else:                                       # mass, volume: arithmetic
        total = sum(w for _v, w in usable)
        result = sum(v * w for v, w in usable) / total
        # The spread across components is worth seeing even for a rule with no
        # formal bounds: a mean melting point hides a component that melts
        # eight hundred degrees earlier.
        bounds = (min(v for v, _w in usable), max(v for v, _w in usable))

    note = spec.note if spec else ""
    if tier == "mixed" and name in MIXING_HAS_MISSED:
        factor, on = MIXING_HAS_MISSED[name]
        note = (note + " " if note else "") + (
            f"Estimated by mixing its parts; for {name} such a rule has missed "
            f"by up to x{factor:g} on this app's own measured materials ({on}).")
    return Value(name, result, unit, tier, f"{rule} mixing of {len(parts)}",
                 note, bounds)


# How far a mixing rule has missed a measured value, worst case, over this
# app's own ready-made materials that hold measured properties - MEASURED,
# not a guess (stage 7b, M0 (e): C:/dev/stage7b_measurements/M0_EH.md). Only
# the properties it missed by several times are here: transport and strength
# depend on a microstructure no rule over the parts sees, and a composite's
# stiffness and expansion on how its parts are bound. Specific heat, melting
# point, emissivity and Poisson's ratio stayed within x1.72, and say nothing.
MIXING_HAS_MISSED = {
    "resistivity": (14, "Inconel 718"),
    "yield_strength": (7.9, "Aluminium 6061"),
    "conductivity": (7.5, "Inconel 718"),
    "youngs_modulus": (4.3, "borated polyethylene"),
    "expansion": (3.6, "ordinary concrete"),
}


def report(mixture, temperature=None):
    """Every property of a mixture, for a page that wants to show its working."""
    return [mixture_property(name, mixture, temperature) for name in PROPERTIES]


def unmeasured(mixture, temperature=None):
    """The properties that are a guess rather than a measurement, or no value
    at all (n/a: one to give, where a method needs it)."""
    return [v for v in report(mixture, temperature) if not v.trustworthy()]


def provenance(mixture, names=None, temperature=None):
    """
    Where the numbers for a mixture came from, for a page that shows its
    working. Restricted to the properties asked for, since listing all of them
    buries the two that mattered.
    """
    wanted = list(names or PROPERTIES)
    return [mixture_property(name, mixture, temperature) for name in wanted
            if name in PROPERTIES]


# -- neutron data -----------------------------------------------------------

def _isotopic(mixture):
    """{symbol: {A: fraction}} for the mixture, enrichment included."""
    try:
        enriched = mixture.enrichment()
    except Exception:
        enriched = {}
    out = {}
    for molecule, _x in mixture.components:
        for symbol in molecule.elements:
            if symbol in out:
                continue
            if symbol in enriched:
                out[symbol] = enriched[symbol]
            else:
                try:
                    import g4molecule
                    natural = g4molecule.natural_abundances(symbol)
                except Exception:
                    natural = {}
                out[symbol] = natural
    return out


def _microscopic(symbol, parts, which=0, temperature=None):
    """
    One element's cross section at its actual isotopic composition.

    Falls back to the element's natural value where no isotope is tabulated,
    which is right for everything except the handful where one isotope carries
    the whole effect - and those are exactly the ones listed.
    """
    unscaled = []

    def scaled(sigma, mass_number):
        """Temperature correction, applied per isotope because that is where
        the 1/v assumption is either true or false. Uranium is the case that
        forces it: U-238 is 1/v at thermal and U-235 is not, so an element-wide
        decision gets one of them wrong."""
        factor, why = thermal_scale(temperature, symbol, mass_number)
        if why:
            unscaled.append(f"{symbol}-{mass_number}" if mass_number
                            else symbol)
        return sigma * factor

    known = [(a, NEUTRON_ISOTOPE[(symbol, a)]) for a in parts
             if (symbol, a) in NEUTRON_ISOTOPE]
    if known and parts:
        total = sum(parts.values()) or 100.0
        covered = sum(parts[a] for a, _v in known)
        value = sum(parts[a] * scaled(pair[which], a)
                    for a, pair in known) / total
        if covered < total * 0.999:
            natural = NEUTRON_ELEMENT.get(symbol)
            if natural:
                value += ((total - covered) / total
                          * scaled(natural[which], None))
        return value, unscaled
    natural = NEUTRON_ELEMENT.get(symbol)
    if natural:
        return scaled(natural[which], None), unscaled
    return None, unscaled


def macroscopic(mixture, which="absorption", temperature=None):
    """
    The macroscopic cross section of a mixture, in 1/m.

    Genuinely derived rather than looked up: it is the sum of what is actually
    present, and everything needed - the composition, the density, the
    enrichment - is already known. Thermal (2200 m/s) only.
    """
    index = 0 if which == "absorption" else 1
    density = mixture.effective_density() * 1000.0        # kg/m3
    mean_molar = mixture.mean_molar_mass() * 1e-3          # kg/mol
    if mean_molar <= 0 or density <= 0:
        return Value(f"sigma_{which}", 0.0, "1/m", "class", "nothing there")

    isotopes = _isotopic(mixture)
    molecules_per_m3 = density / mean_molar * AVOGADRO
    atoms_per_molecule = {}
    for molecule, x in mixture.components:
        for symbol, count in molecule.elements.items():
            atoms_per_molecule[symbol] = \
                atoms_per_molecule.get(symbol, 0.0) + x * count

    total, missing, unscaled = 0.0, [], []
    for symbol, per_molecule in atoms_per_molecule.items():
        sigma, skipped = _microscopic(symbol, isotopes.get(symbol, {}), index,
                                      temperature)
        unscaled.extend(skipped)
        if sigma is None:
            missing.append(symbol)
            continue
        total += molecules_per_m3 * per_molecule * sigma * BARN_M2

    note = ("Thermal, 2200 m/s. Summed over what is actually present, "
            "enrichment included.")
    if temperature is not None:
        note += (f" Scaled as 1/sqrt(T) to {temperature:.0f} K from "
                 f"{NEUTRON_T0:.0f} K.")
    if unscaled:
        note += (f" {', '.join(sorted(set(unscaled)))} left unscaled - "
                 f"resonance absorbers are not 1/v, and this correction has "
                 f"the wrong sign for them.")
    if missing:
        note += f" No data for {', '.join(sorted(missing))}, left out."
    return Value(f"sigma_{which}", total, "1/m",
                 "derived" if not missing else "estimated",
                 "bundled neutron data", note)


def mean_free_path(mixture, which="absorption", temperature=None):
    sigma = macroscopic(mixture, which, temperature)
    if sigma.value <= 0:
        return Value(f"mfp_{which}", float("inf"), "m", sigma.tier,
                     sigma.source, "Nothing here absorbs thermal neutrons.")
    return Value(f"mfp_{which}", 1.0 / sigma.value, "m", sigma.tier,
                 sigma.source, sigma.note)


def fissile_fraction(mixture, temperature=None):
    """Macroscopic fission cross section, 1/m. Zero for anything not fissile."""
    density = mixture.effective_density() * 1000.0
    mean_molar = mixture.mean_molar_mass() * 1e-3
    if mean_molar <= 0:
        return Value("sigma_fission", 0.0, "1/m", "derived", "bundled")
    isotopes = _isotopic(mixture)
    molecules_per_m3 = density / mean_molar * AVOGADRO
    per_molecule = {}
    for molecule, x in mixture.components:
        for symbol, count in molecule.elements.items():
            per_molecule[symbol] = per_molecule.get(symbol, 0.0) + x * count
    total = 0.0
    for symbol, count in per_molecule.items():
        parts = isotopes.get(symbol, {})
        for a, percent in parts.items():
            sigma = NEUTRON_FISSION.get((symbol, a))
            if sigma:
                factor, _why = thermal_scale(temperature, symbol, a)
                total += (molecules_per_m3 * count * percent / 100.0
                          * sigma * factor * BARN_M2)
    return Value("sigma_fission", total, "1/m", "derived",
                 "bundled neutron data",
                 "Thermal fission only. Says nothing about a fast spectrum.")


# ---------------------------------------------------------------------------
# The curves that matter
#
# Only where the change is large enough to alter a conclusion. Conventional
# handbook and correlation values, provisional in the same way as the rest of
# the bundled data: check them before publishing a number that turns on one.
# ---------------------------------------------------------------------------

_curve("Water", "conductivity",
       [273, 300, 325, 350, 373],
       [0.561, 0.610, 0.645, 0.668, 0.679],
       "handbook values for saturated liquid water",
       "Liquid only. Above 373 K at one atmosphere this is steam and the "
       "number is wrong by two orders of magnitude.")
_curve("Water", "specific_heat",
       [273, 300, 325, 350, 373],
       [4217, 4180, 4182, 4195, 4217],
       "handbook values for saturated liquid water")

_curve("Uranium dioxide", "conductivity",
       [300, 500, 800, 1000, 1500, 2000, 2500, 3000],
       [7.6, 5.5, 4.0, 3.5, 2.6, 2.3, 2.4, 2.7],
       "Fink-type correlation for 95% of theoretical density",
       "Falls by two thirds to about 2000 K, then rises again as electronic "
       "conduction takes over. Porosity lowers it further.")
_curve("Uranium dioxide", "specific_heat",
       [300, 500, 1000, 1500, 2000, 3000],
       [235, 280, 310, 330, 350, 500],
       "Fink-type correlation")

_curve("Zirconium", "conductivity",
       [300, 500, 700, 900, 1100],
       [22.6, 21.6, 21.6, 22.9, 25.1],
       "handbook values for pure zirconium")

_curve("Graphite", "conductivity",
       [300, 500, 1000, 1500, 2000],
       [100.0, 80.0, 55.0, 45.0, 38.0],
       "typical nuclear-grade graphite, unirradiated",
       "Irradiation collapses this by a large factor early in life and it "
       "recovers with annealing; nothing here models that.")

_curve("Helium", "conductivity",
       [300, 500, 800, 1000],
       [0.152, 0.222, 0.304, 0.354],
       "handbook values at one atmosphere")

_curve("Iron", "conductivity",
       [300, 500, 800, 1000],
       [80.4, 61.3, 39.7, 32.0],
       "handbook values for pure iron")

_curve("Aluminium", "conductivity",
       [300, 500, 800, 900],
       [237.0, 236.0, 218.0, 210.0],
       "handbook values for pure aluminium")

_curve("Copper", "conductivity",
       [300, 500, 800, 1200],
       [401.0, 386.0, 366.0, 339.0],
       "handbook values for pure copper")


# Curves for the mixtures themselves, which beat anything mixed from parts for
# the same reason their room-temperature values do.
MEASURED_CURVES = {
    ("316 stainless steel", "conductivity"): (
        [300, 400, 600, 800, 1000], [16.2, 17.5, 20.0, 22.5, 25.0],
        "handbook values for 316 austenitic stainless"),
    ("316 stainless steel", "specific_heat"): (
        [300, 500, 800, 1000], [500, 530, 570, 600],
        "handbook values for 316 austenitic stainless"),
    ("304 stainless steel", "conductivity"): (
        [300, 400, 600, 800, 1000], [16.2, 17.5, 20.0, 22.5, 25.0],
        "handbook values for 304 austenitic stainless"),
    ("Zircaloy-4", "conductivity"): (
        [300, 500, 700, 900, 1100], [12.7, 14.5, 16.5, 19.0, 22.1],
        "MATPRO-type correlation for Zircaloy-4"),
    ("Zircaloy-4", "specific_heat"): (
        [300, 500, 800, 1100], [285, 315, 350, 380],
        "MATPRO-type correlation for Zircaloy-4"),
    ("Light water", "conductivity"): (
        [273, 300, 325, 350, 373], [0.561, 0.610, 0.645, 0.668, 0.679],
        "handbook values for saturated liquid water"),
    ("Light water", "specific_heat"): (
        [273, 300, 325, 350, 373], [4217, 4180, 4182, 4195, 4217],
        "handbook values for saturated liquid water"),
    ("UO2, natural", "conductivity"): (
        [300, 500, 800, 1000, 1500, 2000, 2500, 3000],
        [7.6, 5.5, 4.0, 3.5, 2.6, 2.3, 2.4, 2.7],
        "Fink-type correlation for 95% of theoretical density"),
    ("Graphite", "conductivity"): (
        [300, 500, 1000, 1500, 2000], [100.0, 80.0, 55.0, 45.0, 38.0],
        "typical nuclear-grade graphite, unirradiated"),
    ("Helium", "conductivity"): (
        [300, 500, 800, 1000], [0.152, 0.222, 0.304, 0.354],
        "handbook values at one atmosphere"),
}

for (_name, _prop), (_t, _v, _src) in MEASURED_CURVES.items():
    _curve(_name, _prop, _t, _v, _src)

# The enrichments behave like the parent thermally.
for _child in ("UO2, 3.2% enriched", "UO2, 4.95% enriched", "UO2, depleted",
               "Uranium dioxide (3.2% enriched)",
               "Uranium dioxide (4.95% enriched)",
               "Uranium dioxide (depleted)"):
    for _prop in ("conductivity", "specific_heat"):
        _parent = TEMPERATURE.get(("Uranium dioxide", _prop))
        if _parent:
            TEMPERATURE[(_child, _prop)] = dict(_parent)


# Anything a user drops in beside the app wins over all of it.
load_directory(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "properties"))
