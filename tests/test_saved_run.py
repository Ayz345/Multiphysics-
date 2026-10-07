"""
Stage 7b, M1a: a run written to disk, read back as the run it was, and what
it ran on said (Gate's C2 and the six conditions on M1's plan line).

    python tests/test_saved_run.py

Three runs are made once and saved: study 27 (fields as profiles), study 07
(a withheld signal, estimates mixed from parts) and the engine example
slab_too_hot (fields on a mesh, through g4wire's file). Study 28 is asserted
the same way in the solver tier, where OpenMC is.
"""
import copy
import json
import math
import os
import shutil
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import g4blocks  # noqa: E402,F401
import g4compile  # noqa: E402
import g4engine  # noqa: E402
import g4meshfield  # noqa: E402
import g4molecule  # noqa: E402
import g4props  # noqa: E402
import g4runfile  # noqa: E402
import g4study  # noqa: E402
import g4system  # noqa: E402

STUDIES = {"27": os.path.join(ROOT, "studies", "27_converge_plate.json"),
           "07": os.path.join(ROOT, "studies", "07_solid_state.json"),
           "08": os.path.join(ROOT, "studies", "08_electrolyzer.json"),
           "slab": os.path.join(ROOT, "examples", "engines", "slab_too_hot_study.json")}
RUNS = {}
TEMPS = []


def temp():
    """This file's own temporary folder, made when first asked for."""
    if not TEMPS:
        TEMPS.append(tempfile.mkdtemp(prefix="saved_run_test_"))
    return TEMPS[0]


def run(key):
    """(study, plan, result, folder) for one of STUDIES, run and saved once."""
    if key not in RUNS:
        study = g4study.Study.load(STUDIES[key])
        plan = g4compile.compile_study(study, study.spec())
        assert not plan.problems, (key, plan.problems)
        result = plan.run()
        folder = os.path.join(temp(), key)
        g4runfile.save(plan, result, folder)
        RUNS[key] = (study, plan, result, folder)
    return RUNS[key]


def copied(key):
    """A copy of a saved run's folder, to break."""
    folder = run(key)[3]
    target = tempfile.mkdtemp(prefix=f"broken_{key}_", dir=temp())
    shutil.rmtree(target)
    shutil.copytree(folder, target)
    return target


def bits(x):
    return struct.pack("<d", x)


def differences(a, b, path="result"):
    """Every place two values are not the same value of the same kind, a
    float by its bits (a NaN is the same NaN)."""
    if type(a) is not type(b):
        return [f"{path}: {type(a).__name__} against {type(b).__name__}"]
    if isinstance(a, float):
        return [] if bits(a) == bits(b) else [f"{path}: {a!r} against {b!r}"]
    if isinstance(a, (list, tuple)):
        if len(a) != len(b):
            return [f"{path}: {len(a)} items against {len(b)}"]
        out = []
        for i, (x, y) in enumerate(zip(a, b)):
            out += differences(x, y, f"{path}[{i}]")
        return out
    if isinstance(a, (set, frozenset)):
        return [] if a == b else [f"{path}: {sorted(a ^ b, key=repr)[:5]} differ"]
    if isinstance(a, dict):
        if list(a) != list(b):
            return [f"{path}: keys {list(a)[:8]} against {list(b)[:8]}"]
        out = []
        for k in a:
            out += differences(a[k], b[k], f"{path}[{k!r}]")
        return out
    return [] if a == b else [f"{path}: {a!r} against {b!r}"]


def field_as_data(field):
    if isinstance(field, g4meshfield.MeshField):
        transfer = None if field.transfer is None else g4meshfield._thawed(field.transfer)
        return ("mesh", field.mesh.to_dict(), tuple(field.values), field.kind,
                field.location, field.components, field.body, transfer)
    return ("profile", field.edges, field.values, field.kind, field.measures,
            field.axis, field.body)


class AValueIsWrittenAsWhatItIs(unittest.TestCase):
    """Condition 1: NaN and the infinities as named strings, a tuple and a set
    as named kinds; the reader refuses anything else."""

    def test_each_kind_comes_back_as_itself(self):
        value = {"a": [1.5, float("nan"), float("inf"), -float("inf"), 0.1 + 0.2],
                 "t": (1, (2.0, "x")), "s": {"b", "a"}, "n": None, "f": False,
                 3: "a key that is no string", "$like": "a tag's spelling as a key"}
        text = json.dumps(g4runfile.encode(value), allow_nan=False)
        self.assertNotIn("NaN", text)
        self.assertNotIn("Infinity", text)
        back = g4runfile.decode(json.loads(text))
        self.assertEqual(differences(value, back, "value"), [])

    def test_a_kind_not_named_is_refused_on_writing_by_where_it_is(self):
        with self.assertRaises(g4runfile.SavedRunError) as caught:
            g4runfile.encode({"data": {"x": [1.0, object()]}})
        self.assertIn("value['data']['x'][1]", str(caught.exception))
        self.assertIn("object", str(caught.exception))

    def test_the_reader_refuses_a_bare_nan_and_a_kind_it_does_not_know(self):
        with self.assertRaises(g4runfile.SavedRunError) as caught:
            g4runfile.loads('{"x": NaN}')
        self.assertIn("NaN", str(caught.exception))
        with self.assertRaises(g4runfile.SavedRunError) as caught:
            g4runfile.decode({"x": {"$complex": [1, 2]}})
        self.assertIn("$complex", str(caught.exception))
        with self.assertRaises(g4runfile.SavedRunError) as caught:
            g4runfile.decode({"x": {"$float": "half"}})
        self.assertIn("half", str(caught.exception))


class EveryAttributeIsClassed(unittest.TestCase):
    """A new attribute of Result is written, or said not to be, in the commit
    that adds it - as the sweep classes a study's keys."""

    def test_every_attribute_of_a_result_is_written_or_said(self):
        attributes = set(vars(g4system.Result([])))
        self.assertEqual(attributes - set(g4runfile.WRITTEN) - set(g4runfile.NOT_WRITTEN)
                         - {"fields"}, set())
        self.assertEqual(set(g4runfile.WRITTEN) - attributes, set())
        self.assertEqual(set(g4runfile.NOT_WRITTEN), {"restart"})


class ARunReadsBackBitForBit(unittest.TestCase):
    """C2(b): every value read back bit for bit - every signal, field, place
    and balance - on a run with profiles, one with a withheld signal and one
    on a mesh."""

    def check(self, key):
        _study, _plan, result, folder = run(key)
        saved = g4runfile.load(folder)
        self.assertIsInstance(saved, g4system.Result)
        for name in g4runfile.WRITTEN:
            self.assertEqual(differences(getattr(result, name), getattr(saved, name), name),
                             [], (key, name))
        self.assertEqual(list(result.fields), list(saved.fields))
        for name, series in result.fields.items():
            back = saved.fields[name]
            self.assertEqual(len(series), len(back), name)
            for (t, field), (t2, field2) in zip(series, back):
                self.assertEqual(bits(t), bits(t2))
                self.assertIs(type(field), type(field2))
                self.assertEqual(differences(field_as_data(field), field_as_data(field2),
                                             name), [])
        return result, saved

    def test_profiles(self):
        result, saved = self.check("27")
        self.assertTrue(result.fields, "27 records fields as profiles")
        for name in result.fields:
            self.assertEqual(differences(result.hottest(name), saved.hottest(name)), [])
            peak = result.hottest(name)[2]
            self.assertEqual(bits(result.fraction_above(name, peak / 2)),
                             bits(saved.fraction_above(name, peak / 2)))
            self.assertEqual(bits(result.time_above(name, peak / 2)),
                             bits(saved.time_above(name, peak / 2)))

    def test_a_withheld_signal(self):
        result, saved = self.check("07")
        self.assertTrue(result.withheld, "07 withholds a yield margin")
        self.assertEqual(saved.withheld, result.withheld)

    def test_a_mesh(self):
        result, saved = self.check("slab")
        meshed = [n for n, s in result.fields.items()
                  if isinstance(s[0][1], g4meshfield.MeshField)]
        self.assertTrue(meshed, "the slab records fields on a mesh")
        for name in meshed:
            a, b = result.hottest(name), saved.hottest(name)
            self.assertEqual(bits(a[0]), bits(b[0]))
            self.assertEqual(bits(a[2]), bits(b[2]))
            self.assertEqual(differences([getattr(a[1], k) for k in g4meshfield.Place.__slots__],
                                         [getattr(b[1], k) for k in g4meshfield.Place.__slots__],
                                         name), [])
            peak = a[2]
            self.assertEqual(bits(result.fraction_above(name, peak / 2)),
                             bits(saved.fraction_above(name, peak / 2)))
        self.assertTrue(result.sweep_balances)

    def test_signals_answer_as_they_did(self):
        result, saved = run("slab")[2], g4runfile.load(run("slab")[3])
        for name in result.names:
            self.assertEqual(differences(result.series(name), saved.series(name), name), [])
        self.assertEqual(differences(result.coupling_effort(), saved.coupling_effort()), [])


class ARecordSaysWhereItCameFrom(unittest.TestCase):
    """C2(a): a schema name and version, the app's commit, the study's digest
    and the fields file's sha256."""

    def test_the_record(self):
        study, _plan, _result, folder = run("slab")
        record = g4runfile.read_record(folder)
        self.assertEqual(record["schema"], g4runfile.SCHEMA)
        self.assertEqual(record["version"], g4runfile.VERSION)
        commit = record["app"]["commit"]
        self.assertTrue(commit == "unknown" or (len(commit) == 40 and int(commit, 16) >= 0))
        self.assertEqual(record["study_digest"], g4runfile.study_digest(study))
        self.assertEqual(record["fields_file"]["sha256"],
                         g4runfile.sha256_of(os.path.join(folder, g4runfile.FIELDS_FILE)))
        self.assertEqual(record["study"], study.to_dict())

    def test_a_run_with_no_mesh_has_no_fields_file_and_says_so(self):
        folder = run("27")[3]
        record = g4runfile.read_record(folder)
        self.assertIsNone(record["fields_file"])
        self.assertFalse(os.path.exists(os.path.join(folder, g4runfile.FIELDS_FILE)))


class WhatIsWrongIsRefusedByName(unittest.TestCase):
    """C2(a): a changed or missing file refused by name, never read around."""

    def refused(self, folder, *words):
        with self.assertRaises(g4runfile.SavedRunError) as caught:
            g4runfile.load(folder)
        for word in words:
            self.assertIn(word, str(caught.exception))
        return str(caught.exception)

    def rewrite(self, folder, change):
        path = os.path.join(folder, g4runfile.RUN_FILE)
        with open(path, encoding="utf-8") as handle:
            record = json.load(handle)
        change(record)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(record, handle)

    def test_no_folder_and_no_record(self):
        self.refused(os.path.join(temp(), "nothing here"), "nothing here")
        folder = copied("27")
        os.remove(os.path.join(folder, g4runfile.RUN_FILE))
        self.refused(folder, g4runfile.RUN_FILE)

    def test_not_json(self):
        folder = copied("27")
        with open(os.path.join(folder, g4runfile.RUN_FILE), "w") as handle:
            handle.write("{half a record")
        self.refused(folder, g4runfile.RUN_FILE)

    def test_another_schema_and_another_version(self):
        folder = copied("27")
        self.rewrite(folder, lambda r: r.update(schema="someone.else"))
        self.refused(folder, "someone.else", g4runfile.SCHEMA)
        folder = copied("27")
        self.rewrite(folder, lambda r: r.update(version=g4runfile.VERSION + 1))
        self.refused(folder, str(g4runfile.VERSION + 1))

    def test_a_key_this_reader_does_not_class(self):
        folder = copied("27")
        self.rewrite(folder, lambda r: r.update(extra=1))
        self.refused(folder, "extra")

    def test_a_changed_fields_file(self):
        folder = copied("slab")
        with open(os.path.join(folder, g4runfile.FIELDS_FILE), "ab") as handle:
            handle.write(b"\0")
        self.refused(folder, g4runfile.FIELDS_FILE, "sha256")

    def test_a_missing_fields_file(self):
        folder = copied("slab")
        os.remove(os.path.join(folder, g4runfile.FIELDS_FILE))
        self.refused(folder, g4runfile.FIELDS_FILE)

    def test_a_description_that_names_another_file(self):
        folder = copied("slab")
        shutil.copy(os.path.join(folder, g4runfile.FIELDS_FILE),
                    os.path.join(folder, "other.vtkhdf"))

        def elsewhere(record):
            record["fields_file"]["file"] = "other.vtkhdf"
        self.rewrite(folder, elsewhere)
        self.refused(folder, "other.vtkhdf", g4runfile.FIELDS_FILE)

    def test_a_run_with_no_mesh_that_names_a_file(self):
        folder = copied("27")
        self.rewrite(folder, lambda r: r.update(fields_file={"file": g4runfile.FIELDS_FILE,
                                                             "sha256": "0" * 64}))
        self.refused(folder, g4runfile.FIELDS_FILE)


class ASavedRunIsNotResumed(unittest.TestCase):
    """C2(c): restart is not written, the file says so, and a resume from a
    saved run is refused by name."""

    def test_refused(self):
        _study, plan, _result, folder = run("27")
        saved = g4runfile.load(folder)
        self.assertIsNone(saved.restart)
        self.assertIn("cannot be resumed", g4runfile.read_record(folder)["resume"])
        with self.assertRaises(g4system.SystemError) as caught:
            plan.run(resume=saved)
        self.assertIn("saved run", str(caught.exception))
        self.assertIn("cannot be resumed", str(caught.exception))


class WhereARunIsWritten(unittest.TestCase):
    """C2(f) and condition 5: never inside the repository by the app's
    default; the default said; a folder that holds something is not
    written over."""

    def test_the_default_is_outside_the_repository_and_said(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop(g4runfile.RUNS_VARIABLE, None)
            default = os.path.abspath(g4runfile.runs_folder())
        self.assertFalse(default.startswith(os.path.abspath(ROOT) + os.sep), default)
        chosen = os.path.join(temp(), "my runs")
        with patch.dict(os.environ, {g4runfile.RUNS_VARIABLE: chosen}):
            _study, plan, result, _folder = run("27")
            saved = g4runfile.save(plan, result)
        self.assertTrue(os.path.abspath(saved.folder).startswith(os.path.abspath(chosen)))
        self.assertIn(g4runfile.RUNS_VARIABLE, saved.said)
        self.assertIn(saved.folder, saved.said)
        g4runfile.load(saved.folder)

    def test_a_folder_chosen_is_said_as_chosen(self):
        _study, plan, result, _folder = run("27")
        folder = os.path.join(temp(), "chosen")
        saved = g4runfile.save(plan, result, folder)
        self.assertIn("the folder you chose", saved.said)

    def test_a_folder_that_holds_something_is_not_written_over(self):
        _study, plan, result, folder = run("27")
        with self.assertRaises(g4runfile.SavedRunError) as caught:
            g4runfile.save(plan, result, folder)
        self.assertIn(folder, str(caught.exception))


class WhatARunRanOn(unittest.TestCase):
    """What a saved run records of the properties it ran on (M1_PLAN_LINE's
    "materials", Gate's 07:50 ruling, conditions 2 and 4)."""

    def test_every_body_with_matter_and_its_rows(self):
        study, plan, _result, folder = run("07")
        record = g4runfile.read_record(folder)
        spec = study.spec()
        bodies = record["materials"]["bodies"]
        self.assertEqual(sorted(bodies),
                         sorted(n for n, r in spec.regions.items() if r.mixture))
        used = g4study.properties_used(study, spec)
        for body, props in used.items():
            rows = {row["property"]: row for row in bodies[body]["rows"]
                    if row["how"] == "read by a method"}
            self.assertEqual(sorted(rows), sorted(props), body)
            for name, uses in props.items():
                row = rows[name]
                self.assertEqual([tuple(u) for u in row["uses"]],
                                 [tuple(u) for u in uses], (body, name))
                if name == "density":
                    self.assertEqual(bits(row["value"]),
                                     bits(spec.regions[body].density()), body)
                    continue
                found = spec.regions[body].material_property(
                    name, spec.regions[body].temperature)
                self.assertEqual(row["word"], g4props.tier_word(found), (body, name))
                if found is not None and found.known():
                    self.assertEqual(bits(row["value"]), bits(float(found.value)))
                    self.assertEqual(row["tier"], found.tier)
                    self.assertEqual(row["source"], found.source)
        electrolyte = {row["property"]: row for row in bodies["Electrolyte"]["rows"]}
        self.assertEqual(electrolyte["yield_strength"]["word"], "NOT KNOWN")
        self.assertEqual(electrolyte["youngs_modulus"]["word"], "ESTIMATE")

    def test_the_mixture_and_its_phase_as_read(self):
        study, _plan, _result, folder = run("07")
        record = g4runfile.read_record(folder)
        spec = study.spec()
        for body, entry in record["materials"]["bodies"].items():
            mixture = spec.regions[body].mixture
            self.assertEqual(entry["mixture"], mixture.to_dict(measured=True))
            self.assertEqual(entry["phase"], mixture.dominant_phase())
            self.assertEqual(entry["phase_by"], "its largest part")
        water = g4molecule.material("Light water").mixture()
        entry = g4runfile.body_entry("Pool", water, 350.0, [], [])
        self.assertEqual(entry["phase"], "liquid")
        self.assertEqual(entry["phase_by"], "its label, Light water")

    def test_a_property_read_from_a_curve_says_the_curve(self):
        water = g4molecule.material("Light water").mixture()
        use = g4study.PropertyUse("heat_conduction", "the body's own", None)
        entry = g4runfile.body_entry("Pool", water, 350.0, [("conductivity", [use])], [])
        row = entry["rows"][0]
        self.assertEqual(row["at"], 350.0)
        self.assertTrue(row["curve"], row)
        self.assertIn("curve", row["said"])
        self.assertEqual(row["source"], water.property("conductivity", 350.0).source)

    def test_a_body_read_by_nothing_is_said(self):
        water = g4molecule.material("Light water").mixture()
        entry = g4runfile.body_entry("Pool", water, 300.0, [], [])
        self.assertEqual(entry["rows"], [])
        self.assertEqual(entry["read_by"], "nothing")

    def test_the_account_verbatim(self):
        _study, plan, _result, folder = run("08")
        record = g4runfile.read_record(folder)
        self.assertEqual(record["account"]["notes"], plan.notes)
        self.assertTrue(any("mass_flow" in n and "no load this app applies" in n
                            for n in record["account"]["notes"]))
        saved = g4runfile.load(folder)
        self.assertEqual(saved.account["notes"], plan.notes)


class WhatEachEngineReads(unittest.TestCase):
    """Gate's 07:50 ruling: per engine use, what it took from the body and
    what it had stated on its connection, from the adapter's own tables."""

    def test_the_slab_read_by_meshfem_and_its_conductivity_stated(self):
        _study, plan, _result, folder = run("slab")
        block = next(b for b in plan.engines.values() if b.adapter.ID == "meshfem")
        entry = g4runfile.read_record(folder)["materials"]["bodies"]["Slab"]
        rows = [r for r in entry["rows"] if r.get("by") == block.name]
        read = {r["property"]: r for r in rows if r["how"] == f"read by {block.name}"}
        self.assertEqual(sorted(read), sorted(block.adapter.BODY_READS))
        self.assertEqual(bits(read["temperature"]["value"]),
                         bits(float(plan.spec.regions["Slab"].temperature)))
        stated = [r for r in rows if r["how"] == f"stated on {block.name}"]
        self.assertEqual([r["property"] for r in stated], ["conductivity"])
        self.assertEqual(stated[0]["value"], block.adapter.options()["conductivity"])
        self.assertIn(block.name, entry["read_by"])

    def test_a_reference_case_says_what_it_checks_unchanged(self):
        study = g4study.Study.load(os.path.join(ROOT, "studies", "28_coupled_pin.json"))
        plan = g4compile.compile_study(study, study.spec())
        rows = g4runfile.engine_rows(plan)["Fuel"]
        openmc = next(b for b in plan.engines.values() if b.adapter.ID == "openmc")
        checked = [r for r in rows if r["how"] == f"checked unchanged by {openmc.name}"]
        self.assertEqual([r["keys"] for r in checked], [["composition", "elements", "phase"]])
        stated = next(r for r in rows if r["how"] == f"stated on {openmc.name}")
        self.assertEqual(stated["property"], "composition")
        self.assertEqual(stated["value"],
                         openmc.adapter.options()["regions"]["Fuel"]["material_id"])
        self.assertEqual(sorted({r["by"] for r in rows}),
                         sorted(b.name for b in plan.engines.values()))


class TodaysLibraryIsSaidNotUsed(unittest.TestCase):
    """Condition 4: on reopen the saved rows stand; where today's library
    answers a row differently, the difference is said with both numbers."""

    def test_a_moved_library_value_is_said_and_the_saved_row_kept(self):
        study, _plan, result, folder = run("07")
        record = g4runfile.read_record(folder)
        row = next(r for r in record["materials"]["bodies"]["Electrolyte"]["rows"]
                   if r["property"] == "youngs_modulus")
        real = g4molecule.Mixture.property

        def moved(mixture, name, temperature=None):
            value = real(mixture, name, temperature)
            if name == "youngs_modulus" and value is not None:
                return g4props.Value(name, float(value.value) * 2, value.unit,
                                     value.tier, value.source, value.note)
            return value
        with patch.object(g4molecule.Mixture, "property", moved):
            saved = g4runfile.load(folder)
        said = [s for s in saved.said if "youngs_modulus" in s and "Electrolyte" in s]
        self.assertEqual(len(said), 1, saved.said)
        self.assertIn(f"{row['value']:.6g}", said[0])
        self.assertIn(f"{row['value'] * 2:.6g}", said[0])
        kept = next(r for r in saved.materials["bodies"]["Electrolyte"]["rows"]
                    if r["property"] == "youngs_modulus")
        self.assertEqual(bits(kept["value"]), bits(row["value"]))
        self.assertEqual(differences(result.data, saved.data), [])

    def test_nothing_said_where_nothing_moved(self):
        saved = g4runfile.load(run("07")[3])
        self.assertEqual([s for s in saved.said if "today's library" in s], [])


class AnotherStudyIsSaid(unittest.TestCase):
    """Condition 3: a study whose digest differs from the run's is said by
    name on reopen."""

    def test_said(self):
        study, _plan, _result, folder = run("27")
        self.assertEqual(g4runfile.load(folder, study=study).said, [])
        other = copy.deepcopy(study)
        other.title = "Another title"
        said = g4runfile.load(folder, study=other).said
        self.assertEqual(len(said), 1, said)
        self.assertIn(g4runfile.study_digest(study)[:12], said[0])
        self.assertIn(g4runfile.study_digest(other)[:12], said[0])


def tearDownModule():
    for folder in TEMPS:
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    print("A RUN IS SAVED AS IT RAN, AND WHAT IT RAN ON IS SAID")
    unittest.main(verbosity=1)
