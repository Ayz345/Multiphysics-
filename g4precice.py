"""
g4precice.py - the Linux side of g4mapping: preCICE between two meshes.

    python g4precice.py version
    python g4precice.py serve             driven by g4mapping, one line a time
    python g4precice.py target <folder>   started by `serve`

preCICE couples participants, and here a participant has to be a process: two
in one Python process hang in their first exchange (measured, and recorded in
ENGINE_INTEGRATIONS.md, *preCICE, and why it does the mapping*). So `serve` is the source participant and starts the target
as a child of its own. Each line on stdin is one exchange and its answer is one
line on stdout, which carries nothing else; preCICE's log goes to a file in the
service's folder.

The coupling scheme is the simplest there is - serial-explicit, one time window
per exchange - because the clock belongs to the app. preCICE is used for its
mappings and for nothing else: no acceleration, no time interpolation, no
coupling iterations. Those are the orchestrator's, and two owners of one clock
would be the kind of disagreement stage 3 exists to stop.

Runs under the `precice` conda environment's Python, which has NumPy. Nothing
in the app imports this module.
"""

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

MAPPINGS = {
    "nearest-neighbor":
        '<mapping:nearest-neighbor direction="read" from="SourceMesh" '
        'to="TargetMesh" constraint="{c}"/>',
    "linear-cell-interpolation":
        '<mapping:linear-cell-interpolation direction="read" from="SourceMesh" '
        'to="TargetMesh" constraint="{c}"/>',
    # A partition of unity with thin-plate splines: no support radius, so
    # nothing here is tuned to one mesh's spacing and quietly wrong on another.
    # The cluster settings are stated because preCICE's defaults failed on
    # the 12,288-point source and 13,616-vertex pellet: a rim vertex outside
    # every cluster stops the mapping. These are the ones measured to work.
    "rbf":
        '<mapping:rbf-pum-direct direction="read" from="SourceMesh" '
        'to="TargetMesh" constraint="{c}" vertices-per-cluster="60" '
        'relative-overlap="0.15" project-to-input="true">'
        '<basis-function:thin-plate-splines/></mapping:rbf-pum-direct>',
}


def configuration(folder, method, constraint, components):
    data = [f"D{i}" for i in range(components)]
    declared = "\n  ".join(f'<data:scalar name="{d}"/>' for d in data)
    used = "".join(f'<use-data name="{d}"/>' for d in data)
    written = "".join(f'<write-data name="{d}" mesh="SourceMesh"/>' for d in data)
    read = "".join(f'<read-data name="{d}" mesh="TargetMesh"/>' for d in data)
    exchanged = "\n    ".join(
        f'<exchange data="{d}" mesh="SourceMesh" from="Source" to="Target"/>'
        for d in data)
    # Profiling off: preCICE 3 otherwise writes a `precice-profiling` folder
    # into whatever directory the service was started from, which is the
    # app's own.
    return f"""<?xml version="1.0" encoding="UTF-8" ?>
<precice-configuration>
  <log>
    <sink type="file" output="{folder}/precice.log" filter="%Severity% > debug" enabled="true"/>
  </log>
  <profiling mode="off"/>
  {declared}
  <mesh name="SourceMesh" dimensions="3">{used}</mesh>
  <mesh name="TargetMesh" dimensions="3">{used}</mesh>
  <participant name="Source">
    <provide-mesh name="SourceMesh"/>
    {written}
  </participant>
  <participant name="Target">
    <provide-mesh name="TargetMesh"/>
    <receive-mesh name="SourceMesh" from="Source"/>
    {read}
    {MAPPINGS[method].format(c=constraint)}
  </participant>
  <m2n:sockets acceptor="Source" connector="Target" exchange-directory="{folder}"/>
  <coupling-scheme:serial-explicit>
    <participants first="Source" second="Target"/>
    <max-time-windows value="1000000000"/>
    <time-window-size value="1.0"/>
    {exchanged}
  </coupling-scheme:serial-explicit>
</precice-configuration>
"""


def say(message):
    sys.stdout.write(json.dumps(message) + "\n")
    sys.stdout.flush()


def connect(participant, mesh, ids, described):
    """Give preCICE the cells, where there are cells it can use."""
    import numpy as np
    cells = described.get("cells")
    if not cells:
        return
    corners = ids[np.asarray(cells, dtype=int)]
    if described.get("cell_type") == "tetra":
        participant.set_mesh_tetrahedra(mesh, corners)
    elif described.get("cell_type") == "triangle":
        participant.set_mesh_triangles(mesh, corners)


def version():
    import precice
    text = precice.get_version_information()
    if isinstance(text, bytes):
        text = text.decode("utf-8", "replace")
    print("preCICE " + text.split(";")[0])


def serve():
    header = json.loads(sys.stdin.readline())
    import numpy as np
    import precice
    folder = Path(tempfile.mkdtemp(prefix="g4precice_"))
    # Whatever either participant leaves behind lands here, and not in the
    # directory the app happened to be started from.
    os.chdir(folder)
    components = int(header["components"])
    config = folder / "precice-config.xml"
    config.write_text(configuration(folder, header["method"],
                                    header["constraint"], components))
    target = dict(header["target"], components=components)
    (folder / "target.json").write_text(json.dumps(target))
    child = subprocess.Popen(
        [sys.executable, os.path.abspath(__file__), "target", str(folder)],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=open(folder / "target.err", "w"))
    started = time.perf_counter()
    try:
        source = precice.Participant("Source", str(config), 0, 1)
        points = np.asarray(header["source"]["points"], dtype=float).reshape(-1, 3)
        ids = source.set_mesh_vertices("SourceMesh", points)
        connect(source, "SourceMesh", ids, header["source"])
        source.initialize()
    except Exception as error:
        child.kill()
        say({"error": f"{type(error).__name__}: {error}"})
        return 1
    say({"ready": True, "seconds": time.perf_counter() - started,
         "folder": str(folder)})
    for line in sys.stdin:
        if not line.strip():
            continue
        message = json.loads(line)
        if message.get("close"):
            break
        try:
            dt = source.get_max_time_step_size()
            for index, column in enumerate(message["values"]):
                source.write_data("SourceMesh", f"D{index}", ids,
                                  np.asarray(column, dtype=float))
            source.advance(dt)
            answer = child.stdout.readline()
            if not answer:
                raise RuntimeError(
                    "the target participant stopped: " +
                    (folder / "target.err").read_text()[-800:])
            sys.stdout.write(answer.decode("utf-8"))
            sys.stdout.flush()
        except Exception as error:
            say({"error": f"{type(error).__name__}: {error}"})
            break
    child.kill()
    sys.stdout.flush()
    # preCICE's finalize would wait for a partner that has just been stopped,
    # and a mapping holds no state worth finishing cleanly.
    os._exit(0)


def target(folder):
    import numpy as np
    import precice
    folder = Path(folder)
    described = json.loads((folder / "target.json").read_text())
    components = int(described["components"])
    participant = precice.Participant("Target", str(folder / "precice-config.xml"),
                                      0, 1)
    points = np.asarray(described["points"], dtype=float).reshape(-1, 3)
    ids = participant.set_mesh_vertices("TargetMesh", points)
    connect(participant, "TargetMesh", ids, described)
    participant.initialize()
    while participant.is_coupling_ongoing():
        dt = participant.get_max_time_step_size()
        columns = [participant.read_data("TargetMesh", f"D{i}", ids, dt).tolist()
                   for i in range(components)]
        sys.stdout.write(json.dumps({"values": columns}) + "\n")
        sys.stdout.flush()
        participant.advance(dt)


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "version":
        version()
    elif mode == "serve":
        sys.exit(serve())
    elif mode == "target":
        target(sys.argv[2])
    else:
        sys.exit("usage: g4precice.py version | serve | target <folder>")
