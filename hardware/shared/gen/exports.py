"""Review exports with stable bytes, shared by both variants (KiCad's python + kicad-cli)."""
from __future__ import annotations

import csv
import hashlib
import io
from pathlib import Path
import re
import shutil
import sys

import pcbnew

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import model_geometry as G  # noqa: E402
import spec  # noqa: E402
from board_tools import kicad  # noqa: E402

GERBER_LAYERS = 'F.Cu,B.Cu,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts'


def sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def gerbers(pcb: Path, out: Path) -> list[str]:
    """Gerber and Excellon files for review only."""
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    kicad('pcb', 'export', 'gerbers', '--no-x2', '--subtract-soldermask', '-l', GERBER_LAYERS, '-o', out, pcb)
    kicad('pcb', 'export', 'drill', '--excellon-separate-th', '--excellon-units', 'mm', '-o', f'{out}/', pcb)
    for f in sorted(out.iterdir()):
        t = re.sub(r'^.*TF\.CreationDate.*\n', '', f.read_text(), flags=re.M)
        t = re.sub(r'^(; DRILL file .*?) date \S+', r'\1', t, flags=re.M)
        t = re.sub(r'^(G04 Created by KiCad.*?) date [^*]*', r'\1', t, flags=re.M)
        t = re.sub(r'"CreationDate": "[^"]*"', '"CreationDate": ""', t)
        f.write_text(t)
    return sorted(f.name for f in out.iterdir())


def layer_svg(pcb: Path, out: Path, layers: str, mirror: bool = False) -> None:
    kicad('pcb', 'export', 'svg', '--black-and-white', '--mode-single', '--page-size-mode', '2', '--exclude-drawing-sheet',
          '--drill-shape-opt', '2', '-l', layers, *(['--mirror'] if mirror else []), '-o', out, pcb)
    out.write_text(re.sub(r' date [0-9T:-]+ ', ' ', out.read_text()))


def render(pcb: Path, out: Path, side: str, width: int, height: int) -> None:
    """KiCad 3D render. Not byte-stable: look at it, do not compare it."""
    kicad('pcb', 'render', '--side', side, '--quality', 'basic', '--background', 'opaque', '-w', width, '-h', height, '-o', out, pcb)


def jacks(pcb: Path) -> dict[str, dict]:
    """Placed jacks from the board file, checked against the library pads and the placement transform."""
    lib, out = G.pads(), {}
    for fp in pcbnew.LoadBoard(str(pcb)).GetFootprints():
        x, y, rot = fp.GetPosition().x / 1e6, fp.GetPosition().y / 1e6, fp.GetOrientationDegrees()
        if fp.GetFPID().GetLibItemName().wx_str() != spec.FOOTPRINT or fp.IsFlipped():
            raise SystemExit(f'{pcb.name}: {fp.GetReference()} is not a front-side jack')
        nets = {}
        for pad in fp.Pads():
            want = G.place(('circle', *lib[pad.GetNumber()]['at'], 0), x, y, rot)
            have = (pad.GetPosition().x / 1e6, pad.GetPosition().y / 1e6)
            if max(abs(have[0] - want[1]), abs(have[1] - want[2])) > 1e-3:
                raise SystemExit(f'{pcb.name}: {fp.GetReference()} pad {pad.GetNumber()} is at {have}, transform gives {want[1:3]}')
            nets[pad.GetNumber()] = pad.GetNetname()
        out[fp.GetReference()] = dict(x=x, y=y, rot=rot, nets=nets)
    return dict(sorted(out.items()))


def bom(pcb: Path, out: Path) -> None:
    refs = list(jacks(pcb))
    part = spec.parts()[0]
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator='\n')
    writer.writerow(['Designator', 'Quantity', 'Manufacturer', 'MPN', 'Footprint', 'LCSC'])
    writer.writerow([','.join(refs), len(refs), part.attributes['Manufacturer'], part.attributes['MPN'], spec.FOOTPRINT,
                     part.attributes['LCSC']])
    out.write_text(buffer.getvalue())


def assembly_drawing(pcb: Path, out: Path, title: str, scale: float = 6.0) -> None:
    """SVG with the front view and the mirrored rear (solder side) view: outline, bodies, pads and references."""
    placed, lib = jacks(pcb), G.pads()
    bb = pcbnew.LoadBoard(str(pcb)).GetBoardEdgesBoundingBox()
    half = 0.025  # the bounding box includes half the 0.05 outline stroke
    x0, y0 = bb.GetLeft() / 1e6 + half, bb.GetTop() / 1e6 + half
    x1, y1 = bb.GetRight() / 1e6 - half, bb.GetBottom() / 1e6 - half
    w, h, gap, top = x1 - x0, y1 - y0, 22.0, 12.0
    n = lambda v: f'{v:.3f}'.rstrip('0').rstrip('.')
    items = []
    for view, label, ox in (('front', 'Front (jack side)', 6.0), ('rear', 'Rear (solder side)', 6.0 + w + gap)):
        rear = view == 'rear'
        px = lambda x: ox + (x1 - x if rear else x - x0)
        py = lambda y: top + y - y0
        items += [f'<text x="{n(ox)}" y="{n(top - 2)}">{label}</text>',
                  f'<rect x="{n(ox)}" y="{n(top)}" width="{n(w)}" height="{n(h)}" class="edge"/>']
        for ref, j in placed.items():
            _, ax, ay, bx, by = G.place(G.BODY, j['x'], j['y'], j['rot'])
            items.append(f'<rect x="{n(min(px(ax), px(bx)))}" y="{n(py(ay))}" width="{n(bx - ax)}" height="{n(by - ay)}" '
                         f'class="{"hidden" if rear else "body"}"/>')
            if not rear:
                items.append(f'<circle cx="{n(px(j["x"]))}" cy="{n(py(j["y"]))}" r="3"/>')
            for name, pad in lib.items():
                _, cx, cy, _ = G.place(('circle', *pad['at'], 0), j['x'], j['y'], j['rot'])
                copper = G.place(G.pad_shape(name), j['x'], j['y'], j['rot'])
                if copper[0] == 'circle':
                    items.append(f'<circle cx="{n(px(cx))}" cy="{n(py(cy))}" r="{n(copper[3] / 2)}" class="pad {name}"/>')
                else:
                    _, ax, ay, bx, by = copper
                    items.append(f'<rect x="{n(min(px(ax), px(bx)))}" y="{n(py(ay))}" width="{n(bx - ax)}" height="{n(by - ay)}" class="pad {name}"/>')
                if rear:
                    items.append(f'<text x="{n(px(cx))}" y="{n(py(cy) + 0.4)}" class="pin {name}">{name}</text>')
            items.append(f'<text x="{n(px(j["x"]))}" y="{n(py(j["y"]) + 0.6)}" class="ref">{ref}</text>')
    page_w, page_h = max(2 * w + gap + 12, 62), h + top + 16
    foot = [title, 'Pads: T tip (filled), S sleeve = GND, TN switch (not connected).',
            'Fit every jack and the panel before soldering from the rear.']
    items += [f'<text x="6" y="{n(top + h + 5 + 3 * i)}" class="note">{t}</text>' for i, t in enumerate(foot)]
    out.write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{n(page_w * scale)}" height="{n(page_h * scale)}" viewBox="0 0 {n(page_w)} {n(page_h)}">\n'
        '<style>text{font:1.8px sans-serif;fill:#111}.note{font-size:1.6px}.ref{font-size:2px;font-weight:bold;text-anchor:middle}'
        '.pin{font-size:1.1px;text-anchor:middle}.pin.T{fill:#fff}rect,circle{fill:none;stroke:#111;stroke-width:.12}'
        '.edge{stroke-width:.25}.hidden{stroke-dasharray:.6 .4;stroke:#777}.pad{fill:#fff}.pad.T{fill:#111}</style>\n'
        '<rect width="100%" height="100%" style="fill:#fff;stroke:none"/>\n' + '\n'.join(items) + '\n</svg>\n')
