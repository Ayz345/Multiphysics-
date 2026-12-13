"""
JSON-RPC 2.0 over stdin/stdout: one JSON object per line in, one per line
out. Logs go to stderr. One session per process.

Errors:
    -32700 parse error          the line is not JSON
    -32600 invalid request      not a JSON-RPC 2.0 request object
    -32601 method not found
    -32602 invalid params       a param missing or of the wrong type
    -32000 refused              the service or the core refused; `data.code`
                                names why, `data.text` says it (a Text)
    -32603 internal error       a fault in the service; `data.trace` holds it
"""

import inspect
import json
import platform
import sys

from . import cadpart, catalog_api, core, flow, geometry, model, units
from .session import ServiceError, Session
from .texts import app, table

VERSION = "0.1.0"
PROTOCOL = "mpservice/1"


class Params(Exception):
    pass


class Service:
    def __init__(self):
        core.boot()
        self.session = Session()

    # -- helpers ---------------------------------------------------------------
    def _flow(self):
        return flow.build(self.session)

    def _with_flow(self, result=None):
        out = dict(result or {})
        out["flow"] = self._flow()
        notes = self.session.notes
        if notes:
            out["notes"] = list(notes)
            self.session.notes = []
        return out

    def _placing(self, fn):
        """A geometry edit that leaves a tube met across its end under a face
        condition or a contact resistance is refused, and the study put back as
        it was (the thought edits do the same in
        thoughtedit.run)."""
        from . import effects as fx, thoughtedit
        snap = thoughtedit._snapshot(self.session)
        before = fx.profile_across_ends(self.session)
        made = fn()
        try:
            fx.refuse_new_profile_across_ends(self.session, before)
        except ServiceError:
            thoughtedit._restore(self.session, snap)
            raise
        return made

    # -- service -----------------------------------------------------------------
    def service_hello(self):
        import os
        return {"service": "mpservice", "version": VERSION, "protocol": PROTOCOL,
                "core": core.CORE, "python": platform.python_version(),
                "bytecode": not sys.dont_write_bytecode,
                "probes": os.environ.get(core.ENV_PROBES, "python")}

    def text_table(self):
        from .texts import DETAIL_KEYS
        return {"texts": table(), "detail": list(DETAIL_KEYS)}

    # -- study -------------------------------------------------------------------
    def study_new(self):
        self.session.new()
        return self._with_flow()

    def study_open(self, path, copy=False):
        """Open a study file; with `copy`, as a new unsaved study with no
        path, so nothing is ever written back to the file it came from."""
        self.session.open(path, copy=bool(copy))
        return self._with_flow({"path": self.session.path, "file": self.session.file_info()})

    def study_open_copy(self, path):
        return self.study_open(path, copy=True)

    def study_save(self, path):
        written = self.session.save(path)
        return {"path": written, "folder_made": self.session.folder_made,
                "file": self.session.file_info()}

    def study_get(self):
        return {"study": self.session.study_dict(), "path": self.session.path,
                "resolved": self.session.resolved, "file": self.session.file_info(),
                "interview_state": self.session.interview_state()}

    def study_set_title(self, title):
        text = str(title or "").strip()
        self.session.study.title = text or "Untitled study"
        return self._with_flow()

    def study_sentence(self):
        built = self._flow()
        return {"sentence": built["sentence"], "title": built["title"]}

    # -- flow --------------------------------------------------------------------
    def flow_get(self):
        return self._flow()

    def flow_answer(self, card, value=None, accept=False):
        built = flow.answer(self.session, card, value, accept)
        out = {"flow": built}
        if "refused" in built:
            out["refused"] = built.pop("refused")
        if self.session.notes:
            out["notes"] = list(self.session.notes)
            self.session.notes = []
        return out

    def flow_stand(self, card):
        """The card the person now stands on (navigating, not answering):
        kept in the interview state when the study is saved, so Home can
        say where a study stopped. flow.answer records it too."""
        return {"reached": flow.stand(self.session, card)}

    def goal_remove(self, goal):
        """Take a goal out (SystemFlow._remove_goal), by its card name
        ("g1", or "#0" for a goal the file left without an id)."""
        from . import forms
        found = self.session.goal(goal)
        self.session.study.goals.remove(found)
        forms.drop(self.session.study, goal)
        self.session.changed()
        return self._with_flow({"removed": goal})

    def schedule_set(self, dt=None, output_every=None, integrator=None, rtol=None, atol=None,
                     clear=None):
        """B4's Detail settings, checked by the core's own solver check.
        `clear`: names of rtol/atol to take back to the core's default."""
        changes = {k: v for k, v in (("dt", dt), ("output_every", output_every),
                                     ("integrator", integrator), ("rtol", rtol), ("atol", atol))
                   if v is not None}
        for name in clear or ():
            if name in ("rtol", "atol"):
                changes[name] = None
        with core.core_call():
            refused = model.set_schedule(self.session.study, changes)
        if refused is not None:
            raise ServiceError("schedule_refused", refused)
        self.session.changed()
        self.session.confirmed.add("B4.duration")
        with core.core_call():
            detail = model.schedule_detail(self.session.study)
        return self._with_flow({"detail": detail})

    # -- geometry ------------------------------------------------------------------
    def geometry_scene(self):
        with core.core_call():
            out = geometry.scene(self.session)
        # a part whose size or material waits for the person's answer: the
        # stage draws it outlined (Batch 2, 1); its 0.1 m box is a placeholder
        sources = self.session.sources or {}
        for body in out.get("bodies") or []:
            row = f"part:{body['name']}"
            waits = [f for f in ("size", "material") if sources.get(f"{row}/{f}") == "waiting"]
            body["waiting"] = bool(waits)
            body["waiting_fields"] = waits
            dims = (self.session.waiting_dims or {}).get(f"{row}/size")
            if dims and "size" in waits:
                body["waiting_dims"] = list(dims)
        return out

    def geometry_add_body(self, shape="box", name=None, size=None, unit="cm", position=None,
                          pos_unit=None, mother="World"):
        with core.core_call():
            made = self._placing(lambda: geometry.add_body(self.session, shape, name, size, unit, position, pos_unit, mother))
        return self._with_flow({"name": made, **self._said(made)})

    def geometry_edit_body(self, name, changes):
        if not isinstance(changes, dict):
            raise Params("changes is an object")
        with core.core_call():
            made = self._placing(lambda: geometry.edit_body(self.session, name, changes))
        return self._with_flow({"name": made, **self._said(made)})

    def geometry_remove_body(self, name, all_instances=False):
        with core.core_call():
            gone = geometry.remove_body(self.session, name, all_instances)
        return self._with_flow({"removed": gone})

    def geometry_add_layered(self, name="Core", shape="sphere", thicknesses=None, length=None,
                             unit="cm", centre=None, pos_unit="cm", mother="World"):
        with core.core_call():
            made = self._placing(lambda: geometry.add_layered(self.session, name, shape, thicknesses or [1.0], length,
                                                              unit, centre, pos_unit, mother))
        return self._with_flow({"names": made, **self._said(*made)})

    def geometry_contacts(self):
        with core.core_call():
            return geometry.contacts(self.session)

    # -- a part from a STEP or BREP file: the core's g4cad doors -------
    def geometry_part_file_look(self, path, unit=None):
        with core.core_call():
            return cadpart.look(path, unit)

    def geometry_add_part_file(self, path, name=None, unit=None, position=None, pos_unit="cm", mother="World"):
        with core.core_call():
            made = self._placing(lambda: cadpart.add(self.session, path, name, unit, position, pos_unit, mother))
        return self._with_flow({"names": made, **self._said(*made)})

    def geometry_add_combined(self, op="fuse", of=None, name=None, position=None, pos_unit="cm", mother="World",
                              **pieces):
        """A part made of others: `of` one piece, `with` a list of pieces (`with` is a Python
        keyword, so it arrives through **pieces)."""
        unknown = set(pieces) - {"with"}
        if unknown:
            raise Params(f"unknown params: {', '.join(sorted(unknown))}")
        with core.core_call():
            made = self._placing(lambda: cadpart.add_combined(self.session, name, op, of, pieces.get("with"), position,
                                                              pos_unit, mother))
        return self._with_flow({"name": made, **self._said(made)})

    def geometry_part_surface(self, name):
        with core.core_call():
            return cadpart.surface(self.session, name)

    def _said(self, *names):
        """What the core says of the geometry now - each sentence it has, at
        the edit; `said_here` those naming the part just made or changed.
        Warnings: the core refuses these at the compile, not at the edit."""
        with core.core_call():
            said = geometry.geometry_said(self.session.spec, self.session.study)
        return {"said": said, "said_here": [s for s in said if set(names) & set(s["bodies"])]}

    def geometry_set_rotation(self, name, axis=None, angle=None):
        with core.core_call():
            self._placing(lambda: geometry.set_rotation(self.session, name, axis, angle))
        return self._with_flow({"name": name})

    def geometry_set_repeat(self, name, rule=None):
        with core.core_call():
            self._placing(lambda: geometry.set_repeat(self.session, name, rule))
        return self._with_flow({"name": name})

    # -- matter --------------------------------------------------------------------
    def matter_set(self, body, choice, dry_run=False):
        if dry_run:
            return self.matter_preview(body, choice)
        with core.core_call():
            # a part given its material starts to carry heat: against a held tube's end it is refused
            note = self._placing(lambda: geometry.set_matter(self.session, body, choice))
        self.session.confirmed.add(f"A3.matter:{body}")
        return self._with_flow({"note": note})

    def matter_preview(self, body, choice):
        """What `matter.set` would make of `choice` - the same reading and the
        same refusals - with nothing written."""
        with core.core_call():
            return geometry.preview_matter(self.session, body, choice)

    def matter_new_substance(self, name, formula, density, phase="solid", enrichment="", note=""):
        with core.core_call():
            made = geometry.new_substance(self.session, name, formula, density, phase, enrichment, note)
        return self._with_flow({"substance": made})

    def matter_state_property(self, body, name, value=None):
        with core.core_call():
            geometry.state_property(self.session, body, name, value)
            props = geometry.properties(self.session, body)
        return self._with_flow({"properties": props})

    def matter_properties(self, body, names=None):
        with core.core_call():
            return {"body": body, "properties": geometry.properties(self.session, body, names)}

    def region_set_temperature(self, value, unit="K", bodies=None):
        with core.core_call():
            kelvin = geometry.set_temperature(self.session, value, unit, bodies)
        self.session.confirmed.add("A4.start_temperature")
        return self._with_flow({"kelvin": kelvin})

    def region_set_fixed(self, bodies):
        with core.core_call():
            geometry.set_fixed(self.session, bodies)
        self.session.confirmed.add("A4.fixed")
        return self._with_flow()

    # -- catalog -----------------------------------------------------------------
    def catalog_study_types(self):
        with core.core_call():
            return {"families": catalog_api.study_types()}

    def catalog_goal_quantities(self):
        with core.core_call():
            return catalog_api.goal_quantities(self.session)

    def catalog_example_scene(self, path):
        """One shipped study's bodies, drawn as run.scene draws a run before
        it is saved; cached by the file's write time."""
        return catalog_api.example_scene(path)

    def study_peek(self, paths):
        """What an opening screen shows of each study file, read apart from
        the open study; nothing is written."""
        from . import peek
        return peek.peek(paths)

    def catalog_quantity_names(self, ids=None):
        """Every quantity (or those named): id, a short name and its help
        sentence, apart, with where the name came from."""
        import g4catalog
        if ids is not None and not isinstance(ids, list):
            raise Params("ids is a list of quantity ids")
        with core.core_call():
            names = sorted(g4catalog.QUANTITIES) if ids is None else ids
            return {"quantities": [catalog_api.quantity_name(n) for n in names],
                    "rule": app("catalog.quantity_names.rule")}

    def catalog_reductions(self, quantity, body=None):
        with core.core_call():
            return catalog_api.reductions(quantity, body)

    def catalog_loads(self):
        with core.core_call():
            return {"loads": catalog_api.loads(self.session)}

    def catalog_criteria(self, quantity):
        with core.core_call():
            return {"quantity": quantity, "criteria": catalog_api.criteria(quantity)}

    def catalog_rigor(self):
        with core.core_call():
            return {"levels": catalog_api.rigor()}

    def catalog_materials(self, query=""):
        with core.core_call():
            return catalog_api.materials(self.session, query)

    def catalog_example_check(self, path):
        """Whether one shipped study runs on this machine: its contract's
        verdict, cached by the file's write time."""
        with core.core_call():
            return catalog_api.example_runs_here(path)

    def catalog_examples(self, scenes=True, check=False, check_first=0):
        """The shipped studies, for Home's "Start from an example"; with
        `scenes` (default), each with its bodies drawn."""
        with core.core_call():
            return catalog_api.examples(bool(scenes), bool(check), int(check_first or 0))

    def catalog_have_kinds(self):
        with core.core_call():
            return {"kinds": catalog_api.have_kinds()}

    def catalog_vary_kinds(self):
        with core.core_call():
            return {"kinds": catalog_api.vary_kinds()}

    def catalog_vary_targets(self):
        with core.core_call():
            return {"targets": catalog_api.vary_targets(self.session)}

    # -- model -------------------------------------------------------------------
    def model_resolve(self):
        with core.core_call():
            result = model.resolve(self.session)
        return self._with_flow(result)

    def model_compile(self):
        with core.core_call():
            return model.compile_result(self.session, rebuild=True)

    def model_contract(self):
        with core.core_call():
            return model.contract(self.session)

    def model_summary(self):
        with core.core_call():
            return model.summary(self.session)

    # -- settings ------------------------------------------------------------------
    def service_settings(self):
        from . import catalog_api
        with core.core_call():
            catalog = catalog_api.materials_catalog()
        from . import folders
        return {"documents": folders.documents(), "runs_root_note": folders.runs_root_note(),
                "runs_root_proposal": folders.proposal(),
                "settings": dict(core.SETTINGS), "config_file": core.CONFIG_FILE,
                "materials_catalog": catalog}

    def service_set_settings(self, runs_root=None, fence=None, probes=None, trial_workers=None):
        """For the life of this process (the config file is not written)."""
        if runs_root is not None:
            from .session import absolute
            core.SETTINGS["runs_root"] = absolute(runs_root)
            core.SETTINGS["runs_root_from"] = "set_settings"
        if fence is not None:
            mode = core.fence_mode_of(fence)
            core.SETTINGS["fence_mode"] = mode
            core.SETTINGS["fence"] = mode != "off"
            # what can be started changed: the contract is worked out again
            # for the mode in force, never read off a plan compiled under another
            self.session.last_plan = None
        if probes is not None:
            if probes not in ("python", "none"):
                raise Params("probes is 'python' or 'none'")
            core.SETTINGS["probes"] = probes
        if trial_workers is not None:
            core.SETTINGS["trial_workers"] = max(1, int(trial_workers))
        return {"settings": dict(core.SETTINGS)}

    # -- runs ----------------------------------------------------------------------
    def run_start(self, folder=None, root=None):
        from . import runs, thoughtedit
        started = runs.start(self.session, folder, root)
        saved = thoughtedit.keep_proposal(self.session)
        if saved:
            started["draft_saved"] = saved      # a proposed goal the run answers is kept in its draft
        started["status"] = runs.status(started["folder"])
        started["live_series"] = app("result.no_live")
        return started

    def run_list(self, root=None):
        from . import runs
        return runs.list_runs(root)

    def run_status(self, folder):
        from . import runs
        return runs.status(folder)

    def run_log(self, folder, after=0, limit=500):
        from . import runs
        return runs.log_lines(folder, int(after), int(limit))

    def run_cancel(self, folder):
        from . import runs
        return runs.cancel(folder)

    def run_study(self, folder):
        """The run's own study (its study.json snapshot), summarised; the
        current study is not touched."""
        from . import runs
        return runs.snapshot_study(folder)

    def run_scene(self, folder, quantity=None, time=None, reduce=None):
        """The run's bodies from its snapshot; tinted once it is saved."""
        from . import runs
        return runs.snapshot_scene(folder, quantity, time, reduce)

    # -- results ---------------------------------------------------------------------
    def result_open(self, folder):
        from . import results
        return results.open_result(folder)

    def result_trust(self, folder):
        from . import results
        saved = results.load(folder)[0]
        with core.core_call():
            return results.trust_strip(saved)

    def result_signals(self, folder):
        from . import results
        with core.core_call():
            return results.signals(folder)

    def result_series(self, folder, signals, max_points=2000):
        from . import results
        if not isinstance(signals, list):
            raise Params("signals is a list of names")
        return results.series(folder, signals, max_points)

    def result_profile(self, folder, signal, max_steps=200):
        from . import results
        return results.profile(folder, signal, int(max_steps))

    def result_fields(self, folder):
        from . import results
        with core.core_call():
            return results.fields(folder)

    def result_provenance(self, folder):
        from . import results
        return results.provenance(folder)

    def result_engine_calls(self, folder):
        from . import results
        return results.engine_calls(folder)

    def result_integrity(self, folder, against_open=False):
        from . import results
        with core.core_call():
            return results.integrity(folder, self.session if against_open else None)

    def result_export(self, folder, out, what="all"):
        from . import results
        return results.export(folder, out, what)

    def result_scene(self, folder, quantity, time=None, reduce="", run=None):
        from . import results
        return results.scene(folder, quantity, time, reduce or "", run)

    def result_engine_call_file(self, folder, call, file, max_bytes=262144):
        from . import results
        return results.engine_call_file(folder, call, file, max_bytes)

    def result_compare(self, a, b):
        from . import results
        with core.core_call():
            return results.compare(a, b)

    # -- the assistant's ground (PROTOCOL.md "Assistant") ---------------------
    def study_confirm(self, fields=None, all=False, card=None, open=None):
        from . import assistant, thought
        done = assistant.confirm(self.session, fields, all)
        target = card or (assistant.card_of(done[0].rsplit("/", 1)[0]) if done else "model")
        out = thought.reply(self.session, target, open)
        out["confirmed"] = done
        return out

    def study_snapshot(self, label=None):
        from . import assistant
        return assistant.snapshot(self.session, label)

    def study_snapshot_summary(self, id):
        from . import assistant
        with core.core_call():
            return assistant.snapshot_summary(self.session, id)

    def study_restore(self, id):
        from . import assistant, thought
        out = assistant.restore(self.session, id)
        out["flow"] = thought.rounded(thought.flow(self.session))
        return out

    def study_checkup(self):
        from . import assistant, thought
        with core.core_call():
            return thought.rounded(assistant.checkup(self.session))

    def thought_digest(self, card):
        from . import assistant, thought
        if card not in thought.CARDS:
            raise ServiceError("no_such_card", app("error.no_such_card", card=card))
        with core.core_call():
            return thought.rounded(assistant.digest(self.session, card))

    def catalog_search(self, kind, query=""):
        from . import assistant
        with core.core_call():
            return assistant.search(self.session, kind, query)

    def assistant_ask(self, questions):
        from . import assistant
        with core.core_call():
            return assistant.ask(self.session, questions)

    def assistant_tools(self):
        from . import assistant
        with core.core_call():
            return assistant.tools(self.session)

    def assistant_check_stated(self, text, quote, value=None, unit=None, kind=None):
        from . import assistant
        return assistant.check_stated(text, quote, value, unit, kind)

    def assistant_check_material(self, text, quote, material_id=None):
        from . import assistant
        return assistant.check_material(text, quote, material_id)

    def assistant_apply(self, tool=None, input=None, text=None, turn=None, dry_run=False, reply=False):
        """The one guarded entry for every tool call a model makes (the
        four locks; assistant_apply.py). `text`, the person's words so
        far, is read by the checks and dropped: never kept, never logged."""
        from . import assistant_apply
        return assistant_apply.apply(self, tool, input, text, turn, bool(dry_run), bool(reply))

    # -- the thought cards (PROTOCOL.md "Thought cards") -------------------
    def thought_flow(self):
        from . import thought
        with core.core_call():
            return thought.rounded(thought.flow(self.session))

    def thought_card(self, card, open=None):
        from . import thought, thoughtedit
        if card == "question":
            thoughtedit.propose_goal(self.session)
        return thought.reply(self.session, card, open)

    def thought_stand(self, card):
        from . import thought, thoughtedit
        reached = thought.stand(self.session, card)
        if card == "question":
            thoughtedit.propose_goal(self.session)
        out = {"reached": reached}
        if card == "model":
            # past the Question card: a standing proposal is the study's, and its draft keeps it
            saved = thoughtedit.keep_proposal(self.session)
            if saved:
                out["saved"] = saved
        return out

    def part_add(self, shape="box", name=None, size=None, unit="cm", position=None, pos_unit=None,
                 mother="World", layers=None, material=None, temperature=None, open=None, place=None):
        from . import thoughtedit
        return thoughtedit.part_add(self.session, shape, name, size, unit, position, pos_unit, mother,
                                    layers, material, temperature, open, place)

    def part_add_file(self, path, name=None, unit=None, position=None, pos_unit="cm", open=None):
        """A part from a STEP or BREP file, on the System card; `geometry.part_file_look` first."""
        from . import thoughtedit
        return thoughtedit.part_add_file(self.session, path, name, unit, position, pos_unit, open)

    def part_add_combined(self, op="fuse", of=None, name=None, position=None, pos_unit="cm", open=None, **pieces):
        """A part made of others on the System card; `with` arrives through **pieces."""
        unknown = set(pieces) - {"with"}
        if unknown:
            raise Params(f"unknown params: {', '.join(sorted(unknown))}")
        from . import thoughtedit
        return thoughtedit.part_add_combined(self.session, name, op, of, pieces.get("with"), position, pos_unit, open)

    def part_steps(self, part):
        """A part's steps, as its own screen edits them."""
        from . import partsteps
        with core.core_call():
            return partsteps.get(self.session, part)

    def part_steps_preview(self, steps, solid=True, edges=False):
        """What the steps make, nothing written: copies worked out, triangles, volume, or the refusal.
        `edges`: the triangles and the solid's edges for picking, even for one plain step."""
        from . import partsteps
        with core.core_call():
            return partsteps.preview(self.session, steps, solid, bool(edges))

    def part_export(self, steps, path):
        """The steps' solid as a file of its own, the study untouched: STEP (.step, .stp) in metres, read
        back and held to the solid's measure, or STL (.stl) in millimetres."""
        from . import partsteps
        with core.core_call():
            job = partsteps.export_job(self.session, steps, path)
        try:
            if job["format"] == "step":
                partsteps.export_step_child(job)     # the service's own child, outside the core's fence
            with core.core_call():
                return partsteps.export_done(job)
        finally:
            partsteps.export_clean(job)

    def part_draft_set(self, steps, part=None):
        """The part screen's steps, handed over for one assistant's turn."""
        from . import partsteps
        with core.core_call():
            return partsteps.draft_set(self.session, steps, part)

    def part_draft_get(self):
        from . import partsteps
        return partsteps.draft_get(self.session)

    def part_draft_end(self):
        from . import partsteps
        return partsteps.draft_end(self.session)

    def part_step_add(self, shape, size=None, name=None, op=None, unit=None, place=None, position=None, through=None,
                      pattern=None, open=None):
        from . import thoughtedit
        return thoughtedit.part_step_add(self.session, shape, size, name, op, unit, place, position, through, pattern,
                                         open)

    def part_step_set(self, step, size=None, name=None, op=None, unit=None, place=None, position=None, through=None,
                      pattern=None, open=None):
        from . import thoughtedit
        return thoughtedit.part_step_set(self.session, step, size, name, op, unit, place, position, through, pattern,
                                         open)

    def part_step_draw(self, on, outline, holes=None, length=None, angle=None, axis=None, op=None, through=None,
                       name=None, open=None):
        from . import thoughtedit
        return thoughtedit.part_step_draw(self.session, on, outline, holes, length, angle, axis, op, through, name,
                                          open)

    def part_step_edges(self, kind, r, edges, name=None, open=None):
        from . import thoughtedit
        return thoughtedit.part_step_edges(self.session, kind, r, edges, name, open)

    def part_step_remove(self, step, open=None):
        from . import thoughtedit
        return thoughtedit.part_step_remove(self.session, step, open)

    def part_set_steps(self, steps, part=None, name=None, position=None, pos_unit="mm", open=None):
        from . import thoughtedit
        return thoughtedit.part_set_steps(self.session, steps, part, name, position, pos_unit, open)

    def part_edit(self, part, changes=None, open=None, place=None):
        from . import thoughtedit
        return thoughtedit.part_edit(self.session, part, changes if changes is not None else {}, open, place)

    def part_add_layer(self, part, thickness=None, open=None):
        from . import thoughtedit
        return thoughtedit.part_add_layer(self.session, part, thickness, open)

    def part_remove(self, part, all_instances=False, dry_run=False, open=None):
        from . import thoughtedit
        return thoughtedit.part_remove(self.session, part, all_instances, dry_run, open)

    def part_material(self, parts, choice, dry_run=False, open=None):
        from . import thoughtedit
        return thoughtedit.part_material(self.session, parts, choice, dry_run, open)

    def part_property(self, part, name, value=None, open=None):
        from . import thoughtedit
        return thoughtedit.part_property(self.session, part, name, value, open)

    def contact_set(self, between=None, resistance=None, open=None, part=None):
        from . import thoughtedit
        return thoughtedit.contact_set(self.session, between, resistance, open, part=part)

    def effect_add(self, kind, sub=None, parts=None, open=None):
        from . import thoughtedit
        return thoughtedit.effect_add(self.session, kind, sub, parts, open)

    def effect_set(self, effect, amounts=None, where=None, time=None, sub=None, dry_run=False, open=None):
        from . import thoughtedit
        return thoughtedit.effect_set(self.session, effect, amounts, where, time, sub, dry_run, open)

    def effect_remove(self, effect, open=None):
        from . import thoughtedit
        return thoughtedit.effect_remove(self.session, effect, open)

    def study_set_sentence(self, text, open=None):
        from . import thoughtedit
        return thoughtedit.study_set_sentence(self.session, text, open)

    def study_set_kind(self, type=None, duration=None, vary=None, tries=None, have=None, open=None):
        from . import thoughtedit
        return thoughtedit.study_set_kind(self.session, type, duration, vary, tries, have, open)

    def goal_add(self, quantity=None, open=None):
        from . import thoughtedit
        return thoughtedit.goal_add(self.session, quantity, open)

    def goal_set(self, goal, quantity=None, where=None, which=None, when=None, limit=None, forms=None,
                 open=None):
        from . import thoughtedit
        return thoughtedit.goal_set(self.session, goal, quantity, where, which, when, limit, forms, open)

    def goal_drop(self, goal, open=None):
        from . import thoughtedit
        return thoughtedit.goal_drop(self.session, goal, open)

    def question_answer(self, row, value=None, open=None):
        from . import thoughtedit
        return thoughtedit.question_answer(self.session, row, value, open)

    def model_rigor(self, rigor, open=None):
        from . import thoughtedit
        return thoughtedit.model_rigor(self.session, rigor, open)

    def phenomenon_add(self, capability, parts, method=None, params=None, open=None):
        from . import thoughtedit
        return thoughtedit.phenomenon_add(self.session, capability, parts, method, params, open)

    def phenomenon_set(self, row, level=None, params=None, open=None):
        from . import thoughtedit
        return thoughtedit.phenomenon_set(self.session, row, level, params, open)

    def phenomenon_remove(self, row, open=None):
        from . import thoughtedit
        return thoughtedit.phenomenon_remove(self.session, row, open)

    def solver_add(self, kind, engine, usage="per_step", produces=None, needs=None, formulas=None, path=None,
                   parts=None, open=None):
        from . import thoughtedit
        return thoughtedit.solver_add(self.session, kind, engine, usage, produces, needs, formulas, path, parts, open)

    def solver_set(self, row, params=None, open=None):
        from . import thoughtedit
        return thoughtedit.solver_set(self.session, row, params, open)

    def solver_remove(self, row, open=None):
        from . import thoughtedit
        return thoughtedit.solver_remove(self.session, row, open)

    def link_set(self, coupling=None, iters=None, tol=None, relax=None, open=None):
        from . import thoughtedit
        return thoughtedit.link_set(self.session, coupling, iters, tol, relax, open)

    # -- changing the model (C3) ---------------------------------------------------
    def model_methods(self, domain):
        from . import modeledit
        with core.core_call():
            return modeledit.methods_for(self.session, domain)

    def model_set_method(self, domain, method, params=None):
        from . import modeledit
        with core.core_call():
            index = modeledit.set_method(self.session, domain, method, params)
        return self._with_flow({"domain": index})

    def model_set_params(self, domain, params):
        from . import modeledit
        if not isinstance(params, dict):
            raise Params("params is an object of setting: value")
        with core.core_call():
            modeledit.set_params(self.session, domain, params)
        return self._with_flow()

    def catalog_phenomena(self):
        from . import modeledit
        with core.core_call():
            return {"fields": modeledit.phenomena(self.session)}

    def model_add_phenomenon(self, capability):
        from . import modeledit
        with core.core_call():
            modeledit.add_phenomenon(self.session, capability)
        return self._with_flow()

    def model_constants(self):
        from . import modeledit
        with core.core_call():
            return modeledit.constants(self.session)

    def model_executor_runs(self):
        with core.core_call():
            return model.executor_runs(self.session.study)

    def have_preview(self, path, kind="measurement", max_points=500):
        from .session import absolute
        with core.core_call():
            return model.have_preview(absolute(path), kind, max_points)

    # -- machine -------------------------------------------------------------------
    def machine_engines(self):
        from . import machinecheck
        with core.core_call():
            out = model.machine(self.session)
            found = machinecheck.engines(self.session)
        # added beside each engine's own entry, nothing taken away
        extra = {e["id"]: e for e in found["engines"]}
        for entry in out["engines"]:
            more = extra.get(entry["id"], {})
            entry.update({k: v for k, v in more.items() if k != "id"})
            last = (more.get("check_here") or {}).get("last")
            if last is not None:
                # as machine.check left it in this session
                entry["check"]["exercised"] = bool(last.get("checked"))
                entry["check"]["why"] = (app("machine.exercised") if last.get("checked")
                                         else last.get("why"))
                entry["check"]["usable"] = last.get("usable")
        out["on_path"] = found["on_path"]
        out["builtin"] = found["builtin"]
        return out

    def machine_check(self, engine, use=None, start_wsl=False):
        """The core's own Check (adapter.available) for an engine that runs
        natively, under the fence's native mode. A use that runs in WSL is
        checked there only with `start_wsl` (the person pressed the WSL
        check); Docker is never started."""
        from . import machinecheck
        return machinecheck.check(self.session, engine, use, bool(start_wsl))

    def machine_accept_offer(self, offer):
        """The person took an offer of a machine key: it enters that
        use's connection; the listing again."""
        from . import machinefind
        with core.core_call():
            machinefind.accept_offer(self.session, offer)
        return self.machine_engines()


METHODS = {}
for _name, _fn in inspect.getmembers(Service, predicate=inspect.isfunction):
    if _name.startswith("_"):
        continue
    group, _, rest = _name.partition("_")
    METHODS[f"{group}.{rest}"] = _name


def _error(id_, code, message, data=None):
    out = {"jsonrpc": "2.0", "id": id_, "error": {"code": code, "message": message}}
    if data is not None:
        out["error"]["data"] = units.jsonable(data)
    return out


def _edit_params(service, method, fn, params):
    """A thought edit's call: its `source`, `sources` and `dry_run` taken
    for the edit, a parameter name it does not take or one it needs
    and lacks refused on the row in words (never -32602), the assistant kept
    off the study's title and a goal's question."""
    from . import assistant, thought
    session = service.session
    card, marker, _schema, _req = assistant.EDIT_PARAMS[method]
    signature = inspect.signature(fn).parameters
    source = params.pop("source", None)
    sources = params.pop("sources", None)
    dry = params.pop("dry_run", None) if "dry_run" not in signature else params.get("dry_run")
    row = (f"part:{params['part']}" if "part" in params else f"effect:{params['effect']}" if "effect" in params
           else f"goal:{params['goal']}" if "goal" in params else params.get("row") or marker)

    def refuse(text, code="bad_params"):
        session.edit = {}
        try:
            return thought.rounded(thought.reply(session, card, None,
                                                 refused={"row": str(row), "code": code, "text": text}))
        except ServiceError:
            return {"refused": {"row": str(row), "code": code, "text": text}}
    # `with` is a Python keyword: part.add_combined takes it through **pieces
    takes = set(signature) | ({"with"} if method == "part.add_combined" else set())
    unknown = sorted(k for k in params if k not in takes)
    if unknown:
        return params, refuse(app("thought.param.unknown", names=", ".join(unknown),
                                  known=", ".join([k for k in signature if k not in ("open", "pieces")]
                                                  + (["with"] if method == "part.add_combined" else []))))
    missing = sorted(k for k, p in signature.items() if p.default is inspect.Parameter.empty and k not in params
                     and p.kind not in (p.VAR_KEYWORD, p.VAR_POSITIONAL))
    if missing:
        return params, refuse(app("thought.param.missing", names=", ".join(missing)))
    if source is not None and source not in assistant.EDIT_SOURCES:
        return params, refuse(app("assistant.source.unknown", source=str(source)))
    if sources is not None and (not isinstance(sources, dict)
                                or any(v not in assistant.EDIT_SOURCES for v in sources.values())):
        return params, refuse(app("assistant.source.unknown", source=str(sources)))
    if method == "study.set_sentence" and source is not None:
        return params, refuse(app("assistant.never.sentence"), "assistant_never")
    session.edit = {"source": source, "sources": sources or {}, "given": assistant.given_fields(params),
                    "targets": assistant.target_rows(params),
                    "dry_run": bool(dry)}
    return params, None


def handle(service, request):
    """One request object in, one response object out (None for a
    notification)."""
    if not isinstance(request, dict) or request.get("jsonrpc") != "2.0" \
            or not isinstance(request.get("method"), str):
        return _error(request.get("id") if isinstance(request, dict) else None,
                      -32600, "invalid request")
    id_ = request.get("id")
    notify = "id" not in request
    name = METHODS.get(request["method"])
    if name is None:
        return None if notify else _error(id_, -32601, f"method not found: {request['method']}")
    params = request.get("params", {})
    if params is None:
        params = {}
    if not isinstance(params, dict):
        return None if notify else _error(id_, -32602, "params are an object of named values")
    fn = getattr(service, name)
    from . import assistant
    if request["method"] in assistant.EDIT_PARAMS:
        params, refused = _edit_params(service, request["method"], fn, dict(params))
        if refused is not None:
            return None if notify else {"jsonrpc": "2.0", "id": id_, "result": units.jsonable(refused)}
    try:
        inspect.signature(fn).bind(**params)
    except TypeError as error:
        return None if notify else _error(id_, -32602, f"invalid params: {error}")
    try:
        try:
            result = fn(**params)
        finally:
            service.session.edit = {}
    except Params as error:
        return None if notify else _error(id_, -32602, f"invalid params: {error}")
    except ServiceError as error:
        return None if notify else _error(id_, -32000, error.text.get("text", str(error))
                                          if isinstance(error.text, dict) else str(error),
                                          {"code": error.code, "text": error.text, **error.data})
    except Exception as error:  # a fault here: its type and place, never its message
        core.log("internal error:", core.fault_line(error))
        return None if notify else _error(id_, -32603, f"internal error: {type(error).__name__}",
                                          {"fault": core.fault(error)})
    if notify:
        return None
    return {"jsonrpc": "2.0", "id": id_, "result": units.jsonable(result)}


def serve(stdin=None, stdout=None):
    """Read requests line by line until stdin closes."""
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    service = Service()
    core.log(f"ready: core {core.CORE}, protocol {PROTOCOL}")
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except ValueError as error:
            response = _error(None, -32700, f"parse error: {error}")
        else:
            if isinstance(request, list):
                responses = [r for r in (handle(service, item) for item in request) if r is not None]
                response = responses or None
            else:
                response = handle(service, request)
        if response is not None:
            stdout.write(json.dumps(response, ensure_ascii=False, allow_nan=False) + "\n")
            stdout.flush()
