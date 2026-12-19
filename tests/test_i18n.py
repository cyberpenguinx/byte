"""La versione inglese: ogni testo ha la sua traduzione, e Byte capisce i comandi in inglese."""

import ast
import re
import time
from pathlib import Path

import pytest
from conftest import HDMI, wait

from byte_pet import i18n
from byte_pet.lang_en import EN

PKG = Path(__file__).resolve().parents[1] / "byte_pet"


def _keys_in_code():
    """Tutte le stringhe passate a _() nel codice, piu' quelle tradotte attraverso una variabile."""
    from byte_pet.accessories import SLOTS
    from byte_pet.assistant import HELP
    from byte_pet.attention import LINES

    keys = {HELP, *SLOTS.values(), *(line for lines in LINES.values() for line in lines)}
    for f in PKG.glob("*.py"):
        tree = ast.parse(f.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call) and getattr(node.func, "id", "") == "_" and node.args):
                continue
            arg = node.args[0]
            if isinstance(arg, ast.Constant):
                keys.add(arg.value)
            elif isinstance(arg, ast.Call) and isinstance(arg.args[0], ast.List):  # _(random.choice([...]))
                keys.update(e.value for e in arg.args[0].elts)
    # le voci delle impostazioni: coppie (chiave, testo) in contextMenuEvent
    pet_src = (PKG / "pet.py").read_text(encoding="utf-8")
    keys.update(re.findall(r'\("\w+", "([A-Z][^"]* [^"]*)"\)', pet_src))
    return keys


def test_every_text_has_an_english_translation():
    missing = sorted(k for k in _keys_in_code() if k not in EN)
    assert not missing, "manca la traduzione di:\n" + "\n".join(missing)


def test_placeholders_match():
    for it, en in EN.items():
        assert sorted(re.findall(r"(?<!\{)\{(\w+)\}", it)) == sorted(re.findall(r"(?<!\{)\{(\w+)\}", en)), it


def test_language_choice(monkeypatch):
    monkeypatch.setenv("LC_ALL", "")
    monkeypatch.setenv("LC_MESSAGES", "")
    monkeypatch.setenv("LANG", "it_IT.UTF-8")
    assert i18n.set_language("auto") == "it"
    monkeypatch.setenv("LANG", "de_DE.UTF-8")
    assert i18n.set_language("auto") == "en"  # le altre lingue: inglese
    assert i18n.set_language("it") == "it"
    i18n.set_language("it")


@pytest.fixture
def en_pet(make_pet):
    return make_pet(language="en")


def test_greeting_menu_texts_and_status_in_english(en_pet):
    pet = en_pet
    pet.ask("help")
    assert pet.bubble_text.startswith("I can do:")
    assert "Mode: free" in pet.status_text()
    assert "Byte (classic)" in pet.status_text()


def test_assistant_commands_in_english(en_pet):
    pet = en_pet
    pet.ask("set a timer for 10 minutes pasta")
    assert pet.bubble_text == "10 min timer for “pasta” started!"
    pet.ask("timer half an hour")
    assert pet.bubble_text == "30 min timer started!"
    pet.ask("how long left?")
    assert "pasta: in " in pet.bubble_text
    pet.ask("cancel all timers")
    assert pet.bubble_text == "Cancelled 2 timers and reminders."
    pet.ask("remind me at 5pm to call Mark")
    assert "I'll remind you: call Mark." in pet.bubble_text and "17:00" in pet.bubble_text
    pet.ask("remind me in 20 minutes to leave")
    assert pet.bubble_text.endswith("I'll remind you: leave.")
    pet.ask("add buy milk")
    pet.ask("add call grandma to the list")
    assert pet.bubble_text == "Added: call grandma"
    pet.ask("what do I have to do?")
    assert pet.bubble_text == "To do:\n• buy milk\n• call grandma"
    pet.ask("done milk")
    assert pet.bubble_text == "Well done! Removed “buy milk”. 1 left."
    pet.ask("note buy a bigger iceberg")
    pet.ask("my notes")
    assert pet.bubble_text == "Your notes:\n• buy a bigger iceberg"
    pet.ask("what is 3 plus 4 times 2")
    assert pet.bubble_text.endswith("= 11")
    pet.ask("what's 7 divided by 2")
    assert pet.bubble_text.endswith("= 3.5")  # punto, non virgola
    pet.ask("what time is it?")
    assert pet.bubble_text == f"It's {time.strftime('%H:%M')}."
    pet.ask("what day is it")
    assert pet.bubble_text.startswith("Today is ")
    pet.ask("I am fine")  # "am" non e' "a minuto"
    assert "didn't get that" in pet.bubble_text


def test_italian_commands_still_work_in_english(en_pet):
    en_pet.ask("timer 5 minuti")
    assert en_pet.bubble_text == "5 min timer started!"


def test_focus_in_english(en_pet, app):
    pet = en_pet
    pet.ask("focus 50")
    assert pet.bubble_text.startswith("50-minute focus started")
    pet.ask("how long left?")
    assert pet.bubble_text.startswith("Focus: 50 minutes left")
    pet.ask("stop focus")
    assert pet.bubble_text == "Focus ended early. That's fine!"


def test_switching_language_from_the_menu(make_pet):
    pet = make_pet()
    pet.ask("aiuto")
    assert pet.bubble_text.startswith("Posso fare")
    pet.set_language("en")
    assert pet.bubble_text == "Ok! Now I speak English." and pet.cfg["language"] == "en"
    pet.ask("help")
    assert pet.bubble_text.startswith("I can do")
    pet.set_language("it")
    assert pet.bubble_text == "Ok! Adesso parlo italiano."


RULES_EN = '''
[[rule]]
name = "Morning"
when = "phrase"
phrases = ["good morning"]
then = [ { say = "Morning! It's {time}, greetings: {counter:greetings}" }, { counter = "greetings", add = 1 } ]

[[rule]]
name = "Code"
when = "app"
app = "code"
if = { dnd = false, days = "mon-sun" }
then = [ { accessory = "occhiali" }, { timer = "50 min", label = "break" } ]

[[rule]]
name = "Later"
when = "click"
then = [ { say = "one" }, { wait = 1 }, { say = "two" } ]
'''


def test_rules_written_in_english(make_pet, app):
    pet = make_pet(rules_text=RULES_EN, language="en")
    assert pet.rules.error is None and len(pet.rules.rules) == 3
    pet.ask("Good morning!")
    assert pet.bubble_text.startswith("Morning! It's ") and pet.bubble_text.endswith("greetings: 0")
    pet.rules._check_desktop()
    pet.fw.focus("code", HDMI)
    pet.rules._check_desktop()
    assert pet.worn_accessories.get("eyes") == "occhiali"
    assert any(t["label"] == "break" for t in pet.assistant.pending())
    pet.set_state("idle", 5)
    pet.pet()
    assert pet.bubble_text == "one"
    wait(app, 1.3)
    assert pet.bubble_text == "two"


def test_rule_errors_in_english(make_pet):
    pet = make_pet(rules_text='[[rule]]\nname = "X"\nwhen = "time"\nthen = [ { say = "hi" } ]\n', language="en")
    assert pet.rules.error == "“X”: with when = \"time\" you also need at = ..."


def test_english_example_file_is_valid(make_pet, tmp_path):
    from byte_pet import rules as rulesmod

    pet = make_pet(language="en")
    ex = rulesmod.Rules(pet, path=tmp_path / "rules.toml", state_path=tmp_path / "x.json")
    ex.ensure_file()
    assert "[[rule]]" in ex.path.read_text(encoding="utf-8")
    ex.reload(quiet=True)
    assert ex.error is None and len(ex.rules) == 6
    ex.timer.stop()
