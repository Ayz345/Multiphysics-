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
    return sorted(found)
