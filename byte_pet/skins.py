"""Skin: personaggi e colori alternativi, anche fatti dalla community.

Una skin e' un file JSON in una di queste cartelle:
  byte_pet/skins/              (quelle incluse)
  ~/.local/share/byte/skins/   (le tue)

Formato:
  {
    "name": "Nome visibile",
    "name_en": "Name in English",  # opzionale
    "author": "chi l'ha fatta",
    "palette": {"B": "#123456"},          # opzionale: colori da sostituire o aggiungere
    "frames": {"idle": ["....16 righe da 16 caratteri...."]},  # opzionale
    "season": {"from": "12-01", "to": "01-06", "base": "byte"}  # opzionale, vedi sotto
  }
I fotogrammi mancanti vengono presi da Byte, quindi basta anche solo la palette.

Skin di stagione: se c'e' "season", la skin non si sceglie dal menu.
Si mette da sola tra le date "from" e "to" (mese-giorno, anche a cavallo di Capodanno)
al posto della skin "base", e si toglie da sola quando il periodo finisce.
"""

import datetime
import json
from pathlib import Path

from .config import data_dir
from .i18n import localized_name
from .sprites import ANCHORS, FRAMES, PALETTE, check_grid

BUILTIN_DIR = Path(__file__).parent / "skins"


def skin_dirs():
    return [BUILTIN_DIR, data_dir() / "skins"]


def _all_skins():
    """{id: dati JSON}; le tue vincono su quelle incluse con lo stesso nome."""
    skins = {}
    for folder in skin_dirs():
        if not folder.is_dir():
            continue
        for f in sorted(folder.glob("*.json")):
            try:
                skins[f.stem] = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
    return skins


def _mmdd(text):
    month, day = (int(x) for x in text.split("-"))
    return month, day


def in_season(season, today=None):
    today = today or datetime.date.today()
    start, end, now = _mmdd(season["from"]), _mmdd(season["to"]), (today.month, today.day)
    if start <= end:
        return start <= now <= end
    return now >= start or now <= end  # a cavallo di Capodanno


BYTE_INFO = {"name": "Byte (classico)", "name_en": "Byte (classic)"}


def skin_info(skin_id):
    """I dati JSON di una skin (per Byte, solo il nome)."""
    return BYTE_INFO if skin_id == "byte" else _all_skins().get(skin_id, {})


def list_skins():
    """Skin sceglibili dal menu: {id: nome visibile}, con Byte sempre per primo."""
    skins = {"byte": localized_name(BYTE_INFO)}
    for sid, data in _all_skins().items():
        if "season" not in data:
            skins[sid] = localized_name(data, sid)
    return skins


def seasonal_skins():
    """{id: dati} di tutte le skin di stagione, attive o no."""
    return {sid: d for sid, d in _all_skins().items() if "season" in d}


def seasonal_for(base, today=None):
    """La skin di stagione da indossare oggi al posto di `base`, se c'e'."""
    for sid, data in seasonal_skins().items():
        season = data["season"]
        if season.get("base", "byte") == base and in_season(season, today):
            return sid
    return None


def effective_skin(cfg, today=None):
    base = cfg["skin"]
    if cfg.get("seasonal_skins", True):
        return seasonal_for(base, today) or base
    return base


def skin_anchors(skin_id):
    """Dove il personaggio ha testa, occhi e collo (per gli accessori)."""
    if skin_id == "byte":
        return ANCHORS
    data = _all_skins().get(skin_id, {})
    if "anchors" in data:
        return data["anchors"]
    base = data.get("season", {}).get("base")
    return skin_anchors(base) if base and base != skin_id else ANCHORS


def load_skin(skin_id):
    """Restituisce (palette, frames). Solleva ValueError se la skin non va."""
    if skin_id == "byte":
        return PALETTE, FRAMES
    for folder in reversed(skin_dirs()):
        f = folder / f"{skin_id}.json"
        if f.is_file():
            break
    else:
        raise ValueError(f"skin '{skin_id}' non trovata")
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ValueError(f"{f.name}: JSON non valido ({e})") from e
    base_palette, base_frames = PALETTE, FRAMES
    base = data.get("season", {}).get("base")
    if base and base != "byte" and base != skin_id:
        base_palette, base_frames = load_skin(base)  # un cappello di Natale sopra un altro personaggio
    palette = dict(base_palette, **data.get("palette", {}))
    frames = dict(base_frames)
    own = data.get("frames", {})
    if own.get("sleep") and "back1" not in own:
        # personaggio ridisegnato senza il pisolino a pancia in su: dorme come sa
        frames["back1"] = frames["back2"] = own["sleep"]
    for name, grid in own.items():
        if name not in FRAMES:
            raise ValueError(f"{f.name}: fotogramma sconosciuto '{name}' (validi: {', '.join(FRAMES)})")
        frames[name] = grid
    for name, grid in frames.items():
        check_grid(f"{f.name}/{name}", grid, palette)
    return palette, frames
