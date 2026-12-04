"""
g4autofill.py - a local model answering the interview, checked line by line.

The interview asks perhaps thirty small questions about *the question*: what
kind of answer you want, how defensible it has to be, what you are trying to
find out, what the thing is under while it happens, over how long, and by which
method. A user usually has all of that in one paragraph they could say out loud.
This module reads that paragraph and answers those questions with it.

It can also stage explicit geometry and material instructions. Those changes
are applied to a clone, validated, and shown beside the interview proposal.
The live model and Study move together only after the user accepts that review.

It does not, at any point, trust what the model says.

That is the rest of the design. A language model is used for exactly one thing
here - mapping prose onto the vocabulary the catalog already defines - and
everything it produces is checked against that vocabulary before it is allowed
near a Study. A quantity that is not in `g4catalog.QUANTITIES` is snapped to the
nearest one that is, or dropped and reported. A criterion id that was invented
is removed and the goal survives without it. A body name nothing is called
becomes "anywhere". Nothing invented reaches the study, and everything corrected
is listed for the user to read.


Why it is asked in stages
-------------------------
Focused stages, not one oversized prompt:

    question    what to find out     study type, rigor, goals
    conditions  what acts on it      external loads, and the clock
    methods     how                  resolver questions, in small batches
    parameters  stated constants     checked values for selected methods
    audit       what is still weak   defaults, timing gaps, and scope risks

A 7B model asked for all of that at once returns a plausible-looking object with
one field from each act and nothing else. Asked for one act at a time, against a
short list of legal values, it does well. The third pass is the one that makes
this worth building: the first two fill in the form, and then the study is
actually resolved - locally, by the resolver, with no model involved - and the
questions *that* raises are put back to the model with the candidate methods the
catalog found. So what comes out is not a half-filled form but a study that has
been through the same rule the interview would have walked the user through.

Nothing here draws anything. `Draft` is the whole output; `apply` is the only
thing that mutates the live Study or model, so this remains testable without a
display.
"""

import copy
import difflib
import math
import re

import g4catalog
import g4llm
import g4modeldraft
import g4reduce
import g4study

MODULE_VERSION = 4

# Seconds per unit, for the durations a model will write as "10 years".
DURATIONS = {
    "s": 1.0, "sec": 1.0, "secs": 1.0, "second": 1.0, "seconds": 1.0,
    "min": 60.0, "mins": 60.0, "minute": 60.0, "minutes": 60.0,
    "h": 3600.0, "hr": 3600.0, "hrs": 3600.0, "hour": 3600.0, "hours": 3600.0,
    "d": 86400.0, "day": 86400.0, "days": 86400.0,
    "w": 604800.0, "week": 604800.0, "weeks": 604800.0,
    "mo": 2629800.0, "month": 2629800.0, "months": 2629800.0,
    "y": 31557600.0, "yr": 31557600.0, "yrs": 31557600.0,
    "year": 31557600.0, "years": 31557600.0,
}

NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
    "fifteen": 15, "sixteen": 16, "seventeen": 17,
    "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30,
    "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
    "eighty": 80, "ninety": 90, "hundred": 100,
}

# Alternate units which are common in spoken engineering descriptions. These
# are deliberately limited to the loads in g4catalog. A narrow conversion that
# refuses an unfamiliar spelling is safer than a general unit parser silently
# attaching a number to the wrong physical quantity.
# Written in the capitalisation the symbol actually has, and matched that way
# first, because in SI the case *is* the prefix: `mW` and `MW` differ by a
# factor of a thousand million. Folded together they were, and `5 mW` came back
# as five megawatts. Where a spelling is unambiguous once folded (`bar`, `kw`)
# a case-blind match is still accepted; where it is not, the value is refused
# rather than guessed - see `stated_load_value`.
LOAD_UNITS = {
    "ambient_pressure": (("Pa", 1.0), ("hPa", 1e2), ("kPa", 1e3),
                         ("MPa", 1e6), ("GPa", 1e9), ("mPa", 1e-3),
                         ("bar", 1e5), ("mbar", 1e2), ("atm", 101325.0)),
    "heat_load": (("W", 1.0), ("kW", 1e3), ("MW", 1e6), ("GW", 1e9),
                  ("mW", 1e-3)),
    "dose_rate": (("Gy/s", 1.0), ("mGy/s", 1e-3), ("kGy/s", 1e3),
                  ("Gy/h", 1.0 / 3600.0), ("Gy/hr", 1.0 / 3600.0)),
    "niel_rate": (("Gy/s", 1.0), ("mGy/s", 1e-3), ("kGy/s", 1e3),
                  ("Gy/h", 1.0 / 3600.0), ("Gy/hr", 1.0 / 3600.0)),
    "applied_stress": (("Pa", 1.0), ("kPa", 1e3), ("MPa", 1e6),
                       ("GPa", 1e9), ("mPa", 1e-3)),
    "applied_force": (("N", 1.0), ("kN", 1e3), ("MN", 1e6), ("mN", 1e-3)),
    "strain_rate": (("1/s", 1.0), ("s^-1", 1.0), ("/s", 1.0)),
    "neutron_flux": (("n/cm2/s", 1.0), ("n/cm^2/s", 1.0),
                     ("neutrons/cm2/s", 1.0),
                     ("neutrons/cm^2/s", 1.0)),
    "current": (("A", 1.0), ("mA", 1e-3), ("kA", 1e3), ("MA", 1e6)),
}

# Written as the symbols are, for the same reason as LOAD_UNITS: the case is
# the prefix (F1b - folded, 5 mW read as five megawatts here too).
PARAM_UNIT_GROUPS = {
    "W": (("W", 1.0), ("kW", 1e3), ("MW", 1e6), ("GW", 1e9), ("mW", 1e-3)),
    "s": (("s", 1.0), ("sec", 1.0), ("second", 1.0),
          ("seconds", 1.0), ("ms", 1e-3), ("millisecond", 1e-3),
          ("milliseconds", 1e-3), ("us", 1e-6), ("µs", 1e-6),
          ("microsecond", 1e-6), ("microseconds", 1e-6),
          ("min", 60.0), ("minute", 60.0), ("minutes", 60.0),
          ("h", 3600.0), ("hour", 3600.0), ("hours", 3600.0)),
    "Pa": (("Pa", 1.0), ("kPa", 1e3), ("MPa", 1e6), ("GPa", 1e9),
           ("mPa", 1e-3), ("bar", 1e5), ("mbar", 1e2)),
    "m": (("m", 1.0), ("cm", 1e-2), ("mm", 1e-3), ("um", 1e-6),
          ("µm", 1e-6)),
    "A": (("A", 1.0), ("mA", 1e-3), ("kA", 1e3), ("MA", 1e6)),
    "eV": (("eV", 1.0), ("keV", 1e3), ("MeV", 1e6), ("GeV", 1e9),
           ("meV", 1e-3)),
}

PARAM_TARGETS = {
    "W": ("W", 1.0), "s": ("s", 1.0), "Pa": ("Pa", 1.0),
    "MPa": ("Pa", 1e6), "GPa": ("Pa", 1e9),
    "m": ("m", 1.0), "cm": ("m", 1e-2),
    "A": ("A", 1.0), "eV": ("eV", 1.0), "MeV": ("eV", 1e6),
}


class AutofillError(Exception):
    """Something that stops a draft being made, phrased for a dialog."""


# ===========================================================================
# Small validators
#
# Every one of these takes what the model said and returns something the app
# already knows about, or nothing. None of them raise: a field that cannot be
# rescued is dropped and noted, because half an interview is worth having and
# an interview containing an invented quantity is not.
# ===========================================================================

def _text(value, limit=400):
    if value is None:
        return ""
    return str(value).strip()[:limit]


# A comma between digits that is not a decimal point for certain: exactly three
# digits follow it, so "1,500" is fifteen hundred in English and one and a half
# in Turkish. Marked, never guessed (F2b).
GROUPING = "\x00"


# What makes a paragraph read as Turkish, for the one rule that differs by
# language - the dot that groups thousands. Any one sign: a Turkish letter; a
# Turkish duration word; a decimal comma that cannot be a grouping one; or two
# of these common Turkish words, which a paragraph typed without its letters
# still carries. Held over the frozen set (12 of 12 Turkish, 0 of 22 English).
TURKISH_WORDS = frozenset((
    "ve", "ile", "için", "icin", "kadar", "nedir", "boyunca", "olan", "gibi",
    "nasıl", "nasil", "nerede", "hangi", "sonra", "önce", "once", "bir", "iki",
    "ne", "veya", "ama", "uygula", "hesapla", "bul", "göster", "goster"))


def reads_as_turkish(text):
    """Whether a paragraph is read as Turkish, by the signs above."""
    text = str(text or "")
    if re.search(r"[çğıöşüÇĞİÖŞÜ]", text):
        return True
    if re.search(r"\b(?:saniye|dakika|saat|hafta|gün|gun|yıl|yil)\w*", text,
                 re.IGNORECASE):
        return True
    if re.search(r"\d,(?:\d{1,2}|\d{4,})(?!\d)", text):
        return True
    words = set(re.findall(r"[^\W\d_]+", text.lower()))
    return len(words & TURKISH_WORDS) >= 2


def _decimal_commas(text, turkish=False):
    """
    `text` with each separator between digits read as what it must be (F2b).

    A comma: a decimal point where one, two, or four and more digits follow
    it ("1,5", "0,25"); GROUPING where exactly three follow ("1,500"), which a
    number read from the request then refuses. Thrown away, "1,5 bar" was 15
    bar.

    A dot: a decimal point - except that two or more groups of exactly three
    ("1.234.567") are grouping in any language, and, in a paragraph read as
    Turkish, one group of three after a digit that is not a leading zero
    ("2.500 kW") is too: in Turkish that is two thousand five hundred. Both
    become GROUPING and are refused; "0.500" and "2.718" stay decimals.
    """
    text = str(text)
    groups = r"(?<![\d.,])([1-9]\d{0,2})((?:\.\d{3}){%s})(?![\d.,]\d|\d)"
    text = re.sub(groups % "2,",
                  lambda m: m.group(1) + m.group(2).replace(".", GROUPING), text)
    if turkish:
        text = re.sub(groups % "1",
                      lambda m: m.group(1) + m.group(2).replace(".", GROUPING),
                      text)
    return re.sub(r"(?<=\d),(\d+)",
                  lambda m: (GROUPING if len(m.group(1)) == 3 else ".")
                  + m.group(1), text)


def ambiguous_number(quote, description):
    """
    The number of `quote` that cannot be read one way here, or "": a comma
    or a dot that groups or divides depending on the language ("1,500";
    "2.500" in Turkish; "1.234.567" anywhere). Neither reading is applied -
    not the app's, not the model's (Gate, on the grouping dot).
    """
    marked = _decimal_commas(quote, reads_as_turkish(description))
    if GROUPING not in marked:
        return ""
    found = re.search(r"\d+(?:[.,]\d{3})+", str(quote))
    return found.group(0) if found else ""


def thousand_apart(quote, model_value, words_value):
    """The d.ddd number of `quote` ("3.200") when the model's value and the
    words' reading are a thousand apart, or "" (after the held-out, D): the
    dot then groups for one reader and divides for the other, whatever
    language the paragraph was taken for - "Sogutucu 3.200 W", typed without
    its letters, read as English, was overridden to 3.2 W."""
    if model_value is None or words_value is None:
        return ""
    found = re.search(r"(?<![\d.,])\d{1,3}\.\d{3}(?![\d.,]?\d)", str(quote))
    if not found:
        return ""
    small, large = sorted((abs(float(model_value)), abs(float(words_value))))
    return found.group(0) if small > 0 and _close(large / small, 1000.0) else ""


def _two_ways(token, rest=""):
    """How to write an ambiguous number so it is not: whole, and - where it is
    one group - as a decimal with a comma."""
    whole = re.sub(r"[.,]", "", token)
    parts = re.split(r"[.,]", token)
    ways = [f'"{whole}{rest}"']
    if len(parts) == 2:
        ways.append(f'"{parts[0]},{parts[1].rstrip("0") or "0"}{rest}"')
    return " or ".join(ways)


def _number(value, default=None):
    """A number, out of a number, a numeric string, or '3.2 cm'."""
    if isinstance(value, bool):
        return default
    if isinstance(value, (int, float)):
        return float(value) if math.isfinite(value) else default
    if not isinstance(value, str):
        return default
    # A model's own string: a decimal comma is a point, and a three-digit
    # group after a comma is read as thousands, as it always was here.
    match = re.search(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?",
                      _decimal_commas(value).replace(GROUPING, ""))
    if not match:
        return default
    try:
        number = float(match.group(0))
    except ValueError:
        return default
    # `float("1e999")` is `inf`, and `inf` parses, compares and stores like any
    # other number - it would reach the Study as a load or a run length and
    # only surface as a solver that never converges. The numeric branch above
    # already refuses it; the text branch has to as well.
    return number if math.isfinite(number) else default


def duration_seconds(value, default=None):
    """
    Seconds, from anything a person or a model would write.

    `31536000`, `"1 year"`, `"18 months"`, `"30 d"` all mean what they look
    like. A bare number is already seconds - that is what the schema asks for -
    so a unit is only consulted when one is actually written.
    """
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value) if math.isfinite(value) else default
    if not isinstance(value, str):
        return default
    amount = _number(value)
    if amount is None:
        return default
    for token in re.findall(r"[^\W\d_]+", value.lower()):
        if token in DURATIONS:
            return amount * DURATIONS[token]
        for unit, seconds in DURATIONS_TR:       # "40 yıl", "2 saat" (F7)
            if re.fullmatch(unit, token):
                return amount * seconds
    return amount


# Turkish (F7). A number word is read only before a Turkish unit, so English
# "on" is never ten. A unit takes the suffixes Turkish puts on it - "10
# dakikada", "30 saniye sonra", "kırk yıl boyunca"; "ay" (month) only bare or
# with its own few, since it begins other words.
NUMBER_WORDS_TR = {
    "bir": 1, "iki": 2, "üç": 3, "dört": 4, "beş": 5, "altı": 6, "yedi": 7,
    "sekiz": 8, "dokuz": 9, "on": 10, "yirmi": 20, "otuz": 30, "kırk": 40,
    "elli": 50, "altmış": 60, "yetmiş": 70, "seksen": 80, "doksan": 90,
    "yüz": 100,
}
DURATIONS_TR = (
    (r"saniye\w*|sn", 1.0), (r"dakika\w*|dk", 60.0), (r"saat\w*", 3600.0),
    (r"gün\w*|gun\w*", 86400.0), (r"hafta\w*", 604800.0),
    (r"ay(?:da|dır|lık|lar\w*)?", 2629800.0), (r"yıl\w*|yil\w*", 31557600.0),
)


def _words_amount(words, table, hundred):
    """A number said in words - "forty", "yirmi beş", "iki yüz" - or None."""
    values = [table.get(word) for word in words]
    if any(value is None for value in values):
        return None
    if hundred in words:
        before = words.index(hundred)
        amount = sum(values[:before]) * 100 if before else 100
        return float(amount + sum(values[before + 1:]))
    return float(sum(values))


def duration_in_request(note, description):
    """A duration quoted from the request, including simple number words, in
    English or Turkish."""
    if not note or not quoted_in(note, description):
        return None
    lowered = _decimal_commas(note.replace("İ", "i").replace("I", "ı")
                              if re.search(r"[çğıöşüİ]", note, re.IGNORECASE)
                              else note,
                              reads_as_turkish(description)
                              ).lower().replace("-", " ")
    number = r"(?<![\d." + GROUPING + r"])[-+]?\d*\.?\d+(?:e[-+]?\d+)?"

    number_words = "|".join(sorted(NUMBER_WORDS, key=len, reverse=True))
    match = re.search(
        r"(" + number + r"|\b(?:" + number_words
        + r")(?:\s+(?:" + number_words + r"))?)\s*"
        r"(seconds?|secs?|s|minutes?|mins?|hours?|hrs?|h|days?|d|weeks?|w|"
        r"months?|mo|years?|yrs?|y)\b", lowered)
    if match:
        raw = match.group(1).strip()
        amount = _number(raw)
        if amount is None:
            amount = _words_amount(raw.split(), NUMBER_WORDS, "hundred")
        if amount is None:
            return None
        unit = match.group(2)
        return amount * DURATIONS.get(unit, DURATIONS.get(unit.rstrip("s"), 1.0))

    words_tr = "|".join(sorted(NUMBER_WORDS_TR, key=len, reverse=True))
    for unit, seconds in DURATIONS_TR:
        match = re.search(
            r"(" + number + r"|(?<!\w)(?:" + words_tr + r")(?:\s+(?:"
            + words_tr + r"))*)\s*(?:" + unit + r")(?!\w)", lowered)
        if not match:
            continue
        raw = match.group(1).strip()
        amount = _number(raw)
        if amount is None:
            amount = _words_amount(raw.split(), NUMBER_WORDS_TR, "yüz")
        if amount is not None:
            return amount * seconds
    return _fraction_duration(lowered, number, number_words, words_tr)


_EN_UNIT = r"(seconds?|minutes?|hours?|days?|weeks?|months?|years?)"


def _en_seconds(unit):
    return DURATIONS.get(unit, DURATIONS.get(unit.rstrip("s"), 1.0))


def _tr_seconds(unit):
    for pattern, seconds in DURATIONS_TR:
        if re.fullmatch(pattern, unit):
            return seconds
    return None


def _fraction_duration(lowered, number, number_words, words_tr):
    """The article and fraction forms (after held-out 2): "an hour", "a
    minute", "half an hour", "a quarter of an hour", "three quarters of an
    hour", "an hour and a half", "two and a half hours"; Turkish "yarım
    saat", "çeyrek saat", "iki buçuk saat". Longer forms first, so "an hour"
    inside "a quarter of an hour" is not read alone."""
    match = re.search(r"\b(a|one|three)\s+quarters?\s+of\s+an?\s+" + _EN_UNIT
                      + r"\b", lowered)
    if match:
        return (0.75 if match.group(1) == "three" else 0.25) \
            * _en_seconds(match.group(2))
    match = re.search(r"\bhalf\s+an?\s+" + _EN_UNIT + r"\b", lowered)
    if match:
        return 0.5 * _en_seconds(match.group(1))
    match = re.search(r"\b(?:an?|one)\s+" + _EN_UNIT + r"\s+and\s+a\s+half\b",
                      lowered)
    if match:
        return 1.5 * _en_seconds(match.group(1))
    match = re.search(r"(" + number + r"|\b(?:" + number_words + r"))\s+and\s+a"
                      r"\s+half\s+" + _EN_UNIT + r"\b", lowered)
    if match:
        amount = _number(match.group(1))
        if amount is None:
            amount = _words_amount(match.group(1).split(), NUMBER_WORDS, "hundred")
        if amount is not None:
            return (amount + 0.5) * _en_seconds(match.group(2))
    units_tr = "|".join(unit for unit, _s in DURATIONS_TR)
    match = re.search(r"(?<!\w)(yarım|çeyrek)\s+(" + units_tr + r")(?!\w)", lowered)
    if match and _tr_seconds(match.group(2)):
        return (0.5 if match.group(1) == "yarım" else 0.25) \
            * _tr_seconds(match.group(2))
    match = re.search(r"(" + number + r"|(?<!\w)(?:" + words_tr + r")(?:\s+(?:"
                      + words_tr + r"))*)\s+buçuk\s+(" + units_tr + r")(?!\w)",
                      lowered)
    if match and _tr_seconds(match.group(2)):
        amount = _number(match.group(1))
        if amount is None:
            amount = _words_amount(match.group(1).split(), NUMBER_WORDS_TR, "yüz")
        if amount is not None:
            return (amount + 0.5) * _tr_seconds(match.group(2))
    # Not "a second": that is "another" as often as a duration.
    match = re.search(r"\ban?\s+(minutes?|hours?|days?|weeks?|months?|years?)\b",
                      lowered)
    if match:
        return _en_seconds(match.group(1))
    return None


def _squash(text):
    """
    A name reduced to what identifies it, for comparing *names*.

    Punctuation-blind on purpose: `n/cm^2/s` and `n cm2 s` are one unit, and
    `Wall (tube)` is still `Wall`. Never use it to decide whether a quote is
    really in the request - it throws away the decimal point and the minus
    sign, which is exactly the difference the quote is being checked for.
    """
    return re.sub(r"[^a-z0-9]", "", str(text or "").lower())


# Kept when checking a quote against the source: the characters that change
# what a number *is*. Whitespace and the punctuation around a phrase still go,
# so a quote survives being re-spaced or re-punctuated by the model.
_NUMERIC = set("0123456789.+-" + GROUPING)


_KEPT = re.compile(r"[a-z0-9.+\-" + GROUPING + "]")


def _normalise_quote(text, turkish=False):
    # A decimal comma is kept as the point it is - "1,5" and "1.5" are one
    # number, and neither is "15" (F2b) - and a grouping comma as itself.
    return "".join(_KEPT.findall(_decimal_commas(text or "", turkish).lower()))


def _mid_number(raw, places, at, needle):
    """Whether `needle`, found at `at` in the squashed text, begins inside a
    number of `raw` (the text the squash reads; `places[i]` is where the
    squashed text's i-th character stands in it).

    A character that is part of a number just before a needle that begins with
    one means it does - "5 bar" in "15 bar", "-5 bar", "1.5 bar" - except a
    full stop that ends a sentence: in the raw text followed by whitespace,
    and after a character that is no digit and no whitespace, read before the
    first of a run of stops ("80 C. 30 minutes", "It ends... 5 bar", not
    ".5 bar", "step 1. 5 bar", "3 . 5 bar" or "1... 5 bar"; core finding F-2,
    R-167). And an exponent is part of its
    number: nothing begins at an "e" that follows a digit or a stop and is
    followed by digits, at a sign between the two, or right after either
    ("5 Pa" and "e5 Pa" in "1.02e5 Pa", "-5 Pa" in "1.02e-5 Pa"; F-6). Read
    with no space taken out, so "30e 5 dakika" holds "5 dakika".
    """
    here = places[at]
    digits = "0123456789"
    if needle[0] == "e":
        e = here
    elif needle[0] in "+-":
        e = here - 1
    elif needle[0] in digits:
        e = here - 2 if raw[here - 1:here] in ("+", "-") else here - 1
    else:
        e = 0
    if e > 0 and raw[e - 1] in digits + "." and re.match(r"e[+-]?[0-9]", raw[e:]):
        return True
    before = raw[places[at - 1]] if at else ""
    if needle[0] not in _NUMERIC or not before or before not in _NUMERIC:
        return False
    stop = first = places[at - 1]
    while first > 0 and raw[first - 1] == ".":
        first -= 1
    return not (before == "." and raw[stop + 1:stop + 2].isspace()
                and first > 0 and raw[first - 1] not in digits
                and not raw[first - 1].isspace())


def quoted_in(quote, source):
    """
    Whether `quote` really appears in `source`, as the number it claims.

    Substring matching on a punctuation-stripped string is not enough, and the
    failure is silent and expensive: `1.5 bar` and `15 bar` reduce to the same
    thing once the decimal point is gone, so a misread quote passes the check
    that exists to catch misreads and its number then *overrides* the model's.
    Ten times the pressure, reported as a correction.

    So the decimal point and sign are kept, and a match must not begin or end
    in the middle of a number: `5 bar` is a substring of `-5 bar` and of
    `15 bar` character by character, and is neither of them. Where a number
    begins is read in the text with its spaces (`_mid_number`).
    """
    if not quote:
        return False
    turkish = reads_as_turkish(source)
    needle = _normalise_quote(quote, turkish)
    # The squashed text, and where each of its characters stood: a space
    # thrown away still says where a number began. On the lowered text, whose
    # length lower() can change (a dotted capital I).
    raw = _decimal_commas(source or "", turkish).lower()
    places = [found.start() for found in _KEPT.finditer(raw)]
    hay = "".join(raw[place] for place in places)
    if not needle or needle not in hay:
        return False
    start = 0
    while True:
        at = hay.find(needle, start)
        if at < 0:
            return False
        after = hay[at + len(needle)] if at + len(needle) < len(hay) else ""
        head_ok = not _mid_number(raw, places, at, needle)
        tail_ok = not (needle[-1] in _NUMERIC and after in _NUMERIC and after)
        # A full stop that ends a sentence closes the number before it (M1,
        # from main: "The multiplication factor is 1.02." never held "factor
        # is 1.02"). Spaces are gone here, so: a full stop after a digit and
        # before a letter or the end closes it; before a digit, a sign, a
        # grouping mark, another stop or an exponent, the number goes on.
        if not tail_ok and after == "." and needle[-1].isdigit():
            rest = hay[at + len(needle) + 1:]
            tail_ok = (not rest or (rest[0] not in _NUMERIC
                                    and not re.match(r"e[-+]?\d", rest)))
        if head_ok and tail_ok:
            return True
        start = at + 1


def _close(a, b):
    if a == b:
        return True
    scale = max(abs(a), abs(b))
    return scale > 0 and abs(a - b) / scale < 1e-6


def stated_in_request(entry, note, description):
    """
    The number the request itself states for this load, if it states one.

    A load's `note` is the words the model says it read the number out of, and
    those words can be checked: they are either in the request or they are not.
    When they are, and the request writes the number in the very unit the
    catalog asks for, there is nothing left to interpret - so a value that
    disagrees is the model having misread its own quote, and the quote wins.

    Deliberately narrow. "155 bar" against a load measured in Pa is a
    conversion, and a conversion is exactly the case where the model may be
    right and this check would be wrong, so the unit must match exactly or
    nothing happens at all.
    """
    if not note or not entry or not entry.unit:
        return None
    if not quoted_in(note, description):
        return None                     # not really a quote; nothing to check
    unit = _squash(entry.unit)
    if not unit:
        return None
    for match in re.finditer(
            r"([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)\s*([A-Za-z0-9/^.\-]*)", note):
        if _squash(match.group(2)) == unit:
            try:
                return float(match.group(1))
            except ValueError:
                continue
    return None


def _unit_pattern(unit):
    # The caret is optional, so `n/cm^2/s` and `n/cm2/s` are one alias. It has
    # to stay escaped: a bare `^` is a start-of-string anchor and would make
    # every alias containing one impossible to match.
    escaped = re.escape(unit).replace(r"\^", r"\^?")
    # Never the tail of a longer number: not "500 W" out of "1,500 W" (F2b).
    return (r"(?<![\d." + GROUPING + r"])"
            r"([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)\s*" + escaped
            + r"(?![A-Za-z0-9/^])")


def stated_load_value(load_id, note, description):
    """
    A load value quoted by the user, converted to the catalog unit.

    Case-sensitive first, because in SI the case is the prefix: `mW` and `MW`
    are a factor of 1e9 apart, and folding them together turned five
    milliwatts into five megawatts with no complaint. A case-blind match is
    still tried afterwards, since people do write `155 bar` as `155 BAR` - but
    only when the folded spelling belongs to one alias. Where two aliases of
    the same load fold together the reading is genuinely ambiguous, and the
    answer is to refuse: the caller then treats the load as unevidenced and
    drops it, which is recoverable, where a wrong factor is not.
    """
    if not note or not quoted_in(note, description):
        return None
    return _value_in_units(LOAD_UNITS.get(load_id, ()), note,
                           reads_as_turkish(description))


def _value_in_units(aliases, note, turkish=False):
    """The number in `note` converted by the first of `aliases` written there
    - as written first, then case-blind only where one alias folds to it -
    or None. Shared by loads and method settings (F1b); a number of the note
    that groups (F2b, either separator) is never read."""
    note = _decimal_commas(note, turkish)
    # Longer aliases first prevents `A` from matching the tail of `mA` and Pa.
    ordered = sorted(aliases, key=lambda pair: -len(pair[0]))

    for unit, factor in ordered:
        match = re.search(_unit_pattern(unit), note)
        if match:
            try:
                return float(match.group(1)) * factor
            except ValueError:
                pass

    for unit, factor in ordered:
        match = re.search(_unit_pattern(unit), note, re.IGNORECASE)
        if not match:
            continue
        rival = {round(other_factor, 12) for other, other_factor in aliases
                 if other.lower() == unit.lower()}
        if len(rival) > 1:
            return None            # `mW` or `MW`? the text does not say
        written = match.group(0)
        folds = {round(other_factor, 12) for other, other_factor in aliases
                 if re.search(_unit_pattern(other), written, re.IGNORECASE)}
        if len(folds) > 1:
            return None
        # A leading letter whose other case is also an SI prefix is a
        # different unit, listed here or not: `Mm` is not `mm`, `MBAR` not
        # `mbar`. Folding it would be the very error case-blind matching made.
        symbol = written[match.end(1) - match.start(0):].strip()
        if (symbol and symbol[0] != unit[0]
                and {symbol[0], unit[0]} in ({"m", "M"}, {"p", "P"})):
            return None
        try:
            return float(match.group(1)) * factor
        except ValueError:
            pass
    return None


def load_has_evidence(load_id, note, description):
    """Whether the request actually states or plainly names this condition."""
    if stated_load_value(load_id, note, description) is not None:
        return True
    if not note or not quoted_in(note, description):
        return False
    lowered = note.lower()
    if load_id == "ambient_pressure":
        return any(word in lowered for word in
                   ("ambient", "atmosphere", "atmospheric", "vacuum"))
    return False


# The number a word itself means (L1's class): "vacuum" is no pressure, "an
# atmosphere" one atmosphere. "ambient" names the condition and no number.
WORD_LOADS = {"ambient_pressure": (("vacuum", 0.0), ("atmospher", 101325.0))}


def word_load_value(load_id, note):
    """The number `note`'s word means for this load, or None: one meaning
    only - a note naming two ("vacuum ... atmospheric") means neither."""
    lowered = (note or "").lower()
    meant = {value for word, value in WORD_LOADS.get(load_id, ())
             if word in lowered}
    return meant.pop() if len(meant) == 1 else None


def stated_samples(description):
    """The sample counts the paragraph writes as such - "200 samples", "200
    örnek" - and nothing else: a 100 written for a heater is no count (L1's
    class, site 13)."""
    return [float(m.group(1)) for m in re.finditer(
        r"(?<![\d.,])(\d+)\s*(?:samples?|örnek|numune)(?!\w)",
        description or "", re.IGNORECASE)]


def stated_param_value(param, quote, description):
    """A numeric method setting converted from its exact source quote."""
    if (not quote or not quoted_in(quote, description)
            or param.kind not in ("float", "int")):
        return None
    turkish = reads_as_turkish(description)
    if param.unit == "K":
        match = re.search(_TEMPERATURE, _decimal_commas(quote, turkish),
                          re.IGNORECASE)
        if match:
            value = float(match.group(1))
            return value + 273.15 if match.group(2).lower() == "c" else value
    target = PARAM_TARGETS.get(param.unit)
    if target:
        group, target_scale = target
        value = _value_in_units(PARAM_UNIT_GROUPS[group], quote, turkish)
        if value is not None:
            return value / target_scale
    if not param.unit:
        # A bare number only, the quote's one (L1's class): "the 5 kW wall
        # heater trips" set a trip's limit, which has no unit, to 5 (J06).
        bare = bare_numbers_in_quote(quote)
        return bare[0] if len(bare) == 1 else None
    if param.unit != "K" and not target:
        # A unit no table here converts (L1's class): read only as written in
        # that very unit, as a load's is (stated_in_request). It was kept with
        # a "Check" line whatever number its quote held.
        written = values_in_own_unit(param.unit, quote, description)
        return written[0] if written else None
    return None


def values_in_own_unit(unit, quote, description):
    """Every different number `quote` writes followed by exactly `unit`,
    matched whole and converted by nothing (as stated_in_request reads a
    load's) - for a unit no table here converts (L1's class)."""
    want = _squash(unit)
    if not want or not quote:
        return []
    text = _decimal_commas(quote, reads_as_turkish(description))
    found = []
    for match in re.finditer(r"(?<![\d." + GROUPING + r"])"
                             r"([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)\s*"
                             r"([A-Za-z0-9/^.\-]*)", text):
        if _squash(match.group(2)) != want:
            continue
        value = float(match.group(1))
        if not any(_close(value, seen) for seen in found):
            found.append(value)
    return found


def bare_numbers_in_quote(quote):
    """The different numbers `quote` writes with no unit and that are no time:
    what a question about a quantity with no unit can be answered by (L1)."""
    found = []
    for phrase, kind in stated_numbers(quote):
        value = _number(phrase)
        if (kind == "measure" and value is not None
                and re.fullmatch(r"[-+]?[\d.,]+(?:[eE][-+]?\d+)?", phrase.strip())
                and not any(_close(value, seen) for seen in found)):
            found.append(value)
    return found


class _AsSetting:
    """A question's quantity read as a numeric setting in its unit."""
    kind = "float"

    def __init__(self, unit):
        self.unit = unit


def not_converted(unit, quote):
    """What `quote` does state, for a unit no table here converts (M2):
    "5 kW/m3, which is not converted to W/m3 ..." - or "" where `unit` is
    one the tables convert, or the quote writes no number with a unit."""
    if not unit or unit == "K" or unit in PARAM_TARGETS:
        return ""
    written = [phrase for phrase, _kind in stated_numbers(quote)
               if not re.fullmatch(r"[-+]?[\d.,]+(?:[eE][-+]?\d+)?",
                                   phrase.strip())]
    if not written:
        return ""
    return (f"{', '.join(written)}, which {'is' if len(written) == 1 else 'are'}"
            f" not converted to {unit} (only a number written in {unit} "
            "itself is read)")


def stated_answer_value(hole, value, quote, description):
    """
    (the value, "") where `quote` states `value` for the question `hole`, or
    (None, why) - L1: "after 10 seconds" answered "What sets the temperature
    in Wall?" with 42, and with 10, because the quote held some digit.

    By a method setting's rule (stated_param_value, param_values_in_quote): a
    number written in a unit that fits the question's quantity, converted to
    it, and the only such number of the quote. A bare number with no unit
    does not say what it measures, so it answers only a quantity that has no
    unit - and then it must be the quote's only bare number. Equal to the
    model's value, or nothing: the quote's own number is not put in its place
    (an answer is not a correction; the question stays asked).
    """
    if not quote or not quoted_in(quote, description):
        return None, "it is not backed by a quote from your description"
    token = ambiguous_number(quote, description)
    if token:
        return None, f'{token} in "{quote}" can be read two ways'
    entry = g4catalog.quantity(hole.quantity)
    unit = entry.unit if entry else ""
    if unit:
        param = _AsSetting(unit)
        several = param_values_in_quote(param, quote, description)
        if not several and unit != "K" and unit not in PARAM_TARGETS:
            several = values_in_own_unit(unit, quote, description)
        if len(several) > 1:
            return None, (f'"{quote}" holds {len(several)} different numbers '
                          f"in {unit} and does not say which answers it")
        stated = stated_param_value(param, quote, description)
        if stated is None:
            shown = not_converted(unit, quote)
            return None, (f'"{quote}" states {shown}' if shown else
                          f'"{quote}" states no number in {unit}, the unit of '
                          f"{hole.quantity}")
    else:
        bare = bare_numbers_in_quote(quote)
        if len(bare) > 1:
            return None, (f'"{quote}" holds {len(bare)} different numbers and '
                          "does not say which answers it")
        if not bare:
            return None, (f'"{quote}" states no bare number, and '
                          f"{hole.quantity} has no unit")
        stated = bare[0]
    if not _close(stated, value):
        return None, (f'"{quote}" states {stated:g}'
                      + (f" {unit}" if unit else "") + f", not {value:g}")
    return stated, ""


_TEMPERATURE = (r"(?<![\d." + GROUPING + r"])"
                r"([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)\s*(?:°\s*)?([CK])\b")


def param_values_in_quote(param, quote, description):
    """
    Every different number `quote` writes in `param`'s unit, converted to it
    (N5). A quote that holds two of them cannot say which is this setting:
    "the hot face is held at 310 K and the cold face at 300 K", quoted for
    both faces, made both 310 K. A setting with no unit is not looked at:
    any number then is in its unit, and its own quote is read as before.
    """
    if not param.unit or not quote:
        return []
    text = _decimal_commas(quote, reads_as_turkish(description))
    found = []
    if param.unit == "K":
        for match in re.finditer(_TEMPERATURE, text, re.IGNORECASE):
            value = float(match.group(1))
            found.append(value + 273.15 if match.group(2).lower() == "c"
                         else value)
    elif param.unit in PARAM_TARGETS:
        group, target_scale = PARAM_TARGETS[param.unit]
        taken = []
        for unit, factor in sorted(PARAM_UNIT_GROUPS[group],
                                   key=lambda pair: -len(pair[0])):
            for match in re.finditer(_unit_pattern(unit), text):
                if any(match.start() < end and start < match.end()
                       for start, end in taken):
                    continue
                taken.append(match.span())
                found.append(float(match.group(1)) * factor / target_scale)
    distinct = []
    for value in found:
        if not any(value == seen or _close(value, seen) for seen in distinct):
            distinct.append(value)
    return distinct


def _bodies_given(where):
    """The body names a goal or a load was given: a list as it is, and one
    name written as text read as that one name, not as its letters (F5)."""
    if isinstance(where, str):
        return [where] if where.strip() else []
    if isinstance(where, list):
        return where
    return []


def _snap(value, allowed, cutoff=0.72):
    """
    The nearest legal id, or "".

    Exact first, then case-insensitive, then a punctuation-blind compare, then
    difflib. The order matters: `temperature` should never be rescued into
    `temperature_rise` by a fuzzy match when it is legal as it stands.
    """
    if not value:
        return ""
    text = str(value).strip()
    if text in allowed:
        return text
    lowered = {a.lower(): a for a in allowed}
    if text.lower() in lowered:
        return lowered[text.lower()]

    # A name quoted back with the gloss it was shown with still attached:
    # `Wall (tube)`, `dose_rate [Gy/s]`, `temperature - how hot it is`. The
    # gloss is this module's own formatting coming home, so stripping it is
    # reading the answer that was given rather than guessing at a different one.
    trimmed = re.split(r"\s*[(\[]|\s+-\s+", text, 1)[0].strip().strip('"\'')
    if trimmed and trimmed.lower() in lowered:
        return lowered[trimmed.lower()]

    squashed = re.sub(r"[^a-z0-9]", "", trimmed.lower() or text.lower())
    for a in allowed:
        if re.sub(r"[^a-z0-9]", "", a.lower()) == squashed:
            return a
    match = difflib.get_close_matches(text.lower(), list(lowered), n=1,
                                      cutoff=cutoff)
    return lowered[match[0]] if match else ""


# ===========================================================================
# The vocabulary the model is allowed to answer with
#
# Written out as text rather than handed over as a schema, because a small model
# follows a short list far better than it follows an enum with a hundred
# members - and because the help text is what makes `dbtt_shift` mean something
# to it. Everything here is generated from the catalog: adding a capability
# entry changes these lists with no edit here.
# ===========================================================================

def quantity_list():
    """
    Every quantity a goal may name, and what would have to run to get it.

    The provenance is the point of the second half. `power_output` reads like
    the obvious choice for "the power" in a reactor, and it is provided by
    exactly one thing: the wind-farm wake model, which applies to any body at
    all. Ask for it about a fuel pin and a Jensen wake lands in the study,
    resolved, compiled and wrong. Naming the owner beside the quantity is the
    only warning available at the moment of choosing, and it costs a clause.

    Asked through `providers_of`, never off `Capability.provides` directly.
    A backend merges what it reports into the capability when it registers,
    and registration is lazy - so reading the list too early describes a
    catalog that has not finished assembling itself. Done that way,
    `temperature_max` and `face_power` had no owner at all and `heat_flux`
    named only the radiative model rather than the conduction one that
    actually publishes it, which is worse than saying nothing.
    """
    lines = []
    for name, quantity in sorted(g4catalog.QUANTITIES.items()):
        if quantity.kind not in ("state", "derived", "source"):
            continue
        unit = f" [{quantity.unit}]" if quantity.unit else ""
        owners = []
        for cap, _method in g4catalog.providers_of(name):
            if cap.label not in owners:
                owners.append(cap.label)
        from_what = ""
        if owners:
            shown = ", ".join(owners[:2])
            if len(owners) > 2:
                shown += f", +{len(owners) - 2} more"
            from_what = f"  (computed by: {shown})"
        lines.append(f"  {name}{unit} - {quantity.help}{from_what}")
    return "\n".join(lines)


def criterion_list():
    return "\n".join(f"  {entry.id} - {entry.label} (on {entry.quantity})"
                     for entry in g4catalog.CRITERIA)


def study_type_list():
    return "\n".join(f"  {s.id} - {s.label}: {s.says}"
                     for s in g4catalog.STUDY_TYPES)


def rigor_list():
    return "\n".join(f"  {key} - {label}"
                     for key, label in g4catalog.RIGOR_LEVELS)


def load_list():
    return "\n".join(f"  {entry.id} - {entry.label} in {entry.unit or '-'}: "
                     f"{entry.question}" for entry in g4catalog.LOADS)


def body_list(spec):
    """
    The bodies the user has built, as the model needs to see them.

    Read-only, and the only thing this module ever asks of the geometry: a goal
    has to be able to name a body, and the model can only name one it has been
    shown. What each is made of is included because it is what makes the name
    mean something - "Wall" is a label, "Wall, solid, metal, 316 stainless" is a
    thing a question can be about.

    The name is quoted and comes first, and `body_names` repeats the bare list
    underneath, because a 7B given `Wall (tube) - Iron 70%` will happily answer
    `"Wall (tube)"`. That is not the model being stupid; it is a description
    formatted so that the name and its gloss are hard to tell apart. Two
    formats that cannot be confused costs nothing and removes the whole class.
    """
    lines = []
    view = g4catalog.SystemView(spec)
    by_name = {item.name: item for item in view.regions}
    for region in spec.region_list():
        volume = region.volume or {}
        fill = region.mixture.describe() if region.mixture else "nothing in it yet"
        facts = [volume.get("shape", "body"), fill,
                 f"starts at {region.temperature:g} K"]
        mother = volume.get("mother")
        if mother and mother != "World":
            facts.append(f"inside {mother}")
        item = by_name.get(region.name)
        if item is not None:
            summary = item.summary()
            if summary and summary != "empty":
                facts.append(summary)
            if item.touches:
                facts.append("touches " + ", ".join(item.touches[:6]))
        flags = []
        if getattr(region, "fixed_temperature", False):
            flags.append("fixed temperature")
        if not getattr(region, "chemistry", True):
            flags.append("chemistry off")
        if getattr(region, "damage", False):
            flags.append("damage on")
        if flags:
            facts.append(", ".join(flags))
        notes = _text(getattr(region, "notes", ""), 100)
        if notes:
            facts.append("role: " + notes)
        faces = body_faces(spec, region.name)
        if faces:
            facts.append("faces: " + ", ".join(faces))
        lines.append(f'  "{region.name}" - ' + "; ".join(facts))
    return "\n".join(lines) or "  (none - the model has no bodies yet)"


# The reductions a goal may name: g4reduce's own operators, read from it so
# the two cannot drift (stage 7). The probe is left out: it is a place in
# metres in the field's own frame, which a paragraph rarely states as one.
REDUCE_OPERATORS = tuple(op for op in g4reduce.OPERATORS if op != "probe")

REDUCE_HELP = {
    "max": "the largest value, and where it is",
    "min": "the smallest value, and where it is",
    "volume_mean": "the mean through the body's volume",
    "surface_mean": "the mean by area over its surface",
    "mean": "the mean by measure over whatever the field covers",
    "sum": "the total of an amount",
    "fraction_above": "the share of the body over a limit",
    "volume_above": "the volume of the body over a limit",
}


def reduce_list():
    """The `reduce` forms, as the model is shown them."""
    lines = []
    for op in REDUCE_OPERATORS:
        forms = [op]
        if op in ("max", "min", "surface_mean"):
            forms.append(f"{op}(FACE)")
        if op in g4reduce.OVER:
            forms = [f"{op}(NUMBER UNIT)", op]
        lines.append(f"  {' or '.join(forms)} - {REDUCE_HELP.get(op, op)}")
    return "\n".join(lines)


def body_faces(spec, name):
    """
    The faces a body has here, named as a goal names them: its shape's own
    (g4volmesh.face_names - x+ of a box, inner of a tube), a part's named
    faces, and each interface it is between (Lower|Upper). An instance has its
    description's faces.

    The volumes as written (g4placement.described): a face belongs to the
    shape a body is described by, and a repeated body's instances share it.
    An instance's description is looked up (g4placement.instance_table), never
    read off its name - stage 6b's rule, found at track L's merge.
    """
    import g4placement
    import g4volmesh
    config = getattr(spec, "config", None) or {}
    found = g4placement.instance_table(config).get(name)
    base = found[0].get("name") if found else name
    faces = []
    for volume in g4placement.described(config):
        if volume.get("name") in (name, base):
            faces.extend(g4volmesh.face_names(volume))
    for entry in config.get("interfaces", []) or []:
        if name in (entry.get("between") or ()) or base in (entry.get("between") or ()):
            faces.append(str(entry.get("name")))
    return list(dict.fromkeys(faces))


def body_names(spec):
    try:
        return [region.name for region in spec.region_list()]
    except Exception:
        return []


def _method_applies(cap, method, region, view):
    """Whether one method of one capability could run on one body."""
    if not g4catalog.applies(cap.applies_when, region, view):
        return False
    return (method.applies_when is None
            or g4catalog.applies(method.applies_when, region, view))


def applicable_bodies(quantity, spec):
    """
    Bodies where some method that provides this quantity could actually run.

    Method-aware, and that is the whole point. `temperature_max` is provided by
    exactly one method - the layered stack - which applies only to a body with
    a thermal profile to resolve. The capability it belongs to applies to
    everything, so a capability-level check says every body can answer "how hot
    does it get at its hottest", the resolver then finds no owner, and the study
    is unrunnable with one blocking question and no domains at all.

    Read through `providers_of`, which forces backend registration: what a
    method reports is merged in when it registers, so anything read off the
    catalog before that describes a list still being assembled.
    """
    providers = g4catalog.providers_of(quantity)
    if not providers:
        return None
    view = g4catalog.SystemView(spec)
    names = set()
    for region in view.regions:
        if any(_method_applies(cap, method, region, view)
               for cap, method in providers):
            names.add(region.name)
    return names


def obtainable_instead(quantity, names, spec):
    """
    What could be asked instead, where the wanted quantity cannot be had here.

    Only from the same capabilities - the physics the user's own words already
    pointed at - and only when exactly one candidate survives. "How hot does
    the wall get" wanting `temperature_max` on a body with no stack becomes
    `temperature`, because the applicable method of the same capability offers
    that and nothing else. Anything less clear-cut is left alone and reported.
    """
    providers = g4catalog.providers_of(quantity)
    if not providers:
        return ""
    view = g4catalog.SystemView(spec)
    wanted = [region for region in view.regions
              if not names or region.name in names]
    if not wanted:
        return ""
    caps = {cap.id: cap for cap, _method in providers}
    offered = None
    for region in wanted:
        here = set()
        for cap in caps.values():
            for method in cap.methods:
                if _method_applies(cap, method, region, view):
                    here.update(method.provides)
        here.discard(quantity)
        offered = here if offered is None else (offered & here)
    candidates = sorted(offered or ())
    return candidates[0] if len(candidates) == 1 else ""


# The units a criterion's number may be quoted in, written as the symbol is
# (case is the prefix), with their factor to the criterion's own unit.
#
# Kept apart from LOAD_UNITS and PARAM_UNIT_GROUPS because they are keyed by a
# criterion's unit; where they spell the same symbol the factors agree, and a
# check in tests/test_autofill_checks.py holds them to it. Every unit a
# catalogue criterion has is here; the criteria with no unit (10 of 16 when
# this was written: fatigue usage, CHF ratio, swelling, ...) are never
# confirmed by a quote - see limit_number_quoted.
LIMIT_UNITS = {
    "K": (("K", 1.0),),
    "Pa": (("Pa", 1.0), ("kPa", 1e3), ("MPa", 1e6), ("GPa", 1e9),
           ("bar", 1e5), ("mbar", 1e2)),
    "m": (("m", 1.0), ("cm", 1e-2), ("mm", 1e-3), ("um", 1e-6), ("µm", 1e-6)),
    "Sv/h": (("Sv/h", 1.0), ("mSv/h", 1e-3), ("uSv/h", 1e-6), ("µSv/h", 1e-6)),
}


def limit_number_quoted(criterion, description):
    """
    Whether the request itself states this criterion's number, in a unit of
    the criterion's own quantity (F11). Case-sensitive, because in SI the case
    is the prefix; a unitless criterion is never confirmed this way - a bare
    number cannot be told from any other in the paragraph.
    """
    if criterion is None or not criterion.unit:
        return False
    # Not through _value_in_units, which reads the first number a note
    # states: a limit is looked for among every number in the paragraph, so
    # each match is read here - case-sensitive only, never folded, since a
    # limit confirmed by a folded prefix is the error F1 was.
    description = _decimal_commas(description, reads_as_turkish(description))
    for unit, factor in sorted(LIMIT_UNITS.get(criterion.unit, ()),
                               key=lambda pair: -len(pair[0])):
        for match in re.finditer(_unit_pattern(unit), description):
            try:
                value = float(match.group(1)) * factor
            except ValueError:
                continue
            if _close(value, criterion.value):
                return True
    return False


# A limit the user states for a goal's quantity: a comparison and a number
# (N3). English puts the comparison first ("under 500 K", "less than 0.5");
# Turkish after ("500 K'nin altında"). A number with no unit counts only
# straight after the comparison, and only where no unit or duration follows
# it - "under 0.5 over forty years" is 0.5; "over 2 hours" is a duration.
#
# Which way the limit points (C3) is read from the comparison and a
# requirement in its clause, never guessed. A cap or a floor says it by itself
# ("at most", "at least"); "under" and "above" say a direction, which is the
# limit's only where the clause requires it ("keep ... under", "must stay
# above") - and turned round where it is denied ("may not go above", "must
# never drop below"). "A limit of" says no direction.
_CAP_EN = (r"at\s+most|no\s+more\s+than|not\s+more\s+than|no\s+higher\s+than|"
           r"no\s+greater\s+than|limited\s+to")
_FLOOR_EN = r"at\s+least|no\s+less\s+than|not\s+less\s+than|no\s+lower\s+than"
_DOWN_EN = r"under|below|beneath|less\s+than|lower\s+than"
_UP_EN = (r"above|over|more\s+than|greater\s+than|higher\s+than|beyond|"
          r"exceed(?:s|ing|ed)?")
_NAMED_EN = r"limit\s+of"
_COMPARE_EN = ("(?:" + "|".join((_CAP_EN, _FLOOR_EN, _DOWN_EN, _UP_EN,
                                 _NAMED_EN)) + ")")
_DOWN_TR = r"alt[ıi]nda|alt[ıi]na"
_UP_TR = r"üstünde|üzerinde|üzerine|üstüne|ustunde|uzerinde|uzerine|ustune"
_CAP_TR = (r"aşmamalı|aşmasın|asmamali|asmasin|geçmemeli|geçmesin|gecmemeli|"
           r"gecmesin")
_COMPARE_TR = "(?:" + "|".join((_DOWN_TR, _UP_TR, _CAP_TR)) + r")\w*"
_NUMBER = (r"(?<![\d." + GROUPING + r"])"
           r"([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)(?![\d" + GROUPING + r"])")
# A clause's requirement: what it must do ("pos"), or a modal that denies it
# ("neg": must not, may not, cannot, never let). Matched as one scan, the
# denial first, so "must not" is one cue and not "must" (C3 review 1, Y1).
_CUE_EN = re.compile(
    r"(?P<neg>\b(?:may|might|can|could|will|would|must|should|shall)\s+"
    r"(?:not|never)\b|\b(?:cannot|mustn't|shouldn't|shan't|can't|won't|"
    r"wouldn't)(?!\w)|\b(?:never|do\s+not|don't)\s+let\b)"
    r"|(?P<pos>\b(?:keep|keeps|kept|keeping|stay|stays|stayed|staying|remain|"
    r"remains|remained|remaining|must|should|shall|has\s+to|have\s+to|"
    r"needs?\s+to|ought\s+to|required\s+to)\b)", re.IGNORECASE)
# A negation turns the direction only where it is the requirement's own (the
# last cue before the comparison is a "neg" one) or stands directly before the
# motion or the comparison ("not go above", "never drop below", "not exceed",
# "keep ... from going above"). Any other negation in the clause ("the part
# that is not insulated must stay below") leaves the sense not stated, named -
# never a turned sense (Reviewer's Y1: it was drafted not_below, and a wall at
# 500 K passed "must stay below 400 K"). "Not only" is no negation.
# A negation by the subject or an adverbial - "no part", "nothing", "none",
# "neither", "nor", "nobody", "nowhere", "at no point", "under no
# circumstances" - is never placed: the sense is not stated, named (Reviewer's
# Y5: "No part of the wall should exceed 400 K" read not_below 400 K). "No
# more / less / higher / lower / greater than" is a cap or a floor, not one.
_NEGATION_EN = re.compile(
    r"\b(?:not|never|cannot|nothing|none|neither|nor|nobody|nowhere)\b|n't\b"
    r"|\bno\b(?!\s+(?:more|less|higher|lower|greater|fewer)\s+than\b)",
    re.IGNORECASE)
_DENY_RIGHT_BEFORE = re.compile(
    r"(?:\b(?:not|never|cannot)|n't)\s+(?:\w+\s+)?$"
    r"|\bkeep\w*\b.*\bfrom\s+(?:\w+\s+)?$", re.IGNORECASE)
NEGATION_UNPLACED = ("the sense is not stated: the clause holds a negation the "
                     "rule cannot place")
# A clause that asks how long, how much or what measures by the number,
# whatever verb it has: "how long the open face stays above 400 K" asks a time
# over a level (held-out 2, J21), and requires nothing. "Which / where / when"
# ask only at a sentence's start or with a "?": after a comma or a noun they
# begin a relative clause ("The wall, which is not cooled, ...", "the wall
# where it meets the pipe") - Reviewer's Y3.
_ASKS_ALWAYS = re.compile(r"\b(?:how\s+(?:long|much|many|far|often)|what)\b"
                          r"|\b(?:ne\s+kadar|ne\s+zaman|ne\s+süre|kaç|hangi|"
                          r"nerede)", re.IGNORECASE)
_ASKS_RELATIVE = re.compile(r"\b(?:which|where|when)\b", re.IGNORECASE)


def _asks_before(text, at):
    """Whether the words of `text` before `at`, back to the last semicolon,
    colon or dash, ask rather than require."""
    start = 0
    for match in re.finditer(r"[;:]\s*|\s[-–—]\s", text[:at]):
        start = match.end()
    part = text[start:at]
    if _ASKS_ALWAYS.search(part):
        return True
    relative = _ASKS_RELATIVE.search(part)
    if not relative:
        return False
    if text.rstrip().endswith("?"):
        return True
    if re.fullmatch(r"\s*(?:(?:and|or|but|so)\s+)?",
                    part[:relative.start()]) is None:
        return False
    # "When the pump stops, the wall must stay below 400 K": a when / where /
    # which clause closed by a comma before a clause that holds a modal is a
    # condition on the requirement it introduces, not a question (Reviewer's
    # Y6). The modal is looked for in the whole sentence after the comma.
    comma = part.find(",", relative.end())
    return not (comma >= 0 and _MODAL_EN.search(text[start + comma + 1:]))


_MODAL_EN = re.compile(r"\b(?:must|should|shall|may|might|can|cannot|could|will|"
                       r"would|has\s+to|have\s+to|needs?\s+to|ought\s+to)\b"
                       r"|n't\b", re.IGNORECASE)
# A Turkish requirement is the verb after the comparison: "-malı/-meli" (must)
# and the stems "kal" (stay) and "tut" (keep); "-mamalı/-memeli/-masın/-mesin"
# denies it ("üzerine çıkmamalı", "altına düşmemeli").
_DENY_TR = re.compile(r"\w*(?:mamal[ıi]|memeli|mas[ıi]n|mesin)\w*$", re.IGNORECASE)
_REQUIRE_TR = re.compile(r"(?:\w*(?:mal[ıi]|meli)\w*|(?:kal|tut)\w*)$",
                         re.IGNORECASE)
# The units a limit is written in that no table here converts into the
# quantity's catalogue unit - named, never read (°C is an offset, not a factor).
_NOT_CONVERTED = {
    # º (U+00BA, the ordinal sign) is what Turkish and Spanish keyboards and
    # many pasted texts give for a degree (Reviewer's Y4).
    "K": (r"°\s?C", r"°\s?F", r"º\s?C", r"º\s?F", "℃", "℉",
          r"deg(?:rees?)?\s*C(?:elsius)?",
          r"deg(?:rees?)?\s*F(?:ahrenheit)?", "Celsius", "Fahrenheit"),
    "Pa": ("psi", "ksi", "atm", "Torr", "torr", "mmHg"),
    "m": (r"inch(?:es)?", "ft", "feet", "foot"),
    "Sv/h": ("rem/h", "mrem/h"),
    "": ("%",),
}
LIMIT_SENSE_WORDS = {"not_above": "not above", "not_below": "not below"}


def _unit_words():
    words = set(DURATIONS) | {"%", "°"}
    for table in (LOAD_UNITS.values(), PARAM_UNIT_GROUPS.values(),
                  LIMIT_UNITS.values()):
        for aliases in table:
            words.update(alias for alias, _f in aliases)
    return sorted(words, key=len, reverse=True)


def _clause_start(text, at):
    """Where the clause holding position `at` begins: after the last comma,
    semicolon, colon or dash before it - a requirement or a denial in another
    clause says nothing of this comparison."""
    cut = 0
    for match in re.finditer(r"[,;:]\s*|\s[-–—]\s", text[:at]):
        cut = match.end()
    return cut


def _comparison_kind(words):
    """"cap", "floor", "down", "up", or None for words that state no
    direction ("limit of")."""
    words = re.sub(r"\s+", " ", words.strip().lower())
    for kind, pattern in (("cap", _CAP_EN), ("floor", _FLOOR_EN),
                          ("down", _DOWN_EN), ("up", _UP_EN),
                          ("cap", _CAP_TR + r"\w*"), ("down", r"(?:" + _DOWN_TR
                                                      + r")\w*"),
                          ("up", r"(?:" + _UP_TR + r")\w*")):
        if re.fullmatch(pattern, words, re.IGNORECASE):
            return kind
    return None


def _limit_sense(kind, required, denied):
    """The sense a comparison of `kind` states: a cap or a floor by itself; a
    direction only where its clause requires it, turned round where the
    requirement is denied ("may not go above" is a cap)."""
    if kind == "cap":
        return "not_above"
    if kind == "floor":
        return "not_below"
    if kind is None or not required:
        return None
    return "not_above" if (kind == "down") != denied else "not_below"


def own_limit(description, evidence, quantity, reduce_=""):
    """
    The limit the request states for `quantity`, or None (N3; C3): {"value",
    "unit", "phrase", "written", "sense", "why"}. `value` is in the
    quantity's catalogue unit (None where the words' unit is one no table
    converts); `sense` is "not_above" / "not_below" where the words state it,
    else None; `why` is empty where nothing stands in the way of it being the
    goal's limit, else the reason, by name - no sense stated (a question
    names a worry, not a requirement), a unit no table converts, two limits
    for one goal. `phrase` is the words it was read from.

    Looked for in the goal's own words and the sentence they are in; a number
    that is the goal's own reduction limit (a share over it) is that, not a
    limit.
    """
    if not evidence:
        return None
    entry = g4catalog.quantity(quantity)
    unit = entry.unit if entry else ""
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", description)
                 if quoted_in(evidence, s)] or [evidence]
    turkish = reads_as_turkish(description)
    taken = None
    if reduce_:
        try:
            taken = g4reduce.parse(reduce_).limit
        except g4reduce.ReductionError:
            taken = None
    stop = "|".join(re.escape(w) for w in _unit_words())
    unconverted = list(_NOT_CONVERTED.get(unit, ()))
    if unit and unit not in LIMIT_UNITS:
        unconverted.append(re.escape(unit))
    filler = r"\s+(?:(?![-+]?\d)\S+\s+){0,3}?"
    tail = r"(?![A-Za-z0-9/^])"
    for sentence in sentences:
        text = _decimal_commas(sentence, turkish)
        # "Tell me how long it stays above 400 K." asks, without a "?".
        question = text.rstrip().endswith("?") or _asks_before(text, len(text))
        found = []

        def english(match, number, written, factor, compare):
            start = _clause_start(text, match.start())
            # "Not only" denies nothing; the same length keeps the spans.
            clause = re.sub(r"\bnot(\s+)only\b",
                            lambda m: "   " + m.group(1) + "only",
                            text[start:match.start()], flags=re.IGNORECASE)
            asks = _asks_before(text, match.start())
            cues = [] if asks else list(_CUE_EN.finditer(clause))
            last = cues[-1] if cues else None
            spans = []                  # the negations the rule places
            if last is not None and last.group("neg"):
                spans.append(last.span())
            right = _DENY_RIGHT_BEFORE.search(clause)
            if right:
                spans.append(right.span())
            unplaced = [n for n in _NEGATION_EN.finditer(clause)
                        if not any(a <= n.start() and n.end() <= b
                                   for a, b in spans)]
            why = ""
            if unplaced and not asks:
                sense, why = None, NEGATION_UNPLACED
            else:
                sense = _limit_sense(_comparison_kind(compare), last is not None,
                                     bool(spans))
            # The words quoted run from the first cue - or, where a negation
            # the rule cannot place stands in the clause, from the clause's
            # start, so the words that left it unread are shown.
            begin = (start if why else
                     start + cues[0].start() if (cues and sense)
                     else match.start())
            found.append((match.start(), number, written, factor, sense,
                          text[begin:match.end()].strip(), why))

        def turkish_(match, number, written, factor, group, verb):
            compare = match.group(group)
            kind = _comparison_kind(compare)
            verb = verb or ""
            asks = _ASKS_ALWAYS.search(text[_clause_start(text, match.start()):
                                            match.start()])
            denied = bool(_DENY_TR.match(verb)) and not asks
            required = not asks and (denied or bool(_REQUIRE_TR.match(verb)))
            sense = _limit_sense(kind, required, denied)
            end = match.end() if (required and kind != "cap") \
                else match.end(group)
            found.append((match.start(), number, written, factor, sense,
                          text[match.start():end].strip(), ""))

        if unit in LIMIT_UNITS:
            aliases = sorted(LIMIT_UNITS[unit], key=lambda pair: -len(pair[0]))
            names = "|".join(re.escape(a) for a, _f in aliases)
            factors = dict(aliases)
            for match in re.finditer(
                    r"\b(" + _COMPARE_EN + r")" + filler + _NUMBER + r"\s*("
                    + names + r")" + tail, text, re.IGNORECASE):
                english(match, match.group(2), match.group(3),
                        factors.get(match.group(3)), match.group(1))
            for match in re.finditer(
                    _NUMBER + r"\s*(" + names + r")(?:'?\w+)?\s+("
                    + _COMPARE_TR + r")(?:\s+(\w+))?", text, re.IGNORECASE):
                turkish_(match, match.group(1), match.group(2),
                         factors.get(match.group(2)), 3, match.group(4))
            for match in re.finditer(
                    r"\ben\s+(fazla|çok|cok|az)\s+" + _NUMBER + r"\s*("
                    + names + r")" + tail, text, re.IGNORECASE):
                sense = "not_below" if match.group(1).lower() == "az" \
                    else "not_above"
                found.append((match.start(), match.group(2), match.group(3),
                              factors.get(match.group(3)), sense,
                              match.group(0).strip(), ""))
        elif not unit:
            for match in re.finditer(
                    r"\b(" + _COMPARE_EN + r")\s+" + _NUMBER
                    + r"(?!\s*(?:" + stop + r")(?![A-Za-z]))", text,
                    re.IGNORECASE):
                english(match, match.group(2), "", 1.0, match.group(1))
            for match in re.finditer(
                    _NUMBER + r"(?:'\w+)?\s+(" + _COMPARE_TR
                    + r")(?:\s+(\w+))?", text, re.IGNORECASE):
                turkish_(match, match.group(1), "", 1.0, 2, match.group(3))
        if unconverted:
            names = "|".join(unconverted)
            for match in re.finditer(
                    r"\b(" + _COMPARE_EN + r")" + filler + _NUMBER + r"\s*("
                    + names + r")" + tail, text, re.IGNORECASE):
                english(match, match.group(2), match.group(3), None,
                        match.group(1))
            for match in re.finditer(
                    _NUMBER + r"\s*(" + names + r")(?:'?\w+)?\s+("
                    + _COMPARE_TR + r")(?:\s+(\w+))?", text, re.IGNORECASE):
                turkish_(match, match.group(1), match.group(2), None, 3,
                         match.group(4))

        limits = []
        for _at, number, written, factor, sense, phrase, hint in sorted(found):
            said = f"{number} {written}".strip()
            if factor is None:
                # Written in a unit no table converts - or, in a unit the
                # table holds, matched only case-blind: a fold is refused
                # and not named (F1), as before.
                if written in dict(LIMIT_UNITS.get(unit, ())) \
                        or any(written.lower() == alias.lower()
                               for alias, _f in LIMIT_UNITS.get(unit, ())):
                    continue
                limits.append({"value": None, "unit": unit, "phrase": phrase,
                               "written": said, "sense": sense,
                               "why": f"{said} is in a unit no table converts "
                                      f"into {unit or 'a number with no unit'}"})
                continue
            value = float(number) * factor
            if taken is not None and _close(value, taken):
                continue
            why = "" if sense else hint or (
                "the sense is not stated: a question, not a requirement"
                if question else
                "the sense is not stated: the words do not say it must stay "
                "below it or above it")
            limits.append({"value": value, "unit": unit, "phrase": phrase,
                           "written": said, "sense": sense, "why": why})
        if not limits:
            continue
        # One number, said more than once, is one limit; the reading that can
        # be drafted stands for it.
        by_number = {}
        for limit in limits:
            key = (limit["written"] if limit["value"] is None
                   else round(limit["value"], 12))
            held = by_number.get(key)
            if held is None or (held["why"] and not limit["why"]):
                by_number[key] = limit
        limits = list(by_number.values())
        if len(limits) > 1:
            written = ", ".join(limit["written"] for limit in limits)
            # Words one limit's phrase already holds are not said twice.
            phrases = [limit["phrase"] for limit in limits]
            phrases = [p for p in phrases
                       if not any(p != q and p in q for q in phrases)]
            return {"value": None, "unit": unit,
                    "phrase": " / ".join(dict.fromkeys(phrases)),
                    "written": written, "sense": None,
                    "why": f"two limits for one goal ({written}) - a goal holds "
                           "one limit; say which, or ask for two goals"}
        return limits[0]
    return None


def _share_asked(entry):
    """The model's reduction where it is a share over a level (g4reduce's
    OVER), as written; '' for any other."""
    raw = _text(entry.get("reduce"), 80)
    try:
        how = g4reduce.parse(raw) if raw else None
    except g4reduce.ReductionError:
        return ""
    return raw if how is not None and how.operator in g4reduce.OVER else ""


def limit_line(goal, phrase):
    """The review's line for a limit drafted onto `goal` from `phrase` (C3):
    the words beside what they became, and - where a criterion is shown
    beside it - the account's sentence of which judges."""
    entry = g4catalog.quantity(goal.quantity)
    unit = f" {entry.unit}" if entry and entry.unit else ""
    where = ", ".join(goal.where) or "anywhere"
    said = g4study.goal_limit(goal).said
    return (f'Your limit: "{phrase}" -> '
            f"{LIMIT_SENSE_WORDS[goal.limit['sense']]} "
            f"{goal.limit['value']:g}{unit} on {goal.quantity} in {where}"
            + (f" - {said}" if said else ""))


def answered_as_field(study, quantity, where, spec):
    """Whether an engine this study states answers `quantity` as a field in
    every body of `where` (its bridge's own FIELD_WHEN) - where the share
    over a limit can be asked."""
    if study is None or not where:
        return False
    import g4engine
    import g4placement
    try:
        names = list(g4placement.names(spec.config))
    except Exception:
        names = [r.name for r in spec.region_list()]
    for use in getattr(study, "engine_uses", []):
        bridge = g4engine.adapter_class(use.engine, use.params)
        when = getattr(bridge, "FIELD_WHEN", None) or {}
        if quantity in when and all(b in use.regions(names) for b in where):
            return True
    return False


def users_own(hole):
    """
    Whether the resolver leaves this question to the user: a field question
    (stage 7), or a decision - how a body moves, what controls it - which the
    resolver asks blocking and adopts nothing for until it is answered
    (`Study.MOVED_BY_GOAL`, `Study.CONTROLLER`). Read off the resolver's own
    marks; autofill never answers either, whatever the model says (N1).
    """
    if getattr(hole, "kind", "") == "field":
        return True
    decisions = tuple(g4study.Study.MOVED_BY_GOAL) + (g4study.Study.CONTROLLER,)
    return bool(hole.blocking and hole.quantity in decisions)


def provider_capabilities(quantity):
    return {cap.id for cap in g4catalog.CAPABILITIES
            if quantity in cap.provides}


def stated_goal_quantity(evidence):
    """A quantity made unambiguous by the user's own words.

    This is deliberately small. It corrects failures where every generated id
    is legal but the chosen one contradicts an explicit engineering term. It
    does not try to infer a quantity from a general description.
    """
    text = str(evidence or "").lower().replace("-", " ")
    rules = (
        (r"\b(?:peak|maximum|max)\s+(?:[a-z0-9_]+\s+){0,3}pressure\b",
         "pressure"),
        (r"\bpressure\b", "pressure"),
        (r"\b(?:peak|maximum|max)\s+(?:[a-z0-9_]+\s+){0,3}temperature\b",
         "temperature_max"),
        (r"\bvoid\s+fraction\b", "void_fraction"),
        (r"\b(?:neutron|fission|reactor)\s+power\b", "neutron_power"),
        (r"\bpower\s+density\b", "power_density"),
        (r"\b(?:trip|scram).*(?:actuat|cross|fire)|\btrip\s+state\b",
         "trip_state"),
        (r"\bfatigue\s+usage\b", "fatigue_usage"),
        (r"\bwall\s+(?:thinning|loss)\b", "wall_loss"),
        (r"\bactivity\b", "activity"),
    )
    # A compound term that happens to contain the word "temperature" is still
    # that term. "Transition temperature shift" is embrittlement, and this
    # function *overrides* the model's own choice - so left below the bare
    # temperature rule it does not merely miss the correction, it replaces a
    # correct `dbtt_shift` with `temperature` and reports having done so.
    # Matched on the stem, and on "transition temperature" whether or not the
    # word "shift" follows: "does it embrittle past its transition-temperature
    # limit" is the same question as "transition temperature shift", and the
    # bare temperature rule below would otherwise claim both. A *phase*
    # transition temperature is a different thing and stays out.
    if re.search(r"\b(?:embrittl\w*|dbtt)\b"
                 r"|(?<!phase )\btransition\s+temperature\b", text):
        return "dbtt_shift"
    # Temperature wins over the word "pressure" inside a component name such
    # as "reactor pressure vessel temperature".
    if re.search(r"\btemperature\b", text):
        return ("temperature_max" if re.search(
            r"\b(?:peak|maximum|max)\b", text) else "temperature")
    for pattern, quantity in rules:
        if re.search(pattern, text):
            return quantity
    return ""


def recover_goal_evidence(evidence, ask, description):
    """Recover a source substring after a model adds a harmless lead verb."""
    for raw in (evidence, ask):
        candidate = _text(raw, 160).strip(" ,.;:")
        while candidate:
            if quoted_in(candidate, description):
                return candidate
            shorter = re.sub(
                r"^(?:find|determine|show|calculate|report|give|tell me|whether)\s+",
                "", candidate, count=1, flags=re.IGNORECASE)
            if shorter == candidate:
                break
            candidate = shorter
    return ""


def inferred_rigor(description):
    """Strong phrases whose meaning is less ambiguous than a model choice."""
    text = description.lower()
    if any(phrase in text for phrase in
           ("licensing", "regulatory", "safety case", "somebody audits",
            "auditable", "certification", "safety work", "safety analysis")):
        return "safety"
    if any(phrase in text for phrase in
           ("rough estimate", "rough numbers", "back of the envelope",
            "screening", "order of magnitude", "is it even close")):
        return "sizing"
    if any(phrase in text for phrase in
           ("design quality", "design numbers", "numbers i will act on")):
        return "design"
    return ""


def applicable_load_bodies(load_id, spec):
    view = g4catalog.SystemView(spec)
    return {region.name for region in view.regions
            if any(load.id == load_id
                   for load in g4catalog.loads_for(region, view))}


def body_relevance(text, region):
    """Simple evidence-to-body score; used only to correct a clear mismatch."""
    words = set(re.findall(r"[a-z0-9]+", text.lower()))
    name_words = set(re.findall(r"[a-z0-9]+", region.name.lower()))
    note_words = set(re.findall(
        r"[a-z0-9]+", _text(getattr(region, "notes", ""), 200).lower()))
    useful = {word for word in name_words | note_words if len(word) > 2}
    return len(words & useful)


_SHORT_TIMES = ("milliseconds?|ms|microseconds?|µs|us")


def _tr_lower(text):
    """Lower-cased letter for letter - Turkish İ and I kept one character each,
    so a span found in it is the same span in the text."""
    return "".join("i" if ch == "İ" else "ı" if ch == "I" else ch.lower()
                   for ch in str(text))


def stated_numbers(text):
    """
    Every number the paragraph states that a draft must account for - each as
    written, with its kind (Gate's net, after the held-out): ("time", phrase)
    for a time or a duration - digits or number words, English or Turkish,
    a Turkish suffix ("15 dakikada") or the ordinal form ("90. saniyede"),
    "half an hour", "iki buçuk saat"; ("measure", phrase) for a number with a
    unit this app reads, and a number with none ("0.02") written whole, never
    a unit made of the next word ("0.02 after" was). A decimal comma is one
    number ("1,2 MW"), not "2 MW".
    """
    text = str(text or "")
    turkish = reads_as_turkish(text)
    low = _tr_lower(text) if turkish else text.lower()
    taken, found = [], []

    def take(span, kind):
        if any(span[0] < end and start < span[1] for start, end in taken):
            return
        taken.append(span)
        found.append((span[0], text[span[0]:span[1]].strip(" ,;:"), kind))

    digits = r"\d+(?:[.,]\d+)?(?:[eE][-+]?\d+)?"
    words_en = "|".join(sorted(NUMBER_WORDS, key=len, reverse=True))
    units_en = "|".join(sorted(list(DURATIONS) + _SHORT_TIMES.split("|"),
                               key=len, reverse=True))
    word_units = r"seconds?|minutes?|hours?|days?|weeks?|months?|years?"
    article_units = r"minutes?|hours?|days?|weeks?|months?|years?"
    for match in re.finditer(
            r"(?<![\w.])(?:(?:a|one|three)\s+quarters?\s+of\s+an?\s+(?:"
            + word_units + r")\b"
            r"|(?:an?|one)\s+(?:" + word_units + r")\s+and\s+a\s+half\b"
            r"|half\s+an?\s+(?:" + word_units + r")\b"
            r"|an?\s+(?:" + article_units + r")\b"
            r"|(?:" + digits + r"|(?:" + words_en + r")(?:[\s-](?:" + words_en
            + r"))?)(?:\s+and\s+a\s+half)?\s*(?P<unit>" + units_en
            + r")(?![\w/]))",
            low):
        # A one-letter unit is a time only as written in its own case: "300
        # W" is a power, not weeks; "5 H" is no hour (after held-out 2).
        unit = match.group("unit") or ""
        if len(unit) == 1 and text[match.start("unit")] != unit:
            continue
        take(match.span(), "time")
    if turkish:
        words_tr = "|".join(sorted(NUMBER_WORDS_TR, key=len, reverse=True))
        units_tr = "|".join(unit for unit, _s in DURATIONS_TR)
        for match in re.finditer(
                r"(?<![\w.])(?:yarım|çeyrek|(?:\d+(?:[.,]\d+)?\.?|(?:" + words_tr
                + r")(?:\s+(?:" + words_tr + r"))*)(?:\s+buçuk)?)\s*(?:"
                + units_tr + r")(?!\w)",
                low):
            take(match.span(), "time")
    measures = sorted((w for w in _unit_words()
                       if w not in DURATIONS and w not in ("us", "µs", "ms")),
                      key=len, reverse=True)
    names = "|".join(re.escape(w) for w in measures + ["°C", "C"])
    for match in re.finditer(
            r"(?<![\w.#,])[-+]?(?:\d+(?:[.,]\d+)*|\.\d+)(?:[eE][-+]?\d+)?"
            r"(?:\s*(?:°\s*)?(?:" + names + r")(?:/[A-Za-z][A-Za-z0-9^]*)*"
            r"(?![A-Za-z0-9]))?", text):
        if re.search(r"\d", match.group(0)):
            take(match.span(), "measure")
    return [(phrase, kind) for _at, phrase, kind in sorted(found)]


# Words that say something is switched at a time, not how long anything runs
# (after the held-out, C): a quote holding one times an event. English and
# Turkish stems; bare "on" is not one ("on the wall"), nor "start" / "end" /
# "başla" ("90 seconds from the start", "at the end of 3 minutes" are run
# lengths; "başlangıç" is a beginning).
SWITCHING = re.compile(
    r"\b(?:off|cut\w*|shut\w*|switch\w*|trip\w*|turn(?:s|ed)?\s+(?:on|off)"
    r"|comes?\s+on|goes\s+on|stops?|stopped|scram\w*|removed)\b"
    r"|(?<!\w)(?:kapan\w*|kapal\w*|kesil\w*|durdurul\w*|devre\w*|açıl\w*"
    r"|dur(?:uyor|du|ur|acak)\w*)",
    re.IGNORECASE)


def _clause_of(phrase, text):
    """The clause of `text` that holds `phrase`: split at . ; , and at "and"
    / "ve" - the words a switching time and a run length are said apart by."""
    # A dot or a comma splits only before a space: "1.2 seconds", "1,2
    # saniyede" are one number (after held-out 2).
    for clause in re.split(r"[;!?]\s*|[.,](?=\s|$)\s*|\s+(?:and|ve)\s+",
                           str(text)):
        if phrase and phrase in clause:
            return clause
    return ""


def measurement_phrases(text):
    """Short numeric phrases worth accounting for in the final proposal."""
    pattern = re.compile(
        r"(?<![A-Za-z0-9])[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?\s*"
        r"(?:°\s*)?[A-Za-z][A-Za-z0-9/^.°-]*",
        re.IGNORECASE)
    return [match.group(0).strip(" ,.;:") for match in pattern.finditer(text)]


# ===========================================================================
# What comes out
# ===========================================================================

# Every draft opens with these words, whatever the model said (the project owner, 4
# October 2026: drafting ships switched on, with a banner). The words are his
# to change: this is the only place they are written.
DRAFT_BANNER = (
    "A draft - check every line",
    "This is a draft from a language model, not a checked study. Read each line against your own words before you press Apply proposal.",
)


class Draft:
    """
    Everything a description turned into, and everything that went wrong.

    Held apart from the Study on purpose: the user sees this, decides, and only
    then is anything changed. `repairs` is not decoration - it is where a model
    that half-understood the description becomes visible.
    """

    def __init__(self):
        self.title = ""
        self.summary = ""               # the model's reading of the request
        self.study_type = ""
        self.rigor = ""
        self.goals = []                 # [g4study.Goal]
        self.goal_notes = {}            # goal id -> exact source quote
        self.loads = []                 # [g4study.Applied]
        self.clock = {}
        self.clock_note = ""             # words the run length came from
        self.samples = None
        self.answers = []               # [(Open, answer, why)]
        self.method_params = {}         # "cap/method" -> checked values
        self.parameter_notes = {}       # "cap/method" -> source quotes
        self.unsupported_params = []    # settings the description never stated
        self.warnings = []              # must be read before applying
        self.notes = []                 # things the user should know
        self.repairs = []               # what was corrected or dropped
        self.required = []              # questions still blocking, by wording
        self.clock_stated = False       # the run length was read from a quote
        self.rigor_stated = False       # the rigor was read from the words
        self.ambiguous_goals = []       # stated goals with no single match
        self.unplaced_goals = []        # goals on no body that can hold them
        self.unplaced_loads = []        # loads on no body that can take them
        self.unconfirmed_limits = []    # goal ids whose limit is the catalogue's
        self.stages = {}                # each pass: "done", or "failed: why"
        self.timed_loads = []           # loads with a time, put on a schedule
        self.clears = []                # quoted asks to remove, never applied
        self.unplaced_limits = []       # the user's own limit numbers (N3)
        self.limit_notes = {}           # goal id -> the words its limit is from (C3)
        self.named_quotes = []          # words named "Not applied" - said, so represented
        self.review = []                # kept / replaced / added / not applied
        self.model = None               # staged geometry/material operations
        self.description = ""           # the paragraph, so a source is shown only if in it
        self.kept = {}                  # top field -> the study's own, kept by Apply

    def _kept(self, field):
        """A top line's tail where Apply keeps the study's own value: said on
        the line itself, so what will happen is never a second, contradicting
        line further down (made after held-out 2: the real window showed
        "Clock: 0 s to 1 h" above "Kept the clock: 2.5 min")."""
        own = self.kept.get(field)
        return f" - not applied: the study keeps its own, {own}" if own else ""

    def _source(self, quote):
        """A quote as a source line's tail - only where it is the paragraph's
        own words (after held-out 2: J21 showed the model's "over forty
        years", in no sentence of the request, beside the clock)."""
        if not quote or (self.description and not quoted_in(quote, self.description)):
            return ""
        return f'   <- "{quote}"'

    def is_empty(self):
        return not (self.goals or self.study_type or self.loads
                    or (self.model and self.model.changed()))

    def describe(self):
        """The review text, as (heading, [lines]) sections. The first is
        always the banner: nothing in the model's answer adds to it, removes
        it or comes before it."""
        out = [(DRAFT_BANNER[0], [DRAFT_BANNER[1]])]
        if self.model and self.model.changed():
            out.append(("Proposed model changes - not applied",
                        self.model.describe()))
        head = []
        if self.title:
            head.append(f"Title: {self.title}" + self._kept("title"))
        if self.summary:
            head.append(self.summary)
        if head:
            out.append(("What it understood", head))

        question = []
        if self.study_type:
            spec = g4catalog.study_type(self.study_type)
            question.append(
                f"Kind of study: {spec.label if spec else self.study_type}"
                f" - {spec.says if spec else ''}" + self._kept("study_type"))
        if self.rigor:
            question.append("Rigor: " + dict(g4catalog.RIGOR_LEVELS).get(
                self.rigor, self.rigor) + self._kept("rigor"))
        ambiguous = {(item["quantity"], tuple(sorted(item["where"])))
                     for item in self.ambiguous_goals}
        for goal in self.goals:
            source = self.goal_notes.get(goal.id, "")
            unused = ""
            if (goal.quantity, tuple(sorted(goal.where))) in ambiguous:
                unused = (" - not applied: the study has more than one goal "
                          "there, and the description does not say which")
            question.append(f"Goal: {goal.ask or goal.quantity} "
                            f"({goal.describe()})" + unused + self._source(source))
            phrase = self.limit_notes.get(goal.id)
            if phrase and goal.limit is not None:
                question.append(limit_line(goal, phrase))
        if question:
            out.append(("The question", question))

        # The note is the words the number was read out of, and it is shown
        # beside the number rather than tucked away: a model that turns
        # "1e14 n/cm2/s" into 1e8 produces a perfectly legal load, and the only
        # way anyone catches that is by seeing the two side by side.
        conditions = [applied.describe() + self._source(applied.note)
                      for applied in self.loads]
        if self.clock:
            conditions.append(
                "Clock: %s to %s, reporting every %s%s"
                % (_time_text(self.clock.get("t_start", 0.0)),
                   _time_text(self.clock.get("t_end", 0.0)),
                   _time_text(self.clock.get("output_every", 0.0)),
                   self._kept("clock") + self._source(self.clock_note)))
        if self.samples:
            conditions.append(f"Samples: {self.samples}" + self._kept("samples"))
        if conditions:
            out.append(("Conditions and the clock", conditions))

        if self.answers:
            methods = []
            for hole, answer, why in self.answers:
                line = f"{hole.question} -> {_answer_text(hole, answer)}"
                if isinstance(answer, str) and answer in self.method_params:
                    values = self.method_params[answer]
                    line += "  {" + ", ".join(
                        f"{name}={value}" for name, value in values.items()) + "}"
                if why:
                    line += f"  ({why})"
                methods.append(line)
            out.append(("Method choices", methods))
        if self.method_params:
            settings = []
            for choice, values in self.method_params.items():
                notes = self.parameter_notes.get(choice, {})
                for name, value in values.items():
                    source = notes.get(name, "")
                    settings.append(f"{choice}.{name} = {value}"
                                    + self._source(source))
            out.append(("Stated method settings", settings))
        if self.review:
            out.append(("Against your study", list(self.review)))
        if self.warnings:
            out.append(("Needs your attention", list(self.warnings)))
        if self.notes:
            out.append(("Worth knowing", list(self.notes)))
        if self.repairs:
            out.append(("Corrected or dropped", list(self.repairs)))
        return out


def _time_text(seconds):
    seconds = float(seconds or 0.0)
    for limit, unit, scale in ((31557600.0, "y", 31557600.0),
                               (86400.0, "d", 86400.0),
                               (3600.0, "h", 3600.0),
                               (60.0, "min", 60.0)):
        if abs(seconds) >= limit:
            return f"{seconds / scale:.4g} {unit}"
    return f"{seconds:.4g} s"


def _answer_text(hole, answer):
    if isinstance(answer, str):
        if answer == "none":
            return "nothing - left at zero"
        cap_id, _, method_id = answer.partition("/")
        cap = g4catalog.capability(cap_id)
        method = cap.method(method_id) if cap else None
        return method.label if method else answer
    spec = g4catalog.quantity(hole.quantity)
    unit = f" {spec.unit}" if spec and spec.unit else ""
    return f"stated as {answer:g}{unit}"


# ===========================================================================
# The planner
# ===========================================================================

SYSTEM_PROMPT = (
    "You set up simulations in a coupled multiphysics simulator. The user has "
    "built or just staged the geometry and said what it is made of. Your job "
    "is to "
    "read a plain-English description of what they want to find out, and "
    "translate it into the application's own vocabulary.\n\n"
    "Rules you must not break:\n"
    "1. Answer with one JSON object and nothing else. No prose before it, no "
    "explanation after it, no markdown code fence.\n"
    "2. Only ever use identifiers from the lists you are given. Never invent "
    "one, never translate one, never abbreviate one. If nothing in a list "
    "fits, leave the field out.\n"
    "3. Never invent a body. The bodies you are shown are the only ones there "
    "are.\n"
    "4. Every number is in the unit the field states. Do not write units into "
    "a number field.\n"
    "5. Never invent an operating value, event, or component. Engineering "
    "judgement may map stated intent onto a study type or quantity; it may not "
    "supply missing watts, pressure, flux, timing, or a physics method. Leave "
    "missing fields out so the interview can ask for them."
)


class Planner:
    """
    One description, turned into a Draft through several focused stages.

    `spec` is never written. Explicit model changes are made on a clone, which
    supplies the body names and resolver context for later passes. `log` is
    called with a line per pass so
    a dialog can show progress; `cancel` is checked between passes so Stop means
    within a few seconds rather than at the end.
    """

    def __init__(self, client, spec, log=None, cancel=None, study=None):
        self.client = client
        self.spec = spec
        self.log = log or (lambda line: None)
        self.cancel = cancel or (lambda: False)
        # The study the draft will be applied to. Never written: every pass
        # that resolves works on a copy, so what it previews is what Apply
        # will make (F4). None is a new, blank study.
        self.study = study if study is not None else g4study.Study()

    def _scratch(self):
        return copy.deepcopy(self.study)

    # -- the whole thing -----------------------------------------------------
    def run(self, description):
        description = (description or "").strip()
        if not description:
            raise AutofillError("Describe what you want to find out first.")

        draft = Draft()
        draft.description = description
        draft.model = g4modeldraft.plan(
            self.client, description, self.spec, self.log, self.cancel)
        draft.repairs.extend("Model: " + line for line in draft.model.repairs)
        draft.warnings.extend("Model: " + line for line in draft.model.warnings)
        if draft.model.preview_spec is not None:
            self.spec = draft.model.preview_spec
        names = body_names(self.spec)
        if not names:
            draft.notes.append(
                "There are no bodies in the current or proposed model, "
                "so goals cannot point at a particular body.")

        draft.stages["model"] = "done"
        # Each pass records how it ended - done, or failed and why - so a
        # pass that could not run is never silent (F9). The first two raise:
        # without the question there is no draft.
        self.log("Reading the question: what you want to know.")
        self._stage_question(description, draft, names)
        draft.stages["question"] = "done"

        self.log("Reading the conditions: what acts on it, and over how long.")
        self._stage_conditions(description, draft, names)
        draft.stages["conditions"] = "done"
        self._read_clears(description, draft)

        self.log("Resolving the study to see what it still has to ask.")
        self._stage_methods(description, draft)
        draft.stages.setdefault("methods", "done")

        self.log("Reading any method settings stated in the description.")
        self._stage_parameters(description, draft)
        draft.stages.setdefault("settings", "done")

        self.log("Checking the completed proposal.")
        self._audit(draft, description)
        draft.stages.setdefault("audit", "done")
        self._review(draft)

        self.log("Done.")
        return draft

    def _review(self, draft):
        """What Apply would do to the study, field by field, made by applying
        the draft to copies - so the review and the result cannot differ."""
        if is_blank(self.study):
            return
        applied = self._scratch()
        try:
            draft.review = apply(draft, applied,
                                 spec=copy.deepcopy(self.spec),
                                 with_model=False)
            # apply() leaves its result in `applied`: the marks are read from it
            draft.kept = kept_after_apply(draft, applied)
        except Exception as e:
            draft.warnings.append(
                f"What applying this would change could not be worked out "
                f"({e}). Applying it will say so again and change nothing.")
            return
        for item in draft.ambiguous_goals:
            draft.warnings.append(
                f"The description asks about {item['quantity']} in "
                f"{', '.join(item['where']) or 'anywhere'}, and the study has "
                "more than one goal there; it does not say which, so neither "
                "is changed.")

    # -- pass 1: the question ------------------------------------------------
    def _stage_question(self, description, draft, names):
        names_line = ", ".join(names) or "(there are none - always use [])"
        schema = {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "summary": {"type": "string"},
                "study_type": {"type": "string",
                               "enum": [s.id for s in g4catalog.STUDY_TYPES]},
                "rigor": {"type": "string",
                          "enum": [k for k, _ in g4catalog.RIGOR_LEVELS]},
                "goals": {"type": "array", "items": {
                    "type": "object",
                    "properties": {
                        "ask": {"type": "string"},
                        "evidence": {"type": "string"},
                        "quantity": {"type": "string"},
                        "where": {"type": "array", "items": {"type": "string"}},
                        "against": {"type": "string"},
                        "at_seconds": {"type": "number"},
                        "reduce": {"type": "string"},
                    },
                    "required": ["ask", "evidence", "quantity", "where"]},
                    "maxItems": 8},
            },
            "required": ["title", "study_type", "rigor", "goals"],
        }

        prompt = f"""Work out what this request is actually asking to find out.

THE REQUEST
{description}

THE BODIES THAT EXIST
{body_list(self.spec)}

THE ONLY LEGAL VALUES FOR `where` - copy one of these exactly, or use []
{names_line}

KINDS OF STUDY - pick exactly one id
{study_type_list()}

HOW DEFENSIBLE - pick exactly one id
{rigor_list()}

QUANTITIES - `quantity` must be one of these exact names
{quantity_list()}

LIMITS TO COMPARE AGAINST - `against` is one of these ids, or omitted
{criterion_list()}

WHICH NUMBER OF A FIELD - `reduce`, one of these, or omitted
{reduce_list()}

THE SHAPE TO ANSWER IN
This example is about a completely different system - a lamp filament, which
has nothing to do with the request above. It is here to show the shape only.
Every name and number in it is made up. Do not copy any of them.

{{
  "title": "Filament lifetime",
  "summary": "Whether the filament stays intact while it is driven.",
  "study_type": "transient",
  "rigor": "sizing",
  "goals": [
    {{"ask": "does the filament stay below melting",
      "evidence": "does the filament stay below melting",
      "quantity": "temperature",
      "where": ["Filament"],
      "against": "melt_generic"}},
    {{"ask": "how far does it sag", "evidence": "how far does it sag",
      "quantity": "strain", "where": []}}
  ]
}}

Rules for this pass:
  - Answer about THE REQUEST, not about the example. "Filament" is not a body
    in this model and `melt_generic` is probably not the right limit for it.
  - One to eight goals. A complex system commonly needs four to eight. Keep
    every distinct result the user explicitly asks for.
  - Each goal is exactly one quantity. "How do power and fuel temperature
    behave?" is two goals, one for power and one for temperature. Never fold
    two requested results into one broad sentence.
  - `evidence` is the shortest exact quote from THE REQUEST containing that
    requested result. Do not paraphrase it. This lets the body and quantity be
    checked against what the user actually said.
  - `where` names bodies from THE BODIES THAT EXIST above. Leave it as [] to
    mean "wherever it applies". Never put a name in it that is not on that
    list.
  - Set `against` only when a limit in the list is genuinely the one the
    question is about, and only when its quantity matches the goal's quantity.
    Omit it otherwise - a wrong limit is worse than none.
  - A lifetime or event study needs a limit. Choose the quantity printed in
    parentheses beside that limit: `wall_thinned` is on `wall_loss`, and
    `fatigue_spent` is on `fatigue_usage`. Do not choose a related quantity
    such as remaining thickness or cycles-to-failure and attach the limit to it.
  - `at_seconds` only if the question is about one specific moment.
  - `reduce` only when the request asks for one particular number of a body's
    field: its largest or smallest value and where, its mean, the share of it
    over a limit. FACE is one of the faces listed beside that body, and only
    one the request names. NUMBER UNIT is a limit copied from the request
    exactly as written, in the quantity's own unit. Leave `reduce` out
    otherwise - the goal then asks for the body's own number.
  - Read the "computed by" clause before choosing a quantity, and reject any
    whose owner makes no sense for this system. A name that sounds right is not
    enough: choosing a quantity chooses the physics that produces it, and a
    quantity computed by wind-turbine wakes will put a wind-farm model inside a
    reactor. For fission power say `neutron_power` or `power_density`, which
    are computed by neutronics - never `power_output`, which is not.
  - Choose `study_type` from what the user wants out, not from the physics:
    "how long until it fails" is lifetime, "what happens over the next week" is
    transient, "which of these matters" is sensitivity.
"""
        data = self._ask(prompt, schema, "the question", draft)

        draft.title = _text(data.get("title"), 80) or "Untitled study"
        draft.summary = _text(data.get("summary"), 300)

        study_types = [s.id for s in g4catalog.STUDY_TYPES]
        draft.study_type = _snap(data.get("study_type"), study_types) or "transient"
        if draft.study_type != data.get("study_type"):
            draft.repairs.append(
                f"Read the kind of study {data.get('study_type')!r} as "
                f"{draft.study_type!r}.")
        rigors = [key for key, _ in g4catalog.RIGOR_LEVELS]
        draft.rigor = _snap(data.get("rigor"), rigors) or "design"
        explicit_rigor = inferred_rigor(description)
        if explicit_rigor and draft.rigor != explicit_rigor:
            draft.repairs.append(
                f"The model chose rigor {draft.rigor!r}, but the request says "
                f"{explicit_rigor!r}; using the explicit level.")
            draft.rigor = explicit_rigor
        # Stated only where the words say it; otherwise a study that already
        # has a rigor keeps it (F4).
        draft.rigor_stated = bool(explicit_rigor)

        spec = g4catalog.study_type(draft.study_type)
        if spec and not spec.implemented:
            draft.notes.append(
                f"'{spec.label}' has no executor yet, so the study will be set "
                f"up but cannot be run.")
        if spec and "vary" in spec.needs:
            draft.notes.append(
                f"'{spec.label}' needs something to vary between runs. That is "
                f"asked for on the review step, once the model is resolved.")

        self._read_goals(data.get("goals"), draft, names, description)
        if not draft.goals and not draft.unplaced_goals:
            draft.repairs.append(
                "No usable goal came back. Add one yourself on the goals step.")

    def _read_goals(self, entries, draft, names, description=""):
        legal = {name for name, q in g4catalog.QUANTITIES.items()
                 if q.kind in ("state", "derived", "source")}
        seen = set()
        pending = []            # goals whose own words state no limit (C3, Q1)
        for entry in (entries or [])[:8]:
            if not isinstance(entry, dict):
                continue
            quantity = _snap(entry.get("quantity"), legal)
            if not quantity:
                draft.repairs.append(
                    f"Dropped the goal {_text(entry.get('ask'), 60)!r}: "
                    f"{entry.get('quantity')!r} is not a quantity this app "
                    f"knows.")
                continue
            if quantity != entry.get("quantity"):
                draft.repairs.append(
                    f"Read the quantity {entry.get('quantity')!r} as "
                    f"{quantity!r}.")

            where, unknown = [], []
            for raw in _bodies_given(entry.get("where")):
                snapped = _snap(_text(raw, 40), names)
                if snapped:
                    where.append(snapped)
                else:
                    unknown.append(_text(raw, 40))

            evidence = recover_goal_evidence(
                entry.get("evidence"), entry.get("ask"), description)
            quoted = bool(evidence)

            stated_quantity = stated_goal_quantity(evidence) if quoted else ""
            # "the hottest/maximum temperature on the face" with a reduction
            # is the field's largest value, not the layered stack's own
            # temperature_max: the reduction already says "largest" (S7).
            if (stated_quantity == "temperature_max"
                    and quantity == "temperature"
                    and _text(entry.get("reduce"), 80)):
                stated_quantity = ""
            # A compound term the words name is the more specific reading:
            # "creep strain ... at temperature" is creep strain (after the
            # held-out, G). The swap does not fire when the model's own
            # quantity has more words than the stated one, the quote names it
            # as its id spells it, and its extra words are not just a body's
            # name - "coolant temperature" where a body is called Coolant is
            # that body's temperature, and is still corrected; so is a single
            # word ("pressure" in "reactor pressure vessel temperature").
            body_words = {word for region in self.spec.region_list()
                          for word in re.findall(r"[a-z0-9]+",
                                                 region.name.lower())}
            extra = set(quantity.split("_")) - set(stated_quantity.split("_"))
            if (stated_quantity and stated_quantity != quantity
                    and quantity.count("_") > stated_quantity.count("_")
                    and not extra <= body_words
                    and re.search(r"\b" + quantity.replace("_", r"[\s_-]+")
                                  + r"\b", evidence, re.IGNORECASE)):
                stated_quantity = ""
            if stated_quantity and stated_quantity in legal \
                    and stated_quantity != quantity:
                draft.repairs.append(
                    f"Goal {quantity}: the source words explicitly ask for "
                    f"{stated_quantity}; using {stated_quantity}.")
                quantity = stated_quantity

            if quantity == "pressure" and where:
                view = g4catalog.SystemView(self.spec)
                selected = [view.region(name) for name in where]
                selected = [region for region in selected if region is not None]
                gas_words = re.search(
                    r"\b(?:gas|bubble|plenum|fission gas|gas generation)\b",
                    evidence, re.IGNORECASE)
                if selected and all(region.phase == "solid" for region in selected) \
                        and not gas_words:
                    draft.warnings.append(
                        f"Could not represent '{_text(entry.get('ask'), 100)}': "
                        f"{', '.join(where)} is solid. A pressure goal there "
                        "would mean gas generated inside the material, not the "
                        "reactor coolant-system pressure. Point this goal at "
                        "the appropriate coolant control volume.")
                    draft.repairs.append(
                        f"Dropped pressure in {', '.join(where)} rather than "
                        "silently selecting a fission-gas model.")
                    continue

            applicable = applicable_bodies(quantity, self.spec)

            # Nowhere in this model can answer it. Left alone this is the
            # quietest possible failure: the resolver raises one blocking
            # question, adopts nothing, and the study will not run - for a
            # question as ordinary as "how hot does the wall get".
            if applicable is not None and not applicable:
                instead = obtainable_instead(quantity, where, self.spec)
                if instead and instead in legal:
                    draft.repairs.append(
                        f"Goal {quantity}: nothing in this model can work that "
                        f"out - the only method that produces it does not "
                        f"apply to these bodies. Asking for {instead} instead.")
                    quantity = instead
                    applicable = applicable_bodies(quantity, self.spec)
                else:
                    draft.warnings.append(
                        f"Goal {quantity}: no method in this model can produce "
                        f"it, so the study cannot run as it stands. Give the "
                        f"body the shape that method needs, or ask for "
                        f"something else.")

            # If the quote clearly names the role of exactly one applicable
            # body, prefer it over a different body the model selected. This
            # is what distinguishes Steam_Dome from Suppression_Pool for the
            # phrase "steam void fraction" in a many-body reactor. It is the
            # request's own words, so it also settles a name the model gave
            # that is no body at all.
            if quoted and applicable:
                regions = [region for region in self.spec.region_list()
                           if region.name in applicable]
                scores = [(body_relevance(evidence, region), region.name)
                          for region in regions]
                best = max((score for score, _name in scores), default=0)
                winners = [name for score, name in scores
                           if score == best and score > 0]
                chosen_score = max((body_relevance(evidence, region)
                                    for region in regions
                                    if region.name in where), default=0)
                if len(winners) == 1 and best > chosen_score:
                    old = ", ".join(where + unknown) or "anywhere"
                    where, unknown = winners, []
                    draft.repairs.append(
                        f"Goal {quantity}: the source words point to "
                        f"{winners[0]}, not {old}; using {winners[0]}.")

            # What cannot be placed is held, never moved (F6): a name that is
            # no body, or a body that cannot hold this quantity, is not
            # replaced by everywhere or by the bodies that can. The goal keeps
            # the bodies that are right; the rest is said, with what could.
            unfit = [name for name in where
                     if applicable is not None and name not in applicable]
            where = [name for name in where if name not in unfit]
            if unknown or unfit:
                could = sorted(applicable or ())
                reasons = []
                if unknown:
                    reasons.append(
                        f"there is no body called {', '.join(map(repr, unknown))}")
                if unfit:
                    reasons.append(f"{', '.join(unfit)} cannot hold {quantity}")
                draft.unplaced_goals.append({
                    "quantity": quantity, "names": unknown + unfit,
                    "ask": _text(entry.get("ask"), 160),
                    "evidence": evidence,
                    "why": "; ".join(reasons),
                    "could": could})
                draft.warnings.append(
                    f"Not placed: the goal {quantity} "
                    f"('{_text(entry.get('ask'), 100)}') - "
                    + "; ".join(reasons) + ". "
                    + (f"{quantity} can be asked of {', '.join(could)}. "
                       if could else "")
                    + "Name the body, or add it to the model; nothing was "
                      "put in its place.")
                if not where:
                    continue

            # Words that name no body here leave the model's choice an
            # assumption, shown as one (after the held-out, F: "Buhar
            # jeneratörü ... ısınır" went onto Coolant as an ordinary goal).
            if (where and len(names) > 1 and quoted
                    and not any(body_relevance(evidence, region) > 0
                                for region in self.spec.region_list())):
                draft.warnings.append(
                    f"Assumed: the goal {quantity} is put on "
                    f"{', '.join(where)} - its words (\"{evidence}\") name no "
                    "body here; the model chose it. Check that it is the one "
                    "you mean, or name the body.")
            elif where and len(names) > 1 and not quoted:
                # No words of the paragraph behind it at all (after held-out
                # 2, J18 run 3): the body is the model's, and said to be.
                draft.warnings.append(
                    f"Assumed: the goal {quantity} "
                    f"('{_text(entry.get('ask'), 100)}') is put on "
                    f"{', '.join(where)} - no words of your description back "
                    "it; the model chose the body. Check that it is the one "
                    "you mean, or name the body.")

            against = ""
            wanted = _text(entry.get("against"), 60)
            if wanted:
                criterion = g4catalog.criterion(wanted)
                allowed = [c.id for c in g4catalog.criteria_for(quantity)]
                against = _snap(wanted, allowed)
                if (not against and criterion is not None
                        and provider_capabilities(quantity)
                        & provider_capabilities(criterion.quantity)):
                    old = quantity
                    quantity = criterion.quantity
                    against = criterion.id
                    draft.repairs.append(
                        f"Goal {old}: {criterion.id!r} measures "
                        f"{criterion.quantity}, produced by the same physics; "
                        f"using {criterion.quantity} so the requested limit "
                        "can actually be tested.")
                elif not against:
                    draft.repairs.append(
                        f"Goal {quantity}: dropped the limit {wanted!r} - it is "
                        f"not a limit on {quantity}.")

            reduce_ = self._read_reduce(entry, quantity, where, against,
                                        description, draft,
                                        evidence if quoted else "")
            # The user's own limit (N3; C3): drafted onto the goal where the
            # words state its sense and its number in the quantity's unit, and
            # never from the model's answer. A criterion beside it stays, shown
            # and not judged (g4study.goal_limit). What cannot be the goal's
            # limit is held and named, with why; a criterion it contradicts is
            # not attached either.
            if "limit" in entry:
                draft.repairs.append(
                    f"Goal {quantity}: dropped the model's limit "
                    f"{_text(entry.get('limit'), 80)!r} - a limit is read from "
                    "your own words, never from the model's answer.")
            stated = own_limit(description, evidence, quantity, reduce_) \
                if quoted else None
            crit = g4catalog.criterion(against) if against else None
            limit = None
            if stated is not None and stated["sense"] and not stated["why"]:
                limit = {"sense": stated["sense"], "value": stated["value"]}
                # A share the reduction step refused is still the share the
                # model asked for: a not_below limit on it is limit_problems'
                # to refuse, not a plain goal's to take.
                share = reduce_ or _share_asked(entry)
                problems = g4study.limit_problems(g4study.Goal(
                    quantity=quantity, where=where, reduce=share, limit=limit))
                if problems:
                    stated = dict(stated, why="; ".join(problems))
                    limit = None
            same = (stated is not None and stated["value"] is not None
                    and crit is not None and crit.unit == stated["unit"]
                    and _close(crit.value, stated["value"]))
            if stated is not None and limit is None and not same:
                unit_text = f" {stated['unit']}" if stated["unit"] else ""
                valued = stated["value"] is not None
                # The share over a number is offered for a cap only: over a
                # floor it is the share that meets it.
                offer = (f"fraction_above({stated['value']:g}{unit_text})"
                         if valued and stated["unit"]
                         and stated["sense"] != "not_below"
                         and answered_as_field(
                             self.study, quantity, where, self.spec) else "")
                draft.unplaced_limits.append({
                    "quantity": quantity, "where": list(where),
                    "value": stated["value"], "unit": stated["unit"],
                    "phrase": stated["phrase"], "differs_from": against,
                    "offer": offer, "why": stated["why"]})
                draft.named_quotes.append(stated["phrase"])
                what = (f"{stated['value']:g}{unit_text}" if valued
                        else stated["written"])
                draft.warnings.append(
                    f'Not applied: your limit "{stated["phrase"]}" - '
                    f"{what} on {quantity} in {', '.join(where) or 'anywhere'}"
                    + (f": {stated['why']}. " if stated["why"] else ". ")
                    + ((f"The catalogue's {crit.id} is {crit.describe()}, a "
                        "different number, so it is not attached either. "
                        if crit is not None else
                        "No limit in the catalogue holds your number. ")
                       if valued else "")
                    + "Set the limit yourself on the goals step"
                    + (f", or ask for the share over it, {offer}." if offer
                       else "."))
                if valued:
                    against = ""
            goal = g4study.Goal(
                ask=_text(entry.get("ask"), 160) or quantity,
                quantity=quantity, where=where,
                at=self._goal_moment(entry, quantity,
                                     evidence if quoted else "", description,
                                     draft),
                against=against, reduce=reduce_, limit=limit)
            key = (goal.quantity, tuple(sorted(set(goal.where))), goal.at,
                   goal.against, goal.reduce,
                   tuple(sorted((goal.limit or {}).items())))
            if key in seen:
                draft.repairs.append(
                    f"Dropped the duplicate goal {goal.ask!r} ({goal.quantity}).")
                continue
            seen.add(key)
            goal.id = f"g{len(draft.goals) + 1}"
            draft.goals.append(goal)
            if quoted:
                draft.goal_notes[goal.id] = evidence
            else:
                draft.warnings.append(
                    f"Goal '{goal.ask}' has no exact source quote. Check that "
                    "it was requested and points at the right body.")
            if goal.limit is not None:
                draft.limit_notes[goal.id] = stated["phrase"]
            elif stated is None:
                pending.append((goal, evidence if quoted else ""))
            # A limit is the user's only where the request states its number;
            # otherwise it is the catalogue's default, held and said (F11) -
            # beside the user's own limit too, where it is shown and does not
            # judge (C3; the replays of H18, H22, J14 and J20 counted it, kept
            # unmarked, as invented).
            crit = g4catalog.criterion(goal.against) if goal.against else None
            if crit is not None and not limit_number_quoted(crit, description):
                draft.unconfirmed_limits.append(goal.id)
                draft.warnings.append(
                    f"Limit {crit.id} on goal {goal.quantity}: "
                    f"{crit.describe()} is the catalogue's default, not a "
                    "number your description states. "
                    + ("It is shown beside your limit and does not judge the "
                       "goal; remove it if it is not one you want to see."
                       if goal.limit is not None else
                       "Confirm it for this system, or remove the limit, before "
                       "relying on pass or fail."))
        self._paragraph_limits(draft, description, pending)

    def _paragraph_limits(self, draft, description, pending):
        """
        A goal whose own words state no limit, given it by ONE other sentence
        of the paragraph (Gate's question 1, answered yes narrowly, 11 October
        2026; held-out 1's H20: "The wall may not go above 480 K. ... - does it
        hold?" with the model quoting "does it hold"). All of: the sentence
        names the goal's body (body_relevance) and its quantity - by its word,
        or by a unit that converts into the quantity's unit where no other goal
        on that body takes that unit; it states the limit by the rule the
        goal's own sentence is read by, and is no question; it is the only
        such sentence (two - neither, named); the goal is the draft's only one
        on that quantity and body; the review quotes that sentence.
        """
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", description)
                     if s.strip()]
        regions = {region.name: region for region in self.spec.region_list()}
        for goal, own in pending:
            if goal.limit is not None or len(goal.where) != 1 \
                    or goal.where[0] not in regions:
                continue
            region = regions[goal.where[0]]
            if any(other is not goal and other.quantity == goal.quantity
                   and set(other.where) & set(goal.where)
                   for other in draft.goals):
                continue
            entry = g4catalog.quantity(goal.quantity)
            unit = entry.unit if entry else ""
            unit_says_it = bool(unit) and not any(
                other is not goal and set(other.where) & set(goal.where)
                and g4catalog.quantity(other.quantity) is not None
                and g4catalog.quantity(other.quantity).unit == unit
                for other in draft.goals)
            found = []
            for sentence in sentences:
                if own and quoted_in(own, sentence):
                    continue
                if sentence.endswith("?") or _asks_before(sentence, len(sentence)):
                    continue
                if body_relevance(sentence, region) <= 0:
                    continue
                # A sentence that also names another body of the system is
                # that body's as much as this goal's: not read for it, named
                # (Reviewer's Y2: "The coolant next to the wall must stay above
                # 300 K" was drafted onto the Wall).
                others = [name for name, other in regions.items()
                          if other is not region
                          and body_relevance(sentence, other) > 0]
                named = stated_goal_quantity(sentence)
                says_quantity = bool(named) and (
                    named == goal.quantity
                    or named.split("_")[0] == goal.quantity.split("_")[0])
                limit = own_limit(sentence, sentence, goal.quantity)
                if limit is None:
                    continue
                if not says_quantity and not (unit_says_it
                                              and limit["value"] is not None):
                    continue
                if others:
                    limit = dict(limit, sense=None,
                                 why=f"the sentence names another body "
                                     f"({', '.join(others)}) - its limit is not "
                                     "this goal's")
                found.append((sentence, limit))
            if not found:
                continue
            if len(found) > 1:
                written = ", ".join(limit["written"] for _s, limit in found)
                stated = {"value": None, "unit": unit,
                          "phrase": " / ".join(s for s, _l in found),
                          "written": written, "sense": None,
                          "why": f"two limits for one goal ({written}) - a goal "
                                 "holds one limit; say which, or ask for two "
                                 "goals"}
            else:
                sentence, stated = found[0]
                stated = dict(stated, phrase=sentence.rstrip(".!"))
            limit = None
            if stated["sense"] and not stated["why"]:
                limit = {"sense": stated["sense"], "value": stated["value"]}
                trial = copy.deepcopy(goal)
                trial.limit = limit
                problems = g4study.limit_problems(trial)
                if problems:
                    stated = dict(stated, why="; ".join(problems))
                    limit = None
            if limit is not None:
                goal.limit = limit
                draft.limit_notes[goal.id] = stated["phrase"]
                # F11's line was written before the goal had a limit of its own.
                draft.warnings = [
                    w.replace("Confirm it for this system, or remove the limit, "
                              "before relying on pass or fail.",
                              "It is shown beside your limit and does not judge "
                              "the goal; remove it if it is not one you want to "
                              "see.")
                    if w.startswith(f"Limit {goal.against} on goal "
                                    f"{goal.quantity}:") else w
                    for w in draft.warnings]
                continue
            unit_text = f" {unit}" if unit else ""
            what = (f"{stated['value']:g}{unit_text}"
                    if stated["value"] is not None else stated["written"])
            draft.unplaced_limits.append({
                "quantity": goal.quantity, "where": list(goal.where),
                "value": stated["value"], "unit": unit,
                "phrase": stated["phrase"], "differs_from": goal.against,
                "offer": "", "why": stated["why"]})
            draft.named_quotes.append(stated["phrase"])
            draft.warnings.append(
                f'Not applied: your limit "{stated["phrase"]}" - {what} on '
                f"{goal.quantity} in {', '.join(goal.where)}: {stated['why']}. "
                "Set the limit yourself on the goals step.")

    def _goal_moment(self, entry, quantity, quote, description, draft):
        """
        The goal's moment in seconds, or None (L1's class: J06's 1500 s for
        "a quarter of an hour" and H22's 180 days for "15 years" were kept as
        the model wrote them). The times its own quote states are read as the
        run length's are (duration_in_request): the model's moment is kept
        where it is one of them; where the quote states one other, that one is
        used and said, as a load's quoted number is; where it states several,
        none is chosen. A quote that states no time: the model's moment
        stands only where it is a time the paragraph states ("at the end" of
        "a one-minute run"); otherwise the goal has no moment, said.
        """
        at = duration_seconds(entry.get("at_seconds"), None)
        if at is None:
            return None

        def times(text):
            # "a one-minute run" is "a one minute run" to the reader
            text = re.sub(r"(?<=\w)-(?=(?:second|minute|hour|day|week|month"
                          r"|year)s?\b)", " ", text or "", flags=re.IGNORECASE)
            out = []
            for phrase, kind in stated_numbers(text):
                seconds = (duration_in_request(phrase, text)
                           if kind == "time" else None)
                if seconds is not None and not any(_close(seconds, s)
                                                   for _p, s in out):
                    out.append((phrase, seconds))
            return out

        own = times(quote) if quote else []
        if any(_close(at, seconds) for _p, seconds in own):
            return at
        if len(own) == 1:
            phrase, seconds = own[0]
            draft.repairs.append(
                f"Goal {quantity}: the model put it at {_time_text(at)}, but "
                f'its words say "{phrase}" ({_time_text(seconds)}). Using '
                f"{_time_text(seconds)}.")
            return seconds
        if not own and any(_close(at, seconds)
                           for _p, seconds in times(description)):
            return at
        draft.warnings.append(
            f"Goal {quantity}: the moment {_time_text(at)} the model gave it "
            "is not a time your description states"
            + (" (its words state " + ", ".join(f'"{p}"' for p, _s in own)
               + ")" if own else "")
            + ", so the goal has no moment. Set one yourself if you mean one.")
        return None

    def _read_reduce(self, entry, quantity, where, against, description,
                     draft, evidence=""):
        """
        The goal's reduction as g4reduce writes it, or "" and why (S7). Held
        to what the request and the system say: a form g4reduce parses and
        autofill offers; bodies to reduce over; a face each body has and the
        request names; a limit quoted with its unit, in the quantity's own
        unit (g4reduce converts none); a bare share only with a level - the
        user's own not_above limit in the goal's words (C3), or a maximum
        criterion on the goal.
        """
        raw = _text(entry.get("reduce"), 80)
        if not raw:
            return ""

        def refuse(why):
            draft.warnings.append(
                f"Goal {quantity}: the rule {raw!r} was not kept - {why} The "
                "goal asks for the body's own number; set the rule yourself "
                "if it is the one you mean.")
            return ""

        try:
            how = g4reduce.parse(raw)
        except g4reduce.ReductionError as e:
            return refuse(f"{e}.")
        if how.operator not in REDUCE_OPERATORS:
            return refuse(f"{how.operator} is not offered here; it needs a "
                          "place in metres in the field's own frame.")
        if not where:
            return refuse("a rule is asked of a body's field, and the goal "
                          "names no body.")
        if how.face is not None:
            for body in where:
                faces = body_faces(self.spec, body)
                if how.face not in faces:
                    return refuse(f"{body} has no face {how.face!r} (its faces: "
                                  f"{', '.join(faces) or 'none named'}).")
            if how.face.casefold() not in description.casefold():
                return refuse(f"the description does not name the face "
                              f"{how.face!r}.")
        if how.operator in g4reduce.OVER:
            entry_q = g4catalog.quantity(quantity)
            unit = entry_q.unit if entry_q else ""
            if how.limit is None:
                crit = g4catalog.criterion(against) if against else None
                yours = own_limit(description, evidence, quantity) \
                    if evidence else None
                if (yours is not None and yours["sense"] == "not_above"
                        and not yours["why"]):
                    pass                # the level is your limit (C3)
                elif crit is None or crit.quantity != quantity \
                        or crit.compare != "max":
                    return refuse(f"a bare {how.operator} takes its limit from "
                                  "your own not_above limit or a maximum "
                                  "criterion on the goal, and the goal has "
                                  "neither.")
            else:
                if how.unit != unit:
                    return refuse(f"its limit is in {how.unit or 'no unit'}, "
                                  f"and {quantity} is in {unit}; nothing here "
                                  "converts it.")
                stated = [float(m.group(1)) for m in re.finditer(
                    _unit_pattern(unit),
                    _decimal_commas(description,
                                    reads_as_turkish(description)))]
                if not any(_close(value, how.limit) for value in stated):
                    return refuse(f"the description does not state "
                                  f"{how.limit:g} {unit}.")
        return how.text()

    # -- pass 2: conditions and the clock ------------------------------------
    def _stage_conditions(self, description, draft, names):
        names_line = ", ".join(names) or "(there are none - always use [])"
        spec = g4catalog.study_type(draft.study_type)
        schema = {
            "type": "object",
            "properties": {
                "loads": {"type": "array", "items": {
                    "type": "object",
                    "properties": {
                        "load": {"type": "string",
                                 "enum": [e.id for e in g4catalog.LOADS]},
                        "where": {"type": "array", "items": {"type": "string"}},
                        "value": {"type": "number"},
                        "note": {"type": "string"},
                    },
                    "required": ["load", "value", "note"]}},
                "t_end_seconds": {"type": "number"},
                "t_end_note": {"type": "string"},
                "samples": {"type": "integer"},
            },
            "required": ["loads", "t_end_seconds", "t_end_note"],
        }

        prompt = f"""Work out what is being done to this system from outside, and
over how long.

THE REQUEST
{description}

THE BODIES THAT EXIST
{body_list(self.spec)}

THE ONLY LEGAL VALUES FOR `where` - copy one of these exactly, or use []
{names_line}

EXTERNAL CONDITIONS - `load` must be one of these ids
{load_list()}

THE SHAPE TO ANSWER IN
This example is about a completely different system - a lamp filament being
driven for ten minutes. It is here to show the shape only. Every id and every
number in it is made up. Do not copy any of them.

{{
  "loads": [
    {{"load": "current", "where": ["Filament"], "value": 0.8,
      "note": "driven at 0.8 A"}}
  ],
  "t_end_seconds": 600.0,
  "t_end_note": "for ten minutes",
  "samples": 100
}}

Rules for this pass:
  - Answer about THE REQUEST, not about the example. If the request says
    nothing about a current, there is no current.
  - Go through THE REQUEST looking for a number with a unit, and put each one
    that matches a condition in the list into `loads`. A neutron flux of
    1e14 n/cm2/s is `neutron_flux` at 1e14. 155 bar is `ambient_pressure` at
    15500000. 300 C is not a load at all - a temperature belongs to a body.
  - `note` must quote the words in THE REQUEST that the number came from, so a
    person can check it. If you cannot quote them, you invented the number and
    should not include it at all.
  - `value` is a plain number in the unit named in the list. 10 Gy/s is 10.
    Never write the unit into the number, and never leave a stated number out
    because it seemed obvious.
  - Copy digits and exponents exactly as written. 1e14 is 1e14, not 1e8 and not
    1e13. Check each number against the request once more before answering.
  - Do not add a condition the request does not state. If the request states a
    pressure, use that one. If it says nothing about pressure, omit pressure;
    a plausible reactor default is still an invented input.
  - `where` empty means every body. Only name a body from the list above.
  - `t_end_seconds` is how long the question is about: "over forty years" is
    1262304000. {'This study does not need a clock, so any sensible value will do.' if spec and not spec.clock else 'Get this right - it sets the whole run.'}
  - `t_end_note` must quote the words in THE REQUEST that set that duration.
    If no duration is stated, use an empty string and a conservative one-hour
    default for `t_end_seconds`; do not invent a reactor lifetime.
  - `samples` only matters for studies that sample; 100 is a normal number.
"""
        data = self._ask(prompt, schema, "the conditions", draft)

        load_ids = [e.id for e in g4catalog.LOADS]
        seen_loads = set()
        for entry in data.get("loads") or []:
            if not isinstance(entry, dict):
                continue
            load_id = _snap(entry.get("load"), load_ids)
            if not load_id:
                draft.repairs.append(
                    f"Dropped the external condition {entry.get('load')!r} - "
                    f"there is no such thing in the catalog.")
                continue
            value = _number(entry.get("value"))
            if value is None:
                draft.repairs.append(
                    f"Dropped {load_id}: {entry.get('value')!r} is not a number.")
                continue
            where, unknown = [], []
            for raw in _bodies_given(entry.get("where")):
                snapped = _snap(_text(raw, 40), names)
                if snapped:
                    where.append(snapped)
                else:
                    unknown.append(_text(raw, 40))

            # Held, never moved (F6): a name that is no body, or a body that
            # cannot receive this condition, is not replaced by every body or
            # by the bodies that can. Decided once the number is checked.
            applicable = applicable_load_bodies(load_id, self.spec)
            unfit = [name for name in where if name not in applicable]
            where = [name for name in where if name not in unfit]

            # Where the request states the number in this load's own unit, it
            # is the request that is right. Getting an exponent wrong while
            # quoting the correct phrase is the one mistake a small model makes
            # that looks completely plausible on the review page.
            note = _text(entry.get("note"), 160)
            spec = g4catalog.load(load_id)

            token = ambiguous_number(note, description) \
                if quoted_in(note, description) else ""
            if token:
                rest = note[note.find(token) + len(token):]
                rest = rest.split(",")[0].split(";")[0].rstrip()
                draft.warnings.append(
                    f'Not applied: {spec.label if spec else load_id} "{note}" - '
                    f"{token} can be read two ways here, so neither is used "
                    f"(nor the {value:g} the model read). Write it as "
                    f"{_two_ways(token, rest)}.")
                continue
            stated = stated_load_value(load_id, note, description)
            if stated is None and not load_has_evidence(load_id, note, description):
                draft.repairs.append(
                    (f"Dropped {spec.label if spec else load_id}: {value:g} "
                     f"{spec.unit if spec else ''} was not stated in your "
                     f"description. Add it explicitly if it is real."
                     + (f" It was also put on {', '.join(map(repr, unknown))},"
                        " which is no body here." if unknown else ""))
                    .replace("  ", " "))
                continue
            if stated is None:
                # A word, not a number (L1's class): "vacuum" or "atmospheric"
                # backs its own number only, not the one the model wrote.
                meant = word_load_value(load_id, note)
                if meant is None or not _close(meant, value):
                    draft.repairs.append(
                        f"Dropped {spec.label if spec else load_id}: "
                        f"{value:g} {spec.unit if spec else ''} - \"{note}\" "
                        "names the condition but not that number"
                        + (f" (it means {meant:g} {spec.unit if spec else ''})"
                           if meant is not None else "")
                        + ". Add the number explicitly if it is real.")
                    continue
            if (load_id == "heat_load"
                    and re.search(r"\brated\b.*\bpower\b|\bthermal power\b",
                                  note, re.IGNORECASE)):
                draft.repairs.append(
                    f"Dropped Heating power: {value:g} W describes rated "
                    "reactor power, not an external heat load. It is offered "
                    "to the selected reactor method instead.")
                continue
            dotted = thousand_apart(note, value, stated)
            if dotted:
                draft.warnings.append(
                    f'Not applied: {spec.label if spec else load_id} "{note}" '
                    f"- {dotted} reads as {stated:g} {spec.unit} as written, "
                    f"and the model read {value:g} {spec.unit}: a thousand "
                    "apart, so neither is used. Write it as "
                    f"{_two_ways(dotted)}.")
                draft.named_quotes.append(note)
                continue
            if stated is not None and not _close(stated, value):
                draft.repairs.append(
                    f"{load_id}: it wrote {value:g} but the words it quoted say "
                    f"{stated:g} {spec.unit}. Using {stated:g}.")
                value = stated

            if unknown or unfit:
                label = spec.label if spec else load_id
                reasons = []
                if unknown:
                    reasons.append(
                        f"there is no body called {', '.join(map(repr, unknown))}")
                if unfit:
                    reasons.append(f"{', '.join(unfit)} cannot receive it")
                draft.unplaced_loads.append({
                    "load": load_id, "value": value, "note": note,
                    "names": unknown + unfit, "why": "; ".join(reasons),
                    "could": sorted(applicable)})
                draft.warnings.append(
                    f"Not placed: {label} {value:g} {spec.unit if spec else ''}"
                    f" (\"{note}\") - " + "; ".join(reasons) + ". "
                    + (f"It can be applied to {', '.join(sorted(applicable))}. "
                       if applicable else "")
                    + "Name the bodies; it was not spread over others.")
                if not where:
                    continue

            key = (load_id, tuple(sorted(set(where))))
            if key in seen_loads:
                draft.repairs.append(
                    f"Dropped a duplicate {spec.label if spec else load_id}.")
                continue
            seen_loads.add(key)
            draft.loads.append(g4study.Applied(
                load=load_id, where=where, value=value, note=note))

        self._timed_loads(description, draft)
        self._place_bodyless(description, draft)

        draft.clock_note = _text(data.get("t_end_note"), 160)
        stated_end = duration_in_request(draft.clock_note, description)
        t_end = duration_seconds(data.get("t_end_seconds"), 3600.0)
        # A duration that times a switch, or a timed load's own time, is not
        # how long the run is (after the held-out, C: H15 ran 40 s from "40
        # saniye geçince güç kesiliyor" while "İki dakika" stood beside it).
        # Judged on the clause of the duration the quote is read for, not the
        # whole quote: "60 saniye boyunca 5 kW ile ısıt; ısıtıcı 20 saniye
        # sonra devreden çıkıyor" is read as 60 s, whose clause switches
        # nothing (T05). The paragraph's one other duration, outside any
        # switching clause, is the candidate - said; with none or several,
        # the default - named.
        read = next((phrase for phrase, kind in stated_numbers(draft.clock_note)
                     if kind == "time" and stated_end is not None
                     and _close(duration_in_request(phrase, description) or -1,
                                stated_end)), "")
        switch_quotes = [item["quote"] for item in draft.timed_loads]
        # By structure first (after held-out 2): when the question's own
        # clause states a duration, read or not, it is the run length's only
        # candidate - a duration elsewhere never replaces it (J02 ran 75 s
        # from "75 saniye sonra ısıtma duruyor" while the question said "Beş
        # dakikanın sonunda"). Read: used, and a different quote of the
        # model's said. Not read, or several: the default, named.
        asked = self._asked_durations(description, draft)
        if len(asked) == 1:
            seconds = duration_in_request(asked[0], description)
            if seconds is not None:
                if draft.clock_note and not quoted_in(asked[0], draft.clock_note):
                    draft.repairs.append(
                        f'The run length is the question\'s own, "{asked[0]}" '
                        f'({_time_text(seconds)}) - not "{draft.clock_note}".')
                draft.clock_note, stated_end, t_end = asked[0], seconds, seconds
            else:
                draft.warnings.append(
                    f'The question states its run length as "{asked[0]}", '
                    "which could not be read; the one-hour default is used. "
                    "Set the clock yourself.")
                draft.clock_note, stated_end = "", None
        elif len(asked) > 1:
            draft.warnings.append(
                "The question states more than one time ("
                + ", ".join(f'"{a}"' for a in asked) + "); none is taken as "
                "the run length. Set the clock yourself.")
            draft.clock_note, stated_end = "", None
        elif stated_end is not None and (
                SWITCHING.search(_clause_of(read, draft.clock_note)
                                 if read else draft.clock_note)
                or any(quote and (read or draft.clock_note) in quote
                       for quote in switch_quotes)):
            refused = draft.clock_note
            others = [phrase for phrase, kind in stated_numbers(description)
                      if kind == "time" and phrase not in refused
                      and not SWITCHING.search(_clause_of(phrase, description))
                      and duration_in_request(phrase, description)]
            others = list(dict.fromkeys(others))
            if len(others) == 1:
                stated_end = duration_in_request(others[0], description)
                draft.repairs.append(
                    f'The run length is not taken from "{refused}" - that '
                    "times a switch, not the run. Using "
                    f'"{others[0]}" ({_time_text(stated_end)}), the '
                    "description's other duration.")
                draft.clock_note = others[0]
                t_end = stated_end
            else:
                draft.warnings.append(
                    f'The run length is not taken from "{refused}" - that '
                    "times a switch, not the run - and "
                    + ("no other duration is stated"
                       if not others else
                       "the description states more than one other ("
                       + ", ".join(f'"{o}"' for o in others) + ")")
                    + ", so none is chosen. Set the clock yourself.")
                draft.clock_note = ""
                stated_end = None
        if stated_end is not None and not _close(stated_end, t_end):
            draft.repairs.append(
                "The model wrote a run length of %s, but its quote says %s. "
                "Using the quoted duration."
                % (_time_text(t_end), _time_text(stated_end)))
            t_end = stated_end
        elif stated_end is None and not is_blank(self.study):
            draft.notes.append(
                "No run length could be verified in your description, so the "
                "study keeps its own clock.")
            t_end = 3600.0
        elif stated_end is None:
            draft.warnings.append(
                "No run length could be verified in your description; the "
                "one-hour default is used. Set the clock deliberately before "
                "running this.")
            t_end = 3600.0
        draft.clock_stated = stated_end is not None
        if not t_end or t_end <= 0:
            t_end = 3600.0
            draft.repairs.append("The run length made no sense, so it is 1 hour.")
        # Not asked for at all any more. "Divide forty years by two hundred" is
        # arithmetic, and arithmetic is the thing a small model is worst at: it
        # came back with ten points one way and fourteen thousand the other, so
        # the one number it was contributing was the one that had to be
        # recomputed every time. Two hundred points is a readable plot.
        #
        # This is a plotting rule and it carries no physics, which is why
        # `_check_clock` exists: it is the same number for a twenty-second run
        # and a forty-year one, and only one of those can be resolved.
        every = t_end / 200.0
        dt = every
        draft.clock = {"t_start": 0.0, "t_end": t_end, "dt": dt,
                       "output_every": every}
        # The model's count only where the paragraph writes it (L1's class,
        # site 13): it came with no quote and was set on a blank study.
        samples = _number(data.get("samples"))
        if samples and 1 <= samples <= 100000:
            own = (self.study.samples if not is_blank(self.study)
                   else g4study.Study().samples)
            if any(_close(float(int(samples)), count)
                   for count in stated_samples(description)):
                draft.samples = int(samples)
            elif int(samples) != own:
                draft.notes.append(
                    f"Samples: the model's {int(samples)} is not a count your "
                    f"description states, so the study's own, {own}, stands.")

    # -- a quoted clear: named, never applied (F4) -----------------------------
    # English, to the end of its clause; Turkish, the object and the verb in
    # its imperative forms only - a bare "sil" begins "silindir" (cylinder).
    # A clear needs an object it removes (after held-out 2): a word after the
    # English verb, a word before the Turkish one. "çıkar" is out: "kaç
    # dereceye çıkar" (how high does it rise) and "yükünü çıkar" (take the
    # load out) differ only by case endings a nominative noun can share -
    # no clean rule, so it is not read (DOES_NOT_DO).
    CLEAR = (
        r"\b(?:remove|delete|drop|clear|get\s+rid\s+of|take\s+(?:out|away|off)"
        r"|no\s+longer\s+(?:apply|use|include))\b(?=\s+(?!and\b)\w)"
        r"(?:(?!\s+and\b)[^.;!?,])*",
        r"(?:[^\s.;!?,]+\s+){1,3}?(?:kaldır|sil)(?:ın|ınız|in|iniz|ılsın"
        r"|insin)?(?![\w])",
    )

    def _read_clears(self, description, draft):
        """
        A description that asks for something to be taken away - "remove the
        heat load", "ısı yükünü kaldır" - is not applied: a draft adds and
        updates, and nothing is cleared (Gate's F4 ruling). It is named, with
        its words, so the ask is never silently dropped; removing it is the
        user's, on the page where it is.
        """
        for pattern in self.CLEAR:
            for match in re.finditer(pattern, description, re.IGNORECASE):
                quote = match.group(0).strip(" ,")
                if not quote or quote in draft.clears:
                    continue
                if re.search(r"\bto\s+[-+]?\d", quote):
                    continue        # "drop the pressure to 1 bar" is a change
                draft.clears.append(quote)
                draft.warnings.append(
                    f'Not applied: "{quote}" asks for something to be removed. '
                    "A description does not clear anything from the study; "
                    "remove it yourself where it is.")

    # -- a load with a time: on a schedule, or named (F10) ---------------------
    # "trips off after 20 seconds", "switches on after 5 minutes", and the
    # Turkish "20 saniye sonra devreden çıkıyor" / "devreye giriyor": the
    # edge, and the words that say when.
    # English: the edge word itself - "(trips|switches|goes|comes back) off/on
    # after/at T" - so "on at 10 s and off at 30 s" is read as two edges.
    # Turkish: at most three words before "sonra", so a second time in the
    # sentence is not swallowed into the first.
    _TR_WHEN = (r"(?P<when>(?:(?:\d[.,]\d|[^\s,.;])+\s+){0,2}"
                r"(?:\d[.,]\d|[^\s,.;])+)")
    SWITCH = (
        (None, r"\b(?P<edge>on|off)\s+(?:after|at)\s+"
               r"(?P<when>(?:\d[.,]\d|[^,.;])+?)(?=[,.;]|$|\s+and\b)"),
        ("off", _TR_WHEN + r"\s+sonra\s+(?:devreden\s+\w+|kapan\w*"
                r"|durdurul\w*|kesil\w*)"),
        ("on", _TR_WHEN + r"\s+sonra\s+(?:devreye\s+\w+|açıl\w*"
               r"|çalışmaya\s+başla\w*)"),
    )
    SCHEDULES = {"heat_load": "heat_load/profile",
                 "dose_rate": "dose_schedule/profile"}

    def _timed_loads(self, description, draft):
        """
        A stated load whose own sentence says it switches on or off at a
        stated time is taken out of the constant loads and held for a
        schedule (F10): left constant, it would be on for the whole run, the
        one thing the request says it is not. Every number is the request's:
        the load's from its quote, the time from the words that state it.
        """
        sentences = re.split(r"(?<=[.!?])\s+", description)
        kept = []
        for load in draft.loads:
            sentence = next((s for s in sentences
                             if load.note and quoted_in(load.note, s)), "")
            found, seen = [], set()
            for fixed, pattern in self.SWITCH:
                for match in re.finditer(pattern, sentence, re.IGNORECASE):
                    edge = fixed or match.group("edge").lower()
                    when = duration_in_request(match.group("when"), description)
                    if when is not None and (edge, when) not in seen:
                        seen.add((edge, when))
                        found.append((edge, when, match.group(0).strip()))
            if not found:
                kept.append(load)
                continue
            spec = g4catalog.load(load.load)
            quote = "; ".join(q for _e, _w, q in found)
            found.sort(key=lambda item: item[1])
            edges = [edge for edge, _w, _q in found]
            if edges == ["off"]:
                params = {"shape": "constant", "value": load.value,
                          "stop": found[0][1]}
            elif edges == ["on"]:
                params = {"shape": "step", "value": load.value,
                          "start": found[0][1], "baseline": 0.0}
            elif edges == ["on", "off"]:
                # On, then off: a pulse that holds both times.
                params = {"shape": "pulse", "value": load.value,
                          "start": found[0][1],
                          "width": found[1][1] - found[0][1], "baseline": 0.0}
            else:
                # Any other run of times is not one the schedule holds: named,
                # and not left on as a constant either (Gate, on cd45fe7).
                params = None
            edge = "/".join(edges)
            when = found[0][1]
            draft.timed_loads.append({
                "load": load.load, "where": list(load.where),
                "value": load.value, "note": load.note, "quote": quote,
                "edge": edge, "at": when, "params": params,
                "choice": (self.SCHEDULES.get(load.load, "")
                           if params is not None else ""),
                "label": (f"{spec.label if spec else load.load} "
                          f"{load.value:g} {spec.unit if spec else ''}, "
                          + ", ".join(f"{e} at {_time_text(w)}"
                                      for e, w, _q in found)),
                "placed": False})
        draft.loads = kept

    def _asked_durations(self, description, draft):
        """The time phrases of the question's own clause (after held-out 2),
        outside any switching clause: for each goal whose words are quoted,
        the clauses of its sentence its words touch - split at ; , and at
        while / when / whereas / iken, not at "and" ("at 5 minutes and at 10
        minutes" is one ask); with no goal quoted, the sentences that ask
        (end in "?"). A goal's clause, not its whole sentence: "...with a
        neutron generation time of 40 microseconds, ... show neutron power
        ..." holds a property's time, not the run's (the frozen E08)."""
        sentences = re.split(r"(?<=[.!?])\s+", description)
        notes = [note for note in (draft.goal_notes.get(goal.id, "")
                                   for goal in draft.goals)
                 if note and quoted_in(note, description)]
        texts = []
        for note in notes:
            for sentence in sentences:
                if not quoted_in(note, sentence):
                    continue
                for clause in re.split(r";\s*|,(?=\s)\s*|\s+(?:while|whilst|when"
                                       r"|whereas|iken)\s+", sentence):
                    bare = clause.strip(" .?!")
                    if bare and (quoted_in(bare, note) or quoted_in(note, clause)):
                        texts.append(clause)
        if not notes:
            texts = [s for s in sentences if s.rstrip().endswith("?")]
        found = []
        for text in texts:
            for phrase, kind in stated_numbers(text):
                if (kind == "time" and phrase not in found
                        and not SWITCHING.search(_clause_of(phrase, text))):
                    found.append(phrase)
        return found

    def _place_bodyless(self, description, draft):
        """
        A constant load the model gave no body is never left on every body
        unsaid (after the held-out, A: "Heating power: 3000 W in every body"
        for "The wall is heated with 3 kW"). Where only one body can take it,
        that one. Otherwise its words decide, read as F6 reads a goal's
        (body_relevance): its own clause first, then its sentence - one body
        named, there, said; several, those, with a warning; none, not applied:
        held, and asked under "Needs your attention" with its number.
        """
        sentences = re.split(r"(?<=[.!?])\s+", description)
        kept = []
        for load in draft.loads:
            applicable = sorted(applicable_load_bodies(load.load, self.spec))
            if load.where or not applicable:
                kept.append(load)
                continue
            if len(applicable) == 1:
                load.where = applicable
                kept.append(load)
                continue
            sentence = next((s for s in sentences
                             if load.note and quoted_in(load.note, s)), "")
            # Its own clause: split at ; , (before a space), "and" / "ve",
            # and while / whilst / when / whereas / iken (after held-out 2:
            # J20's "...below 150 MPa while the coolant is held at 15 MPa"
            # put the pressure on both bodies its sentence names).
            clauses = [c for c in re.split(
                r";\s*|,(?=\s)\s*|\s+(?:and|ve|while|whilst|when|whereas|iken)\s+",
                sentence) if load.note and quoted_in(load.note, c)]
            regions = [r for r in self.spec.region_list() if r.name in applicable]
            named = []
            for text in clauses[:1] + [sentence]:
                scores = [(body_relevance(text, r), r.name) for r in regions]
                best = max((score for score, _n in scores), default=0)
                named = [n for score, n in scores if score == best and score > 0]
                if named:
                    break
            spec = load.spec()
            label = spec.label if spec else load.load
            unit = spec.unit if spec else ""
            if len(named) == 1:
                load.where = named
                draft.notes.append(
                    f'{label} {load.value:g} {unit} ("{load.note}") is put on '
                    f"{named[0]}, the body its words name - the model named "
                    "none.")
                kept.append(load)
            elif named:
                load.where = named
                draft.warnings.append(
                    f'{label} {load.value:g} {unit} ("{load.note}") is put on '
                    f"{', '.join(named)} - the bodies its sentence names; the "
                    "model named none. Check that each one takes it.")
                kept.append(load)
            else:
                draft.unplaced_loads.append({
                    "load": load.load, "value": load.value, "note": load.note,
                    "names": [], "why": "no body is named for it",
                    "could": applicable})
                draft.named_quotes.append(load.note)
                draft.warnings.append(
                    f'Not applied: {label} {load.value:g} {unit} '
                    f'("{load.note}") - no body is named for it, and '
                    f"{len(applicable)} here can take it "
                    f"({', '.join(applicable)}). It was not put on all of "
                    "them; name the body.")
        draft.loads = kept

    def _place_timed(self, draft, holes):
        """Answer, for each timed load, the question that offers its schedule
        method, with the request's numbers; name what cannot be put there.
        Returns the questions still to ask."""
        left = list(holes)
        for item in draft.timed_loads:
            choice = item["choice"]
            cap_id, _, method_id = choice.partition("/")
            taken = [hole for hole in left
                     if (cap_id, method_id) in {(c, m) for c, m, _l in hole.options}
                     and (not item["where"] or hole.where in item["where"])]
            if not choice or not taken:
                draft.warnings.append(
                    f"Not placed: {item['label']} (\"{item['note']}\"; "
                    f"\"{item['quote']}\") - "
                    + ("these times are not one schedule the method holds "
                       "(on then off is; this is not)" if item.get("params")
                       is None else "nothing here follows a schedule for it")
                    + ". It was not kept on for the whole run; set it "
                    "yourself.")
                continue
            for hole in taken:
                left.remove(hole)
                draft.answers.append((
                    hole, choice,
                    f'the request times it; from "{item["quote"]}"'))
            draft.method_params.setdefault(choice, {}).update(item["params"])
            draft.parameter_notes.setdefault(choice, {}).update(
                {name: (item["note"] if name == "value" else item["quote"])
                 for name in item["params"]})
            item["placed"] = True
        return left

    # -- pass 3: the method choices the resolver raises ----------------------
    def _stage_methods(self, description, draft):
        """
        Resolve a throwaway study, and answer what it asks.

        Throwaway matters. The resolver's questions depend on the goals, so they
        cannot be known before the first two passes have been read - and the
        user has not agreed to anything yet, so nothing they can see may be
        touched to find out. Resolving reads the geometry and writes only to the
        study it is called on, which is why the real spec can be used directly.
        """
        try:
            scratch = self._scratch()
            apply(draft, scratch, with_answers=False, with_model=False)
            scratch.resolve(g4catalog.SystemView(self.spec))
        except Exception as e:
            draft.stages["methods"] = f"failed: {e}"
            draft.notes.append(
                f"Could not work out the method choices in advance ({e}). The "
                f"interview will ask them one at a time.")
            return

        holes = [hole for hole in scratch.open if not hole.answered()]
        # What the resolver leaves to the user is not put to the model at all:
        # it stays asked, and the audit reports it as required.
        holes = [hole for hole in holes if not users_own(hole)]
        holes = self._place_timed(draft, holes)
        unresolved = []
        for hole in holes:
            grounded = self._goal_provider_choice(hole, draft)
            if grounded:
                choice, evidence = grounded
                draft.answers.append((
                    hole, choice,
                    f'the requested phenomenon is explicit; from "{evidence}"'))
            else:
                unresolved.append(hole)
        holes = unresolved
        if not holes:
            return
        self.log(f"It raised {len(holes)} question"
                 f"{'' if len(holes) == 1 else 's'}. Answering them.")

        # Four at a time. A detailed reactor can raise dozens of questions;
        # putting all of them in one 8k context silently truncates the tail and
        # makes the first answer influence every later one.
        for start in range(0, len(holes), 4):
            batch = holes[start:start + 4]
            if len(holes) > 4:
                self.log("Answering method questions %d-%d of %d."
                         % (start + 1, start + len(batch), len(holes)))
            self._answer_method_batch(description, draft, batch)

    @staticmethod
    def _goal_provider_choice(hole, draft):
        """Resolve cross-phenomenon ambiguity only from explicit goal words."""
        options = list(getattr(hole, "options", ()) or ())
        if len({cap for cap, _method, _label in options}) < 2:
            return None
        sources = []
        for goal in draft.goals:
            same_place = (not goal.where or hole.where in goal.where)
            if goal.quantity == hole.quantity and same_place:
                source = draft.goal_notes.get(goal.id, "")
                if source:
                    sources.append(source)
        if not sources:
            return None
        scored = {}
        for cap_id, _method_id, _label in options:
            cap = g4catalog.capability(cap_id)
            score = 0
            for source in sources:
                lowered = source.lower().replace("-", " ")
                for keyword in (cap.keywords if cap else []):
                    key = keyword.lower().replace("-", " ")
                    if re.search(r"\b" + re.escape(key) + r"\b", lowered):
                        score += 2 if " " in key else 1
            scored[cap_id] = max(scored.get(cap_id, 0), score)
        best = max(scored.values(), default=0)
        winners = [cap_id for cap_id, score in scored.items()
                   if score == best and score > 0]
        if len(winners) == 1:
            return winners[0], sources[0]
        return None

    def _answer_method_batch(self, description, draft, holes):
        listing = []
        for index, hole in enumerate(holes):
            spec = g4catalog.quantity(hole.quantity)
            unit = f" [{spec.unit}]" if spec and spec.unit else ""
            listing.append(f"\nQUESTION {index}: {hole.question}")
            listing.append(f"  it is about: {hole.quantity}{unit}"
                           + (f" in {hole.where}" if hole.where
                              and hole.where != g4study.GLOBAL else ""))
            if hole.why:
                listing.append(f"  asked because: {hole.why}")
            if not hole.blocking:
                listing.append("  it is allowed to be nothing, which means zero")
            for cap_id, method_id, label in hole.options:
                cap = g4catalog.capability(cap_id)
                method = cap.method(method_id) if cap else None
                extra = ""
                if method is not None:
                    extra = f" [{method.tier}, {method.cost}"
                    extra += "" if method.ready() else ", not built yet"
                    extra += "]"
                listing.append(f"  choice \"{cap_id}/{method_id}\": {label}{extra}")
                if method is not None and method.params:
                    listing.append("    settings (include only values stated "
                                   "in the request):")
                    for param in method.params:
                        unit = f" {param.unit}" if param.unit else ""
                        choices = ("; choices: " + ", ".join(param.choices)
                                   if param.choices else "")
                        listing.append(
                            f"      {param.name}: {param.label}{unit}; "
                            f"default {param.default!r}{choices}; {param.help}")
            listing.append('  choice "none": leave it out of the model')
            listing.append("  or answer with a number instead, in the unit above")

        schema = {
            "type": "object",
            "properties": {
                "answers": {"type": "array", "items": {
                    "type": "object",
                    "properties": {
                        "question": {"type": "integer"},
                        "choice": {"type": "string"},
                        "value": {"type": "number"},
                        "evidence": {"type": "string"},
                        "params": {"type": "object"},
                        "param_evidence": {"type": "object"},
                        "why": {"type": "string"},
                    },
                    "required": ["question", "evidence"]}},
            },
            "required": ["answers"],
        }

        prompt = f"""The model has been set up and it raised these questions. Answer
each one.

THE ORIGINAL REQUEST
{description}

HOW DEFENSIBLE THE ANSWER HAS TO BE: {draft.rigor}
{chr(10).join(listing)}

THE SHAPE TO ANSWER IN
The two answers below are made up, and `some_capability/some_method` is not a
real choice. Copy the shape, never the content.

{{
  "answers": [
    {{"question": 0, "choice": "some_capability/some_method",
      "evidence": "exact words from the request",
      "params": {{"setting_name": 1.0}},
      "param_evidence": {{"setting_name": "exact words containing 1.0"}},
      "why": "why those words support this method"}},
    {{"question": 1, "choice": "none", "evidence": "",
      "why": "the request does not say"}}
  ]
}}

Rules for this pass:
  - Give `choice` exactly as one of the choices listed under that question,
    including the slash, or give `value` as a plain number. Never both.
  - Prefer a method to a stated number: a number has no physics behind it.
  - Prefer the cheapest method that fits the rigor. Do not choose one marked
    "not built yet" unless it is the only choice.
  - `evidence` is a short exact quote from THE ORIGINAL REQUEST that supports
    this particular method or number. If there is no such quote, choose
    "none". A plausible reactor assumption is still an assumption.
  - `params` may contain settings listed under the chosen method, and no other
    names. Include a setting only when its value is explicitly in the request.
    For each one, `param_evidence` must contain the exact quote it came from.
    Leave every other setting out; the review will identify catalog defaults.
  - "none" is a real answer for anything the request does not mention, and a
    better one than a made-up number.
  - Answer every question, in order.
"""
        try:
            data = self._ask(prompt, schema, "the method choices", draft)
        except AutofillError as e:
            draft.stages["methods"] = f"failed: {e}"
            draft.notes.append(f"The method questions went unanswered ({e}). "
                               f"The interview will ask them.")
            return

        seen = set()
        unquoted_none = 0
        for entry in data.get("answers") or []:
            if not isinstance(entry, dict):
                continue
            index = _number(entry.get("question"))
            if index is None or not 0 <= int(index) < len(holes):
                continue
            index = int(index)
            if index in seen:
                continue
            hole = holes[index]
            if users_own(hole):
                draft.repairs.append(
                    f"Did not answer '{hole.question[:120]}': it is yours to "
                    "decide, and stays asked.")
                continue
            choice = _text(entry.get("choice"), 80)
            evidence = _text(entry.get("evidence"), 160)
            quoted = bool(evidence and
                          quoted_in(evidence, description))
            answer = None
            if choice:
                legal = ["none"] + [f"{c}/{m}" for c, m, _ in hole.options]
                snapped = _snap(choice, legal)
                if snapped:
                    if snapped == "none" and hole.blocking:
                        # "Nothing" to a required question is not an answer:
                        # it is the question going away, and the study then
                        # looks complete while nothing computes what the goal
                        # asks (N1).
                        draft.warnings.append(
                            f"Left '{hole.question[:120]}' asked: it is "
                            "required, and 'nothing' would leave out what a "
                            "goal needs.")
                    elif snapped == "none" and not quoted:
                        unquoted_none += 1
                    elif snapped == "none":
                        answer = snapped
                    elif (quoted and self._method_evidence(
                            snapped, evidence, hole)):
                        answer = snapped
                    else:
                        draft.warnings.append(
                            f"Left '{hole.question}' unanswered: {snapped} was "
                            "plausible, but the quoted request did not support "
                            "that particular method.")
                else:
                    draft.repairs.append(
                        f"{hole.question} - dropped the choice {choice!r}, "
                        f"which is not one of the options.")
            if answer is None:
                value = _number(entry.get("value"))
                # Its own number, not a quote's digit (L1): "after 10
                # seconds" answered a temperature with 42.
                stated, why_not = ((None, "") if value is None else
                                   stated_answer_value(hole, value, evidence,
                                                       description))
                if stated is not None:
                    answer = stated
                elif value is not None:
                    draft.warnings.append(
                        f"Left '{hole.question}' unanswered: {value:g} - "
                        f"{why_not}.")
            if answer is None:
                continue
            seen.add(index)
            why = _text(entry.get("why"), 140)
            if quoted:
                why += ("; " if why else "") + f'from "{evidence}"'
            draft.answers.append((hole, answer, why))
            if isinstance(answer, str) and answer != "none":
                self._read_method_params(entry, answer, description, draft)
        if unquoted_none:
            # The ordinary case, summarised once rather than line by line: an
            # optional question left unanswered stays at its default anyway.
            draft.notes.append(
                f"{unquoted_none} optional question(s) the model answered "
                "'nothing' without a quote from your description are left "
                "unanswered, at their default.")

    def _read_method_params(self, entry, choice, description, draft):
        cap_id, _, method_id = choice.partition("/")
        cap = g4catalog.capability(cap_id)
        method = cap.method(method_id) if cap else None
        if method is None:
            return
        offered = {param.name: param for param in method.params}
        evidence = entry.get("param_evidence") or {}
        checked = {}
        notes = {}
        for raw_name, raw_value in (entry.get("params") or {}).items():
            name = _snap(raw_name, list(offered), cutoff=0.85)
            if not name:
                draft.repairs.append(
                    f"Dropped setting {raw_name!r} on {choice}: that method "
                    "has no such setting.")
                continue
            quote = _text(evidence.get(raw_name, evidence.get(name, "")), 160)
            quoted = bool(quote and quoted_in(quote, description))
            param = offered[name]
            numeric = param.kind in ("float", "int")
            if not quoted or (numeric and not re.search(r"\d", quote)):
                # The ordinary case, not a correction. A model offers a value
                # for every setting a method has, and a description states
                # almost none of them - so listing these one per line buries
                # the handful of real repairs under twenty that say nothing
                # happened. Counted here and summarised once.
                draft.unsupported_params.append(f"{choice}.{name}")
                continue
            # A real quote containing a number is not enough. In a transient,
            # "1.2 seconds" may be the scram time while the model assigns 1.2
            # to a trip threshold. Require the quote to identify the setting.
            cue_words = set(re.findall(
                r"[a-z0-9]+", (name.replace("_", " ") + " " + param.label).lower()))
            cue_words -= {"a", "an", "at", "by", "for", "in", "of", "on",
                          "the", "to", "value", "setting", "when"}
            quote_words = set(re.findall(r"[a-z0-9]+", quote.lower()))
            if cue_words and not cue_words.intersection(quote_words):
                draft.repairs.append(
                    f"Dropped {choice}.{name}={raw_value!r}: its quote does "
                    "not identify that setting.")
                continue
            token = ambiguous_number(quote, description) if numeric else ""
            if token:
                draft.warnings.append(
                    f'Not applied: {choice}.{name} "{quote}" - {token} can be '
                    "read two ways here, so neither is used. Write it as "
                    f"{_two_ways(token)}.")
                continue
            values = (param_values_in_quote(param, quote, description)
                      if numeric else [])
            if len(values) > 1:
                # Which of them is this setting the quote does not say (N5).
                shown = ", ".join(f"{v:g} {param.unit}" for v in values)
                draft.warnings.append(
                    f'Not applied: {choice}.{name} "{quote}" - it holds '
                    f"{len(values)} different numbers in {param.unit} "
                    f"({shown}) and does not say which is this setting, so "
                    "none is used. Set it yourself on the method step.")
                draft.named_quotes.append(quote)
                continue
            stated = stated_param_value(param, quote, description)
            dotted = (thousand_apart(quote, _number(raw_value), stated)
                      if numeric else "")
            if dotted:
                draft.warnings.append(
                    f'Not applied: {choice}.{name} "{quote}" - {dotted} reads '
                    f"as {stated:g} as written, and the model read "
                    f"{raw_value}: a thousand apart, so neither is used. Write "
                    f"it as {_two_ways(dotted)}.")
                draft.named_quotes.append(quote)
                continue
            if numeric and stated is not None:
                if not _close(float(_number(raw_value, stated)), stated):
                    draft.repairs.append(
                        f"{choice}.{name}: the model wrote {raw_value!r}, but "
                        f"its quote says {stated:g} {param.unit}. Using the "
                        "quoted value.")
                raw_value = stated
            elif numeric:
                # No number in its unit in the quote (L1's class): it was
                # kept with a "Check" line, whatever number the quote held -
                # and with no unit, its first number, in any unit.
                shown = not_converted(param.unit, quote)
                draft.repairs.append(
                    f"Dropped {choice}.{name}={raw_value!r}: its quote "
                    f'"{quote}" states '
                    + (f"{shown}." if shown else
                       f"no number in {param.unit}." if param.unit else
                       "no one bare number, and the setting has no unit."))
                continue
            elif not numeric and not quoted_in(raw_value, quote):
                draft.repairs.append(
                    f"Dropped {choice}.{name}={raw_value!r}: the claimed value "
                    "does not appear in its source quote.")
                continue
            try:
                value = param.coerce(raw_value)
            except (TypeError, ValueError) as e:
                draft.repairs.append(
                    f"Dropped {choice}.{name}={raw_value!r}: {e}.")
                continue
            checked[name] = value
            notes[name] = quote
        if checked:
            draft.method_params.setdefault(choice, {}).update(checked)
            draft.parameter_notes.setdefault(choice, {}).update(notes)

    def _stage_parameters(self, description, draft):
        """Extract explicit constants for selected and automatically adopted methods."""
        try:
            scratch = self._scratch()
            apply(draft, scratch, spec=self.spec, with_answers=True,
                  with_model=False)
            if not scratch.domains and not scratch.open:
                scratch.resolve(g4catalog.SystemView(self.spec))
        except Exception as e:
            # Said, not swallowed (F9): this used to return with no word.
            draft.stages["settings"] = f"failed: {e}"
            draft.notes.append(
                f"Method settings were not read: the study could not be "
                f"resolved for the settings pass ({e}). Catalog defaults stand "
                "until you set them.")
            return

        domains = []
        seen = set()
        for domain in scratch.domains:
            method = domain.spec()
            key = f"{domain.capability}/{domain.method}"
            if method is not None and method.params and key not in seen:
                seen.add(key)
                domains.append((key, domain, method))
        for start in range(0, len(domains), 4):
            batch = domains[start:start + 4]
            listing = []
            for key, domain, method in batch:
                listing.append(f'\nMETHOD "{key}" in '
                               + (", ".join(domain.where) or "the whole model"))
                for param in method.params:
                    unit = f" {param.unit}" if param.unit else ""
                    choices = ("; choices: " + ", ".join(param.choices)
                               if param.choices else "")
                    listing.append(
                        f"  {param.name}: {param.label}{unit}; "
                        f"default {param.default!r}{choices}; {param.help}")
            schema = {
                "type": "object",
                "properties": {"methods": {"type": "array", "items": {
                    "type": "object",
                    "properties": {
                        "choice": {"type": "string"},
                        "params": {"type": "object"},
                        "param_evidence": {"type": "object"},
                    },
                    "required": ["choice", "params", "param_evidence"]}}},
                "required": ["methods"],
            }
            prompt = f"""Extract only method settings explicitly stated in the
original request.

THE ORIGINAL REQUEST
{description}

SELECTED METHODS AND THEIR LEGAL SETTINGS
{chr(10).join(listing)}

Return one item per method. `choice` is the exact quoted method id. `params`
contains only legal setting names whose values the request states explicitly.
`param_evidence` maps every included setting to the shortest exact quote that
contains its value. Use empty objects when no setting is stated. Convert values
to the unit printed beside the setting. Never infer a reactor constant from its
type, material, power class, or geometry.
"""
            try:
                data = self._ask(prompt, schema, "the method settings", draft)
            except AutofillError as e:
                draft.stages["settings"] = f"failed: {e}"
                draft.notes.append(
                    f"Method settings could not be read ({e}); catalog defaults "
                    "remain visible in the preflight.")
                return
            offered = {key for key, _domain, _method in batch}
            for entry in data.get("methods") or []:
                if not isinstance(entry, dict):
                    continue
                choice = _snap(entry.get("choice"), list(offered), cutoff=0.9)
                if not choice:
                    draft.repairs.append(
                        f"Dropped settings for {entry.get('choice')!r}: it is "
                        "not one of the selected methods.")
                    continue
                self._read_method_params(entry, choice, description, draft)

        if draft.unsupported_params:
            shown = ", ".join(draft.unsupported_params[:6])
            more = (f", and {len(draft.unsupported_params) - 6} more"
                    if len(draft.unsupported_params) > 6 else "")
            draft.repairs.append(
                f"{len(draft.unsupported_params)} method setting(s) the model "
                f"offered are not stated anywhere in your description, so the "
                f"catalog defaults stand: {shown}{more}.")

    @staticmethod
    def _method_evidence(choice, evidence, hole=None):
        """Whether a quote contains a concrete cue for the chosen capability."""
        cap_id, _, method_id = choice.partition("/")
        cap = g4catalog.capability(cap_id)
        method = cap.method(method_id) if cap else None
        words = set(re.findall(r"[a-z0-9]+", evidence.lower()))
        cues = set()
        if cap:
            cues.update(word.lower() for word in cap.keywords)
            cues.update(re.findall(r"[a-z0-9]+", cap.label.lower()))
        if method:
            cues.update(re.findall(r"[a-z0-9]+", method.label.lower()))
        cues = {cue for cue in cues if len(cue) > 2}
        if not words & cues:
            return False
        where = getattr(hole, "where", "") if hole is not None else ""
        if where and where != g4study.GLOBAL:
            # A source assigned to a particular body needs the quote to name
            # that body. This rejects "decay heat" as the heat source in a
            # suppression pool merely because both words occur elsewhere in a
            # station-blackout paragraph.
            if _squash(where) not in _squash(evidence):
                return False
        return True

    def _block_defaults(self, draft, description):
        """
        A catalogue limit the request gives no number for is not attached
        while the request states a number in that limit's unit that the draft
        uses nowhere - it may be the user's own (after the held-out, E: "The
        wall may not go above 480 K" was put into a pressure and dropped, and
        melt_generic's 1700 K sat on the goal). N3 reads a limit in the goal's
        own sentence; this is the paragraph. Both are named; the number is
        then said, so represented.
        """
        used = ([draft.clock_note] if draft.clock_stated else []) \
            + [load.note for load in draft.loads] \
            + [goal.reduce for goal in draft.goals if goal.reduce] \
            + list(draft.limit_notes.values()) \
            + list(draft.named_quotes) \
            + [quote for notes in draft.parameter_notes.values()
               for quote in notes.values()] \
            + [part for item in draft.timed_loads if item.get("placed")
               for part in (item["note"], item["quote"])]
        turkish = reads_as_turkish(description)
        text = _decimal_commas(description, turkish)
        for goal in draft.goals:
            if not goal.against or goal.id not in draft.unconfirmed_limits:
                continue
            crit = g4catalog.criterion(goal.against)
            if crit is None or crit.unit not in LIMIT_UNITS:
                continue
            aliases = sorted(LIMIT_UNITS[crit.unit], key=lambda p: -len(p[0]))
            names = "|".join(re.escape(a) for a, _f in aliases)
            factors = dict(aliases)
            unused = []
            for match in re.finditer(_NUMBER + r"\s*(" + names
                                     + r")(?![A-Za-z0-9/^])", text):
                phrase = description[match.start():match.end()] \
                    if len(text) == len(description) else match.group(0)
                factor = factors.get(match.group(2))
                if factor is None or any(quoted_in(match.group(0), source)
                                         or quoted_in(phrase, source)
                                         for source in used if source):
                    continue
                if _close(float(match.group(1)) * factor, crit.value):
                    continue
                unused.append(match.group(0).strip())
            if not unused:
                continue
            shown = ", ".join(dict.fromkeys(unused))
            draft.unconfirmed_limits = [g for g in draft.unconfirmed_limits
                                        if g != goal.id]
            draft.unplaced_limits.append({
                "quantity": goal.quantity, "where": list(goal.where),
                "value": None, "unit": crit.unit, "phrase": shown,
                "differs_from": goal.against, "offer": ""})
            draft.named_quotes.extend(unused)
            draft.warnings.append(
                f"Not applied: the catalogue's {goal.against} "
                f"({crit.describe()}) on {goal.quantity} in "
                f"{', '.join(goal.where) or 'anywhere'} - the description "
                f"states {shown}, which this draft uses nowhere; it may be "
                "your own limit. Neither is attached: set the limit yourself "
                "on the goals step.")
            goal.against = ""

    def _required_keys(self, study):
        """The required questions `study` asks once resolved, by key."""
        study.resolve(g4catalog.SystemView(self.spec))
        return {_hole_key(hole) for hole in study.open
                if not hole.answered() and hole.blocking}

    def _raised_by(self, draft, key):
        """The draft's goals and conditions without which the study Apply
        makes would not ask `key` - each tried by applying the draft without
        it to a copy of the study. Empty where no single one does."""
        causes = []
        model, draft.model = draft.model, None
        try:
            for field, item in ([("goals", g) for g in draft.goals]
                                + [("loads", a) for a in draft.loads]):
                without = copy.deepcopy(draft)
                index = getattr(draft, field).index(item)
                del getattr(without, field)[index]
                trial = self._scratch()
                try:
                    apply(without, trial, spec=self.spec, with_answers=True,
                          with_model=False)
                    if key in self._required_keys(trial):
                        continue
                except Exception:
                    continue
                if field == "goals":
                    known = any(g.quantity == item.quantity
                                and sorted(g.where) == sorted(item.where)
                                for g in self.study.goals)
                    causes.append(("the goal " if known else "the added goal ")
                                  + f"{item.quantity} in "
                                  + (", ".join(item.where) or "anywhere"))
                else:
                    causes.append(f"the condition {item.describe()}")
        finally:
            draft.model = model
        return causes

    def _audit(self, draft, description):
        """Deterministic preflight after every model answer has been checked."""
        self._block_defaults(draft, description)
        try:
            scratch = self._scratch()
            apply(draft, scratch, spec=self.spec, with_answers=True,
                  with_model=False)
            # Resolved always, as the study Apply makes is: a study that has
            # work keeps its old open list until it is, and a goal the draft
            # adds would raise its blocking question unseen (N4).
            scratch.resolve(g4catalog.SystemView(self.spec))
        except Exception as e:
            draft.stages["audit"] = f"failed: {e}"
            draft.warnings.append(
                f"The completed proposal could not be resolved ({e}). Fill "
                "only the parts you have checked, then finish the interview.")
            return

        self._check_clock(draft, scratch)

        blocking = [hole for hole in scratch.open
                    if not hole.answered() and hole.blocking]
        optional = [hole for hole in scratch.open
                    if not hole.answered() and not hole.blocking]
        # Held as a list, not only as a sentence: a draft never reports no
        # required answer while one is open (N1).
        draft.required = [hole.question for hole in blocking]
        # A required question the study does not ask now is Apply's, and said
        # so, with what raises it where that can be told (made after held-out
        # 2: P06 on slab_too_hot_study read "still has" for a question Apply
        # brings). On a blank study every question is the draft's, as before.
        own = self._required_keys(self._scratch()) if not is_blank(self.study) else None
        still = [hole for hole in blocking if own is None or _hole_key(hole) in own]
        added = [hole for hole in blocking if own is not None
                 and _hole_key(hole) not in own]
        if still:
            names = "; ".join(hole.question for hole in still[:4])
            more = (f"; and {len(still) - 4} more" if len(still) > 4
                    else "")
            draft.warnings.append(
                f"The study still has {len(still)} required answer(s): "
                f"{names}{more}. The interview will ask for them.")
        for hole in added[:4]:
            causes = self._raised_by(draft, _hole_key(hole))
            draft.warnings.append(
                "Apply adds this question - the study asks nothing about it "
                f"now; it is a required answer: {hole.question}"
                + (f" It comes from {' and '.join(causes)}." if causes else "")
                + " The interview will ask for it.")
        if len(added) > 4:
            draft.warnings.append(
                f"Apply adds {len(added) - 4} more required question(s) the "
                "study does not ask now; the interview will ask for them.")
        if optional:
            draft.notes.append(
                f"{len(optional)} optional source(s) remain at zero because "
                "the description did not say they exist.")

        defaults = []
        for domain in scratch.domains:
            method = domain.spec()
            if method is None or not method.params:
                continue
            key = f"{domain.capability}/{domain.method}"
            supplied = set(draft.method_params.get(key, {}))
            untouched = [param.label for param in method.params
                         if param.name not in supplied]
            if untouched:
                defaults.append(
                    f"{domain.label()} ({', '.join(untouched[:4])}"
                    + (f", +{len(untouched) - 4} more" if len(untouched) > 4
                       else "") + ")")
        if defaults:
            message = (
                f"{len(defaults)} selected method(s) still use catalog "
                "defaults: " + "; ".join(defaults[:6])
                + (f"; and {len(defaults) - 6} more" if len(defaults) > 6
                   else "")
                + ". Check these constants against your own system before "
                  "running.")
            if draft.rigor in ("design", "safety"):
                draft.warnings.append(message)
            else:
                draft.notes.append(message)

        body_count = len(body_names(self.spec))
        if body_count > 8:
            broad = [goal.quantity for goal in draft.goals
                     if (not goal.where
                         and (g4catalog.quantity(goal.quantity) is None
                              or g4catalog.quantity(goal.quantity).scope
                              != "global"))]
            if broad:
                draft.warnings.append(
                    "This model has many bodies, but these goals are global: "
                    + ", ".join(broad)
                    + ". Point them at specific regions unless 'anywhere' is "
                      "really the intended question.")
            global_loads = [load.spec().label for load in draft.loads
                            if not load.where and load.spec() is not None]
            if global_loads:
                draft.warnings.append(
                    "These conditions currently apply to all %d bodies: %s. "
                    "Restrict them to the irradiated or loaded regions if that "
                    "is what the quoted number describes."
                    % (body_count, ", ".join(global_loads)))

        timed = list(re.finditer(
            r"\b(after|before|then|followed by|starts?|stops?|scram|coasts? "
            r"down|ramps?|withdrawal|insertion|trip(?:s|ped)?)\b",
            description, re.IGNORECASE))
        if timed:
            cues = ", ".join(dict.fromkeys(match.group(0) for match in timed))
            placed = [item for item in draft.timed_loads if item.get("placed")]
            if placed:
                draft.notes.append(
                    "Put on a schedule: " + "; ".join(
                        f'{item["label"]} - "{item["quote"]}"'
                        for item in placed) + ".")
            draft.warnings.append(
                "The description contains a timed action or changing load "
                f"({cues}). "
                + ("A load switched on or off at a stated time is put on a "
                   "schedule (see the notes); any other " if placed else
                   "Autofill sets initial conditions and method choices, but "
                   "a ")
                + "timed event - a rod, a flow, a trip - is not encoded. Add "
                "it explicitly before running; otherwise the event you asked "
                "about is absent.")

        for load in draft.loads:
            if re.search(r"\b(at the start|initially|then|after|ramp|coast)",
                         load.note, re.IGNORECASE):
                draft.warnings.append(
                    f"{load.spec().label if load.spec() else load.load} is "
                    "stored as a constant, but its quoted wording is time "
                    "dependent. Replace it with a profile or decay method.")

        # Represented means applied, or named as not applied - not merely
        # inside a goal's quote (N3: the user's 500 K hid there), and never a
        # value in a "Dropped" line. A time is used only where something runs
        # by it - the clock read from its words, a schedule, a setting, a
        # goal's time - not because a constant load's quote holds it (the
        # net, after the held-out: H03 and H15 said nothing of theirs).
        named = list(draft.named_quotes)
        timed = [part for item in draft.timed_loads if item.get("placed")
                 for part in (item["note"], item["quote"])]
        settings = [quote for notes in draft.parameter_notes.values()
                    for quote in notes.values()]
        operations = []
        if draft.model:
            for operation in draft.model.operations:
                operations.extend(operation.get(
                    "evidence_parts", [operation.get("evidence", "")]))
        # A model operation's quote uses no time and no number but a length -
        # the only numbers an operation carries (a body's sizes); it quoted
        # J03's "for the first 3 minutes" and hid them (after held-out 2).
        evidence = ([draft.clock_note]
                    + [goal.reduce for goal in draft.goals if goal.reduce]
                    + list(draft.limit_notes.values())
                    + named + [load.note for load in draft.loads] + timed
                    + settings)
        times_used = (([draft.clock_note] if draft.clock_stated else [])
                      + named + timed + settings)
        lengths = {alias for alias, _f in PARAM_UNIT_GROUPS.get("m", ())} \
            | {"m", "cm", "mm", "km", "µm", "um", "nm"}
        unread, uncovered = [], []
        for phrase, kind in stated_numbers(description):
            pool = times_used if kind == "time" else evidence
            unit = re.sub(r"^[-+\d.,eE\s°]*", "", phrase)
            if kind == "measure" and unit in lengths:
                pool = pool + operations
            if any(quoted_in(phrase, source) for source in pool if source):
                continue
            # A goal's time uses a phrase only when it is that phrase's
            # reading: a goal "after a quarter of an hour" held at 1500 s by
            # the model does not (after held-out 2, J06).
            seconds = duration_in_request(phrase, description) \
                if kind == "time" else None
            if seconds is not None and any(
                    goal.at and _close(float(goal.at), seconds)
                    and quoted_in(phrase, draft.goal_notes.get(goal.id, ""))
                    for goal in draft.goals):
                continue
            (unread if kind == "time" else uncovered).append(phrase)
        if unread:
            draft.warnings.append(
                "These stated times are not used anywhere in the proposal: "
                + ", ".join(dict.fromkeys(unread)) + ". Whatever they time - "
                "the run's length, a switch on or off - is not applied: a load "
                "stays as it is for the whole run. Set them yourself before "
                "running.")
        if uncovered:
            draft.warnings.append(
                "These stated measurements are not represented in the "
                "proposal: " + ", ".join(dict.fromkeys(uncovered))
                + ". Put them into the relevant method settings or event "
                  "profiles before running.")

        type_spec = g4catalog.study_type(draft.study_type)
        if type_spec and "criteria" in type_spec.needs:
            without = [goal.quantity for goal in draft.goals
                       if not goal.against and goal.limit is None]
            if without:
                draft.warnings.append(
                    f"'{type_spec.label}' needs a failure limit, but no limit "
                    "is set for: " + ", ".join(without) + ".")

        # Keep the review stable even when two checks discover the same issue.
        draft.warnings = list(dict.fromkeys(draft.warnings))
        draft.notes = list(dict.fromkeys(draft.notes))
        draft.repairs = list(dict.fromkeys(draft.repairs))

    def _check_clock(self, draft, scratch):
        """
        Say so when the clock and the model are describing different problems.

        The macro step was chosen from how many points make a readable plot,
        which is a rule about plots and carries no scale of its own. A two
        hundredth of twenty seconds is a tenth of a second and resolves a
        reactor; a two hundredth of forty years is seventy-three days and
        resolves nothing at all. The same rule, and the second case reports a
        flat line with no warning, because a transient that is never sampled
        did not fail - it is simply absent.

        Once the selected physics is known, the declared capability timescales
        provide a deterministic check. A short run is safely tightened. A
        forty-year fast-transient run would require about 1.3e10 steps, so it
        is reported as a scale-separation problem instead of silently changed.
        """
        t_end = float(draft.clock.get("t_end", 0.0) or 0.0)
        dt = float(draft.clock.get("dt", 0.0) or 0.0)
        if t_end <= 0 or dt <= 0:
            return

        fastest, owners = None, []
        for domain in scratch.domains:
            scale = g4catalog.timescale(domain.capability)
            if scale is None:
                continue
            if fastest is None or scale < fastest:
                fastest = scale
            owners.append(domain.cap().label if domain.cap()
                          else domain.capability)
        if fastest is None or dt <= fastest:
            return

        what = ", ".join(sorted(set(owners)))
        steps = t_end / fastest
        if steps <= 2e6:
            draft.clock["dt"] = fastest
            # output_every is not independently implemented by the current
            # solver: it records at every macro step. Keep the proposal honest
            # about the data that will actually be produced.
            draft.clock["output_every"] = fastest
            draft.repairs.append(
                "The macro step and record interval were %s, too coarse for "
                "%s; using %s for both (%s steps) so the fast behavior is "
                "present in the result."
                % (_time_text(dt), what, _time_text(fastest),
                   f"{steps:.3g}"))
            return

        draft.warnings.append(
            "The clock and the model disagree. %s changes on the scale of %s, "
            "and the macro step is %s - so nothing faster than that is "
            "recorded at all, and anything an engine feeds back is held frozen "
            "across it. A run like this reports a flat line and calls it an "
            "answer."
            % (what, _time_text(fastest), _time_text(dt)))
        if steps > 2e7:
            draft.warnings.append(
                "Shortening the macro step is not the way out: %s at %s is "
                "%.1e steps. Either ask about a stretch of time short enough "
                "to resolve - seconds to hours - or ask a question meant for "
                "the long run, where the fast behaviour is not what you are "
                "looking at."
                % (_time_text(t_end), _time_text(fastest), steps))

    # -- shared --------------------------------------------------------------
    def _ask(self, prompt, schema, what, draft=None):
        if self.cancel():
            raise g4llm.Cancelled("stopped.")
        messages = [{"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": prompt}]
        try:
            data = self.client.chat_json(messages, schema=schema,
                                         cancel=self.cancel, log=self.log)
        except g4llm.Cancelled:
            raise
        except g4llm.LLMError as e:
            raise AutofillError(f"Reading {what} failed: {e}") from None
        if not isinstance(data, dict):
            raise AutofillError(
                f"Reading {what} failed: the model answered with a "
                f"{type(data).__name__}, not an object.")
        # Held to the shape it was asked for, field by field: what cannot be
        # used as it stands is dropped and said, never read as something
        # else - a list printed into a title, an object walked as a list (F5).
        data, problems = g4llm.check_schema(data, schema)
        if draft is not None:
            for problem in problems:
                draft.repairs.append(
                    f"Reading {what}: {problem}"
                    + ("." if "read as" in problem else "; dropped."))
        return data


# ===========================================================================
# Putting it into the study
# ===========================================================================

def is_blank(study):
    """Whether a study states nothing yet - a new one, whatever its clock
    and title say by default. On a blank study a draft fills every field, as
    it always did; on any other it changes only what the paragraph states."""
    return not (study.goals or study.loads or study.domains
                or study.engine_uses or study.have or study.vary)


def kept_after_apply(draft, applied):
    """
    The draft's top values that `applied` - the study as Apply leaves it -
    does not hold, each with the value it holds instead: {field: text}.
    Read from Apply's own result rather than restated from its rules, so the
    review's marks cannot drift from what Apply does (Gate, on b008872). A
    draft value Apply took, or one equal to what the study had, is not
    listed; on a blank study Apply takes every field, so nothing is.
    """
    kept = {}
    if draft.title and applied.title != draft.title:
        kept["title"] = repr(applied.title)
    if draft.study_type and applied.study_type != draft.study_type:
        spec = g4catalog.study_type(applied.study_type)
        kept["study_type"] = spec.label if spec else (applied.study_type or "none")
    if draft.rigor and applied.rigor != draft.rigor:
        label = dict(g4catalog.RIGOR_LEVELS).get(applied.rigor, applied.rigor)
        kept["rigor"] = label.split(" - ")[0] if label else "none"
    if draft.samples and applied.samples != draft.samples:
        kept["samples"] = str(applied.samples)
    if draft.clock and any(
            not _close(float(draft.clock.get(key) or 0.0),
                       float(applied.schedule.get(key) or 0.0))
            for key in ("t_start", "t_end", "output_every") if key in draft.clock):
        kept["clock"] = _time_text(applied.schedule.get("t_end", 0))
    return kept


def _hole_key(hole):
    """What a question is about, apart from its wording - which can change
    with the method a resolve picks."""
    where = hole.where
    return (hole.kind, hole.quantity,
            tuple(where) if isinstance(where, list) else where)


def _goal_text(goal):
    where = ", ".join(goal.where) or "anywhere"
    how = f", {goal.reduce}" if goal.reduce else ""
    limit = f", against {goal.against}" if goal.against else ""
    if goal.limit is not None:
        # Said as written where it is not a limit (limit_problems refuses it).
        sense = goal.limit.get("sense") if isinstance(goal.limit, dict) else None
        value = goal.limit.get("value") if isinstance(goal.limit, dict) else None
        if sense in LIMIT_SENSE_WORDS and isinstance(value, (int, float)) \
                and not isinstance(value, bool):
            entry = g4catalog.quantity(goal.quantity)
            unit = f" {entry.unit}" if entry and entry.unit else ""
            limit += f", your limit {LIMIT_SENSE_WORDS[sense]} {value:g}{unit}"
        else:
            limit += f", your limit {goal.limit!r}"
    return f"{goal.quantity} in {where}{how}{limit}"


def _merge_goals(draft, study, ledger):
    """
    The draft's goals onto the study's, by Gate's F4 rule: a stated goal
    matches an existing one on (quantity, bodies, reduction) where it states
    a reduction, and a different one is added; where it states none, the one
    goal of that quantity on those bodies is updated - its reduction and
    criterion kept unless stated - and where there are several, nothing is
    applied and the review says it cannot tell which. Unmentioned goals are
    never touched.
    """
    taken = {goal.id for goal in study.goals if goal.id}
    mentioned = set()
    ambiguous = []
    for stated in draft.goals:
        bodies = sorted(stated.where)
        same_place = [g for g in study.goals if g.quantity == stated.quantity
                      and sorted(g.where) == bodies]
        if stated.reduce:
            match = [g for g in same_place if g.reduce == stated.reduce]
        else:
            match = same_place
        if len(match) > 1:
            ambiguous.append({"quantity": stated.quantity,
                              "where": list(stated.where),
                              "ask": stated.ask})
            ledger.append(
                f"Not applied: {_goal_text(stated)} - there are "
                f"{len(match)} goals on {stated.quantity} in "
                f"{', '.join(stated.where) or 'anywhere'} "
                f"({'; '.join(g.reduce or 'its own number' for g in match)}), "
                "and the description does not say which.")
            mentioned.update(id(g) for g in match)
            continue
        if match:
            goal = match[0]
            mentioned.add(id(goal))
            old = _goal_text(goal)
            if stated.against and stated.against != goal.against:
                goal.against = stated.against
            # The user's own limit, stated, replaces a different one as the
            # criterion does; one not stated leaves the goal's own (C3).
            if stated.limit is not None and stated.limit != goal.limit:
                goal.limit = copy.deepcopy(stated.limit)
            if stated.at is not None and stated.at != goal.at:
                goal.at = stated.at
            if not goal.ask:
                goal.ask = stated.ask
            new = _goal_text(goal)
            ledger.append(f"Replaced goal: {old} -> {new}." if new != old
                          else f"Kept goal: {new} (as stated).")
            continue
        goal = copy.deepcopy(stated)
        index = 1
        while f"g{index}" in taken:
            index += 1
        goal.id = f"g{index}"
        taken.add(goal.id)
        study.goals.append(goal)
        mentioned.add(id(goal))
        ledger.append(f"Added goal: {_goal_text(goal)}.")
    for goal in study.goals:
        if id(goal) not in mentioned:
            ledger.append(f"Kept goal: {_goal_text(goal)}.")
    return ambiguous


def _merge_loads(draft, study, ledger):
    """A stated load replaces the same load on the same bodies, or is added;
    every other load is kept. Nothing is cleared."""
    mentioned = set()
    for stated in draft.loads:
        same = [l for l in study.loads if l.load == stated.load
                and sorted(l.where) == sorted(stated.where)]
        if same:
            old = same[0]
            mentioned.add(id(old))
            if old.value != stated.value or old.note != stated.note:
                ledger.append(f"Replaced condition: {old.describe()} -> "
                              f"{stated.describe()}.")
                old.value, old.note = stated.value, stated.note
            else:
                ledger.append(f"Kept condition: {old.describe()} (as stated).")
            continue
        added = copy.deepcopy(stated)
        study.loads.append(added)
        mentioned.add(id(added))
        ledger.append(f"Added condition: {added.describe()}.")
    for load in study.loads:
        if id(load) not in mentioned:
            ledger.append(f"Kept condition: {load.describe()}.")


def _live_question(study, hole):
    """
    The question of `study` an answer given to `hole` belongs to, or None and
    why: matched by its kind as well as its quantity and body (a field
    question and a choice question can share both - N2), then by its words
    where that still leaves more than one. Only a kind a value answers takes
    one (stage 7's K2: N2's one rule, Open.ANSWERED_BY_A_VALUE) - a field
    question is answered by a method that publishes the field, and a kind
    nobody has classed by nothing.
    """
    if hole.kind not in g4study.Open.ANSWERED_BY_A_VALUE:
        return None, (f"'{hole.question[:100]}' is a {hole.kind or 'unnamed'} "
                      "question, which a stated value does not answer")
    same = [o for o in study.open if o.kind == hole.kind
            and o.quantity == hole.quantity and o.where == hole.where]
    if len(same) > 1:
        same = [o for o in same if o.question == hole.question]
    if len(same) == 1:
        return same[0], ""
    if not same:
        return None, (f"'{hole.question[:100]}' is not a question this study "
                      "asks")
    return None, (f"'{hole.question[:100]}' could not be told apart from "
                  f"{len(same) - 1} other question(s) on {hole.quantity} in "
                  f"{hole.where}")


def _apply_in_place(draft, study, spec=None, with_answers=True):
    """
    Write the checked interview fields into a candidate Study.

    This helper is deliberately private. ``apply`` owns the transaction and
    calls it only on clones. What the description did not state is kept
    (Gate's F4 ruling: stage 5d's "stated is kept", applied to a draft), and
    every field is said - kept, replaced, added or not applied.
    """
    done = []
    blank = is_blank(study)
    if draft.title:
        if blank or study.title in ("", "Untitled study"):
            study.title = draft.title
            done.append(f"Named it {draft.title!r}.")
        elif draft.title != study.title:
            done.append(f"Kept the title {study.title!r}.")
    if draft.study_type:
        if blank:
            study.study_type = draft.study_type
            done.append(f"Set the kind of study: {draft.study_type}.")
        elif draft.study_type != study.study_type:
            # The draft holds no quote for its type (the clock and the rigor
            # do), so this says only what is true: the study's own kind is
            # kept, and what the description was read as (Gate, on be3b949).
            done.append(
                f"Kept the kind of study, {study.study_type} - the study's "
                f"own; the description was read as {draft.study_type}. Change "
                "it on the first page if that is what you mean.")
    if draft.rigor:
        if blank or getattr(draft, "rigor_stated", False):
            if draft.rigor != study.rigor or blank:
                done.append(f"Set the rigor: {draft.rigor}.")
            study.rigor = draft.rigor
        elif draft.rigor != study.rigor:
            done.append(f"Kept the rigor, {study.rigor}.")
    if draft.samples and blank:
        study.samples = draft.samples
    ambiguous = _merge_goals(draft, study, done)
    draft.ambiguous_goals = ambiguous
    for goal in draft.goals:
        if goal.id in getattr(draft, "unconfirmed_limits", ()):
            crit = g4catalog.criterion(goal.against)
            done.append(
                f"Limit {goal.against} on {goal.quantity}: the catalogue's "
                f"default ({crit.describe() if crit else goal.against}), not "
                "stated in the description - confirm it.")
    _merge_loads(draft, study, done)
    for quote in getattr(draft, "clears", ()):
        done.append(f'Not applied: "{quote}" - nothing is cleared by a '
                    "description; remove it yourself.")
    if draft.clock:
        if blank or getattr(draft, "clock_stated", False):
            study.schedule.update(draft.clock)
            done.append("Set the clock"
                        + (f' from "{draft.clock_note}".' if draft.clock_note
                           else "."))
        else:
            done.append(
                f"Kept the clock: {_time_text(study.schedule.get('t_end', 0))} "
                "- the description states no run length.")

    if (with_answers and spec is not None
            and (draft.answers or draft.method_params)):
        # The holes on the draft belong to a throwaway study, so they are
        # matched onto this one by what they ask - their kind, quantity and
        # body - rather than by identity.
        view = g4catalog.SystemView(spec)
        study.resolve(view)
        matched = 0
        for hole, answer, _why in draft.answers:
            live, why_not = _live_question(study, hole)
            if live is None:
                done.append(f"Did not answer: {why_not}.")
                continue
            live.answer = answer
            matched += 1
        if matched:
            study.resolve(view)
            done.append(f"Answered {matched} of the model's own questions.")
        set_params = 0
        for choice, values in draft.method_params.items():
            cap_id, _, method_id = choice.partition("/")
            domain = study.domain(cap_id)
            if domain is None or domain.method != method_id:
                continue
            domain.params.update(copy.deepcopy(values))
            # resolve() deliberately rebuilds derived domains and keeps pinned
            # ones. Accepted explicit constants are a user-approved method
            # configuration, so pin that domain exactly as ParamEditor does.
            domain.pinned = True
            set_params += len(values)
        if set_params:
            done.append(f"Set {set_params} explicitly stated method setting(s).")
    return done


def apply(draft, study, spec=None, with_answers=True, with_model=True):
    """Atomically apply the proposal after the user has reviewed it.

    Both objects are cloned first.  Geometry validation and study resolution
    therefore finish before either live object changes.  Internal planner
    passes set ``with_model=False`` because they already resolve against the
    staged preview model.
    """
    candidate_spec = None
    if spec is not None:
        candidate_spec = copy.deepcopy(spec)
        if with_model and draft.model and draft.model.changed():
            g4modeldraft.commit(draft.model, candidate_spec)

    candidate_study = copy.deepcopy(study)
    done = _apply_in_place(draft, candidate_study, candidate_spec,
                           with_answers=with_answers)

    # Commit only after every operation and resolver pass above has succeeded.
    model_changed = bool(with_model and draft.model and draft.model.changed())
    if spec is not None and candidate_spec is not None and model_changed:
        spec.__dict__.clear()
        spec.__dict__.update(candidate_spec.__dict__)
        done.insert(0, f"Applied {len(draft.model.operations)} model change(s).")
    study.__dict__.clear()
    study.__dict__.update(candidate_study.__dict__)
    return done
