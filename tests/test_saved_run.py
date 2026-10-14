"""
Stage 7b, M1a: a run written to disk, read back as the run it was, and what
it ran on said (Gate's C2 and the six conditions on M1's plan line).

    python tests/test_saved_run.py

Three runs are made once and saved: study 27 (fields as profiles), study 07
(a withheld signal, estimates mixed from parts) and the engine example
slab_too_hot (fields on a mesh, through g4wire's file); and study 02 once
with three edits made before its run (Reviewer's I1). Study 28 is asserted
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
import g4catalog  # noqa: E402
import g4compile  # noqa: E402
import g4engine  # noqa: E402
import g4meshfield  # noqa: E402
import g4molecule  # noqa: E402
import g4props  # noqa: E402
import g4reduce  # noqa: E402
import g4runfile  # noqa: E402
import g4study  # noqa: E402
import g4studytypes  # noqa: E402
import g4system  # noqa: E402

STUDIES = {"27": os.path.join(ROOT, "studies", "27_converge_plate.json"),
           "07": os.path.join(ROOT, "studies", "07_solid_state.json"),
           "08": os.path.join(ROOT, "studies", "08_electrolyzer.json"),
           "slab": os.path.join(ROOT, "examples", "engines", "slab_too_hot_study.json"),
           "18": os.path.join(ROOT, "studies", "18_hypersonic.json")}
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
        self.assertEqual(record["study"], g4runfile.study_as_run(study))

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
            self.assertEqual(entry["phase_by"], f"its label, {mixture.label}"
                             if mixture.label else "its largest part")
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
        self.assertTrue(any("has nothing feeding it" in n for n in record["account"]["notes"]))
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
        self.assertIn(f"title: {study.title!r} in the run, 'Another title' in the "
                      f"study open now", said[0])


STUDY_02 = os.path.join(ROOT, "studies", "02_fusion.json")
EDITED = {}


def edited_02():
    """Study 02 run once with three edits made before the run, as the body
    panel makes them: Armour's conductivity stated 30 W/m/K, Heatsink filled
    with Aluminium 6061 (its file says Copper since M0b's re-make), Breeder
    starting at 300 K. (study, spec, plan, folder)."""
    if not EDITED:
        study = g4study.Study.load(STUDY_02)
        spec = study.spec()
        spec.regions["Armour"].mixture.state("conductivity", 30.0)
        alloy = g4molecule.material("Aluminium 6061")
        spec.regions["Heatsink"].mixture, _note = g4molecule.picked_mixture(
            alloy.name, alloy.components, alloy.density, alloy.basis)
        spec.regions["Breeder"].temperature = 300.0
        plan = g4compile.compile_study(study, spec)
        assert not plan.problems, plan.problems
        result = plan.run()
        folder = os.path.join(temp(), "02_edited")
        g4runfile.save(plan, result, folder)
        EDITED.update(study=study, spec=spec, plan=plan, folder=folder)
    return EDITED["study"], EDITED["spec"], EDITED["plan"], EDITED["folder"]


class TheStudyIsRecordedAsItRan(unittest.TestCase):
    """Reviewer's I1 on M1a (Gate's ruling): the record's study is the study
    with the system it ran on (`plan.spec.to_dict(measured=True)`), not the
    model it was loaded with; its digest is over that; a study open on
    reopen is digested the same way, and where the two differ is named both
    ways."""

    def test_each_edit_made_before_the_run_is_in_the_record(self):
        _study, _spec, _plan, folder = edited_02()
        regions = g4runfile.read_record(folder)["study"]["model"]["regions"]
        self.assertEqual(regions["Armour"]["mixture"]["stated"]["conductivity"]["value"], 30.0)
        self.assertEqual(regions["Heatsink"]["mixture"].get("label"), "Aluminium 6061")
        self.assertEqual(regions["Breeder"]["temperature"], 300.0)

    def test_the_record_and_its_materials_agree(self):
        _study, _spec, _plan, folder = edited_02()
        record = g4runfile.read_record(folder)
        for body, entry in record["materials"]["bodies"].items():
            ran = record["study"]["model"]["regions"][body]
            self.assertEqual(entry["temperature"], ran["temperature"], body)
            self.assertEqual(entry["mixture"], ran["mixture"], body)

    def test_each_edit_is_said_beside_the_unedited_file_both_ways(self):
        _study, _spec, _plan, folder = edited_02()
        said = g4runfile.load(folder, study=g4study.Study.load(STUDY_02)).said
        digest = [s for s in said if "not the same study" in s]
        self.assertEqual(len(digest), 1, said)
        self.assertIn("Armour's mixture.stated", digest[0])
        self.assertIn("Heatsink's mixture", digest[0])
        self.assertIn("Breeder's temperature: 300.0 in the run, 800.0 in the study "
                      "open now", digest[0])

    def test_an_edit_after_the_run_is_said_the_other_way(self):
        study, _plan, _result, folder = run("27")
        spec = study.spec()
        body = next(name for name, region in spec.regions.items() if region.mixture)
        before = spec.regions[body].temperature
        spec.regions[body].temperature = before + 7.0
        said = g4runfile.load(folder, study=study, spec=spec).said
        self.assertEqual(len(said), 1, said)
        self.assertIn(f"{body}'s temperature: {before!r} in the run, "
                      f"{before + 7.0!r} in the study open now", said[0])

    def test_the_windows_save_reads_as_the_study_it_ran(self):
        study, spec, _plan, folder = edited_02()
        path = os.path.join(temp(), "02_saved_by_the_window.json")
        copy.deepcopy(study).save(path, spec)
        self.assertEqual(g4runfile.load(folder, study=g4study.Study.load(path)).said, [])

    def test_an_unedited_run_reads_as_its_own_file(self):
        for key in ("27", "07", "slab"):
            with self.subTest(study=key):
                study, plan, _result, folder = run(key)
                self.assertEqual(g4runfile.load(folder, study=g4study.Study.load(
                    STUDIES[key])).said, [])
                self.assertEqual(g4runfile.read_record(folder)["study_digest"],
                                 g4runfile.study_digest(g4study.Study.load(STUDIES[key])))

    def test_a_record_whose_study_is_not_its_digest_is_refused(self):
        folder = copied("27")
        path = os.path.join(folder, g4runfile.RUN_FILE)
        with open(path, encoding="utf-8") as handle:
            record = json.load(handle)
        record["study"]["title"] = "Edited by hand"
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(record, handle)
        with self.assertRaises(g4runfile.SavedRunError) as caught:
            g4runfile.load(folder)
        self.assertIn("digest", str(caught.exception))


class TwoSavesInOneSecondAreBothKept(unittest.TestCase):
    """Reviewer's I2 on M1a: in the runs folder a name already taken gets a
    number; a folder the person chose is still never written over."""

    def test_both_kept_and_numbered(self):
        _study, plan, result, _folder = run("27")
        base = os.path.join(temp(), "runs for I2")
        with patch.dict(os.environ, {g4runfile.RUNS_VARIABLE: base}),                 patch.object(g4runfile, "_folder_name", return_value="same second"):
            first = g4runfile.save(plan, result)
            second = g4runfile.save(plan, result)
            third = g4runfile.save(plan, result)
        self.assertEqual([os.path.basename(s.folder) for s in (first, second, third)],
                         ["same second", "same second (2)", "same second (3)"])
        for saved in (first, second, third):
            self.assertIn(saved.folder, saved.said)
            g4runfile.load(saved.folder)


class WhereTheRunsFolderIsSaid(unittest.TestCase):
    """Reviewer's I3 on M1a (Gate's ruling): GEANT4APP_RUNS is said as the
    variable's choice, and as inside the app's repository where it is; the
    default as the app's."""

    def test_the_default_is_said_as_the_apps(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop(g4runfile.RUNS_VARIABLE, None)
            said = g4runfile.runs_folder_said(g4runfile.runs_folder())
        self.assertIn("the app's runs folder", said)
        self.assertNotIn("inside the app's repository", said)

    def test_the_variable_is_said_as_its_choice_and_inside_when_inside(self):
        repository = os.path.join(temp(), "a repository")
        inside = os.path.join(repository, "studies", "runs")
        outside = os.path.join(temp(), "elsewhere")
        _study, plan, result, _folder = run("27")
        with patch.object(g4runfile, "ROOT", repository):
            for folder, is_inside in ((inside, True), (outside, False)):
                with self.subTest(inside=is_inside),                         patch.dict(os.environ, {g4runfile.RUNS_VARIABLE: folder}):
                    saved = g4runfile.save(plan, result)
                    self.assertIn(f"the runs folder {g4runfile.RUNS_VARIABLE} names", saved.said)
                    self.assertNotIn("the app's runs folder", saved.said)
                    self.assertEqual("inside the app's repository" in saved.said, is_inside,
                                     saved.said)


class AMalformedRecordIsRefusedByName(unittest.TestCase):
    """Reviewer's I4 on M1a: a kind of the wrong shape and a result whose
    names, series and times do not fit are refused as SavedRunError, by
    where they are - never a bare TypeError or ValueError."""

    def refused(self, change):
        folder = copied("27")
        path = os.path.join(folder, g4runfile.RUN_FILE)
        with open(path, encoding="utf-8") as handle:
            record = json.load(handle)
        change(record["result"])
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(record, handle)
        try:
            g4runfile.load(folder)
        except g4runfile.SavedRunError as error:
            return str(error)
        except Exception as error:          # noqa: BLE001
            self.fail(f"{type(error).__name__}: {error}")
        self.fail("loaded")

    def test_a_set_holding_a_list(self):
        said = self.refused(lambda r: r.update(invalid_signals={"$set": [[1, 2]]}))
        self.assertIn("invalid_signals", said)
        self.assertIn("$set element 0", said)

    def test_a_dict_pair_of_three_and_a_pair_that_is_no_list(self):
        said = self.refused(lambda r: r.update(held={"$dict": [[1, 2, 3]]}))
        self.assertIn("held", said)
        self.assertIn("$dict item 0", said)
        said = self.refused(lambda r: r.update(held={"$dict": ["ab"]}))
        self.assertIn("$dict item 0", said)

    def test_a_dict_key_that_cannot_be_one(self):
        said = self.refused(lambda r: r.update(held={"$dict": [[[1], 2]]}))
        self.assertIn("held", said)
        self.assertIn("$dict key 0", said)

    def test_names_that_are_not_the_series(self):
        said = self.refused(lambda r: r.update(names=r["names"][:1]))
        self.assertIn("result data", said)
        said = self.refused(lambda r: r.update(names=r["names"] + r["names"][:1]))
        self.assertIn("more than once", said)

    def test_a_series_not_as_long_as_t(self):
        def shorter(r):
            name = r["names"][0]
            r["data"][name] = r["data"][name][:-1]
        said = self.refused(shorter)
        self.assertIn("samples, and t holds", said)

    def test_a_section_of_the_wrong_shape(self):
        # Reviewer's K2 on M1a: every section, not only the result.
        for key, value, words in (("study_digest", 5, "study_digest is of kind int"),
                                  ("materials", [], "materials is of kind list"),
                                  ("fields", [], "fields is of kind list"),
                                  ("account", 3, "account is of kind int"),
                                  ("materials", {}, "materials.bodies is missing"),
                                  ("study_digest", "abc", "not a sha256")):
            with self.subTest(key=key, value=value):
                folder = copied("27")
                path = os.path.join(folder, g4runfile.RUN_FILE)
                with open(path, encoding="utf-8") as handle:
                    record = json.load(handle)
                record[key] = value
                with open(path, "w", encoding="utf-8") as handle:
                    json.dump(record, handle)
                with self.assertRaises(g4runfile.SavedRunError) as caught:
                    g4runfile.load(folder)
                self.assertIn(words, str(caught.exception))

    def test_times_that_are_not_numbers_and_an_attribute_missing(self):
        self.assertIn("result t", self.refused(lambda r: r.update(t=["0"] + r["t"][1:])))
        self.assertIn("steps", self.refused(lambda r: r.pop("steps")))


class AReopenHereFindsItsMeshesChecked(unittest.TestCase):
    """Stage 7b, M1b: a run reopened in the process that saved it finds its
    meshes' verdicts kept, and checks none again; another process checks them
    whole (tests/test_mesh_verdict.py)."""

    def test_the_slab_reopened_here_checks_no_mesh_again(self):
        _study, _plan, result, folder = run("slab")
        calls = []
        find = g4meshfield.Mesh._find_problems

        def counted(mesh):
            calls.append(len(mesh.points))
            return find(mesh)

        with patch.object(g4meshfield.Mesh, "_find_problems", counted):
            saved = g4runfile.load(folder)
            meshed = [field for samples in saved.fields.values()
                      for _t, field in samples
                      if isinstance(field, g4meshfield.MeshField)]
            self.assertTrue(meshed)
            for field in meshed:
                self.assertEqual(field.problems(), [])
        self.assertEqual(calls, [])


# ---------------------------------------------------------------------------
# Stage 7b, M1c: the limit each goal was judged by (N3), and two runs compared
# (C4)
# ---------------------------------------------------------------------------

def record_of(folder):
    with open(os.path.join(folder, g4runfile.RUN_FILE), encoding="utf-8") as handle:
        return json.load(handle)


def rewritten(key, change):
    """A copy of a saved run whose record `change` has edited."""
    folder = copied(key)
    record = record_of(folder)
    change(record)
    with open(os.path.join(folder, g4runfile.RUN_FILE), "w", encoding="utf-8") as handle:
        json.dump(record, handle)
    return folder


def as_version_1(record):
    record.pop("limits")
    record["result"].pop("windows")
    record.pop("within")
    record["version"] = 1


def as_version_2(record):
    record["result"].pop("windows")
    record.pop("within")
    record["version"] = 2


def as_version_3(record):
    record.pop("within")
    record["version"] = 3


WINDOWS = [{"window": 1, "t": 0.01, "iterations": 4, "converged": True,
            "residuals": [[1.0], [2.4e-3], [1.8e-3], [8.2e-6]],
            "heat_out_of_solid": 412.5, "heat_into_fluid": 412.4,
            "balance": 2.4e-4,
            "interface": {"solid": {"temperature": [304.0, 304.4],
                                    "heat_flux": [3672.7, 2451.0]},
                          "fluid": {"temperature": [303.9, 304.2, 304.5]}}},
           {"window": 2, "t": 0.02, "iterations": 1, "converged": False,
            "residuals": [[2.0e-3]], "heat_out_of_solid": 410.0,
            "heat_into_fluid": 409.0, "balance": 2.4e-3}]


def goal_g3(saved):
    return next(g4study.Goal.from_dict(goal) for goal in saved.study["goals"]
                if goal.get("id") == "g3")


def answer(plan, result, goal):
    import g4interview
    return g4interview._goal_answer(plan, result, goal)


class EachGoalsLimitIsRecorded(unittest.TestCase):
    def test_the_record_holds_what_goal_limit_returned_at_save(self):
        for key in ("slab", "18"):
            with self.subTest(key=key):
                study, plan, _result, folder = run(key)
                record = record_of(folder)
                self.assertEqual(record["version"], 4)
                self.assertEqual(record["limits"],
                                 json.loads(json.dumps(g4runfile.limits_of(plan.study))))
                self.assertEqual([e["goal"] for e in record["limits"]],
                                 [goal.to_dict() for goal in study.goals])
        g3 = record_of(run("18")[3])["limits"][2]
        self.assertEqual((g3["source"], g3["judged"]["value"], g3["judged"]["compare"]),
                         ("material", 925.0, "max"))
        self.assertEqual([s["source"] for s in g3["shown"]], ["catalogue"])
        self.assertEqual(g3["shown"][0]["criterion"]["value"], 1700.0)

    def test_a_reopened_run_is_judged_by_what_it_recorded(self):
        # N3: a goal of a run reopened was judged by the catalogue's 1700 K -
        # nothing compiled it to set the material's 925 K.
        study, plan, result, folder = run("18")
        saved = g4runfile.load(folder)
        g3 = goal_g3(saved)
        self.assertIsNone(getattr(g3, "material_limit", None))
        self.assertEqual(g4study.goal_limit(g3).judged.value, 1700.0)     # live: catalogue
        found = g4study.goal_limit(g3, saved)
        self.assertEqual((found.source, found.judged.value), ("material", 925.0))
        # as the run itself was judged, by its compiled goal
        ran = study.goals[2]
        self.assertEqual(ran.material_limit.value, 925.0)
        self.assertEqual(answer(plan, saved, g3), answer(plan, result, ran))
        self.assertIn("against Melting point (925 K)", answer(plan, saved, g3)[1])
        self.assertEqual(g4studytypes.goal_account(saved, g3, "Structure"),
                         g4studytypes.goal_account(result, ran, "Structure"))

    def test_nothing_is_said_where_today_judges_alike(self):
        study, _plan, _result, folder = run("18")
        self.assertEqual(g4runfile.load(folder, study=study).said, [])

    def test_a_limit_that_moved_since_is_said_and_the_recorded_one_judges(self):
        study, _plan, _result, folder = run("18")
        spec = study.spec()
        spec.regions["Structure"].mixture.state("melting_point", 700.0)
        before = [getattr(goal, "material_limit", "unset") for goal in study.goals]
        saved = g4runfile.load(folder, study=study, spec=spec)
        said = [s for s in saved.said if s.startswith("goal g3 was judged by")]
        self.assertEqual(len(said), 1, saved.said)
        self.assertIn("must stay below 925 K when this run was saved; the study open "
                      "now would judge it by the limit that follows the body's "
                      "material, temperature must stay below 700 K. The run's "
                      "verdicts are by the first", said[0])
        self.assertTrue(any("not the same study" in s for s in saved.said))
        self.assertEqual(g4study.goal_limit(goal_g3(saved), saved).judged.value, 925.0)
        self.assertEqual([getattr(goal, "material_limit", "unset") for goal in study.goals],
                         before, "the open study's goals are not changed by the reopen")

    def test_a_goal_not_the_runs_is_not_judged(self):
        _study, _plan, _result, folder = run("18")
        saved = g4runfile.load(folder)
        other = goal_g3(saved)
        other.limit = {"sense": "not_above", "value": 400.0}
        found = g4study.goal_limit(other, saved)
        self.assertEqual((found.judged, found.source), (None, "not recorded"))
        self.assertIn("not one of the run's as it was saved", found.said)


class AVersionOneRecordIsReadNotJudged(unittest.TestCase):
    """Gate's Q3: a record saved before M1c is read; its goals are said as
    not judged, never judged by a limit derived today, and not refused."""

    def test_read_and_said(self):
        study, plan, result, _folder = run("18")
        folder = rewritten("18", as_version_1)
        saved = g4runfile.load(folder, study=study)
        self.assertEqual(saved.record["version"], 1)
        self.assertEqual(saved.said, [
            "this run was saved as version 1 of the record: the limit this run was "
            "judged by was not recorded (saved before stage 7b's M1c), so its goals "
            "are not judged here"])
        self.assertEqual(differences(result.data, saved.data, "data"), [])
        for goal in study.goals:
            found = g4study.goal_limit(goal, saved)
            self.assertEqual((found.judged, found.source), (None, "not recorded"))
        lines = answer(plan, saved, goal_g3(saved))
        self.assertEqual(lines[1], "   " + g4study.NOT_RECORDED)
        self.assertNotIn("PASS", " ".join(lines))
        self.assertNotIn("FAIL", " ".join(lines))
        self.assertEqual(g4studytypes.goal_account(saved, goal_g3(saved), "Structure"), [])

    def test_a_version_1_record_holding_limits_and_a_version_2_without(self):
        def v1_with_limits(record):
            record.pop("within")
            record["version"] = 1
        folder = rewritten("18", v1_with_limits)
        with self.assertRaises(g4runfile.SavedRunError) as caught:
            g4runfile.load(folder)
        self.assertIn("holds limits, which a geant4app.saved_run version 1 record does "
                      "not have", str(caught.exception))
        folder = rewritten("18", lambda r: r.pop("limits"))
        with self.assertRaises(g4runfile.SavedRunError) as caught:
            g4runfile.load(folder)
        self.assertIn("has no limits", str(caught.exception))


class ACoupledSolvesWindowsAreRecorded(unittest.TestCase):
    """Stage 7b, M2: version 3 of the record keeps the result's `windows` - a
    coupled solve's own windows, by engine - and versions 1 and 2, written
    before any engine ran one, are read with none."""

    def test_a_run_writes_its_windows(self):
        _study, _plan, result, folder = run("slab")
        record = record_of(folder)
        self.assertEqual(record["version"], g4runfile.VERSION)
        self.assertEqual(g4runfile.VERSION, 4)          # 3 holds them too
        self.assertEqual(record["result"]["windows"], {})
        self.assertEqual(result.windows, {})
        self.assertEqual(g4runfile.load(folder).windows, {})

    def test_windows_are_read_back_as_written(self):
        folder = rewritten("slab", lambda r: r["result"].update(
            windows={"engine_cfd_precompute": WINDOWS}))
        saved = g4runfile.load(folder)
        self.assertEqual(saved.windows, {"engine_cfd_precompute": WINDOWS})

    def test_versions_1_and_2_read_with_none(self):
        for change in (as_version_1, as_version_2):
            with self.subTest(change=change.__name__):
                saved = g4runfile.load(rewritten("slab", change))
                self.assertEqual(saved.windows, {})

    def test_a_record_holding_the_wrong_windows_is_refused_by_name(self):
        cases = [
            (lambda r: r["result"].pop("windows"),
             "does not hold the attributes a version-4 run writes: windows differ"),
            (lambda r: (r.pop("within"), r.update(version=2)),
             "does not hold the attributes a version-2 run writes: windows differ"),
            (lambda r: r["result"].update(windows=[WINDOWS]),
             "result windows are not keyed by engine"),
            (lambda r: r["result"].update(windows={"e": [dict(WINDOWS[1], speed=1.0)]}),
             "windows[0] holds speed, which nothing reads"),
            (lambda r: r["result"].update(windows={"e": [dict(WINDOWS[1], iterations=0)]}),
             "at least one iteration"),
            (lambda r: r["result"].update(windows={"e": [{"window": 1, "iterations": 1,
                                                          "converged": True}]}),
             "windows[0] has no time"),
        ]
        for change, words in cases:
            with self.subTest(words=words):
                folder = rewritten("slab", change)
                with self.assertRaises(g4runfile.SavedRunError) as caught:
                    g4runfile.load(folder)
                self.assertIn(words, str(caught.exception))

    def test_a_limits_entry_of_another_shape_is_refused_by_where_it_is(self):
        cases = (
            (lambda r: r.update(limits={}), "limits is of kind dict"),
            (lambda r: r["limits"][2].pop("said"), "limits[2] holds"),
            (lambda r: r["limits"][2].update(source="mine"), "source is 'mine'"),
            (lambda r: r["limits"][2].update(judged=None), "a limit without its source"),
            (lambda r: r["limits"][2]["judged"].update(compare="less"),
             "compared as 'less'"),
            (lambda r: r["limits"][2]["judged"].update(value="925"), "the value '925'"),
            (lambda r: r["limits"][2]["shown"][0].update(criterion=[1]),
             "a limit written as [1]"),
        )
        for change, words in cases:
            with self.subTest(words=words):
                folder = rewritten("18", change)
                with self.assertRaises(g4runfile.SavedRunError) as caught:
                    g4runfile.load(folder)
                self.assertIn(words, str(caught.exception))
                self.assertIn("limits", str(caught.exception))


NAME = "engine_x.temperature.mesh@Box"


def cube_field(n, values=None, kind="local", location="point"):
    sys.path.insert(0, HERE)
    from test_mesh_fields import cube
    mesh = cube(n)
    count = mesh.locations(location)
    return g4meshfield.MeshField(mesh, values or [300.0 + i for i in range(count)],
                                 kind, location, body="Box")


def stand_in_run(**fields):
    """A run holding `fields`, {name: [(t, field)]} - all compare reads."""
    from types import SimpleNamespace
    return SimpleNamespace(fields=fields)


class TwoRunsAreComparedOnOneMesh(unittest.TestCase):
    """C4: the second's values minus the first's, place by place, on the one
    mesh both are on; the finals or a time both hold; two meshes refused."""

    def two(self, times=(0.0, 10.0)):
        first = cube_field(1)
        second = cube_field(1, [v + 2.0 for v in first.values])
        return (stand_in_run(**{NAME: [(t, first) for t in times]}),
                stand_in_run(**{NAME: [(t, second) for t in times]}))

    def test_the_difference_is_a_field_on_the_shared_mesh(self):
        first, second = self.two()
        found = g4runfile.compare(first, second, "temperature", "Box")
        self.assertIs(found.difference.mesh, found.first.mesh)
        self.assertEqual(set(found.difference.values), {2.0})
        self.assertEqual((found.difference.kind, found.difference.location,
                          found.difference.components), ("local", "point", 1))
        self.assertEqual((found.t_first, found.t_second), (10.0, 10.0))
        self.assertEqual(found.names, (NAME, NAME))
        self.assertIn("the finals, t = 10 s in the first and t = 10 s in the second",
                      found.said)
        self.assertEqual(g4meshfield.extreme(found.difference, "max").value, 2.0)
        over = g4meshfield.over(found.difference, 1.0)
        self.assertEqual(over[0], over[3])          # all of it is over 1

    def test_a_time_both_hold_and_one_they_do_not(self):
        first, second = self.two()
        self.assertEqual(g4runfile.compare(first, second, "temperature", "Box",
                                           when=0.0).t_first, 0.0)
        with self.assertRaises(g4runfile.SavedRunError) as caught:
            g4runfile.compare(first, second, "temperature", "Box", when=5.0)
        self.assertIn("t = 5 s is not a time both runs recorded temperature in Box at: "
                      "the first holds 0, 10 s, the second 0, 10 s", str(caught.exception))
        for when in ("last", True, None):
            with self.subTest(when=when), self.assertRaises(g4runfile.SavedRunError):
                g4runfile.compare(first, second, "temperature", "Box", when=when)

    def test_two_meshes_are_refused_by_name(self):
        first = stand_in_run(**{NAME: [(0.0, cube_field(1))]})
        second = stand_in_run(**{NAME: [(0.0, cube_field(2))]})
        with self.assertRaises(g4runfile.SavedRunError) as caught:
            g4runfile.compare(first, second, "temperature", "Box")
        self.assertIn(g4runfile.TWO_MESHES, str(caught.exception))

    def test_what_is_not_there_or_not_alike_is_refused(self):
        first, second = self.two()
        with self.assertRaises(g4runfile.SavedRunError) as caught:
            g4runfile.compare(first, second, "stress_vm", "Box")
        self.assertIn("the first run holds no field of stress_vm on a mesh in Box; it "
                      "holds temperature in Box", str(caught.exception))
        both = stand_in_run(**{NAME: first.fields[NAME],
                               "other.temperature.mesh@Box": first.fields[NAME]})
        with self.assertRaises(g4runfile.SavedRunError) as caught:
            g4runfile.compare(both, second, "temperature", "Box")
        self.assertIn("holds 2 fields of temperature on a mesh in Box", str(caught.exception))
        total = stand_in_run(**{NAME: [(10.0, cube_field(1, kind="total"))]})
        with self.assertRaises(g4runfile.SavedRunError) as caught:
            g4runfile.compare(first, total, "temperature", "Box")
        self.assertIn("kind 'local' in the first run and 'total' in the second",
                      str(caught.exception))

    def test_a_saved_slab_against_its_live_run_and_against_profiles(self):
        _study, _plan, result, folder = run("slab")
        saved = g4runfile.load(folder)
        found = g4runfile.compare(saved, result, "temperature", "Slab")
        self.assertEqual(set(found.difference.values), {0.0})
        self.assertEqual(g4runfile.comparable(saved, result),
                         [("temperature", "Slab",
                           "engine_meshfem_per_step.temperature.mesh@Slab")])
        with self.assertRaises(g4runfile.SavedRunError) as caught:
            g4runfile.compare(saved, g4runfile.load(run("27")[3]), "temperature", "Slab")
        self.assertIn("the second run holds no field of temperature on a mesh in Slab",
                      str(caught.exception))


def run_share(reduce="fraction_above"):
    """The slab with its goal made a bare share (`fraction_above`, its level
    the catalogue's 1,700 K at the compile) - or the share `reduce` names -
    run and saved once as the record is written today: (study, plan, result,
    folder). The bare share's is cached under "slab_share" so `rewritten` can
    copy it."""
    key = "slab_share" if reduce == "fraction_above" else "slab_share_written"
    if key not in RUNS:
        with open(STUDIES["slab"], encoding="utf-8") as handle:
            data = json.load(handle)
        next(goal for goal in data["goals"] if goal.get("against"))["reduce"] = reduce
        path = os.path.join(temp(), f"{key}_study.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle)
        study = g4study.Study.load(path)
        plan = g4compile.compile_study(study, study.spec())
        assert not plan.problems, plan.problems
        result = plan.run()
        folder = os.path.join(temp(), key)
        g4runfile.save(plan, result, folder)
        RUNS[key] = (study, plan, result, folder)
    return RUNS[key]


def share_goal(saved):
    return next(g4study.Goal.from_dict(goal) for goal in saved.study["goals"]
                if goal.get("against"))


def catalogue_moved(value):
    """The catalogue's melt_generic at another level, for a test's duration."""
    real = g4catalog.criterion
    moved = copy.copy(real("melt_generic"))
    moved.value = value
    return patch.object(g4catalog, "criterion",
                        lambda id: moved if id == "melt_generic" else real(id))


class AShareSavedWithoutItsLevelKeepsItsNumber(unittest.TestCase):
    """M1c's review 1, W1: a run that recorded no limit for a bare share goal -
    a version-1 record, or a goal that is not one of the run's - still answers
    with the share's number. The level that names its signal is the one the
    compile wires with no record (the catalogue's, as every run before M1c
    was wired), confirmed by the record holding that very signal; where even
    that misses, the record's one share of that quantity on that body is the
    answer and the account says the level is not recorded. Nothing is judged."""

    def test_a_version_1_record_reads_its_share_at_the_level_it_was_wired(self):
        study, plan, result, _folder = run_share()
        goal = next(g for g in study.goals if g.against)
        live = g4studytypes.goal_signal(result, goal, "Slab")
        self.assertTrue(live.startswith("reduce_temperature_fraction_above_Slab_"), live)
        self.assertEqual(g4reduce.of_goal(goal), "fraction_above(1700 K)")
        saved = g4runfile.load(rewritten("slab_share", as_version_1))
        back = share_goal(saved)
        found = g4study.goal_limit(back, saved)
        self.assertEqual((found.judged, found.source), (None, "not recorded"))
        self.assertEqual(g4reduce.of_goal(back, saved), "fraction_above(1700 K)")
        self.assertEqual(g4studytypes.goal_signal(saved, back, "Slab"), live)
        self.assertEqual(differences(saved.data[live], result.data[live], "share"), [])
        account = g4studytypes.goal_account(saved, back, "Slab")
        self.assertEqual(account, g4studytypes.goal_account(result, goal, "Slab"))
        self.assertEqual(account[0][0], "over 1700 K")
        lines = answer(plan, saved, back)
        self.assertIn("   " + g4study.NOT_RECORDED, lines)
        self.assertTrue(any(" at the end" in line for line in lines), lines)
        self.assertNotIn("PASS", " ".join(lines))
        self.assertNotIn("FAIL", " ".join(lines))

    def test_a_level_the_catalogue_no_longer_names_is_found_as_the_records_one_share(self):
        study, _plan, result, _folder = run_share()
        goal = next(g for g in study.goals if g.against)
        live = g4studytypes.goal_signal(result, goal, "Slab")
        saved = g4runfile.load(rewritten("slab_share", as_version_1))
        back = share_goal(saved)
        with catalogue_moved(1500.0):
            self.assertEqual(g4reduce.of_goal(back, saved), "fraction_above(1500 K)")
            self.assertNotIn(g4reduce.signal_name("temperature", "Slab",
                                                  "fraction_above(1500 K)"), saved.data)
            self.assertEqual(g4studytypes.goal_signal(saved, back, "Slab"), live)
            account = g4studytypes.goal_account(saved, back, "Slab")
        self.assertEqual(account[0][0], "over a level this run did not record")
        self.assertEqual(account[0][1], g4studytypes.goal_account(result, goal, "Slab")[0][1])
        # A live run never falls back: its compile named the signal it made.
        from types import SimpleNamespace
        live_only = SimpleNamespace(data={live: []})
        with catalogue_moved(1500.0):
            self.assertIsNone(g4studytypes.goal_signal(live_only, goal, "Slab"))

    def test_two_shares_on_one_body_name_neither(self):
        study, _plan, result, _folder = run_share()
        goal = next(g for g in study.goals if g.against)
        live = g4studytypes.goal_signal(result, goal, "Slab")
        other = live[:-len("0123456789abcdef.out")] + "0123456789abcdef.out"
        self.assertEqual(g4reduce.recorded_share([live], goal, "Slab"), live)
        self.assertIsNone(g4reduce.recorded_share([live, other], goal, "Slab"))
        self.assertIsNone(g4reduce.recorded_share([live[:-4]], goal, "Slab"))
        self.assertIsNone(g4reduce.recorded_share([live], goal, "Other"))
        written = g4study.Goal.from_dict(dict(goal.to_dict(), reduce="fraction_above(1700 K)"))
        self.assertIsNone(g4reduce.recorded_share([live], written, "Slab"),
                          "a level written is named exactly, never looked for")
        from types import SimpleNamespace
        two = SimpleNamespace(data={live: [], other: []}, recorded_limits=None)
        with catalogue_moved(1500.0):
            self.assertIsNone(g4studytypes.goal_signal(two, goal, "Slab"))

    def test_a_version_2_run_read_against_a_goal_not_its_own(self):
        study, _plan, result, folder = run_share()
        goal = next(g for g in study.goals if g.against)
        live = g4studytypes.goal_signal(result, goal, "Slab")
        saved = g4runfile.load(folder)
        back = share_goal(saved)
        self.assertEqual(g4studytypes.goal_account(saved, back, "Slab"),
                         g4studytypes.goal_account(result, goal, "Slab"))
        back.limit = {"sense": "not_above", "value": 400.0}
        found = g4study.goal_limit(back, saved)
        self.assertEqual((found.judged, found.source), (None, "not recorded"))
        self.assertEqual(g4reduce.of_goal(back, saved), "fraction_above(400 K)")
        self.assertEqual(g4studytypes.goal_signal(saved, back, "Slab"), live)
        account = g4studytypes.goal_account(saved, back, "Slab")
        # X1 (M1c's review 2): the record holds the level its own goal of this
        # share was judged at - the number is the share over THAT level.
        self.assertEqual(account[0][0], "over 1700 K - the run's own level, not your goal's")
        self.assertEqual(account[0][1], g4studytypes.goal_account(result, goal, "Slab")[0][1])
        self.assertEqual(g4runfile.recorded_level(saved.recorded_limits, back, "Slab").value, 1700.0)
        # the same goal on a body the run's goal does not name, or another share, or a level written: none
        self.assertIsNone(g4runfile.recorded_level(saved.recorded_limits, back, "Other"))
        other = g4study.Goal.from_dict(dict(back.to_dict(), reduce="volume_above"))
        self.assertIsNone(g4runfile.recorded_level(saved.recorded_limits, other, "Slab"))
        written = g4study.Goal.from_dict(dict(back.to_dict(), reduce="fraction_above(1700 K)"))
        self.assertIsNone(g4runfile.recorded_level(saved.recorded_limits, written, "Slab"))
        self.assertIsNone(g4runfile.recorded_level(None, back, "Slab"))

    def test_a_version_1_record_says_the_level_was_not_recorded(self):
        study, _plan, result, _folder = run_share()
        goal = next(g for g in study.goals if g.against)
        saved = g4runfile.load(rewritten("slab_share", as_version_1))
        back = share_goal(saved)
        back.limit = {"sense": "not_above", "value": 400.0}
        self.assertIsNone(saved.recorded_limits)
        self.assertEqual(g4studytypes.goal_signal(saved, back, "Slab"),
                         g4studytypes.goal_signal(result, goal, "Slab"))
        account = g4studytypes.goal_account(saved, back, "Slab")
        self.assertEqual(account[0][0], "over a level this run did not record")

    def test_a_level_the_runs_own_goal_writes_is_the_level_said(self):
        # M1d's review 1, AA2: the run's goal writes its level in its own
        # reduction - its signal was made at 1500 K, whatever criterion
        # judged it - so a goal read against the run says 1500 K, never "not
        # recorded" and never the criterion's 1700 K.
        study, _plan, result, folder = run_share("fraction_above(1500 K)")
        goal = next(g for g in study.goals if g.against)
        saved = g4runfile.load(folder)
        back = share_goal(saved)
        self.assertEqual(g4studytypes.goal_account(saved, back, "Slab")[0][0], "over 1500 K")
        edited = g4study.Goal.from_dict(dict(back.to_dict(), reduce="fraction_above",
                                             limit={"sense": "not_above", "value": 400.0}))
        self.assertEqual(g4studytypes.goal_signal(saved, edited, "Slab"),
                         g4studytypes.goal_signal(result, goal, "Slab"))
        account = g4studytypes.goal_account(saved, edited, "Slab")
        self.assertEqual(account[0][0], "over 1500 K - the run's own level, not your goal's")
        self.assertEqual(account[0][1], g4studytypes.goal_account(result, goal, "Slab")[0][1])
        level = g4runfile.recorded_level(saved.recorded_limits, edited, "Slab")
        self.assertEqual((level.value, level.unit), (1500.0, "K"))
        # matched on the share alone: another share or another body finds none
        other = g4study.Goal.from_dict(dict(edited.to_dict(), reduce="volume_above"))
        self.assertIsNone(g4runfile.recorded_level(saved.recorded_limits, other, "Slab"))
        self.assertIsNone(g4runfile.recorded_level(saved.recorded_limits, edited, "Other"))


def run_map():
    """Study 22 (a map of the wind speed, 7 to 12 m/s; the study states 9),
    run in this process, its first good run - "wind_speed=7" - saved as the
    run window saves it: its own plan, and where it sat. (study, plan, the
    run, folder), cached under "map" so `rewritten` can copy it."""
    if "map" not in RUNS:
        study = g4study.Study.load(os.path.join(ROOT, "studies", "22_map_wind.json"))
        study.schedule["workers"] = 1
        plan = g4compile.compile_study(study, study.spec())
        assert not plan.problems, plan.problems
        outcome = g4studytypes.run_study(plan.study, plan.spec, runtime=plan.runtime_config)
        best = outcome.best()
        folder = os.path.join(temp(), "map")
        g4runfile.save(best.plan, best.result, folder,
                       g4runfile.within_of(best.label, best.assignments, plan))
        RUNS["map"] = (study, plan, best, folder)
    return RUNS["map"]


WIND = "domains.wake_field.params.wind_speed"


def wind_in(study):
    """The wind speed a study as a dict states."""
    return next(d for d in study["domains"] if d["capability"] == "wake_field")["params"]["wind_speed"]


class ARunOfSeveralIsSavedAsItRan(unittest.TestCase):
    """M1d's review 1, AA1 (Gate's ruling): a run of a study of several runs
    is saved with the study it ran - its own copy, its assignments applied -
    and version 4's `within` says where it sat: its label, what was set, and
    the study it was varied from. Reopened, what differs is said by key and
    value, and where it sat - said, never applied."""

    def test_the_record_is_the_runs_own_study(self):
        study, plan, best, folder = run_map()
        self.assertEqual((best.label, best.assignments), ("wind_speed=7", {WIND: 7.0}))
        record = record_of(folder)
        self.assertEqual(record["version"], 4)
        base = g4runfile.study_digest(plan.study, plan.spec)
        own = g4runfile.study_digest(best.plan.study, best.plan.spec)
        self.assertNotEqual(own, base)
        self.assertEqual(record["study_digest"], own)
        self.assertEqual(record["within"], {"label": "wind_speed=7",
                                            "assignments": {WIND: 7.0},
                                            "base_study_digest": base})
        self.assertEqual(wind_in(record["study"]), 7.0)

    def test_reopened_against_the_study_it_was_varied_from(self):
        study, plan, best, folder = run_map()
        saved = g4runfile.load(folder, study=study)
        self.assertEqual(saved.within["label"], "wind_speed=7")
        differs = [s for s in saved.said if s.startswith("this run was made from a study")]
        self.assertEqual(len(differs), 1, saved.said)
        self.assertIn("wind_speed: 7.0 in the run, 9.0 in the study open now", differs[0])
        self.assertIn(g4runfile.within_said(saved.within, g4runfile.study_digest(study)),
                      saved.said)
        said = g4runfile.within_said(saved.within, g4runfile.study_digest(study))
        self.assertEqual(said, f"this run is wind_speed=7 of a study of several runs "
                               f"({WIND} = 7), each run on its own copy of the study it "
                               f"was varied from, digest "
                               f"{g4runfile.study_digest(study)[:12]}... - the study open now")
        # said, never applied: the open study still states 9 m/s
        self.assertEqual(wind_in(study.to_dict()), 9.0)

    def test_reopened_against_its_own_study(self):
        _study, _plan, best, folder = run_map()
        saved = g4runfile.load(folder, study=best.plan.study, spec=best.plan.spec)
        self.assertFalse([s for s in saved.said if s.startswith("this run was made from")])
        own = g4runfile.study_digest(best.plan.study, best.plan.spec)
        said = g4runfile.within_said(saved.within, own)
        self.assertTrue(said.endswith(" - not the study open now"), said)
        self.assertIn(said, saved.said)

    def test_a_single_run_and_a_record_before_version_4_hold_no_within(self):
        _study, _plan, _result, folder = run("slab")
        self.assertIsNone(record_of(folder)["within"])
        saved = g4runfile.load(folder)
        self.assertIsNone(saved.within)
        self.assertEqual(g4runfile.within_none(saved.record["version"]),
                         "a single run, not one of a study of several runs")
        for change in (as_version_1, as_version_2, as_version_3):
            with self.subTest(change=change.__name__):
                back = g4runfile.load(rewritten("slab", change))
                self.assertIsNone(back.within)
                self.assertEqual(g4runfile.within_none(back.record["version"]),
                                 "a single run, or saved before version 4 - not recorded")

    def test_a_within_of_another_shape_is_refused_by_name(self):
        run_map()
        cases = (
            (lambda r: r.update(version=3), "holds within, which a geant4app.saved_run "
                                            "version 3 record does not have"),
            (lambda r: r.pop("within"), "has no within"),
            (lambda r: r.update(within=[]), "within is of kind list"),
            (lambda r: r.update(within={}), "within holds nothing"),
            (lambda r: r["within"].pop("label"), "within holds assignments, base_study_digest"),
            (lambda r: r["within"].update(label=7), "within's label is not the run's label"),
            (lambda r: r["within"].update(assignments=[7.0]), "within's assignments are not"),
            (lambda r: r["within"].update(base_study_digest="abc"),
             "within's base_study_digest is not a sha256"),
        )
        for change, words in cases:
            with self.subTest(words=words):
                with self.assertRaises(g4runfile.SavedRunError) as caught:
                    g4runfile.load(rewritten("map", change))
                self.assertIn(words, str(caught.exception))

    def test_a_trial_run_in_another_process_compiles_the_study_it_ran(self):
        # Runner.trials' side-by-side path sends a copy to a worker and gets no
        # plan back: the run keeps its study, its assignments applied as the
        # worker applied them, and compiles it when its plan is asked for.
        study, plan, best, _folder = run_map()
        own = g4runfile.study_digest(best.plan.study, best.plan.spec)
        kept = g4studytypes._as_assigned(g4studytypes._copy(plan.study), {WIND: 7.0})
        result = copy.copy(best.result)
        run = g4studytypes.Run("wind_speed=7", {WIND: 7.0}, result=result,
                               study=kept, spec=plan.spec, runtime=plan.runtime_config,
                               ran_digest=own)
        self.assertIs(g4studytypes.run_of(result), run)
        self.assertIs(g4studytypes.run_of(best.result), best)
        self.assertEqual(g4runfile.study_digest(run.plan.study, run.plan.spec), own)

    def test_a_plan_compiled_here_that_is_not_the_one_run_is_refused(self):
        # Planted: the worker said it ran another study than the one compiled
        # here from base + assignments - the plan is refused by name, and a
        # save of that run's result with it.
        _study, plan, best, _folder = run_map()
        kept = g4studytypes._as_assigned(g4studytypes._copy(plan.study), {WIND: 7.0})
        result = copy.copy(best.result)
        run = g4studytypes.Run("wind_speed=7", {WIND: 7.0}, result=result,
                               study=kept, spec=plan.spec, runtime=plan.runtime_config,
                               ran_digest="0" * 64)
        with self.assertRaises(g4studytypes.RunPlanError) as caught:
            run.plan
        self.assertIn("run wind_speed=7's study, compiled here", str(caught.exception))
        self.assertIn("the study it ran in its worker had 000000000000...", str(caught.exception))
        target = os.path.join(temp(), "not_the_plan_run")
        with self.assertRaises(g4runfile.SavedRunError) as caught:
            g4runfile.save(best.plan, result, target)
        self.assertIn("is not the plan it ran", str(caught.exception))
        self.assertFalse(os.path.exists(target))

    def test_a_varied_result_handed_with_the_base_plan_is_refused(self):
        # Planted: the window's old door - the run's result under the plan the
        # study was varied from. Refused by name; nothing written.
        _study, plan, best, _folder = run_map()
        target = os.path.join(temp(), "base_plan_run")
        with self.assertRaises(g4runfile.SavedRunError) as caught:
            g4runfile.save(plan, best.result, target)
        self.assertIn("this result was made by run wind_speed=7 on its own copy of the study",
                      str(caught.exception))
        self.assertIn("so it is not saved under another's", str(caught.exception))
        self.assertFalse(os.path.exists(target))

    def test_a_result_no_run_marked_is_saved_under_the_plan_handed(self):
        _study, plan, result, folder = run("slab")      # plan.run(): no study's run
        self.assertIsNone(g4studytypes.run_of(result))
        record = record_of(folder)
        self.assertEqual(record["study_digest"], g4runfile.study_digest(plan.study, plan.spec))
        self.assertIsNone(record["within"])
        self.assertIsNone(g4studytypes._as_assigned(g4studytypes._copy(plan.study),
                                                    {"domains.nowhere.params.x": 1.0}))


class ANamedMaterialIsRecordedAsItsCopy(unittest.TestCase):
    """Stage 7b, M5a (Gate's ruling 3 on M5's plan): a run of a study whose
    body names a material of the study's table records that table and the
    name - the copy it ran on - and study_as_run's digest moves only where a
    study names one."""

    def test_the_record_holds_the_table_and_the_digest_moves_only_where_named(self):
        import g4materials
        with open(STUDIES["slab"], encoding="utf-8") as handle:
            data = json.load(handle)
        mixture = data["model"]["regions"]["Slab"]["mixture"]
        entry = g4materials.entry_of("Slab steel", mixture, {},
                                     made="2026-10-14T00:00:00+03:00")
        data["model"]["regions"]["Slab"]["mixture"] = {"material": "Slab steel"}
        data["model"]["materials"] = {"Slab steel": entry}
        path = os.path.join(temp(), "named_material_study.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle)
        with patch.dict(os.environ, {g4materials.CATALOG_VARIABLE:
                                     os.path.join(temp(), "no_catalog.json")}):
            study = g4study.Study.load(path)
        plan = g4compile.compile_study(study, study.spec())
        folder = os.path.join(temp(), "named_material_run")
        result = plan.run()
        g4runfile.save(plan, result, folder)
        # Kept for the module, as every run here is: its mesh is the slab's,
        # so it holds the slab's remembered verdict (M1b: the latest mesh to
        # hold one owns it), and a run let go would take it with it.
        RUNS["slab_named"] = (study, plan, result, folder)
        record = record_of(folder)
        self.assertEqual(record["study"]["model"]["materials"], {"Slab steel": entry})
        self.assertEqual(record["study"]["model"]["regions"]["Slab"]["mixture"],
                         {"material": "Slab steel"})
        back = g4runfile.load(folder, study=study)
        self.assertFalse([s for s in back.said if s.startswith("this run was made from")],
                         back.said)
        # The slab naming none writes no table: its record's study is as before.
        plain_study, plain_plan, _result, plain_folder = run("slab")
        self.assertNotIn("materials", record_of(plain_folder)["study"]["model"])
        self.assertEqual(record_of(plain_folder)["study_digest"],
                         g4runfile.study_digest(plain_plan.study, plain_plan.spec))
        self.assertNotEqual(record["study_digest"], record_of(plain_folder)["study_digest"])
        # Moved by the table and the name alone: the same study with the
        # mixture written back in place of the name is the slab's.
        unnamed = copy.deepcopy(record["study"])
        unnamed["model"].pop("materials")
        unnamed["model"]["regions"]["Slab"]["mixture"] = record_of(plain_folder)[
            "study"]["model"]["regions"]["Slab"]["mixture"]
        self.assertEqual(g4runfile._digest(unnamed), record_of(plain_folder)["study_digest"])


BIG = 10 ** 400


def first_series(record):
    return record["result"]["names"][0]


class ANumberARecordHoldsIsANumber(unittest.TestCase):
    """Review 24, AC1 and AC2 (Gate's ruling: they ride in M5a's review-1
    resolution): every number `load` reads - what a run of several was set
    to, the result's times, wall time, steps and series, a recorded limit -
    is held to the rule a window's numbers are, an int or a float that a
    float holds, finite; else refused by where it is, never a bare
    OverflowError and never read as a 401-digit time. A series keeps the
    NaN or infinity a run gave, written by name."""

    def test_an_integer_too_large_for_a_float_is_refused_by_where_it_is(self):
        run_map()
        too_large = "holds an integer of 401 digits, too large for a number"
        cases = (
            ("map", lambda r: r["within"]["assignments"].update({WIND: BIG}),
             f"within's assignments[{WIND!r}] {too_large}"),
            ("map", lambda r: r["result"]["t"].__setitem__(0, BIG),
             f"result t[0] {too_large}"),
            ("map", lambda r: r["result"].update(wall_time=BIG),
             f"result wall_time {too_large}"),
            ("map", lambda r: r["result"].update(steps=BIG), f"result steps {too_large}"),
            ("map", lambda r: r["result"].update(rejected=BIG),
             f"result rejected {too_large}"),
            ("map", lambda r: r["result"]["data"][first_series(r)].__setitem__(0, BIG),
             f"[0] {too_large}"),
            ("18", lambda r: r["limits"][2]["judged"].update(value=BIG),
             f"limits[2]'s limit value {too_large}"),
        )
        for key, change, words in cases:
            with self.subTest(words=words):
                with self.assertRaises(g4runfile.SavedRunError) as caught:
                    g4runfile.load(rewritten(key, change))
                self.assertIn(words, str(caught.exception))

    def test_a_time_or_a_limit_that_is_not_finite_is_refused(self):
        run_map()
        cases = (
            ("map", lambda r: r["result"]["t"].__setitem__(0, {"$float": "inf"}),
             "result t[0] holds inf, which is not a number"),
            ("map", lambda r: r["result"].update(wall_time={"$float": "nan"}),
             "result wall_time holds nan, which is not a number"),
            ("map", lambda r: r["within"]["assignments"].update({WIND: {"$float": "nan"}}),
             f"within's assignments[{WIND!r}] holds nan, which is not a number"),
            ("18", lambda r: r["limits"][2]["judged"].update(value={"$float": "-inf"}),
             "limits[2]'s limit value holds -inf, which is not a number"),
        )
        for key, change, words in cases:
            with self.subTest(words=words):
                with self.assertRaises(g4runfile.SavedRunError) as caught:
                    g4runfile.load(rewritten(key, change))
                self.assertIn(words, str(caught.exception))

    def test_a_series_keeps_the_nan_its_run_gave_by_name(self):
        run_map()
        name = first_series(record_of(run_map()[3]))
        folder = rewritten("map", lambda r: r["result"]["data"][name].__setitem__(
            0, {"$float": "nan"}))
        saved = g4runfile.load(folder)
        self.assertTrue(math.isnan(saved.data[name][0]))

    def test_a_setting_that_is_not_a_number_is_read_as_written(self):
        run_map()
        folder = rewritten("map", lambda r: r["within"]["assignments"].update(
            {WIND: "seven"}))
        self.assertEqual(g4runfile.load(folder).within["assignments"], {WIND: "seven"})

    def test_reviewer_24s_records_are_refused_by_name(self):
        sys.path.insert(0, HERE)
        import repro_stage7b_review24 as repro
        for test in ("test_ac1_an_assignment_too_large_is_refused_by_name",
                     "test_ac2_a_time_too_large_is_refused_by_name"):
            with self.subTest(test=test):
                outcome = unittest.TestResult()
                repro.AsWritten(test).run(outcome)
                self.assertTrue(outcome.wasSuccessful(), outcome.errors + outcome.failures)


def tearDownModule():
    for folder in TEMPS:
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    print("A RUN IS SAVED AS IT RAN, AND WHAT IT RAN ON IS SAID")
    unittest.main(verbosity=1)
