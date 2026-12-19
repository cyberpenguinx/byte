# 🐧 Byte

**Italiano** · [English](README.en.md)

**Un pinguino in pixel art che vive sul tuo desktop, impara a conoscerti e sa quando farsi da parte.**

Funziona su **Linux**, **Windows** e **macOS**, in **italiano** e in **inglese**.

[![CI](https://github.com/cyberpenguinx/byte/actions/workflows/ci.yml/badge.svg)](https://github.com/cyberpenguinx/byte/actions/workflows/ci.yml)

![Byte e i suoi amici](docs/personaggi.png)

Byte cammina lungo il fondo degli schermi, salta sulle finestre, scivola sulla pancia e quando è stanco si addormenta sdraiato a pancia in su, con la bollicina che gli esce dal becco.

![Byte che dorme](docs/pisolino.png)
E fa anche l'**assistente**: fai doppio click e chiedigli un timer, un promemoria o di segnarsi una cosa da fare.
Ma soprattutto **impara**: ogni volta che lo accarezzi, fa più spesso quello che stava facendo.
E **non ti disturba**: parla solo quando interagisci con lui, e quando lavori, guardi un video o giochi va a dormire in un angolo.

## Installazione

### Windows

Scarica **`Byte.exe`** dalle [Release](https://github.com/cyberpenguinx/byte/releases) e aprilo: è un file unico, non serve installare niente.
Byte compare sul desktop e ha un'icona vicino all'orologio (da lì lo richiami o lo chiudi).

Al primo avvio Windows potrebbe mostrare «Windows ha protetto il PC», perché l'app non è firmata: clicca **Ulteriori informazioni → Esegui comunque**.

### macOS

Scarica **`Byte-macOS.zip`** dalle [Release](https://github.com/cyberpenguinx/byte/releases), estrailo e trascina **Byte** in *Applicazioni*.
Byte non ha l'icona nel Dock: lo trovi nella barra dei menu in alto.

L'app non è firmata da Apple, quindi la prima volta: **tasto destro su Byte → Apri → Apri** (oppure *Impostazioni di Sistema → Privacy e sicurezza → Apri comunque*).
Il pacchetto è per i Mac con chip Apple (M1 e successivi); sui Mac Intel installalo con `pipx` (sotto).

### Linux (e anche Windows e macOS, con Python)

```bash
pipx install git+https://github.com/cyberpenguinx/byte
byte-pet
```

Con Flatpak (il manifest è in `packaging/flatpak/`):

```bash
flatpak install flathub org.kde.Sdk//6.10 io.qt.PySide.BaseApp//6.10
flatpak-builder --user --install --force-clean build packaging/flatpak/io.github.bytepet.Byte.yml
flatpak run io.github.bytepet.Byte
```

Oppure dal codice:

```bash
git clone https://github.com/cyberpenguinx/byte byte && cd byte
python3 -m venv .venv
.venv/bin/pip install -e .
.venv/bin/byte-pet
```

### Lingua

Byte parla italiano se il sistema è in italiano, se no inglese.
Per sceglierla tu: *Click destro → Impostazioni → Lingua / Language*.
I comandi li capisce in tutte e due le lingue, qualunque sia quella in cui parla.

### Su GNOME: l'estensione «Byte helper» (consigliata)

Su Wayland nessun programma può sapere da solo quale app stai usando o dove sono le finestre.
Byte include una piccola estensione GNOME che glielo dice:

```bash
byte-pet --install-gnome-helper
```

Poi esci e rientra nella sessione. Senza estensione Byte funziona lo stesso, ma non può camminare sulle finestre, reagire alle app o capire quando sei a schermo intero.

L'estensione condivide **solo** il nome dell'app (es. `firefox`, `code`), i rettangoli delle finestre e se «Non disturbare» è attivo: niente titoli, niente contenuti.

### Su KDE Plasma

Non serve installare niente. All'avvio Byte carica da solo un piccolo script KWin ([`byte_pet/kwin/main.js`](byte_pet/kwin/main.js)), che gli manda nome dell'app e rettangoli delle finestre, e lo toglie quando si chiude. Funziona con Plasma 5 e 6.

## Come si gioca

| Azione | Cosa succede |
|---|---|
| **Doppio click** | Si apre un fumetto: scrivi a Byte (vedi «Byte assistente») |
| **Click** | Lo accarezzi: cuoricini, e l'azione di prima diventa più probabile |
| **Trascina** | Lo sposti (e lui se ne ricorda); quando lo lasci cade giù, magari su una finestra |
| **Click mentre dorme** | Lo svegli |
| **Click destro** | Menu: chiedi a Byte, pisolino, cambia schermo, concentrazione, skin, accessori, **regole**, **impostazioni**, *Cosa ricordi?*, *Cosa vedi?* |

## Byte assistente

Fai doppio click su Byte (o *Click destro → Chiedi a Byte*) e scrivi in italiano:

| Scrivi | Cosa fa |
|---|---|
| `timer 10 minuti pasta` · `tra 5 minuti uova` · `timer 1 ora e mezza` | Parte un timer |
| `ricordami alle 17 di chiamare Marco` · `ricordami domani alle 9 della riunione` · `ricordami tra 20 minuti di uscire` | Promemoria |
| `quanto manca?` · `annulla timer pasta` · `annulla tutti i timer` | Timer attivi (e quanto manca alla fine della concentrazione) |
| `concentrazione 50` · `voglio concentrarmi per mezz'ora` · `basta concentrazione` | Concentrazione |
| `aggiungi latte` · `cosa devo fare?` · `fatto latte` · `svuota lista` | Lista delle cose da fare |
| `nota idea per il progetto` · `leggi note` | Note veloci |
| `quanto fa 23*4` · `che ore sono` · `che giorno è` | Calcoli, ora e data |
| `aiuto` | L'elenco di tutto questo |

Quando un timer scade, Byte suona, corre sullo schermo dove stai lavorando e salta con il fumetto finché non lo tocchi.
Se in quel momento è nascosto ti arriva una notifica di sistema, e Byte te lo ricorda appena riappare.
Timer e promemoria restano salvati anche se chiudi Byte.

Con l'IA locale attiva (vedi sotto) capisce anche frasi più libere, come «fra un quarto d'ora devo togliere la torta dal forno».

## Regole: Byte come la redstone

Con le regole programmi Byte: **quando** succede qualcosa, **se** valgono certe condizioni, **allora** fa delle azioni.
Sono pezzi semplici, come leve, comparatori e pistoni, ma con i contatori, le attese e le regole che ne accendono altre ci costruisci quasi tutto.

*Click destro → Regole → Apri il file delle regole* crea `~/.config/byte/regole.toml` con qualche esempio. Modificalo, salva, e Byte lo rilegge subito. Se sbagli qualcosa te lo dice e intanto continua a usare le regole di prima.

Le regole si possono scrivere anche in inglese (`[[rule]]`, `when`, `then`, `say`...): l'elenco completo è nel [README in inglese](README.en.md#rules-byte-like-redstone).

```toml
[[regola]]
nome = "Si lavora"
quando = "app"
app = "code"
se = { ore = "9-18", giorni = "lun-ven" }
allora = [
  { accessorio = "occhiali" },
  { dici = "Si lavora! Ti tengo il tempo." },
  { timer = "50 min", etichetta = "pausa" },
]

[[regola]]
nome = "Caffè"
quando = "frase"            # quando scrivi a Byte (doppio click) una frase con «caffè»
parole = ["caffè"]
allora = [
  { contatore = "caffè", aggiungi = 1 },
  { dici = "Caffè numero {contatore:caffè} di oggi!" },
]

[[regola]]
nome = "Troppi caffè"
quando = "contatore"
contatore = "caffè"
arriva_a = 4
allora = [ { salta = 3 }, { dici = "Basta caffè, bevi dell'acqua!" } ]
```

### Quando (ingressi)

| `quando =` | Scatta | Parametri |
|---|---|---|
| `avvio` | quando Byte si accende | |
| `ora` | ogni giorno a un'ora | `alle = "13:00"` |
| `ogni` | ogni N minuti | `minuti = 30` |
| `app` / `lasci_app` | quando passi a un'app / la lasci | `app = "firefox"` oppure `categoria = "code"` (code, terminal, office, design, browser, video, game, chat) |
| `riproduzione_inizia` / `riproduzione_finisce` | quando parte o si ferma un video o la musica | `app = "spotify"` (facoltativo) |
| `non_disturbare_attivo` / `non_disturbare_spento` | quando accendi o spegni «Non disturbare» | |
| `vai_via` / `torni` | quando non tocchi il PC per 5 minuti / quando torni | `dopo_minuti = 30` (per `torni`) |
| `click` | quando accarezzi Byte | |
| `frase` | quando scrivi a Byte | `frasi = ["buongiorno"]` (frase esatta) o `parole = ["caffè"]` |
| `timer_scaduto` | quando scade un timer o un promemoria | `etichetta = "pasta"` (facoltativo) |
| `file_nuovo` | quando compare un file in una cartella | `cartella = "~/Scaricati"`, `estensione = ".pdf"` (facoltativo) |
| `batteria_bassa` | quando la batteria scende sotto una soglia | `sotto = 20` |
| `carica_collegata` / `carica_scollegata` | quando attacchi o stacchi il caricatore | |
| `contatore` | quando un contatore arriva a un valore | `contatore = "caffè"`, `arriva_a = 4` |
| `manuale` | solo dal menu *Regole* (diventa un pulsante ▶) o da un'altra regola | |

### Se (condizioni, facoltative)

```toml
se = { ore = "9-18", giorni = "lun-ven", app = "firefox", categoria = "code",
       non_disturbare = false, in_carica = true, contatore = ["caffè >= 2", "pause < 3"] }
```

`ore` può anche passare la mezzanotte (`"22-6"`). `giorni` accetta `"lun-ven"`, `"sab,dom"` o una lista.

### Allora (uscite)

Una lista di azioni, eseguite in ordine:

| Azione | Cosa fa |
|---|---|
| `{ dici = "testo", secondi = 5 }` | Byte lo dice nel fumetto |
| `{ salta = 3 }` · `{ festa = true }` | salta / cuoricini e salti di gioia |
| `{ dormi = true }` · `{ sveglia = true }` | si addormenta / si sveglia |
| `{ vai_schermo = true }` | va su un altro schermo |
| `{ accessorio = "corona" }` · `{ accessorio = "none", slot = "eyes" }` | mette o toglie un accessorio |
| `{ skin = "nibble" }` | cambia personaggio |
| `{ suono = true }` · `{ suono = "~/suoni/ding.ogg" }` | suono della sveglia / un file audio |
| `{ notifica = "testo" }` | notifica di sistema |
| `{ timer = "10 min", etichetta = "pasta" }` | fa partire un timer (che poi può accendere `timer_scaduto`) |
| `{ apri = "https://…" }` · `{ apri = "~/Documenti" }` | apre un sito, un file o una cartella |
| `{ contatore = "caffè", aggiungi = 1 }` · `{ contatore = "caffè", imposta = 0 }` | memoria: i contatori restano anche se chiudi Byte |
| `{ aspetta = "5 min" }` | aspetta prima delle azioni successive (il ripetitore della redstone) |
| `{ esegui_regola = "nome" }` | accende un'altra regola (il cavo) |
| `{ comando = "…", dici_risultato = true }` | esegue un comando (vedi sotto) |

Nelle frasi puoi usare `{ora}`, `{data}`, `{app}`, `{file}`, `{etichetta}`, `{minuti}`, `{batteria}`, `{testo}` e `{contatore:nome}`.

### Comandi: con un po' di attenzione

Un'azione `comando` può fare **qualsiasi cosa** faccia il tuo PC, quindi:

- la prima volta (e ogni volta che lo cambi) Byte te lo mostra e lo esegue solo se premi **Approva**;
- i comandi girano solo se il file delle regole è tuo e nessun altro utente può modificarlo;
- i dati dell'evento (app, nome del file, frase...) arrivano al comando solo come variabili d'ambiente (`$BYTE_EVENTO`, `$BYTE_APP`, `$BYTE_FILE`, `$BYTE_ETICHETTA`, `$BYTE_TESTO`), mai dentro il testo del comando;
- dopo 60 secondi un comando che non ha finito viene fermato.

```toml
[[regola]]
nome = "Spazio libero"
quando = "frase"
frasi = ["quanto spazio ho"]
allora = [ { comando = "df -h --output=avail / | tail -1", dici_risultato = true } ]
```

Per non far impazzire il PC, una regola che ne accende altre a catena si ferma dopo 10 passaggi, e in tutto possono scattare al massimo 60 regole al minuto.
*Cosa vedi?* mostra quante regole hai, le ultime scattate e i contatori.

**Hai costruito un circuito bello? Condividilo aprendo una issue o una pull request!**

## Cosa fa

- **Vive su tutti gli schermi**: cammina dall'uno all'altro quando sono affiancati, ci cade dentro quando sono più in basso e a volte si teletrasporta con una nuvola di scintille.
- **Sale sulle finestre**: salta sul bordo alto delle finestre vicine. Se la finestra si sposta o si chiude, cade giù.
- **Parla solo se lo cerchi**: risponde quando lo accarezzi, lo svegli, lo prendi in braccio o usi il menu. Da solo non dice niente.
- **Sa cosa stai facendo**: quando lo accarezzi può commentare l'app che usi ("Bel codice!", "Quante schede...").
- **Si accorge di quando torni**: se non tocchi mouse e tastiera per 5 minuti, o blocchi lo schermo, si addormenta ad aspettarti. Quando torni si sveglia e fa un saltello di gioia con i cuoricini, tre se sei stato via più di mezz'ora. Senza dire una parola.
- **Si veste per le feste**: dal 1° dicembre all'Epifania mette il berretto di Natale, e dal 25 ottobre al 1° novembre il cappello da strega. Poi se li toglie da solo.

Se lo preferisci chiacchierone, togli la spunta da *Impostazioni → Parla solo quando interagisco con te*: allora saluta, commenta e ti ricorda le pause dopo 90 minuti di lavoro.

## Quando si fa da parte

Byte non sparisce: quando ci sarebbe da disturbare va a **dormire in un angolo**, su uno schermo dove non stai lavorando (o, se ne hai uno solo, dal lato opposto alla finestra attiva). Resta lì a pancia in su, fermo e zitto, e ti fa compagnia lo stesso. Quando hai finito si sveglia da solo.

| Situazione | Quando |
|---|---|
| Video (browser o player) | Solo se l'app in primo piano sta davvero riproducendo qualcosa (MPRIS), quindi non scatta per sbaglio mentre navighi |
| App a schermo intero, giochi | Sempre. Unica eccezione: se hai un solo schermo e l'app a schermo intero lo occupa, sparisce, se no dormirebbe sopra al tuo video |
| «Non disturbare» (GNOME e KDE) | Sempre. I timer suonano comunque, ma sul posto |
| Lavori da qualche minuto (editor, terminale, office, grafica) | Dopo 3 minuti di lavoro continuo |
| Sessione di **Concentrazione** (25/50/90 min dal menu, o scrivendogli `concentrazione 40`) | Per tutta la sessione; alla fine si sveglia e ti dice di fare una pausa |

Se lo tocchi mentre dorme si sveglia e ti risponde, poi torna a dormire.

Durante la **concentrazione** accanto a Byte c'è una barretta che si svuota piano piano (diventa gialla negli ultimi 5 minuti). Per sapere esattamente quanto manca:
- cliccalo: te lo dice senza svegliarsi;
- scrivigli `quanto manca?`;
- oppure guarda il menu *Concentrazione*, dove puoi anche terminarla prima. Se preferisci che sparisca davvero, togli la spunta da *Impostazioni → Quando ti fai da parte, dormi in un angolo*.

Ognuna si può spegnere da *Impostazioni*. Per sapere perché Byte dorme o si è nascosto:

```bash
byte-pet --status
```

Per svegliarlo prima della fine della concentrazione: `byte-pet --show`. Per chiuderlo: `byte-pet --quit`.

## Cosa impara

- **Comportamenti preferiti**: ogni azione (camminare, scivolare, salutare, arrampicarsi, cambiare schermo...) ha un peso che sale con le coccole e scende quando lo trascini via.
- **Le tue abitudini**: si segna in che ore interagisci con lui e in quelle ore è più vivace.
- **Le app che usi**: quanti minuti per app, solo il nome.
- **Carattere**: affetto ed energia crescono piano piano.
- **Ritmo**: si stanca da sveglio, si ricarica dormendo, di notte ha più sonno.
- **Quante volte ti ha accolto** al tuo ritorno.

## Personaggi e accessori

![Personaggi e accessori](docs/accessori.png)

Dal menu *Skin* puoi scegliere:

- **Byte**, il pinguino classico;
- **Byte aurora**, con i colori dell'aurora boreale;
- **Bit**, un robottino con l'antenna;
- **Nibble**, un gatto rosso tigrato.

Dal menu *Accessori* scegli cosa indossa, su **qualsiasi** personaggio:

| Slot | Accessori |
|---|---|
| Testa | Berretto di lana, Corona, **Berretto di Natale** (1 dic – 6 gen), **Cappello da strega** (25 ott – 1 nov) |
| Occhi | Occhiali da sole |
| Collo | Sciarpa rossa, Papillon |

Gli accessori di stagione compaiono nel menu solo nel loro periodo. Con lo slot su *Automatico* Byte se li mette da solo e se li toglie quando la festa finisce. Si spengono da *Impostazioni → Vestiti di stagione*.

Per farne una tua, metti un file JSON in `~/.local/share/byte/skins/`:

```json
{
  "name": "Il mio pinguino",
  "name_en": "My penguin",
  "author": "tu",
  "palette": {"B": "#3a2e6e", "O": "#ff6fa8"},
  "frames": {}
}
```

- **`palette`** cambia i colori: `K` contorno, `B` corpo, `W` pancia, `E` pupille, `O` becco e zampe, `G` occhi chiusi, `P` guance. Puoi aggiungere lettere nuove.
- **`frames`** può ridisegnare i fotogrammi (`idle`, `blink`, `walk1`, `walk2`, `sleep`, `happy`, `dragged`, `slide`). Ognuno è una griglia di 16 righe da 16 caratteri, con `.` per il trasparente. Quelli che mancano vengono presi da Byte.

Se ridisegni i fotogrammi, aggiungi anche `"anchors"`, cioè dove sono testa, occhi e collo (colonna, riga), così gli accessori si posizionano giusti:

```json
"anchors": {"default": {"head": [8, 3], "eyes": [8, 4], "neck": [7, 8]}, "slide": {"head": [12, 11]}}
```

Esempio di personaggio completo: [`nibble.json`](byte_pet/skins/nibble.json).

### Fare un accessorio

Un file JSON in `~/.local/share/byte/accessories/`:

```json
{
  "name": "Cappello da cowboy",
  "slot": "head",
  "anchor": [5, 3],
  "palette": {"M": "#8a5a2b", "m": "#5e3c1c"},
  "grid": ["...MMMM...", "...MMMM...", "..MMMMMM..", "mmmmmmmmmm"],
  "season": {"from": "07-01", "to": "08-31"}
}
```

`anchor` è il punto dell'accessorio che va sulla testa (o sugli occhi, o sul collo) del personaggio. `season` è facoltativo: se c'è, l'accessorio esiste solo in quelle date (mese-giorno). Esempi in [`byte_pet/accessories/`](byte_pet/accessories/).

**Le pull request con personaggi e accessori nuovi sono benvenute!**

## IA locale (facoltativo)

Se usi [Ollama](https://ollama.com), Byte si inventa le frasi da solo e capisce richieste più libere:

```bash
ollama pull llama3.2:1b
```

Poi attiva *Impostazioni → Frasi con IA locale*. Byte parla **solo** con un server su `localhost`: niente cloud. Modello e indirizzo si cambiano in `~/.config/byte/config.json`.

## Privacy

- Nessuna connessione a internet (Ollama, se lo attivi, solo su `localhost`).
- Mai titoli delle finestre, testo, tasti premuti o schermate.
- Memoria in un JSON leggibile. La vedi con *Cosa ricordi?* e la cancelli con *Dimentica tutto*.
- Su Windows e macOS Byte legge solo il nome del programma in primo piano e la posizione delle finestre: su macOS questo non richiede nessun permesso speciale (né «Registrazione dello schermo» né «Accessibilità»).
- Le regole fanno solo quello che scrivi tu nel tuo file, e i comandi partono solo dopo che li hai approvati.

Dove stanno i file di Byte (impostazioni, memoria, regole):

| Sistema | Cartella |
|---|---|
| Linux | `~/.config/byte/` e `~/.local/share/byte/` |
| macOS | `~/Library/Application Support/Byte/` |
| Windows | `%APPDATA%\Byte\` |

## Avvio automatico

Byte gira solo finché è acceso: per farlo partire da solo ogni volta che entri nel desktop, attiva l'avvio automatico dal menu (*Impostazioni → Avvia all'accesso*) oppure dal terminale:

```bash
byte-pet --autostart on     # off per toglierlo
```

Crea `~/.config/autostart/byte-pet.desktop` (o `io.github.bytepet.Byte.desktop` con Flatpak), che avvia lo stesso Byte che stai usando, anche se l'hai installato in un venv.

## Struttura

```
byte_pet/
  sprites.py      pixel art 16x16 scritta come griglie di caratteri
  skins.py        caricamento e controllo delle skin
  brain.py        decisioni, apprendimento, memoria
  world.py        schermi, finestre, gravità
  watchers.py     chi guarda il desktop, a seconda del sistema
  desktop.py      Linux: GNOME, KDE, X11, video, Non disturbare, ci sei?
  watch_windows.py  Windows: app e finestre con le API di sistema (ctypes)
  watch_mac.py    macOS: app e finestre con Quartz (pyobjc)
  system.py       suoni, notifiche, batteria, aprire file: per ogni sistema
  attention.py    quando farsi da parte (dormire in un angolo o sparire)
  i18n.py         lingua (italiano o inglese)
  lang_en.py      i testi in inglese
  llm.py          frasi da Ollama (facoltativo)
  assistant.py    timer, promemoria, lista, note, calcoli
  accessories.py  accessori su qualsiasi personaggio
  rules.py        le regole «quando → se → allora»
  autostart.py    avvio automatico all'accesso
  pet.py          finestra, animazioni, mouse, menu
  gnome-extension/  l'estensione «Byte helper»
  kwin/           lo script per KDE
  skins/          personaggi
  accessories/    cappelli, occhiali, sciarpe (anche di stagione)
packaging/flatpak/  manifest, icone, scheda per gli store
packaging/pyinstaller/  ricetta per Byte.exe e Byte.app
tests/            test (girano su Linux, Windows e macOS a ogni push)
```

Per aggiungere una frase: scrivila in italiano dentro `_()` e mettine la traduzione in [`lang_en.py`](byte_pet/lang_en.py); un test controlla che non ne manchi nessuna.

Per costruire i pacchetti da solo: `pip install . pyinstaller && pyinstaller --noconfirm packaging/pyinstaller/byte.spec`.
Per i test: `pip install -e ".[test]" && pytest`.

## Note su Linux

- Su Wayland Byte usa XWayland, perché lì le finestre non possono spostarsi da sole. Se Qt si lamenta del plugin `xcb`, installa `libxcb-cursor0`.
- Sugli schermi HiDPI Byte si ingrandisce da solo.
- Su altri desktop Wayland (Sway, Hyprland...) le funzioni base vanno, ma Byte non sa quale app usi (aiuti benvenuti!).
- Con Flatpak su GNOME, «Non disturbare» si vede solo con l'estensione installata.

## Note su Windows e macOS

- «Non disturbare» (Focus su macOS, Assistente notifiche su Windows) per ora non si vede: i sistemi non lo dicono alle app.
- I video si riconoscono quando un player (VLC, IINA, ...) è in primo piano o quando un'app è a schermo intero.
- Le azioni `comando` delle regole usano `cmd.exe` su Windows e `/bin/sh` su macOS.
- Su Windows le azioni `suono` delle regole suonano solo file `.wav`.

## Idee per il futuro

- [ ] Supporto per Sway e Hyprland
- [ ] Pubblicazione su Flathub
- [x] Timer ricorrenti (con le regole: `quando = "ora"`)
- [ ] Editor grafico delle regole, con i blocchi da collegare
- [ ] Altri accessori della community
- [ ] Altre lingue
