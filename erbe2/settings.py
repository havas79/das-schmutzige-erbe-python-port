"""Player preferences, kept in erbe2.ini next to run_erbe2.py.

Every menu option is saved as soon as it changes. A missing or damaged file just gives the defaults.
"""
from __future__ import annotations

import configparser
import os

PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "erbe2.ini")

# (section, option, default)
SPEEDS = (100, 75, 50, 25)   # game speed choices; 100 = the original 50 Hz pace

_FIELDS = {
    "hints": ("game", "hotspot_hints", True),
    "easy_controls": ("game", "easy_controls", True),
    "skip_intro": ("game", "skip_intro", False),
    "speed": ("game", "speed", 100),            # percent of the original speed: 100, 75, 50 or 25
    "language": ("game", "language", "de"),
    "fullscreen": ("graphics", "fullscreen", False),
    "aspect": ("graphics", "aspect_4_3", False),
    "scale": ("graphics", "window_scale", 0),   # 0 = largest size that fits the screen, at most 4x
    "music": ("sound", "music", True),
    "sound_effects": ("sound", "sound_effects", True),
}


class Settings:
    def __init__(self, path: str = PATH):
        self.path = path
        for name, (_, _, default) in _FIELDS.items():
            setattr(self, name, default)

    def load(self) -> "Settings":
        parser = configparser.ConfigParser()
        try:
            parser.read(self.path, encoding="utf-8")
        except (configparser.Error, OSError, UnicodeDecodeError):
            return self
        for name, (section, option, default) in _FIELDS.items():
            try:
                if isinstance(default, bool):
                    value = parser.getboolean(section, option)
                elif isinstance(default, str):
                    value = parser.get(section, option).strip()
                elif name == "speed":
                    value = parser.getint(section, option)
                    if value not in SPEEDS:
                        continue
                else:
                    value = max(0, min(8, parser.getint(section, option)))
            except (configparser.Error, ValueError):
                continue
            setattr(self, name, value)
        return self

    def save(self) -> bool:
        parser = configparser.ConfigParser()
        for name, (section, option, _) in _FIELDS.items():
            if not parser.has_section(section):
                parser.add_section(section)
            value = getattr(self, name)
            parser.set(section, option, ("true" if value else "false") if isinstance(value, bool) else str(value))
        try:
            with open(self.path, "w", encoding="utf-8") as handle:
                handle.write("# Das schmutzige Erbe - preferences (written by the game's menus)\n")
                parser.write(handle)
            return True
        except OSError:
            return False


current = Settings()
