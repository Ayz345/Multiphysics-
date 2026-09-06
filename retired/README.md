# Parked code

Nothing in this folder is imported by the app. It is kept because it works and
is expected back, not because it is dead.

| File | What it is | Why it is here |
|---|---|---|
| `g4spatialpage_sim_pages.py` | The **Process**, **Run** and **Results** pages of the System workspace, as a mixin | That half of the workspace is unfinished. The machinery under it still works and is still tested - only the user interface was removed. Instructions for putting it back are at the top of the file. |
| `g4syspage.py` | The original block-diagram workspace | Replaced by the spatial model. Kept for the parts of its layout worth reusing. |
| `g4examples.py` | Worked scenarios for the block canvas | They reference block types the canvas exposed; they would need rewriting as spatial models. |

The engine these drove is live and untouched: `g4system`, `g4blocks`,
`g4physics`, `g4regions`, `g4field`, `g4live`.
