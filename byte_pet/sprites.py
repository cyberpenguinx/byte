"""Sprite di Byte: pixel art 16x16 definita come griglie di caratteri.

Ogni carattere e' un colore della palette, '.' e' trasparente.
Gli sprite guardano a destra; per andare a sinistra vengono specchiati.
"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPixmap, QTransform

SCALE = 4  # 16px -> 64px su uno schermo normale (raddoppia sugli schermi HiDPI)
SIZE = 16

PALETTE = {
    "K": "#050508",  # contorno
    "B": "#22232b",  # corpo nero
    "W": "#f4f1e8",  # pancia
    "E": "#050508",  # pupilla
    "O": "#f5a623",  # becco e zampe
    "G": "#5d6074",  # occhi chiusi
    "P": "#f29bb0",  # guance (felice)
}

_HEAD = [
    "................",
    "......KKKK......",
    ".....KBBBBK.....",
    "....KBBBBBBK....",
]

_EYES_OPEN = [
    "....KBWEBWEK....",
    "....KBWWBWWK....",
    "....KBBBBOOO....",
    "....KBBBBBBK....",
]

_EYES_CLOSED = [
    "....KBBBBBBK....",
    "....KBGGBGGK....",
    "....KBBBBOOO....",
    "....KBBBBBBK....",
]

_EYES_HAPPY = [
    "....KBBGBBGK....",
    "....KBGBBGBK....",
    "....KBPBBOOO....",
    "....KBBBBBBK....",
]

_BODY = [
    "...KBBWWWWBK....",
    "...KBWWWWWWK....",
    "..KBKWWWWWWK....",
    "..KBKWWWWWWK....",
    "...KKWWWWWWK....",
    "....KWWWWWK.....",
    "....KKKKKKK.....",
]

# Pinne alzate (felice / trascinato)
_BODY_FLAPS = [
    ".KB.KBWWWWBK.BK.",
    "..KBKWWWWWWKBK..",
    "....KWWWWWWK....",
    "....KWWWWWWK....",
    "....KWWWWWWK....",
    "....KWWWWWK.....",
    "....KKKKKKK.....",
]

_FEET_STAND = [".....OO..OO....."]
_FEET_WALK1 = ["....OO....OO...."]
_FEET_WALK2 = "......OOOO......".split()
_FEET_DANGLE = [".....O....O....."]

# Scivolata sulla pancia, testa a destra
_SLIDE = [
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
    "...........KKK..",
    "..KKKKKKKKKBBBK.",
    ".KBBBBBBBBBBWEBK",
    "OKWWWWWWWWWBBBOO",
    ".KKKKKKKKKKKKKK.",
    "................",
]

# Dorme sdraiato a pancia in su (back2: inspira, la pancia si alza)
_BACK1 = [
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
    "............OO..",
    "..OO.OO....KOOK.",
    "..KKKKKKKKKBBBBK",
    ".KWWWWWWWWWBGGBK",
    ".KWWWWWWWWWBBBBK",
    ".KBWWWWWWWBBBBBK",
    "..KBBBBBBBBBBBK.",
    "...KKKKKKKKKKK..",
]

_BACK2 = [
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
    "............OO..",
    "..OO.OOKKKKKOOK.",
    "..KKKKKWWWWBBBBK",
    ".KWWWWWWWWWBGGBK",
    ".KWWWWWWWWWBBBBK",
    ".KBWWWWWWWBBBBBK",
    "..KBBBBBBBBBBBK.",
    "...KKKKKKKKKKK..",
]

# Dove stanno testa, occhi e collo (colonna, riga) per gli accessori.
# "default" vale per tutti i fotogrammi; un fotogramma con una voce sua usa solo quella.
ANCHORS = {
    "default": {"head": [8, 3], "eyes": [8, 4], "neck": [7, 8]},
    "slide": {"head": [12, 11]},
    # a pancia in su il cappello sta appoggiato sulla pancia; "mouth" e' da dove esce la bollicina
    "back1": {"head": [8, 9], "mouth": [13, 8]},
    "back2": {"head": [8, 9], "mouth": [13, 8]},
}

FRAMES = {
    "idle": _HEAD + _EYES_OPEN + _BODY + _FEET_STAND,
    "blink": _HEAD + _EYES_CLOSED + _BODY + _FEET_STAND,
    "walk1": _HEAD + _EYES_OPEN + _BODY + _FEET_WALK1,
    "walk2": _HEAD + _EYES_OPEN + _BODY + _FEET_WALK2,
    "sleep": _HEAD + _EYES_CLOSED + _BODY + _FEET_STAND,
    "happy": _HEAD + _EYES_HAPPY + _BODY_FLAPS + _FEET_STAND,
    "dragged": _HEAD + _EYES_OPEN + _BODY_FLAPS + _FEET_DANGLE,
    "slide": _SLIDE,
    "back1": _BACK1,
    "back2": _BACK2,
}


def check_grid(name, grid, palette):
    """Solleva ValueError se la griglia non e' 16x16 o usa colori sconosciuti."""
    if len(grid) != SIZE:
        raise ValueError(f"{name}: {len(grid)} righe invece di {SIZE}")
    for i, row in enumerate(grid):
        if len(row) != SIZE:
            raise ValueError(f"{name} riga {i}: {len(row)} colonne invece di {SIZE}")
        for ch in row:
            if ch != "." and ch not in palette:
                raise ValueError(f"{name} riga {i}: colore '{ch}' non e' nella palette")


def _to_pixmap(grid, palette, scale):
    img = QImage(SIZE, SIZE, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    for y, row in enumerate(grid):
        for x, ch in enumerate(row):
            if ch != ".":
                img.setPixelColor(x, y, QColor(palette[ch]))
    img = img.scaled(SIZE * scale, SIZE * scale, Qt.IgnoreAspectRatio, Qt.FastTransformation)
    return QPixmap.fromImage(img)


def load_sprites(scale=SCALE, palette=None, frames=None):
    """Restituisce {(nome, direzione): QPixmap} con direzione +1 (destra) o -1."""
    palette = palette or PALETTE
    frames = frames or FRAMES
    sprites = {}
    mirror = QTransform().scale(-1, 1)
    for name, grid in frames.items():
        check_grid(name, grid, palette)
        right = _to_pixmap(grid, palette, scale)
        sprites[(name, 1)] = right
        sprites[(name, -1)] = right.transformed(mirror)
    return sprites
