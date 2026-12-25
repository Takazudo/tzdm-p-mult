#!/usr/bin/env python3
"""Drawing-derived HYCW-PJ301CM-146B geometry: placed features for fit checks, the KiCad WRL and the assembly GLB.

    python3 model_geometry.py --receipt [--check]   # circuit/cad-receipts/geom-hycw-pj301cm-146b.receipt.json

Features live in the footprint frame (x right, y down, origin on the barrel axis; h = height above the board's
front face, h < 0 goes through the board). Fidelity labels:
  derived   parametric from a dimension on the manufacturer drawing
  envelope  a labelled bounding volume or project trial size
Nothing here is vendor CAD or fit proof. Importable with plain python3; write_glb() needs KiCad's python + trimesh.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import spec  # noqa: E402
from core import child, children, parse  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
FOOTPRINT_FILE = ROOT / f'hardware/shared/lib/{spec.LIB}.pretty/{spec.FOOTPRINT}.kicad_mod'
RECEIPT = ROOT / 'circuit/cad-receipts/geom-hycw-pj301cm-146b.receipt.json'
DRAWING = {'source_id': 'src-hycw-pj301cm-146b-drawing', 'document': 'HOAUC drawing HYC-2610161150, PJ-301CM (LCSC mirror)',
           'sha256': '11dd26fcf8772144fb2e8bfc59a616cdcbe0c14c4f26210f0fd56e4a5efd9532',
           'locator': 'PDF index 0, SHEET NO. 1 OF 1: side view, front views, bottom view, board openings, nut'}

# name: (mm, status, locator). 'trial' values have no supplier source.
PARAMS = {
    'body_w': (9.0, 'dimensioned', 'front view, 9.00 +/-0.15'),
    'axis_to_tip_side': (5.7, 'dimensioned', 'front views, 10.50 +/-0.20 less 4.80'),
    'axis_to_sleeve_side': (4.8, 'dimensioned', 'front view with the step, 4.80 from the axis to the body edge on the sleeve side'),
    'body_depth': (9.0, 'dimensioned', 'side view, 9.00 +/-0.15'),
    'collar_h': (1.0, 'dimensioned', 'bottom view, 10.00 +/-0.15 less 9.00: a step in front of the body; the panel lies on it'),
    'step_w': (7.9, 'dimensioned', 'front view with the step, 7.90 +/-0.15'),
    'step_l': (6.2, 'dimensioned', 'front view with the step, 6.20 +/-0.15 along the terminals'),
    'bushing_h': (5.6, 'dimensioned', 'side view, 5.60 +/-0.15 from the body to the end of the thread'),
    'thread_d': (6.0, 'dimensioned', 'side view, thread dia 6.00'),
    'terminal_len': (3.3, 'dimensioned', 'side view, 12.30 +/-0.20 less 9.00 behind the body'),
    'sleeve_tab_w': (0.8, 'dimensioned', 'rear view, sleeve terminal 0.80 wide'),
    'sleeve_tab_out': (1.6, 'dimensioned', 'side view: middle of the sleeve terminal 8.00 + 2.75 - 4.50 from the axis, half of its 0.30, less 4.80'),
    'tolerance': (0.15, 'dimensioned', 'side and front views, +/-0.15 on width and depth; +/-0.20 on 10.50'),
    'washer_d': (9.0, 'dimensioned', 'seller table: outer 8.91 to 8.96, inner 6.03 to 6.15; chosen by the owner, https://ja.aliexpress.com/item/32918722399.html, 6x9x0.5'),
    'washer_h': (0.5, 'dimensioned', 'seller table, 0.45 to 0.5'),
    'nut_h': (1.9, 'dimensioned', 'nut figure, 1.90'),
    'nut_d': (8.0, 'dimensioned', 'nut figure, dia 8.00'),
}
P = {k: v[0] for k, v in PARAMS.items()}
BODY = ('rect', -P['body_w'] / 2, -P['axis_to_sleeve_side'], P['body_w'] / 2, P['axis_to_tip_side'])
FRONT_Z = P['body_depth'] + P['collar_h']   # the panel lies on the step of the jacks, which is too wide for the panel hole


def pads() -> dict[str, dict]:
    """Library pads in the footprint frame: {name: {at, size, drill}}."""
    out = {}
    for pad in children(parse(FOOTPRINT_FILE.read_text()), 'pad'):
        at, size, drill = (child(pad, k) for k in ('at', 'size', 'drill'))
        out[pad[1]] = dict(shape=pad[3], at=(float(at[1]), float(at[2])), size=(float(size[1]), float(size[2])), drill=float(drill[1]))
    return out


def jack_shell() -> list[dict]:
    """Drawing-derived features, which do not depend on the footprint."""
    d, w = P['body_depth'], P['sleeve_tab_w'] / 2
    return [dict(name='body', shape=BODY, h=(0.0, d), fid='derived'),
            dict(name='collar', shape=('rect', -P['step_w'] / 2, -P['step_l'] / 2, P['step_w'] / 2, P['step_l'] / 2), h=(d, d + P['collar_h']), fid='derived'),
            dict(name='thread', shape=('circle', 0.0, 0.0, P['thread_d']), h=(d + P['collar_h'], d + P['bushing_h']), fid='derived'),
            # The drawing dimensions the tab at the body face only; its bend toward the board is not dimensioned.
            dict(name='sleeve-tab', shape=('rect', -w, BODY[2] - P['sleeve_tab_out'], w, BODY[2]), h=(0.0, P['sleeve_tab_out']), fid='derived')]


def features() -> list[dict]:
    """The jack itself, without panel hardware."""
    out = jack_shell()
    for name, pad in sorted(pads().items()):
        # Terminal sections are unproven. A terminal that fits cannot be larger than its hole, so the envelope is the drill.
        out.append(dict(name=f'terminal-{name}', shape=('circle', *pad['at'], pad['drill']),
                        h=(-P['terminal_len'], 0.0), fid='envelope'))
    return out


def hardware(panel_t: float) -> list[dict]:
    """Trial washer and nut in front of a panel of the given thickness that lies on the step of the jack."""
    h0 = FRONT_Z + panel_t
    ring = lambda d: ('circle', 0.0, 0.0, d)
    return [dict(name='washer', shape=ring(P['washer_d']), h=(h0, h0 + P['washer_h']), fid='envelope'),
            dict(name='nut', shape=ring(P['nut_d']), h=(h0 + P['washer_h'], h0 + P['washer_h'] + P['nut_h']), fid='envelope')]


def pad_shape(name: str):
    """Copper outline of a pad in the footprint frame, for clearance checks and drawings."""
    pad = pads()[name]
    (x, y), (sx, sy) = pad['at'], pad['size']
    if pad['shape'] == 'circle':
        return ('circle', x, y, sx)
    return ('rect', x - sx / 2, y - sy / 2, x + sx / 2, y + sy / 2)  # exact for rect pads, conservative for others


# --- placement and planar clearance ---------------------------------------------------------------------------

def place(shape, x: float, y: float, rot: float):
    """Footprint-frame shape to board coordinates for a front-side jack (KiCad rotation, multiples of 90)."""
    a = math.radians(rot)
    c, s = round(math.cos(a)), round(math.sin(a))
    point = lambda px, py: (x + px * c + py * s, y - px * s + py * c)
    if shape[0] == 'circle':
        return ('circle', *point(shape[1], shape[2]), shape[3])
    (ax, ay), (bx, by) = point(shape[1], shape[2]), point(shape[3], shape[4])
    return ('rect', min(ax, bx), min(ay, by), max(ax, bx), max(ay, by))


def grow(shape, by: float):
    if shape[0] == 'circle':
        return (*shape[:3], shape[3] + 2 * by)
    return ('rect', shape[1] - by, shape[2] - by, shape[3] + by, shape[4] + by)


def clearance(a, b) -> float:
    """Signed planar gap of two shapes; negative means overlap."""
    if a[0] == b[0] == 'circle':
        return math.hypot(a[1] - b[1], a[2] - b[2]) - (a[3] + b[3]) / 2
    if a[0] == 'circle':
        a, b = b, a
    r = b[3] / 2 if b[0] == 'circle' else 0.0
    box = (b[1], b[2], b[1], b[2]) if b[0] == 'circle' else b[1:]
    dx, dy = max(a[1] - box[2], box[0] - a[3]), max(a[2] - box[3], box[1] - a[4])
    return (math.hypot(max(dx, 0.0), max(dy, 0.0)) if max(dx, dy) > 0 else max(dx, dy)) - r


# --- meshes ---------------------------------------------------------------------------------------------------

COLOURS = {'body': (52, 52, 56), 'collar': (188, 190, 194), 'thread': (188, 190, 194), 'sleeve-tab': (188, 190, 194),
           'washer': (150, 152, 156), 'nut': (150, 152, 156)}
TERMINAL = (214, 168, 96)


def polygon(shape, sections=48):
    if shape[0] == 'rect':
        _, x0, y0, x1, y1 = shape
        return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    _, x, y, d = shape
    return [(x + d / 2 * math.cos(2 * math.pi * i / sections), y + d / 2 * math.sin(2 * math.pi * i / sections)) for i in range(sections)]


def prism_faces(n: int):
    """Triangles of an n-gon prism whose vertices are the bottom ring then the top ring, for a ring that runs
    clockwise seen from above (+h) in an x-right, y-down frame."""
    out = []
    for i in range(n):
        j = (i + 1) % n
        out += [(i, n + j, j), (i, n + i, n + j)]
    for i in range(1, n - 1):
        out += [(0, i, i + 1), (n, n + i + 1, n + i)]
    return out


def wrl() -> str:
    """KiCad VRML model (0.1 inch units, x right, y up, z out of the board) of the jack body, bushing and tab."""
    k, out = 1 / 2.54, ['#VRML V2.0 utf8', '# Generated by hardware/shared/gen/model_geometry.py from the manufacturer drawing; not vendor CAD']
    for f in jack_shell():
        ring = polygon(f['shape'])
        points = [(x * k, -y * k, h * k) for h in f['h'] for x, y in ring]
        rgb = ' '.join(f'{c / 255:.3f}' for c in COLOURS[f['name']])
        # The y flip turns the winding inside out, so swap two corners of every triangle.
        faces = ', '.join(f'{a}, {c}, {b}, -1' for a, b, c in prism_faces(len(ring)))
        out.append(f'Shape {{ appearance Appearance {{ material Material {{ diffuseColor {rgb} }} }}\n geometry IndexedFaceSet {{ solid FALSE\n'
                   f'  coord Coordinate {{ point [ {", ".join(" ".join(f"{v:.5f}" for v in p) for p in points)} ] }}\n'
                   f'  coordIndex [ {faces} ] }} }}')
    return '\n'.join(out) + '\n'


def write_glb(board: Path, panel: list | Path, out: Path, jacks: dict[str, tuple[float, float, float]], board_t: float,
              panel_t: float, limit=5_000_000, nuts: dict[str, tuple] | None = None) -> None:
    """Board, panel, jacks and trial hardware in one GLB. jacks: {ref: (x, y, rotation)} in KiCad board coordinates;
    board and panel files must share those coordinates. Frame: metres, x right, y out of the board front, z = KiCad y.
    Part nodes are named REF~feature~group~fidelity.

    panel: meshes in this frame, or the file of a bare panel. nuts: colours of the dress nuts by reference."""
    import numpy as np
    import trimesh
    scene = trimesh.Scene()
    front = FRONT_Z
    with tempfile.TemporaryDirectory() as d:
        for name, pcb, lift in (('board', board, 0.0), ('panel', panel, board_t + front)):
            if isinstance(pcb, list):        # metal and print of the finished panel, from hardware/shared/panel
                for mesh in pcb:
                    scene.add_geometry(mesh, geom_name=name)
                continue
            glb = Path(d) / f'{name}.glb'
            subprocess.run(['kicad-cli', 'pcb', 'export', 'glb', '-f', '--no-components', '--include-pads', '--include-soldermask',
                            '--include-silkscreen', '-o', str(glb), str(pcb)], check=True, capture_output=True)
            for mesh in trimesh.load(str(glb), force='scene').dump():
                mesh.apply_translation([0, lift / 1000, 0])
                scene.add_geometry(mesh, geom_name=name)
    for ref, (x, y, rot) in sorted(jacks.items()):
        for f, group in [(f, 'front') for f in features()] + [(f, 'hardware') for f in hardware(panel_t)]:
            ring = polygon(place(f['shape'], x, y, rot))
            v = np.array([(px, board_t + h, py) for h in f['h'] for px, py in ring]) / 1000
            mesh = trimesh.Trimesh(vertices=v, faces=np.array(prism_faces(len(ring))), process=False)
            mesh.visual.vertex_colors = np.tile((*(((nuts or {}).get(ref) if f['name'] == 'nut' else None) or COLOURS.get(f['name'], TERMINAL)), 255), (len(v), 1))
            name = f'{ref}~{f["name"]}~{group}~{f["fid"]}'
            scene.add_geometry(mesh, geom_name=name, node_name=name)
    data = scene.export(file_type='glb')
    data = re.sub(rb'"generated_at":"[^"]*"', lambda m: re.sub(rb'\d', b'0', m[0]), data)
    if len(data) >= limit:
        raise SystemExit(f'{out}: {len(data)} bytes, over the {limit} limit')
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)


# --- receipt --------------------------------------------------------------------------------------------------

def receipt() -> dict:
    canon = json.dumps(features(), sort_keys=True)
    digest = lambda b: hashlib.sha256(b).hexdigest()
    lib = f'hardware/shared/lib/{spec.LIB}'
    footprint, model = f'{lib}.pretty/{spec.FOOTPRINT}.kicad_mod', f'{lib}.3dshapes/{spec.FOOTPRINT}.wrl'
    trial = [k for k, v in PARAMS.items() if v[1] == 'trial']
    return {
        'receipt_version': 1,
        'identity': {'asset_id': 'geom-hycw-pj301cm-146b', 'record_id': 'rec-hycw-pj301cm-146b', 'manufacturer': 'HOAUC', 'mpn': 'HYCW-PJ301CM-146B',
                     'package': spec.FOOTPRINT, 'variant_notes': 'Parametric geometry for fit checks and views; not vendor CAD'},
        'acquisition': {'provider': 'project-generated (hardware/shared/gen/model_geometry.py)', 'library_release_tag': None,
                        'source_url': None, 'acquired_on': None, 'original_filenames': [], 'sha256': {}},
        'representation': {'files': [model], 'formats': ['wrl', 'features written into the variant assembly GLBs'],
                           'units': 'mm (footprint frame: x right, y down, origin on the barrel axis); WRL in KiCad 0.1 inch units',
                           'original_paths': []},
        'fidelity': {'class': 'derived',
                     'reason': 'Primitives from the dimensions under derivation.parameters. Features marked envelope are labelled '
                               f'bounding volumes. Trial parameters without a supplier source: {", ".join(trial)}.',
                     'evidence': [f"{DRAWING['document']}: {DRAWING['locator']}"]},
        'derivation': {'derived': True,
                       'input_sha256': {DRAWING['source_id']: DRAWING['sha256'], footprint: digest((ROOT / footprint).read_bytes())},
                       'tool': 'hardware/shared/gen/model_geometry.py', 'tool_version': 'committed with this receipt',
                       'parameters': {k: {'value': v[0], 'status': v[1], 'locator': v[2]} for k, v in PARAMS.items()},
                       'output_sha256': {model: digest(wrl().encode()), 'features (canonical JSON)': digest(canon.encode())}},
        'cad_use': {'symbol': None, 'footprint': f'{spec.LIB}:{spec.FOOTPRINT}',
                    'model_path': f'${{KIPRJMOD}}/../../shared/lib/{spec.LIB}.3dshapes/{spec.FOOTPRINT}.wrl',
                    'transform': {'offset': ['0', '0', '0'], 'rotation': ['0', '0', '0'], 'scale': ['1', '1', '1']},
                    'seating_plane': 'h = 0 is the board front face; the panel lies on the step of the body at 10.0'},
        'checks': {'performed': ['drawing dimensions against the parameters', 'pad positions against the drawing'],
                   'remaining_physical_checks': ['terminal fit in the drilled holes', 'panel stack, nut, washer and panel hole',
                                                 'sleeve tab bend']},
        'publication': {'preview_selected': False, 'download_published': False,
                        'permitted_scope': 'project-authored geometry; no vendor file copied'},
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--receipt', action='store_true', required=True)
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args()
    text = json.dumps(receipt(), indent=2) + '\n'
    if a.check:
        ok = RECEIPT.exists() and RECEIPT.read_text() == text
        print('PASS geometry receipt is current' if ok else 'FAIL geometry receipt is stale')
        return 0 if ok else 1
    RECEIPT.write_text(text)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
