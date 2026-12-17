"""Drive the real service process through a scripted session and record every
request and response - the protocol's examples and the UI's fixtures.

    python -I -B desktop/service/tools/capture.py

Writes protocol/fixtures/ (whole flows at several points, and every method's
captured exchange under fixtures/examples/) and protocol/PROTOCOL.md's
examples, from what the service actually answered. Nothing is written by
hand into a response.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
SERVICE = os.path.dirname(HERE)
ROOT = os.path.dirname(SERVICE)
PROTOCOL = os.path.join(ROOT, "protocol")
FIXTURES = os.path.join(PROTOCOL, "fixtures")
EXAMPLES = os.path.join(FIXTURES, "examples")
TMP = os.path.join(tempfile.gettempdir(), "mpservice_capture")   # the core (and this folder in it) is never written
if SERVICE not in sys.path:
    sys.path.insert(0, SERVICE)
from mpservice import core as _core  # noqa: E402

CORE = _core.core_path()   # the core the service finds: $MPSERVICE_CORE, the config's, else the repository


class Process:
    def __init__(self):
        os.makedirs(TMP, exist_ok=True)
        env = dict(os.environ)
        env["GEANT4APP_CATALOG"] = os.path.join(TMP, "catalog", "catalog.json")
        env["MPSERVICE_CACHE"] = os.path.join(TMP, "cache")
        self.proc = subprocess.Popen(
            [sys.executable, "-I", "-B", os.path.join(SERVICE, "mpservice_main.py")],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open(os.path.join(TMP, "stderr.log"), "w"),
            cwd=TMP, env=env)
        self.n = 0
        self.log = []

    def call(self, _method, **params):
        method = _method
        self.n += 1
        request = {"jsonrpc": "2.0", "id": self.n, "method": method}
        if params:
            request["params"] = params
        self.proc.stdin.write((json.dumps(request) + "\n").encode("utf-8"))
        self.proc.stdin.flush()
        line = self.proc.stdout.readline()
        response = json.loads(line.decode("utf-8"))
        self.log.append((request, response))
        if "error" in response:
            print("error:", method, response["error"]["message"][:200], file=sys.stderr)
        return response

    def close(self):
        self.proc.stdin.close()
        self.proc.wait(timeout=60)


def poll(process, folder, seconds=120):
    deadline = time.time() + seconds
    while True:
        response = process.call("run.status", folder=folder)
        state = response["result"]["state"]
        if state in ("done", "failed", "cancelled", "interrupted") or time.time() > deadline:
            return response
        time.sleep(0.25)


# Written without indentation: the one capture that would pass 1 MB indented.
COMPACT = {"catalog.examples.json"}


def neutral_paths(text, places=None):
    """`text` with this machine's folders written as neutral ones, in whatever
    separator form they appear (/, \\ or a run of backslashes, as JSON escapes
    them): the service's own folder as C:/Multiphysics/desktop, the core's as
    C:/Multiphysics, the person's home as C:/Users/person. A captured answer is
    otherwise as the service gave it."""
    if places is None:
        places = ((ROOT, ("C:", "Multiphysics", "desktop")),
                  (CORE, ("C:", "Multiphysics")),
                  (os.path.expanduser("~"), ("C:", "Users", "person")))
    for real, parts in places:
        names = [n for n in re.split(r"[\\/]+", os.path.abspath(real)) if n]
        pattern = re.escape(names[0]) + r"(\\+|/)" + r"\1".join(re.escape(n) for n in names[1:])
        text = re.sub(pattern + r"(?![\w.-])", lambda m, p=parts: m.group(1).join(p), text, flags=re.I)
    return text


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.basename(path) in COMPACT:
        text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    else:
        text = json.dumps(data, indent=1, ensure_ascii=False)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(neutral_paths(text) + "\n")


def measurement_run_live():
    done = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "(Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*run_krusty_free_run*' "
         "-and $_.CommandLine -notlike '*Get-CimInstance*' }).Count"],
        capture_output=True, text=True, timeout=60)
    try:
        return int((done.stdout or "0").strip() or 0) > 0
    except ValueError:
        return True


def core_listing():
    """What could gain a file in the core from an engine run: its
    engine_runs/ and the CalculiX study's own workdir, and git's status."""
    out = {}
    for name in ("engine_runs", "tests/calculix_validation"):
        path = os.path.join(CORE, *name.split("/"))
        out[name] = sorted(os.listdir(path)) if os.path.isdir(path) else None
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
    out["git status"] = subprocess.run(["git", "-C", CORE, "status", "--short"], capture_output=True,
                                       text=True, timeout=120, env=env).stdout
    return out


def calculix(p, call):
    """A real engine run, native only: the shipped CalculiX study as a copy,
    under the fence's 'native' mode, captured as result_calculix_*."""
    if measurement_run_live():
        print("calculix fixtures skipped: a measurement run is live", file=sys.stderr)
        return
    before = core_listing()
    p.call("service.set_settings", fence="native")
    try:
        p.call("study.open_copy", path=f"{CORE}/examples/engines/calculix_study.json")
        write(os.path.join(FIXTURES, "machine_check_calculix.json"), call("machine.check", engine="fem")["result"])
        folder = p.call("run.start")["result"]["folder"]
        final = poll(p, folder, 300)["result"]
    finally:
        p.call("service.set_settings", fence="all")
    write(os.path.join(FIXTURES, "run_calculix_status.json"), final)
    if final["state"] != "done":
        raise SystemExit(f"the CalculiX run did not finish: {final.get('error')}")
    write(os.path.join(FIXTURES, "result_calculix_open.json"), p.call("result.open", folder=folder)["result"])
    write(os.path.join(FIXTURES, "result_calculix_fields.json"), p.call("result.fields", folder=folder)["result"])
    calls = p.call("result.engine_calls", folder=folder)["result"]
    content = {}
    for entry in calls["calls"]:
        for item in entry["text_files"]:
            response = call("result.engine_call_file", folder=folder, call=entry["name"], file=item["file"],
                            max_bytes=4096)
            content[f"{entry['name']}/{item['file']}"] = response["result"]
    write(os.path.join(FIXTURES, "result_calculix_engine_calls.json"), {"calls": calls, "content": content})
    write(os.path.join(FIXTURES, "result_calculix_provenance.json"),
          p.call("result.provenance", folder=folder)["result"])
    write(os.path.join(FIXTURES, "result_calculix_trust.json"), p.call("result.trust", folder=folder)["result"])
    after = core_listing()
    if after != before:
        raise SystemExit(f"the core gained a file: {before} -> {after}")
    print("calculix run captured; the core's engine_runs, workdir and git status unchanged")


def main():
    os.makedirs(EXAMPLES, exist_ok=True)
    p = Process()
    first = {}

    def call(method, **params):
        response = p.call(method, **params)
        first.setdefault(method, (p.log[-1][0], response))
        return response

    def flow_of(response):
        result = response["result"]
        return result["flow"] if "flow" in result else result

    call("service.hello")
    call("text.table")
    write(os.path.join(FIXTURES, "new_study_0_empty.flow.json"), flow_of(call("study.new")))
    call("flow.get")
    call("flow.answer", card="A1.sentence", value="How hot does it get?")
    call("geometry.add_body", shape="box", size={"x": 10, "y": 10, "z": 10}, unit="cm")
    call("geometry.edit_body", name="Body 1", changes={"position": {"x": 0, "y": 0, "z": 1}})
    call("geometry.scene")
    call("geometry.add_layered", name="Shell", shape="tube", thicknesses=[1.0, 0.5], length=4.0,
         unit="cm", centre={"x": 20, "y": 0, "z": 0})
    call("geometry.set_rotation", name="Shell_L2", axis=[0, 1, 0], angle=90)
    call("geometry.set_rotation", name="Shell_L2")
    call("geometry.remove_body", name="Shell_L2")
    call("geometry.remove_body", name="Shell_L1")
    call("geometry.add_body", shape="tube", name="Pin", size={"outer_diameter": 1, "length": 4},
         unit="cm", position={"x": -20})
    call("geometry.set_repeat", name="Pin", rule={"kind": "grid", "counts": [3, 1, 1], "pitch": [2, 0, 0]})
    call("geometry.set_repeat", name="Pin")
    call("geometry.remove_body", name="Pin")
    call("catalog.materials", query="steel")
    write(os.path.join(FIXTURES, "matter_preview_by_mass.json"), call(
        "matter.preview", body="Body 1",
        choice={"source": "custom", "components": [["Uranium", 88], ["Molybdenum", 12]], "basis": "mass"})["result"])
    call("geometry.contacts")
    write(os.path.join(FIXTURES, "catalog_examples.json"), call("catalog.examples")["result"])
    write(os.path.join(FIXTURES, "new_study_1_one_part.flow.json"), flow_of(
        call("matter.set", body="Body 1", choice={"source": "library", "name": "316 stainless steel"})))
    call("matter.properties", body="Body 1", names=["conductivity", "specific_heat", "melting_point", "density"])
    call("matter.state_property", body="Body 1", name="conductivity", value=15.0)
    p.call("matter.state_property", body="Body 1", name="conductivity", value=None)
    call("matter.new_substance", name="Glass", formula="SiO2", density=2.2, phase="solid")
    call("region.set_temperature", value=20, unit="C")
    call("region.set_fixed", bodies=[])
    call("catalog.study_types")
    call("catalog.goal_quantities")
    write(os.path.join(FIXTURES, "new_study_2_goal.flow.json"), flow_of(
        call("flow.answer", card="B2.quantity:new", value="temperature")))
    write(os.path.join(FIXTURES, "new_study_2b_forms.flow.json"), flow_of(
        p.call("flow.answer", card="B2.form:g1", value=["number", "over_time", "through_part"])))
    call("catalog.quantity_names", ids=["temperature", "conductivity", "stress_vm", "dose_rate", "decay_heat"])
    call("catalog.reductions", quantity="temperature")
    call("catalog.criteria", quantity="temperature")
    call("catalog.loads")
    call("catalog.rigor")
    call("catalog.have_kinds")
    call("catalog.vary_kinds")
    p.call("flow.answer", card="B2.more", value="add")
    p.call("flow.answer", card="B2.quantity:new", value="stress_vm")
    call("goal.remove", goal="g2")
    p.call("flow.answer", card="B4.duration", value={"value": 2, "unit": "h"})
    p.call("flow.answer", card="B5.loads", value=[{"load": "ambient_pressure", "value": 101325.0},
                                                  {"load": "heat_load", "value": 100.0}])
    refused = p.call("flow.answer", card="B3.limit:g1", value={"choice": "yours", "value": 900})
    write(os.path.join(EXAMPLES, "flow.answer.refused.json"),
          {"request": p.log[-1][0], "response": refused})
    for card in ("A4.start_temperature", "A4.fixed", "B1.type", "B2.reduce:g1", "B2.at:g1",
                 "B3.limit:g1", "B6.have"):
        p.call("flow.answer", card=card, accept=True)
    write(os.path.join(FIXTURES, "new_study_3_resolved.flow.json"),
          flow_of(p.call("flow.answer", card="B7.rigor", value="design")))
    call("model.resolve")
    call("model.compile")
    call("model.contract")
    call("model.summary")
    call("model.methods", domain="heat")
    call("model.constants")
    call("model.executor_runs")
    call("catalog.phenomena")
    call("schedule.set", dt=60, integrator="ros2")
    p.call("model.set_params", domain="heat", params={"nodes": 20})
    first.setdefault("model.set_params", (p.log[-1][0], p.log[-1][1]))
    method_reply = p.call("model.set_method", domain="heat", method="stack_1d")
    first.setdefault("model.set_method", (p.log[-1][0], method_reply))
    measured = os.path.join(TMP, "measured.csv")
    with open(measured, "w", encoding="utf-8") as handle:
        handle.write("time,temperature\n0,293.15\n600,320\n1200,340\n")
    call("have.preview", path=measured)
    call("catalog.vary_targets")
    call("machine.engines")
    call("study.sentence")
    call("study.set_title", title="Steel block, how hot")
    call("study.get")
    call("study.save", path=os.path.join(FIXTURES, "new_study_saved.study.json"))
    # -- the Run and Answer stations: a tiny run, with a limit ----------------
    runs_root = os.path.join(TMP, "runs")
    if os.path.isdir(runs_root):
        shutil.rmtree(runs_root)
    call("service.settings")
    call("service.set_settings", runs_root=runs_root)
    p.call("flow.answer", card="B3.limit:g1", value={"choice": "yours", "sense": "not_above", "value": 100,
                                                  "unit": "°C"})
    p.call("model.resolve")
    write(os.path.join(EXAMPLES, "flow.answer.heat_loss.json"), {"request": None, "response": p.call(
        "flow.answer", card="B5.heat_loss", value={"choice": "own", "surroundings": {"value": 20, "unit": "C"},
                                                    "h": {"value": 10, "unit": "W/m2/K"}})})
    p.call("flow.answer", card="B5.heat_loss", value={"choice": "insulated"})
    p.call("model.resolve")
    started = call("run.start")["result"]
    folder = started["folder"]
    final = poll(p, folder)
    first["run.status"] = (p.log[-1][0], final)
    write(os.path.join(FIXTURES, "run_tiny_status.json"), final["result"])
    call("run.log", folder=folder)
    write(os.path.join(FIXTURES, "result_tiny_open.json"), call("result.open", folder=folder)["result"])
    write(os.path.join(FIXTURES, "result_tiny_signals.json"), call("result.signals", folder=folder)["result"])
    write(os.path.join(FIXTURES, "result_tiny_series.json"), call(
        "result.series", folder=folder, signals=["model.temperature@Body 1", "model.temperature_max@Body 1"],
        max_points=40)["result"])
    write(os.path.join(FIXTURES, "result_tiny_trust.json"), call("result.trust", folder=folder)["result"])
    fields = call("result.fields", folder=folder)["result"]["fields"]
    profile = next((f["name"] for f in fields if f.get("on") == "profile"), None)
    if profile:
        write(os.path.join(FIXTURES, "result_tiny_profile.json"),
              call("result.profile", folder=folder, signal=profile, max_steps=12)["result"])
    call("result.provenance", folder=folder)
    call("result.engine_calls", folder=folder)
    call("result.integrity", folder=folder, against_open=True)
    call("result.scene", folder=folder, quantity="temperature", time=1800.0)
    call("result.export", folder=folder, out=os.path.join(TMP, "exports"), what="all")
    # the same run with everything asked for: the answer leads with all the data
    p.call("flow.answer", card="B2.form:g1", value=["number", "over_time", "through_part", "everything"])
    everything = p.call("run.start")["result"]["folder"]
    poll(p, everything)
    write(os.path.join(FIXTURES, "result_tiny_all_data_open.json"),
          p.call("result.open", folder=everything)["result"])
    p.call("flow.answer", card="B2.form:g1", value=["number", "over_time", "through_part"])
    # a 2-point map on the same model
    p.call("flow.answer", card="B1.type", value="map")
    p.call("model.resolve")
    p.call("flow.answer", card="C2.vary", value=[{"target": "loads.heat_load", "kind": "list",
                                                  "values": [50.0, 100.0]}])
    mapped = p.call("run.start")["result"]["folder"]
    write(os.path.join(FIXTURES, "run_map_status.json"), poll(p, mapped)["result"])
    write(os.path.join(FIXTURES, "result_map_open.json"), p.call("result.open", folder=mapped)["result"])
    write(os.path.join(FIXTURES, "result_map_scene_first_run.json"),
          p.call("result.scene", folder=mapped, quantity="temperature", run=0)["result"])
    write(os.path.join(FIXTURES, "run_tiny_study.json"), call("run.study", folder=folder)["result"])
    write(os.path.join(FIXTURES, "run_tiny_scene.json"), call("run.scene", folder=folder)["result"])
    write(os.path.join(FIXTURES, "result_compare_tiny_map.json"),
          call("result.compare", a=folder, b=mapped)["result"])
    # a stopped run
    p.call("flow.answer", card="B1.type", value="transient")
    p.call("flow.answer", card="B4.duration", value={"value": 30, "unit": "day"})
    p.call("model.resolve")
    stopped = p.call("run.start")["result"]["folder"]
    call("run.cancel", folder=stopped)
    poll(p, stopped)
    write(os.path.join(FIXTURES, "run_list.json"), call("run.list")["result"])
    calculix(p, call)
    # the opening screen: a draft, a shipped study, a missing and an unreadable file
    broken = os.path.join(TMP, "broken.study.json")
    with open(broken, "w", encoding="utf-8") as handle:
        handle.write("{ not json")
    write(os.path.join(FIXTURES, "study_peek.json"), call("study.peek", paths=[
        os.path.join(FIXTURES, "new_study_saved.study.json"), f"{CORE}/studies/17_pressure_vessel.json",
        os.path.join(TMP, "no_such.study.json"), broken])["result"])
    call("catalog.example_scene", path=f"{CORE}/studies/05_dry_cask.json")
    write(os.path.join(FIXTURES, "example_check_calculix.json"),
          p.call("catalog.example_check", path=f"{CORE}/examples/engines/calculix_study.json")["result"])
    write(os.path.join(FIXTURES, "example_check_krusty_free_run.json"),
          call("catalog.example_check", path=f"{CORE}/examples/engines/krusty_free_run_study.json")["result"])
    p.call("study.open_copy", path=f"{CORE}/examples/engines/krusty_free_run_study.json")
    write(os.path.join(FIXTURES, "contract_krusty_free_run.json"), p.call("model.contract")["result"])
    # answer-changes-questions: a goal with two phenomena behind it
    p.call("study.new")
    p.call("geometry.add_body", shape="box", size={"x": 10, "y": 10, "z": 10})
    p.call("flow.answer", card="A3.matter:Body 1", value={"source": "library", "name": "316 stainless steel"})
    p.call("flow.answer", card="B2.quantity:new", value="wall_loss")
    write(os.path.join(FIXTURES, "wall_loss_0_resolved.flow.json"), flow_of(p.call("model.resolve")))
    write(os.path.join(FIXTURES, "wall_loss_1_corrosion.flow.json"), flow_of(
        p.call("flow.answer", card="C1.open:choice:wall_loss@Body 1", value="corrosion/parabolic")))
    write(os.path.join(FIXTURES, "wall_loss_2_none.flow.json"), flow_of(
        p.call("flow.answer", card="C1.open:choice:wall_loss@Body 1", value="none")))
    # two shipped studies, as opened
    for name in ("studies/17_pressure_vessel.json", "examples/engines/krusty_free_run_study.json",
                 "examples/engines/fuelrod_study.json"):
        response = call("study.open", path=f"{CORE}/{name}")
        write(os.path.join(FIXTURES, "shipped_" + os.path.basename(name).replace(".json", ".flow.json")),
              flow_of(response))
    p.call("study.open", path=f"{CORE}/studies/17_pressure_vessel.json")
    write(os.path.join(FIXTURES, "shipped_17_summary_couplings_derived.json"), p.call("model.summary")["result"])
    p.call("geometry.add_body", shape="box", name="Extra", size={"x": 1, "y": 1, "z": 1}, position={"x": 500})
    added = p.call("model.add_phenomenon", capability="heat")
    first.setdefault("model.add_phenomenon", (p.log[-1][0], added))
    copied = call("study.open_copy", path=f"{CORE}/studies/09_wind_farm.json")
    write(os.path.join(FIXTURES, "shipped_09_wind_farm_as_copy.flow.json"), flow_of(copied))
    # repeated parts, and the core's nesting sentences at the edit
    p.call("study.new")
    p.call("geometry.add_body", shape="box", name="Can", size={"x": 20, "y": 20, "z": 20})
    p.call("matter.set", body="Can", choice={"source": "library", "name": "Copper"})
    p.call("geometry.add_body", shape="box", name="A", size={"x": 2, "y": 2, "z": 2}, mother="Can",
           position={"x": -0.5})
    p.call("matter.set", body="A", choice={"source": "library", "name": "Copper"})
    nested = p.call("geometry.add_body", shape="box", name="B", size={"x": 2, "y": 2, "z": 2},
                    mother="Can", position={"x": 0.5})
    write(os.path.join(EXAMPLES, "geometry.add_body.said.json"), {"request": p.log[-1][0], "response": nested})
    p.call("geometry.add_body", shape="tube", name="Rod", size={"outer_diameter": 1, "length": 4},
           position={"x": 30})
    p.call("geometry.set_repeat", name="Rod",
           rule={"kind": "ring", "count": 4, "radius": 5, "axis": "z", "face_outward": True})
    write(os.path.join(FIXTURES, "scene_repeated_and_nested.json"), p.call("geometry.scene")["result"])
    missing = p.call("flow.answer", card="Z9.nothing", value=1)
    write(os.path.join(EXAMPLES, "error.no_such_card.json"), {"request": p.log[-1][0], "response": missing})
    p.close()
    for method, (request, response) in first.items():
        write(os.path.join(EXAMPLES, f"{method}.json"), {"request": request, "response": response})
    write(os.path.join(TMP, "methods_captured.json"), sorted(first))
    print("captured", len(first), "methods;", len(p.log), "exchanges")


if __name__ == "__main__":
    main()
