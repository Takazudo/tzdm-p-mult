"""Deterministic KiCad 10 schematic writer (stdlib only).

Trimmed from Takazudo/tzdm-ao@ba6106f hardware/shared/gen/core.py: one child sheet, instantiated once or
several times by each variant project.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import json
import re
import uuid

NAMESPACE = uuid.UUID('5d2a2f0c-6a53-4f0e-8d0a-5b7c3f1e9a41')


def uid(key: str) -> str:
    return str(uuid.uuid5(NAMESPACE, key))


def q(value: object) -> str:
    return json.dumps(str(value), ensure_ascii=False)


def parse(text: str):
    """Nested lists of atoms for one s-expression; quoted strings are unquoted."""
    stack: list[list] = [[]]
    for tok in re.findall(r'"(?:\\.|[^"\\])*"|[()]|[^\s()"]+', text):
        if tok == '(':
            stack.append([])
        elif tok == ')':
            node = stack.pop()
            stack[-1].append(node)
        else:
            stack[-1].append(json.loads(tok) if tok.startswith('"') else tok)
    if len(stack) != 1 or len(stack[0]) != 1:
        raise ValueError('unbalanced s-expression')
    return stack[0][0]


def children(node, kind):
    return [x for x in node if isinstance(x, list) and x and x[0] == kind]


def child(node, kind):
    return next(iter(children(node, kind)), None)


def block(text: str, head: str) -> str:
    """Source text of the first balanced expression that starts with head."""
    start = text.index(head)
    depth = 0
    for i in range(start, len(text)):
        depth += (text[i] == '(') - (text[i] == ')')
        if depth == 0:
            return text[start:i + 1]
    raise ValueError(f'unbalanced {head}')


@dataclass(frozen=True)
class Symbol:
    lib_id: str
    body: str
    pins: dict[str, tuple[float, float, int]]  # number -> x, y (up), angle

    @classmethod
    def load(cls, library_text: str, nickname: str, name: str):
        body = block(library_text, f'(symbol "{name}"')
        pins = {}
        for unit in children(parse(body), 'symbol'):
            for pin in children(unit, 'pin'):
                at = child(pin, 'at')
                pins[child(pin, 'number')[1]] = (float(at[1]), float(at[2]), int(float(at[3])))
        if not pins:
            raise ValueError(f'{name}: no pins')
        lib_id = f'{nickname}:{name}'
        return cls(lib_id, body.replace(f'(symbol "{name}"', f'(symbol "{lib_id}"', 1), pins)


@dataclass(frozen=True)
class Part:
    prefix: str
    ordinal: int
    x: float
    y: float
    pins: dict[str, str | None]  # None is an explicit no-connect
    value: str
    footprint: str
    attributes: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Instance:
    name: str
    first: int  # added to every part ordinal of the sheet


def designator(part: Part, instance: Instance) -> str:
    return f'{part.prefix}{part.ordinal + instance.first}'


def _prop(name, value, x, y, hidden=False):
    hide = ' (hide yes)' if hidden else ''
    return f'    (property {q(name)} {q(value)} (at {x:g} {y:g} 0) (effects (font (size 1.27 1.27)){hide}))'


def _header(key, title, comment, symbols=()):
    lines = ['(kicad_sch', '  (version 20260306)', '  (generator "tzdm_schgen")', '  (generator_version "10.0")',
             f'  (uuid {q(uid(key))})', '  (paper "A4")', f'  (title_block (title {q(title)}) (comment 1 {q(comment)}))',
             '  (lib_symbols']
    lines += ['    ' + s.body.replace('\t', '  ').replace('\n', '\n    ') for s in symbols]
    return lines + ['  )']


def _label(net, x, y, angle, key, is_global):
    kind, shape = ('global_label', ' (shape passive)') if is_global else ('label', '')
    justify = 'right' if angle in (0, 270) else 'left'
    return (f'  ({kind} {q(net)}{shape} (at {x:g} {y:g} {angle:g}) (effects (font (size 1.27 1.27)) (justify {justify}))'
            f' (uuid {q(uid(key))}))')


def render(name: str, title: str, comment: str, parts, symbol: Symbol, global_nets, projects) -> dict[str, str]:
    """projects: {project: (title, sheet path from the root, [Instance])}. Returns 'child' and 'root:<project>'."""
    root_ids = {pr: uid(f'root:{pr}') for pr in projects}
    sheet_id = lambda pr, inst: uid(f'sheet:{pr}:{inst.name}')
    lines = _header(f'child:{name}', title, comment, [symbol])
    for p in parts:
        if set(p.pins) != set(symbol.pins):
            raise ValueError(f'{p.prefix}{p.ordinal}: pin map must name every pin, None for a no-connect')
        key = f'{name}:{p.prefix}{p.ordinal}'
        lines += [f'  (symbol (lib_id {q(symbol.lib_id)}) (at {p.x:g} {p.y:g} 0) (unit 1)',
                  '    (exclude_from_sim no) (in_bom yes) (on_board yes) (dnp no)', f'    (uuid {q(uid("part:" + key))})',
                  _prop('Reference', f'{p.prefix}{p.ordinal}', p.x, p.y - 6), _prop('Value', p.value, p.x, p.y + 6),
                  _prop('Footprint', p.footprint, p.x, p.y, True), _prop('Datasheet', '', p.x, p.y, True)]
        lines += [_prop(k, v, p.x, p.y, True) for k, v in p.attributes.items()]
        lines += [f'    (pin {q(n)} (uuid {q(uid(f"pin:{key}:{n}"))}))' for n in symbol.pins]
        lines.append('    (instances')
        for pr, (_, _, instances) in projects.items():
            lines.append(f'      (project {q(pr)}')
            lines += [f'        (path {q(f"/{root_ids[pr]}/{sheet_id(pr, i)}")} (reference {q(designator(p, i))}) (unit 1))'
                      for i in instances]
            lines.append('      )')
        lines += ['    )', '  )']
        for n, (px, py, angle) in symbol.pins.items():
            x, y, net = round(p.x + px, 4), round(p.y - py, 4), p.pins[n]
            if net is None:
                lines.append(f'  (no_connect (at {x:g} {y:g}) (uuid {q(uid(f"nc:{key}:{n}"))}))')
            else:
                lines.append(_label(net, x, y, (360 - angle) % 360, f'label:{key}:{n}', net in global_nets))
    out = {'child': '\n'.join(lines + ['  (embedded_fonts no)', ')']) + '\n'}
    for pr, (root_title, rel, instances) in projects.items():
        root = _header(f'root:{pr}', root_title, comment)
        for n, inst in enumerate(instances):
            x, y = 40, 40 + 45 * n
            root += [f'  (sheet (at {x} {y}) (size 60 25)', '    (exclude_from_sim no) (in_bom yes) (on_board yes) (dnp no)',
                     '    (stroke (width 0.1524) (type solid)) (fill (color 0 0 0 0))', f'    (uuid {q(sheet_id(pr, inst))})',
                     _prop('Sheetname', inst.name, x, y - 1), _prop('Sheetfile', rel, x, y + 26),
                     f'    (instances (project {q(pr)} (path {q("/" + root_ids[pr])} (page {q(n + 2)}))))', '  )']
        out[f'root:{pr}'] = '\n'.join(root + ['  (sheet_instances (path "/" (page "1")))', '  (embedded_fonts no)', ')']) + '\n'
    return out
