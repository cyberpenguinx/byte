"""Crea le icone di Byte (byte.png, byte.ico per Windows, byte.icns per macOS) dallo sprite.

    python packaging/make_icons.py
"""

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication, QImage, QPainter  # noqa: E402

from byte_pet.sprites import FRAMES, PALETTE, SIZE, load_sprites  # noqa: E402

OUT = Path(__file__).parent / "icons"


def main():
    app = QGuiApplication([])  # noqa: F841
    OUT.mkdir(exist_ok=True)
    side = 1024
    pix = load_sprites(side // SIZE, PALETTE, {"idle": FRAMES["idle"]})[("idle", 1)]
    img = QImage(side, side, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.drawPixmap(0, 0, pix)
    p.end()
    img.save(str(OUT / "byte.png"))
    img.scaled(256, 256, Qt.KeepAspectRatio, Qt.FastTransformation).save(str(OUT / "byte.ico"))
    img.save(str(OUT / "byte.icns"))
    print("icone in", OUT)


if __name__ == "__main__":
    main()
