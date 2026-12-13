"""
How a thought-card line carries its values (PROTOCOL "Thought cards",
"Numbers and words in args"): every number is sent raw, a JSON number, with
its unit id in `<name>_unit`; a word the app can name in its own language
comes with `<name>_key` (a text key) or `<name>_id` (a catalogue id); the
English `text` is only the service's own rendering, and `shown` holds the
numbers as the English text wrote them, as a fallback.

    say("part.line.box", x=Num(10, "cm"), material=Word("316 stainless steel", id="316 stainless steel"))
"""

from .texts import app

# How a unit id is printed in the English text (the app prints its own).
UNIT_WORDS = {"C": "°C", "W/m2/K": "W/m²K", "W/m/K": "W/m·K", "J/kg/K": "J/kg·K", "g/cm3": "g/cm³",
              "cm2": "cm²", "m2": "m²", "m2K/W": "m²K/W", "day": "day", "year": "year"}
PLURAL_UNITS = {"day": "days", "year": "years"}


class Num:
    """A number with its unit id."""

    def __init__(self, value, unit=""):
        self.value = None if value is None else float(value)
        self.unit = unit or ""


class Word:
    """A word with the key or id the app names it by."""

    def __init__(self, text, key=None, id=None, args=None):
        self.text, self.key, self.id, self.args = str(text), key, id, args


def fmt(value):
    """A number as the English text shows it: up to four significant figures."""
    if value is None:
        return ""
    value = float(value)
    if value == 0:
        return "0"
    if abs(value) >= 1e5 or abs(value) < 1e-3:
        return f"{value:.3g}"
    return f"{value:.4g}"


def unit_word(unit, value=None):
    if unit in PLURAL_UNITS and value is not None and abs(float(value) - 1.0) > 1e-12:
        return PLURAL_UNITS[unit]
    return UNIT_WORDS.get(unit, unit)


def _raw(value):
    """A number for args: rounded to 12 significant figures (no float noise
    such as 0.19999999999999996), an integer where it is one."""
    if value is None:
        return None
    value = float(f"{float(value):.12g}")
    return int(value) if value.is_integer() and abs(value) < 1e15 else value


def say(key, **values):
    """An app Text with raw numbers and keyed words in `args`."""
    text_values, args, shown = {}, {}, {}
    for name, value in values.items():
        if isinstance(value, Num):
            text_values[name] = fmt(value.value)
            text_values[f"{name}_unit"] = unit_word(value.unit, value.value)
            args[name] = _raw(value.value)
            args[f"{name}_unit"] = value.unit
            shown[name] = text_values[name]
        elif isinstance(value, Word):
            text_values[name] = value.text
            args[name] = value.text
            if value.key:
                args[f"{name}_key"] = value.key
            if value.args:
                args[f"{name}_args"] = value.args
            if value.id is not None:
                args[f"{name}_id"] = value.id
        elif isinstance(value, dict) and "text" in value and "source" in value:
            # a Text: its words in the line, its key and args beside them
            text_values[name] = value["text"]
            args[name] = value["text"]
            if value.get("key"):
                args[f"{name}_key"] = value["key"]
            if value.get("args"):
                args[f"{name}_args"] = value["args"]
        elif isinstance(value, (list, tuple)):
            text_values[name] = ", ".join(str(v) for v in value)
            args[name] = list(value)
        else:
            text_values[name] = value
            args[name] = value
    out = app(key, **text_values)
    # an empty unit leaves a space before a comma or a full stop in the English text
    out["text"] = out["text"].replace(" ,", ",").replace(" .", ".").replace("  ", " ").strip()
    out["args"] = args
    if shown:
        out["shown"] = shown
    return out


def word(text):
    """A Text that is a keyed word, as a Word for `say`."""
    return Word(text["text"], key=text.get("key"), args=text.get("args"))
