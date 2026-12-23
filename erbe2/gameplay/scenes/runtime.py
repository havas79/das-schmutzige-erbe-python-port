"""Interactive scene runtime (IDA: RunGameLoop, CompositeEnabledSceneOverlays, RenderAnimationTrackFrame)."""
from __future__ import annotations

import os

import numpy as np

from ... import input_events, settings
from ...font import measure_pixel_width
from ...rendering import draw_dotted_rect, draw_label
from ...assets import PlanarTextureBank, load_picture, palette_from_rgb4
from ...rendering import CursorPalette, SceneOverlayRenderer, Texture, Viewport
from ..interaction import InteractionController, InteractionDispatcher, InteractionVerb
from ..interface import Interface
from ..menu import MenuController, SaveFile
from ..player import PlayerRenderer

SCENE_HEIGHT = 136
FRAMEBUFFER_WIDTH = 640

# Save file lives next to the program (the C# port uses AppContext.BaseDirectory/Erbe2.GAME).
SAVE_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))), "Erbe2.GAME")


class SceneAnimationRenderer:
    """Click-terminated looping animations (e.g. Peter in the shower)."""

    def __init__(self, tracks):
        self._tracks = tracks  # list of (definition, PlanarTextureBank)
        self._active = None
        self._completion = None
        self._saw_press = False
        self._cursor = 0

    @property
    def is_active(self) -> bool:
        return self._active is not None

    @staticmethod
    def load(path, definitions, palette) -> "SceneAnimationRenderer":
        tracks = []
        for definition in definitions:
            frames = PlanarTextureBank.load(path, definition.graphics_offset, definition.frame_stride,
                                            definition.frame_count, definition.width, definition.height, palette)
            tracks.append((definition, frames))
        return SceneAnimationRenderer(tracks)

    def start(self, animation_index: int, completion) -> None:
        self._active = self._tracks[animation_index]
        self._completion = completion
        self._cursor = 0
        self._saw_press = False

    def update(self, pal_ticks: int, left_mouse_down: bool) -> bool:
        if self._active is None:
            return False
        length = len(self._active[0].frame_indices)
        self._cursor = (self._cursor + pal_ticks) % length
        if left_mouse_down:
            self._saw_press = True
            return False
        if not self._saw_press:
            return False
        self._active = None
        completion, self._completion = self._completion, None
        completion()
        return True

    def draw(self, viewport) -> None:
        if self._active is None:
            return
        definition, frames = self._active
        frame_index = definition.frame_indices[self._cursor]
        viewport.draw_sprite(frames[frame_index], definition.x, definition.y, definition.width, definition.height)

    def apply_palette(self, palette) -> None:
        for _, frames in self._tracks:
            frames.apply_palette(palette)


class SceneModalRenderer:
    """A full-scene picture shown above the text page (e.g. the bicycle map)."""

    def __init__(self, picture_directory: str):
        self._picture_directory = picture_directory
        self._texture = None
        self.is_visible = False
        self.cursor_palette = None

    def show(self, file_name: str) -> None:
        self.clear()
        picture = load_picture(os.path.join(self._picture_directory, file_name), 640, 136)
        self._texture = Texture(picture.pixel_indices, picture.palette)
        self.cursor_palette = CursorPalette.from_palette(picture.palette)
        self.is_visible = True

    def draw(self, viewport) -> None:
        if self.is_visible:
            viewport.draw_scene(self._texture)

    def clear(self) -> None:
        if not self.is_visible:
            return
        self._texture = None
        self.is_visible = False


class ScenePaletteController:
    """Switches every scene layer between the primary and an alternate palette (bathroom light)."""

    def __init__(self, scene: Texture, overlays, player, animations, primary_palette, alternate_palette_words):
        self._scene = scene
        self._overlays = overlays
        self._player = player
        self._animations = animations
        self._primary = np.array(primary_palette, dtype=np.uint8)
        self.cursor_palette = CursorPalette.from_palette(self._primary)
        self._alternate = None if alternate_palette_words is None else palette_from_rgb4(alternate_palette_words)

    def use_primary_palette(self) -> None:
        self._apply(self._primary)

    def use_alternate_palette(self) -> None:
        self._apply(self._alternate)

    def _apply(self, palette) -> None:
        self.cursor_palette = CursorPalette.from_palette(palette)
        self._scene.update(palette)
        self._overlays.apply_palette(palette)
        self._player.apply_palette(palette)
        self._animations.apply_palette(palette)


class InteractiveSceneSequence:
    def __init__(self, definition, state, scene, overlays, player, animations, modal_scene, palette,
                 game_interface, dispatcher, menu):
        self._definition = definition
        self._state = state
        self._scene = scene
        self._overlays = overlays
        self._player = player
        self._animations = animations
        self._modal_scene = modal_scene
        self._palette = palette
        self._interface = game_interface
        self._interaction = InteractionController(definition.objects, state.inventory, game_interface)
        self._dispatcher = dispatcher
        self._menu = menu
        self._input_ready = False
        self._pending_interaction = None
        self._previous_left = False
        self.requested_scene = None
        self._scroll_x = 0 if definition.scene_width == 320 else player.viewport_scroll_x
        self._clock = 0.0
        self._last_click_walked = False
        self._message_serial = game_interface.message_serial
        self._message_until = self.MESSAGE_SECONDS  # the scene's opening "Ok." also clears after 3 seconds

    @property
    def is_complete(self) -> bool:
        return self._menu.quit_requested

    def keep_message_of(self, other: "InteractiveSceneSequence") -> None:
        """The same scene entered again (new pictures): the response on the text bar stays, with its time."""
        self._interface._command_text = other._interface._command_text
        self._clock = other._clock
        self._message_until = other._message_until

    @property
    def is_idle(self) -> bool:
        """Nothing in progress (walk, command, text page, animation, picture, menu): the scene can be
        entered again without losing anything, e.g. to reload its pictures after a language switch."""
        return not (self._player.is_walking or self._pending_interaction is not None
                    or self._interface.is_modal_visible or self._animations.is_active
                    or self._modal_scene.is_visible or self._menu.is_open
                    or self._interaction.is_building or self.requested_scene is not None)

    @property
    def cursor_palette(self):
        return self._modal_scene.cursor_palette if self._modal_scene.is_visible else self._palette.cursor_palette

    MESSAGE_SECONDS = 3.0

    def update(self, elapsed: float, pal_ticks: int, mouse_x: int, mouse_y: int, left_down: bool) -> None:
        self._clock += elapsed
        clicks = input_events.take()
        if self._interface.is_modal_visible:
            self._interface.text_bar_override = None
            self._update_modal_input(mouse_x, mouse_y, left_down)
            return
        if self._animations.is_active:
            if self._animations.update(pal_ticks, left_down):
                self._input_ready = False
            self._previous_left = left_down
            return
        self._previous_left = left_down
        if not self._input_ready:
            # Ignore clicks from the frame in which a modal page or animation was dismissed.
            self._input_ready = not left_down
            clicks = []
        if self._interaction.classic() and self._player.is_walking:
            clicks = []  # original controls: no input while Peter walks
        for click in clicks:
            self._handle_click(click)
            if (self._interface.is_modal_visible or self._animations.is_active or self.requested_scene is not None
                    or self._menu.quit_requested):
                break
        if self._player.is_walking:
            completed = self._player.update(pal_ticks)
            self._sync_player()
            if completed:
                self._complete_pending_interaction()
        elif not self._interface.is_modal_visible:
            edge_limit = max(0, self._definition.scene_width - 322)
            for _ in range(pal_ticks):
                if mouse_x >= 310 and self._scroll_x < edge_limit:
                    self._scroll_x += 2
                elif mouse_x <= 10 and self._scroll_x > 1:
                    self._scroll_x -= 2
        self._update_text_bar(mouse_x, mouse_y)

    def _handle_click(self, click) -> None:
        if click.button == "left" and click.double and not self._interaction.classic():
            # Second click of a double click: jump to the destination and act at once.
            if self._player.finish_walk():
                self._sync_player()
                self._complete_pending_interaction()
                return
            if self._last_click_walked:
                return  # the walk the first click started is already over
        self._interface.play_click()
        request = self._interaction.click(click.button, click.x, click.y, self._scroll_x,
                                          self._state.get_enabled_object_mask(self._definition.scene_id))
        self._last_click_walked = False
        if request is not None:
            self._begin_interaction(request)
            self._last_click_walked = self._player.is_walking

    def _sync_player(self) -> None:
        self._state.player_x = self._player.x
        self._state.player_y = self._player.y
        self._scroll_x = 0 if self._definition.scene_width == 320 else self._player.viewport_scroll_x

    def _update_text_bar(self, mouse_x: int, mouse_y: int) -> None:
        """A response shows for MESSAGE_SECONDS and then clears. While it shows, it has priority over hovered
        names; building a command (a verb is selected) or starting one replaces it at once."""
        hover = self._interaction.target_at(mouse_x, mouse_y, self._scroll_x,
                                            self._state.get_enabled_object_mask(self._definition.scene_id))
        if not settings.current.hints:
            hover = None  # Game menu: hotspot hints off
        if self._interface.message_serial != self._message_serial:
            self._message_serial = self._interface.message_serial
            self._message_until = self._clock + self.MESSAGE_SECONDS
        if self._message_until and self._clock >= self._message_until:
            self._message_until = 0.0
            self._interface.clear_message()
        if self._interaction.is_building:
            self._message_until = 0.0
            self._interface.clear_message()
            self._interface.text_bar_override = self._interaction.sentence(hover)
        elif self._message_until or hover is None:
            self._interface.text_bar_override = None
        else:
            self._interface.text_bar_override = self._interaction.sentence(hover)

    def draw(self) -> None:
        viewport = Viewport.for_native_frame(0 if self._modal_scene.is_visible else self._scroll_x)
        if self._modal_scene.is_visible:
            self._modal_scene.draw(viewport)
        else:
            viewport.draw_scene(self._scene)
            self._overlays.draw(viewport)
            if self._animations.is_active:
                self._animations.draw(viewport)
            else:
                self._player.draw(viewport)
            if settings.current.hints and input_events.show_all and not self._interface.is_modal_visible:
                self._draw_all_hotspots()
        self._interface.draw(viewport)

    def _draw_all_hotspots(self) -> None:
        """While Tab is held: dotted outlines and names of every hotspot (as in the prequel's port)."""
        mask = self._state.get_enabled_object_mask(self._definition.scene_id)
        sx = self._scroll_x
        spots = [o for i, o in enumerate(self._definition.objects)  # enabled and at least partly in view
                 if mask & (1 << i) and o._right >= sx and o._left < sx + 320 and o._top < SCENE_HEIGHT]
        for o in spots:
            draw_dotted_rect(o._left - sx, o._top, o._right - sx, o._bottom)
        font = self._interface._font
        placed = []
        for o in sorted(spots, key=lambda o: (o._right - o._left + 1) * (o._bottom - o._top + 1)):
            name = self._interaction_name(o)
            width = measure_pixel_width(name) + 2
            x0 = max(0, min(320 - width, (o._left + o._right) // 2 - sx - width // 2))
            y0 = max(0, min(SCENE_HEIGHT - 10, (o._top + o._bottom) // 2 - 5))
            best = None
            for dy in (0, 10, -10, 20, -20, 30, -30, 40, -40, 50, -50):  # avoid overlapping labels
                for dx in (0, -(width // 2 + 2), width // 2 + 2, -width, width):
                    cx, cy = max(0, min(320 - width, x0 + dx)), y0 + dy
                    if 0 <= cy <= SCENE_HEIGHT - 10 and not any(
                            cx < px + pw + 1 and px < cx + width + 1 and cy < py + 10 and py < cy + 10
                            for px, py, pw in placed):
                        best = (cx, cy)
                        break
                if best:
                    break
            x, y = best or (x0, y0)
            placed.append((x, y, width))
            draw_label(font._line_mask(name)[:, :width + 4], x + 1, y + 1)

    @staticmethod
    def _interaction_name(scene_object) -> str:
        from ...i18n import object_name
        return object_name(scene_object)

    @staticmethod
    def load(definition, picture_directory, font, state, audio, create_actions) -> "InteractiveSceneSequence":
        from ..inventory_actions import InventoryActions

        scene_id = definition.scene_id
        if state.pending_restored_scene is scene_id:
            state.pending_restored_scene = None
        elif not definition.preserve_player_position:
            state.player_x = definition.entry_x
            state.player_y = definition.entry_y
        picture = load_picture(os.path.join(picture_directory, definition.picture_file_name),
                               FRAMEBUFFER_WIDTH, SCENE_HEIGHT)
        scene = Texture(picture.pixel_indices, picture.palette)
        object_path = os.path.join(picture_directory, definition.object_file_name)
        overlays = SceneOverlayRenderer.load(object_path, definition.object_graphics_bytes,
                                             definition.overlay_command_words, state.get_overlay_mask(scene_id),
                                             picture.palette)
        player = PlayerRenderer.load(os.path.join(picture_directory, "Peter.fdl"), picture.palette, state.player_x,
                                     state.player_y, definition.horizon_y, definition.scale_numerator,
                                     definition.scale_denominator)
        animations = SceneAnimationRenderer.load(object_path, definition.animations, picture.palette)
        modal_scene = SceneModalRenderer(picture_directory)
        game_interface = Interface.load(picture_directory, font, state.inventory, audio)
        palette = ScenePaletteController(scene, overlays, player, animations, picture.palette,
                                         definition.alternate_palette_words)
        if definition.alternate_palette_words is not None and not state.bathroom_light_on:
            palette.use_alternate_palette()
        scene_actions = create_actions(state, game_interface, overlays, animations, palette, modal_scene)
        inventory_actions = InventoryActions(scene_id, state, game_interface, overlays, modal_scene)
        dispatcher = InteractionDispatcher(scene_actions, inventory_actions, game_interface)
        menu = MenuController(state, game_interface, SaveFile(SAVE_PATH))
        return InteractiveSceneSequence(definition, state, scene, overlays, player, animations, modal_scene,
                                        palette, game_interface, dispatcher, menu)

    def _begin_interaction(self, request) -> None:
        self._interface.clear_message()  # every command, even "Go to", replaces the previous response
        self._message_until = 0.0
        if request.verb is InteractionVerb.Menu:
            self._menu.open(self._definition.scene_id)
            self._input_ready = False
            return
        if request.scene_object is not None:
            scene_object = self._definition.find_object(request.scene_object)
            if scene_object is not None and self._player.start_walk(scene_object.interaction_x,
                                                                     scene_object.interaction_y,
                                                                     self._definition.route_points):
                self._pending_interaction = request
                return
        self._complete_interaction(request)

    def _complete_pending_interaction(self) -> None:
        if self._pending_interaction is not None:
            request, self._pending_interaction = self._pending_interaction, None
            self._complete_interaction(request)

    def _complete_interaction(self, request) -> None:
        if request.verb is not InteractionVerb.GoTo or request.scene_object is not None:
            self.requested_scene = self._dispatcher.dispatch(request)
        if self._interface.is_modal_visible or self._animations.is_active:
            self._input_ready = False

    def _update_modal_input(self, mouse_x: int, mouse_y: int, left_down: bool) -> None:
        if not self._input_ready:
            self._input_ready = not left_down
            self._previous_left = left_down
            return
        pressed = not self._previous_left and left_down
        released = self._previous_left and not left_down
        self._previous_left = left_down
        if pressed:
            self._interface.play_modal_click()
        if released:
            completed, selected = self._interface.try_complete_modal_click(mouse_x, mouse_y)
            if completed:
                if self._menu.is_open:
                    self.requested_scene = self._menu.complete_modal(selected)
                else:
                    self.requested_scene = self._dispatcher.complete_modal(selected)
                self._input_ready = False
