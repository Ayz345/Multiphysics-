"""
Reviewer's probe for side track S's merge, round 2 (6a911ac): does the review
step's "Geant4 fires <particle>" name what the engine fires?

    python tests/repro_trackS_review2.py

Prints, never asserts. No window is shown: the program window is built
withdrawn, and the probe never runs a mainloop. See problems_trackS_review2.md.
"""
import os
import sys
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.chdir(ROOT)
for kind in ("showerror", "showinfo", "showwarning"):
    patch(f"tkinter.messagebox.{kind}").start()
patch("tkinter.Tk.mainloop", side_effect=RuntimeError("no mainloop in a probe")).start()

import g4compile  # noqa: E402
import g4live  # noqa: E402
import g4study  # noqa: E402
import multiphysics  # noqa: E402

app = multiphysics.MultiphysicsApp()
app.withdraw()
flow = app.interview


def case(label, beam=None, use_params=None, source="e-"):
    flow.spec().beam["particle"] = beam or ""
    app.config_data["source"]["particle"] = source
    flow.study.engine_uses = [g4study.EngineUse("geant4", "per_step", params=dict(use_params or {}))]
    flow._plan = None
    line = flow._geant4_line() if hasattr(flow, "_geant4_line") else "(no _geant4_line)"
    plan = flow.plan(rebuild=True)
    use = flow.study.engine_uses[0]
    adapter, problem = g4compile._adapter_for(use, flow.spec(), plan.runtime_config)
    if problem:
        print(f"{label}: line={line!r}  adapter refused: {problem}")
        return
    adapter.prepare()
    block = adapter._block
    param = (block.p("particle") or "").strip()
    fired = param or block._transport_config().get("source", {}).get("particle", "")
    live = g4live.Geant4Live("geant4_live", dict(use.params))
    live.runtime_config = plan.runtime_config
    try:
        live.configure()
        live_fired = (live.p("particle") or "").strip() or live._config.get("source", {}).get("particle")
    except Exception as e:  # a refusal is an outcome
        live_fired = f"RAISED {type(e).__name__}: {e}"
    flag = "" if line.startswith(f"Geant4 fires {fired},") else "   <-- the line and the engine differ"
    print(f"{label}:\n    line: {line!r}\n    g4field fires {fired!r} (block param {param!r}); "
          f"g4live would fire {live_fired!r}{flag}")


try:
    case("A nothing stated, source e-")
    case("B source neutron (the settings dialog's door)", source="neutron")
    case("C the model's beam states proton, no engine use states one", beam="proton", source="neutron")
    case("D an engine use states proton", use_params={"particle": "proton"}, source="neutron")
    case("E the beam states alpha, an engine use proton", beam="alpha", use_params={"particle": "proton"})
    src = open(os.path.join(ROOT, "g4compile.py"), encoding="utf-8").read()
    print("g4compile builds the model's beam (SystemSpec.build / beam):",
          ".build(" in src or "beam" in src)
finally:
    app.destroy()
