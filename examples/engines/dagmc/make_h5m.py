"""Roadmap stage 6b, DAGMC measured against CSG - step 2, run in WSL, in the throwaway env `dagmc6b`:

    /opt/conda/envs/dagmc6b/bin/python make_h5m.py <surface.json> <out.h5m>

One DAGMC volume, the fuel, from the surface `pin_surface.py` extracted from
the app's own mesh; grouped `mat:fuel`, so OpenMC fills it with the material
named `fuel`. Everything outside it is DAGMC's implicit complement, given the
material `water` by a group `mat:water_comp` - DAGMC's convention, written the
way cad_to_dagmc 0.14.1 writes it (a group of dimension 4 naming `<m>_comp`,
holding a volume that exists). Built with `vertices_to_h5m` 0.1.7's own steps
(fusion-energy, PyPI), which write through MOAB's pymoab; that package has no
option for the complement, so the group is added before the file is written.
"""
import json
import sys

import numpy as np
from vertices_to_h5m.core import (_define_moab_core_and_tags,
                                  add_triangles_to_moab_core,
                                  add_vertices_to_moab_core, fix_normals,
                                  prepare_moab_core)

surface = json.load(open(sys.argv[1], encoding="utf-8"))
vertices = [tuple(v) for v in surface["vertices_cm"]]
triangles = fix_normals(vertices, [np.array(surface["triangles"], dtype=np.int64)])

core, tags = _define_moab_core_and_tags()
core, surface_set, volume_set = prepare_moab_core(core, surface_id=1,
                                                  volume_id=1, tags=tags)
core, verts = add_vertices_to_moab_core(core, vertices, surface_set)
core = add_triangles_to_moab_core("fuel", surface_set, core, tags, triangles[0],
                                  verts, volume_set)
complement = core.create_meshset()
core.tag_set_data(tags["category"], complement, "Group")
core.tag_set_data(tags["name"], complement, "mat:water_comp")
core.tag_set_data(tags["geom_dimension"], complement, 4)
core.add_entity(complement, volume_set)
every = core.get_entities_by_handle(0)
file_set = core.create_meshset()
core.add_entities(file_set, every)
core.write_file(sys.argv[2])
flipped = int(np.sum(np.any(np.array(triangles[0]) != np.array(surface["triangles"]),
                            axis=1)))
print(f"{sys.argv[2]}: {len(vertices)} vertices, {len(triangles[0])} triangles "
      f"({flipped} re-wound by trimesh), groups mat:fuel and mat:water_comp")
