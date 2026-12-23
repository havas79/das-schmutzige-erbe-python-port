"""The lower text page: command line, verb menu, inventory icons and modal text (IDA: RenderInventoryPage)."""
from __future__ import annotations

import os

import numpy as np

from ..assets import InvalidDataError, PlanarTextureBank, decode_pixel_indices, planar_byte_count, read_fdl, resolve
from ..audio import SoundEffect
from ..font import measure_pixel_width
from ..i18n import T, pages as resolve_pages
from ..rendering import Texture, TextPalette

MENU_WIDTH = 320
MENU_HEIGHT = 52
MENU_Y = 12


class Interface:
    def __init__(self, menu: Texture, icons: PlanarTextureBank, font, inventory, audio):
        self._menu = menu
        self._icons = icons
        self._font = font
        self._inventory = inventory
        self._audio = audio
        self._command_text = T("message.ok", "Ok.")
        self.message_serial = 0      # increases whenever a response message is set
        self.text_bar_override = None  # hover name / command being built; shown instead of the message
        self._modal_color_index = 0
        self._modal_heading = None
        self._modal_lines = None
        self._modal_option_count = 0
        self._modal_page_index = 0
        self._modal_pages = None

    @property
    def is_modal_visible(self) -> bool:
        return self._modal_lines is not None

    @staticmethod
    def load(picture_directory: str, font, inventory, audio) -> "Interface":
        palette = TextPalette.ARRAY
        graphics = read_fdl(os.path.join(picture_directory, "Menu.fdl"))
        required = planar_byte_count(MENU_WIDTH, MENU_HEIGHT)
        if len(graphics) != required:
            raise InvalidDataError(f"The interaction menu requires {required} bytes but contains {len(graphics)}.")
        menu = Texture(decode_pixel_indices(graphics, MENU_WIDTH, MENU_HEIGHT), palette)
        icon_path = os.path.join(picture_directory, "Icons.fdl")
        key = resolve(icon_path)                     # the icons edited for the current language, if any
        icons = _icon_cache.get(key)
        if icons is None:
            icons = PlanarTextureBank.load(icon_path, 0, 500, 38, 32, 24, palette)
            _icon_cache[key] = icons
        return Interface(menu, icons, font, inventory, audio)

    def clear_message(self) -> None:
        """Empties the response line (a new command started, or the bar showed something else)."""
        self._command_text = ""

    def set_command_text(self, text: str) -> None:
        self._command_text = text
        self.message_serial += 1

    def show_modal_text(self, color_index: int, lines) -> None:
        """Shows a Block (or raw German lines/pages); translated text may span more pages."""
        self.show_modal_text_pages(color_index, lines)

    def show_modal_text_pages(self, color_index: int, pages) -> None:
        pages = resolve_pages(pages)
        self._modal_heading = None
        self._modal_pages = pages
        self._modal_page_index = 0
        self._modal_lines = pages[0]
        self._modal_color_index = color_index
        self._modal_option_count = 0

    def show_advice_text(self, color_index: int, lines) -> None:
        self._audio.play_effect(SoundEffect.Advice)
        self.show_modal_text(color_index, lines)

    def show_advice_text_pages(self, color_index: int, pages) -> None:
        self._audio.play_effect(SoundEffect.Advice)
        self.show_modal_text_pages(color_index, pages)

    def play_click(self) -> None:
        self._audio.play_effect(SoundEffect.Click)

    def play_modal_click(self) -> None:
        if self._modal_lines is not None and self._modal_option_count == 0:
            self.play_click()

    def notify_inventory_changed(self) -> None:
        self._audio.play_effect(SoundEffect.Inventory)

    def show_modal_options(self, heading: str, options) -> None:
        self._modal_heading = str(heading)
        self._modal_lines = [(str(text), 20 + index * 10) for index, text in enumerate(options)]
        self._modal_pages = None
        self._modal_page_index = 0
        self._modal_color_index = 28
        self._modal_option_count = len(options)

    def try_complete_modal_click(self, frame_x: int, frame_y: int):
        """Returns (completed, selected_option)."""
        selected = -1
        if self._modal_lines is None:
            return False, selected
        if self._modal_option_count != 0:
            # C# integer division truncates toward zero.
            selected = int((frame_y - 155) / 10)
            inside = (0 <= frame_x <= 319 and 0 <= selected < self._modal_option_count
                      and 155 + selected * 10 <= frame_y <= 160 + selected * 10)
            if not inside:
                return False, -1
        elif self._modal_pages is not None and self._modal_page_index + 1 < len(self._modal_pages):
            self._modal_page_index += 1
            self._modal_lines = self._modal_pages[self._modal_page_index]
            return False, selected
        self._modal_lines = None
        self._modal_pages = None
        self._modal_page_index = 0
        self._modal_heading = None
        self._modal_option_count = 0
        return True, selected

    def draw(self, viewport) -> None:
        viewport.draw_text_background(TextPalette.get_color(0))
        if self._modal_lines is not None:
            if self._modal_heading is not None:
                x = max(0, (MENU_WIDTH - measure_pixel_width(self._modal_heading)) // 2)
                self._font.draw_line(viewport, self._modal_heading, x, 3, TextPalette.get_color(31))
            color = TextPalette.get_color(self._modal_color_index)
            for text, y in self._modal_lines:
                self._font.draw_line(viewport, text, 0, y, color)
            return
        viewport.draw_text_texture(self._menu, 0, MENU_Y)
        for index, item in enumerate(self._inventory.visible_items(8)):
            x = 186 + (index & 3) * 34
            y = MENU_Y + (index >> 2) * 27
            viewport.draw_text_texture(self._icons[item.value], x, y)
        command = self.text_bar_override if self.text_bar_override is not None else str(self._command_text)
        x = max(0, (MENU_WIDTH - measure_pixel_width(command)) // 2)
        self._font.draw_line(viewport, command, x, 3, TextPalette.get_color(31))


_icon_cache: dict[str, PlanarTextureBank] = {}
_ = np  # numpy is used indirectly through Texture
