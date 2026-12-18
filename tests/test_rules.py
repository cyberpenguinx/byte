import os
import sys

import pytest
from conftest import HDMI, wait

from byte_pet import rules as rulesmod

RULES = '''
[[regola]]
nome = "Buongiorno"
quando = "frase"
frasi = ["buongiorno"]
allora = [ { festa = true }, { dici = "Buongiorno! Saluti: {contatore:saluti}" }, { contatore = "saluti", aggiungi = 1 } ]

[[regola]]
nome = "Caffè"
quando = "frase"
parole = ["caffè"]
allora = [ { contatore = "caffè", aggiungi = 1 }, { dici = "Caffè numero {contatore:caffè}" } ]

[[regola]]
nome = "Troppi caffè"
quando = "contatore"
contatore = "caffè"
arriva_a = 3
allora = [ { notifica = "Basta caffè!" }, { esegui_regola = "Acqua" } ]

[[regola]]
nome = "Acqua"
quando = "manuale"
allora = [ { dici = "Bevi acqua" } ]

[[regola]]
nome = "Code"
quando = "app"
app = "code"
se = { non_disturbare = false }
allora = [ { accessorio = "occhiali" }, { timer = "50 min", etichetta = "pausa" } ]

[[regola]]
nome = "Ritardo"
quando = "click"
allora = [ { dici = "uno" }, { aspetta = 1 }, { dici = "due" } ]

[[regola]]
nome = "Comando"
quando = "frase"
frasi = ["prova comando"]
allora = [ { comando = "echo ciao", dici_risultato = true } ]

[[regola]]
nome = "Loop"
quando = "manuale"
allora = [ { esegui_regola = "Loop" } ]
'''


@pytest.fixture
def pet(make_pet):
    p = make_pet(rules_text=RULES)
    p._approve_commands = lambda cmds: None  # niente finestre di dialogo nei test
    return p


def test_file_is_read(pet):
    assert pet.rules.error is None and len(pet.rules.rules) == 8


def test_phrases_counters_and_chains(pet):
    pet.ask("Buongiorno!")
    assert pet.bubble_text == "Buongiorno! Saluti: 0" and pet.rules.counters["saluti"] == 1
    for _ in range(3):
        pet.ask("mi faccio un caffè")
    assert pet.rules.counters["caffè"] == 3
    assert pet.calls["notes"] == ["Basta caffè!"]
    assert any(name == "Acqua" for _, name in pet.rules.log)
    pet.ask("che ore sono")
    assert pet.bubble_text.startswith("Sono le")  # le altre frasi vanno all'assistente


def test_app_rule(pet):
    pet.rules._check_desktop()
    pet.fw.focus("code", HDMI)
    pet.rules._check_desktop()
    assert pet.worn_accessories.get("eyes") == "occhiali"
    assert any(t["label"] == "pausa" for t in pet.assistant.pending())


def test_wait_between_actions(pet, app):
    pet.set_state("idle", 5)
    pet.pet()
    assert pet.bubble_text == "uno"
    wait(app, 1.3)
    assert pet.bubble_text == "due"


def test_commands_need_approval(pet, app):
    pet.ask("prova comando")
    assert "non è ancora approvato" in pet.bubble_text
    pet.rules.approve(pet.rules.pending_commands())
    pet.ask("prova comando")
    wait(app, 1.5)
    assert pet.bubble_text.strip() == "ciao"


@pytest.mark.skipif(sys.platform == "win32", reason="su Windows i permessi sono ACL")
def test_commands_refused_if_others_can_edit(pet, app):
    pet.rules.approve(pet.rules.pending_commands())
    os.chmod(pet.rules.path, 0o666)
    pet.ask("prova comando")
    assert "altri utenti" in pet.bubble_text


def test_loops_stop_by_themselves(pet):
    pet.rules.run_by_name("Loop")
    assert "Troppe regole" in pet.bubble_text


def test_broken_file_keeps_old_rules(pet):
    with open(pet.rules.path, "a", encoding="utf-8") as f:
        f.write('\n[[regola]]\nnome = "Rotta"\nquando = "boh"\nallora = [ { dici = "x" } ]\n')
    pet.rules.reload()
    assert "boh" in pet.rules.error and len(pet.rules.rules) == 8
    assert "Non capisco le regole" in pet.bubble_text


def test_example_file_is_valid(pet, tmp_path):
    ex = rulesmod.Rules(pet, path=tmp_path / "esempio.toml", state_path=tmp_path / "x.json")
    ex.ensure_file()
    ex.reload(quiet=True)
    assert ex.error is None and len(ex.rules) == 6
    ex.timer.stop()
