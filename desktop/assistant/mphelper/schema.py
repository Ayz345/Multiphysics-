"""A small JSON-schema check, standard library only: the keywords the
service's `assistant.tools` uses (type, enum, properties, required,
additionalProperties, items) and nothing else.

A real provider checks every call a model makes against its tool's schema
before the call is passed on (providers/README.md rule 3). A keyword this
file does not know is ignored, never guessed: the service checks the call
again on its side.
"""

_TYPES = {
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "string": lambda v: isinstance(v, str),
    "boolean": lambda v: isinstance(v, bool),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and v == v
    and v not in (float("inf"), float("-inf")),
    "null": lambda v: v is None,
}


def first_fault(value, schema, path=""):
    """The first place `value` breaks `schema`, as (path, reason), or None.
    The reason names a keyword and never repeats the value itself."""
    if not isinstance(schema, dict):
        return None
    kinds = schema.get("type")
    if kinds is not None:
        kinds = kinds if isinstance(kinds, list) else [kinds]
        known = [k for k in kinds if k in _TYPES]
        if known and not any(_TYPES[k](value) for k in known):
            return path or "(input)", "type: " + " | ".join(known)
    if "enum" in schema and isinstance(schema["enum"], list) and value not in schema["enum"]:
        return path or "(input)", "enum"
    if isinstance(value, dict):
        properties = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
        for name in schema.get("required") or []:
            if name not in value:
                return _join(path, name), "required"
        extra = schema.get("additionalProperties", True)
        for name, item in value.items():
            if name in properties:
                fault = first_fault(item, properties[name], _join(path, name))
            elif extra is False:
                fault = (_join(path, name), "additionalProperties")
            elif isinstance(extra, dict):
                fault = first_fault(item, extra, _join(path, name))
            else:
                fault = None
            if fault:
                return fault
    if isinstance(value, list) and isinstance(schema.get("items"), dict):
        for i, item in enumerate(value):
            fault = first_fault(item, schema["items"], f"{path}[{i}]")
            if fault:
                return fault
    return None


def _join(path, name):
    return f"{path}.{name}" if path else str(name)
