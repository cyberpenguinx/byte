# 🐧 Byte

[Italiano](README.md) · **English**

**A pixel-art penguin who lives on your desktop, gets to know you and knows when to step aside.**

Works on **Linux**, **Windows** and **macOS**, in **English** and **Italian**.

[![CI](https://github.com/cyberpenguinx/byte/actions/workflows/ci.yml/badge.svg)](https://github.com/cyberpenguinx/byte/actions/workflows/ci.yml)

![Byte and his friends](docs/personaggi.png)

Byte walks along the bottom of your screens, jumps onto windows, slides on his belly, and when he's tired he falls asleep on his back, with a little bubble coming out of his beak.

![Byte sleeping](docs/pisolino.png)

He's also an **assistant**: double-click him and ask for a timer, a reminder or to note down something to do.
Above all he **learns**: every time you pet him, he does more of what he was doing.
And he **doesn't bother you**: he only talks when you interact with him, and when you work, watch a video or play, he goes to sleep in a corner.

## Installation

### Windows

Download **`Byte.exe`** from the [Releases](https://github.com/cyberpenguinx/byte/releases) and open it: it's a single file, nothing to install.
Byte appears on the desktop and has an icon next to the clock (use it to call him back or quit).

The first time, Windows may show "Windows protected your PC" because the app isn't signed: click **More info → Run anyway**.

### macOS

Download **`Byte-macOS.zip`** from the [Releases](https://github.com/cyberpenguinx/byte/releases), unzip it and drag **Byte** into *Applications*.
Byte has no Dock icon: you'll find him in the menu bar at the top.

The app isn't signed by Apple, so the first time: **right-click Byte → Open → Open** (or *System Settings → Privacy & Security → Open Anyway*).
The package is for Macs with Apple chips (M1 and later); on Intel Macs install it with `pipx` (below).

### Linux (and Windows or macOS, with Python)

```bash
pipx install git+https://github.com/cyberpenguinx/byte
byte-pet
```

With Flatpak (the manifest is in `packaging/flatpak/`):

```bash
flatpak install flathub org.kde.Sdk//6.10 io.qt.PySide.BaseApp//6.10
flatpak-builder --user --install --force-clean build packaging/flatpak/io.github.bytepet.Byte.yml
flatpak run io.github.bytepet.Byte
```

Or from source:

```bash
git clone https://github.com/cyberpenguinx/byte byte && cd byte
python3 -m venv .venv
.venv/bin/pip install -e .
.venv/bin/byte-pet
```

### Language

Byte speaks Italian if your system is in Italian, and English otherwise.
To choose yourself: *Right click → Settings → Lingua / Language*.
He understands commands in both languages, whichever one he's speaking.

### On GNOME: the "Byte helper" extension (recommended)

On Wayland no program can find out by itself which app you're using or where the windows are.
Byte includes a small GNOME extension that tells him:

```bash
byte-pet --install-gnome-helper
```

Then log out and back in. Byte works without the extension too, but he can't walk on windows, react to apps or tell when you're in full screen.

The extension shares **only** the app name (e.g. `firefox`, `code`), the window rectangles and whether "Do Not Disturb" is on: no titles, no content.

### On KDE Plasma

Nothing to install. When he starts, Byte loads a small KWin script ([`byte_pet/kwin/main.js`](byte_pet/kwin/main.js)) that sends him the app name and window rectangles, and removes it when he quits. Works with Plasma 5 and 6.

## How to play

| Action | What happens |
|---|---|
| **Double click** | A speech bubble opens: write to Byte (see "Byte the assistant") |
| **Click** | You pet him: little hearts, and what he was doing becomes more likely |
| **Drag** | You move him (and he remembers it); when you let go he falls, maybe onto a window |
| **Click while he sleeps** | You wake him up |
| **Right click** | Menu: ask Byte, nap, change screen, focus, skin, accessories, **rules**, **settings**, *What do you remember?*, *What do you see?* |

## Byte the assistant

Double-click Byte (or *Right click → Ask Byte*) and type:

| Type | What it does |
|---|---|
| `timer 10 minutes pasta` · `in 5 minutes eggs` · `timer 1 hour and a half` | Starts a timer |
| `remind me at 5pm to call Mark` · `remind me tomorrow at 9 about the meeting` · `remind me in 20 minutes to leave` | Reminder |
| `how long left?` · `cancel timer pasta` · `cancel all timers` | Active timers (and how long until the end of focus) |
| `focus 50` · `focus for half an hour` · `stop focus` | Focus session |
| `add milk` · `what do I have to do?` · `done milk` · `clear list` | To-do list |
| `note project idea` · `read notes` | Quick notes |
| `what is 23*4` · `what time is it` · `what day is it` | Maths, time and date |
| `help` | The list of all this |

When a timer ends, Byte rings, runs to the screen you're working on and jumps with his bubble until you touch him.
If he's hidden at that moment you get a system notification, and Byte reminds you as soon as he reappears.
Timers and reminders are saved even if you quit Byte.

With local AI turned on (see below) he also understands freer requests, like "in a quarter of an hour I need to take the cake out of the oven".

## Rules: Byte like redstone

Rules let you program Byte: **when** something happens, **if** certain conditions hold, **then** he does some actions.
They're simple pieces, like levers, comparators and pistons, but with counters, waits and rules that trigger other rules you can build almost anything.

*Right click → Rules → Open the rules file* creates `rules.toml` (in Byte's folder, see [Privacy](#privacy)) with a few examples. Edit it, save, and Byte reloads it right away. If you get something wrong he tells you, and keeps using the previous rules in the meantime.

Rules can be written in English or in Italian (`[[regola]]`, `quando`, `allora`...): you can even mix them in the same file.

```toml
[[rule]]
name = "Work time"
when = "app"
app = "code"
if = { hours = "9-18", days = "mon-fri" }
then = [
  { accessory = "occhiali" },
  { say = "Work time! I'll keep track of the time." },
  { timer = "50 min", label = "break" },
]

[[rule]]
name = "Coffee"
when = "phrase"            # when you write Byte (double click) a sentence with "coffee"
words = ["coffee"]
then = [
  { counter = "coffee", add = 1 },
  { say = "Coffee number {counter:coffee} today!" },
]

[[rule]]
name = "Too much coffee"
when = "counter"
counter = "coffee"
reaches = 4
then = [ { jump = 3 }, { say = "Enough coffee, drink some water!" } ]
```

### When (inputs)

| `when =` | Fires | Parameters |
|---|---|---|
| `start` | when Byte starts | |
| `time` | every day at a given time | `at = "13:00"` |
| `every` | every N minutes | `minutes = 30` |
| `app` / `leave_app` | when you switch to an app / leave it | `app = "firefox"` or `category = "code"` (code, terminal, office, design, browser, video, game, chat) |
| `playback_start` / `playback_stop` | when a video or music starts or stops | `app = "spotify"` (optional) |
| `dnd_on` / `dnd_off` | when you turn "Do Not Disturb" on or off | |
| `away` / `back` | when you don't touch the computer for 5 minutes / when you come back | `after_minutes = 30` (for `back`) |
| `click` | when you pet Byte | |
| `phrase` | when you write to Byte | `phrases = ["good morning"]` (exact sentence) or `words = ["coffee"]` |
| `timer_done` | when a timer or reminder ends | `label = "pasta"` (optional) |
| `new_file` | when a file appears in a folder | `folder = "~/Downloads"`, `extension = ".pdf"` (optional) |
| `battery_low` | when the battery drops below a threshold | `below = 20` |
| `charger_connected` / `charger_disconnected` | when you plug in or unplug the charger | |
| `counter` | when a counter reaches a value | `counter = "coffee"`, `reaches = 4` |
| `manual` | only from the *Rules* menu (it becomes a ▶ button) or from another rule | |

### If (conditions, optional)

```toml
if = { hours = "9-18", days = "mon-fri", app = "firefox", category = "code",
       dnd = false, charging = true, counter = ["coffee >= 2", "breaks < 3"] }
```

`hours` can also cross midnight (`"22-6"`). `days` accepts `"mon-fri"`, `"sat,sun"` or a list.

### Then (outputs)

A list of actions, run in order:

| Action | What it does |
|---|---|
| `{ say = "text", seconds = 5 }` | Byte says it in his bubble |
| `{ jump = 3 }` · `{ party = true }` | jumps / little hearts and happy jumps |
| `{ sleep = true }` · `{ wake = true }` | falls asleep / wakes up |
| `{ other_screen = true }` | goes to another screen |
| `{ accessory = "corona" }` · `{ accessory = "none", slot = "eyes" }` | puts on or takes off an accessory |
| `{ skin = "nibble" }` | changes character |
| `{ sound = true }` · `{ sound = "~/sounds/ding.ogg" }` | alarm sound / an audio file |
| `{ notify = "text" }` | system notification |
| `{ timer = "10 min", label = "pasta" }` | starts a timer (which can then trigger `timer_done`) |
| `{ open = "https://…" }` · `{ open = "~/Documents" }` | opens a website, a file or a folder |
| `{ counter = "coffee", add = 1 }` · `{ counter = "coffee", set = 0 }` | memory: counters are kept even if you quit Byte |
| `{ wait = "5 min" }` | waits before the next actions (the redstone repeater) |
| `{ run_rule = "name" }` | triggers another rule (the wire) |
| `{ command = "…", say_result = true }` | runs a command (see below) |

In texts you can use `{time}`, `{date}`, `{app}`, `{file}`, `{label}`, `{minutes}`, `{battery}`, `{text}` and `{counter:name}`.

Accessory and character ids are the file names: `berretto` (wool beanie), `corona` (crown), `occhiali` (sunglasses), `sciarpa` (red scarf), `papillon` (bow tie), `natale` (Santa hat), `halloween` (witch hat); `byte`, `aurora`, `bit`, `nibble`.

### Commands: handle with care

A `command` action can do **anything** your computer can, so:

- the first time (and every time you change it) Byte shows it to you and only runs it if you press **Approve**;
- commands only run if the rules file is yours and no other user can change it;
- event data (app, file name, sentence...) reaches the command only as environment variables (`$BYTE_EVENTO`, `$BYTE_APP`, `$BYTE_FILE`, `$BYTE_ETICHETTA`, `$BYTE_TESTO`), never inside the command text;
- a command that hasn't finished after 60 seconds is stopped.

```toml
[[rule]]
name = "Free space"
when = "phrase"
phrases = ["how much space do i have"]
then = [ { command = "df -h --output=avail / | tail -1", say_result = true } ]
```

To keep your computer sane, a chain of rules triggering each other stops after 10 steps, and at most 60 rules can fire per minute.
*What do you see?* shows how many rules you have, the last ones that fired and the counters.

**Built a nice circuit? Share it by opening an issue or a pull request!**

## What he does

- **Lives on all your screens**: walks from one to the next when they're side by side, falls into them when they're lower, and sometimes teleports in a cloud of sparkles.
- **Climbs on windows**: jumps onto the top edge of nearby windows. If the window moves or closes, he falls.
- **Only talks if you look for him**: he answers when you pet him, wake him, pick him up or use the menu. On his own he says nothing.
- **Knows what you're doing**: when you pet him he may comment on the app you're using ("Nice code!", "So many tabs...").
- **Notices when you come back**: if you don't touch the mouse and keyboard for 5 minutes, or lock the screen, he falls asleep waiting for you. When you come back he wakes up and does a happy hop with little hearts, three if you were away more than half an hour. Without saying a word.
- **Dresses up for the holidays**: from December 1st to January 6th he wears a Santa hat, and from October 25th to November 1st a witch hat. Then he takes them off by himself.

If you'd like him chattier, untick *Settings → Only talk when I interact with you*: then he says hi, comments, and reminds you to take breaks after 90 minutes of work.

## When he steps aside

Byte doesn't disappear: when he'd be in the way he goes to **sleep in a corner**, on a screen you're not working on (or, if you only have one, on the side opposite the active window). He stays there on his back, still and quiet, and keeps you company anyway. When you're done he wakes up by himself.

| Situation | When |
|---|---|
| Video (browser or player) | Only if the app in front is actually playing something (MPRIS), so it doesn't trigger by mistake while you browse |
| Full-screen apps, games | Always. Only exception: if you have a single screen and the full-screen app covers it, he disappears, otherwise he'd sleep on top of your video |
| "Do Not Disturb" (GNOME and KDE) | Always. Timers still ring, but where he is |
| You've been working for a few minutes (editor, terminal, office, graphics) | After 3 minutes of continuous work |
| **Focus** session (25/50/90 min from the menu, or by typing `focus 40`) | For the whole session; at the end he wakes up and tells you to take a break |

If you touch him while he sleeps he wakes up and answers you, then goes back to sleep.

During **focus** there's a little bar next to Byte that slowly empties (it turns yellow in the last 5 minutes). To know exactly how much time is left:
- click him: he tells you without waking up;
- type `how long left?`;
- or look at the *Focus* menu, where you can also end it early. If you'd rather he really disappeared, untick *Settings → When you step aside, sleep in a corner*.

Each of these can be turned off in *Settings*. To find out why Byte is sleeping or hiding:

```bash
byte-pet --status
```

To wake him before the end of focus: `byte-pet --show`. To quit him: `byte-pet --quit`.

## What he learns

- **Favourite behaviours**: every action (walking, sliding, waving, climbing, changing screens...) has a weight that goes up when you pet him and down when you drag him away.
- **Your habits**: he notes the hours you interact with him and is livelier at those hours.
- **The apps you use**: minutes per app, only the name.
- **Character**: affection and energy grow slowly.
- **Rhythm**: he gets tired while awake, recharges by sleeping, and is sleepier at night.
- **How many times he welcomed you** back.

## Characters and accessories

![Characters and accessories](docs/accessori.png)

From the *Skin* menu you can choose:

- **Byte**, the classic penguin;
- **Byte aurora**, with the colours of the northern lights;
- **Bit**, a little robot with an antenna;
- **Nibble**, a ginger tabby cat.

From the *Accessories* menu you choose what he wears, on **any** character:

| Slot | Accessories |
|---|---|
| Head | Wool beanie, Crown, **Santa hat** (Dec 1 – Jan 6), **Witch hat** (Oct 25 – Nov 1) |
| Eyes | Sunglasses |
| Neck | Red scarf, Bow tie |

Seasonal accessories only appear in the menu during their period. With the slot on *Automatic* Byte puts them on by himself and takes them off when the holiday is over. Turn them off in *Settings → Seasonal outfits*.

To make your own character, put a JSON file in Byte's `skins/` folder (on Linux `~/.local/share/byte/skins/`):

```json
{
  "name": "Il mio pinguino",
  "name_en": "My penguin",
  "author": "you",
  "palette": {"B": "#3a2e6e", "O": "#ff6fa8"},
  "frames": {}
}
```

- **`palette`** changes the colours: `K` outline, `B` body, `W` belly, `E` pupils, `O` beak and feet, `G` closed eyes, `P` cheeks. You can add new letters.
- **`frames`** can redraw the frames (`idle`, `blink`, `walk1`, `walk2`, `sleep`, `happy`, `dragged`, `slide`). Each is a grid of 16 rows of 16 characters, with `.` for transparent. Missing ones are taken from Byte.
- **`name_en`** is optional: the name shown when Byte speaks English.

If you redraw the frames, also add `"anchors"`, i.e. where the head, eyes and neck are (column, row), so accessories are placed correctly:

```json
"anchors": {"default": {"head": [8, 3], "eyes": [8, 4], "neck": [7, 8]}, "slide": {"head": [12, 11]}}
```

A complete character example: [`nibble.json`](byte_pet/skins/nibble.json).

### Making an accessory

A JSON file in Byte's `accessories/` folder (on Linux `~/.local/share/byte/accessories/`):

```json
{
  "name": "Cappello da cowboy",
  "name_en": "Cowboy hat",
  "slot": "head",
  "anchor": [5, 3],
  "palette": {"M": "#8a5a2b", "m": "#5e3c1c"},
  "grid": ["...MMMM...", "...MMMM...", "..MMMMMM..", "mmmmmmmmmm"],
  "season": {"from": "07-01", "to": "08-31"}
}
```

`anchor` is the point of the accessory that goes on the character's head (or eyes, or neck). `season` is optional: if present, the accessory only exists on those dates (month-day). Examples in [`byte_pet/accessories/`](byte_pet/accessories/).

**Pull requests with new characters and accessories are welcome!**

## Local AI (optional)

If you use [Ollama](https://ollama.com), Byte makes up his own phrases and understands freer requests:

```bash
ollama pull llama3.2:1b
```

Then turn on *Settings → Phrases from local AI*. Byte talks **only** to a server on `localhost`: no cloud. Model and address can be changed in Byte's `config.json`.

## Privacy

- No internet connection (Ollama, if you turn it on, only on `localhost`).
- Never window titles, text, keystrokes or screenshots.
- Memory in a readable JSON file. See it with *What do you remember?* and delete it with *Forget everything*.
- On Windows and macOS Byte only reads the name of the app in front and the position of the windows: on macOS this doesn't need any special permission (neither "Screen Recording" nor "Accessibility").
- Rules only do what you write in your own file, and commands only run after you approve them.

Where Byte's files are (settings, memory, rules):

| System | Folder |
|---|---|
| Linux | `~/.config/byte/` and `~/.local/share/byte/` |
| macOS | `~/Library/Application Support/Byte/` |
| Windows | `%APPDATA%\Byte\` |

## Autostart

Byte only runs while he's on: to have him start by himself every time you log in, turn on autostart from the menu (*Settings → Start at login*) or from the terminal:

```bash
byte-pet --autostart on     # off to remove it
```

On Linux this creates `~/.config/autostart/byte-pet.desktop` (or `io.github.bytepet.Byte.desktop` with Flatpak), on macOS a LaunchAgent, on Windows an entry in the registry. It starts the same Byte you're using, even if you installed it in a venv.

## Structure

```
byte_pet/
  sprites.py      16x16 pixel art written as character grids
  skins.py        loading and checking skins
  brain.py        decisions, learning, memory
  world.py        screens, windows, gravity
  watchers.py     who watches the desktop, depending on the system
  desktop.py      Linux: GNOME, KDE, X11, video, Do Not Disturb, are you there?
  watch_windows.py  Windows: apps and windows with the system API (ctypes)
  watch_mac.py    macOS: apps and windows with Quartz (pyobjc)
  system.py       sounds, notifications, battery, opening files: for each system
  attention.py    when to step aside (sleep in a corner or disappear)
  i18n.py         language (Italian or English)
  lang_en.py      the English texts
  llm.py          phrases from Ollama (optional)
  assistant.py    timers, reminders, list, notes, maths
  accessories.py  accessories on any character
  rules.py        the "when → if → then" rules
  autostart.py    start at login
  pet.py          window, animations, mouse, menus
  gnome-extension/  the "Byte helper" extension
  kwin/           the KDE script
  skins/          characters
  accessories/    hats, glasses, scarves (seasonal ones too)
packaging/flatpak/  manifest, icons, store listing
packaging/pyinstaller/  recipe for Byte.exe and Byte.app
tests/            tests (run on Linux, Windows and macOS on every push)
```

The code (comments and names) is in Italian; the texts Byte shows are translated in [`lang_en.py`](byte_pet/lang_en.py). To add a sentence, write it in Italian inside `_()` and add its translation there: a test checks that none are missing.

To build the packages yourself: `pip install . pyinstaller && pyinstaller --noconfirm packaging/pyinstaller/byte.spec`.
For the tests: `pip install -e ".[test]" && pytest`.

## Notes on Linux

- On Wayland Byte uses XWayland, because there windows can't move by themselves. If Qt complains about the `xcb` plugin, install `libxcb-cursor0`.
- On HiDPI screens Byte scales up by himself.
- On other Wayland desktops (Sway, Hyprland...) the basic features work, but Byte doesn't know which app you're using (help welcome!).
- With Flatpak on GNOME, "Do Not Disturb" is only visible with the extension installed.

## Notes on Windows and macOS

- "Do Not Disturb" (Focus on macOS, Focus assist on Windows) isn't visible yet: the systems don't tell apps about it.
- Videos are recognised when a player (VLC, IINA, ...) is in front or when an app is in full screen.
- Rule `command` actions use `cmd.exe` on Windows and `/bin/sh` on macOS.
- On Windows, rule `sound` actions only play `.wav` files.

## Ideas for the future

- [ ] Support for Sway and Hyprland
- [ ] Publishing on Flathub
- [x] Recurring timers (with rules: `when = "time"`)
- [ ] Graphical rule editor, with blocks to connect
- [ ] More accessories from the community
- [ ] More languages
