"""
The person's own materials catalog (stage 7b, M5a): materials defined once,
kept on this computer, and named by the studies that use them.

The catalog is one file, `catalog.json` in "Geant4app materials" in the home
folder - beside the runs folder - or the file `GEANT4APP_CATALOG` names, said
as the person's choice. Schema `geant4app.materials`, version 1:

    {"schema": "geant4app.materials", "version": 1,
     "entries": {name: entry}}

An entry is a material's definition as it was made: `name`, `mixture` (as
`g4molecule.Mixture.to_dict` writes it), `molecules` (the person's own
molecules it uses, as `Molecule.to_dict` writes them), `colour`, `made`,
`changed` and `digest`.

THE DIGEST RULE. `digest` is the sha256, as 64 hex digits, of the UTF-8
bytes of the canonical JSON of {"name", "mixture", "molecules"}: keys sorted,
separators "," and ":" (no spaces), ensure_ascii off -

    json.dumps({"name": name, "mixture": mixture, "molecules": molecules},
               sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        .encode("utf-8")

`colour`, `made` and `changed` are outside it: a material repainted is the
same material. Two copies "differ" exactly when their digests do, so a study's
copy and the catalog's are compared by this rule and nothing else.

A study keeps its own copy of every material it names (`model.materials`,
read by `g4regions.SystemSpec`), and runs on it: the catalog never changes a
study. Where the catalog's entry differs from the study's copy, or the study
names a material this computer's catalog lacks, that is said on load - never
applied.

Writing is whole-file: the catalog is re-read before every write, written to a
temporary file beside it and put in its place (`os.replace`), and an entry
that changed on disk since it was read is said (`CatalogConflict`, naming the
entry and both digests) and not overwritten.
"""

import datetime
import hashlib
import json
import os

SCHEMA = "geant4app.materials"
VERSION = 1
CATALOG_VARIABLE = "GEANT4APP_CATALOG"
CATALOG_FILE = "catalog.json"
FOLDER = "Geant4app materials"
KEYS = ("schema", "version", "entries")
ENTRY_KEYS = ("name", "mixture", "molecules", "colour", "made", "changed", "digest")
DIGESTED = ("name", "mixture", "molecules")
# The four groups a value's tier is shown in; the tier's own word is always
# shown beside its group (Gate's condition on M5's plan): a `derived` value is
# never shown as measured without the word "derived".
TIER_GROUPS = {"measured": "MEASURED", "derived": "MEASURED",
               "mixed": "ESTIMATE", "estimated": "ESTIMATE", "class": "ESTIMATE",
               "stated": "YOURS", "n/a": "NOT KNOWN", None: "NOT KNOWN"}


class CatalogError(ValueError):
    """A catalog, or an entry, that is not of the shape this reader reads -
    said by where it is."""


class CatalogConflict(CatalogError):
    """An entry changed on disk since it was read: not overwritten."""

    def __init__(self, name, read, on_disk):
        self.name, self.read, self.on_disk = name, read, on_disk
        then = "absent" if read is None else read[:12] + "..."
        now = "absent" if on_disk is None else on_disk[:12] + "..."
        super().__init__(
            f"{name!r} changed in the catalog since it was read (digest {then} when "
            f"read, {now} on disk now): it is not overwritten - read the catalog "
            f"again and decide")


class Catalog:
    """The catalog read from `path`: `entries` {name: entry}, and `found`
    False where there is no file there (an empty catalog, said once)."""

    def __init__(self, path, entries, found):
        self.path, self.entries, self.found = path, entries, found

    def digests(self):
        """{name: digest} - what a writer hands back as what it read."""
        return {name: entry["digest"] for name, entry in self.entries.items()}


# ---------------------------------------------------------------------------
# Where it is
# ---------------------------------------------------------------------------

def catalog_path():
    """The catalog file: the one GEANT4APP_CATALOG names, else catalog.json in
    "Geant4app materials" in the home folder."""
    return os.environ.get(CATALOG_VARIABLE) or os.path.join(
        os.path.expanduser("~"), FOLDER, CATALOG_FILE)


def catalog_said(path):
    """Where the catalog `path` comes from, as a person is told it."""
    if os.environ.get(CATALOG_VARIABLE):
        return f"the materials catalog {CATALOG_VARIABLE} names, {path}"
    return f"your materials catalog {path} (set {CATALOG_VARIABLE} to choose another)"


# ---------------------------------------------------------------------------
# An entry
# ---------------------------------------------------------------------------

def canonical(name, mixture, molecules):
    """The bytes the digest is taken over - the rule in this module's
    docstring."""
    return json.dumps({"name": name, "mixture": mixture, "molecules": molecules},
                      sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def digest(name, mixture, molecules):
    return hashlib.sha256(canonical(name, mixture, molecules)).hexdigest()


def _now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def entry_of(name, mixture, molecules=None, colour=None, made=None, changed=None):
    """An entry for `mixture` (a dict, as Mixture.to_dict writes it) named
    `name`, with its digest by the rule."""
    molecules = dict(molecules or {})
    made = made or _now()
    return {"name": name, "mixture": mixture, "molecules": molecules,
            "colour": colour, "made": made, "changed": changed or made,
            "digest": digest(name, mixture, molecules)}


def check_entry(data, where):
    """`data` as an entry is written, its digest its definition's - else
    refused by `where` it is."""
    if not isinstance(data, dict):
        raise CatalogError(f"{where} is of kind {type(data).__name__}, and a material's "
                           f"entry is an object of {', '.join(ENTRY_KEYS)}")
    if sorted(data) != sorted(ENTRY_KEYS):
        raise CatalogError(f"{where} holds {', '.join(sorted(data)) or 'nothing'}, and a "
                           f"material's entry holds {', '.join(ENTRY_KEYS)}")
    if not isinstance(data["name"], str) or not data["name"].strip():
        raise CatalogError(f"{where}'s name is not a name")
    mixture = data["mixture"]
    if not isinstance(mixture, dict) or not isinstance(mixture.get("components"), list):
        raise CatalogError(f"{where}'s mixture is not a mixture as one is written "
                           f"(an object with its components)")
    if not isinstance(data["molecules"], dict) or not all(
            isinstance(m, dict) for m in data["molecules"].values()):
        raise CatalogError(f"{where}'s molecules are not molecules by name")
    if data["colour"] is not None and not isinstance(data["colour"], str):
        raise CatalogError(f"{where}'s colour is not a colour")
    for key in ("made", "changed"):
        if not isinstance(data[key], str):
            raise CatalogError(f"{where}'s {key} is not a time")
    stored = data["digest"]
    if not isinstance(stored, str) or len(stored) != 64:
        raise CatalogError(f"{where}'s digest is not a sha256 (64 hex digits)")
    if stored != digest(data["name"], mixture, data["molecules"]):
        raise CatalogError(f"{where}'s digest is not its definition's: the entry was "
                           f"changed after it was made")
    return data


# ---------------------------------------------------------------------------
# The file
# ---------------------------------------------------------------------------

def read_catalog(path=None):
    """The catalog at `path` (default `catalog_path()`), checked; a missing
    file is an empty catalog, `found` False."""
    path = os.path.abspath(path or catalog_path())
    if not os.path.exists(path):
        return Catalog(path, {}, False)
    try:
        with open(path, encoding="utf-8") as handle:
            raw = json.load(handle)
    except (OSError, ValueError) as error:
        raise CatalogError(f"{path} cannot be read as a materials catalog: "
                           f"{type(error).__name__}: {error}") from None
    if not isinstance(raw, dict):
        raise CatalogError(f"{path} is not a materials catalog: it is no JSON object")
    if raw.get("schema") != SCHEMA:
        raise CatalogError(f"{path} says it is {raw.get('schema')!r}, and this reader "
                           f"reads {SCHEMA!r}")
    if type(raw.get("version")) is not int or raw["version"] != VERSION:
        raise CatalogError(f"{path} is {SCHEMA} version {raw.get('version')!r}, and this "
                           f"reader knows version {VERSION}")
    unknown = sorted(set(raw) - set(KEYS))
    if unknown:
        raise CatalogError(f"{path} holds {', '.join(unknown)}, which a {SCHEMA} "
                           f"version {VERSION} catalog does not have")
    entries = raw.get("entries")
    if not isinstance(entries, dict):
        raise CatalogError(f"{path}'s entries are not entries by name")
    for name, entry in entries.items():
        check_entry(entry, f"{path}'s entry {name!r}")
        if entry["name"] != name:
            raise CatalogError(f"{path}'s entry {name!r} is named {entry['name']!r} "
                               f"inside: an entry is kept under its own name")
    return Catalog(path, dict(entries), True)


def _write(path, entries):
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    text = json.dumps({"schema": SCHEMA, "version": VERSION, "entries": entries},
                      indent=1, ensure_ascii=False)
    part = path + ".part"
    with open(part, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text + "\n")
    os.replace(part, path)


def _unchanged(catalog, name, read_digests):
    """Refuse where `name` on disk is not what the writer read."""
    on_disk = catalog.entries.get(name, {}).get("digest")
    if on_disk != read_digests.get(name):
        raise CatalogConflict(name, read_digests.get(name), on_disk)


def keep(entry, read_digests, path=None):
    """Keep `entry` in the catalog - new, or in place of the entry of its name
    as it was read (`read_digests`: {name: digest} of what was read; a name
    absent there was absent when read). Returns the catalog as written."""
    check_entry(entry, f"the entry {entry.get('name')!r}" if isinstance(entry, dict)
                else "the entry")
    catalog = read_catalog(path)
    _unchanged(catalog, entry["name"], read_digests)
    entries = dict(catalog.entries)
    entries[entry["name"]] = entry
    _write(catalog.path, entries)
    return Catalog(catalog.path, entries, True)


def remove(name, read_digests, path=None):
    """Remove `name` from the catalog, as it was read. Studies that name it
    keep their own copy."""
    catalog = read_catalog(path)
    if name not in catalog.entries:
        raise CatalogError(f"{name!r} is not in {catalog.path}")
    _unchanged(catalog, name, read_digests)
    entries = {n: e for n, e in catalog.entries.items() if n != name}
    _write(catalog.path, entries)
    return Catalog(catalog.path, entries, True)


def rename(old, new, read_digests, path=None):
    """`old` kept as `new` - its name is in its digest, so it is a new digest;
    studies that name `old` keep their own copy under that name."""
    catalog = read_catalog(path)
    if old not in catalog.entries:
        raise CatalogError(f"{old!r} is not in {catalog.path}")
    _unchanged(catalog, old, read_digests)
    if new in catalog.entries:
        raise CatalogError(f"{new!r} is already in {catalog.path}: a name is one material")
    was = catalog.entries[old]
    entries = {n: e for n, e in catalog.entries.items() if n != old}
    entries[new] = entry_of(new, was["mixture"], was["molecules"], was["colour"],
                            made=was["made"], changed=_now())
    _write(catalog.path, entries)
    return Catalog(catalog.path, entries, True)


# ---------------------------------------------------------------------------
# A study's copy beside the catalog
# ---------------------------------------------------------------------------

def _places(a, b, path=()):
    if isinstance(a, dict) and isinstance(b, dict):
        out = []
        for key in list(a) + [k for k in b if k not in a]:
            out += _places(a.get(key, _ABSENT), b.get(key, _ABSENT), path + (key,))
        return out
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        out = []
        for index, (x, y) in enumerate(zip(a, b)):
            out += _places(x, y, path + (index,))
        return out
    if a is not _ABSENT and b is not _ABSENT and type(a) is type(b) and a == b:
        return []
    return [(path, a, b)]


_ABSENT = object()


def _shown(value):
    return "absent" if value is _ABSENT else repr(value)


def differences(study_entry, catalog_entry):
    """Where a study's copy and the catalog's entry differ, by the digest's
    parts (the mixture, the molecules): [(place, the study's, the catalog's)],
    `place` dotted, a value absent on one side as "absent"."""
    out = []
    for part in ("mixture", "molecules"):
        for path, a, b in _places(study_entry.get(part, _ABSENT),
                                  catalog_entry.get(part, _ABSENT), (part,)):
            out.append((".".join(str(p) for p in path), _shown(a), _shown(b)))
    return out


def differences_said(name, study_entry, catalog_entry, shown=3):
    """One sentence: which numbers of `name` differ, both ways - said, never
    applied."""
    found = differences(study_entry, catalog_entry)
    places = "; ".join(f"{place}: {a} in the study, {b} in your catalog"
                       for place, a, b in found[:shown])
    if len(found) > shown:
        places += f"; and {len(found) - shown} more"
    return (f"{name} in your materials catalog is not this study's copy - {places}. "
            f"The study runs on its own copy; nothing from the catalog is applied")


def names_used(model):
    """The material names a model's regions name ({"mixture": {"material":
    name}}), in order, each once."""
    out = []
    for entry in ((model or {}).get("regions") or {}).values():
        mixture = entry.get("mixture") if isinstance(entry, dict) else None
        if isinstance(mixture, dict) and "material" in mixture:
            name = mixture["material"]
            if name not in out:
                out.append(name)
    return out


def said_on_load(model, path=None):
    """What a study's model is beside this computer's catalog, each a
    sentence: a material the catalog lacks (its copy serves; "Keep it in my
    catalog" is offered, never done unasked), and one whose catalog entry
    differs from the copy (both ways). A model naming no material reads no
    catalog and says nothing; no catalog file is said once."""
    used = names_used(model)
    if not used:
        return []
    table = (model or {}).get("materials")
    table = table if isinstance(table, dict) else {}
    try:
        catalog = read_catalog(path)
    except CatalogError as error:
        return [f"the materials catalog cannot be read ({error}): this study runs on "
                f"its own copies of {', '.join(used)}"]
    if not catalog.found:
        return [f"there is no materials catalog at {catalog.path}: this study runs on "
                f"its own copies of {', '.join(used)}"]
    said = []
    for name in used:
        copy = table.get(name)
        if not isinstance(copy, dict):
            continue                    # refused at compile, by name
        theirs = catalog.entries.get(name)
        if theirs is None:
            said.append(f"{name} is not in your materials catalog on this computer: "
                        f"the study runs on its own copy (Keep it in my catalog adds "
                        f"it; nothing is added unasked)")
        elif theirs["digest"] != copy.get("digest"):
            said.append(differences_said(name, copy, theirs))
    return said


# ---------------------------------------------------------------------------
# Tiers
# ---------------------------------------------------------------------------

def tier_group(word):
    """(group, word): the group a value's tier is shown in - MEASURED,
    ESTIMATE, YOURS or NOT KNOWN - and the tier's own word, always beside it."""
    if word not in TIER_GROUPS:
        raise CatalogError(f"{word!r} is no tier a value has "
                           f"({', '.join(w for w in TIER_GROUPS if w)})")
    return TIER_GROUPS[word], word if word is not None else "none"
