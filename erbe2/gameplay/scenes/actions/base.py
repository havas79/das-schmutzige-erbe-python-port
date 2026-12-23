"""Shared helpers for scene action dispatchers."""
from __future__ import annotations

from ...interaction import InteractionMessages, InteractionVerb  # noqa: F401 (re-exported)
from ..ids import InventoryItemId, SceneId  # noqa: F401 (re-exported)

V = InteractionVerb
M = InteractionMessages
I = InventoryItemId  # noqa: E741


class SceneActions:
    """Base for one scene's object interactions (IDA: Handle*Interaction)."""

    SCENE: SceneId = None

    def __init__(self, state, game_interface, overlays=None):
        self._state = state
        self._interface = game_interface
        self._overlays = overlays

    # helpers -----------------------------------------------------------------
    def text(self, message: str) -> None:
        self._interface.set_command_text(message)

    def overlay_mask(self, scene=None) -> int:
        return self._state.get_overlay_mask(scene or self.SCENE)

    def set_overlay_pair(self, enabled_bit: int, disabled_bit: int, scene=None) -> None:
        scene = scene or self.SCENE
        mask = (self._state.get_overlay_mask(scene) | (1 << enabled_bit)) & ~(1 << disabled_bit) & 0xFFFF
        self._state.set_overlay_mask(scene, mask)
        self._overlays.enabled_mask = mask

    def set_overlay_bits(self, bits: int, scene=None) -> None:
        scene = scene or self.SCENE
        mask = (self._state.get_overlay_mask(scene) | bits) & 0xFFFF
        self._state.set_overlay_mask(scene, mask)
        self._overlays.enabled_mask = mask

    def update_enabled(self, set_bits: int = 0, clear_bits: int = 0, scene=None) -> None:
        scene = scene or self.SCENE
        mask = (self._state.get_enabled_object_mask(scene) | set_bits) & ~clear_bits & 0xFFFF
        self._state.set_enabled_object_mask(scene, mask)

    def update_transition(self, scene, set_bits: int = 0, and_mask: int = 0xFFFF) -> None:
        self._state.set_transition_flags(scene, (self._state.get_transition_flags(scene) | set_bits) & and_mask)

    def give_item(self, item, message: str | None = None) -> None:
        self._state.inventory.add(item)
        self._interface.notify_inventory_changed()
        if message is not None:
            self.text(message)

    def has(self, item) -> bool:
        return self._state.inventory.contains(item)
