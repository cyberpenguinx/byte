# 🐧 Byte

**Un pinguino in pixel art che vive sul tuo desktop, impara a conoscerti e sa quando farsi da parte.**

![Byte e i suoi amici](docs/personaggi.png)

Byte cammina lungo il fondo degli schermi, salta sulle finestre, scivola sulla pancia e quando è stanco si addormenta sdraiato a pancia in su, con la bollicina che gli esce dal becco.

![Byte che dorme](docs/pisolino.png)
E fa anche l'**assistente**: fai doppio click e chiedigli un timer, un promemoria o di segnarsi una cosa da fare.
Ma soprattutto **impara**: ogni volta che lo accarezzi, fa più spesso quello che stava facendo.
E **non ti disturba**: parla solo quando interagisci con lui, e quando lavori, guardi un video o giochi va a dormire in un angolo.

## Installazione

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
| **Click destro** | Menu: chiedi a Byte, pisolino, cambia schermo, concentrazione, skin, accessori, **impostazioni**, *Cosa ricordi?*, *Cosa vedi?* |

## Byte assistente

Fai doppio click su Byte (o *Click destro → Chiedi a Byte*) e scrivi in italiano:

| Scrivi | Cosa fa |
|---|---|
| `timer 10 minuti pasta` · `tra 5 minuti uova` · `timer 1 ora e mezza` | Parte un timer |
| `ricordami alle 17 di chiamare Marco` · `ricordami domani alle 9 della riunione` · `ricordami tra 20 minuti di uscire` | Promemoria |
| `quanto manca?` · `annulla timer pasta` · `annulla tutti i timer` | Timer attivi |
| `aggiungi latte` · `cosa devo fare?` · `fatto latte` · `svuota lista` | Lista delle cose da fare |
| `nota idea per il progetto` · `leggi note` | Note veloci |
| `quanto fa 23*4` · `che ore sono` · `che giorno è` | Calcoli, ora e data |
| `aiuto` | L'elenco di tutto questo |

Quando un timer scade, Byte suona, corre sullo schermo dove stai lavorando e salta con il fumetto finché non lo tocchi.
Se in quel momento è nascosto ti arriva una notifica di sistema, e Byte te lo ricorda appena riappare.
Timer e promemoria restano salvati anche se chiudi Byte.

Con l'IA locale attiva (vedi sotto) capisce anche frasi più libere, come «fra un quarto d'ora devo togliere la torta dal forno».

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
| Sessione di **Concentrazione** (25/50/90 min, dal menu) | Per tutta la sessione; alla fine si sveglia e ti dice di fare una pausa |

Se lo tocchi mentre dorme si sveglia e ti risponde, poi torna a dormire. Se preferisci che sparisca davvero, togli la spunta da *Impostazioni → Quando ti fai da parte, dormi in un angolo*.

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
- Memoria in un JSON leggibile, `~/.local/share/byte/memory.json`. La vedi con *Cosa ricordi?* e la cancelli con *Dimentica tutto*.

## Avvio automatico

*Impostazioni → Avvia all'accesso* crea `~/.config/autostart/byte-pet.desktop` (o `io.github.bytepet.Byte.desktop` con Flatpak).

## Struttura

```
byte_pet/
  sprites.py      pixel art 16x16 scritta come griglie di caratteri
  skins.py        caricamento e controllo delle skin
  brain.py        decisioni, apprendimento, memoria
  world.py        schermi, finestre, gravità
  desktop.py      cosa succede sul desktop (GNOME, KDE, X11, video, Non disturbare, ci sei?)
  attention.py    quando farsi da parte (dormire in un angolo o sparire)
  llm.py          frasi da Ollama (facoltativo)
  assistant.py    timer, promemoria, lista, note, calcoli
  accessories.py  accessori su qualsiasi personaggio
  pet.py          finestra, animazioni, mouse, menu
  gnome-extension/  l'estensione «Byte helper»
  kwin/           lo script per KDE
  skins/          personaggi
  accessories/    cappelli, occhiali, sciarpe (anche di stagione)
packaging/flatpak/  manifest, icone, scheda per gli store
```

## Note su Linux

- Su Wayland Byte usa XWayland, perché lì le finestre non possono spostarsi da sole. Se Qt si lamenta del plugin `xcb`, installa `libxcb-cursor0`.
- Sugli schermi HiDPI Byte si ingrandisce da solo.
- Su altri desktop Wayland (Sway, Hyprland...) le funzioni base vanno, ma Byte non sa quale app usi (aiuti benvenuti!).
- Con Flatpak su GNOME, «Non disturbare» si vede solo con l'estensione installata.

## Idee per il futuro

- [ ] Supporto per Sway e Hyprland
- [ ] Pubblicazione su Flathub
- [ ] Timer ricorrenti («ogni giorno alle 13 ricordami di pranzare»)
- [ ] Altri accessori della community
