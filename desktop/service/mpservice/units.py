"""Units the cards accept, and what the study file stores.

Lengths stay in the unit the person typed - the file keeps `unit` and
`pos_unit` beside the numbers, as the core's bodies always have. A
temperature is stored in kelvin, a time in seconds. These conversions are the
service's own; the core holds no table of them.
"""

import math

LENGTH = {"mm": 1e-3, "cm": 1e-2, "m": 1.0}   # as g4regions.UNIT_M

TEMPERATURE = ("K", "C")
_TEMPERATURE_ALIASES = {"k": "K", "kelvin": "K", "c": "C", "°c": "C", "degc": "C",
                        "celsius": "C", "℃": "C"}

TIME = {"s": 1.0, "min": 60.0, "h": 3600.0, "day": 86400.0,
        "year": 365.25 * 86400.0}
_TIME_ALIASES = {"s": "s", "sec": "s", "second": "s", "seconds": "s",
                 "min": "min", "minute": "min", "minutes": "min",
                 "h": "h", "hour": "h", "hours": "h",
                 "day": "day", "days": "day", "d": "day",
                 "year": "year", "years": "year", "y": "year", "yr": "year"}


class UnitError(ValueError):
    def __init__(self, unit, units):
        self.unit, self.units = unit, list(units)
        super().__init__(f"{unit!r} is not a unit here; one of {', '.join(self.units)}")


def number(value):
    """A finite float, or ValueError."""
    if isinstance(value, bool):
        raise ValueError(repr(value))
    out = float(value)
    if not math.isfinite(out):
        raise ValueError(repr(value))
    return out


def temperature_unit(unit):
    key = _TEMPERATURE_ALIASES.get(str(unit or "K").strip().lower())
    if key is None:
        raise UnitError(unit, TEMPERATURE)
    return key


def to_kelvin(value, unit="K"):
    """K from °C or K. A Celsius figure is offset by 273.15 and rounded to
    nanokelvin, so 20 °C is stored as the float 293.15 the core writes for an
    untouched body, not one unit in the last place away from it."""
    unit = temperature_unit(unit)
    value = number(value)
    return round(value + 273.15, 9) if unit == "C" else value


def time_unit(unit):
    key = _TIME_ALIASES.get(str(unit or "s").strip().lower())
    if key is None:
        raise UnitError(unit, TIME)
    return key


def to_seconds(value, unit="s"):
    return number(value) * TIME[time_unit(unit)]


def length_unit(unit):
    unit = str(unit or "cm").strip()
    if unit not in LENGTH:
        raise UnitError(unit, LENGTH)
    return unit


# Display units per catalogue unit: catalogue value = typed * scale + offset.
# Defined factors only (an atmosphere is 101325 Pa by definition, a year here
# is 365.25 days) - the service's table, not the core's.
_DISPLAY = {
    "K": [("K", 1.0, 0.0), ("°C", 1.0, 273.15)],
    "Pa": [("Pa", 1.0, 0.0), ("kPa", 1e3, 0.0), ("MPa", 1e6, 0.0), ("GPa", 1e9, 0.0),
           ("bar", 1e5, 0.0), ("atm", 101325.0, 0.0)],
    "m": [("m", 1.0, 0.0), ("mm", 1e-3, 0.0), ("cm", 1e-2, 0.0), ("km", 1e3, 0.0)],
    "cm": [("cm", 1.0, 0.0), ("mm", 0.1, 0.0), ("m", 100.0, 0.0)],
    "s": [("s", 1.0, 0.0), ("min", 60.0, 0.0), ("h", 3600.0, 0.0), ("d", 86400.0, 0.0),
          ("y", 365.25 * 86400.0, 0.0)],
    "W": [("W", 1.0, 0.0), ("kW", 1e3, 0.0), ("MW", 1e6, 0.0)],
    "J": [("J", 1.0, 0.0), ("kJ", 1e3, 0.0), ("MJ", 1e6, 0.0)],
    "g/cm3": [("g/cm3", 1.0, 0.0), ("kg/m3", 1e-3, 0.0)],
    "m3": [("m3", 1.0, 0.0), ("L", 1e-3, 0.0), ("cm3", 1e-6, 0.0)],
}
_ALIASES = {"C": "°C", "degC": "°C", "celsius": "°C", "kelvin": "K", "day": "d", "days": "d",
            "year": "y", "years": "y", "hour": "h", "hours": "h", "minute": "min", "minutes": "min"}


def display_units(catalogue_unit):
    """[{unit, scale, offset}] a number in `catalogue_unit` may be typed in:
    catalogue = typed * scale + offset. Always the catalogue unit first."""
    rows = _DISPLAY.get(catalogue_unit) or [(catalogue_unit, 1.0, 0.0)]
    return [{"unit": u, "scale": s, "offset": o, "catalogue_unit": catalogue_unit} for u, s, o in rows]


def to_catalogue(value, unit, catalogue_unit):
    """A typed number in `unit` as the catalogue unit holds it."""
    value = number(value)
    if unit in (None, "", catalogue_unit):
        return value
    unit = _ALIASES.get(unit, unit)
    for u, s, o in _DISPLAY.get(catalogue_unit) or ():
        if u == unit:
            out = value * s + o
            return round(out, 9) if o else out
    raise UnitError(unit, [u for u, _s, _o in (_DISPLAY.get(catalogue_unit) or [(catalogue_unit, 1, 0)])])


def from_catalogue(value, unit, catalogue_unit):
    """A catalogue-unit number as it reads in `unit` (to_catalogue's inverse)."""
    value = number(value)
    if unit in (None, "", catalogue_unit):
        return value
    unit = _ALIASES.get(unit, unit)
    for u, s, o in _DISPLAY.get(catalogue_unit) or ():
        if u == unit:
            out = (value - o) / s
            return round(out, 9) if o else out
    raise UnitError(unit, [u for u, _s, _o in (_DISPLAY.get(catalogue_unit) or [(catalogue_unit, 1, 0)])])


def best_time_unit(seconds):
    """The largest unit in which `seconds` reads as at least 1."""
    for unit in ("year", "day", "h", "min"):
        if seconds >= TIME[unit] and abs(seconds / TIME[unit] - round(seconds / TIME[unit], 6)) < 1e-9:
            return unit
    return "s"


def jsonable(value):
    """`value` with tuples as lists and every non-finite float as a string,
    so the protocol carries only what JSON can hold."""
    if isinstance(value, float):
        if math.isfinite(value):
            return value
        return "nan" if value != value else ("inf" if value > 0 else "-inf")
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [jsonable(v) for v in value]
    if value is None or isinstance(value, (bool, int, str)):
        return value
    return str(value)
