import time

from conftest import EDP1, EDP2, HDMI, run, settle

from byte_pet.attention import category


def test_app_names_on_every_system():
    assert category("code") == "code"                # Linux / Windows (Code.exe) / macOS
    assert category("winword") == "office"           # Windows
    assert category("microsoft word") == "office"    # macOS
    assert category("iterm2") == "terminal"
    assert category("msedge") == "browser"
    assert category("google chrome") == "browser"
    assert category("firefox-esr") == "browser"
    assert category("iina") == "video"
    assert category("explorer") is None


def test_video_makes_him_nap_on_another_screen(make_pet):
    pet = make_pet()
    pet._respawn(HDMI, 4000, on_ground=True)
    pet.fw.focus("firefox-esr", HDMI)
    pet.fw.state["media_playing"] = ["firefox.instance_1 firefox mozilla firefox"]
    settle(pet)
    assert pet.isVisible() and pet.attention.mode == "nap"
    assert pet.state == "sleep" and pet.current_screen() != HDMI
    pet.fw.state["media_playing"] = []
    pet._check_attention()
    run(pet, 3)
    assert pet.attention.mode == "normal" and pet.state != "sleep"


def test_without_media_info_a_player_in_front_counts_as_video(make_pet):
    pet = make_pet()
    pet.fw.state["media_known"] = False  # Windows e macOS
    pet.fw.focus("vlc", HDMI)
    pet._check_attention()
    assert pet.attention.mode == "nap"
    pet.fw.focus("msedge", HDMI)
    pet._check_attention()
    assert pet.attention.mode == "normal"


def test_fullscreen_with_one_screen_hides(make_pet):
    pet = make_pet(screens=(HDMI,))
    pet.fw.focus("mpv", HDMI, fullscreen=True)
    pet._check_attention()
    assert not pet.isVisible()
    pet.fw.focus("mpv", HDMI, fullscreen=False)
    pet._check_attention()
    run(pet, 80)
    assert pet.isVisible()


def test_work_and_dnd_nap_quietly(make_pet):
    pet = make_pet()
    pet.fw.focus("code", EDP1)
    pet.attention.work_since = time.time() - 600
    settle(pet)
    assert pet.attention.mode == "nap" and pet.state == "sleep" and pet.current_screen() != EDP1
    spoke = False
    for _ in range(30 * 30):
        pet.step()
        spoke |= pet._bubble_visible()
    assert not spoke
    pet.attention.work_since = None
    pet.fw.state["dnd"] = True
    pet.fw.focus("nautilus", EDP2)
    settle(pet)
    assert pet.attention.mode == "nap" and pet.current_screen() != EDP2


def test_option_off_hides_like_before(make_pet):
    pet = make_pet()
    pet.cfg["nap_instead_of_hiding"] = False
    pet.fw.focus("firefox-esr", HDMI)
    pet.fw.state["media_playing"] = ["firefox"]
    pet._check_attention()
    assert not pet.isVisible()
