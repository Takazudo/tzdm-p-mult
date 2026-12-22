# tzdm-p-mult-1u

Intellijel 1U passive multiple: one group of four connected jacks (J1–J4). Planned width 5HP. Digital work on physical hold.

- `cad/tzdm-p-mult-1u.kicad_sch` and `.kicad_pro` are generated. Edit `hardware/shared/gen/spec.py` and run `python3 hardware/shared/gen/generate.py`.
- `cad/layout.py` will be the single source of the board and panel geometry. Not written yet.
- `test/check.sh` (needs KiCad) and `test/offline.sh` (Python 3 standard library only) are run by `verification/kicad.sh` and `verification/validate.sh` when they exist.

See [shared hardware](../shared/README.md) for the board tools.
