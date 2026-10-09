"""
g4molecule.py - molecules and mixtures, the material layer of a system model.

Geant4 thinks in elements: a material is so much carbon and so much hydrogen,
and whether those atoms are arranged as polyethylene or as loose gas makes no
difference to a photon crossing them. For transport that is exactly right. For
everything after transport it is useless - a bond cannot break if the model does
not know a bond exists, and a reaction cannot run if there are no molecules to
react.

So a region's contents are described here as molecules at known amounts, and that
one description is used twice:

    mixture -> elements and weight fractions  ->  a G4Material for transport
    mixture -> moles of each species          ->  the initial state for chemistry

Both come from the same numbers, so the geometry Geant4 sees and the system the
chemistry evolves cannot drift apart.

    water = MOLECULES["H2O"]
    mix = Mixture([(water, 1.0)], density=1.0)
    mix.material_config("Water")     # -> a custom_materials entry for g4gen
    mix.initial_moles(volume_litres=0.5)

No GUI dependencies, no third-party packages, nothing written on import.
"""

import builtins
import re

MODULE_VERSION = 4

AVOGADRO = 6.02214076e23


# ---------------------------------------------------------------------------
# Elements
#
# Symbol -> (Z, standard atomic weight in g/mol). Conventional abridged values;
# where IUPAC gives an interval the conventional value is used, and for elements
# with no stable isotope the mass number of the most stable one is given in
# brackets by convention - here just the number, since a molar mass is needed
# whether or not the element is stable.
# ---------------------------------------------------------------------------

ELEMENTS = {
    "H": (1, 1.008), "He": (2, 4.0026), "Li": (3, 6.94), "Be": (4, 9.0122),
    "B": (5, 10.81), "C": (6, 12.011), "N": (7, 14.007), "O": (8, 15.999),
    "F": (9, 18.998), "Ne": (10, 20.180), "Na": (11, 22.990), "Mg": (12, 24.305),
    "Al": (13, 26.982), "Si": (14, 28.085), "P": (15, 30.974), "S": (16, 32.06),
    "Cl": (17, 35.45), "Ar": (18, 39.95), "K": (19, 39.098), "Ca": (20, 40.078),
    "Sc": (21, 44.956), "Ti": (22, 47.867), "V": (23, 50.942), "Cr": (24, 51.996),
    "Mn": (25, 54.938), "Fe": (26, 55.845), "Co": (27, 58.933), "Ni": (28, 58.693),
    "Cu": (29, 63.546), "Zn": (30, 65.38), "Ga": (31, 69.723), "Ge": (32, 72.630),
    "As": (33, 74.922), "Se": (34, 78.971), "Br": (35, 79.904), "Kr": (36, 83.798),
    "Rb": (37, 85.468), "Sr": (38, 87.62), "Y": (39, 88.906), "Zr": (40, 91.224),
    "Nb": (41, 92.906), "Mo": (42, 95.95), "Tc": (43, 98.0), "Ru": (44, 101.07),
    "Rh": (45, 102.91), "Pd": (46, 106.42), "Ag": (47, 107.87), "Cd": (48, 112.41),
    "In": (49, 114.82), "Sn": (50, 118.71), "Sb": (51, 121.76), "Te": (52, 127.60),
    "I": (53, 126.90), "Xe": (54, 131.29), "Cs": (55, 132.91), "Ba": (56, 137.33),
    "La": (57, 138.91), "Ce": (58, 140.12), "Pr": (59, 140.91), "Nd": (60, 144.24),
    "Pm": (61, 145.0), "Sm": (62, 150.36), "Eu": (63, 151.96), "Gd": (64, 157.25),
    "Tb": (65, 158.93), "Dy": (66, 162.50), "Ho": (67, 164.93), "Er": (68, 167.26),
    "Tm": (69, 168.93), "Yb": (70, 173.05), "Lu": (71, 174.97), "Hf": (72, 178.49),
    "Ta": (73, 180.95), "W": (74, 183.84), "Re": (75, 186.21), "Os": (76, 190.23),
    "Ir": (77, 192.22), "Pt": (78, 195.08), "Au": (79, 196.97), "Hg": (80, 200.59),
    "Tl": (81, 204.38), "Pb": (82, 207.2), "Bi": (83, 208.98), "Po": (84, 209.0),
    "At": (85, 210.0), "Rn": (86, 222.0), "Fr": (87, 223.0), "Ra": (88, 226.0),
    "Ac": (89, 227.0), "Th": (90, 232.04), "Pa": (91, 231.04), "U": (92, 238.03),
    "Np": (93, 237.0), "Pu": (94, 244.0), "Am": (95, 243.0), "Cm": (96, 247.0),
    "Bk": (97, 247.0), "Cf": (98, 251.0), "Es": (99, 252.0), "Fm": (100, 257.0),
}


# ---------------------------------------------------------------------------
# Isotopes
#
# Geant4 builds elements from the NIST natural composition unless told
# otherwise, which is right until the moment it is not: enriched uranium,
# B-10 boron carbide, heavy water, Li-7 salt, depleted tails. Those are not
# details - they are usually the whole point of the model, and a natural
# composition where an enriched one belongs is wrong by a factor, not a
# percent.
#
# So a molecule may carry an enrichment, and everything downstream follows from
# it: the molar mass, the elemental breakdown, and the G4Element the generator
# writes out of explicit G4Isotopes rather than a NIST lookup.
#
# symbol -> [(A, atomic mass in g/mol, natural abundance in %)]
#
# Only the elements anyone actually enriches or depletes are listed. Anything
# absent falls back to the natural composition, which is what Geant4 would have
# used anyway. These are conventional values and are provisional in the same
# way as the rest of the bundled nuclear data: check them against a current
# evaluation before publishing a number that turns on them.
# ---------------------------------------------------------------------------

ISOTOPES = {
    "H":  [(1, 1.007825, 99.9885), (2, 2.014102, 0.0115), (3, 3.016049, 0.0)],
    "He": [(3, 3.016029, 0.000134), (4, 4.002603, 99.999866)],
    "Li": [(6, 6.015123, 7.59), (7, 7.016003, 92.41)],
    "B":  [(10, 10.012937, 19.9), (11, 11.009305, 80.1)],
    "C":  [(12, 12.000000, 98.93), (13, 13.003355, 1.07)],
    "N":  [(14, 14.003074, 99.636), (15, 15.000109, 0.364)],
    "O":  [(16, 15.994915, 99.757), (17, 16.999132, 0.038),
           (18, 17.999160, 0.205)],
    "Cl": [(35, 34.968853, 75.76), (37, 36.965903, 24.24)],
    "Ar": [(36, 35.967545, 0.3336), (38, 37.962732, 0.0629),
           (40, 39.962383, 99.6035)],
    "Fe": [(54, 53.939609, 5.845), (56, 55.934936, 91.754),
           (57, 56.935393, 2.119), (58, 57.933274, 0.282)],
    "Ni": [(58, 57.935343, 68.077), (60, 59.930786, 26.223),
           (61, 60.931056, 1.1399), (62, 61.928345, 3.6346),
           (64, 63.927967, 0.9255)],
    "Zr": [(90, 89.904698, 51.45), (91, 90.905640, 11.22),
           (92, 91.905035, 17.15), (94, 93.906311, 17.38),
           (96, 95.908271, 2.80)],
    "Mo": [(92, 91.906808, 14.53), (94, 93.905085, 9.15),
           (95, 94.905839, 15.84), (96, 95.904676, 16.67),
           (97, 96.906018, 9.60), (98, 97.905405, 24.39),
           (100, 99.907472, 9.82)],
    "Cd": [(106, 105.906460, 1.25), (108, 107.904183, 0.89),
           (110, 109.903007, 12.49), (111, 110.904183, 12.80),
           (112, 111.902763, 24.13), (113, 112.904408, 12.22),
           (114, 113.903365, 28.73), (116, 115.904763, 7.49)],
    "Gd": [(152, 151.919799, 0.20), (154, 153.920873, 2.18),
           (155, 154.922630, 14.80), (156, 155.922131, 20.47),
           (157, 156.923968, 15.65), (158, 157.924112, 24.84),
           (160, 159.927062, 21.86)],
    "W":  [(180, 179.946704, 0.12), (182, 181.948204, 26.50),
           (183, 182.950223, 14.31), (184, 183.950931, 30.64),
           (186, 185.954364, 28.43)],
    "Pb": [(204, 203.973044, 1.4), (206, 205.974465, 24.1),
           (207, 206.975897, 22.1), (208, 207.976652, 52.4)],
    "Th": [(232, 232.038055, 100.0)],
    "U":  [(233, 233.039635, 0.0), (234, 234.040952, 0.0054),
           (235, 235.043930, 0.7204), (236, 236.045568, 0.0),
           (238, 238.050788, 99.2742)],
    "Pu": [(238, 238.049560, 0.0), (239, 239.052163, 0.0),
           (240, 240.053814, 0.0), (241, 241.056852, 0.0),
           (242, 242.058743, 0.0)],
    "Am": [(241, 241.056829, 0.0)],
}


def isotopes_of(symbol):
    """Every isotope this module knows for an element, or an empty list."""
    return list(ISOTOPES.get(symbol, []))


def isotope_mass(symbol, mass_number):
    for a, mass, _abundance in ISOTOPES.get(symbol, []):
        if a == mass_number:
            return mass
    return float(mass_number)      # a fallback that is at least the right size


def natural_abundances(symbol):
    """The natural composition, as {A: percent}. Empty if not tabulated."""
    return {a: pct for a, _mass, pct in ISOTOPES.get(symbol, []) if pct > 0}


def normalise_enrichment(enrichment):
    """
    Clean up an enrichment as typed, and work out what the user left implicit.

    Somebody entering "U-235 = 4.95" means the balance is U-238, and refusing
    to accept that until they have typed the complement is friction with no
    purpose. So a composition that falls short of 100% has the remainder given
    to the most abundant isotope they did not mention - which is U-238 for
    uranium, B-11 for boron, Li-7 for lithium. Over 100% is renormalised down,
    since there is no way to guess which entry was meant to be smaller.
    """
    out = {}
    for symbol, parts in (enrichment or {}).items():
        clean = {int(a): float(p) for a, p in parts.items() if float(p) > 0}
        total = sum(clean.values())
        if not clean or total <= 0:
            continue
        if total < 99.999:
            natural = natural_abundances(symbol)
            rest = [a for a in sorted(natural, key=lambda a: -natural[a])
                    if a not in clean]
            if rest:
                clean[rest[0]] = 100.0 - total
                total = 100.0
        out[symbol] = {a: p * 100.0 / total for a, p in sorted(clean.items())}
    return out


_ISO_LINE = re.compile(r"^\s*([A-Z][a-z]?)\s*[-\s]\s*(\d+)\s*[=:]\s*"
                       r"([0-9.eE+-]+)\s*%?\s*$")


def parse_enrichment(text):
    """
    Read 'U-235 = 4.95' lines into {symbol: {A: percent}}.

    Deliberately forgiving about the separator, and deliberately not fussy
    about the total: what is left out becomes the balance, which is handled by
    normalise_enrichment rather than demanded of the user.
    """
    out = {}
    for number, line in enumerate((text or "").splitlines(), start=1):
        if not line.strip() or line.strip().startswith("#"):
            continue
        match = _ISO_LINE.match(line)
        if not match:
            raise FormulaError(
                f"line {number}: expected something like 'U-235 = 4.95', "
                f"got {line.strip()!r}")
        symbol = match.group(1)
        mass_number = int(match.group(2))
        percent = float(match.group(3))
        if symbol not in ELEMENTS:
            raise FormulaError(f"line {number}: {symbol!r} is not an element")
        if percent < 0:
            raise FormulaError(f"line {number}: a percentage cannot be negative")
        out.setdefault(symbol, {})[mass_number] = percent
    return out


def enrichment_to_text(enrichment):
    """The inverse, for putting an existing enrichment back into a field."""
    lines = []
    for symbol, parts in sorted((enrichment or {}).items()):
        for mass_number, percent in sorted(parts.items()):
            lines.append(f"{symbol}-{mass_number} = {percent:g}")
    return "\n".join(lines)


def _round_sig(value, digits=6):
    """
    Round to significant figures rather than decimal places.

    Decimal places quietly destroy a low density: a gas at 1e-4 g/cm3 is fine,
    but rounding to six places turns anything thinner than that into zero, and
    a material with zero density is rejected rather than merely wrong.
    """
    if value == 0 or value != value:
        return 0.0
    import math
    exponent = math.floor(math.log10(abs(value)))
    return round(value, -(exponent - digits + 1))


def _percent(value):
    """A percentage that keeps its meaning near 100: 99.995 is not 100."""
    if 99.9 <= value < 100.0:
        return f"{value:.4f}".rstrip("0").rstrip(".")
    return f"{value:.4g}"


def enriched_weight(symbol, parts):
    """The atomic weight of an element at a stated isotopic composition."""
    total = sum(parts.values())
    if total <= 0:
        return ELEMENTS[symbol][1]
    return sum(isotope_mass(symbol, a) * p for a, p in parts.items()) / total


class FormulaError(ValueError):
    """A chemical formula that could not be read."""


_NUMBER = r"\d+(?:\.\d+)?"
_TOKEN = re.compile(rf"([A-Z][a-z]?)({_NUMBER})?|(\()|(\)({_NUMBER})?)")
# The marks that join an adduct: "*", the middle dot, and the dots that look
# like it (bullet, bullet operator, dot operator).
HYDRATE_MARKS = ("*", "·", "•", "∙", "⋅")
_WATERS_AT_THE_END = re.compile(rf"\.({_NUMBER})?(H2O|D2O)$")


def parse_formula(formula):
    """
    Turn a chemical formula into {element symbol: atom count}.

    Handles nesting and hydrate notation:

        H2O            -> {H: 2, O: 1}
        Ca(OH)2        -> {Ca: 1, O: 2, H: 2}
        CuSO4*5H2O     -> {Cu: 1, S: 1, O: 9, H: 10}
        CuSO4.5H2O     -> the same: ".nH2O" ending a formula is n waters

    Counts are floats, because a mixed oxide or a doped lattice is legitimately
    written with fractional stoichiometry: La1.85Sr0.15CuO4, UO2.05.

    A full stop is a decimal point, with digits on both sides of it, except
    ".nH2O" ending the formula (n absent, whole or fractional). A full stop
    before any adduct other than water is a decimal point too, so
    "C4H10N2.2HCl" reads N 2.2 - write "C4H10N2*2HCl" for the salt; no
    grammar can tell those two apart, so the window shows what was read.
    A full stop that touches a symbol or a bracket ("NaCl.2HCl", "H2.O",
    "Sr.5") is refused, naming the spellings. So is a space before a number,
    and ".nD2O": this app's heavy water is H2O with its hydrogen enriched.
    """
    text = (formula or "").strip()
    if not text:
        raise FormulaError("the formula is empty")
    if re.search(r"\s\d", text):
        # every kind of space is taken out of both spellings offered - a tab
        # or a no-break space as well (stage 7b's review 1, B2)
        hydrate = re.sub(r"\s+", "", re.sub(r"\s+(?=\d)", "*", text))
        joined = re.sub(r"\s+", "", text)
        found = re.search(r"\s(?=\d)", text).group(0)
        what = {"\t": "a tab", " ": "a no-break space", " ": "a space"}.get(
            found, f"a blank (U+{ord(found):04X})")
        raise FormulaError(
            f"{formula!r} has {what} before a number, which could count what "
            f"comes before it or start a hydrate. Write {hydrate!r} for a "
            f"hydrate, or {joined!r} if the number counts what comes before it.")
    text = re.sub(r"\s+", "", text)

    # Waters written with a full stop at the end are their own adduct, so they
    # are taken off before a hydrate mark multiplies what follows it:
    # "CuSO4*5H2O.2H2O" is seven waters (stage 7b's review 1, B1).
    waters = _WATERS_AT_THE_END.search(text)
    if waters:
        head = text[:waters.start()]
        if any(dot in head for dot in HYDRATE_MARKS):
            n = float(waters.group(1)) if waters.group(1) else 1.0
            if waters.group(2) == "D2O":
                raise FormulaError(
                    f"{formula!r}: 'D' is not an element symbol here. Heavy water is "
                    "H2O with its hydrogen enriched in H-2 - write the waters as H2O "
                    "and set the enrichment on the molecule.")
            if n <= 0:
                raise FormulaError(f"{formula!r} has a hydrate count of {n:g}")
            counts = parse_formula(head)
            counts["H"] = counts.get("H", 0.0) + 2 * n
            counts["O"] = counts.get("O", 0.0) + n
            return counts

    # A hydrate dot multiplies everything after it, so split there first and
    # recurse - much simpler than threading a multiplier through the parser.
    for dot in HYDRATE_MARKS:
        if dot in text:
            head, _, tail = text.partition(dot)
            counts = parse_formula(head) if head else {}
            m = re.match(rf"^({_NUMBER})(.*)$", tail)
            multiplier, rest = (float(m.group(1)), m.group(2)) if m else (1.0, tail)
            if multiplier <= 0:
                raise FormulaError(f"{formula!r} has an adduct count of {multiplier:g}")
            for symbol, n in parse_formula(rest).items():
                counts[symbol] = counts.get(symbol, 0.0) + n * multiplier
            return counts

    waters = _WATERS_AT_THE_END.search(text)
    if waters:
        n = float(waters.group(1)) if waters.group(1) else 1.0
        if waters.group(2) == "D2O":
            raise FormulaError(
                f"{formula!r}: 'D' is not an element symbol here. Heavy water is "
                "H2O with its hydrogen enriched in H-2 - write the waters as H2O "
                "and set the enrichment on the molecule.")
        if n <= 0:
            raise FormulaError(f"{formula!r} has a hydrate count of {n:g}")
        head = text[:waters.start()]
        try:
            counts = parse_formula(head)
        except FormulaError as error:
            fraction = head + "." + (waters.group(1) or "") + "(H2O)"
            raise FormulaError(
                f"{formula!r}: '.{waters.group(1) or ''}H2O' at the end is read "
                f"as {n:g} water(s), and what is left, {head!r}, does not read "
                f"({error}). For a fractional count write {fraction!r}.") from None
        counts["H"] = counts.get("H", 0.0) + 2 * n
        counts["O"] = counts.get("O", 0.0) + n
        return counts

    stack = [{}]
    position = 0
    while position < len(text):
        m = _TOKEN.match(text, position)
        if not m or m.end() == position:
            if text[position] == ".":
                raise FormulaError(_stray_full_stop(formula, text, position))
            raise FormulaError(
                f"{formula!r} does not read as a formula at {text[position:][:8]!r}. "
                "Element symbols are capitalised: 'CO' is carbon monoxide, 'Co' "
                "is cobalt.")
        position = m.end()

        if m.group(3):                       # (
            stack.append({})
            continue
        if m.group(4):                       # ) with an optional count
            if len(stack) == 1:
                raise FormulaError(f"{formula!r} has a ')' with no '('")
            group = stack.pop()
            count = float(m.group(5)) if m.group(5) else 1.0
            if count <= 0:
                raise FormulaError(f"a group has a count of {count:g} in {formula!r}")
            for symbol, n in group.items():
                stack[-1][symbol] = stack[-1].get(symbol, 0.0) + n * count
            continue

        symbol = m.group(1)
        if symbol not in ELEMENTS:
            raise FormulaError(f"{symbol!r} is not an element symbol")
        count = float(m.group(2)) if m.group(2) else 1.0
        if count <= 0:
            raise FormulaError(f"{symbol} has a count of {count:g} in {formula!r}")
        stack[-1][symbol] = stack[-1].get(symbol, 0.0) + count

    if len(stack) != 1:
        raise FormulaError(f"{formula!r} has an unclosed '('")
    if not stack[0]:
        raise FormulaError(f"{formula!r} contains no elements")
    return stack[0]


def _stray_full_stop(formula, text, position):
    """The words for a full stop that is not inside a number: the spellings
    it could have meant, each written out from the formula itself."""
    before, after = text[:position], text[position + 1:]
    if not after:
        return f"{formula!r} ends in a full stop; remove it."
    ways = []
    if after[0].isdigit() and before and not before[-1].isdigit():
        ways.append(f"{before + '0.' + after!r} for a fractional count")
    if after[0].isdigit() or after[0].isupper() or after[0] == "(":
        ways.append(f"{before + '*' + after!r} for an adduct")
    return (f"{formula!r} has a full stop at {text[position:][:8]!r} that is not "
            "inside a number (a fraction has digits on both sides of its "
            "point). Write " + (" or ".join(ways) or
                                "the count with digits on both sides of the point")
            + ".")


_TOKEN_BEFORE_7B = re.compile(r"([A-Z][a-z]?)(\d*\.?\d*)|(\()|(\)(\d*\.?\d*))|([*.·])")


def _parse_formula_before_7b(formula):
    """
    THE READER AS IT WAS before stage 7b (6 October 2026): the grammar of the
    initial commit, 28049d6, unchanged to 9b6cf20. Kept only to COMPARE - a
    stored formula read differently now is said at load (`read_stored`) -
    and never to compute. Its own test pins it to what it read.
    """
    text = (formula or "").strip().replace(" ", "")
    if not text:
        raise FormulaError("the formula is empty")
    for dot in ("*", "·"):
        if dot in text:
            head, _, tail = text.partition(dot)
            counts = _parse_formula_before_7b(head) if head else {}
            m = re.match(r"^(\d+\.?\d*)(.*)$", tail)
            multiplier, rest = (float(m.group(1)), m.group(2)) if m else (1.0, tail)
            for symbol, n in _parse_formula_before_7b(rest).items():
                counts[symbol] = counts.get(symbol, 0.0) + n * multiplier
            return counts
    stack = [{}]
    position = 0
    while position < len(text):
        m = _TOKEN_BEFORE_7B.match(text, position)
        if not m or m.end() == position:
            raise FormulaError(f"{formula!r} does not read as a formula")
        position = m.end()
        if m.group(3):
            stack.append({})
            continue
        if m.group(4):
            if len(stack) == 1:
                raise FormulaError(f"{formula!r} has a ')' with no '('")
            group = stack.pop()
            count = float(m.group(5)) if m.group(5) else 1.0
            for symbol, n in group.items():
                stack[-1][symbol] = stack[-1].get(symbol, 0.0) + n * count
            continue
        if m.group(6):
            continue
        symbol = m.group(1)
        if symbol not in ELEMENTS:
            raise FormulaError(f"{symbol!r} is not an element symbol")
        count = float(m.group(2)) if m.group(2) else 1.0
        if count <= 0:
            raise FormulaError(f"{symbol} has a count of {count} in {formula!r}")
        stack[-1][symbol] = stack[-1].get(symbol, 0.0) + count
    if len(stack) != 1:
        raise FormulaError(f"{formula!r} has an unclosed '('")
    if not stack[0]:
        raise FormulaError(f"{formula!r} contains no elements")
    return stack[0]


def _written_out(counts):
    """A formula spelled from counts, symbol by symbol: the spelling that means
    exactly these counts under either reader."""
    return "".join(symbol + ("" if n == 1 else f"{n:g}") for symbol, n in counts.items())


def read_stored(formula, name=None):
    """
    THE ONE READER for a formula a file stored - a model's molecules, and a
    mixture's component named by a bare formula (`lookup`). Returns
    (counts, note): the note is None, or the words for a formula this reader
    reads differently from the one before stage 7b - the substance, the
    formula, both readings, that its mass and every number made from it move,
    and the spelling to write for each reading. It is said at every load while
    the spelling is in the file; nothing rewrites a person's formula. A stored
    formula this reader refuses is refused by name, never read the old way.
    """
    who = f"{name!r}, stored as {formula!r}" if name and name != formula else f"{formula!r}"
    try:
        before = _parse_formula_before_7b(formula)
    except (FormulaError, ValueError):
        before = None
    try:
        counts = parse_formula(formula)
    except FormulaError as error:
        earlier = (f" Before 6 October 2026 it was read as {_written_out(before)}; "
                   f"write {_written_out(before)!r} for that reading." if before else "")
        raise FormulaError(f"The molecule {who} no longer reads: {error}{earlier}") from None
    if before is None or before == counts:
        return counts, None
    tail = _WATERS_AT_THE_END.search((formula or "").replace(" ", ""))
    now = (formula[:tail.start()] + "*" + (tail.group(1) or "") + "H2O"
           if tail else _written_out(counts))
    return counts, (
        f"The molecule {who}, was read before 6 October 2026 as "
        f"{_written_out(before)} and is read now as {_written_out(counts)}: its "
        f"mass and every number made from it move. Write {now!r} to keep this "
        f"reading, or {_written_out(before)!r} for the earlier one.")


def _counts_against_formula(name, formula, counts):
    """The words for a molecule whose file stored its counts, where its formula
    reads otherwise now or no longer reads - or None where they agree."""
    who = f"{name!r}, stored as {formula!r}" if name and name != formula else f"{formula!r}"
    try:
        now = parse_formula(formula)
    except FormulaError as error:
        return (f"The molecule {who}, uses the counts its file stored, "
                f"{_written_out(counts)}: its formula no longer reads ({error}).")
    if now == counts:
        return None
    return (f"The molecule {who}, uses the stored counts its file holds, "
            f"{_written_out(counts)}; its formula reads now as {_written_out(now)}. "
            f"Write {_written_out(counts)!r} to say the stored counts, or change them "
            "if the formula is what was meant.")


def molar_mass(formula):
    """Molar mass in g/mol from a formula."""
    return sum(ELEMENTS[s][1] * n for s, n in parse_formula(formula).items())


# ---------------------------------------------------------------------------
# Molecules
# ---------------------------------------------------------------------------

class Molecule:
    """
    One chemical species: what it is made of, and the handful of properties the
    rest of the model asks for.

    `density` is the density of the pure substance, used when a mixture is
    specified by volume fraction and as a sensible default for a single-species
    region. `bond_energy` is a representative bond dissociation energy, only
    used by the bond-damage model and only as an order of magnitude.
    """

    __slots__ = ("name", "formula", "density", "phase", "bond_energy",
                 "g_value", "description", "enrichment", "_counts", "_mass",
                 "read_note", "_counts_written")

    def __init__(self, name, formula, density=1.0, phase="solid",
                 bond_energy=0.0, g_value=0.0, description="", enrichment=None,
                 stored=False, counts=None):
        self.name = name
        self.formula = formula
        # Counts are written for a molecule made here, or read with them; one
        # its file wrote without counts is saved as it was read, so a save
        # with nothing touched does not rewrite the file (M0a's hard line).
        self._counts_written = bool(counts) or not stored
        # A formula a file stored goes through the one reader for stored
        # formulas, which says when it now reads differently (stage 7b).
        # Counts the file stored win: the file does not depend on the reader's
        # grammar, and a formula that reads otherwise now is said (M0a, (g)).
        if counts:
            self._counts = {str(s): float(n) for s, n in counts.items()}
            self.read_note = _counts_against_formula(name, formula, self._counts)
        elif stored:
            self._counts, self.read_note = read_stored(formula, name)
        else:
            self._counts, self.read_note = parse_formula(formula), None
        # An enriched element weighs something different, and every mass in the
        # model is derived from this one number, so it has to be applied here
        # rather than corrected downstream.
        self.enrichment = normalise_enrichment(enrichment)
        self._mass = sum(self.atomic_weight(s) * n
                         for s, n in self._counts.items())
        self.density = float(density)          # g/cm3
        self.phase = phase                     # solid | liquid | gas
        self.bond_energy = float(bond_energy)  # eV, representative
        self.g_value = float(g_value)          # molecules destroyed per 100 eV
        self.description = description

    def atomic_weight(self, symbol):
        """This molecule's weight for an element - enriched, or natural."""
        parts = self.enrichment.get(symbol)
        if parts:
            return enriched_weight(symbol, parts)
        return ELEMENTS[symbol][1]

    def is_enriched(self):
        return bool(self.enrichment)

    def enrichment_text(self):
        """
        How the enrichment reads to a person: '4.95% U-235, 95.05% U-238'.

        Listed by mass number and in full for the usual two- or three-isotope
        case, rather than picking out whichever looks most enriched: for
        depleted uranium the number anyone cares about is the 0.25% U-235, and
        a rule that leads with whatever grew relative to natural would put the
        U-238 first and bury it.
        """
        bits = []
        for symbol, parts in sorted(self.enrichment.items()):
            shown = sorted(parts.items())
            if len(shown) > 3:
                natural = natural_abundances(symbol)
                shown = sorted(sorted(
                    parts.items(),
                    key=lambda kv: -abs(kv[1] - natural.get(kv[0], 0.0)))[:3])
            bits.append(", ".join(f"{_percent(p)}% {symbol}-{a}"
                                  for a, p in shown))
        return "; ".join(bits)

    @property
    def molar_mass(self):
        return self._mass

    @property
    def elements(self):
        return dict(self._counts)

    def atoms_per_molecule(self):
        return sum(self._counts.values())

    def to_dict(self, counts=False):
        """What a file holds of this molecule. With `counts` - a custom
        molecule saved by the app - the counts it was read as go with its
        formula, so the file stops depending on the reader's grammar (stage 7b,
        M0a, (g))."""
        out = {"name": self.name, "formula": self.formula,
               "density": self.density, "phase": self.phase,
               "bond_energy": self.bond_energy, "g_value": self.g_value,
               "description": self.description}
        if counts and self._counts_written:
            out["counts"] = dict(self._counts)
        if self.enrichment:
            # JSON keys are strings; the mass numbers come back as ints below.
            out["enrichment"] = {s: {str(a): p for a, p in parts.items()}
                                 for s, parts in self.enrichment.items()}
        return out

    @classmethod
    def from_dict(cls, data):
        enrichment = {s: {int(a): float(p) for a, p in parts.items()}
                      for s, parts in (data.get("enrichment") or {}).items()}
        return cls(data["name"], data["formula"], data.get("density", 1.0),
                   data.get("phase", "solid"), data.get("bond_energy", 0.0),
                   data.get("g_value", 0.0), data.get("description", ""),
                   enrichment, stored=True, counts=data.get("counts"))

    def __repr__(self):
        tag = f" [{self.enrichment_text()}]" if self.enrichment else ""
        return f"<Molecule {self.name} {self.formula} {self._mass:.3f} g/mol{tag}>"


def _m(name, formula, density, phase, bond_energy=0.0, g_value=0.0, note="",
       enrichment=None):
    return Molecule(name, formula, density, phase, bond_energy, g_value, note,
                    enrichment)


# A working library, not an exhaustive one. Densities are room-temperature
# values for the pure substance; bond energies are representative single-bond
# dissociation energies and are there to give the damage model a scale, not to
# be quoted. Add your own on the Molecules page.
BUILTIN_MOLECULES = [
    # -- liquids and solvents --
    _m("Water", "H2O", 1.000, "liquid", 4.8, 0.0, "The default medium."),
    _m("Ethanol", "C2H6O", 0.789, "liquid", 3.6),
    _m("Nitric acid", "HNO3", 1.51, "liquid", 2.1),
    _m("Sulfuric acid", "H2SO4", 1.83, "liquid", 2.7),
    # -- dissolved species and radiolysis products --
    _m("Hydrogen peroxide", "H2O2", 1.45, "liquid", 2.2,
       note="A radiolysis product and an oxidant in its own right."),
    _m("Dissolved oxygen", "O2", 0.0014, "gas", 5.2,
       note="Changes radiation chemistry completely when present."),
    _m("Hydrogen", "H2", 0.00009, "gas", 4.5),
    _m("Carbon dioxide", "CO2", 0.0018, "gas", 5.5),
    _m("Nitrogen", "N2", 0.0013, "gas", 9.8),
    _m("Chloride", "Cl2", 0.0032, "gas", 2.5),
    # -- solids: structural and functional --
    _m("Iron", "Fe", 7.874, "solid", 4.3, note="Stands in for carbon steel."),
    _m("Chromium", "Cr", 7.19, "solid", 4.0),
    _m("Nickel", "Ni", 8.908, "solid", 4.4),
    _m("Aluminium", "Al", 2.699, "solid", 3.4),
    _m("Copper", "Cu", 8.96, "solid", 3.5),
    _m("Tungsten", "W", 19.30, "solid", 8.8),
    _m("Silicon", "Si", 2.329, "solid", 3.2, note="Detector and electronics."),
    _m("Lead", "Pb", 11.35, "solid", 2.0),
    _m("Zirconium", "Zr", 6.52, "solid", 6.3, note="Cladding."),
    # -- more elements, mostly so the alloy presets below have parts --
    _m("Molybdenum", "Mo", 10.28, "solid", 6.8),
    _m("Manganese", "Mn", 7.21, "solid", 5.0),
    _m("Titanium", "Ti", 4.51, "solid", 6.3),
    _m("Niobium", "Nb", 8.57, "solid", 7.6),
    _m("Tin", "Sn", 7.31, "solid", 3.2),
    _m("Magnesium", "Mg", 1.738, "solid", 2.6),
    _m("Calcium", "Ca", 1.55, "solid", 2.5),
    _m("Sodium", "Na", 0.968, "solid", 0.8, note="Liquid above 371 K."),
    _m("Beryllium", "Be", 1.85, "solid", 3.4, note="Reflector, moderator."),
    _m("Graphite", "C", 2.26, "solid", 7.4, note="Moderator."),
    _m("Boron", "B", 2.34, "solid", 6.0, note="Neutron absorber."),
    _m("Lithium", "Li", 0.534, "solid", 1.1),
    _m("Cadmium", "Cd", 8.65, "solid", 1.1, note="Neutron absorber."),
    _m("Gadolinium", "Gd", 7.90, "solid", 2.1, note="Burnable poison."),
    _m("Hafnium", "Hf", 13.31, "solid", 6.4, note="Control rods."),
    _m("Germanium", "Ge", 5.323, "solid", 3.8, note="HPGe detectors."),
    _m("Silver", "Ag", 10.49, "solid", 2.9),
    _m("Indium", "In", 7.31, "solid", 2.0),
    _m("Uranium", "U", 19.1, "solid", 5.4),
    # -- ceramics and oxides --
    _m("Silica", "SiO2", 2.65, "solid", 8.3),
    _m("Alumina", "Al2O3", 3.95, "solid", 5.3),
    _m("Uranium dioxide", "UO2", 10.97, "solid", 7.8, note="Fuel."),
    _m("Iron oxide", "Fe2O3", 5.24, "solid", 4.1, note="Corrosion product."),
    _m("Zirconia", "ZrO2", 5.68, "solid", 7.8),
    _m("Calcium carbonate", "CaCO3", 2.71, "solid", 4.3),
    # -- compounds an enriched or absorbing material is built from --
    _m("Boron carbide", "B4C", 2.52, "solid", 4.5,
       note="Control rod and shielding absorber."),
    _m("Boric acid", "H3BO3", 1.44, "solid", 4.0,
       note="Dissolved in PWR coolant for reactivity control."),
    _m("Lithium fluoride", "LiF", 2.64, "solid", 5.9, note="Molten salt."),
    _m("Beryllium fluoride", "BeF2", 1.986, "solid", 6.0, note="Molten salt."),
    _m("Gadolinia", "Gd2O3", 7.41, "solid", 5.5, note="Burnable poison."),
    _m("Calcium oxide", "CaO", 3.34, "solid", 5.3),
    _m("Magnesium oxide", "MgO", 3.58, "solid", 5.5),
    _m("Sodium iodide", "NaI", 3.67, "solid", 3.2, note="Scintillator."),
    _m("Bismuth germanate", "Bi4Ge3O12", 7.13, "solid", 4.5,
       note="BGO scintillator."),
    # -- the same substances, with the isotopes somebody actually wants --
    _m("Heavy water", "H2O", 1.107, "liquid", 4.8,
       note="D2O moderator. 99.75% deuterium.",
       enrichment={"H": {2: 99.75}}),
    _m("Uranium dioxide (3.2% enriched)", "UO2", 10.97, "solid", 7.8,
       note="Typical PWR reload fuel.", enrichment={"U": {235: 3.2}}),
    _m("Uranium dioxide (4.95% enriched)", "UO2", 10.97, "solid", 7.8,
       note="At the usual commercial licensing limit.",
       enrichment={"U": {235: 4.95}}),
    _m("Uranium dioxide (depleted)", "UO2", 10.97, "solid", 7.8,
       note="Enrichment tails, and blanket material.",
       enrichment={"U": {235: 0.25}}),
    _m("Boron carbide (90% B-10)", "B4C", 2.52, "solid", 4.5,
       note="Enriched absorber - B-10 is the isotope that absorbs.",
       enrichment={"B": {10: 90.0}}),
    _m("Lithium fluoride (Li-7)", "LiF", 2.64, "solid", 5.9,
       note="Li-7 depleted of Li-6, so the salt does not eat neutrons.",
       enrichment={"Li": {7: 99.995}}),
    # -- polymers, written as their repeat unit --
    _m("Polyethylene", "C2H4", 0.94, "solid", 3.6, 1.5,
       "Repeat unit. Crosslinks under irradiation."),
    _m("PTFE", "C2F4", 2.20, "solid", 4.9, 3.0,
       "Repeat unit. Scissions badly - avoid in a radiation field."),
    _m("PMMA", "C5H8O2", 1.18, "solid", 3.5, 1.2, "Repeat unit."),
    _m("Polystyrene", "C8H8", 1.05, "solid", 3.7, 0.15,
       "Repeat unit. Aromatic rings make it radiation-hard."),
    _m("Epoxy", "C21H25ClO5", 1.20, "solid", 3.4, 0.8, "Approximate repeat unit."),
    _m("Kapton", "C22H10N2O5", 1.42, "solid", 4.0, 0.3, "Repeat unit."),
    # -- gases and coolants --
    _m("Helium", "He", 0.00017, "gas", 0.0),
    _m("Argon", "Ar", 0.0017, "gas", 0.0),
    _m("Air (as N2)", "N2", 0.0012, "gas", 9.8,
       note="A stand-in; use G4_AIR on the Materials page for transport."),
]

MOLECULES = {m.name: m for m in BUILTIN_MOLECULES}
BY_FORMULA = {m.formula: m for m in BUILTIN_MOLECULES}


# ---------------------------------------------------------------------------
# Mixtures
# ---------------------------------------------------------------------------

class Mixture:
    """
    What a region is made of: molecules at given proportions, plus a density.

    Proportions are mole fractions by default - the natural unit for chemistry,
    and the one a formula implies. Mass fractions are accepted too, since that
    is how alloys and doping levels are usually quoted, and are converted on the
    way in so that everything downstream sees one convention.

    A mixture knows two things nothing else can work out:

      * its elemental breakdown, which is what Geant4 needs
      * how many moles of each species a given volume holds, which is what the
        chemistry needs

    Both are derived from the same proportions, which is the point.
    """

    def __init__(self, components=None, density=None, basis="mole",
                 conductivity=None, specific_heat=None, properties=None):
        self.components = []           # [(Molecule, fraction)], mole basis
        # Measured values for the mixture as a whole, which beat any rule for
        # combining its parts. An alloy is the case that forces this: 316
        # stainless conducts about 16 W/m/K, while a weighted mean of iron,
        # chromium and nickel says 82. Alloying scatters electrons, and no
        # mixing rule over pure-metal values knows that.
        self.properties = dict(properties or {})
        # Values a person stated for this material: {property: (value,
        # source, when)}, tier "stated" - YOURS, never read as measured
        # (stage 7b, M0c (B2)).
        self.stated = {}
        # A phase a person or a maker states for this mixture: (phase,
        # source), beating its label's (stage 7b, M0b: 01's fuel salt matches
        # no ready-made material and is a liquid all the same).
        self.stated_phase = None
        self.label = None              # the ready-made material it came from
        self.density = density         # g/cm3; None means work it out
        self.conductivity = conductivity          # W/m/K, None means guess
        self.specific_heat = specific_heat        # J/kg/K, None means guess
        if components:
            self.set_components(components, basis)

    # -- composition ---------------------------------------------------------
    def set_components(self, components, basis="mole"):
        pairs = []
        for molecule, amount in components:
            if isinstance(molecule, str):
                molecule = lookup(molecule)
            amount = float(amount)
            if amount < 0:
                raise ValueError(f"{molecule.name} has a negative amount")
            if amount > 0:
                pairs.append([molecule, amount])
        if not pairs:
            raise ValueError("a mixture needs at least one component")

        if basis == "mass":
            # Mass fraction -> mole fraction: divide by molar mass, renormalise.
            for pair in pairs:
                pair[1] = pair[1] / pair[0].molar_mass
        total = sum(a for _, a in pairs)
        self.components = [(m, a / total) for m, a in pairs]
        self._as_read = None
        return self

    def molecules(self):
        return [m for m, _ in self.components]

    def fraction(self, name):
        for molecule, amount in self.components:
            if molecule.name == name:
                return amount
        return 0.0

    # -- derived quantities --------------------------------------------------
    def mean_molar_mass(self):
        """Grams per mole of mixture, on the mole-fraction basis."""
        return sum(m.molar_mass * x for m, x in self.components)

    def effective_density(self):
        """
        Density in g/cm3.

        If one was given, it is used. Otherwise the components are assumed to
        mix without volume change, which is decent for solids and solutions and
        poor for gases - so give a density for anything that matters.
        """
        if self.density:
            return float(self.density)
        total_volume = sum(x * m.molar_mass / m.density
                           for m, x in self.components if m.density > 0)
        if total_volume <= 0:
            return 1.0
        return self.mean_molar_mass() / total_volume

    def mass_fractions(self):
        total = self.mean_molar_mass()
        return {m.name: m.molar_mass * x / total for m, x in self.components}

    def element_mass_fractions(self):
        """{element symbol: mass fraction} - what a G4Material is built from."""
        grams = {}
        for molecule, x in self.components:
            for symbol, count in molecule.elements.items():
                grams[symbol] = (grams.get(symbol, 0.0)
                                 + x * count * molecule.atomic_weight(symbol))
        total = sum(grams.values())
        if total <= 0:
            raise ValueError("this mixture has no mass")
        return {s: g / total for s, g in sorted(grams.items())}

    def enrichment(self):
        """
        The isotopic composition of each element in the mixture as a whole.

        Two components may enrich the same element differently - enriched fuel
        beside a depleted blanket - and the answer for the mixture is then the
        amount-weighted average, because that is what mixing them physically
        produces. An element nobody enriched is left out, and Geant4 builds it
        from the natural composition as before.
        """
        moles = {}          # symbol -> {A: moles of that isotope}
        totals = {}         # symbol -> moles of the element
        touched = set()
        for molecule, x in self.components:
            for symbol, count in molecule.elements.items():
                amount = x * count
                totals[symbol] = totals.get(symbol, 0.0) + amount
                parts = molecule.enrichment.get(symbol)
                if parts:
                    touched.add(symbol)
                else:
                    parts = natural_abundances(symbol)
                    if not parts:
                        continue
                slot = moles.setdefault(symbol, {})
                for a, percent in parts.items():
                    slot[a] = slot.get(a, 0.0) + amount * percent / 100.0

        out = {}
        for symbol in sorted(touched):
            total = sum(moles.get(symbol, {}).values())
            if total <= 0:
                continue
            out[symbol] = {a: v * 100.0 / total
                           for a, v in sorted(moles[symbol].items()) if v > 0}
        return out

    def initial_moles(self, volume_litres):
        """
        {species name: moles} held in a given volume.

        Volume in litres so the result pairs directly with concentrations in
        mol/L, which is what every rate constant in the chemistry is quoted in.
        """
        # mass [g] = density [g/cm3] * volume [cm3], and 1 L = 1000 cm3
        mass = self.effective_density() * volume_litres * 1000.0
        total_moles = mass / self.mean_molar_mass()
        return {m.name: total_moles * x for m, x in self.components}

    def concentrations(self):
        """{species name: mol/L} - independent of how much of it there is."""
        molar = self.effective_density() * 1000.0 / self.mean_molar_mass()
        return {m.name: molar * x for m, x in self.components}

    # -- physical properties, guessed when not given -------------------------
    def thermal_conductivity(self, temperature=None):
        """W/m/K, at a temperature if one is given. See g4props."""
        if self.conductivity is not None:
            return float(self.conductivity)
        return float(self.property("conductivity", temperature).value)

    def heat_capacity(self, temperature=None):
        """J/kg/K, at a temperature if one is given. See g4props."""
        if self.specific_heat is not None:
            return float(self.specific_heat)
        return float(self.property("specific_heat", temperature).value)

    def packing_fraction(self):
        """
        Stated density over the density its components imply.

        One means the substances are packed as tightly as their own densities
        say. Less than one is porosity - reactor graphite at 1.70 against a
        crystal density of 2.26 is three quarters solid - and everything that
        scales with how much matter is actually there, a cross section above
        all, is wrong by this factor if it is ignored.
        """
        if self.density is None:
            return 1.0
        implied = self._implied_density()
        return float(self.density) / implied if implied > 0 else 1.0

    def _implied_density(self):
        total_mass, total_volume = 0.0, 0.0
        for molecule, x in self.components:
            mass = x * molecule.molar_mass
            total_mass += mass
            total_volume += mass / (molecule.density or 1.0)
        return total_mass / total_volume if total_volume > 0 else 0.0

    def property(self, name, temperature=None):
        """
        One property of this mixture, with where the number came from.

        Imported here rather than at the top of the module because g4props
        needs this module's isotope tables to work out a cross section, and two
        modules that import each other at load time do not load at all.
        """
        import g4props
        return g4props.mixture_property(name, self, temperature)

    def provenance(self, names=None, temperature=None):
        """Every property that matters, and how well each one is known."""
        import g4props
        return g4props.provenance(self, names, temperature)

    @builtins.property      # `property` here is the method below
    def phase(self):
        """The phase stated for this mixture (stage 7b, M0b); else the phase
        its ready-made material states, or None for a mixture of parts -
        carried by the label, which only a material's own parts and density
        keep (stage 7b, M0c (1))."""
        stated = getattr(self, "stated_phase", None)
        if stated:
            return stated[0]
        label = getattr(self, "label", None)
        recipe = material(label) if label else None
        return recipe.phase if recipe is not None else None

    def state(self, quantity, value, source="stated by you", when=None):
        """A value a person states for this material: it beats any other for
        this mixture, and reads as stated - YOURS - wherever it is shown.
        None takes it back."""
        import g4props
        if quantity not in g4props.PROPERTIES:
            raise g4props.PropertyError(g4props.not_a_property(quantity))
        if value is None:
            self.stated.pop(quantity, None)
            return
        refused = g4props.range_refusal(quantity, value)
        if refused:
            raise g4props.PropertyError(refused)
        self.stated[quantity] = (float(value), source, when)

    PHASES = ("solid", "liquid", "gas")

    def state_phase(self, phase, source="stated by you"):
        """The phase this mixture is in, stated: it beats its label's and its
        largest part's. None takes it back; a word that is no phase is
        refused by name."""
        if phase is None:
            self.stated_phase = None
            return
        if phase not in self.PHASES:
            import g4props
            raise g4props.PropertyError(
                f"{phase!r} is no phase: a mixture is {', '.join(self.PHASES[:-1])} "
                f"or {self.PHASES[-1]}")
        self.stated_phase = (phase, source)

    def dominant_phase(self):
        """The phase its material states; else the phase of its largest part."""
        if self.phase:
            return self.phase
        weights = {}
        for molecule, x in self.components:
            weights[molecule.phase] = weights.get(molecule.phase, 0.0) + x
        return max(weights, key=weights.get)

    # -- to Geant4 -----------------------------------------------------------
    def material_config(self, name):
        """
        A `custom_materials` entry for g4gen, built from the elemental
        breakdown.

        Atom counts rather than mass fractions would be the natural way to write
        a single molecule, but a mixture rarely has integer stoichiometry, so
        the breakdown is expressed as element fractions and scaled to whole
        atoms of a large basis. g4gen's generator takes integer atom counts, so
        the fractions are multiplied up and rounded, keeping the ratio to well
        under a percent.
        """
        fractions = self.element_mass_fractions()
        weights = self._element_weights()
        moles = {s: f / weights[s] for s, f in fractions.items()}
        smallest = min(v for v in moles.values() if v > 0)
        counts = {}
        for symbol, value in moles.items():
            counts[symbol] = max(1, int(round(value / smallest * 100)))
        divisor = _gcd_all(list(counts.values()))

        # Where the mixture enriches an element, the generator must build it
        # from explicit G4Isotopes; where it does not, a NIST lookup is both
        # simpler and more accurate than anything written out here.
        enriched = self.enrichment()
        elements = []
        for symbol, count in counts.items():
            entry = {"symbol": symbol, "natoms": count // divisor,
                     "isotopes": []}
            parts = enriched.get(symbol)
            if parts:
                entry["name"] = f"{name}_{symbol}"
                entry["isotopes"] = [
                    {"Z": ELEMENTS[symbol][0], "A": a,
                     "mass": isotope_mass(symbol, a),
                     "abundance": round(percent, 6)}
                    for a, percent in sorted(parts.items())]
            elements.append(entry)
        return {"name": name, "density": _round_sig(self.effective_density()),
                "elements": elements}

    def _element_weights(self):
        """Amount-weighted atomic weight per element, enrichment included."""
        grams, moles = {}, {}
        for molecule, x in self.components:
            for symbol, count in molecule.elements.items():
                amount = x * count
                moles[symbol] = moles.get(symbol, 0.0) + amount
                grams[symbol] = (grams.get(symbol, 0.0)
                                 + amount * molecule.atomic_weight(symbol))
        return {s: (grams[s] / moles[s] if moles[s] > 0 else ELEMENTS[s][1])
                for s in moles}

    # -- persistence ---------------------------------------------------------
    def to_dict(self, measured=True):
        """What a file holds of this mixture. With `measured`, a ready-made
        material's name and its measured properties go with it, each with its
        source, so a reopened region runs on what was measured (stage 7b, M0a);
        written only when present, so a mixture of parts writes what it always
        did. The shipped files' makers pass measured=False until M0b."""
        out = {"components": self._components_to_write(),
               "density": self.density, "conductivity": self.conductivity,
               "specific_heat": self.specific_heat}
        if measured and getattr(self, "label", None):
            out["label"] = self.label
            if self.properties:
                out["properties"] = {q: {"value": v, "source": "measured for this material"}
                                     for q, v in self.properties.items()}
        if getattr(self, "stated", None):
            out["stated"] = {q: {"value": v, "source": source, "when": when}
                             for q, (v, source, when) in self.stated.items()}
        if getattr(self, "stated_phase", None):
            out["phase"] = {"value": self.stated_phase[0], "source": self.stated_phase[1]}
        return out

    def _components_to_write(self):
        """
        The fractions as the file gave them, while they are still what this
        mixture holds.

        Reading a mixture normalises it, and fractions that already sum to one
        to rounding come out one unit in the last place away from what was
        written - so every save of an opened study rewrote them, and study 11
        took two saves to settle. What is computed with is left alone, since
        a composition feeds the physics: the file's own figures are written
        back for as long as normalising them gives exactly the fractions held,
        and the held ones the moment anything has changed them.
        """
        held = [[m.name, x] for m, x in self.components]
        given = getattr(self, "_as_read", None)
        if given:
            total = sum(x for _name, x in given)
            if [[name, x / total] for name, x in given] == held:
                return [[name, x] for name, x in given]
        return held

    @classmethod
    def from_dict(cls, data, library=None):
        library = library or MOLECULES
        components = [(library[name] if name in library else lookup(name), x)
                      for name, x in data.get("components", [])]
        mixture = cls(components, data.get("density"), "mole",
                      data.get("conductivity"), data.get("specific_heat"))
        mixture._as_read = [(molecule.name, float(x)) for molecule, x in components
                            if float(x) > 0]
        mixture.load_notes = []
        if data.get("label"):
            mixture._take_label(str(data["label"]), data.get("properties") or {})
        stated_phase = data.get("phase")
        if stated_phase:
            entry = stated_phase if isinstance(stated_phase, dict) else {"value": stated_phase}
            mixture.state_phase(entry.get("value"), entry.get("source") or "stated by you")
        for quantity, entry in (data.get("stated") or {}).items():
            source = entry.get("source") or "stated by you"
            try:
                mixture.state(quantity, entry.get("value"), source, entry.get("when"))
            except g4props_error():
                # A value out of every material's range is kept as the file
                # states it, so the file opens and the compile refuses it by
                # name (g4study.properties_out_of_range). A name that is no
                # property is refused here, at load, by name (Reviewer's J1
                # on the merge: it was read by nothing and saved back).
                import g4props
                if quantity not in g4props.PROPERTIES:
                    raise
                mixture.stated[quantity] = (float(entry.get("value")), source,
                                            entry.get("when"))
        return mixture

    def _take_label(self, label, stored):
        """
        A file's material name, CHECKED, not trusted (stage 7b, M0a): it holds
        only while this mixture's parts and density are that material's, and
        then the app's library speaks for it - its curves, property files and
        measured values, in g4props's order. A measured value the file stored
        that the library no longer holds is said with both numbers. A name
        over other parts or another density, or one the app no longer holds,
        loads as estimates, and the reason is said.
        """
        import g4props
        recipe = material(label)
        if recipe is None:
            self.load_notes.append(
                f"names {label}, a material this app no longer holds, so its "
                "stored measured values are not used: it runs on estimates.")
            return
        if recipe_matching(self) is not recipe:
            made = recipe.mixture()
            why = ("its parts are not " + f"{label}'s"
                   if _composition(made.components) != _composition(self.components)
                   else f"its density {self.density:g} g/cm3 is not {label}'s "
                        f"{recipe.density:g}")
            self.load_notes.append(
                f"names {label}, but {why}, so it runs on estimates, not on "
                f"{label}'s measured values.")
            return
        self.label = label
        self.properties = dict(recipe.properties)
        for quantity, entry in stored.items():
            value = entry.get("value") if isinstance(entry, dict) else entry
            source = entry.get("source", "") if isinstance(entry, dict) else ""
            used = g4props.mixture_property(quantity, self)
            if isinstance(value, (int, float)) and used.value != value:
                self.load_notes.append(
                    f"stored {quantity} {value:g} ({source or 'no source'}); the "
                    f"app now holds {used.value:g} ({used.source}), and uses it.")

    def describe(self):
        parts = [f"{m.name} {x * 100:.3g}%" for m, x in self.components]
        return (", ".join(parts) +
                f"   {self.effective_density():.3f} g/cm3")

    def __repr__(self):
        return f"<Mixture {self.describe()}>"


def _gcd_all(values):
    from math import gcd
    result = 0
    for value in values:
        result = gcd(result, value)
    return result or 1


def _guess_conductivity(mixture):
    """
    A thermal conductivity when none was given.

    Rough class averages, mole-fraction weighted: metals conduct, ceramics and
    liquids do not, gases barely at all. Give a real value for anything where
    the gradient is the answer.
    """
    classes = {"metal": 100.0, "ceramic": 3.0, "polymer": 0.3,
               "liquid": 0.6, "gas": 0.03}
    total = 0.0
    for molecule, x in mixture.components:
        total += x * classes[_material_class(molecule)]
    return total


def _guess_specific_heat(mixture):
    classes = {"metal": 450.0, "ceramic": 800.0, "polymer": 1800.0,
               "liquid": 4180.0, "gas": 1000.0}
    total = 0.0
    for molecule, x in mixture.components:
        total += x * classes[_material_class(molecule)]
    return total


_METALS = set("Li Be Na Mg Al K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn Ga Rb Sr Y Zr "
              "Nb Mo Tc Ru Rh Pd Ag Cd In Sn Cs Ba La Ce Hf Ta W Re Os Ir Pt "
              "Au Hg Tl Pb Bi Th U Pu".split())


def _material_class(molecule):
    """Sort a molecule into a class, for the property guesses above."""
    if molecule.phase == "gas":
        return "gas"
    if molecule.phase == "liquid":
        return "liquid"
    elements = molecule.elements
    if len(elements) == 1 and next(iter(elements)) in _METALS:
        return "metal"
    if "C" in elements and ("H" in elements or "F" in elements):
        return "polymer"
    return "ceramic"


def lookup(name):
    """Find a molecule by name or formula, or build one from a bare formula."""
    if name in MOLECULES:
        return MOLECULES[name]
    if name in BY_FORMULA:
        return BY_FORMULA[name]
    # A formula that is not in the library is still a perfectly good molecule.
    return Molecule(name, name, stored=True)


def library_dict(extra=None):
    """The built-in molecules plus any custom ones, for saving with a scenario."""
    out = {name: m.to_dict() for name, m in MOLECULES.items()}
    for m in (extra or []):
        out[m.name] = m.to_dict()
    return out


# ---------------------------------------------------------------------------
# Ready-made materials
#
# Composing a region out of molecules is the right description, but it is a
# tedious way to say "316 stainless" - and a user who has to look up the
# chromium fraction before they can put a pipe in their model will put water in
# it instead and move on. So the substances people actually build things out of
# are written down once, here, and a region can be filled from one in a click.
#
# Amounts are mass fractions where that is how the material is specified, which
# is nearly always for alloys and concretes, and mole fractions for compounds
# and gas mixtures. The `basis` field says which, and the conversion happens on
# the way in, so everything downstream still sees one convention.
#
# Alloy compositions are nominal mid-range values, not a certificate for any
# particular heat of metal. Trace elements below about half a percent are left
# out except where they are the point - they matter for activation, so put them
# back by hand if that is what you are modelling.
# ---------------------------------------------------------------------------

class Material:
    """A named recipe: what to put in a region, and how much of each."""

    __slots__ = ("name", "category", "components", "basis", "density", "note",
                 "properties", "phase")

    def __init__(self, name, category, components, basis="mole", density=None,
                 note="", properties=None):
        self.name = name
        self.category = category
        self.components = list(components)      # [(molecule name, amount)]
        self.basis = basis                      # "mole" or "mass"
        self.density = density                  # g/cm3, None to work it out
        self.note = note
        self.properties = dict(properties or {})   # measured, for the whole thing
        self.phase = None       # solid | liquid | gas, stated in PHASES below

    def mixture(self):
        """Build the Mixture this describes, ready to drop into a region."""
        mixture = Mixture([(lookup(n), a) for n, a in self.components],
                          density=self.density, basis=self.basis,
                          properties=self.properties)
        mixture.label = self.name
        return mixture

    def is_enriched(self):
        return any(lookup(n).is_enriched() for n, _a in self.components)

    def summary(self):
        parts = ", ".join(n for n, _a in self.components[:3])
        if len(self.components) > 3:
            parts += f", +{len(self.components) - 3} more"
        return parts

    def __repr__(self):
        return f"<Material {self.name}>"


MATERIALS = []


def _mat(*args, **kw):
    material = Material(*args, **kw)
    MATERIALS.append(material)
    return material


# -- coolants and water ----------------------------------------------------
_mat("Light water", "Water and coolants", [("Water", 1.0)], density=0.998,
     note="Ordinary water at room temperature.")
_mat("Heavy water (D2O)", "Water and coolants", [("Heavy water", 1.0)],
     density=1.107, note="99.75% deuterium. A moderator that barely absorbs.")
_mat("Borated water (1200 ppm B)", "Water and coolants",
     [("Water", 99.31), ("Boric acid", 0.69)], basis="mass", density=0.998,
     note="PWR coolant chemistry. The boron is the reactivity control.")
_mat("Liquid sodium", "Water and coolants", [("Sodium", 1.0)], density=0.927,
     note="Fast reactor coolant, around 400 C.")
_mat("FLiBe (Li-7)", "Water and coolants",
     [("Lithium fluoride (Li-7)", 2.0), ("Beryllium fluoride", 1.0)],
     density=1.94, note="Molten salt. Li-7 so the salt does not eat neutrons.")

# -- fuels -----------------------------------------------------------------
_mat("UO2, natural", "Fuels", [("Uranium dioxide", 1.0)], density=10.97,
     note="0.72% U-235, as mined.")
_mat("UO2, 3.2% enriched", "Fuels",
     [("Uranium dioxide (3.2% enriched)", 1.0)], density=10.97,
     note="Typical PWR reload.")
_mat("UO2, 4.95% enriched", "Fuels",
     [("Uranium dioxide (4.95% enriched)", 1.0)], density=10.97,
     note="At the usual commercial licensing limit.")
_mat("UO2, depleted", "Fuels", [("Uranium dioxide (depleted)", 1.0)],
     density=10.97, note="Tails and blanket material.")
_mat("UO2 with 8% gadolinia", "Fuels",
     [("Uranium dioxide (3.2% enriched)", 92.0), ("Gadolinia", 8.0)],
     basis="mass", density=10.4,
     note="Integral burnable absorber. Gd-157 is the strong absorber.")
_mat("Uranium metal", "Fuels", [("Uranium", 1.0)], density=19.1)

# -- structural ------------------------------------------------------------
_mat("316 stainless steel", "Structural",
     [("Iron", 65.0), ("Chromium", 17.0), ("Nickel", 12.0),
      ("Molybdenum", 2.5), ("Manganese", 2.0), ("Silicon", 1.0)],
     basis="mass", density=8.0, note="The usual austenitic pressure boundary.")
_mat("304 stainless steel", "Structural",
     [("Iron", 70.0), ("Chromium", 19.0), ("Nickel", 9.0),
      ("Manganese", 2.0)], basis="mass", density=8.0)
_mat("Carbon steel", "Structural", [("Iron", 99.2), ("Manganese", 0.8)],
     basis="mass", density=7.85)
_mat("Zircaloy-4", "Structural",
     [("Zirconium", 98.2), ("Tin", 1.45), ("Iron", 0.21), ("Chromium", 0.1)],
     basis="mass", density=6.56, note="PWR cladding.")
_mat("Inconel 718", "Structural",
     [("Nickel", 53.0), ("Chromium", 19.0), ("Iron", 18.5),
      ("Niobium", 5.1), ("Molybdenum", 3.0), ("Titanium", 0.9)],
     basis="mass", density=8.19)
_mat("Aluminium 6061", "Structural",
     [("Aluminium", 97.9), ("Magnesium", 1.0), ("Silicon", 0.6),
      ("Copper", 0.28), ("Chromium", 0.2)], basis="mass", density=2.70)
_mat("Copper", "Structural", [("Copper", 1.0)], density=8.96)
_mat("Titanium", "Structural", [("Titanium", 1.0)], density=4.51)

# -- moderators and reflectors --------------------------------------------
_mat("Graphite", "Moderators and reflectors", [("Graphite", 1.0)],
     density=1.70, note="Reactor grade, porous - not the 2.26 crystal density.")
_mat("Beryllium", "Moderators and reflectors", [("Beryllium", 1.0)],
     density=1.85)
_mat("Polyethylene", "Moderators and reflectors", [("Polyethylene", 1.0)],
     density=0.94, note="Hydrogen density is what moderates.")

# -- absorbers and shielding ----------------------------------------------
_mat("Boron carbide, natural", "Absorbers and shielding",
     [("Boron carbide", 1.0)], density=2.52, note="19.9% B-10, as mined.")
_mat("Boron carbide, 90% B-10", "Absorbers and shielding",
     [("Boron carbide (90% B-10)", 1.0)], density=2.52,
     note="Enriched. B-10 is the isotope that absorbs; B-11 is nearly inert.")
_mat("Borated polyethylene (5% B)", "Absorbers and shielding",
     [("Polyethylene", 95.0), ("Boron", 5.0)], basis="mass", density=1.00,
     note="Neutron shielding: the PE slows them, the boron eats them.")
_mat("Cadmium", "Absorbers and shielding", [("Cadmium", 1.0)], density=8.65,
     note="A thermal-neutron cutoff, from Cd-113.")
_mat("Hafnium", "Absorbers and shielding", [("Hafnium", 1.0)], density=13.31)
_mat("Lead", "Absorbers and shielding", [("Lead", 1.0)], density=11.35,
     note="Gamma shielding. Almost transparent to fast neutrons.")
_mat("Tungsten", "Absorbers and shielding", [("Tungsten", 1.0)],
     density=19.25)
_mat("Ordinary concrete", "Absorbers and shielding",
     [("Silica", 60.0), ("Calcium oxide", 20.0), ("Alumina", 5.0),
      ("Iron oxide", 4.0), ("Water", 6.0), ("Magnesium oxide", 2.0)],
     basis="mass", density=2.30,
     note="The water in it is what stops neutrons, and it leaves when it dries.")

# -- gases -----------------------------------------------------------------
_mat("Air", "Gases", [("Nitrogen", 75.5), ("Dissolved oxygen", 23.2),
                      ("Argon", 1.3)], basis="mass", density=1.205e-3)
_mat("Helium", "Gases", [("Helium", 1.0)], density=1.66e-4,
     note="Fuel rod fill gas, and gas-cooled reactor coolant.")
_mat("Argon", "Gases", [("Argon", 1.0)], density=1.66e-3)
_mat("Carbon dioxide", "Gases", [("Carbon dioxide", 1.0)], density=1.84e-3)
_mat("Vacuum", "Gases", [("Hydrogen", 1.0)], density=1e-12,
     note="Not really empty - a trace of hydrogen, since a region needs matter.")

# -- organics and detectors -----------------------------------------------
_mat("PMMA (Perspex)", "Organics and detectors", [("PMMA", 1.0)], density=1.19)
_mat("PTFE (Teflon)", "Organics and detectors", [("PTFE", 1.0)], density=2.20)
_mat("Polystyrene", "Organics and detectors", [("Polystyrene", 1.0)],
     density=1.06)
_mat("Kapton", "Organics and detectors", [("Kapton", 1.0)], density=1.42)
_mat("Epoxy", "Organics and detectors", [("Epoxy", 1.0)], density=1.25)
_mat("Germanium", "Organics and detectors", [("Germanium", 1.0)], density=5.323,
     note="HPGe detector crystal.")
_mat("Sodium iodide", "Organics and detectors", [("Sodium iodide", 1.0)],
     density=3.67, note="NaI(Tl) scintillator, without the thallium.")
_mat("BGO", "Organics and detectors", [("Bismuth germanate", 1.0)],
     density=7.13)
_mat("Silicon", "Organics and detectors", [("Silicon", 1.0)], density=2.33)


MATERIAL_BY_NAME = {m.name: m for m in MATERIALS}


def material_categories():
    """Ready-made materials grouped for a picker, in the order defined."""
    out = {}
    for entry in MATERIALS:
        out.setdefault(entry.category, []).append(entry)
    return out


# What each ready-made material is at room temperature, stated rather than
# read from its largest part - by which liquid sodium and FLiBe were solids,
# and a solid's modulus was asked of a coolant (stage 7b, M0c (1)).
PHASES = {
    "Light water": "liquid", "Heavy water (D2O)": "liquid",
    "Borated water (1200 ppm B)": "liquid", "Liquid sodium": "liquid",
    "FLiBe (Li-7)": "liquid",
    "Air": "gas", "Helium": "gas", "Argon": "gas", "Carbon dioxide": "gas",
    "Vacuum": "gas",
}
for _recipe in MATERIALS:
    _recipe.phase = PHASES.get(_recipe.name, "solid")


def material(name):
    return MATERIAL_BY_NAME.get(name)


def g4props_error():
    """g4props.PropertyError, imported when asked (g4props imports this module)."""
    import g4props
    return g4props.PropertyError


def picked_mixture(recipe_name, components, density=None, basis="mole"):
    """
    THE WINDOW'S HAND-OVER (stage 7b, M0a, (c)): the mixture a region gets when
    a person picked the ready-made material `recipe_name` (or none) and may
    have edited its parts or density. Returns (mixture, note).

    While the parts and density are still the material's, the mixture carries
    its name and measured values, and note is None. Once either is edited they
    are not that material's any more: the mixture is its parts, its properties
    estimates, and note says so in a sentence the window shows. No pick is a
    mixture of its parts with nothing to say.
    """
    mixture = Mixture([(lookup(n) if isinstance(n, str) else n, a)
                       for n, a in components], density=density, basis=basis)
    if not recipe_name:
        return mixture, None
    recipe = material(recipe_name)
    if recipe is not None and recipe_matching(mixture) is recipe:
        mixture.label = recipe.name
        mixture.properties = dict(recipe.properties)
        return mixture, None
    return mixture, (f"Edited from {recipe_name}: its parts or density are not "
                     f"{recipe_name}'s any more, so its properties are estimates "
                     "from its parts, not its measured values.")


def _composition(components):
    """A composition as a key: each part's name and its fraction to 1e-6."""
    return tuple(sorted((str(getattr(m, "name", m)), round(float(x), 6))
                        for m, x in components))


_RECIPE_KEYS = {}


def recipe_matching(mixture):
    """
    The ready-made material a mixture IS - the same parts at the same
    fractions and the same density - or None. A material that holds measured
    properties is what is asked about (stage 7b, M0): a region built from it
    and saved before a file kept a material's name reopens as its parts.
    """
    if not _RECIPE_KEYS:
        for recipe in MATERIALS:
            made = recipe.mixture()
            _RECIPE_KEYS.setdefault(_composition(made.components), []).append(recipe)
    for recipe in _RECIPE_KEYS.get(_composition(mixture.components), []):
        if (recipe.density is None and mixture.density is None) or (
                recipe.density is not None and mixture.density is not None
                and abs(float(recipe.density) - float(mixture.density)) <= 1e-9):
            return recipe
    return None


def search_materials(query):
    """Materials whose name, note or parts match - for a search box."""
    query = (query or "").strip().lower()
    if not query:
        return list(MATERIALS)
    out = []
    for entry in MATERIALS:
        haystack = " ".join([entry.name, entry.note, entry.category,
                             " ".join(n for n, _a in entry.components)]).lower()
        if query in haystack:
            out.append(entry)
    return out


# ---------------------------------------------------------------------------
# Measured properties for the materials themselves
#
# An alloy is not the weighted average of its metals. 316 stainless conducts
# about 16 W/m/K while a mean over iron, chromium and nickel says eighty:
# alloying scatters electrons, and no rule for combining pure-metal values
# knows that. So where a value has been measured for the material as a whole it
# is written here, and it beats anything derived from the parts.
#
# Room temperature, conventional handbook values, nominal composition. Several
# of these move a great deal with temperature - stainless conductivity rises by
# half between 300 K and 800 K - so replace them with your own where the answer
# turns on one.
# ---------------------------------------------------------------------------

MEASURED_MATERIALS = {
    "316 stainless steel": dict(
        conductivity=16.2, specific_heat=500, melting_point=1673,
        expansion=16.0e-6, youngs_modulus=193e9, poisson_ratio=0.27,
        yield_strength=2.9e8, resistivity=7.4e-7, emissivity=0.35,
        displacement_energy=40.0),
    "304 stainless steel": dict(
        conductivity=16.2, specific_heat=500, melting_point=1673,
        expansion=17.3e-6, youngs_modulus=193e9, poisson_ratio=0.29,
        yield_strength=2.15e8, resistivity=7.2e-7, emissivity=0.35,
        displacement_energy=40.0),
    "Carbon steel": dict(
        conductivity=50.0, specific_heat=470, melting_point=1723,
        expansion=12.0e-6, youngs_modulus=200e9, poisson_ratio=0.29,
        yield_strength=2.5e8, resistivity=1.6e-7),
    "Zircaloy-4": dict(
        conductivity=21.5, specific_heat=285, melting_point=2123,
        expansion=6.0e-6, youngs_modulus=99e9, poisson_ratio=0.37,
        yield_strength=3.8e8, resistivity=7.0e-7, displacement_energy=40.0),
    "Inconel 718": dict(
        conductivity=11.4, specific_heat=435, melting_point=1609,
        expansion=13.0e-6, youngs_modulus=200e9, poisson_ratio=0.29,
        yield_strength=1.03e9, resistivity=1.25e-6),
    "Aluminium 6061": dict(
        conductivity=167.0, specific_heat=896, melting_point=925,
        expansion=23.6e-6, youngs_modulus=68.9e9, poisson_ratio=0.33,
        yield_strength=2.76e8, resistivity=3.99e-8),
    "Ordinary concrete": dict(
        conductivity=1.7, specific_heat=880, youngs_modulus=30e9,
        poisson_ratio=0.2, expansion=10.0e-6, emissivity=0.9),
    "Borated polyethylene (5% B)": dict(
        conductivity=0.35, specific_heat=1900, melting_point=403,
        youngs_modulus=1.0e9),
    "Graphite": dict(
        conductivity=100.0, specific_heat=709, melting_point=3800,
        expansion=4.9e-6, youngs_modulus=10e9, emissivity=0.8),
    "Air": dict(conductivity=0.026, specific_heat=1005, viscosity=1.81e-5),
    "FLiBe (Li-7)": dict(
        conductivity=1.0, specific_heat=2386, melting_point=732,
        viscosity=5.6e-3),
    "Liquid sodium": dict(
        conductivity=142.0, specific_heat=1228, melting_point=371,
        viscosity=7.0e-4),
    "UO2, natural": dict(
        conductivity=8.0, specific_heat=235, melting_point=3138,
        expansion=10.0e-6, youngs_modulus=200e9, poisson_ratio=0.32,
        displacement_energy=40.0),
}

for _name, _props in MEASURED_MATERIALS.items():
    _entry = MATERIAL_BY_NAME.get(_name)
    if _entry is not None:
        _entry.properties.update(_props)

# The enrichments behave the same way mechanically - isotopes change the
# nuclear answer, not the elastic modulus.
for _name in ("UO2, 3.2% enriched", "UO2, 4.95% enriched", "UO2, depleted",
              "UO2 with 8% gadolinia"):
    _entry = MATERIAL_BY_NAME.get(_name)
    if _entry is not None:
        _entry.properties.update(MEASURED_MATERIALS["UO2, natural"])
