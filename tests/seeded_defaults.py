"""
Where what a door seeds and what nothing stated compute two different things,
found from the source.

Every door that makes a domain - the resolver, the chooser's answer, the
method dialog, Add phenomenon - writes the catalogue's default for every
parameter into it. A method written with nothing stated reads each key as
absent, and gets whatever its code falls back to. Stage 6b's first review
(problems_stage6b.md, N1) found the two differ in the stress methods - a
seeded zero read as a modulus of zero - and the scan behind it found the same
elsewhere. This is that scan, for `tests/test_review_stage6b.py` to hold to
its lists.

For each ready method, each catalogue parameter, and each read of that key in
the domain class that implements the method (its whole class chain, and
g4flow's helpers for the flow networks) - `self.p("k", fallback)`,
`self.p("k")`, `domain.p("k")`, `params.get("k", ...)` - a finding where:
  - the fallback is a literal that is not the catalogue's default;
  - there is no fallback (absent is None) and the default is not None;
  - the fallback is computed (a material value, the body's own) and the
    default is a blank (0, 0.0, "" or None);
unless the read is `stated_or`, or falls through a blank with `or`. It finds
where to look; each finding is then read by a person, and the test's lists
say what was read.

And the wrapped blocks (stage 6b, M1b's first review, T1), whose settings
are resolved by `BlockDomain` by three paths no domain class spells out -
the quantity `watch` names, a `PARAM_INPUTS` constant, the block's own
params - so the source above never saw them. For those, the domain itself is
asked what its block is handed, made by a door (the catalogue's defaults
written in) and made with nothing stated: a finding where the two differ, or
where a parameter the catalogue gives no default (`BlockDomain.GIVEN`) is
seeded one after all.

Returns a sorted list of (capability.method, parameter, why).
"""
import ast
import importlib
import inspect
import re

import g4catalog
import g4compile  # noqa: F401  (registers every domain)
import g4domain


def _literal(node):
    try:
        return True, ast.literal_eval(node)
    except Exception:
        return False, None


def _reads(source, name):
    """(how, value, the statement's text) for each read of `name`."""
    out = []
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return out
    lines = source.splitlines()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        attr = getattr(node.func, "attr", None)
        if attr not in ("p", "get", "stated_or"):
            continue
        if not node.args or not isinstance(node.args[0], ast.Constant) \
                or node.args[0].value != name:
            continue
        end = getattr(node, "end_lineno", node.lineno)
        text = " ".join(l.strip() for l in lines[node.lineno - 1:end + 1])
        if attr == "stated_or":
            out.append(("stated_or", None, text))
        elif len(node.args) < 2:
            out.append(("none", None, text))
        else:
            is_literal, value = _literal(node.args[1])
            out.append(("literal" if is_literal else "computed", value, text))
    return out


def _blank(value):
    return value is None or value == "" or (
        isinstance(value, (int, float)) and not isinstance(value, bool)
        and value == 0)


def _sources(cls, capability):
    sources = []
    for klass in cls.__mro__:
        if issubclass(klass, g4domain.Domain) and klass is not g4domain.Domain:
            try:
                sources.append(inspect.getsource(klass))
            except (OSError, TypeError):
                pass
    if capability == "flow_network":
        sources.append(inspect.getsource(importlib.import_module("g4flow")))
    return sources


def _handed(cls, params):
    """What a wrapped block is handed by its domain made with `params`: the
    block's own defaults with what the domain passes over them, the quantity
    `watch` names, each `PARAM_INPUTS` constant, and the inputs it refuses to
    go without."""
    import g4system
    domain = cls(params=dict(params))
    block = g4system._REGISTRY[cls.BLOCK]
    settings = {p.name: p.default for p in block.PARAMS}
    settings.update(domain._block_params())
    return {"settings": settings,
            "watch": (domain._setting("watch", "$watch")
                      if "$watch" in cls.INPUTS.values() else None),
            "constants": {param: domain._setting(param, 0.0)
                          for param in cls.PARAM_INPUTS.values()},
            "asks": sorted(k for k in cls.GIVEN if domain._setting(k) is None)}


def scan_blocks():
    """The wrapped blocks, asked of the domain rather than read in a source:
    (capability.method, parameter, why) for each difference between the two
    doors, and each given input the catalogue seeds a number into."""
    g4catalog._ensure_registered()
    found = set()
    for cap in g4catalog.CAPABILITIES:
        for method in cap.methods:
            ident = f"{cap.id}.{method.id}"
            cls = g4domain.DOMAINS.get(ident)
            if (not method.ready() or cls is None
                    or not issubclass(cls, g4domain.BlockDomain)
                    or issubclass(cls, g4domain.MaterialBlockDomain)):
                continue
            seeded = _handed(cls, {p.name: p.default for p in method.params})
            blank = _handed(cls, {})
            for key in sorted(set(seeded["settings"]) | set(blank["settings"])):
                if seeded["settings"].get(key) != blank["settings"].get(key):
                    found.add((ident, key, "the doors hand the block two settings"))
            if seeded["watch"] != blank["watch"]:
                found.add((ident, "watch", "the doors watch two quantities"))
            for param in cls.PARAM_INPUTS.values():
                if seeded["constants"][param] != blank["constants"][param]:
                    found.add((ident, param, "the doors hand the block two constants"))
            if seeded["asks"] != blank["asks"]:
                found.add((ident, ",".join(seeded["asks"] + blank["asks"]),
                           "one door asks for an input the other does not"))
            declared = {p.name: p.default for p in method.params}
            for key in cls.GIVEN:
                if key not in declared:
                    found.add((ident, key, "given, and not in the catalogue"))
                elif declared[key] is not None:
                    found.add((ident, key, "a number nobody gave is seeded"))
    return found


FALLS_THROUGH = re.compile(r"\)\s*or\b|\bor\s+0(\.0)?\)\s*or\b")


def scan():
    g4catalog._ensure_registered()
    found = set()
    for cap in g4catalog.CAPABILITIES:
        for method in cap.methods:
            if not method.ready():
                continue
            cls = g4domain.DOMAINS.get(f"{cap.id}.{method.id}")
            if cls is None:
                continue
            sources = _sources(cls, cap.id)
            for param in method.params:
                for how, value, text in (read for source in sources
                                         for read in _reads(source, param.name)):
                    if how == "stated_or" or FALLS_THROUGH.search(text):
                        continue
                    if how == "literal":
                        same = value == param.default or (
                            _blank(value) and _blank(param.default)
                            and not isinstance(param.default, bool))
                        if not same:
                            found.add((f"{cap.id}.{method.id}", param.name,
                                       "a literal fallback that is not the default"))
                    elif how == "none" and param.default is not None:
                        found.add((f"{cap.id}.{method.id}", param.name,
                                   "absent is None, the default is not"))
                    elif how == "computed" and _blank(param.default):
                        found.add((f"{cap.id}.{method.id}", param.name,
                                   "a computed fallback under a blank default"))
    return sorted(found | scan_blocks())
