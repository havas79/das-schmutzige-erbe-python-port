"""Persistent game state and the inventory (IDA: g_scene_object_masks, g_inventory_flags)."""
from __future__ import annotations

from ..i18n import item_name
from .scenes.ids import InventoryItemId

SCENE_COUNT = 16
ITEM_COUNT = InventoryItemId.Unused39.value + 1

ITEM_NAMES = [
    "", "Zettel", "Zertifikat", "Schlüssel", "zwei Schlüssel", "Kopierpapier", "Kopie", "Geld", "Kleingeld",
    "abgerissenes Stück Papier",
    "Fahrrad", "Einkaufstasche", "Einkaufstasche", "Einkaufstasche", "Einkaufstasche", "Einkaufstasche",
    "Hausschlüssel", "Glühbirne",
    "Energiesparlampe", "Fleckenentferner", "Hausmittel", "Bahnticket", "Cassettenspieler", "Batterien",
    "Akku-Ladegerät", "Schaufel",
    "Rohrreinigungsspirale", "Rohrreiniger", "Dichtung", "Dokument", "Waschmaschine", "Kommode", "Kühlschrank",
    "Farbreste", "Lösungsmittel",
    "Altmedikamente", "Altbatterien", "Pflanzenschutzmittel",
]


class Inventory:
    def __init__(self):
        self._owned = [False] * ITEM_COUNT
        self._page_anchor_item = InventoryItemId.LolitaNote

    @staticmethod
    def create_initial() -> "Inventory":
        inventory = Inventory()
        for item in (InventoryItemId.LolitaNote, InventoryItemId.BankAuthorization, InventoryItemId.LockerKey):
            inventory._owned[item.value] = True
        return inventory

    def contains(self, item) -> bool:
        return self._owned[item.value]

    def add(self, item) -> None:
        self._owned[item.value] = True

    def remove(self, item) -> None:
        self._owned[item.value] = False

    @staticmethod
    def get_item_name(item) -> str:
        return item_name(item, ITEM_NAMES[item.value])

    def _owned_items(self):
        return [InventoryItemId(index) for index, owned in enumerate(self._owned) if owned]

    def _anchor_position(self, owned) -> int:
        index = 0
        while index < len(owned) and owned[index] is not self._page_anchor_item:
            index += 1
        return index

    def get_visible_item(self, visible_slot: int):
        owned = self._owned_items()
        index = self._anchor_position(owned) + visible_slot
        return owned[index] if index < len(owned) else InventoryItemId.None_

    def show_previous_page(self) -> None:
        owned = self._owned_items()
        anchor = self._anchor_position(owned)
        if anchor != 0:
            self._page_anchor_item = owned[max(0, anchor - 8)]

    def show_next_page(self) -> None:
        owned = self._owned_items()
        nxt = self._anchor_position(owned) + 8
        if nxt < len(owned):
            self._page_anchor_item = owned[nxt]

    def reset_page(self) -> None:
        self._page_anchor_item = InventoryItemId.LolitaNote

    def visible_items(self, count: int = 8):
        owned = self._owned_items()
        anchor = self._anchor_position(owned)
        items = owned[anchor:anchor + count]
        return items + [InventoryItemId.None_] * (count - len(items))


class GameState:
    def __init__(self, inventory: Inventory):
        self.inventory = inventory
        self._enabled_object_masks = [
            0x00FF, 0x07FF, 0x001F, 0x073F, 0x0007, 0x001F, 0x001F, 0x0007, 0x000F, 0x0023, 0x001F, 0x001F,
            0x000F, 0x001F, 0x00FF, 0x000F]
        self._overlay_masks = [
            0x002A, 0x0000, 0x0001, 0x00A9, 0x0002, 0x00A9, 0x0001, 0x0002, 0x0001, 0x0000, 0x0000, 0x0002,
            0x0001, 0x0001, 0x0001, 0x0000]
        self._transition_flags = [0] * SCENE_COUNT
        self.player_x = 200
        self.player_y = 65
        self.pending_restored_scene = None
        self.phone_coin_inserted = False
        self.copier_paper_loaded = False
        self.shop_progress_flags = 0
        self.story_progress_flags = 0
        self.bathroom_light_on = False
        self.shopping_bag_fill_level = 0
        self.environmental_task_flags = 0
        self.ending_requested = False

    @staticmethod
    def create_initial() -> "GameState":
        return GameState(Inventory.create_initial())

    def get_enabled_object_mask(self, scene_id) -> int:
        return self._enabled_object_masks[scene_id.value]

    def set_enabled_object_mask(self, scene_id, mask: int) -> None:
        self._enabled_object_masks[scene_id.value] = mask & 0xFFFF

    def get_overlay_mask(self, scene_id) -> int:
        return self._overlay_masks[scene_id.value]

    def set_overlay_mask(self, scene_id, mask: int) -> None:
        self._overlay_masks[scene_id.value] = mask & 0xFFFF

    def get_transition_flags(self, scene_id) -> int:
        return self._transition_flags[scene_id.value]

    def set_transition_flags(self, scene_id, flags: int) -> None:
        self._transition_flags[scene_id.value] = flags & 0xFFFF
