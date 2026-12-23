"""Translation support.

German stays in the source code as the original text, wrapped with a stable key:

    T("bank.clerk.talk", "Ich weiss auch nicht, wo der zweite Schlüssel ist.")        one line
    Block("advice.taxi", [("Das Umweltbundesamt meint:", 5), ...])                     multi-line text
    Block("advice.paper", [[...page 1...], [...page 2...]])                            multi-page text

Object and item names are looked up by key ("object.<Enum>.<Member>", "item.<Member>") with the German
names from the scene catalog / item table as defaults.

Translations live in erbe2/lang/<language>.json, maintained with `python -m erbe2.i18n_tool`.
German is drawn exactly as in the original (same lines, same positions). Translated multi-line text is
wrapped to the 320-pixel text page and split into pages automatically: a line break starts a new line,
a blank line adds a small gap (as between paragraphs in the original), and a line '---' starts a new page.
A missing translation falls back to the German original.
"""
from __future__ import annotations

import json
import os

LANG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lang")
SOURCE_LANGUAGE = "de"

_language = SOURCE_LANGUAGE
_table: dict[str, dict] = {}
REGISTRY: dict[str, "T | Block"] = {}   # every key created so far (module constants register on import)

# Text page geometry (IDA: text page is 320x64; lines are 10 pixels apart starting at y=5).
PAGE_WIDTH = 320
FIRST_LINE_Y = 5
LINE_STEP = 10
PARAGRAPH_GAP = 5
LAST_LINE_Y = 55


def set_language(language: str) -> None:
    """Selects the display language. Can be called while the game runs: texts are looked up as they are
    drawn, so everything on screen switches at once (a page of text already open keeps its language)."""
    global _language, _table
    _language = language
    _table = {}
    if language != SOURCE_LANGUAGE:
        path = os.path.join(LANG_DIR, f"{language}.json")
        with open(path, encoding="utf-8") as handle:
            _table = json.load(handle)
    from . import font
    font.set_extended_glyphs(language != SOURCE_LANGUAGE)


def language() -> str:
    return _language


LANGUAGE_NAMES = {"de": "Deutsch", "en": "English"}


def language_name(code: str) -> str:
    """A language's own name: built in, or the "_name" field of lang/<code>.json (set by the Studio)."""
    if code in LANGUAGE_NAMES:
        return LANGUAGE_NAMES[code]
    try:
        with open(os.path.join(LANG_DIR, f"{code}.json"), encoding="utf-8") as handle:
            return json.load(handle).get("_name") or code
    except (OSError, ValueError):
        return code


def available_languages() -> list[str]:
    names = [SOURCE_LANGUAGE]
    if os.path.isdir(LANG_DIR):
        names += sorted(f[:-5] for f in os.listdir(LANG_DIR) if f.endswith(".json"))
    return names


def _translation(key: str):
    entry = _table.get(key)
    if entry is None:
        return None
    text = entry.get(_language)
    return text if text else None


def lookup(key: str, german: str) -> str:
    """Translated text for key, or the German original."""
    if _language == SOURCE_LANGUAGE:
        return german
    return _translation(key) or german


class T:
    """One line of displayed text. str(t) gives the text in the current language."""

    __slots__ = ("key", "de")

    def __init__(self, key: str, de: str):
        self.key = key
        self.de = de
        REGISTRY.setdefault(key, self)

    def __str__(self) -> str:
        return lookup(self.key, self.de)

    def __repr__(self) -> str:
        return f"T({self.key!r}, {self.de!r})"


class Block:
    """Multi-line text shown on the text page, possibly over several pages."""

    __slots__ = ("key", "de_pages", "single_page")

    def __init__(self, key: str, de, single_page: bool = False):
        self.key = key
        # Accept one page [(text, y), ...] or several pages [[(text, y), ...], ...].
        self.de_pages = [de] if de and isinstance(de[0], tuple) else de
        self.single_page = single_page
        REGISTRY.setdefault(key, self)

    def de_text(self) -> str:
        """German as editable text: lines separated by newlines, blank line = gap, '---' = page break."""
        out = []
        for index, page in enumerate(self.de_pages):
            if index:
                out.append("---")
            previous_y = None
            for text, y in page:
                if previous_y is not None and y - previous_y > LINE_STEP:
                    out.append("")
                out.append(text)
                previous_y = y
        return "\n".join(out)

    def pages(self):
        """Pages as lists of (text, y) for the current language."""
        if _language == SOURCE_LANGUAGE:
            return self.de_pages
        text = _translation(self.key)
        if not text:
            return self.de_pages
        return layout(text)


def layout(text: str):
    """Wraps translated text: a line break starts a new line, a blank line also adds a small gap,
    and a line '---' starts a new page."""
    from .font import measure_pixel_width
    pages = []
    for page_text in text.split("\n---\n"):
        page = []
        y = FIRST_LINE_Y
        for p_index, paragraph in enumerate(page_text.split("\n\n")):
            if not paragraph.split():
                continue
            if p_index and page:
                y += PARAGRAPH_GAP
            for forced_line in paragraph.split("\n"):
                words = forced_line.split()
                if not words:
                    continue
                page, y = _wrap_line(words, page, y, pages, measure_pixel_width)
        if page:
            pages.append(page)
    return pages or [[("", FIRST_LINE_Y)]]


def _wrap_line(words, page, y, pages, measure_pixel_width):
    """Adds words as lines of at most PAGE_WIDTH pixels, starting a new page when the current one is full."""
    line = ""
    for word in words:
        candidate = f"{line} {word}" if line else word
        if not line or measure_pixel_width(candidate) <= PAGE_WIDTH:
            line = candidate
            continue
        page, y = _add_line(line, page, y, pages)
        line = word
    return _add_line(line, page, y, pages)


def _add_line(line, page, y, pages):
    if y > LAST_LINE_Y:
        pages.append(page)
        page, y = [], FIRST_LINE_Y
    page.append((line, y))
    return page, y + LINE_STEP


def text(value) -> str:
    """Resolves T objects; plain strings (already final) pass through."""
    return str(value) if value is not None else value


def pages(value):
    """Resolves a Block, a single page [(text, y)] or a list of pages."""
    if isinstance(value, Block):
        return value.pages()
    if value and isinstance(value[0], tuple):
        return [value]
    return value


# ----------------------------------------------------------------- names used in the command line
def object_name(scene_object) -> str:
    """Name of a scene hotspot; key object.<EnumClass>.<Member>."""
    oid = scene_object.id
    return lookup(f"object.{type(oid).__name__}.{oid.name}", scene_object.name)


def item_name(item, german: str) -> str:
    return lookup(f"item.{item.name}", german)
