# Das schmutzige Erbe Studio: user manual

The Studio (`erbe2_studio.py`) is the companion tool for translating *Das schmutzige Erbe* and editing its pictures.
It has two tabs:

- **Translator:** translate every text of the game, with live checks against the game's limits and a preview in
  the game's own font.
- **Assets:** view the game's pictures, sprites and font. Export them as PNG, edit them in any paint program and
  import them back, separately for each language.

There is nothing to compile or convert: the game reads what the Studio saves the next time it starts, or straight
away when you press **Play**.

The game itself is described in **MANUAL_Game.md**.

---

## Contents

1. [Starting the Studio](#1-starting-the-studio)
2. [The window](#2-the-window)
3. [Translator tab](#3-translator-tab)
4. [Assets tab](#4-assets-tab)
5. [Keyboard and mouse reference](#5-keyboard-and-mouse-reference)
6. [Files the Studio reads and writes](#6-files-the-studio-reads-and-writes)
7. [Translating from the command line](#7-translating-from-the-command-line)
8. [Tips and troubleshooting](#8-tips-and-troubleshooting)

---

## 1. Starting the Studio

The Studio needs the same things as the game, and nothing more: Python 3.10 or newer with Tkinter, and numpy.
From the project folder:

```shell
python erbe2_studio.py          # opens the language you worked on last
python erbe2_studio.py en       # opens English
python erbe2_studio.py fr       # opens French; see the table below if it doesn't exist yet
```

| Argument | Effect |
|---|---|
| *(none)* | Opens the language you worked on last time. The first time, it opens the first translation found; if there is none yet, it asks you to create one |
| A language code | Opens that language in the Translator, for example `en`. A code with no translation file yet creates one, but without the language's own name; use *New language...* (3.2) to create a language with its name |

## 2. The window

| Part | What it holds |
|---|---|
| **Top bar** | The game folder the Studio works on, and **Play in this language (Ctrl+P)** |
| **Tabs** | *Translator* and *Assets* |
| **Status bar** | The bottom line: what just happened (saved, imported, synced, started the game, …) |

**Play (Ctrl+P)** saves any unsaved translations, then starts the game in a separate window:

- on the **Translator** tab, in the language you are translating;
- on the **Assets** tab, in the language chosen under *Pictures for*.

The Studio stays open, so you can change something, play again and compare.

When you close the Studio with unsaved translations, it asks whether to save them first (Yes / No / Cancel).

## 3. Translator tab

### 3.1 Layout

From top to bottom:

1. **Toolbar:**
   - *Language* (which translation you are editing);
   - *New language...*;
   - *Save (Ctrl+S)*;
   - *Sync*;
   - *Show* (a filter);
   - *Find*.
2. **The list.** Every text of the game as a row, with the German original on the left and the translation on the
   right. Line breaks show as ↵.
3. **The editor**, below the list:
   - a header line: the text's number, its key, its kind and limits, and where in the code it is used;
   - two boxes side by side: the German original on the left (read-only, but you can select and copy from it) and
     the translation on the right, which you edit;
   - a line with a short key reminder, the statistics and the *Mark reviewed* button;
   - the result of the checks;
   - a preview of the translation in the game's font.

The divider between list and editor can be dragged.

Row colours in the list:

| Colour | Meaning |
|---|---|
| Grey | Not translated yet (the game shows the German) |
| White | Translated, no problems |
| Orange | Translated, with a warning (worth a look, but it will work) |
| Red | An error: the game can't show it properly, or a changed German text has no translation |

### 3.2 Choosing or creating a language

- **Language** lists every translation in `erbe2/lang/`, by its own name and code, for example *English (en)*.
  German isn't listed, because it is the original.
- **New language...** asks for:
  1. a two- or three-letter code (for example `fr`, `it`, `el`; not `de`);
  2. the language's own name (for example *Français*).

  This creates `erbe2/lang/<code>.json` with every text untranslated. From then on, the language appears in the
  game's **Language** menu under that name, and in the Studio's Assets tab. If the code already exists, that language
  is simply opened.

If you switch language with unsaved changes, the Studio asks whether to save them first.

### 3.3 Sync: when the game's texts change

Opening a language, or pressing **Sync**, first compares the translation file with the game's code:

| In the code | What happens to the translation |
|---|---|
| A new text | Added, untranslated |
| A German text was changed | The translation is kept and still used, but flagged **needs review**. The header shows the old German, so you can see what changed |
| A text moved or was renamed, German unchanged | The translation is carried over automatically |
| A text was removed | Moved aside (to `_obsolete` in the file), not deleted |

The status bar reports how many texts were new or changed.

**Save before pressing Sync.** Sync reloads the translation file from disk, so changes you haven't saved yet are lost.
Switching to another language asks first; Sync does not. After checking a flagged translation (and fixing it if
needed), press **Mark reviewed** to clear the flag.

### 3.4 Finding texts

**Show** filters the list:

| Filter | Shows |
|---|---|
| All | Every text |
| Untranslated | Texts with no translation yet |
| Problems | Texts with an error or warning |
| Needs review | Texts whose German changed since they were translated |
| Verbs / UI | The verbs, the joining words (" with ", " to "), the in-game menu and short interface texts |
| Hotspot names | Names of things in the scenes (shown when pointing at them and in commands) |
| Item names | Names of inventory items |
| Messages | Peter's one-line answers and comments |
| Text pages | Multi-line texts: advice, letters, conversations, the notary, the endings |
| Menus and window | The window's menu bar, dialogs and title |

**Find** filters as you type. It looks in the German, the translation and the key, ignoring capitals, and combines
with the *Show* filter.

### 3.5 Editing

Click a row (or move with the keys, section 5) and type the translation in the right-hand box. Changes apply as you
type: the list row, the checks and the preview update at once. They are written to disk when you **Save** (Ctrl+S),
press **Play**, or confirm saving when asked. The statistics show "(unsaved)" until then.

Right-click menus:

- **in the list:** Copy German, Copy translation, Copy key;
- **in the German box:** Copy, Select all, Copy all;
- **in the translation box:** Cut, Copy, Paste, Select all, *Copy German text here* (to start from the original), and
  *Clear translation*.

Leaving a translation empty is fine: the game shows the German for that text.

### 3.6 Writing text pages

Texts of the kind *Text pages* appear on the 320-pixel text page at the bottom of the screen, six lines per page. You
don't break lines yourself: the game wraps the words and starts new pages exactly as the preview shows. You can shape
the result:

| You type | Result |
|---|---|
| A line break | Starts a new line |
| A blank line | New line plus a small gap, as between paragraphs in the original |
| A line containing only `---` | Starts a new page |

Some text pages must fit on **one** page (for example the notary's screens). The header says so, and a translation
that needs more is an error.

### 3.7 The checks

Every translation is checked against what the game can actually show. Texts of the kind *Menus and window* appear in
the window's normal system font, so only the review flag applies to them.

**Errors (red):**

| Check | Why |
|---|---|
| A character the game font doesn't have | It would be blank in the game. The font has letters, digits, common punctuation, German umlauts and, in translations, an apostrophe. It has no `& * ; [ ] _` |
| `#`, `$`, `%` or `@` | The original font uses these slots for `ä`, `ö`, `ü` and `?`, so they would show as those |
| `<`, `=` or `>` | These slots in the font are broken |
| A line wider than 320 pixels | It would run off the screen. Widths are measured with the game's own letter widths |
| A word too long for the text page | Even alone on a line, it is wider than 320 pixels |
| More than one page where only one fits | Only the first page would be shown |

**Warnings (orange):**

| Check | Why |
|---|---|
| A hotspot or item name wider than 110 pixels | Names appear inside commands such as "Use *X* with *Y*", which must fit on the 320-pixel text bar |
| A missing leading or trailing space in a joining word | " with " and " to " join two names in a command; without the spaces, the words run together |
| Needs review | The German changed since this was translated (section 3.3) |

### 3.8 The preview

Below the checks, the translation is drawn in the game's own font, in the game's text colour on black at double
size, exactly as
the game will draw it. Untranslated texts show the German.

- **One-line texts:** a dashed red line marks the 320-pixel limit, and the width of each line is shown in pixels.
- **Text pages:** every page is drawn side by side, wrapped as the game wraps them. A scrollbar appears when there
  are many pages.

If a font edited for this language exists (section 4), the preview uses it.

### 3.9 Statistics

The line under the two edit boxes counts the texts that are translated, have errors, have warnings, and need review, and says
"(unsaved)" while there are unsaved changes.

## 4. Assets tab

### 4.1 Pictures per language

Every edit belongs to one language. Choose it at the top left under **Pictures for**. All installed languages are
listed, German included. The line below shows the folder that language's edited pictures go to:

```text
Game/Pictures/<language code>/        for example  Game/Pictures/en/
```

While a language is chosen in the game, the game uses a picture from that folder instead of the original. Every
picture you haven't edited stays original. So you can, for example, give the English version a verb panel with
English words and leave German untouched.

The tab always shows the pictures as the game would show them in the chosen language: the edited copy if there is
one, otherwise the original.

### 4.2 The file list

| Column | Meaning |
|---|---|
| File | The file in `Game/Pictures` |
| Contents | What it is (a room, the title screen, Peter's walk frames, …) |
| State | **edited**: this language has its own copy. **unused**: the game never draws from this file, so it can't be shown or edited |

The game's files fall into three kinds:

| Kind | Files | Shown as |
|---|---|---|
| **Pictures** with their own 32-colour palette | Intro slides 1–5, title, ending (320 × 200); the rooms, the notary's office, the bicycle map, Peter and Lolita (640 × 136, wider than the screen) | The whole picture |
| **Sprite banks**, no palette of their own | Verb panel, inventory icons, Peter's walk frames, the notary's animation, the objects and doors of each room | All frames side by side on a sheet, separated by **magenta** gaps. They are shown in the palette the game draws them with: the room's picture for room objects, Peter's frames in the city's palette, the verb panel and icons in the text-bar palette |
| **The font** | `Erbe2Font.dat` | All characters in a row, white on black, 2 colours |

Two room-object banks (the supermarket's and the village station's) are never drawn by the game, so they are listed
as *unused*.

### 4.3 Viewing

- **Zoom:** 1x to 4x.
- **Pointing at the picture** shows, at the bottom: the pixel's position, its colour number and RGB value, and, on
  a sprite sheet, which frame it belongs to (its size and position in the file). On the font, it shows which character
  you are pointing at.
- **Pointing at a palette swatch** (bottom right) shows that colour's number and RGB value. On a sprite sheet, the
  extra last swatch is the magenta gap colour.

The line above the picture shows the file path (original or edited copy), the size and the palette used.

### 4.4 Exporting

- **Export PNG...** saves the selected file as a PNG. It is the same size as shown, with the exact palette.
- **Export all...** saves every viewable file into a folder you pick, named after the files (`Passage.png`,
  `Icons.png`, …).

Exports are *indexed* PNGs (one palette colour per pixel), as the language chosen under *Pictures for* shows them.

### 4.5 Editing and importing

1. Export the picture.
2. Edit it in any paint program. Keep the **exact size**, and use only colours from the picture's palette if you
   can. Programs that keep indexed colour (palette mode) are ideal, but a normal RGB image works too.
3. Select the same file in the list and press **Import PNG...**.

On import:

- **Size:** a PNG of a different size is refused with a message.
- **Colours:**
  - colours that are in the palette map onto it exactly;
  - pixels whose colour you didn't change keep their original colour number, even where the palette has the same
    colour twice;
  - any other colour is replaced by the nearest palette colour, and you are told how many pixels that affects and
    asked whether to go on.
- **Sprite sheets:** the magenta gaps are ignored. A magenta pixel inside a frame becomes colour 0, and is counted
  among the pixels that changed colour.
- **The font:** each pixel is either set (white) or not (black).
- **Palettes don't change.** Importing changes pixels only, never the palette.

The new file is packed in the game's own format, checked by unpacking it again, and written to
`Game/Pictures/<language>/`. The status bar reports how many pixels changed. The list marks the file as **edited**.
If you just edited the font for the language you are translating, the Translator's preview switches to it.

**Formats the importer reads:** PNG with 8 bits per channel (greyscale, RGB, RGBA, grey + alpha) and indexed PNG with
1, 2, 4 or 8 bits. Transparency is ignored. Interlaced PNGs are refused; save without interlacing.

### 4.6 Reverting

**Revert** deletes the selected file's edited copy for the chosen language, after asking. The game goes back to the
original for that language. When the language's folder becomes empty, it is removed too. The originals in
`Game/Pictures` are never changed by the Studio.

### 4.7 Seeing your edits in the game

Press **Play** on the Assets tab to start the game in the chosen language. If the game is already running, choose the
language in its Language menu: the font changes at once, and the room reloads as soon as Peter is standing still.

### 4.8 Limits

- Pictures keep their size, number of frames and palette; only pixels can change.
- Each language can have its own font *pictures*, but the character widths are fixed in the game's code
  (`erbe2/font.py`). A redrawn character must fit the width of the one it replaces.
- Text painted into pictures, such as the verb panel, the intro credits, intro slide 5, the title logo and shop
  signs, can only be translated by editing those pictures here.

## 5. Keyboard and mouse reference

**Anywhere**

| Key | Effect |
|---|---|
| Ctrl+S | Save the translation |
| Ctrl+P | Play: start the game in the current tab's language |

**Translator: translation box**

| Key | Effect |
|---|---|
| Ctrl+Enter, Alt+Down, Ctrl+Page Down | Next text in the list |
| Alt+Up, Ctrl+Page Up | Previous text |
| Ctrl+Z | Undo (within the current text) |
| Ctrl+A | Select all |
| Right click | Cut / Copy / Paste / Select all / Copy German text here / Clear translation |

**Translator: list**

| Key | Effect |
|---|---|
| Up / Down | Previous / next text |
| Enter | Jump into the translation box |
| Ctrl+C | Copy the German text |
| Right click | Copy German / Copy translation / Copy key |

**Translator: German box** (read-only): select with the mouse or Shift+arrows; Ctrl+C copies; right click for Copy,
Select all and Copy all.

**Assets:** zoom with the 1x–4x buttons; point at the picture or palette for information.

## 6. Files the Studio reads and writes

| Path | Read / written | Contents |
|---|---|---|
| `erbe2/lang/<code>.json` | Both | One language's translations: for each text the German, the translation, and its kind, code location and review state. The language's own name is stored as `_name`. This is the file the game reads |
| `Game/Pictures/*.fdl`, `Erbe2Font.dat` | Read only | The original pictures and font; never modified |
| `Game/Pictures/<code>/` | Both | Pictures and font edited for one language |
| `erbe2_studio_settings.json` | Both | The Studio's own preferences: last language, picture language, zoom, last PNG folder. Delete it to reset them |
| Your PNG folder | Both | Exported and imported PNGs, wherever you choose |

The translation files are plain UTF-8 JSON and can also be edited by hand; the Studio shows such changes when it
opens the language. To share a translation, send the `.json` file. To share edited pictures, send the
`Game/Pictures/<code>/` folder.

## 7. Translating from the command line

The same work as the Translator's Sync and checks, without the window:

```shell
python -m erbe2.i18n_tool update en   # sync en.json with the code (as Sync does)
python -m erbe2.i18n_tool check en    # list every problem; exit code 1 if there are any
python -m erbe2.i18n_tool stats en    # progress: translated / total, how many need review
```

`check` covers untranslated texts, texts needing review, line widths, characters missing from the font and pages
that must fit on one screen. It also catches German text in the code that is displayed without going through the
translation system.

## 8. Tips and troubleshooting

- **Check names in context.** Item and hotspot names are joined into commands ("Use *torn-off scrap of paper* with
  *cold cuts and cheese*"). Keep them short; the 110-pixel warning is there for this.
- **Question marks and apostrophes** work normally in translations. German keeps the original font, where `?` has no
  width.
- **"Needs review" after an update.** Compare the old German (in the header) with the new one, adjust the
  translation if needed, then press *Mark reviewed*.
- **An import says some pixels use colours not in the palette.** Your paint program probably smoothed edges or
  changed colours. Answer *No*, turn off anti-aliasing, or work in indexed/palette mode, and import again. Answering
  *Yes* replaces those pixels with the nearest palette colours.
- **"The PNG is W×H; … is W×H".** The image was resized or cropped. Export again and paint over that copy.
- **"Interlaced PNGs are not supported".** Save the PNG again with interlacing turned off.
- **A picture edit doesn't show in the game.** Check that the game runs in the same language as *Pictures for*, and
  that the file is marked *edited* for that language.
- **"Cannot save" / "Cannot write the picture".** The project folder is read-only. Copy the project somewhere you can
  write to.
