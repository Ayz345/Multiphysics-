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
entry and both digests) and not overwritten. One writer at a time: each holds
the operating system's lock on `catalog.json.lock` across its re-read, check
and replace, and writes a temporary file of its own (M5a's review 1, AD1); a
writer, a replace or a read that cannot go ahead is refused by name, nothing
written.
"""

import contextlib
import datetime
import hashlib
import json
import os
import tempfile
import time

try:
    import msvcrt
except ImportError:             # off Windows
    msvcrt = None
    import fcntl

SCHEMA = "geant4app.materials"
VERSION = 1
CATALOG_VARIABLE = "GEANT4APP_CATALOG"
CATALOG_FILE = "catalog.json"
LOCK_SUFFIX = ".lock"
LOCK_AT = 1 << 20               # the byte the operating system's lock holds
LOCK_WAIT = 10.0                # s a writer waits for another writer's lock
REPLACE_WAIT = 2.0              # s a replace waits for a reader to let the file go
OPEN_WAIT = 2.0                 # s a read waits for a writer's replace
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
    docstring. A definition those bytes cannot be made of - text that is not
    UTF-8 (a lone surrogate), nesting deeper than the writer recurses - is
    refused by name (M5a's review 1, AD3: it was a bare error)."""
    try:
        return json.dumps({"name": name, "mixture": mixture, "molecules": molecules},
                          sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False).encode("utf-8")
    except UnicodeEncodeError:
        raise CatalogError(f"the material {name!r} holds text that is not UTF-8 (a "
                           f"lone surrogate), so it has no digest") from None
    except RecursionError:
        raise CatalogError(f"the material {name!r} nests deeper than a material is "
                           f"read, so it has no digest") from None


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
    try:
        own = digest(data["name"], mixture, data["molecules"])
    except CatalogError as error:
        raise CatalogError(f"{where}: {error}") from None
    if stored != own:
        raise CatalogError(f"{where}'s digest is not its definition's: the entry was "
                           f"changed after it was made")
    return data


# ---------------------------------------------------------------------------
# The file
# ---------------------------------------------------------------------------

def _where(path):
    return os.path.abspath(path or catalog_path())


def _patiently(action, wait):
    """`action()`, tried again for up to `wait` seconds while Windows says
    another program has the file open (PermissionError) - a writer's replace
    and a reader's open meet only for that long."""
    end = time.monotonic() + wait
    while True:
        try:
            return action()
        except PermissionError:
            if time.monotonic() >= end:
                raise
            time.sleep(0.02)


def _text(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def read_catalog(path=None):
    """The catalog at `path` (default `catalog_path()`), checked; a missing
    file is an empty catalog, `found` False."""
    path = _where(path)
    if not os.path.exists(path):
        return Catalog(path, {}, False)
    try:
        raw = _patiently(lambda: _text(path), OPEN_WAIT)
    except (OSError, ValueError, RecursionError) as error:
        what = ("it nests deeper than a catalog is read" if isinstance(error, RecursionError)
                else f"{type(error).__name__}: {error}")
        raise CatalogError(f"{path} cannot be read as a materials catalog: "
                           f"{what}") from None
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


def _lock(handle):
    """The operating system's lock on one byte at LOCK_AT, far past the
    holder's line, so the line can be read while the byte is held."""
    handle.seek(LOCK_AT)
    if msvcrt:
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


def _unlock(handle):
    handle.seek(LOCK_AT)
    if msvcrt:
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _holder(lock):
    """Who holds the lock, as its holder wrote it ("process N since T")."""
    try:
        with open(lock, encoding="utf-8") as handle:
            line = handle.readline().strip()
    except (OSError, ValueError):
        line = ""
    return line or "a writer that has not said who it is"


@contextlib.contextmanager
def _held(path):
    """
    The catalog's lock, held by one writer across its re-read, its check and
    its replace (M5a's review 1, AD1: two writers at once each wrote back a
    whole file without the other's entry). The lock is the operating
    system's, on `<catalog>.lock` beside the catalog, and its holder writes
    its line there ("process N since T"), emptied when it lets go. A writer
    that dies lets go with it - the operating system's lock goes with the
    process - so no lock is left behind by a holder that is gone. Held by
    another writer for LOCK_WAIT seconds: refused by name - who holds it,
    since when, where the file is - and nothing written. Reading takes no
    lock: `os.replace` puts a whole file in place.
    """
    os.makedirs(os.path.dirname(path), exist_ok=True)
    lock = path + LOCK_SUFFIX
    number = os.open(lock, os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0), 0o644)
    with os.fdopen(number, "r+b") as handle:
        end = time.monotonic() + LOCK_WAIT
        while True:
            try:
                _lock(handle)
                break
            except OSError:
                if time.monotonic() >= end:
                    raise CatalogError(
                        f"the materials catalog is being written by {_holder(lock)}, "
                        f"which has held its lock {lock} for {LOCK_WAIT:g} s or more: "
                        f"nothing was written here - try again") from None
                time.sleep(0.02)
        try:
            handle.seek(0)
            handle.truncate()
            handle.write(f"process {os.getpid()} since {_now()}\n".encode("utf-8"))
            handle.flush()
            yield
        finally:
            handle.seek(0)
            handle.truncate()
            handle.flush()
            _unlock(handle)


def _write(path, entries):
    """The whole catalog written to a temporary file of this writer's own
    beside it, then put in its place; called with the lock held."""
    text = json.dumps({"schema": SCHEMA, "version": VERSION, "entries": entries},
                      indent=1, ensure_ascii=False)
    number, part = tempfile.mkstemp(dir=os.path.dirname(path),
                                    prefix=os.path.basename(path) + ".", suffix=".part")
    try:
        with os.fdopen(number, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text + "\n")
        try:
            _patiently(lambda: os.replace(part, path), REPLACE_WAIT)
        except PermissionError:
            raise CatalogError(f"{path} is held open by another program, so it could "
                               f"not be replaced: nothing was written - try again") from None
    finally:
        if os.path.exists(part):
            os.remove(part)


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
    path = _where(path)
    with _held(path):
        catalog = read_catalog(path)
        _unchanged(catalog, entry["name"], read_digests)
        entries = dict(catalog.entries)
        entries[entry["name"]] = entry
        _write(path, entries)
    return Catalog(path, entries, True)


def remove(name, read_digests, path=None):
    """Remove `name` from the catalog, as it was read. Studies that name it
    keep their own copy."""
    path = _where(path)
    with _held(path):
        catalog = read_catalog(path)
        if name not in catalog.entries:
            raise CatalogError(f"{name!r} is not in {path}")
        _unchanged(catalog, name, read_digests)
        entries = {n: e for n, e in catalog.entries.items() if n != name}
        _write(path, entries)
    return Catalog(path, entries, True)


def rename(old, new, read_digests, path=None):
    """`old` kept as `new` - its name is in its digest, so it is a new digest;
    studies that name `old` keep their own copy under that name. A new name
    that `keep` would refuse is refused here, before anything is read (M5a's
    review 1, AD2: one was written, and the catalog then read as nothing)."""
    if not isinstance(new, str) or not new.strip():
        raise CatalogError(f"{new!r} is not a name: a material is named by text")
    path = _where(path)
    with _held(path):
        catalog = read_catalog(path)
        if old not in catalog.entries:
            raise CatalogError(f"{old!r} is not in {path}")
        _unchanged(catalog, old, read_digests)
        if new in catalog.entries:
            raise CatalogError(f"{new!r} is already in {path}: a name is one material")
        was = catalog.entries[old]
        entries = {n: e for n, e in catalog.entries.items() if n != old}
        entries[new] = check_entry(
            entry_of(new, was["mixture"], was["molecules"], was["colour"],
                     made=was["made"], changed=_now()), f"the entry {new!r}")
        _write(path, entries)
    return Catalog(path, entries, True)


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
