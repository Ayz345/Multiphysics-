# Optional local solver binaries

CalculiX 2.23 Windows package downloaded from the developer's official link:
[calculix_2.23_4win.zip](https://dhondt.de/calculix_2.23_4win.zip).
Only `ccx_static.exe` and its supplied `README_Install` were extracted. The
original archive is retained. No system PATH or global installation was changed.

SHA-256, measured after download (local reproducibility hashes, not a publisher signature):

- Archive: `87FC4E1721DF37370EC67D0A244BB14F9BF804B0A95DF49E2AE7369D30EC72E8`
- `ccx_static.exe`: `E18360EB32A5CD48F91A212C57069212CD8E27D2F798A599A78106BD0B3ECC1F`

Source and licensing are available from the [project site](https://dhondt.de/)
and the archive's README links. Preserve applicable GPL licensing and
corresponding-source requirements if redistributing the binaries.

Local test: `tests/check_calculix_integration.py`, two elastic/thermal cube cases.
