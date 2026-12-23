"""The in-game menu (save, load, continue, quit) and the save-file format.

The save format is byte-identical to the C# port's Erbe2.GAME, so saves are interchangeable.
"""
from __future__ import annotations

import struct

from ..i18n import T
from .scenes.ids import InventoryItemId, SceneId
from .state import ITEM_COUNT, SCENE_COUNT

MAGIC = b"ERBE2CS\0"
FORMAT_VERSION = 1
SAVE_FILE_LENGTH = 166


class SaveFile:
    def __init__(self, path: str):
        self._path = path

    def save(self, state, scene_id) -> bool:
        data = bytearray(MAGIC)

        def word(value):
            data.extend(struct.pack("<H", value & 0xFFFF))

        word(FORMAT_VERSION)
        word(scene_id.value)
        word(state.player_x)
        word(state.player_y)
        for slot in range(SCENE_COUNT):
            scene = SceneId(slot)
            word(state.get_enabled_object_mask(scene))
            word(state.get_overlay_mask(scene))
            word(state.get_transition_flags(scene))
        for slot in range(ITEM_COUNT):
            data.append(1 if state.inventory.contains(InventoryItemId(slot)) else 0)
        word(1 if state.copier_paper_loaded else 0)
        word(1 if state.phone_coin_inserted else 0)
        word(state.shop_progress_flags)
        word(state.story_progress_flags)
        word(1 if state.bathroom_light_on else 0)
        word(state.shopping_bag_fill_level)
        word(state.environmental_task_flags)
        assert len(data) == SAVE_FILE_LENGTH
        try:
            with open(self._path, "wb") as handle:
                handle.write(bytes(data))
            return True
        except OSError:
            return False

    def try_load(self, state):
        """Returns the saved SceneId, or None when there is no valid save."""
        try:
            with open(self._path, "rb") as handle:
                data = handle.read()
        except OSError:
            return None
        if len(data) != SAVE_FILE_LENGTH or data[:len(MAGIC)] != MAGIC:
            return None
        offset = len(MAGIC)

        def word(signed=False):
            nonlocal offset
            value = struct.unpack_from("<h" if signed else "<H", data, offset)[0]
            offset += 2
            return value

        if word() != FORMAT_VERSION:
            return None
        scene_value = word()
        player_x = word(True)
        player_y = word(True)
        masks = [(word(), word(), word()) for _ in range(SCENE_COUNT)]
        owned = [data[offset + i] != 0 for i in range(ITEM_COUNT)]
        offset += ITEM_COUNT
        copier = word() != 0
        coin = word() != 0
        shop = word()
        story = word()
        light = word() != 0
        bag = word()
        environment = word()
        if scene_value >= SCENE_COUNT:
            return None
        scene_id = SceneId(scene_value)
        for slot, (enabled, overlay, transition) in enumerate(masks):
            scene = SceneId(slot)
            state.set_enabled_object_mask(scene, enabled)
            state.set_overlay_mask(scene, overlay)
            state.set_transition_flags(scene, transition)
        for slot in range(ITEM_COUNT):
            item = InventoryItemId(slot)
            if owned[slot]:
                state.inventory.add(item)
            else:
                state.inventory.remove(item)
        state.inventory.reset_page()
        state.player_x = player_x
        state.player_y = player_y
        state.pending_restored_scene = scene_id
        state.copier_paper_loaded = copier
        state.phone_coin_inserted = coin
        state.shop_progress_flags = shop
        state.story_progress_flags = story
        state.bathroom_light_on = light
        state.shopping_bag_fill_level = bag
        state.environmental_task_flags = environment
        return scene_id


SAVE_FAILED = T("menu.save_failed", "Spielstand konnte nicht gespeichert werden.")
LOAD_FAILED = T("menu.load_failed", "Kein gültiger Spielstand vorhanden.")
MAIN_OPTIONS = [T("menu.main.0", "aktuellen Spielstand speichern"), T("menu.main.1", "gesicherten Spielstand laden"),
                T("menu.main.2", "Spiel fortsetzen"), T("menu.main.3", "Spiel beenden")]
QUIT_OPTIONS = [T("menu.quit.0", "Ja"), T("menu.quit.1", "Nein")]
OK = T("message.ok", "Ok.")


class MenuController:
    NONE, MAIN, QUIT_CONFIRMATION = range(3)

    def __init__(self, state, game_interface, save_file: SaveFile):
        self._state = state
        self._interface = game_interface
        self._save_file = save_file
        self._page = self.NONE
        self._scene_id = None
        self.quit_requested = False

    @property
    def is_open(self) -> bool:
        return self._page != self.NONE

    def open(self, scene_id) -> None:
        self._scene_id = scene_id
        self._page = self.MAIN
        self._interface.show_modal_options(T("menu.heading", "Bitte wählen Sie:"), MAIN_OPTIONS)

    def complete_modal(self, selected_option: int):
        if self._page == self.QUIT_CONFIRMATION:
            self._page = self.NONE
            self.quit_requested = selected_option == 0
            return None
        self._page = self.NONE
        if selected_option == 0:
            self._interface.set_command_text(OK if self._save_file.save(self._state, self._scene_id)
                                             else SAVE_FAILED)
        elif selected_option == 1:
            loaded = self._save_file.try_load(self._state)
            if loaded is not None:
                self._interface.set_command_text(OK)
                return loaded
            self._interface.set_command_text(LOAD_FAILED)
        elif selected_option == 3:
            self._page = self.QUIT_CONFIRMATION
            self._interface.show_modal_options(T("menu.quit_heading", "Sind Sie Sicher?"), QUIT_OPTIONS)
        return None
