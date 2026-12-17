"""The child side of part.export's STEP file (mpcad_main.py): the recipe brought in and written through the core's
own functions (g4cad.bring_in, g4cad.measured, g4cad.write_part), and what OpenCASCADE measured of the solid
before writing said in the result file. The service checks the file and puts it in place (partsteps.export_done).

Nothing else of the service is loaded here: only the core's g4cad, from the folder the job names.
"""

import json
import sys


def main(argv):
    if len(argv) != 1:
        print("usage: mpcad_main.py <job.json>", file=sys.stderr)
        return 2
    with open(argv[0], encoding="utf-8") as stream:
        job = json.load(stream)
    if job["core"] not in sys.path:
        sys.path.insert(0, job["core"])
    try:
        import g4cad
    except ImportError as error:
        return _said(job, {"error": f"the core's g4cad could not be loaded from {job['core']}: {error}"}, 1)
    try:
        made = write(g4cad, job["params"], job["out"])
    except g4cad.CadError as error:
        return _said(job, {"error": str(error)}, 1)
    return _said(job, {"made": made}, 0)


def write(g4cad, params, out):
    gmsh = g4cad._gmsh()
    g4cad.start_gmsh(gmsh)
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.model.add("export")
        solids = g4cad.bring_in(gmsh, params, "Part")
        if len(solids) != 1:
            raise g4cad.CadError(f"Part: the steps make {len(solids)} solids; one part is one solid")
        made = g4cad.measured(gmsh, solids[0])
        g4cad.write_part(gmsh, out)
    finally:
        gmsh.finalize()
    return made


def _said(job, result, code):
    with open(job["result"], "w", encoding="utf-8") as stream:
        json.dump(result, stream)
    return code
