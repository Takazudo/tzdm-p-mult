#!/usr/bin/env python3
"""Copper connectivity of the 3U board from geometry alone (KiCad's python).

Net names on tracks, pads and zones are ignored: two items are joined when their copper touches on a layer or through a
plated pad. This proves the A to B isolation without trusting the labels that the design rule check uses.
"""
from __future__ import annotations

from pathlib import Path

import pcbnew

LAYERS = (pcbnew.F_Cu, pcbnew.B_Cu)


def islands(path: Path) -> list[set]:
    """Sets of (reference, pad) that share copper, one per connected piece."""
    board = pcbnew.LoadBoard(str(path))
    items = []  # (pad key or None, {layer: shape})
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            items.append(((fp.GetReference(), pad.GetNumber()), {l: pad.GetEffectiveShape(l) for l in LAYERS}))
    for t in board.GetTracks():
        items.append((None, {l: t.GetEffectiveShape(l) for l in LAYERS if t.IsOnLayer(l)}))
    for zone in board.Zones():
        for layer in LAYERS:
            if zone.IsOnLayer(layer):
                fill = zone.GetFilledPolysList(layer)
                items += [(None, {layer: pcbnew.SHAPE_POLY_SET(fill.Outline(i))} if not fill.HoleCount(i) else {layer: fill.UnitSet(i)})
                          for i in range(fill.OutlineCount())]
    parent = list(range(len(items)))

    def root(i):
        while parent[i] != i:
            i = parent[i]
        return i

    for i, (_, a) in enumerate(items):
        for j, (_, b) in enumerate(items[:i]):
            if any(a[l].Collide(b[l], 0) for l in a.keys() & b.keys()):
                parent[root(i)] = root(j)
    out: dict[int, set] = {}
    for i, (key, _) in enumerate(items):
        out.setdefault(root(i), set()).update([key] if key else [])
    return list(out.values())


def check(path: Path, groups: dict) -> list[str]:
    refs = [r for members in groups.values() for r in members]
    want = {f'group {g} tips': {(r, 'T') for r in members} for g, members in groups.items()}
    want['sleeves'] = {(r, 'S') for r in refs}
    want |= {f'{r} switch pad': {(r, 'TN')} for r in refs}
    have = islands(path)
    out = [f'copper: {name} are not one separate piece' for name, pads in want.items() if pads not in have]
    if not all(have):
        out.append('copper: a piece without any pad')
    return out
