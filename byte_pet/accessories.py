"""Accessori: cappelli, occhiali, sciarpe... che si mettono su qualsiasi personaggio.

Un accessorio e' un file JSON in byte_pet/accessories/ o in ~/.local/share/byte/accessories/:
  {
    "name": "Sciarpa rossa",
    "name_en": "Red scarf",          # opzionale: il nome in inglese
    "slot": "neck",                  # "head", "eyes" o "neck"
    "anchor": [4, 0],                # il punto dell'accessorio che va sul punto del personaggio
    "palette": {"R": "#e2463f"},
    "grid": ["RRRRRRRRR", "Rr......."],
    "season": {"from": "12-01", "to": "01-06"}   # opzionale: c'e' solo in quel periodo
  }

Ogni personaggio dice dove ha testa, occhi e collo con "anchors" (vedi sprites.ANCHORS).
Gli accessori di stagione compaiono nel menu solo nel loro periodo; con
«Vestiti di stagione» acceso Byte se li mette da solo, se in quello slot non hai scelto altro.
"""

import json
from pathlib import Path

from .config import data_dir
from .i18n import localized_name
from .skins import in_season

SLOTS = {"head": "Testa", "eyes": "Occhi", "neck": "Collo"}
AUTO, NONE = None, "none"
BUILTIN_DIR = Path(__file__).parent / "accessories"
_FREE_CHARS = "abcdefghijklmnopqrstuvwxyz0123456789"


def accessory_dirs():
    return [BUILTIN_DIR, data_dir() / "accessories"]


def all_accessories():
    out = {}
    for folder in accessory_dirs():
        if not folder.is_dir():
            continue
        for f in sorted(folder.glob("*.json")):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if data.get("slot") in SLOTS and data.get("grid"):
                out[f.stem] = data
    return out


def available(slot, today=None):
    """Accessori sceglibili oggi per uno slot: {id: nome}. Quelli di stagione solo nel periodo."""
    return {aid: localized_name(d, aid) for aid, d in all_accessories().items()
            if d["slot"] == slot and ("season" not in d or in_season(d["season"], today))}


def worn(cfg, today=None):
    """{slot: id} di cosa indossa oggi."""
    accs = all_accessories()
    choices = cfg.get("accessories", {})
    out = {}
    for slot in SLOTS:
        chosen = choices.get(slot, AUTO)
        if chosen == NONE:
            continue
        data = accs.get(chosen) if chosen else None
        if data and data["slot"] == slot and ("season" not in data or in_season(data["season"], today)):
            out[slot] = chosen
            continue
        # automatico (o scelta di stagione ormai scaduta): il vestito di stagione, se c'e'
        if cfg.get("seasonal_skins", True):
            for aid, d in accs.items():
                if d["slot"] == slot and "season" in d and in_season(d["season"], today):
                    out[slot] = aid
                    break
    return out


def dress(frames, palette, anchors, wearing):
    """Disegna gli accessori sopra i fotogrammi. Restituisce (frames, palette) nuovi."""
    if not wearing:
        return frames, palette
    accs = all_accessories()
    palette = dict(palette)
    free = [c for c in _FREE_CHARS if c not in palette]
    layers = []
    for slot in ("neck", "eyes", "head"):  # il cappello sopra a tutto
        aid = wearing.get(slot)
        if not aid or aid not in accs:
            continue
        acc = accs[aid]
        remap = {}
        for ch, color in acc.get("palette", {}).items():
            remap[ch] = free.pop(0)
            palette[remap[ch]] = color
        grid = ["".join("." if c == "." else remap.get(c, c) for c in row) for row in acc["grid"]]
        layers.append((slot, grid, acc.get("anchor", [0, 0])))

    default = anchors.get("default", {})
    out = {}
    for name, rows in frames.items():
        cells = [list(r) for r in rows]
        frame_anchors = anchors.get(name, default)
        for slot, grid, (ax, ay) in layers:
            point = frame_anchors.get(slot)
            if not point:
                continue  # in questo fotogramma lo slot non si vede (es. sciarpa mentre scivola)
            ox, oy = point[0] - ax, point[1] - ay
            for gy, row in enumerate(grid):
                for gx, ch in enumerate(row):
                    x, y = ox + gx, oy + gy
                    if ch != "." and 0 <= y < len(cells) and 0 <= x < len(cells[y]) and ch in palette:
                        cells[y][x] = ch
        out[name] = ["".join(r) for r in cells]
    return out, palette
