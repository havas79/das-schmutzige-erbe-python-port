"""Verb/target interaction flow (IDA: HandleCommandClick, FindMouseHitbox, DispatchSceneInteraction)."""
from __future__ import annotations

from enum import Enum

from .. import settings
from ..i18n import T, object_name
from .state import Inventory
from .scenes.ids import InventoryItemId


class InteractionVerb(Enum):
    Examine = 0
    Use = 1
    GoTo = 2
    Open = 3
    Close = 4
    Talk = 5
    Take = 6
    Give = 7
    Menu = 8


class InteractionMessages:
    InvalidAction = T("message.invalid_action", "Das geht an dieser Stelle nicht.")
    NothingSpecial = T("message.nothing_special", "Du siehst nichts Besonderes.")
    Success = T("message.success", "Bingo!")
    InsufficientFunds = T("message.insufficient_funds", "Ohne Moos nix los!")


class InteractionRequest:
    __slots__ = ("verb", "scene_object", "inventory_item")

    def __init__(self, verb, scene_object=None, inventory_item=None):
        self.verb = verb
        self.scene_object = scene_object
        self.inventory_item = inventory_item

    def get_scene_object(self, enum_type):
        """Returns the scene object only when it belongs to the expected scene enum."""
        return self.scene_object if isinstance(self.scene_object, enum_type) else None


VERB_TEXTS = [T("verb.examine", "Untersuche"), T("verb.use", "Benutze"), T("verb.goto", "Gehe zu"),
              T("verb.open", "Öffne"), T("verb.close", "Schliesse"), T("verb.talk", "Rede mit"),
              T("verb.take", "Nimm"), T("verb.give", "Gib"), T("verb.menu", "Menu")]
# Joins the two targets of a command: "Gib <item> zu <object>" / "Benutze <item> mit <object>".
GIVE_JOIN = T("verb.join_give", " zu ")
USE_JOIN = T("verb.join_other", " mit ")

MENU_HITBOXES = [
    (0, 148, 53, 163), (0, 166, 53, 181), (0, 184, 53, 199),
    (56, 148, 109, 163), (56, 166, 109, 181), (56, 184, 109, 199),
    (112, 148, 165, 163), (112, 166, 165, 181), (112, 184, 165, 199),
    (168, 148, 183, 172), (168, 175, 183, 199),
    (186, 148, 217, 172), (220, 148, 251, 172), (254, 148, 285, 172), (288, 148, 319, 172),
    (186, 175, 217, 199), (220, 175, 251, 199), (254, 175, 285, 199), (288, 175, 319, 199),
]


class _Target:
    """Either a scene object or an inventory item; compared by value like the C# record struct."""

    __slots__ = ("scene_object", "inventory_item")

    def __init__(self, scene_object=None, inventory_item=None):
        self.scene_object = scene_object
        self.inventory_item = inventory_item

    def __eq__(self, other):
        return (isinstance(other, _Target) and self.scene_object is other.scene_object
                and self.inventory_item is other.inventory_item)

    def name(self) -> str:
        if self.scene_object is not None:
            return object_name(self.scene_object)
        return Inventory.get_item_name(self.inventory_item)


class InteractionController:
    """Point-and-click command building.

    * Left click on a hotspot: the selected verb, or "Go to" when none is selected.
    * Right click on a hotspot or item: "Examine" (also cancels a half-built command).
    * Left click on an inventory item with no verb: "Use" (then click what to use it with, or the item again).
    * A command runs on the first click, except "Use"/"Give" started with an inventory item, which waits
      for the object it is used with / given to. Clicking the same item again uses it on its own.

    With "Easy controls" switched off (Game menu) the original scheme applies instead: pick a verb, click the
    target, click it again to confirm; for two targets click the second one twice. No right click.
    """

    SCENE_HEIGHT = 136

    def __init__(self, scene_objects, inventory: Inventory, game_interface):
        self._scene_objects = scene_objects
        self._inventory = inventory
        self._interface = game_interface
        self._primary = None
        self._secondary = None   # classic controls only
        self._selected_verb = None

    @staticmethod
    def classic() -> bool:
        return not settings.current.easy_controls

    # ---------------------------------------------------------------- input
    def click(self, button: str, frame_x: int, frame_y: int, scroll_x: int, enabled_object_mask: int):
        """Handles one completed click; returns an InteractionRequest to carry out, or None."""
        menu_index = self._find_menu_hitbox(frame_x, frame_y)
        if button == "right" and self.classic():
            return None
        if button == "right":
            target = self.target_at(frame_x, frame_y, scroll_x, enabled_object_mask)
            self.reset_selection()
            return None if target is None else self._finish(InteractionVerb.Examine, target, None)
        if menu_index >= 0:
            if menu_index <= InteractionVerb.Give.value:
                self._selected_verb = InteractionVerb(menu_index)
                self._primary = None
                self._secondary = None
                return None
            if menu_index == InteractionVerb.Menu.value:
                self.reset_selection()
                return InteractionRequest(InteractionVerb.Menu)
            if menu_index == 9:
                self._inventory.show_previous_page()
                return None
            if menu_index == 10:
                self._inventory.show_next_page()
                return None
        target = self.target_at(frame_x, frame_y, scroll_x, enabled_object_mask)
        if target is None:
            return None
        return self._classic_target(target) if self.classic() else self._target_clicked(target)

    def target_at(self, frame_x: int, frame_y: int, scroll_x: int, enabled_object_mask: int):
        """The hotspot or inventory item under the pointer, or None."""
        menu_index = self._find_menu_hitbox(frame_x, frame_y)
        if menu_index >= 11:
            item = self._inventory.get_visible_item(menu_index - 11)
            return None if item is InventoryItemId.None_ else _Target(inventory_item=item)
        if menu_index >= 0 or frame_y >= self.SCENE_HEIGHT:
            return None
        scene_object = self._find_scene_object(frame_x + scroll_x, frame_y, enabled_object_mask)
        return None if scene_object is None else _Target(scene_object=scene_object)

    def reset_selection(self) -> None:
        self._selected_verb = None
        self._primary = None
        self._secondary = None

    @property
    def is_building(self) -> bool:
        """True while a verb is selected (the text bar shows the sentence being built)."""
        return self._selected_verb is not None

    def sentence(self, hover):
        """Text for the text bar: the command being built, or the hovered name; None for neither."""
        if self._selected_verb is None:
            return None if hover is None else hover.name()
        text = str(VERB_TEXTS[self._selected_verb.value])
        if self._secondary is not None:
            join = GIVE_JOIN if self._selected_verb is InteractionVerb.Give else USE_JOIN
            return text + " " + self._primary.name() + str(join) + self._secondary.name()
        if self._primary is not None:
            join = GIVE_JOIN if self._selected_verb is InteractionVerb.Give else USE_JOIN
            text += " " + self._primary.name() + str(join)
            if hover is not None and hover != self._primary:
                text += hover.name()
        elif hover is not None:
            text += " " + hover.name()
        return text

    # ---------------------------------------------------------------- command building
    def _target_clicked(self, target: _Target):
        verb = self._selected_verb
        if verb is None:
            verb = InteractionVerb.Use if target.inventory_item is not None else InteractionVerb.GoTo
        if self._primary is None:
            if verb in (InteractionVerb.Use, InteractionVerb.Give) and target.inventory_item is not None:
                self._selected_verb = verb
                self._primary = target
                return None
            return self._finish(verb, target, None)
        if target == self._primary:
            return self._finish(verb, target, None)
        return self._finish(verb, self._primary, target)

    def _classic_target(self, target: _Target):
        """Original: first click picks, the same click again confirms; a different target becomes the second
        one, which is confirmed by clicking it again."""
        if self._selected_verb is None:
            return None
        if self._primary is None:
            self._primary = target
            return None
        if self._secondary is None:
            if target == self._primary:
                return self._classic_complete()
            self._secondary = target
            return None
        return self._classic_complete() if target == self._secondary else None

    def _classic_complete(self):
        primary, secondary = self._primary, self._secondary
        if primary is not None and primary.inventory_item is not None:
            primary, secondary = secondary, primary
        if primary is not None and primary.inventory_item is not None:
            return None  # two items: the original simply waits
        request = InteractionRequest(self._selected_verb,
                                     primary.scene_object.id if primary is not None and primary.scene_object else None,
                                     secondary.inventory_item if secondary is not None else None)
        self.reset_selection()
        return request

    def _finish(self, verb, first, second):
        targets = [t for t in (first, second) if t is not None]
        items = [t.inventory_item for t in targets if t.inventory_item is not None]
        objects = [t.scene_object for t in targets if t.scene_object is not None]
        self.reset_selection()
        if len(items) > 1:
            self._interface.set_command_text(InteractionMessages.InvalidAction)
            return None
        return InteractionRequest(verb, objects[0].id if objects else None, items[0] if items else None)

    @staticmethod
    def _find_menu_hitbox(x: int, y: int) -> int:
        for index, (left, top, right, bottom) in enumerate(MENU_HITBOXES):
            if left <= x <= right and top <= y <= bottom:
                return index
        return -1

    def _find_scene_object(self, world_x: int, scene_y: int, mask: int):
        for index, scene_object in enumerate(self._scene_objects):
            if mask & (1 << index) and scene_object.contains(world_x, scene_y):
                return scene_object
        return None


class InteractionDispatcher:
    """Routes completed requests to the scene's actions or to the inventory actions and remembers modal owners."""

    def __init__(self, scene_actions, inventory_actions, game_interface):
        self._scene_actions = scene_actions
        self._inventory_actions = inventory_actions
        self._interface = game_interface
        self._modal_owner = None

    def complete_modal(self, selected_option: int):
        if self._modal_owner == "scene" and hasattr(self._scene_actions, "complete_modal"):
            destination = self._scene_actions.complete_modal(selected_option)
        elif self._modal_owner == "inventory":
            destination = self._inventory_actions.complete_modal(selected_option)
        else:
            destination = None
        if not self._interface.is_modal_visible:
            self._modal_owner = None
        return destination

    def dispatch(self, request: InteractionRequest):
        self._modal_owner = None
        if request.inventory_item is not None:
            destination = self._inventory_actions.dispatch(request.inventory_item, request)
            if self._interface.is_modal_visible:
                self._modal_owner = "inventory"
        elif request.scene_object is not None:
            destination = self._scene_actions.dispatch(request)
            if self._interface.is_modal_visible:
                self._modal_owner = "scene"
        else:
            self._interface.set_command_text(InteractionMessages.InvalidAction)
            destination = None
        return destination
