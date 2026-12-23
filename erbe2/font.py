"""The original variable-width bitmap font (IDA: g_font_glyph_data, k_font_glyph_widths)."""
from __future__ import annotations

import numpy as np

from .assets import InvalidDataError

GLYPH_CELL_BYTES = 2
ATLAS_ROW_BYTES = 182
RENDERED_GLYPH_ROWS = 8
REQUIRED_FILE_BYTES = ATLAS_ROW_BYTES * RENDERED_GLYPH_ROWS

GLYPH_WIDTHS = [
    6, 3, 6, 6, 6, 6, 0, 0, 4, 4, 0, 6, 3, 5, 3, 8, 6, 5, 6, 6, 6, 6, 6, 6, 6, 6, 3, 0, 5, 5, 5, 6,
    0, 6, 6, 6, 6, 6, 6, 6, 6, 3, 6, 6, 5, 8, 7, 6, 6, 6, 6, 6, 5, 6, 6, 8, 6, 6, 6, 0, 0, 0, 0, 0,
    0, 6, 6, 6, 6, 6, 6, 6, 6, 3, 6, 6, 3, 8, 6, 6, 6, 6, 6, 6, 6, 6, 6, 8, 6, 6, 6, 0,
]

_LEGACY = {"ä": "#", "Ä": "#", "ö": "$", "Ö": "$", "ü": "%", "Ü": "%", "?": "@"}

APOSTROPHE = ord("'") - ord(" ")
QUESTION = ord("@") - ord(" ")
_extended = False


def set_extended_glyphs(on: bool) -> None:
    """For translations: adds an apostrophe (cut from the double-quote glyph) and gives '?' a real advance.

    The original font has no apostrophe and its question mark has zero width (the German texts add an
    extra space after it). German keeps the original metrics. Can be switched while the game runs.
    """
    global _extended
    _extended = on
    GLYPH_WIDTHS[APOSTROPHE] = 3 if on else 0
    GLYPH_WIDTHS[QUESTION] = 6 if on else 0


def enable_extended_glyphs() -> None:
    set_extended_glyphs(True)


def glyph_index(character: str) -> int:
    """Resolves semantic characters to the punctuation slots repurposed by the original atlas."""
    return ord(_LEGACY.get(character, character)) - ord(" ")


def measure_pixel_width(text: str) -> int:
    return sum(GLYPH_WIDTHS[glyph_index(c)] for c in text)


class OriginalBitmapFont:
    def __init__(self, glyph_data: bytes):
        self._masks = []
        for glyph in range(len(GLYPH_WIDTHS)):
            if glyph * GLYPH_CELL_BYTES >= ATLAS_ROW_BYTES:
                self._masks.append(None)
                continue
            mask = np.zeros((RENDERED_GLYPH_ROWS, 16), dtype=bool)
            for row in range(RENDERED_GLYPH_ROWS):
                offset = row * ATLAS_ROW_BYTES + glyph * GLYPH_CELL_BYTES
                bits = (glyph_data[offset] << 8) | glyph_data[offset + 1]
                for x in range(16):
                    mask[row, x] = bool(bits & (0x8000 >> x))
            self._masks.append(mask if mask.any() else None)
        quote = self._masks[ord('"') - ord(" ")]
        self._apostrophe = None
        if self._masks[APOSTROPHE] is None and quote is not None:
            columns = [x for x in range(16) if quote[:, x].any()]
            first = [x for x in columns if x - columns[0] < len(columns) // 2 or x <= columns[0] + 1]
            self._apostrophe = np.zeros_like(quote)
            self._apostrophe[:, first] = quote[:, first]
        self._line_cache: dict[tuple[str, bool], np.ndarray] = {}

    @staticmethod
    def load(path: str) -> "OriginalBitmapFont":
        from .assets import resolve
        with open(resolve(path), "rb") as handle:
            data = handle.read()
        if len(data) != REQUIRED_FILE_BYTES:
            raise InvalidDataError(f"The original font requires {REQUIRED_FILE_BYTES} bytes but contains {len(data)}.")
        return OriginalBitmapFont(data)

    def _line_mask(self, text: str) -> np.ndarray:
        mask = self._line_cache.get((text, _extended))
        if mask is None:
            width = measure_pixel_width(text) + 16
            mask = np.zeros((RENDERED_GLYPH_ROWS, width), dtype=bool)
            pen = 0
            for character in text:
                index = glyph_index(character)
                glyph = self._masks[index]
                if index == APOSTROPHE and _extended and self._apostrophe is not None:
                    glyph = self._apostrophe
                if glyph is not None:
                    mask[:, pen:pen + 16] |= glyph
                pen += GLYPH_WIDTHS[index]
            if len(self._line_cache) > 512:
                self._line_cache.clear()
            self._line_cache[(text, _extended)] = mask
        return mask

    def draw_line(self, viewport, text: str, x: int, y: int, color) -> None:
        """IDA: DrawTextLineAtLeftEdge."""
        viewport.draw_text_mask(self._line_mask(text), x, y, color)
