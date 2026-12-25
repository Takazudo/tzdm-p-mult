#!/usr/bin/env python3
"""Schematic gate for both variants, from KiCad's own ERC and netlist exports.

    python3 verify.py [--out DIR] [--mutate]

Proves, per variant: ERC is empty; the four tips of a group are one net and nothing else is on it; groups are
isolated from each other; every sleeve is on GND and nothing else is; every TN is unconnected; every jack has the
expected identity. --mutate corrupts the shared sheet once per property and requires the matching finding.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import spec  # noqa: E402

REPO = HERE.parents[2]
KICAD = '10.0.9'


def kicad(*args) -> str:
    r = subprocess.run(['kicad-cli', *map(str, args)], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f'kicad-cli {" ".join(map(str, args))} failed: {r.stdout}{r.stderr}')
    return r.stdout.strip()


def export(root: Path, variant: str, out: Path) -> tuple[Path, Path]:
    sch = root / 'hardware' / variant / 'cad' / f'{variant}.kicad_sch'
    erc, net = out / f'{variant}-erc.json', out / f'{variant}.xml'
    kicad('sch', 'erc', '--severity-all', '--format', 'json', '-o', erc, sch)
    kicad('sch', 'export', 'netlist', '--format', 'kicadxml', '-o', net, sch)
    return erc, net


def read_netlist(path: Path):
    """({net name: set of (ref, pin)}, {ref: (MPN, manufacturer, footprint)})."""
    root = ET.parse(path).getroot()
    nets = {n.get('name'): {(x.get('ref'), x.get('pin')) for x in n.iter('node')} for n in root.iter('net')}
    field = lambda c, name: c.findtext(f'fields/field[@name="{name}"]') or ''
    comps = {c.get('ref'): (field(c, 'MPN'), field(c, 'Manufacturer'), c.findtext('footprint')) for c in root.iter('comp')}
    return nets, comps


def check_nets(variant: str, nets: dict[str, set]) -> list[str]:
    errors = []
    at = {node: name for name, nodes in nets.items() for node in nodes}
    tips = {}
    for group, refs in spec.groups(variant).items():
        found = {at.get((r, 'T')) for r in refs}
        if len(found) != 1 or None in found:
            errors.append(f'{variant}: group {group} tips are not one net: {sorted(map(str, found))}')
            continue
        tips[group] = name = found.pop()
        stray = nets[name] - {(r, 'T') for r in refs}
        if stray:
            errors.append(f'{variant}: group {group} tip net {name} also holds {sorted(stray)}')
    if len(set(tips.values())) != len(tips):
        errors.append(f'{variant}: groups are not isolated: {tips}')
    for (ref, pin), want in spec.nets(variant).items():
        name = at.get((ref, pin))
        if pin == 'S' and name != want:
            errors.append(f'{variant}: {ref} sleeve is on {name}, expected {want}')
        if pin == 'T' and name != want:
            errors.append(f'{variant}: {ref} tip is on {name}, expected {want}')
        if pin == 'TN' and (name is None or len(nets[name]) != 1 or not name.startswith('unconnected-')):
            errors.append(f'{variant}: {ref} TN is connected to {name}')
    extra = set(at) - set(spec.nets(variant))
    if extra:
        errors.append(f'{variant}: unexpected pins {sorted(extra)}')
    return errors


def check(root: Path, out: Path, erc_too=True) -> list[str]:
    errors = []
    identity = ('HYCW-PJ301CM-146B', 'HOAUC', f'{spec.LIB}:{spec.FOOTPRINT}')
    for variant in spec.VARIANTS:
        erc, net = export(root, variant, out)
        if erc_too:
            errors += [f'{variant}: ERC {v["type"]}: {v["description"]}' for s in json.loads(erc.read_text())['sheets'] for v in s['violations']]
        nets, comps = read_netlist(net)
        errors += check_nets(variant, nets)
        want = {r: identity for refs in spec.groups(variant).values() for r in refs}
        if comps != want:
            errors.append(f'{variant}: parts {comps} differ from the specification')
    return errors


def replace_nth(text: str, pattern: str, new: str, n: int = 0) -> str:
    m = list(re.finditer(pattern, text))[n]
    return text[:m.start()] + m.expand(new) + text[m.end():]


MUTATIONS = {
    'a split tip group': (r'group A tips are not one net', lambda t: replace_nth(t, r'\(label "TIP"', '(label "TIP_X"', 1)),
    'bridged groups': (r'groups are not isolated', lambda t: re.sub(r'\(label "TIP"', '(global_label "TIP" (shape passive)', t)),
    'a sleeve off GND': (r'J3 sleeve is on', lambda t: replace_nth(t, r'\(global_label "GND"', '(global_label "GND_X"', 2)),
    'a connected TN': (r'J1 TN is connected', lambda t: replace_nth(
        t, r'\(no_connect (\(at [^)]*)\) (\(uuid "[^"]*"\))\)', r'(label "TIP" \1 0) (effects (font (size 1.27 1.27))) \2)')),
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', type=Path)
    ap.add_argument('--mutate', action='store_true')
    a = ap.parse_args()
    if (v := kicad('version')) != KICAD:
        raise SystemExit(f'requires KiCad {KICAD}, found {v}')
    out = a.out or Path(tempfile.mkdtemp(prefix='p-mult-verify-'))
    out.mkdir(parents=True, exist_ok=True)
    errors = check(REPO, out)
    for e in errors:
        print('FAIL', e)
    if errors:
        return 1
    print(f'PASS schematics: {len(spec.VARIANTS)} variants, ERC empty, tips joined, groups isolated, sleeves on GND, TN open')
    if a.mutate:
        for label, (pattern, change) in MUTATIONS.items():
            with tempfile.TemporaryDirectory() as d:
                shutil.copytree(REPO / 'hardware', Path(d) / 'hardware', ignore=shutil.ignore_patterns('*.lck'))
                sheet = Path(d) / f'hardware/shared/{spec.SHEET}.kicad_sch'
                sheet.write_text(change(sheet.read_text()))
                found = [e for e in check(Path(d), Path(d), erc_too=False) if re.search(pattern, e)]
            if not found:
                print(f'FAIL accepts {label}')
                return 1
            print(f'PASS rejects {label}: {found[0]}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
