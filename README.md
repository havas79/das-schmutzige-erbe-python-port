# Das Schmutzige Erbe (Das Erbe 2), Python port: User Manual

*Das Schmutzige Erbe* ("The Dirty Inheritance") is a German point-and-click adventure, released for the Amiga in 1993.
It is the sequel to the 1992 *Das Erbe* which spearheaded the explosion of promotional games in Germany at the
time. The game has an environmental theme and carries the story on exactly where its predecessor had finished: After
successfully fulfilling the conditions of his uncle's will, the protagonist finds himself inheriting 3 million DM and
one of two keys to a mysterious safe deposit box. Now he has to find the second key and uncover his uncle's secrets,
always acting in the most environmentally friendly way as possible.

This edition runs the original Amiga game on a modern PC. It uses the original pictures, font, music and sound
effects, and it plays like the original. It adds conveniences the Amiga version never had: one-click controls, hotspot
names, an English translation, adjustable window sizes, a speed setting and saving multiple files.

The translation and picture editor is described separately in **Studio_MANUAL.md**.

*Special thanks to* [**codengine**](https://github.com/codengine/DasErbe2) *who initially ported the game to C#*

---

## Contents

1. [Installing](#1-installing)
2. [Starting the game](#2-starting-the-game)
3. [Command-line options](#3-command-line-options)
4. [The screen](#4-the-screen)
5. [Controls](#5-controls)
6. [The menus](#6-the-menus)
7. [Saving and loading](#7-saving-and-loading)
8. [Languages](#8-languages)
9. [Music and sound](#9-music-and-sound)
10. [Files the game reads and writes](#10-files-the-game-reads-and-writes)
11. [Compared with the original Amiga game](#11-compared-with-the-original-amiga-game)
12. [Troubleshooting](#12-troubleshooting)

---

## 1. Installing

The game needs:

| What | Notes |
|---|---|
| **Python 3.10 or newer** | With Tkinter (Tk 8.6), which draws the window |
| **numpy** | Install it once with `python -m pip install -r requirements.txt` |
| **The audio library** | Included for Windows and Linux. On macOS, build it once with `sh erbe2/audio/native/src/build_macos.sh` |

Where to get Python with Tkinter:

- **Windows:** the installer from python.org. You don't need administrator rights: on the first screen, untick the
  "admin privileges" / "for all users" box and the installer puts Python in your own user folder. The Python app from
  the Microsoft Store also works. The *embeddable* package does **not** work (see [Troubleshooting](#12-troubleshooting)).
- **macOS:** the installer from python.org.
- **Debian / Ubuntu:** `sudo apt install python3 python3-tk python3-numpy`.

The game data (pictures, font, music and samples) is already in the `Game` folder; nothing else needs downloading.

## 2. Starting the game

From the project folder:

```shell
python run_erbe2.py
```

`python -m erbe2` does the same. On Windows you can also double-click `run_erbe2.py` if `.py` files open with Python.

The game starts with the original intro: the title screen, the story slides and the notary reading the will. Click
to move on through the slides. Turn on **Game > Skip intro** (F4) to start straight in the city with the verb panel.

## 3. Command-line options

```text
python run_erbe2.py [--language <code>] [--integer-scaling <true|false>]
```

| Option | Values | Default | Effect |
|---|---|---|---|
| `--language` | `de`, `en`, or the code of any language added with the Studio | The language last chosen in the Language menu (German the first time) | Starts in that language **for this run only**; the saved choice in `erbe2.ini` is left alone. A text not yet translated is shown in German |
| `--integer-scaling` | `true`, `false` | `true` | Only affects fullscreen. `true` enlarges the picture by a whole number (2×, 3×, …) so every pixel is the same size, with black borders around it. `false` fills the screen as far as the picture's proportions allow, at the cost of slightly uneven pixels |

Options come in pairs (name, then value), in any order. An unknown option, a missing value or an unknown language code
prints the usage line and the game exits with code 2.

Examples:

```shell
python run_erbe2.py --language en
python run_erbe2.py --integer-scaling false --language de
```

All other preferences are set in the menus (section 6) and saved automatically.

## 4. The screen

The picture is the Amiga's 320 × 200 pixels, enlarged to the window size you choose.

- **Top: the scene.** Most rooms are wider than the screen. They scroll as Peter walks, and also when you hold the
  mouse at the left or right edge of the screen while he is standing still.
- **Text bar.** The thin line under the scene. It shows the command being built ("Use key with …"), Peter's answers,
  and (with hotspot hints on) the name of whatever you point at.
- **Bottom left: the verb panel.** Examine, Use, Go to, Open, Close, Talk to, Take, Give and Menu (the in-game menu).
- **Bottom right: the inventory.** Icons of what Peter carries.

Long texts (advice from the Federal Environment Agency, letters, conversations) open as a text page over the
bottom of the screen. Click to turn the page or close it. Conversations show their choices as lines to click.

## 5. Controls

The game offers two control schemes. **Easy controls** are on by default. Switch between them with
**Game > Easy controls** or **F3**.

### 5.1 Easy controls (default)

| You do | What happens |
|---|---|
| Point at a hotspot or inventory item | Its name appears on the text bar (needs *Hotspot hints*, on by default) |
| **Left click** on a hotspot | Peter **walks** to it (through doors and onto paths too) |
| **Double left click** | Peter **jumps** straight to the destination and acts at once, without walking there |
| **Right click** on a hotspot or item | Peter **examines** it |
| Click a verb, then a hotspot or item | The command runs at once; afterwards you are back to walking |
| **Use** or **Give** with an inventory item | The game waits for a second target ("Use key with …", "Give money to …"). Click the target, or click the same item again to use it on its own |
| **Left click** on an inventory item (no verb picked) | Starts **Use** with that item, as above |
| **Right click** while a command is being built | Cancels the command and examines what is under the pointer |
| Hold **Tab** | Every hotspot on screen gets a dotted outline and its name (needs *Hotspot hints*) |

You can click while Peter is walking: the new click replaces the old destination.

### 5.2 Original controls (Easy controls off)

These work like the Amiga original:

1. Click a verb.
2. Click the target. The text bar shows the command.
3. Click the target **again** to confirm and run the command.

For a command with two targets (Use … with …, Give … to …), each target needs two clicks. There is no right click and
no double-click jump. Clicks are ignored while Peter is walking. Hover names and the Tab labels still work if *Hotspot
hints* is on.

### 5.3 Responses on the text bar

Peter's answers ("That doesn't work.", "Ok.") stay on the text bar for **3 seconds** and then clear. While one is
showing, pointing at hotspots doesn't replace it. Picking a verb or starting another command, even a plain walk,
clears it at once. This works the same in both control schemes, and the 3 seconds are real seconds whatever the game
speed.

### 5.4 Keyboard

| Key | Effect |
|---|---|
| F1 | Hotspot hints on/off |
| F2 | Game speed: steps down 100% → 75% → 50% → 25%, then back to 100% |
| F3 | Easy controls on/off |
| F4 | Skip intro on/off |
| F5 | Music on/off |
| F6 | Sound effects on/off |
| F11 or Alt+Enter | Fullscreen on/off |
| Tab (hold) | Show all hotspots |
| Esc | Quit the game at once, without asking; anything not saved is lost |

## 6. The menus

The menu bar sits above the picture; in fullscreen it's hidden (press F11 to get it back). Every choice takes effect
immediately and is saved straight away in `erbe2.ini` (section 10), so the game starts the same way next time.

### 6.1 Game

| Item | Key | Effect |
|---|---|---|
| Restart | | Starts a new game. If a game is in progress, it asks first. Begins with the intro unless *Skip intro* is on |
| Load... | | Opens a file dialog and loads a saved game (section 7) |
| Save... | | Saves the current game to a file you choose. Greyed out during the intro and the ending |
| Hotspot hints | F1 | On: names appear on the text bar when you point at hotspots and items, and Tab labels all hotspots. Off: as in the original, no names until you build a command |
| Easy controls (one-click actions) | F3 | On: the controls of section 5.1. Off: the original controls of section 5.2 |
| Skip intro | F4 | On: Restart and game start go straight to the first scene. Switching it on during the intro jumps there immediately |
| Speed | F2 | 100% (original), 75%, 50%, 25%. See below |
| Quit | Esc | Closes the game without asking |

**Speed.** On the Amiga the game was paced by the screen refresh, 50 times a second, so 100% is the original speed
and there is nothing faster. The lower settings slow the game's clock:

- **Slowed down:** Peter's walking, all animations (the notary, the scenes) and the timing of the intro slides.
- **Not affected:** the music and sound effects (they keep their normal tempo and pitch), the mouse, menus and keys,
  the double-click jump, the 3-second responses, and text pages, which always wait for your click.

The speed can be changed at any moment and takes effect at once.

### 6.2 Graphics

| Item | Key | Effect |
|---|---|---|
| Fullscreen | F11, Alt+Enter | Fills the screen without a window frame; the menu bar is hidden. How the picture is enlarged depends on `--integer-scaling` (section 3) |
| Aspect ratio 4:3 | | Shows the 320 × 200 picture as 320 × 240, the shape it had on a period monitor (the Amiga's pixels were taller than wide). Off: square pixels, as most emulators show it |
| 1x … 8x | | Window size: the picture enlarged 1 to 8 times. Each entry shows the resulting size in pixels; sizes larger than your screen are greyed out. Picking a size leaves fullscreen |

The first time, the game picks the largest size that fits the screen, at most 4x.

### 6.3 Sound

| Item | Key | Effect |
|---|---|---|
| Music | F5 | Off silences the music; sound effects still play |
| Sound effects | F6 | Off silences the effects (clicks, the advice jingle, the inventory sound); the music still plays |

### 6.4 Language

Lists **Deutsch**, **English** and any language added with the Studio, each under its own name. Choosing one
switches everything at once: game texts, hotspot and item names, the menus and the window title. A text page that
is already open finishes in its old language. If pictures were edited for the new language, those are swapped in
too (section 8).

## 7. Saving and loading

There are two ways to save.

**The in-game menu (as in the original).** Click **Menu** in the verb panel. The game offers: save the current game,
load the saved game, continue, or quit (quitting asks Yes/No). The save always goes to the single file
**`Erbe2.GAME`** next to `run_erbe2.py`, so each save replaces the previous one.

**The Game menu (new).** **Save...** and **Load...** open a file dialog, so you can keep as many saves as you like,
under any name, in any folder. The dialog starts in the game folder and suggests `Erbe2.GAME`. If a file isn't a
valid save, the game says so and carries on.

Both ways use the same format: 166 bytes, identical to the C# reimplementation's `Erbe2.GAME`, so the two versions
can read each other's saves. A save records the room, Peter's position, the inventory and the story progress.

## 8. Languages

The game is German. English is included, and the Studio can add more languages (see MANUAL_Studio.md).

- **Choosing a language:** use the Language menu; the choice is saved. `--language` overrides it for one run.
- **Untranslated texts:** a text without a translation appears in German, so a partly translated language is still
  playable.
- **Text pages:** German appears exactly as in the original, line for line. Translations are wrapped and split
  into pages automatically to fit the 320-pixel page.
- **The font:** in translations the font gets two extras the original lacks: an apostrophe (made from the double
  quote), and a question mark with a normal width. German keeps the original font exactly; there the question mark
  has no width, which is why the German texts have an extra space after it.
- **Not translated:** words painted into the pictures, such as the verb panel, the intro credits, the fifth intro
  slide, the title logo and shop signs. The Studio can replace these pictures for a language.
- **Pictures per language:** pictures edited for a language live in `Game/Pictures/<language code>/` (for example
  `Game/Pictures/en/Menu.fdl`). While that language is chosen, the game uses them instead of the originals; every
  other picture stays original. When you switch language mid-game, the font changes at once and the current room
  reloads as soon as Peter is standing still and nothing else is going on. Nothing else changes: you keep the same
  position, inventory and progress, and any message on the text bar stays. Pictures are reloaded only if one of the
  two languages actually has edited pictures.

## 9. Music and sound

The music is the original TFMX module (`Game/Songs/mdat.Erbe2` for the songs and effects, `smpl.Erbe2` for the
instrument samples). It is synthesised live while you play, imitating the Amiga's sound chip (Paula) and the
Amiga 500's output filter, so it sounds like the real machine. The city and the countryside each have their own song,
and the sound effects are mixed in exactly as on the Amiga.

Nothing is prepared in advance and nothing is written to disk, so the game starts at once.

If no sound device is available, or the audio library can't be loaded, the game prints `Audio disabled: …` in the
console and runs silently.

## 10. Files the game reads and writes

**Reads**

| Path | Contents |
|---|---|
| `Game/Pictures/*.fdl` | The original packed pictures and sprite banks |
| `Game/Pictures/Erbe2Font.dat` | The original font |
| `Game/Pictures/<language>/` | Pictures edited for one language with the Studio (optional) |
| `Game/Songs/mdat.Erbe2`, `smpl.Erbe2` | Music and sound effects |
| `erbe2/lang/<language>.json` | Translations |

**Writes** (both next to `run_erbe2.py`)

| File | Written when | Contents |
|---|---|---|
| `erbe2.ini` | Whenever you change a menu setting | Your preferences (below) |
| `Erbe2.GAME` | When you save from the in-game menu | The save game |

`erbe2.ini` is a plain text file. You can edit it with the game closed, or delete it to go back to the defaults.

```ini
[game]
hotspot_hints = true      ; F1
easy_controls = true      ; F3
skip_intro = false        ; F4
speed = 100               ; 100, 75, 50 or 25
language = de             ; de, en, or another installed language

[graphics]
fullscreen = false        ; F11
aspect_4_3 = false
window_scale = 0          ; 1-8; 0 = largest size that fits, at most 4

[sound]
music = true              ; F5
sound_effects = true      ; F6
```

An invalid value is ignored and the default is used instead.

## 11. Compared with the original Amiga game

### 11.1 What is the same

- The story, rooms, puzzles, conversations and texts are the original's; the German texts appear line for line as
  on the Amiga.
- The graphics are the original files, shown at the original 320 × 200 with the original palettes.
- The music and effects come from the original module, played as the Amiga played them.
- The game runs at the original speed: 50 game steps a second.
- The original controls are available (Easy controls off).
- The in-game menu and the single save file `Erbe2.GAME` work as before.

### 11.2 What's new or changed

| Area | Original | This edition |
|---|---|---|
| Controls | Verb, target, confirming click; clicks ignored while walking | Easy controls by default: left click walks, right click examines, double click jumps, a verb runs at once, an item on its own starts Use. The original scheme is one switch away (F3) |
| Hotspot names | Shown only while building a command | Shown when pointing at anything; Tab outlines and names every hotspot (F1 turns this off) |
| Responses | Stayed on the text bar until the next command | Clear after 3 seconds, or as soon as you start something new |
| Intro | Always played | Can be skipped (F4) |
| Speed | Fixed | 100% (original), 75%, 50%, 25% (F2) |
| Display | One fixed screen size | Window from 1x to 8x, fullscreen, optional 4:3 monitor shape, choice of whole-number or fitted scaling |
| Sound | Always on | Music and effects can be switched off separately (F5, F6) |
| Saving | One save slot, from the in-game menu | Also Save... / Load... to any number of files; same format as the original slot |
| Language | German only | German and English included, more can be added; switchable while playing; pictures can differ per language |
| Font | No apostrophe; `?` without width | In translations: apostrophe added and `?` given a normal width. German unchanged |
| Preferences | None | Remembered in `erbe2.ini` |

### 11.3 Bug fixes and known quirks

- **Train station, fixed.** One of the station's picture patches in the original pointed exactly one frame past the
  end of its picture bank, so it drew whatever happened to be in memory after it. Here it draws the frame that was
  plainly intended, the bank's last one. This fix comes from the C# reimplementation this edition is based on.
- **Building site, kept as the original data has it.** You reach the building site by reading the document from the
  bank's locker. Talking to the young man there starts the ending: he turns out to work for an environmental
  organisation, and Peter hands his inheritance over to it. The game's logic appears to intend this only after Peter
  has dug at the playground with the shovel and found the toxic waste, because that step switches on the condition the
  conversation checks. However, the scene's starting values already have that condition switched on: it shares a bit
  with the building's hotspot. So the conversation works on the very first visit, and the shovel step can be skipped.
  This edition keeps the starting values unchanged.

## 12. Troubleshooting

**`ModuleNotFoundError: No module named 'erbe2'` with the Windows embeddable Python.** The embeddable package ignores
the folder of the script you run, so it can't find the game's modules. It also lacks Tkinter and pip, which the game
needs. Use the normal python.org installer instead; it installs for your user only without administrator rights
(section 1).

**`No module named 'tkinter'`.** Your Python has no Tkinter. On Linux install `python3-tk`; on Windows and macOS use
the python.org installer.

**`No module named 'numpy'`.** Run `python -m pip install -r requirements.txt` in the project folder.

**No sound, and `Audio disabled: …` in the console.** No sound device was found, or the audio library couldn't
load. On macOS, build the library first (section 1). The game is fully playable without sound.

**The window is too big, or fullscreen looks wrong.** Pick a smaller size in the Graphics menu, or delete
`erbe2.ini` to go back to the defaults.

**Usage line and exit code 2 at start.** A command-line option was misspelt, lacks its value, or names a language
that has no file in `erbe2/lang/` (section 3).

