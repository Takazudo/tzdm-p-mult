# Shared hardware

| Path | Purpose |
| --- | --- |
| `gen/spec.py` | Parts, groups and nets: the only circuit source |
| `gen/generate.py` | Writes `mult4.kicad_sch` and both variant schematics (`--check` compares) |
| `gen/library.py` | Jack symbol, footprint and WRL (`--check` compares with the receipt; `--central PATH` rebuilds from a tzdm-central checkout) |
| `gen/verify.py` | ERC and netlist rules for both variants (`--mutate` proves that faults are rejected) |
| `gen/board_tools.py` | Board building: jacks, tracks, ground pour, silk, panel holes, stable save, DRC |
| `panel/` | Panel generator, an unchanged copy from [tzdm-central](https://github.com/Takazudo/tzdm-central/tree/main/panels). `python3 hardware/shared/panel/sync.py --check` compares it. Change it in central, not here |
| `gen/exports.py` | Review Gerbers, BOM, placement file, assembly drawing, layer SVG, render |
| `gen/model_geometry.py` | Jack shapes from the manufacturer drawing, clearance helpers, assembly GLB, CAD receipt |
| `test/test_tools.py` | End-to-end trial of the tools on throwaway boards; also the shortest usage example |

Run with KiCad 10.0.9, `/usr/bin/python3` (for `pcbnew`), numpy 2.5.3 and trimesh 5.2.6.

Frame: front view, millimetres, X right, Y down. Board files are shifted by `board_tools.ORIGIN` (100, 100).
A jack at rotation 0 has its origin on the barrel axis, the sleeve pad above it and the tip pad below.

## Holds

The jack holes come from the maker's drawing; no real jack has been tried in them. The footprint is a copy of the
central one: change it in [tzdm-central](https://github.com/Takazudo/tzdm-central/tree/main/catalog), not here.
