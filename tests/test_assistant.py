import time

from conftest import EDP1, HDMI, run, settle, wait


def test_timer_rings_runs_to_your_screen_and_waits(make_pet):
    pet = make_pet()
    pet.fw.focus("firefox", HDMI)
    pet._check_attention()
    pet.ask("timer 10 minuti pasta")
    assert "pasta" in pet.bubble_text
    pet.assistant.data["timers"][0]["due"] = time.time() - 1
    pet.assistant.check_due()
    assert pet.calls["sounds"] and pet._alarm_text == "Tempo scaduto: pasta!"
    assert pet.state == "poof" and pet.travel_to[0] == HDMI
    run(pet, 120)
    assert pet.current_screen() == HDMI
    pet.pet()
    assert pet._alarm_text is None


def test_todo_list_and_multiline_bubble(make_pet):
    pet = make_pet()
    for item in ("comprare il latte", "chiamare Giulia", "pagare la bolletta", "lavare la bici",
                 "scrivere a Marco"):
        pet.ask(f"aggiungi {item}")
    pet.ask("cosa devo fare?")
    assert "\n" in pet.bubble_text and "Giulia" in pet.bubble_text
    run(pet, 1)
    assert pet._bubble_rect().top() >= 0 and pet.win_h > pet.base_h


def test_focus_session_questions(make_pet, app):
    pet = make_pet(screens=(EDP1, HDMI))
    pet.fw.focus("code", EDP1)
    pet.ask("quanto manca?")
    assert pet.bubble_text == "Nessun timer attivo."
    pet.ask("concentrazione 50")
    assert "50 minuti partita" in pet.bubble_text
    settle(pet)
    assert pet.state == "sleep" and pet.attention.mode == "nap"
    pet.ask("quanto manca?")
    assert pet.bubble_text.startswith("Concentrazione: mancano 50 minuti")
    pet.set_state("sleep", 60)
    pet.pet()
    assert pet.state == "sleep" and pet.bubble_text.startswith("Concentrazione")  # non si sveglia
    pet.ask("basta concentrazione")
    assert pet.attention.focus_session_left() == 0
    wait(app, 1.0)
    assert "Pausa" in pet.bubble_text or "finita" in pet.bubble_text
    pet.ask("voglio concentrarmi per mezz'ora")
    assert "30 minuti" in pet.bubble_text
