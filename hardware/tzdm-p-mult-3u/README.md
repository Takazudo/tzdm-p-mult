# tzdm-p-mult-3u

Eurorack 3U, 2HP passive multiple: two separate groups of four connected jacks, A (J1–J4) and B (J5–J8). Digital work on physical hold.

- `cad/layout.py` is the only source of the board and panel geometry. After a change, run `/usr/bin/python3 cad/build.py` (KiCad 10.0.9, trimesh) and `python3 cad/width_study.py`, then commit every file they write. `--renders DIR` also writes pictures to look at.
- `cad/panel.py` holds the names on the panel and the signal path of its lines. Positions come from `layout.py`, the look from `hardware/shared/panel/`.
- `cad/tzdm-p-mult-3u.kicad_sch` and `.kicad_pro` come from `hardware/shared/gen/`.
- `cad/fab/` holds Gerbers, drill files, the parts list and the placement file for review only. `cad/assembly/` holds the 3D model.
- `test/check.sh` (needs KiCad) covers the rebuild, design rules, nets and copper isolation. `test/offline.sh` (Python standard library) covers the mechanical fit. Both include failing mutations.

See the [3U page](../../doc/src/content/docs/project/tzdm-p-mult-3u/index.mdx) for results and holds, and [shared hardware](../shared/README.md) for the board tools.
