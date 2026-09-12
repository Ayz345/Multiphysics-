"""Model-building proposals remain reviewable, grounded, and atomic."""

import copy

import g4autofill
import g4gen
import g4modeldraft
import g4molecule
import g4regions
import g4study


CHECKS = []


def check(name, condition, detail=""):
    CHECKS.append((name, bool(condition), detail))


class Answer:
    def __init__(self, payload):
        self.payload = payload

    def chat_json(self, messages, schema=None, cancel=None, log=None):
        return copy.deepcopy(self.payload)


def empty_model():
    config = g4gen.default_config()
    config["volumes"] = []
    return g4regions.SystemSpec.from_config(config)


def add_payload():
    return {"operations": [{
        "op": "add", "target": "Target",
        "evidence": "Create Target",
        "reason": "Adds the requested water target.",
        "volume": {
            "name": "Target", "shape": "tube",
            "params": {"rmin": 0.0, "rmax": 5.0, "half_z": 10.0},
            "unit": "cm", "mother": "World",
            "position": {"x": 0.0, "y": 0.0, "z": 0.0},
            "position_unit": "cm", "sensitive": False,
        },
        "contents": {"components": [{"name": "Water", "fraction": 1.0}],
                     "basis": "mole", "density_g_cm3": 1.0},
        "temperature_K": 300.0,
        "fixed_temperature": False, "chemistry": True,
        "damage": False, "defect_kinetics": False,
    }]}


# A new body is built only on the preview clone.
live = empty_model()
before = live.to_dict()
created = g4modeldraft.plan(Answer(add_payload()),
                            "Create Target as a water cylinder.", live)
check("a complete body proposal is accepted", created.changed(), created.repairs)
check("planning does not mutate the live model", live.to_dict() == before)
check("the preview contains the new filled body",
      [r.name for r in created.preview_spec.active_regions()] == ["Target"])
check("the generated geometry validates",
      not g4gen._validate(created.preview_spec.config))
check("the review states position and switches",
      "position" in created.describe()[0] and "switches:" in created.describe()[0])

split_payload = {"operations": [{
    "op": "add", "target": "Tank",
    "evidence": "Create a cylindrical body named Tank in the World, 1 m in diameter and 2 m long, centered at the origin",
    "reason": "Adds the tank.",
    "contents": {"components": [{"name": "Water", "fraction": 1.0}]},
    "temperature_K": 293.0,
}, {
    "op": "edit", "target": "Tank",
    "evidence": "filled with Water at 293 K",
    "reason": "Completes the body.",
}]}
plain_request = ("Create a cylindrical body named Tank in the World, 1 m in "
                 "diameter and 2 m long, centered at the origin and filled "
                 "with Water at 293 K")
split = g4modeldraft.plan(Answer(split_payload), plain_request, empty_model())
split_volume = split.preview_spec.regions.get("Tank")
check("a split Qwen add is combined from explicit prose", split.changed(),
      split.repairs)
check("diameter and full length become radius and half length",
      split_volume is not None
      and split_volume.volume["params"] == {
          "rmin": 0.0, "rmax": 0.5, "half_z": 1.0})


# An existing body is visible to the prompt and can be edited selectively.
g4modeldraft.commit(created, live)
edit = {"operations": [{
    "op": "edit", "target": "Target",
    "evidence": "make Target radius 7 cm",
    "reason": "Changes only the requested radius.",
    "volume": {"params": {"rmax": 7.0}},
}]}
edited = g4modeldraft.plan(Answer(edit), "make Target radius 7 cm", live)
check("an existing body can be edited", edited.changed(), edited.repairs)
check("the live radius remains unchanged before acceptance",
      live.regions["Target"].volume["params"]["rmax"] == 5.0)
check("the preview carries the requested edit",
      edited.preview_spec.regions["Target"].volume["params"]["rmax"] == 7.0)
check("omitted contents are preserved",
      edited.preview_spec.regions["Target"].mixture.fraction("Water") == 1.0)

qwen_style = copy.deepcopy(edit)
qwen_style["operations"][0]["contents"] = {
    "basis": "mass", "density_g_cm3": 1.0}
qwen_edit = g4modeldraft.plan(
    Answer(qwen_style), "make Target radius 7 cm", live)
check("an incomplete optional contents object means preserve",
      qwen_edit.changed()
      and qwen_edit.preview_spec.regions["Target"].mixture.fraction("Water") == 1.0,
      qwen_edit.repairs)

emptied = copy.deepcopy(edit)
emptied["operations"][0] = {
    "op": "edit", "target": "Target", "evidence": "empty Target",
    "reason": "Removes the contents.", "contents": None}
empty_draft = g4modeldraft.plan(Answer(emptied), "empty Target", live)
empty_region = empty_draft.preview_spec.regions["Target"]
check("explicitly clearing contents also clears the transport material",
      empty_region.mixture is None
      and empty_region.volume["material"] == "G4_AIR")

bad_material = copy.deepcopy(edit)
bad_material["operations"][0]["contents"] = {
    "components": [{"name": "Unobtainium", "fraction": 1.0}]}
rejected = g4modeldraft.plan(
    Answer(bad_material), "make Target radius 7 cm", live)
check("a rejected edit leaves no partial preview change",
      not rejected.changed()
      and rejected.preview_spec.regions["Target"].volume["params"]["rmax"] == 5.0,
      rejected.repairs)

# Evidence must be in the request, and parents cannot be removed under children.
invented = copy.deepcopy(edit)
invented["operations"][0]["evidence"] = "a sentence the user never wrote"
dropped = g4modeldraft.plan(Answer(invented), "make Target radius 7 cm", live)
check("an ungrounded edit is dropped", not dropped.changed(), dropped.repairs)

child_payload = {"operations": [add_payload()["operations"][0], {
    "op": "remove", "target": "Target", "evidence": "remove Target",
    "reason": "Removes it.",
}]}
# Target already exists, so add a real child directly for the deletion guard.
child = copy.deepcopy(live.regions["Target"].volume)
child.update({"name": "Child", "mother": "Target"})
live.config["volumes"].append(child)
live.sync_regions()
blocked = g4modeldraft.plan(
    Answer({"operations": [child_payload["operations"][1]]}),
    "remove Target", live)
check("a parent with children is not removed", not blocked.changed(), blocked.warnings)


# A reviewed proposal updates the model and Study together.
accepted_spec = empty_model()
accepted_study = g4study.Study()
accepted = g4autofill.Draft()
accepted.title = "Reviewed model"
accepted.model = g4modeldraft.plan(
    Answer(add_payload()), "Create Target as a water cylinder.", accepted_spec)
done = g4autofill.apply(accepted, accepted_study, accepted_spec)
check("acceptance commits the proposed model", "Target" in accepted_spec.regions)
check("acceptance commits the proposed interview fields",
      accepted_study.title == "Reviewed model")
check("acceptance reports the model operation",
      any("model change" in line for line in done), done)


# Apply is a two-object transaction: a late failure exposes no partial mutation.
transaction_spec = empty_model()
transaction_study = g4study.Study()
draft = g4autofill.Draft()
draft.title = "Should roll back"
draft.model = g4modeldraft.plan(Answer(add_payload()),
                                "Create Target as a water cylinder.",
                                transaction_spec)
spec_before = transaction_spec.to_dict()
study_before = copy.deepcopy(transaction_study.__dict__)
real_apply = g4autofill._apply_in_place


def fail_after_writing(candidate, study, spec=None, with_answers=True):
    study.title = "partially changed clone"
    raise RuntimeError("late resolver failure")


g4autofill._apply_in_place = fail_after_writing
try:
    try:
        g4autofill.apply(draft, transaction_study, transaction_spec)
    except RuntimeError:
        pass
finally:
    g4autofill._apply_in_place = real_apply
check("a failed apply leaves the model untouched",
      transaction_spec.to_dict() == spec_before)
check("a failed apply leaves the study untouched",
      transaction_study.__dict__ == study_before)


for name, ok, detail in CHECKS:
    print(("OK   " if ok else "FAIL ") + name
          + ((": " + str(detail)) if detail and not ok else ""))

if not all(ok for _, ok, _ in CHECKS):
    raise SystemExit(1)
print("MODEL CHANGES STAY STAGED")
