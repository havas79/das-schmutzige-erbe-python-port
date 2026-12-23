"""Original asset decoding: FDL run-length streams, Amiga planar pictures and frame banks."""
from __future__ import annotations

import os

import numpy as np

from .rendering import Texture

PLANE_COUNT = 5
PALETTE_COLOR_COUNT = 32
PALETTE_BYTE_COUNT = PALETTE_COLOR_COUNT * 2


class InvalidDataError(Exception):
    """Raised when an original asset does not have the expected layout."""


def rgb4_to_color(rgb4: int) -> tuple[int, int, int]:
    """Expands one 0xRGB word by replicating each nibble (IDA: g_current_palette)."""
    r = (rgb4 >> 8) & 0xF
    g = (rgb4 >> 4) & 0xF
    b = rgb4 & 0xF
    return (r << 4) | r, (g << 4) | g, (b << 4) | b


def palette_from_rgb4(words) -> np.ndarray:
    return np.array([rgb4_to_color(w) for w in words], dtype=np.uint8)


def fdl_decode(source: bytes) -> bytes:
    """Expands the marker-escaped RLE stream used by every .fdl asset (IDA: DecompressRleFile)."""
    if len(source) < 5:
        raise InvalidDataError("The packed asset is shorter than its five-byte header.")
    declared = int.from_bytes(source[0:4], "big")
    actual = len(source) - 5
    if declared != actual:
        raise InvalidDataError(f"The packed asset declares {declared} encoded bytes but contains {actual}.")
    marker = source[4]
    payload = source[5:]
    out = bytearray()
    n = len(payload)
    offset = 0
    find = payload.find
    while offset < n:
        nxt = find(marker, offset)
        if nxt < 0:
            out += payload[offset:]
            break
        out += payload[offset:nxt]
        offset = nxt + 1
        if offset == n:
            raise InvalidDataError("The packed asset ends after a run marker.")
        count = payload[offset]
        offset += 1
        if count == 0:
            out.append(marker)
            continue
        if offset == n:
            raise InvalidDataError("The packed asset ends before a run value.")
        out += bytes((payload[offset],)) * count
        offset += 1
    return bytes(out)


def planar_byte_count(width: int, height: int) -> int:
    return width // 8 * PLANE_COUNT * height


def decode_pixel_indices(source: bytes, width: int, height: int) -> np.ndarray:
    """Converts line-interleaved five-plane data into a (height, width) uint8 index array."""
    required = planar_byte_count(width, height)
    if len(source) != required:
        raise InvalidDataError(f"The planar frame requires {required} bytes but contains {len(source)}.")
    bpr = width // 8
    raw = np.frombuffer(source, dtype=np.uint8).reshape(height, PLANE_COUNT, bpr)
    bits = np.unpackbits(raw, axis=2)  # (h, 5, width)
    result = np.zeros((height, width), dtype=np.uint8)
    for plane in range(PLANE_COUNT):
        result |= bits[:, plane, :] << plane
    return result


class AmigaPlanarImage:
    """Indexed picture plus the 32-colour palette stored after its planes."""

    def __init__(self, width: int, height: int, pixel_indices: np.ndarray, palette: np.ndarray):
        self.width = width
        self.height = height
        self.pixel_indices = pixel_indices
        self.palette = palette

    @staticmethod
    def decode(source: bytes, width: int, height: int) -> "AmigaPlanarImage":
        required = planar_byte_count(width, height) + PALETTE_BYTE_COUNT
        if len(source) != required:
            raise InvalidDataError(f"The picture requires {required} decoded bytes but contains {len(source)}.")
        planar = required - PALETTE_BYTE_COUNT
        indices = decode_pixel_indices(source[:planar], width, height)
        words = [int.from_bytes(source[planar + i * 2: planar + i * 2 + 2], "big") for i in range(PALETTE_COLOR_COUNT)]
        return AmigaPlanarImage(width, height, indices, palette_from_rgb4(words))


def language_folder(picture_directory: str, language: str) -> str:
    """Pictures edited for one language (written by erbe2_studio.py): Game/Pictures/<language>/."""
    return os.path.join(picture_directory, language)


def resolve(path: str, language: str | None = None) -> str:
    """The copy of a picture edited for the current language (Pictures/<language>/<file>) replaces the
    original; without one the original is used."""
    if language is None:
        from . import i18n
        language = i18n.language()
    edited = os.path.join(language_folder(os.path.dirname(path), language), os.path.basename(path))
    return edited if os.path.exists(edited) else path


def read_fdl(path: str) -> bytes:
    with open(resolve(path), "rb") as handle:
        return fdl_decode(handle.read())


def load_picture(path: str, width: int, height: int) -> AmigaPlanarImage:
    """IDA: LoadAndDecompressFile + Convert5PlaneImageToChunkyPixels."""
    return AmigaPlanarImage.decode(read_fdl(path), width, height)


class PlanarTextureBank:
    """Fixed-stride planar frames decoded from one packed graphics bank."""

    def __init__(self, textures: list[Texture], transparent_index: int):
        self._textures = textures
        self._transparent_index = transparent_index

    def __getitem__(self, index: int) -> Texture:
        return self._textures[index]

    def __len__(self) -> int:
        return len(self._textures)

    @staticmethod
    def load(path: str, graphics_offset: int, frame_stride: int, frame_count: int, width: int, height: int,
             palette: np.ndarray, transparent_index: int = -1) -> "PlanarTextureBank":
        graphics = read_fdl(path)
        required = graphics_offset + frame_stride * frame_count
        if len(graphics) != required:
            raise InvalidDataError(f"The frame bank requires {required} bytes but contains {len(graphics)}.")
        frame_bytes = planar_byte_count(width, height)
        if frame_bytes > frame_stride:
            raise InvalidDataError(f"A {width}x{height} planar frame does not fit its stride {frame_stride}.")
        textures = []
        for index in range(frame_count):
            start = graphics_offset + index * frame_stride
            indices = decode_pixel_indices(graphics[start:start + frame_bytes], width, height)
            textures.append(Texture(indices, palette, transparent_index))
        return PlanarTextureBank(textures, transparent_index)

    def apply_palette(self, palette: np.ndarray) -> None:
        for texture in self._textures:
            texture.update(palette)

    def replace_pixel_with_transparency(self, frame_index: int, x: int, y: int, expected: int,
                                        palette: np.ndarray) -> None:
        texture = self._textures[frame_index]
        if texture.indices[y, x] != expected:
            raise InvalidDataError(
                f"Frame {frame_index} pixel ({x}, {y}) must have palette index {expected} "
                f"but has {texture.indices[y, x]}.")
        texture.indices[y, x] = self._transparent_index
        texture.update(palette)
