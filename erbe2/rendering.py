"""Software renderer replacing raylib: everything is composed into one native 320x200 RGB frame.

The frame is a numpy array that the Tkinter host scales and presents. The public surface mirrors the
original C# Viewport so that the game code can be ported almost line for line.
"""
from __future__ import annotations

import numpy as np

FRAME_WIDTH = 320
FRAME_HEIGHT = 200
SCENE_VIEWPORT_WIDTH = 320
SCENE_HEIGHT = 136
TEXT_HEIGHT = 64

# The one native frame every sequence draws into (IDA: front/back bitplane buffers).
frame = np.zeros((FRAME_HEIGHT, FRAME_WIDTH, 3), dtype=np.uint8)

BLACK = (0, 0, 0)


def _rgb4(value: int) -> tuple[int, int, int]:
    r, g, b = (value >> 8) & 0xF, (value >> 4) & 0xF, value & 0xF
    return (r << 4) | r, (g << 4) | g, (b << 4) | b


class Texture:
    """An indexed image resolved through a palette, with an optional transparent index."""

    __slots__ = ("indices", "transparent_index", "rgb", "mask", "width", "height")

    def __init__(self, indices: np.ndarray, palette: np.ndarray, transparent_index: int = -1):
        self.indices = indices
        self.transparent_index = transparent_index
        self.height, self.width = indices.shape
        self.rgb = None
        self.mask = None
        self.update(palette)

    def update(self, palette: np.ndarray) -> None:
        """Re-resolves the indices through a (32, 3) palette (IDA: ApplyBathroomLight*Palette)."""
        self.rgb = np.ascontiguousarray(np.asarray(palette, dtype=np.uint8)[self.indices])
        if self.transparent_index >= 0:
            self.mask = self.indices != self.transparent_index
        else:
            self.mask = None


class CursorPalette:
    """Colour registers 25-27 used by hardware sprite five."""

    __slots__ = ("colors",)

    def __init__(self, one, two, three):
        self.colors = (tuple(int(c) for c in one), tuple(int(c) for c in two), tuple(int(c) for c in three))

    @staticmethod
    def from_palette(palette) -> "CursorPalette":
        return CursorPalette(palette[25], palette[26], palette[27])

    def resolve(self, sprite_value: int):
        return self.colors[min(sprite_value, 3) - 1]


class TextPalette:
    """The fixed 32-colour palette installed by the lower text-page copper section."""

    COLORS = [_rgb4(v) for v in (
        0x000, 0xAAA, 0xA74, 0x742, 0x800, 0x470, 0x6B0, 0x7F0,
        0xFB0, 0xFF5, 0xB00, 0xF00, 0x333, 0x555, 0x777, 0x888,
        0x541, 0xCCC, 0xFFF, 0xD98, 0xB76, 0x953, 0x000, 0xDDD,
        0xD98, 0xB76, 0x953, 0x257, 0x8AB, 0x58A, 0x000, 0xDDD)]
    ARRAY = np.array(COLORS, dtype=np.uint8)
    CURSOR_PALETTE = None  # filled below

    @staticmethod
    def get_color(index: int):
        return TextPalette.COLORS[index]


TextPalette.CURSOR_PALETTE = CursorPalette.from_palette(TextPalette.COLORS)


def _blit(texture: Texture, dest_x: int, dest_y: int, width: int, height: int,
          clip_left: int, clip_top: int, clip_right: int, clip_bottom: int) -> None:
    """Draws texture scaled (nearest neighbour) to width x height at (dest_x, dest_y), clipped."""
    if width <= 0 or height <= 0:
        return
    left = max(dest_x, clip_left)
    top = max(dest_y, clip_top)
    right = min(dest_x + width, clip_right)
    bottom = min(dest_y + height, clip_bottom)
    if left >= right or top >= bottom:
        return
    if width == texture.width and height == texture.height:
        sx0 = left - dest_x
        sy0 = top - dest_y
        rgb = texture.rgb[sy0:sy0 + bottom - top, sx0:sx0 + right - left]
        mask = None if texture.mask is None else texture.mask[sy0:sy0 + bottom - top, sx0:sx0 + right - left]
    else:
        cols = ((np.arange(left - dest_x, right - dest_x) * 2 + 1) * texture.width) // (2 * width)
        rows = ((np.arange(top - dest_y, bottom - dest_y) * 2 + 1) * texture.height) // (2 * height)
        rgb = texture.rgb[rows[:, None], cols[None, :]]
        mask = None if texture.mask is None else texture.mask[rows[:, None], cols[None, :]]
    target = frame[top:bottom, left:right]
    if mask is None:
        target[...] = rgb
    else:
        target[mask] = rgb[mask]


class Viewport:
    """Maps the original 320x200 viewport over its wider scrollable scene buffer."""

    __slots__ = ("scene_scroll_x",)

    def __init__(self, scene_scroll_x: int = 0):
        self.scene_scroll_x = scene_scroll_x

    @staticmethod
    def for_native_frame(scene_scroll_x: int = 0) -> "Viewport":
        return Viewport(scene_scroll_x)

    def draw_frame(self, texture: Texture) -> None:
        _blit(texture, 0, 0, FRAME_WIDTH, FRAME_HEIGHT, 0, 0, FRAME_WIDTH, FRAME_HEIGHT)

    def draw_scene(self, texture: Texture) -> None:
        """Draws the visible 320x136 window of the 640x136 scene buffer."""
        sx = self.scene_scroll_x
        part = texture.rgb[0:SCENE_HEIGHT, sx:sx + SCENE_VIEWPORT_WIDTH]
        frame[0:part.shape[0], 0:part.shape[1]] = part

    def draw_sprite(self, texture: Texture, x: int, y: int, width: int, height: int) -> None:
        _blit(texture, x - self.scene_scroll_x, y, width, height, 0, 0, FRAME_WIDTH, SCENE_HEIGHT)

    def draw_text_texture(self, texture: Texture, x: int, y: int) -> None:
        _blit(texture, x, SCENE_HEIGHT + y, texture.width, texture.height, 0, 0, FRAME_WIDTH, FRAME_HEIGHT)

    def draw_text_background(self, color) -> None:
        frame[SCENE_HEIGHT:FRAME_HEIGHT, :] = color

    def draw_text_mask(self, mask: np.ndarray, x: int, y: int, color) -> None:
        """Draws a boolean glyph mask onto the text page (replaces per-pixel DrawTextPixel)."""
        top = SCENE_HEIGHT + y
        h, w = mask.shape
        left = max(x, 0)
        t = max(top, 0)
        right = min(x + w, FRAME_WIDTH)
        bottom = min(top + h, FRAME_HEIGHT)
        if left >= right or t >= bottom:
            return
        m = mask[t - top:bottom - top, left - x:right - x]
        frame[t:bottom, left:right][m] = color

    def draw_hardware_cursor(self, pixel_indices: np.ndarray, frame_x: int, frame_y: int,
                             scene_palette: CursorPalette) -> None:
        """Draws the pointer; rows above the copper split use scene colours, rows below the text palette."""
        cx = min(max(int(frame_x), 0), FRAME_WIDTH - 1)
        cy = min(max(int(frame_y), 0), FRAME_HEIGHT - 1)
        text_palette = TextPalette.CURSOR_PALETTE
        h, w = pixel_indices.shape
        for sy in range(h):
            py = cy + sy
            if py >= FRAME_HEIGHT:
                break
            pal = scene_palette if py < SCENE_HEIGHT else text_palette
            row = pixel_indices[sy]
            for sx in range(w):
                value = row[sx]
                if value:
                    px = cx + sx
                    if px < FRAME_WIDTH:
                        frame[py, px] = pal.resolve(value)


def clear(color=BLACK) -> None:
    frame[...] = color


class MouseCursor:
    """The original two-bitplane hardware pointer (IDA: g_default_mouse_sprite_data)."""

    _WORDS = [
        0x0000, 0xFC00, 0x7000, 0x8800, 0x5000, 0x8800, 0x6800, 0x8400,
        0x1400, 0xE200, 0x0A00, 0x9100, 0x0500, 0x0880, 0x0280, 0x0440,
        0x0100, 0x0280, 0x0000, 0x0100, 0x0000, 0x0000, 0x0000, 0x0000,
        0x0000, 0x0000, 0x0000, 0x0000, 0x0000, 0x0000, 0x0000, 0x0000,
    ]

    def __init__(self):
        pixels = np.zeros((16, 16), dtype=np.uint8)
        for y in range(16):
            low = self._WORDS[y * 2]
            high = self._WORDS[y * 2 + 1]
            for x in range(16):
                shift = 15 - x
                pixels[y, x] = ((low >> shift) & 1) | (((high >> shift) & 1) << 1)
        # Trim to the rows that contain pixels to keep per-frame drawing cheap.
        self._pixels = pixels[:10]

    def draw(self, viewport: Viewport, x: int, y: int, scene_palette: CursorPalette) -> None:
        viewport.draw_hardware_cursor(self._pixels, x, y, scene_palette)


class SceneOverlayRenderer:
    """Opaque object-bank patches selected by a scene's mutable overlay mask."""

    PLANE_COUNT = 5
    SCENE_PLANAR_ROW_BYTES = 400
    COMMAND_WORD_COUNT = 5

    def __init__(self, frames, enabled_mask: int):
        self._frames = frames  # list of (Texture, x, y)
        self.enabled_mask = enabled_mask

    @staticmethod
    def load(path: str, expected_graphics_bytes: int, command_words, enabled_mask: int,
             palette) -> "SceneOverlayRenderer":
        from .assets import InvalidDataError, decode_pixel_indices, read_fdl
        if len(command_words) % 5 != 0:
            raise InvalidDataError("The overlay list does not contain complete five-word commands.")
        graphics = read_fdl(path)
        if len(graphics) != expected_graphics_bytes:
            raise InvalidDataError(
                f"The scene object bank requires {expected_graphics_bytes} bytes but contains {len(graphics)}.")
        frames = []
        for index in range(len(command_words) // 5):
            row_copy_bytes, blit_size, x, destination_offset, graphics_offset = command_words[index * 5:index * 5 + 5]
            source_row_bytes = row_copy_bytes - 2
            blit_plane_rows = blit_size >> 6
            if (source_row_bytes <= 0 or (source_row_bytes & 1) != 0 or (blit_size & 0x3F) != row_copy_bytes // 2
                    or blit_plane_rows % 5 != 0 or destination_offset % 400 != 0):
                raise InvalidDataError(f"Overlay command {index} has inconsistent blitter geometry.")
            width = source_row_bytes * 8
            height = blit_plane_rows // 5
            frame_bytes = source_row_bytes * 5 * height
            if graphics_offset > len(graphics) - frame_bytes:
                raise InvalidDataError(f"Overlay command {index} reads past the object bank.")
            indices = decode_pixel_indices(graphics[graphics_offset:graphics_offset + frame_bytes], width, height)
            frames.append((Texture(indices, palette), x, destination_offset // 400))
        return SceneOverlayRenderer(frames, enabled_mask)

    def apply_palette(self, palette) -> None:
        for texture, _, _ in self._frames:
            texture.update(palette)

    def draw(self, viewport: Viewport) -> None:
        for index, (texture, x, y) in enumerate(self._frames):
            if self.enabled_mask & (1 << index):
                viewport.draw_sprite(texture, x, y, texture.width, texture.height)


# ----------------------------------------------------------------------------- hotspot hints (Tab)
WHITE = (255, 255, 255)


def draw_dotted_rect(left: int, top: int, right: int, bottom: int, color=WHITE) -> None:
    """Dotted outline (2 on, 2 off) of a hotspot, clipped to the scene area."""
    bottom = min(bottom, SCENE_HEIGHT - 1)
    for i, x in enumerate(range(left, right + 1)):
        if (i >> 1) & 1 and 0 <= x < FRAME_WIDTH:
            for y in (top, bottom):
                if 0 <= y < SCENE_HEIGHT:
                    frame[y, x] = color
    for i, y in enumerate(range(top, bottom + 1)):
        if (i >> 1) & 1 and 0 <= y < SCENE_HEIGHT:
            for x in (left, right):
                if 0 <= x < FRAME_WIDTH:
                    frame[y, x] = color


def draw_label(mask: np.ndarray, x: int, y: int) -> None:
    """White text with a one-pixel black edge and no background box (the prequel's hint labels)."""
    h, w = mask.shape
    padded = np.zeros((h + 2, w + 2), dtype=bool)
    padded[1:-1, 1:-1] = mask
    edge = padded.copy()
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            edge[1 + dy:h + 1 + dy, 1 + dx:w + 1 + dx] |= mask
    for layer, color in ((edge, BLACK), (padded, WHITE)):
        top, left = y - 1, x - 1
        t, l = max(top, 0), max(left, 0)
        b, r = min(top + h + 2, SCENE_HEIGHT), min(left + w + 2, FRAME_WIDTH)
        if t < b and l < r:
            frame[t:b, l:r][layer[t - top:b - top, l - left:r - left]] = color
