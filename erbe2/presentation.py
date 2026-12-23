"""Non-interactive sequences: intro slides, notary introduction, loading/game session wrapper and ending."""
from __future__ import annotations

import os

from . import i18n, settings
from .assets import InvalidDataError, decode_pixel_indices, language_folder, load_picture, read_fdl
from .audio import Song, SoundEffect
from .font import OriginalBitmapFont, measure_pixel_width
from .i18n import Block, T
from .gameplay.scenes.ids import SceneId
from .gameplay.state import GameState
from .rendering import BLACK, CursorPalette, Texture, TextPalette, Viewport


class IntroSequence:
    """Five timed slides followed by the title picture (IDA: RunIntroSlides)."""

    SLIDES = ["Intro1.fdl", "Intro2.fdl", "Intro3.fdl", "Intro4.fdl", "Intro5.fdl"]
    DURATIONS = [4.0, 4.0, 4.0, 4.0, 8.0]
    cursor_palette = None

    def __init__(self, slides, title, audio):
        self._slides = slides
        self._title = title
        self._audio = audio
        self._phase = "slides"
        self._previous_left = False
        self._elapsed = 0.0
        self._index = 0
        self._input_ready = False

    @staticmethod
    def load(picture_directory, audio) -> "IntroSequence":
        images = [load_picture(os.path.join(picture_directory, name), 320, 200) for name in IntroSequence.SLIDES]
        shared = images[0].palette
        slides = [Texture(image.pixel_indices, shared) for image in images]
        title = load_picture(os.path.join(picture_directory, "Titel.fdl"), 320, 200)
        sequence = IntroSequence(slides, Texture(title.pixel_indices, title.palette), audio)
        sequence._picture_directory = picture_directory
        return sequence

    def reload_graphics(self) -> None:
        """After a language switch: the pictures edited for that language (the slide shown stays)."""
        fresh = IntroSequence.load(self._picture_directory, self._audio)
        self._slides, self._title = fresh._slides, fresh._title

    @property
    def is_complete(self) -> bool:
        return self._phase == "complete"

    def update(self, elapsed, pal_ticks, mouse_x, mouse_y, left_down):
        if self._phase == "slides":
            released = self._input_ready and self._previous_left and not left_down
            if not self._input_ready:
                self._input_ready = not left_down
            self._previous_left = left_down
            if released:
                self._elapsed = 0.0
                self._advance()
            else:
                self._elapsed += elapsed * settings.current.speed / 100   # slides follow the game speed
                while self._index < len(self._slides) and self._elapsed >= self.DURATIONS[self._index]:
                    self._elapsed -= self.DURATIONS[self._index]
                    self._advance()
                    if self._phase != "slides":
                        return
        elif self._phase == "await_initial_release":
            if not left_down:
                self._phase = "await_press"
        elif self._phase == "await_press":
            if left_down:
                self._audio.play_effect(SoundEffect.Click)
                self._phase = "await_final_release"
        elif self._phase == "await_final_release":
            if not left_down:
                self._phase = "complete"

    def _advance(self):
        self._index += 1
        self._input_ready = False
        self._previous_left = False
        if self._index == len(self._slides):
            self._phase = "await_initial_release"

    def draw(self):
        texture = self._slides[self._index] if self._phase == "slides" else self._title
        Viewport.for_native_frame(0).draw_frame(texture)


class NotaryAnimation:
    """The notary's two alternately advanced animation tracks."""

    def __init__(self, large, small):
        self._tracks = [large, small]  # each: [frames, x, y, current, next]
        self._advance_large = True

    @staticmethod
    def load(path, palette) -> "NotaryAnimation":
        graphics = read_fdl(path)
        if len(graphics) != 4900:
            raise InvalidDataError(f"The notary animation bank requires 4900 bytes but contains {len(graphics)}.")

        def frames(offset, stride, count, width, height):
            return [Texture(decode_pixel_indices(graphics[offset + i * stride:offset + (i + 1) * stride], width,
                                                 height), palette) for i in range(count)]

        return NotaryAnimation([frames(0, 520, 7, 32, 26), 66, 62, -1, 0],
                               [frames(3640, 140, 9, 16, 14), 161, 69, -1, 0])

    def update(self, pal_ticks):
        for _ in range(pal_ticks):
            track = self._tracks[0 if self._advance_large else 1]
            track[3] = track[4]
            track[4] = (track[4] + 1) % len(track[0])
            self._advance_large = not self._advance_large

    def draw(self, viewport):
        for frames, x, y, current, _ in self._tracks:
            if current >= 0:
                frame = frames[current]
                viewport.draw_sprite(frame, x, y, frame.width, frame.height)


class NotaryIntroduction:
    PAGE_ONE = Block("notary.page_one", [("Herzlichen Glückwunsch Herr van Bruch.", 5),
                ("Nachdem Sie alle im Testament Ihres Onkels aufgeführten", 20),
                ("Bedingungen erfüllt haben, darf ich Ihnen nun das Erbe", 30),
                ("überreichen.", 40),
                ("(linke Maustaste drücken)", 55)], single_page=True)
    PAGE_TWO = Block("notary.page_two", [("Sie erhalten eine Bankvollmacht über 3 Millionen DM", 5),
                ("und einen Schlüssel für ein Schliessfach.", 15),
                ("Doch nun muss ich mich leider von Ihnen verabschieden.", 30),
                ("Auf Wiedersehen.", 45)], single_page=True)

    def __init__(self, scene, font, animation, cursor_palette, audio):
        self._scene = scene
        self._font = font
        self._animation = animation
        self.cursor_palette = cursor_palette
        self._audio = audio
        self._phase = 0  # 0..4 as in the C# Phase enum, 5 = complete

    @staticmethod
    def load(picture_directory, audio) -> "NotaryIntroduction":
        scene = load_picture(os.path.join(picture_directory, "Notar.fdl"), 640, 136)
        font = OriginalBitmapFont.load(os.path.join(picture_directory, "Erbe2Font.dat"))
        animation = NotaryAnimation.load(os.path.join(picture_directory, "NotarObj.fdl"), scene.palette)
        sequence = NotaryIntroduction(Texture(scene.pixel_indices, scene.palette), font, animation,
                                      CursorPalette.from_palette(scene.palette), audio)
        sequence._picture_directory = picture_directory
        return sequence

    def reload_graphics(self) -> None:
        fresh = NotaryIntroduction.load(self._picture_directory, self._audio)
        self._scene, self._font, self._animation = fresh._scene, fresh._font, fresh._animation
        self.cursor_palette = fresh.cursor_palette

    @property
    def is_complete(self) -> bool:
        return self._phase == 5

    def update(self, elapsed, pal_ticks, mouse_x, mouse_y, left_down):
        p = self._phase
        if p == 0 and not left_down:
            self._phase = 1
        elif p == 1 and left_down:
            self._audio.play_effect(SoundEffect.Click)
            self._phase = 2
        elif p == 2 and not left_down:
            self._phase = 3
        elif p == 3:
            self._animation.update(pal_ticks)
            if left_down:
                self._audio.play_effect(SoundEffect.Click)
                self._phase = 4
        elif p == 4:
            self._animation.update(pal_ticks)
            if not left_down:
                self._phase = 5

    def draw(self):
        viewport = Viewport.for_native_frame(0)
        viewport.draw_scene(self._scene)
        page_two = self._phase >= 3
        if page_two:
            self._animation.draw(viewport)
        viewport.draw_text_background(TextPalette.get_color(0))
        color = TextPalette.get_color(31)
        for text, y in (self.PAGE_TWO if page_two else self.PAGE_ONE).pages()[0]:
            self._font.draw_line(viewport, text, 0, y, color)


class EndingSequence:
    cursor_palette = None

    def __init__(self, picture, audio):
        self._picture = picture
        self._audio = audio
        self._phase = 0

    @staticmethod
    def load(picture_directory, audio) -> "EndingSequence":
        picture = load_picture(os.path.join(picture_directory, "Ende.fdl"), 320, 200)
        sequence = EndingSequence(Texture(picture.pixel_indices, picture.palette), audio)
        sequence._picture_directory = picture_directory
        return sequence

    def reload_graphics(self) -> None:
        self._picture = EndingSequence.load(self._picture_directory, self._audio)._picture

    @property
    def is_complete(self) -> bool:
        return self._phase == 3

    def update(self, elapsed, pal_ticks, mouse_x, mouse_y, left_down):
        if self._phase == 1 and left_down:
            self._audio.play_effect(SoundEffect.Click)
        if self._phase == 0 and not left_down:
            self._phase = 1
        elif self._phase == 1 and left_down:
            self._phase = 2
        elif self._phase == 2 and not left_down:
            self._phase = 3

    def draw(self):
        Viewport.for_native_frame(0).draw_frame(self._picture)


RURAL_SCENES = (SceneId.RuralDisposal, SceneId.Backyard, SceneId.AuntLivingRoom, SceneId.AuntsBathroom,
                SceneId.WasteStorage, SceneId.ConstructionSite)
LOADING_MESSAGE = T("message.loading", "Bitte warten - Programm wird geladen")
_BLACK_CURSOR = CursorPalette(BLACK, BLACK, BLACK)


class GameSession:
    """Owns the game state and swaps interactive scenes as the player travels."""

    def __init__(self, picture_directory, font, state, audio, start_scene=SceneId.CityCenter):
        self._start_scene = start_scene
        self._picture_directory = picture_directory
        self._font = font
        self._state = state
        self._audio = audio
        self._active = None
        self._ending = None
        self._loading_presented = False
        self._quit = False
        self._reload_pending = False
        self._graphics_language = i18n.language()

    @staticmethod
    def load(picture_directory, audio, state=None, start_scene=SceneId.CityCenter) -> "GameSession":
        """A new game, or (with a loaded state) a game resumed in start_scene."""
        font = OriginalBitmapFont.load(os.path.join(picture_directory, "Erbe2Font.dat"))
        return GameSession(picture_directory, font, state or GameState.create_initial(), audio, start_scene)

    @property
    def state(self):
        return self._state

    def reload_graphics(self) -> None:
        """After a language switch: the font now, the scene's pictures as soon as nothing is going on in it
        (no walk, text page, animation or menu), by entering the same scene again as loading a game does."""
        self._font = OriginalBitmapFont.load(os.path.join(self._picture_directory, "Erbe2Font.dat"))
        if self._ending is not None:
            self._ending.reload_graphics()
        elif self._active is not None and self._edited_pictures_differ():
            self._reload_pending = True
        self._graphics_language = i18n.language()

    def _edited_pictures_differ(self) -> bool:
        """Only when the old or the new language has pictures of its own is the scene entered again."""
        return any(os.path.isdir(language_folder(self._picture_directory, code)) and os.listdir(
                   language_folder(self._picture_directory, code))
                   for code in {self._graphics_language, i18n.language()})

    def _reload_scene_if_idle(self) -> None:
        if self._reload_pending and self._active.is_idle:
            self._reload_pending = False
            old = self._active
            scene_id = old._definition.scene_id
            self._state.pending_restored_scene = scene_id
            self._active = self._load_scene(scene_id)
            self._active.keep_message_of(old)

    @property
    def can_save(self) -> bool:
        return self._active is not None and self._ending is None

    @property
    def current_scene(self):
        return self._active._definition.scene_id if self._active is not None else None

    @property
    def cursor_palette(self):
        if self._ending is not None:
            return None
        return self._active.cursor_palette if self._active is not None else _BLACK_CURSOR

    @property
    def is_complete(self) -> bool:
        return self._quit or (self._ending is not None and self._ending.is_complete)

    def _load_scene(self, scene_id):
        from .gameplay.scenes.factory import load_scene
        return load_scene(scene_id, self._picture_directory, self._font, self._state, self._audio)

    def update(self, elapsed, pal_ticks, mouse_x, mouse_y, left_down):
        if self._ending is not None:
            self._ending.update(elapsed, pal_ticks, mouse_x, mouse_y, left_down)
            return
        if self._active is not None:
            self._active.update(elapsed, pal_ticks, mouse_x, mouse_y, left_down)
            if self._active.is_complete:
                self._quit = True
                return
            if self._state.ending_requested:
                self._active = None
                self._audio.play_song(Song.Ending)
                self._ending = EndingSequence.load(self._picture_directory, self._audio)
                return
            requested = self._active.requested_scene
            if requested is not None:
                self._reload_pending = False
                self._audio.play_song(Song.Rural if requested in RURAL_SCENES else Song.City)
                self._active = self._load_scene(requested)
            else:
                self._reload_scene_if_idle()
            return
        if not self._loading_presented:
            self._loading_presented = True
            return
        self._audio.play_song(Song.Rural if self._start_scene in RURAL_SCENES else Song.City)
        self._active = self._load_scene(self._start_scene)

    def draw(self):
        if self._ending is not None:
            self._ending.draw()
            return
        if self._active is not None:
            self._active.draw()
            return
        viewport = Viewport.for_native_frame(0)
        viewport.draw_text_background(TextPalette.get_color(0))
        message = str(LOADING_MESSAGE)
        x = max(0, (320 - measure_pixel_width(message)) // 2)
        self._font.draw_line(viewport, message, x, 3, TextPalette.get_color(31))
