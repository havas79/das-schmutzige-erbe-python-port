#!/usr/bin/env python3
"""
Das schmutzige Erbe Studio - translator and asset viewer/editor for the Python port of "Das schmutzige Erbe"
(Das Erbe 2, Amiga).  The counterpart of the prequel's erbe_studio.py.

Translator
    Lists every translatable text of the game in two columns, the German original on the left and the
    translation on the right; the selected text opens below in two boxes side by side: the German original
    (read-only, selectable, copyable) and the translation (editable).  Each translation is checked against
    the game's limits (characters the game font has, line widths in pixels measured with the game's own
    font, text pages that must fit on one screen, spaces that join command words) and previewed in the game
    font - multi-line texts wrapped and split into pages exactly as the game does.  Translations live in
    erbe2/lang/<language>.json, the file the game reads; opening a language first syncs it with the code
    (erbe2/i18n_tool.py update), so new and changed German texts show up.  There is nothing to build:
    Play starts the game in the language being edited.

Assets
    Shows the Game/Pictures files (.fdl pictures, sprite banks and the font) with their palette, exports
    them as indexed PNG and imports edited PNGs back (pixels mapped onto the picture's own 32-colour
    palette).  Pictures are edited per language: the edited files go to Game/Pictures/<language>/
    (e.g. Game/Pictures/en/), and the game uses them instead of the originals while that language is
    chosen.  The originals are never changed, and "Revert" deletes the edited copy.

Needs only what the game needs (Python 3.10+, tkinter, numpy).  Usage:  python erbe2_studio.py [LANGUAGE]
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import struct
import subprocess
import sys
import zlib

import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True

from erbe2 import font as gfont  # noqa: E402
from erbe2 import i18n, i18n_tool  # noqa: E402
from erbe2.assets import decode_pixel_indices, fdl_decode, language_folder, planar_byte_count  # noqa: E402
from erbe2.rendering import TextPalette  # noqa: E402

PICTURES = os.path.join(HERE, "Game", "Pictures")
GAME_SCRIPT = os.path.join(HERE, "run_erbe2.py")
# The only file the Studio writes for itself, next to erbe2_studio.py.
SETTINGS = os.path.join(HERE, "erbe2_studio_settings.json")
TITLE = "Das schmutzige Erbe Studio"

# ================================================================== colours (dark)
BG, PANEL, FIELD, FIELD_RO = "#1e1f22", "#2b2d31", "#313338", "#26282c"
FG, DIM, ACCENT, SELECT = "#dcdde1", "#8e9297", "#5865f2", "#404b8c"
OK, WARN, ERR = "#57a773", "#e0a33a", "#e05555"
GAP_COLOUR = (255, 0, 255)   # between frames of a sprite sheet; ignored on import


# ================================================================== FDL and planar encoding
def fdl_encode(data: bytes) -> bytes:
    """Packs data in the game's .fdl run-length format (the inverse of assets.fdl_decode)."""
    counts = np.bincount(np.frombuffer(data, dtype=np.uint8), minlength=256)
    marker = int(np.argmin(counts))                  # the rarest byte value escapes runs
    out = bytearray()
    i, n = 0, len(data)
    while i < n:
        value = data[i]
        run = 1
        while i + run < n and data[i + run] == value and run < 255:
            run += 1
        if run >= 4 or (value == marker and run >= 2):
            out += bytes((marker, run, value))
            i += run
        elif value == marker:
            out += bytes((marker, 0))
            i += 1
        else:
            out.append(value)
            i += 1
    return len(out).to_bytes(4, "big") + bytes((marker,)) + bytes(out)


def encode_planar(indices: np.ndarray) -> bytes:
    """(h, w) palette indices -> line-interleaved five-bitplane bytes (inverse of decode_pixel_indices)."""
    planes = np.stack([np.packbits((indices >> p) & 1, axis=1) for p in range(5)], axis=1)
    return planes.tobytes()


def palette_of_picture(raw: bytes, width: int, height: int) -> np.ndarray:
    tail = raw[planar_byte_count(width, height):]
    words = [int.from_bytes(tail[i * 2:i * 2 + 2], "big") for i in range(32)]
    return np.array([(((w >> 8) & 15) * 17, ((w >> 4) & 15) * 17, (w & 15) * 17) for w in words], dtype=np.uint8)


# ================================================================== PNG (stdlib)
def png_write(path, w, h, pixels: bytes, palette: bytes):
    """8-bit indexed PNG."""
    def chunk(t, data):
        return struct.pack(">I", len(data)) + t + data + struct.pack(">I", zlib.crc32(t + data) & 0xFFFFFFFF)
    raw = b"".join(b"\0" + pixels[y * w:(y + 1) * w] for y in range(h))
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 3, 0, 0, 0))
                + chunk(b"PLTE", bytes(palette)) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def png_read(path):
    """-> (w, h, kind, data, palette).  kind 'index': one palette index per pixel; 'rgb': 3 bytes per pixel.
    Greyscale, RGB, indexed (1/2/4/8 bit), grey+alpha and RGBA at 8 bits, not interlaced."""
    d = open(path, "rb").read()
    if d[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG file")
    i, idat, plte, ihdr = 8, bytearray(), None, None
    while i < len(d):
        n = struct.unpack(">I", d[i:i + 4])[0]
        t, data = d[i + 4:i + 8], d[i + 8:i + 8 + n]
        if t == b"IHDR":
            ihdr = struct.unpack(">IIBBBBB", data)
        elif t == b"PLTE":
            plte = data
        elif t == b"IDAT":
            idat += data
        elif t == b"IEND":
            break
        i += 12 + n
    w, h, depth, ctype, _, _, interlace = ihdr
    if interlace:
        raise ValueError("interlaced PNGs are not supported - save it without interlacing")
    chans = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[ctype]
    if depth != 8 and not (ctype == 3 and depth in (1, 2, 4)):
        raise ValueError("only 8-bit PNGs are supported (this one has %d bits per channel)" % depth)
    bpp = max(1, chans * depth // 8)
    stride = (w * chans * depth + 7) // 8
    raw, out, prev, p = zlib.decompress(bytes(idat)), bytearray(), bytearray(stride), 0
    for _ in range(h):
        ft = raw[p]
        line = bytearray(raw[p + 1:p + 1 + stride])
        p += 1 + stride
        for x in range(stride):
            a = line[x - bpp] if x >= bpp else 0
            b = prev[x]
            c = prev[x - bpp] if x >= bpp else 0
            if ft == 1:
                line[x] = (line[x] + a) & 255
            elif ft == 2:
                line[x] = (line[x] + b) & 255
            elif ft == 3:
                line[x] = (line[x] + ((a + b) >> 1)) & 255
            elif ft == 4:
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        out += line
        prev = line
    if ctype == 3:
        if depth < 8:
            per, mask, idx = 8 // depth, (1 << depth) - 1, bytearray()
            for y in range(h):
                row = out[y * stride:(y + 1) * stride]
                for x in range(w):
                    idx.append((row[x // per] >> (8 - depth * (x % per + 1))) & mask)
            out = idx
        return w, h, "index", bytes(out), plte
    rgb = bytearray()
    if ctype == 0:
        for v in out:
            rgb += bytes((v, v, v))
    elif ctype == 4:
        for k in range(0, len(out), 2):
            rgb += bytes((out[k],) * 3)
    elif ctype == 2:
        rgb = out
    else:
        for k in range(0, len(out), 4):
            rgb += out[k:k + 3]
    return w, h, "rgb", bytes(rgb), None


def map_to_palette(kind, data, png_pal, palette, previous=None):
    """PNG pixels -> indices into `palette` (list of RGB tuples).  Returns (indices list, approximated count).

    Palettes can hold the same colour twice under different indices (the game cycles or swaps some of
    them), so a colour alone does not say which index a pixel had: an indexed PNG whose palette agrees
    with the picture's keeps its indices, and a pixel whose colour did not change keeps its old index."""
    if kind == "index" and png_pal:
        same = [i * 3 + 2 < len(png_pal) and tuple(png_pal[i * 3:i * 3 + 3]) == tuple(palette[i])
                for i in range(len(palette))]
        if all(v < len(palette) and same[v] for v in set(data)):
            return list(data), 0
    exact_of = {}
    for i, c in enumerate(palette):
        exact_of.setdefault(tuple(c), i)
    if kind == "index":
        cols = [tuple(png_pal[i * 3:i * 3 + 3]) if png_pal and i * 3 + 2 < len(png_pal) else (0, 0, 0)
                for i in range(256)]
        colours = [cols[v] for v in data]
    else:
        colours = [tuple(data[k:k + 3]) for k in range(0, len(data), 3)]
    cache, out, approx = {}, [], 0
    for n, c in enumerate(colours):
        if previous is not None and tuple(palette[previous[n]]) == c:
            out.append(previous[n])
            continue
        hit = cache.get(c)
        if hit is None:
            v = exact_of.get(c)
            hit = (v, True) if v is not None else (min(range(len(palette)), key=lambda i: (
                (palette[i][0] - c[0]) ** 2 * 3 + (palette[i][1] - c[1]) ** 2 * 4 + (palette[i][2] - c[2]) ** 2 * 2)), False)
            cache[c] = hit
        out.append(hit[0])
        approx += 0 if hit[1] else 1
    return out, approx


# ================================================================== the game's pictures
class Asset:
    """One file of Game/Pictures and how the game reads it."""

    def __init__(self, name, role, kind, width=0, height=0, frames=(), palette_from=None, note=""):
        self.name, self.role, self.kind = name, role, kind     # kind: picture | bank | font | unused
        self.width, self.height = width, height                 # pictures
        self.frames = list(frames)                              # banks: (offset, w, h, label)
        self.palette_from = palette_from                        # banks: picture file or "text"
        self.note = note


def build_assets():
    from erbe2.gameplay.scenes import catalog
    scene_roles = {
        "CityCenter": "City centre", "Supermarket": "Supermarket",
        "CarDealership": "Car and bicycle dealer", "Bank": "Bank", "HouseExterior": "Outside Peter's house",
        "Apartment": "Peter's living room", "Bathroom": "Peter's bathroom",
        "TravelAgencyExterior": "Outside the travel agency", "TravelAgency": "Travel agency",
        "TrainStation": "City station", "RuralDisposal": "Village station (Doedenstedt)",
        "Backyard": "Aunt's house, backyard", "AuntLivingRoom": "Aunt's living room",
        "AuntsBathroom": "Aunt's bathroom", "WasteStorage": "Shed", "ConstructionSite": "Building site",
    }
    assets = []
    for n in range(1, 6):
        assets.append(Asset(f"Intro{n}.fdl", f"Intro slide {n}", "picture", 320, 200))
    assets.append(Asset("Titel.fdl", "Title screen", "picture", 320, 200))
    assets.append(Asset("Ende.fdl", "Ending picture", "picture", 320, 200))
    assets.append(Asset("Notar.fdl", "Notary's office", "picture", 640, 136))
    assets.append(Asset("NotarObj.fdl", "Notary animation frames", "bank",
                        frames=[(i * 520, 32, 26, f"notary {i + 1}") for i in range(7)]
                        + [(3640 + i * 140, 16, 14, f"small {i + 1}") for i in range(9)], palette_from="Notar.fdl"))
    assets.append(Asset("Karte.fdl", "Bicycle map", "picture", 640, 136))
    assets.append(Asset("PeterLolita.fdl", "Peter and Lolita", "picture", 640, 136))
    assets.append(Asset("Menu.fdl", "Verb panel", "bank",
                        frames=[(0, 320, 52, "verb panel")], palette_from="text"))
    assets.append(Asset("Icons.fdl", "Inventory icons", "bank",
                        frames=[(i * 500, 32, 24, f"icon {i}") for i in range(38)], palette_from="text"))
    assets.append(Asset("Peter.fdl", "Peter's walk frames",
                        "bank", frames=[(i * 1280, 32, 64, f"frame {i}") for i in range(24)],
                        palette_from="Passage.fdl"))
    for d in catalog.DEFINITIONS:
        role = scene_roles.get(d.scene_id.name, d.scene_id.name)
        assets.append(Asset(d.picture_file_name, role, "picture", 640, 136))
        frames = {}
        words = d.overlay_command_words
        for k in range(len(words) // 5):
            row_copy, blit, _x, _dest, offset = words[k * 5:k * 5 + 5]
            frames.setdefault(offset, (offset, (row_copy - 2) * 8, (blit >> 6) // 5, f"overlay {k}"))
        for a, anim in enumerate(d.animations):
            for i in range(anim.frame_count):
                off = anim.graphics_offset + i * anim.frame_stride
                frames.setdefault(off, (off, anim.width, anim.height, f"animation {a} frame {i}"))
        if frames:
            assets.append(Asset(d.object_file_name, role + ": objects", "bank",
                                frames=sorted(frames.values()), palette_from=d.picture_file_name))
        else:
            assets.append(Asset(d.object_file_name, role + ": objects", "unused",
                                note="The game never draws from this bank, so its frame sizes are unknown."))
    assets.append(Asset("Erbe2Font.dat", "Game font",
                        "font"))
    return assets


def original_path(asset):
    return os.path.join(PICTURES, asset.name)


def language_dir(language):
    """Pictures edited for one language: Game/Pictures/<language>/ (the game looks there first)."""
    return language_folder(PICTURES, language)


def edited_path(asset, language):
    return os.path.join(language_dir(language), asset.name)


def current_path(asset, language):
    edited = edited_path(asset, language)
    return edited if os.path.exists(edited) else original_path(asset)


class Sheet:
    """An asset unpacked for viewing and editing: one indexed image and the palette it is shown with."""

    def __init__(self, asset, language):
        self.asset = asset
        self.language = language
        data = open(current_path(asset, language), "rb").read()
        if asset.kind == "font":
            self.raw = data
            bits = np.unpackbits(np.frombuffer(data, dtype=np.uint8).reshape(8, -1), axis=1)
            self.indices = bits.astype(np.uint8)
            self.palette = [(0, 0, 0), (255, 255, 255)]
            self.frames = []
            return
        self.raw = fdl_decode(data)
        if asset.kind == "picture":
            planar = planar_byte_count(asset.width, asset.height)
            self.indices = decode_pixel_indices(self.raw[:planar], asset.width, asset.height)
            self.palette = [tuple(int(v) for v in c) for c in palette_of_picture(self.raw, asset.width, asset.height)]
            self.frames = []
            return
        # sprite bank: frames laid out left to right, 2 pixels apart, wrapping at 640 pixels
        if asset.palette_from == "text":
            pal = TextPalette.ARRAY
        else:
            source = Asset(asset.palette_from, "", "picture", 640, 136)
            praw = fdl_decode(open(current_path(source, language), "rb").read())
            pal = palette_of_picture(praw, 640, 136)
        self.palette = [tuple(int(v) for v in c) for c in pal]
        gap = len(self.palette)                       # extra palette entry for the gaps
        placed, x, y, row_h, width = [], 0, 0, 0, 0
        for off, w, h, label in asset.frames:
            if x and x + w > 640:
                x, y, row_h = 0, y + row_h + 2, 0
            placed.append((x, y, off, w, h, label))
            x += w + 2
            row_h = max(row_h, h)
            width = max(width, x - 2)
        self.indices = np.full((y + row_h, width), gap, dtype=np.uint8)
        for fx, fy, off, w, h, _ in placed:
            self.indices[fy:fy + h, fx:fx + w] = decode_pixel_indices(self.raw[off:off + planar_byte_count(w, h)], w, h)
        self.frames = placed

    @property
    def size(self):
        return self.indices.shape[1], self.indices.shape[0]

    def display_palette(self):
        return self.palette + ([GAP_COLOUR] if self.asset.kind == "bank" else [])

    def rgb(self):
        return np.array(self.display_palette(), dtype=np.uint8)[self.indices]

    def frame_at(self, x, y):
        for fx, fy, off, w, h, label in self.frames:
            if fx <= x < fx + w and fy <= y < fy + h:
                return fx, fy, off, w, h, label
        return None

    def encode(self, indices) -> bytes:
        """The file contents for edited pixels (same layout, palette and all other bytes as before)."""
        a = self.asset
        if a.kind == "font":
            return np.packbits(indices.astype(bool), axis=1).tobytes()
        if a.kind == "picture":
            raw = encode_planar(indices) + self.raw[planar_byte_count(a.width, a.height):]
        else:
            raw = bytearray(self.raw)
            for fx, fy, off, w, h, _ in self.frames:
                raw[off:off + planar_byte_count(w, h)] = encode_planar(indices[fy:fy + h, fx:fx + w])
            raw = bytes(raw)
        packed = fdl_encode(raw)
        if fdl_decode(packed) != raw:                                   # verify before anything is written
            raise ValueError("the packed file does not unpack to the same data")
        return packed

    def import_png(self, path):
        """-> (indices, approximated pixels) for a PNG of exactly this sheet's size."""
        w, h, kind, data, png_pal = png_read(path)
        if (w, h) != self.size:
            raise ValueError("The PNG is %dx%d; %s is %dx%d." % (w, h, self.asset.name, *self.size))
        mapped, approx = map_to_palette(kind, data, png_pal, self.display_palette(),
                                        [int(v) for v in self.indices.ravel()])
        indices = np.array(mapped, dtype=np.uint8).reshape(h, w)
        if self.asset.kind == "bank":
            gap = len(self.palette)
            inside = np.zeros_like(indices, dtype=bool)
            for fx, fy, _, fw, fh, _ in self.frames:
                inside[fy:fy + fh, fx:fx + fw] = True
            stray = inside & (indices == gap)          # the gap colour inside a frame: nearest real colour
            if stray.any():
                indices[stray] = 0
                approx += int(stray.sum())
            indices[~inside] = gap
        return indices, approx

    def export_png(self, path):
        w, h = self.size
        png_write(path, w, h, self.indices.tobytes(), b"".join(bytes(c) for c in self.display_palette()))


# ================================================================== translations
FONT_DRAWS_AS = {"#": "ä", "$": "ö", "%": "ü", "@": "?"}       # slots the original font reuses for umlauts
SINGLE_PAGE_NOTE = "must fit on one page"


def category(key, kind):
    if kind == "block":
        return "Text pages"
    if kind == "object":
        return "Hotspot names"
    if kind == "item":
        return "Item names"
    if key.startswith(("menu.bar.", "window.")):
        return "Menus and window"
    if key.startswith(("verb.", "menu.")):
        return "Verbs / UI"
    return "Messages"


class Entry:
    def __init__(self, key, data, language):
        self.key = key
        self.kind = data.get("kind", "text")
        self.de = data.get("de", "")
        self.text = data.get(language, "")
        self.where = data.get("where", "")
        self.review = bool(data.get("review"))
        self.de_previous = data.get("de_previous")
        self.category = category(key, self.kind)
        self.problems = []


def drawable(ch):
    if ch in " äöüÄÖÜ?'":
        return True
    i = gfont.glyph_index(ch)
    return 0 <= i < len(gfont.GLYPH_WIDTHS) and gfont.GLYPH_WIDTHS[i] > 0


def check_entry(e: Entry):
    """Problems as (level, text); level 'error' or 'warn'."""
    e.problems = []
    if e.review:
        e.problems.append(("warn", 'the German text changed (it was: "%s"); check the translation, then '
                                   'press "Mark reviewed"' % (e.de_previous or "")))
    if not e.text.strip():
        return
    if e.category == "Menus and window":
        return                                        # shown by the window in the system font
    for ch in sorted(set(e.text) - set("\n\r")):
        if ch in FONT_DRAWS_AS:
            e.problems.append(("error", "%r shows as %r in the game font" % (ch, FONT_DRAWS_AS[ch])))
        elif ch in "<=>":
            e.problems.append(("error", "the game font has no usable %r" % ch))
        elif not drawable(ch):
            e.problems.append(("error", "the game font has no %r" % ch))
    if any(p[0] == "error" for p in e.problems):
        return
    for side, test in (("leading", str.startswith), ("trailing", str.endswith)):
        # (" zu ", " mit "; the German questions' trailing spaces only make up for the original's
        # zero-width "?", which translations do not need)
        if e.category == "Verbs / UI" and test(e.de, " ") and not test(e.text, " "):
            e.problems.append(("warn", "keep the %s space: it joins this word to the command line" % side))
    if e.kind == "block":
        pages = i18n.layout(e.text)
        block = i18n.REGISTRY.get(e.key)
        if block is not None and block.single_page and len(pages) > 1:
            e.problems.append(("error", "%s (this text needs %d)" % (SINGLE_PAGE_NOTE, len(pages))))
        for page in pages:
            for line, _ in page:
                if gfont.measure_pixel_width(line) > i18n.PAGE_WIDTH:
                    e.problems.append(("error", "a word is too long for the 320-pixel line: %r" % line))
        return
    width = max(gfont.measure_pixel_width(line) for line in e.text.split("\n"))
    if width > 320:
        e.problems.append(("error", "%d px wide; the line holds 320" % width))
    elif e.kind in ("object", "item") and width > 110:
        e.problems.append(("warn", "%d px: long for a name - commands like \"Use X with Y\" must fit 320 px"
                           % width))


# ================================================================== GUI helpers (as in the prequel's Studio)
FONT_STEP = 2


def bigger_fonts(root, step=FONT_STEP):
    import tkinter.font as tkfont
    for name in ("TkDefaultFont", "TkTextFont", "TkFixedFont", "TkMenuFont", "TkHeadingFont",
                 "TkCaptionFont", "TkSmallCaptionFont", "TkIconFont", "TkTooltipFont"):
        try:
            f = tkfont.nametofont(name, root=root)
        except tk.TclError:
            continue
        size = f.cget("size")
        f.configure(size=size - step if size < 0 else size + step)
    return tkfont.nametofont("TkDefaultFont", root=root).metrics("linespace")


def style_dark(root):
    root.configure(bg=BG)
    line = bigger_fonts(root)
    st = ttk.Style(root)
    st.theme_use("clam")
    st.configure(".", background=BG, foreground=FG, fieldbackground=FIELD, bordercolor=PANEL,
                 lightcolor=PANEL, darkcolor=PANEL, troughcolor=PANEL, focuscolor=ACCENT,
                 selectbackground=SELECT, selectforeground=FG, insertcolor=FG, arrowcolor=FG)
    st.configure("TFrame", background=BG)
    st.configure("Panel.TFrame", background=PANEL)
    st.configure("TLabel", background=BG, foreground=FG)
    st.configure("Panel.TLabel", background=PANEL, foreground=FG)
    st.configure("Dim.TLabel", background=BG, foreground=DIM)
    st.configure("Head.TLabel", background=PANEL, foreground=DIM)
    st.configure("TButton", background=PANEL, foreground=FG, padding=(10, 4), borderwidth=1)
    st.map("TButton", background=[("active", "#3a3d44"), ("pressed", SELECT)], foreground=[("disabled", DIM)])
    st.configure("Accent.TButton", background=ACCENT, foreground="white")
    st.map("Accent.TButton", background=[("active", "#4752c4")])
    st.configure("TNotebook", background=BG, borderwidth=0)
    st.configure("TNotebook.Tab", background=PANEL, foreground=DIM, padding=(16, 6))
    st.map("TNotebook.Tab", background=[("selected", BG)], foreground=[("selected", FG)])
    st.configure("TEntry", fieldbackground=FIELD, foreground=FG, insertcolor=FG)
    st.configure("TCombobox", fieldbackground=FIELD, foreground=FG, background=PANEL)
    st.map("TCombobox", fieldbackground=[("readonly", FIELD)], foreground=[("readonly", FG)])
    st.configure("Treeview", background=FIELD_RO, fieldbackground=FIELD_RO, foreground=FG, rowheight=line + 8,
                 borderwidth=0)
    st.map("Treeview", background=[("selected", SELECT)])
    st.configure("Treeview.Heading", background=PANEL, foreground=DIM, relief="flat")
    for sb in ("Vertical.TScrollbar", "Horizontal.TScrollbar"):
        st.configure(sb, background=PANEL, troughcolor=BG, arrowcolor=DIM, bordercolor=BG,
                     lightcolor=PANEL, darkcolor=PANEL, gripcount=0)
        st.map(sb, background=[("active", "#3a3d44")])
    st.configure("Sash", background=PANEL, sashthickness=6)
    st.configure("TPanedwindow", background=BG)
    root.option_add("*TCombobox*Listbox.background", FIELD)
    root.option_add("*TCombobox*Listbox.foreground", FG)
    root.option_add("*TCombobox*Listbox.selectBackground", SELECT)
    root.option_add("*Menu.background", PANEL)
    root.option_add("*Menu.foreground", FG)
    root.option_add("*Menu.activeBackground", SELECT)
    root.option_add("*Menu.activeForeground", FG)


def text_menu(widget, editable, extra=()):
    """Right-click menu with Cut / Copy / Paste / Select all (+ extra items)."""
    m = tk.Menu(widget, tearoff=0)
    if editable:
        m.add_command(label="Cut", accelerator="Ctrl+X", command=lambda: widget.event_generate("<<Cut>>"))
    m.add_command(label="Copy", accelerator="Ctrl+C", command=lambda: widget.event_generate("<<Copy>>"))
    if editable:
        m.add_command(label="Paste", accelerator="Ctrl+V", command=lambda: widget.event_generate("<<Paste>>"))
    m.add_separator()
    m.add_command(label="Select all", accelerator="Ctrl+A",
                  command=lambda: (widget.tag_add("sel", "1.0", "end-1c"), widget.focus_set()))
    for label, cmd in extra:
        m.add_separator() if label == "-" else m.add_command(label=label, command=cmd)

    def popup(ev):
        widget.focus_set()
        m.tk_popup(ev.x_root, ev.y_root)
        return "break"
    widget.bind("<Button-3>", popup)
    widget.bind("<Control-a>", lambda ev: (widget.tag_add("sel", "1.0", "end-1c"), "break")[1])
    if not editable:                       # read-only, but selectable and copyable
        def block(ev):
            if ev.state & 4 and ev.keysym.lower() in ("c", "a", "insert"):
                return None
            if ev.keysym in ("Left", "Right", "Up", "Down", "Home", "End", "Prior", "Next",
                             "Shift_L", "Shift_R", "Control_L", "Control_R"):
                return None
            return "break"
        widget.bind("<Key>", block)
        for seq in ("<<Paste>>", "<<Cut>>", "<<Clear>>", "<<PasteSelection>>"):
            widget.bind(seq, lambda ev: "break")


def text_box(parent, editable):
    return tk.Text(parent, wrap="word", height=2, undo=editable, relief="flat", borderwidth=0,
                   highlightthickness=1, highlightbackground=PANEL, highlightcolor=ACCENT,
                   bg=FIELD if editable else FIELD_RO, fg=FG, insertbackground=FG,
                   selectbackground=SELECT, selectforeground=FG, padx=6, pady=4, font="TkFixedFont")


def photo_from_rgb(rgb: np.ndarray, zoom: int) -> tk.PhotoImage:
    h, w = rgb.shape[:2]
    base = tk.PhotoImage(data=b"P6 %d %d 255\n" % (w, h) + np.ascontiguousarray(rgb).tobytes(), format="PPM")
    if zoom == 1:
        return base
    photo = tk.PhotoImage(width=w * zoom, height=h * zoom)
    photo.tk.call(photo, "copy", base, "-zoom", zoom, zoom)
    return photo


# ================================================================== translator tab
FILTERS = ["All", "Untranslated", "Problems", "Needs review", "Verbs / UI", "Hotspot names", "Item names",
           "Messages", "Text pages", "Menus and window"]


class Translator(ttk.Frame):
    """Every text as a row (German | translation); the selected row opens below in two boxes side by side:
    the German original (read-only, copyable) and the translation (editable).  Changes apply as you type."""

    def __init__(self, master, app):
        ttk.Frame.__init__(self, master)
        self.app = app
        self.language = None
        self.data = {}
        self.entries = []
        self.by_key = {}
        self.font = gfont.OriginalBitmapFont.load(os.path.join(PICTURES, "Erbe2Font.dat"))
        self.dirty = False
        self.current = None
        self._loading = False
        self._preview_photo = None

        bar = ttk.Frame(self, padding=(8, 8, 8, 4))
        bar.pack(fill="x")
        ttk.Label(bar, text="Language").pack(side="left")
        self.lang_box = ttk.Combobox(bar, state="readonly", width=16)
        self.lang_box.bind("<<ComboboxSelected>>", lambda ev: self.pick_language())
        self.lang_box.pack(side="left", padx=(4, 6))
        ttk.Button(bar, text="New language...", command=self.new_language).pack(side="left")
        ttk.Button(bar, text="Save  (Ctrl+S)", command=self.save).pack(side="left", padx=(16, 0))
        ttk.Button(bar, text="Sync", command=lambda: self.open_language(self.language)).pack(
            side="left", padx=(6, 0))
        ttk.Label(bar, text="Show").pack(side="left", padx=(16, 4))
        self.filter = ttk.Combobox(bar, state="readonly", width=15, values=FILTERS)
        self.filter.current(0)
        self.filter.bind("<<ComboboxSelected>>", lambda ev: self.refilter())
        self.filter.pack(side="left")
        ttk.Label(bar, text="Find").pack(side="left", padx=(16, 4))
        self.search = tk.StringVar()
        ent = ttk.Entry(bar, textvariable=self.search, width=20)
        ent.pack(side="left", fill="x", expand=True)
        self.search.trace_add("write", lambda *a: self.refilter())     # filters as you type

        pane = ttk.PanedWindow(self, orient="vertical")
        pane.pack(fill="both", expand=True, padx=8)
        top = ttk.Frame(pane)
        self.tree = ttk.Treeview(top, columns=("de", "tr"), show="headings", selectmode="browse")
        self.tree.heading("de", text="German original")
        self.tree.heading("tr", text="Translation")
        self.tree.column("de", width=560)
        self.tree.column("tr", width=560)
        for tag, colour in (("todo", DIM), ("ok", FG), ("warn", WARN), ("error", ERR)):
            self.tree.tag_configure(tag, foreground=colour)
        sb = ttk.Scrollbar(top, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda ev: self.select())
        list_menu = tk.Menu(self.tree, tearoff=0)
        list_menu.add_command(label="Copy German", command=lambda: self.copy_cell("de"))
        list_menu.add_command(label="Copy translation", command=lambda: self.copy_cell("tr"))
        list_menu.add_command(label="Copy key", command=lambda: self.copy_cell("key"))

        def popup(ev):
            row = self.tree.identify_row(ev.y)
            if row:
                self.tree.selection_set(row)
                list_menu.tk_popup(ev.x_root, ev.y_root)
        self.tree.bind("<Button-3>", popup)
        self.tree.bind("<Control-c>", lambda ev: self.copy_cell("de"))
        self.tree.bind("<Return>", lambda ev: (self.tr.focus_set(), "break")[1])
        pane.add(top, weight=3)

        bottom = ttk.Frame(pane, style="Panel.TFrame", padding=(8, 6))
        bottom.columnconfigure(0, weight=1, uniform="c")
        bottom.columnconfigure(1, weight=1, uniform="c")
        bottom.rowconfigure(1, weight=1)
        self.head = ttk.Label(bottom, text="", style="Head.TLabel")
        self.head.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 4))
        right = ttk.Frame(bottom, style="Panel.TFrame")
        right.grid(row=2, column=1, sticky="e", pady=(4, 2))
        self.review_button = ttk.Button(right, text="Mark reviewed", command=self.mark_reviewed)
        self.review_button.pack(side="right", padx=(8, 0))
        self.stats = ttk.Label(right, text="", style="Head.TLabel")
        self.stats.pack(side="right")
        self.de = text_box(bottom, editable=False)
        self.tr = text_box(bottom, editable=True)
        self.de.configure(height=7)
        self.tr.configure(height=7)
        self.de.grid(row=1, column=0, sticky="nsew", padx=(0, 4))
        self.tr.grid(row=1, column=1, sticky="nsew", padx=(4, 0))
        text_menu(self.de, False, extra=[("Copy all", lambda: self.copy_text(self.de))])
        text_menu(self.tr, True, extra=[("Copy German text here", self.copy_german_here),
                                        ("Clear translation", lambda: self.tr.delete("1.0", "end"))])
        self.tr.bind("<<Modified>>", lambda ev: self._changed())
        for seq in ("<Control-Return>", "<Alt-Down>", "<Control-Next>"):
            self.tr.bind(seq, lambda ev: (self.move(1), "break")[1])
        for seq in ("<Alt-Up>", "<Control-Prior>"):
            self.tr.bind(seq, lambda ev: (self.move(-1), "break")[1])
        ttk.Label(bottom, text="Ctrl+Enter next   Alt+Up/Down move   Pages: blank line = gap, --- = new page", style="Head.TLabel").grid(row=2, column=0, sticky="w",
                                                                              pady=(4, 2))
        self.info = ttk.Label(bottom, text="", style="Panel.TLabel", wraplength=1300)
        self.info.grid(row=3, column=0, columnspan=2, sticky="w")
        pv = ttk.Frame(bottom, style="Panel.TFrame")
        pv.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(4, 0))
        self.preview = tk.Canvas(pv, height=40, bg="black", highlightthickness=0)
        xs = ttk.Scrollbar(pv, orient="horizontal", command=self.preview.xview)
        self.preview.configure(xscrollcommand=xs.set)
        self.preview.pack(fill="x")
        xs.pack(fill="x")
        pane.add(bottom, weight=2)

    # -------------------------------------------------------------- languages
    def languages(self):
        return [c for c in i18n.available_languages() if c != i18n.SOURCE_LANGUAGE]

    def fill_language_box(self):
        codes = self.languages()
        self.lang_box.configure(values=["%s (%s)" % (i18n.language_name(c), c) for c in codes])
        if self.language in codes:
            self.lang_box.current(codes.index(self.language))

    def pick_language(self):
        code = self.languages()[self.lang_box.current()]
        if code != self.language and self.confirm_discard():
            self.open_language(code)
        else:
            self.fill_language_box()

    def new_language(self):
        if not self.confirm_discard():
            return
        code = simpledialog.askstring(TITLE, "Language code (two letters, e.g. fr, it, el):", parent=self)
        if not code:
            return
        code = code.strip().lower()
        if not code.isalpha() or not 2 <= len(code) <= 3 or code == i18n.SOURCE_LANGUAGE:
            messagebox.showerror(TITLE, "Use a two- or three-letter code other than de.", parent=self)
            return
        if code in self.languages():
            self.open_language(code)
            return
        name = simpledialog.askstring(TITLE, "The language's own name (shown in the game's Language menu), "
                                             "e.g. Français:", parent=self) or code
        self.open_language(code, new_name=name.strip())

    def open_language(self, code, new_name=None):
        """Syncs lang/<code>.json with the code (adds new texts, flags changed ones), then loads it."""
        if code is None:
            return
        i18n.set_language(code if code in self.languages() else i18n.SOURCE_LANGUAGE)
        log = io.StringIO()
        try:
            with contextlib.redirect_stdout(log):
                counts, problems = i18n_tool.update(code)
        except Exception as ex:
            messagebox.showerror(TITLE, "Cannot read the translations for %s:\n%s" % (code, ex), parent=self)
            return
        self.data = i18n_tool.load(code)
        if new_name:
            self.data["_name"] = new_name
            i18n_tool.save(code, self.data)
        self.language = code
        i18n.set_language(code)                       # font metrics of the translation (apostrophe, '?')
        self.reload_font()                            # the font as edited for this language, if it was
        self.app.assets.fill_languages()              # a new language can have its own pictures too
        self.entries = [Entry(k, v, code) for k, v in self.data.items() if not k.startswith("_")]
        self.by_key = {e.key: e for e in self.entries}
        for e in self.entries:
            check_entry(e)
        self.dirty = False
        self.current = None
        self.fill_language_box()
        self.refilter()
        self.update_stats()
        self.app.settings["language"] = code
        self.app.save_settings()
        msg = "%s: %d texts; %d new, %d changed in German since the last sync" % (
            i18n.language_name(code), len(self.entries), counts["new"], counts["changed"])
        if problems:
            msg += "; %d problem(s) in the code - see the console" % len(problems)
            print("\n".join(problems))
        self.app.status(msg)

    def reload_font(self):
        self.font = gfont.OriginalBitmapFont.load(os.path.join(PICTURES, "Erbe2Font.dat"))   # per language
        if self.current is not None:
            self.show(self.current)

    # -------------------------------------------------------------- list
    @staticmethod
    def _one_line(s):
        return s.replace("\r", "").replace("\n", " \u21b5 ")

    @staticmethod
    def _tag(e):
        if not e.text.strip():
            return "error" if e.review else "todo"
        if e.problems:
            return "error" if any(p[0] == "error" for p in e.problems) else "warn"
        return "ok"

    def _row(self, e):
        return self._one_line(e.de), self._one_line(e.text)

    def refilter(self):
        f, q = self.filter.get(), self.search.get().strip().lower()
        keep = self.current.key if self.current else None
        self.tree.delete(*self.tree.get_children())
        for e in self.entries:
            show = (f == "All" or (f == "Untranslated" and not e.text.strip())
                    or (f == "Problems" and e.problems) or (f == "Needs review" and e.review) or f == e.category)
            if show and q:
                show = q in e.de.lower() or q in e.text.lower() or q in e.key.lower()
            if show:
                self.tree.insert("", "end", iid=e.key, values=self._row(e), tags=(self._tag(e),))
        rows = self.tree.get_children()
        if rows:
            pick = keep if keep is not None and self.tree.exists(keep) else rows[0]
            self.tree.selection_set(pick)
            self.tree.see(pick)
        else:
            self.current = None
            self._fill_editor(None)

    def select(self):
        sel = self.tree.selection()
        if not sel:
            return
        e = self.by_key[sel[0]]
        if e is not self.current:
            self.current = e
            self._fill_editor(e)

    def _fill_editor(self, e):
        self._loading = True
        for t, s in ((self.de, e.de if e else ""), (self.tr, e.text if e else "")):
            t.delete("1.0", "end")
            t.insert("1.0", s)
        self.tr.edit_reset()
        self.tr.edit_modified(False)
        self._loading = False
        if e:
            self._header(e)
            self.show(e)
        self.review_button.state(["!disabled"] if e and e.review else ["disabled"])

    def _header(self, e):
        n = self.entries.index(e) + 1
        limits = {"Text pages": "wrapped to 320 px, 6 lines a page", "Menus and window": "window text: no limits",
                  "Hotspot names": "name in the command line", "Item names": "name in the command line"}
        block = i18n.REGISTRY.get(e.key)
        extra = "    " + SINGLE_PAGE_NOTE if block is not None and getattr(block, "single_page", False) else ""
        self.head.configure(text="#%d of %d    %s    %s: %s%s    %s" % (
            n, len(self.entries), e.key, e.category, limits.get(e.category, "one line, 320 px"), extra, e.where))

    def _changed(self):
        if not self.tr.edit_modified():
            return
        self.tr.edit_modified(False)
        e = self.current
        if self._loading or e is None:
            return
        e.text = self.tr.get("1.0", "end-1c")
        self.data[e.key][self.language] = e.text
        check_entry(e)
        if self.tree.exists(e.key):
            self.tree.item(e.key, values=self._row(e), tags=(self._tag(e),))
        self.dirty = True
        self.show(e)
        self.update_stats()

    def mark_reviewed(self):
        e = self.current
        if not e or not e.review:
            return
        e.review, e.de_previous = False, None
        self.data[e.key].pop("review", None)
        self.data[e.key].pop("de_previous", None)
        check_entry(e)
        self.tree.item(e.key, values=self._row(e), tags=(self._tag(e),))
        self.review_button.state(["disabled"])
        self.dirty = True
        self.show(e)
        self.update_stats()

    def move(self, step):
        rows = self.tree.get_children()
        if not rows:
            return
        cur = self.tree.selection()
        i = rows.index(cur[0]) if cur else -1
        i = max(0, min(len(rows) - 1, i + step))
        self.tree.selection_set(rows[i])
        self.tree.see(rows[i])
        self.tr.focus_set()
        self.tr.mark_set("insert", "end-1c")

    def copy_cell(self, which):
        e = self.current
        if e:
            self.clipboard_clear()
            self.clipboard_append({"de": e.de, "tr": e.text, "key": e.key}[which])
            self.app.status("Copied the %s" % {"de": "German text", "tr": "translation", "key": "key"}[which])

    def copy_text(self, widget):
        self.clipboard_clear()
        self.clipboard_append(widget.get("1.0", "end-1c"))

    def copy_german_here(self):
        if self.current:
            self.tr.delete("1.0", "end")
            self.tr.insert("1.0", self.current.de)

    def update_stats(self):
        n = len(self.entries)
        done = sum(1 for e in self.entries if e.text.strip())
        err = sum(1 for e in self.entries if any(p[0] == "error" for p in e.problems))
        warn = sum(1 for e in self.entries if e.problems) - err
        review = sum(1 for e in self.entries if e.review)
        self.stats.configure(text="%d/%d translated   %d errors   %d warnings   %d to review%s" % (
            done, n, err, warn, review, "   (unsaved)" if self.dirty else ""))

    # -------------------------------------------------------------- preview in the game font
    def _render_line(self, text, width=320, color=(255, 255, 255)):
        mask = self.font._line_mask(text)
        w = max(width, gfont.measure_pixel_width(text) + 8)
        img = np.zeros((10, w, 3), dtype=np.uint8)
        part = mask[:, :w]
        img[1:9, :part.shape[1]][part] = color
        return img

    def show(self, e):
        """The translation (or the German, while untranslated) drawn in the game's own font."""
        text = e.text if e.text.strip() else e.de
        c = self.preview
        c.delete("all")
        msgs = []
        z = 2
        if e.category == "Menus and window":
            img = None
            msgs.append("Shown by the window in the system font")
        elif e.kind == "block":
            if e.text.strip() or e.key not in i18n.REGISTRY:
                pages = i18n.layout(text)
            else:
                pages = i18n.REGISTRY[e.key].de_pages        # German exactly as the original places it
            colour = tuple(int(v) for v in TextPalette.ARRAY[31])
            tiles = []
            for page in pages:
                tile = np.zeros((64, 320, 3), dtype=np.uint8)
                for line, y in page:
                    row = self._render_line(line, 320, colour)[:, :320]
                    y0 = max(0, min(54, y - 1))
                    tile[y0:y0 + 10] = np.maximum(tile[y0:y0 + 10], row[:min(10, 64 - y0)])
                tiles.append(tile)
            gap = np.full((64, 6, 3), 70, dtype=np.uint8)
            parts = []
            for t in tiles:
                parts += [t, gap]
            img = np.concatenate(parts[:-1], axis=1)
            msgs.append("%d page%s" % (len(pages), "" if len(pages) == 1 else "s"))
        else:
            lines = text.split("\n")
            rows = [self._render_line(l) for l in lines]
            w = max(r.shape[1] for r in rows)
            img = np.zeros((10 * len(rows), w, 3), dtype=np.uint8)
            for i, r in enumerate(rows):
                img[i * 10:(i + 1) * 10, :r.shape[1]] = r
            msgs.append("width %s px" % " / ".join(str(gfont.measure_pixel_width(l)) for l in lines))
        if img is not None:
            self._preview_photo = photo_from_rgb(img, z)
            c.configure(height=img.shape[0] * z + 4, scrollregion=(0, 0, img.shape[1] * z, img.shape[0] * z))
            c.create_image(0, 2, image=self._preview_photo, anchor="nw")
            if e.kind != "block":
                c.create_line(320 * z, 0, 320 * z, img.shape[0] * z + 4, fill=ERR, dash=(3, 3))
        else:
            c.configure(height=4)
        msg = "In the game font (%s): %s" % ("translation" if e.text.strip() else "German, untranslated",
                                             ", ".join(msgs))
        if e.problems:
            msg += "    " + "; ".join(("ERROR: " if p[0] == "error" else "note: ") + p[1] for p in e.problems)
        tag = self._tag(e)
        self.info.configure(text=msg, foreground=ERR if tag == "error" else WARN if tag == "warn" else FG)

    # -------------------------------------------------------------- files
    def confirm_discard(self):
        if not self.dirty:
            return True
        r = messagebox.askyesnocancel(TITLE, "Save the changed translations first?", parent=self)
        if r is None:
            return False
        return self.save() if r else True

    def save(self):
        if not self.language:
            return False
        try:
            i18n_tool.save(self.language, self.data)
        except OSError as ex:
            messagebox.showerror(TITLE, "Cannot save:\n%s" % ex, parent=self)
            return False
        self.dirty = False
        self.update_stats()
        self.app.status("Saved %s" % i18n_tool.lang_path(self.language))
        return True

    def play(self, language=None):
        language = language or self.language
        if not language:
            return
        if self.dirty and not self.save():
            return
        if language != self.language:
            subprocess.Popen([sys.executable, GAME_SCRIPT, "--language", language], cwd=HERE)
            self.app.status("Started the game in %s" % i18n.language_name(language))
            return
        errors = sum(1 for e in self.entries if any(p[0] == "error" for p in e.problems))
        subprocess.Popen([sys.executable, GAME_SCRIPT, "--language", self.language], cwd=HERE)
        self.app.status("Started the game in %s%s" % (i18n.language_name(self.language),
                                                      " (%d texts still have errors)" % errors if errors else ""))


# ================================================================== assets tab
class Assets(ttk.Frame):
    def __init__(self, master, app):
        ttk.Frame.__init__(self, master)
        self.app = app
        self.assets = build_assets()
        self.by_name = {a.name: a for a in self.assets}
        self.sheet = None
        self.language = app.settings.get("asset_language") or i18n.SOURCE_LANGUAGE
        self.zoom = tk.IntVar(value=int(app.settings.get("zoom", 2)))
        left = ttk.Frame(self, padding=(8, 8, 4, 8))
        left.pack(side="left", fill="y")
        lang_bar = ttk.Frame(left)
        lang_bar.pack(side="top", fill="x", pady=(0, 6))
        ttk.Label(lang_bar, text="Pictures for").pack(side="left")
        self.lang_box = ttk.Combobox(lang_bar, state="readonly", width=18)
        self.lang_box.bind("<<ComboboxSelected>>", lambda ev: self.set_language(self.codes[self.lang_box.current()]))
        self.lang_box.pack(side="left", padx=(6, 6))
        self.folder = ttk.Label(left, text="", style="Dim.TLabel")
        self.folder.pack(side="top", fill="x", pady=(0, 6))
        self.codes = []
        self.tree = ttk.Treeview(left, columns=("role", "state"), show="tree headings", height=24, selectmode="browse")
        self.tree.heading("#0", text="File")
        self.tree.column("#0", width=190, stretch=False)
        self.tree.heading("role", text="Contents")
        self.tree.column("role", width=230, stretch=False)
        self.tree.heading("state", text="")
        self.tree.column("state", width=70, stretch=False)
        self.tree.tag_configure("edited", foreground=WARN)
        self.tree.tag_configure("unused", foreground=DIM)
        sb = ttk.Scrollbar(left, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="y")
        sb.pack(side="left", fill="y")
        self.tree.bind("<<TreeviewSelect>>", lambda ev: self.select())

        right = ttk.Frame(self, padding=(4, 8, 8, 8))
        right.pack(side="left", fill="both", expand=True)
        bar = ttk.Frame(right)
        bar.pack(fill="x")
        ttk.Button(bar, text="Export PNG...", command=self.export_one).pack(side="left")
        ttk.Button(bar, text="Export all...", command=self.export_all).pack(side="left", padx=(6, 0))
        ttk.Button(bar, text="Import PNG...", style="Accent.TButton", command=self.import_png).pack(
            side="left", padx=(18, 0))
        ttk.Button(bar, text="Revert", command=self.revert).pack(side="left", padx=(6, 0))
        ttk.Label(bar, text="Zoom").pack(side="left", padx=(18, 4))
        for z in (1, 2, 3, 4):
            tk.Radiobutton(bar, text="%dx" % z, variable=self.zoom, value=z, command=self.redraw, bg=BG, fg=FG,
                           selectcolor=PANEL, activebackground=BG, activeforeground=FG,
                           highlightthickness=0).pack(side="left")
        self.where = ttk.Label(right, text="", style="Dim.TLabel", wraplength=850)
        self.where.pack(fill="x", pady=(6, 4))
        view = ttk.Frame(right)
        view.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(view, bg="#111214", highlightthickness=0, cursor="crosshair")
        xs = ttk.Scrollbar(view, orient="horizontal", command=self.canvas.xview)
        ys = ttk.Scrollbar(view, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(xscrollcommand=xs.set, yscrollcommand=ys.set)
        ys.pack(side="right", fill="y")
        xs.pack(side="bottom", fill="x")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.canvas.bind("<Motion>", self.hover)
        bottom = ttk.Frame(right)
        bottom.pack(fill="x", pady=(6, 0))
        self.pal = tk.Canvas(bottom, width=17 * 18, height=2 * 18, bg=BG, highlightthickness=0)
        self.pal.pack(side="right")
        self.pixel = ttk.Label(bottom, text="", style="Dim.TLabel")
        self.pixel.pack(side="left", anchor="n", fill="x", expand=True)
        self.pal.bind("<Motion>", self.hover_pal)
        self.photo = None

    # -------------------------------------------------------------- languages
    def fill_languages(self):
        self.codes = i18n.available_languages()
        if self.language not in self.codes:
            self.language = i18n.SOURCE_LANGUAGE
        self.lang_box.configure(values=["%s (%s)" % (i18n.language_name(c), c) for c in self.codes])
        self.lang_box.current(self.codes.index(self.language))
        self.folder.configure(text="Imported pictures go to " + os.path.relpath(language_dir(self.language), HERE))

    def set_language(self, code):
        """Shows (and edits) the pictures as the game shows them in this language."""
        self.language = code
        self.app.settings["asset_language"] = code
        self.app.save_settings()
        self.fill_languages()
        self.refresh()
        self.select()
        self.app.status("Assets: pictures for %s - edited copies go to %s" % (
            i18n.language_name(code), os.path.relpath(language_dir(code), HERE)))

    # -------------------------------------------------------------- list
    def is_edited(self, asset):
        ed = edited_path(asset, self.language)
        return os.path.exists(ed) and open(ed, "rb").read() != open(original_path(asset), "rb").read()

    def refresh(self):
        sel = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for a in self.assets:
            if not os.path.exists(original_path(a)):
                continue
            edited = self.is_edited(a)
            state = "edited" if edited else ("unused" if a.kind == "unused" else "")
            self.tree.insert("", "end", iid=a.name, text=a.name, values=(a.role, state),
                             tags=("edited",) if edited else ("unused",) if a.kind == "unused" else ())
        if sel and self.tree.exists(sel[0]):
            self.tree.selection_set(sel[0])
        elif self.tree.get_children():
            self.tree.selection_set(self.tree.get_children()[0])

    def select(self):
        sel = self.tree.selection()
        if not sel:
            return
        asset = self.by_name[sel[0]]
        self.canvas.delete("all")
        self.pal.delete("all")
        if asset.kind == "unused":
            self.sheet = None
            self.where.configure(text="%s   %s" % (original_path(asset), asset.note))
            return
        try:
            self.sheet = Sheet(asset, self.language)
        except Exception as ex:
            self.sheet = None
            self.where.configure(text="Cannot read %s: %s" % (current_path(asset, self.language), ex))
            return
        w, h = self.sheet.size
        path = current_path(asset, self.language)
        state = ("edited for %s" % i18n.language_name(self.language) if path != original_path(asset)
                 else "original")
        detail = {"picture": "%dx%d, 32 colours" % (w, h),
                  "bank": "%d frames on a %dx%d sheet (magenta = gaps), palette of %s" % (
                      len(asset.frames), w, h, "the text page" if asset.palette_from == "text" else asset.palette_from),
                  "font": "%d characters in 16x8 cells, 2 colours (widths are set in erbe2/font.py)" % (w // 16)}[asset.kind]
        self.where.configure(text="%s   %s   (%s)" % (os.path.relpath(path, HERE), detail, state))
        self.redraw()
        self.draw_palette()

    def redraw(self):
        if not self.sheet:
            return
        z = self.zoom.get()
        self.app.settings["zoom"] = z
        self.photo = photo_from_rgb(self.sheet.rgb(), z)
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, image=self.photo, anchor="nw")
        w, h = self.sheet.size
        self.canvas.configure(scrollregion=(0, 0, w * z, h * z))

    def draw_palette(self):
        self.pal.delete("all")
        for i, c in enumerate(self.sheet.display_palette()):
            x, y = (i % 17) * 18, (i // 17) * 18
            self.pal.create_rectangle(x, y, x + 16, y + 16, width=0, fill="#%02x%02x%02x" % c)

    def hover(self, ev):
        if not self.sheet:
            return
        z = self.zoom.get()
        x, y = int(self.canvas.canvasx(ev.x)) // z, int(self.canvas.canvasy(ev.y)) // z
        w, h = self.sheet.size
        if 0 <= x < w and 0 <= y < h:
            i = int(self.sheet.indices[y, x])
            c = self.sheet.display_palette()[i]
            text = "x %d  y %d   colour %d   RGB %d, %d, %d" % (x, y, i, *c)
            frame = self.sheet.frame_at(x, y)
            if frame:
                text += "   %s (%dx%d at byte %d)" % (frame[5], frame[3], frame[4], frame[2])
            elif self.sheet.asset.kind == "font":
                text += "   character %r" % chr(32 + x // 16)
            self.pixel.configure(text=text)

    def hover_pal(self, ev):
        if self.sheet:
            i = (ev.y // 18) * 17 + ev.x // 18
            pal = self.sheet.display_palette()
            if 0 <= i < len(pal):
                self.pixel.configure(text="palette colour %d   RGB %d, %d, %d%s" % (
                    i, *pal[i], "   (gap between frames)" if self.sheet.asset.kind == "bank" and i == len(pal) - 1
                    else ""))

    # -------------------------------------------------------------- export / import
    def export_one(self):
        if not self.sheet:
            return
        name = os.path.splitext(self.sheet.asset.name)[0]
        path = filedialog.asksaveasfilename(title="Export PNG", initialfile=name + ".png", defaultextension=".png",
                                            initialdir=self.app.settings.get("png_dir", HERE),
                                            filetypes=[("PNG image", "*.png")])
        if path:
            self.sheet.export_png(path)
            self.app.settings["png_dir"] = os.path.dirname(path)
            self.app.save_settings()
            self.app.status("Exported %s" % path)

    def export_all(self):
        d = filedialog.askdirectory(title="Export all pictures as PNG to...",
                                    initialdir=self.app.settings.get("png_dir", HERE))
        if not d:
            return
        n = 0
        for a in self.assets:
            if a.kind != "unused" and os.path.exists(original_path(a)):
                Sheet(a, self.language).export_png(os.path.join(d, os.path.splitext(a.name)[0] + ".png"))
                n += 1
        self.app.settings["png_dir"] = d
        self.app.save_settings()
        self.app.status("Exported %d pictures (as shown in %s) to %s" % (n, i18n.language_name(self.language), d))

    def import_png(self, path=None):
        if not self.sheet:
            return
        asset = self.sheet.asset
        path = path or filedialog.askopenfilename(title="Import PNG into %s" % asset.name,
                                                  initialdir=self.app.settings.get("png_dir", HERE),
                                                  filetypes=[("PNG image", "*.png"), ("All files", "*")])
        if not path:
            return
        try:
            indices, approx = self.sheet.import_png(path)
        except Exception as ex:
            messagebox.showerror(TITLE, "Cannot import %s:\n%s" % (path, ex), parent=self)
            return
        w, h = self.sheet.size
        if approx and not messagebox.askyesno(
                TITLE, "%d of %d pixels use colours that are not in the picture's palette. They will be changed "
                       "to the nearest palette colour.\n\nImport anyway?" % (approx, w * h), parent=self):
            return
        changed = int((indices != self.sheet.indices).sum())
        target = edited_path(asset, self.language)
        try:
            data = self.sheet.encode(indices)
            os.makedirs(language_dir(self.language), exist_ok=True)
            tmp = target + ".tmp"
            with open(tmp, "wb") as f:
                f.write(data)
            os.replace(tmp, target)
        except Exception as ex:
            messagebox.showerror(TITLE, "Cannot write the picture:\n%s" % ex, parent=self)
            return
        self.refresh()
        self.select()
        self.app.picture_changed(asset, self.language)
        self.app.status("Imported %s into %s (%d pixels changed); the game uses it in %s"
                        % (os.path.basename(path), os.path.relpath(target, HERE), changed,
                           i18n.language_name(self.language)))

    def revert(self):
        sel = self.tree.selection()
        if not sel:
            return
        asset = self.by_name[sel[0]]
        target = edited_path(asset, self.language)
        if not os.path.exists(target):
            return
        if messagebox.askyesno(TITLE, "Delete %s? In %s the game goes back to the original %s."
                               % (os.path.relpath(target, HERE), i18n.language_name(self.language), asset.name),
                               parent=self):
            os.remove(target)
            folder = language_dir(self.language)
            if os.path.isdir(folder) and not os.listdir(folder):
                os.rmdir(folder)
            self.refresh()
            self.select()
            self.app.picture_changed(asset, self.language)
            self.app.status("Reverted %s for %s" % (asset.name, i18n.language_name(self.language)))


# ================================================================== application
class App:
    def __init__(self, language=None):
        try:
            self.settings = json.load(open(SETTINGS))
        except (OSError, ValueError):
            self.settings = {}
        if not isinstance(self.settings, dict):
            self.settings = {}
        self.root = tk.Tk()
        self.root.title(TITLE)
        self.root.geometry("1440x900")
        style_dark(self.root)
        top = ttk.Frame(self.root, style="Panel.TFrame", padding=(10, 8))
        top.pack(fill="x")
        ttk.Button(top, text="Play in this language  (Ctrl+P)", style="Accent.TButton",
                   command=self.play).pack(side="right")
        ttk.Label(top, text="Game", style="Head.TLabel").pack(side="left")
        ttk.Label(top, text=HERE, style="Panel.TLabel").pack(side="left", padx=(6, 24))
        self.nb = ttk.Notebook(self.root)
        self.nb.pack(fill="both", expand=True)
        self.translator = Translator(self.nb, self)
        self.assets = Assets(self.nb, self)
        self.nb.add(self.translator, text="Translator")
        self.nb.add(self.assets, text="Assets")
        self.statusbar = ttk.Label(self.root, text="", style="Dim.TLabel", padding=(10, 3))
        self.statusbar.pack(fill="x")
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.root.bind_all("<Control-s>", lambda ev: self.translator.save())
        self.root.bind_all("<Control-p>", lambda ev: self.play())
        langs = self.translator.languages()
        start = language or self.settings.get("language") or (langs[0] if langs else None)
        self.root.after(50, lambda: self._start(start))

    def _start(self, code):
        self.assets.fill_languages()
        self.assets.refresh()
        if code:
            self.translator.open_language(code)
        else:
            self.translator.new_language()

    def play(self):
        """The game in the language of the tab in front: the translation, or the pictures' language."""
        on_assets = self.nb.select() == str(self.assets)
        self.translator.play(self.assets.language if on_assets else None)

    def picture_changed(self, asset, language):
        if asset.kind == "font" and language == self.translator.language:
            self.translator.reload_font()

    def save_settings(self):
        try:
            with open(SETTINGS, "w") as f:
                json.dump(self.settings, f, indent=1)
        except OSError:
            pass                                     # read-only folder: just don't remember

    def status(self, text):
        self.statusbar.configure(text=text)

    def close(self):
        if self.translator.confirm_discard():
            self.save_settings()
            self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    App(sys.argv[1] if len(sys.argv) > 1 else None).run()
