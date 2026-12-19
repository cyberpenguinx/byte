"""Lingua di Byte: italiano o inglese.

I testi nel codice sono in italiano e passano da `_()`; se la lingua e' l'inglese,
`_()` restituisce la traduzione presa da `lang_en.EN`. Con "auto" (il default)
Byte parla italiano se il sistema e' in italiano, se no inglese.

    _("Ciao!")                              -> "Hi!" in inglese
    _("Timer di {d} partito!", d="5 min")   -> "5 min timer started!"
"""

import os

LANGUAGES = {"auto": None, "it": "Italiano", "en": "English"}
LANG = "it"


def system_language():
    """La lingua del sistema: "it" se e' l'italiano, se no "en"."""
    for var in ("LC_ALL", "LC_MESSAGES", "LANG"):
        value = os.environ.get(var, "")
        if value and value not in ("C", "POSIX", "C.UTF-8"):
            return "it" if value.lower().startswith("it") else "en"
    try:
        from PySide6.QtCore import QLocale
        return "it" if QLocale.system().language() == QLocale.Language.Italian else "en"
    except Exception:  # noqa: BLE001
        return "en"


def resolve(setting):
    return setting if setting in ("it", "en") else system_language()


def set_language(setting="auto"):
    """Imposta la lingua ("auto", "it" o "en") e restituisce quella scelta davvero."""
    global LANG
    LANG = resolve(setting)
    return LANG


def is_english():
    return LANG == "en"


def _(text, **kw):
    if LANG == "en":
        from .lang_en import EN
        text = EN.get(text, text)
    return text.format(**kw) if kw else text


def pick(it, en):
    """Per i pezzi che non sono frasi intere (es. liste di parole)."""
    return en if LANG == "en" else it


def localized_name(data, fallback=""):
    """Il nome visibile di una skin o di un accessorio (campo "name_en" in inglese)."""
    if LANG == "en" and data.get("name_en"):
        return data["name_en"]
    return data.get("name") or fallback
