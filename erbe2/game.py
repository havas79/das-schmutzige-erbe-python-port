"""Tkinter host: owns the window, menus, the PAL 50 Hz clock, input and frame presentation.

Replaces the raylib frame loop of the C# port. Every sequence renders into the native 320x200 frame in
erbe2.rendering; this host zooms it by a whole-number factor (optionally shown 4:3 as 320x240) and maps the
mouse back. The Game, Graphics and Sound menus follow the prequel's Python port; every choice is stored in
erbe2.ini (see erbe2.settings).
"""
from __future__ import annotations

import os
import sys
import time
import tkinter as tk
from tkinter import filedialog, messagebox

import numpy as np

from . import i18n, input_events, rendering, settings
from .audio import Song, open_audio
from .gameplay.menu import SaveFile
from .gameplay.state import GameState
from .i18n import T
from .presentation import GameSession, IntroSequence, NotaryIntroduction
from .rendering import MouseCursor, Viewport

VIRTUAL_WIDTH = 320
VIRTUAL_HEIGHT = 200
ASPECT_HEIGHT = 240
PAL_TICK_SECONDS = 1.0 / 50.0
FRAME_INTERVAL_MS = 15
DEFAULT_MAX_SCALE = 4
PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# 4:3 shows 200 rows as 240 by repeating every fifth row (6 screen rows for 5 picture rows).
ASPECT_ROWS = np.array([y - (y + 1) // 6 for y in range(ASPECT_HEIGHT)])

WINDOW_TITLE = T("window.title", "Das schmutzige Erbe")
MENU_GAME = T("menu.bar.game", "Spiel")
MENU_RESTART = T("menu.bar.restart", "Neustart")
MENU_LOAD = T("menu.bar.load", "Laden...")
MENU_SAVE = T("menu.bar.save", "Speichern...")
MENU_HINTS = T("menu.bar.hints", "Hotspot-Hinweise")
MENU_EASY = T("menu.bar.easy", "Einfache Steuerung (Ein-Klick-Aktionen)")
MENU_SKIP_INTRO = T("menu.bar.skip_intro", "Intro überspringen")
MENU_QUIT = T("menu.bar.quit", "Beenden")
MENU_GRAPHICS = T("menu.bar.graphics", "Grafik")
MENU_FULLSCREEN = T("menu.bar.fullscreen", "Vollbild")
MENU_ASPECT = T("menu.bar.aspect", "Seitenverhältnis 4:3")
MENU_SOUND = T("menu.bar.sound", "Ton")
MENU_MUSIC = T("menu.bar.music", "Musik")
MENU_EFFECTS = T("menu.bar.effects", "Soundeffekte")
MENU_LANGUAGE = T("menu.bar.language", "Sprache")
MENU_SPEED = T("menu.bar.speed", "Geschwindigkeit")
MENU_SPEED_ORIGINAL = T("menu.bar.speed_original", "(Original)")
# Each language is listed under its own name, whatever the current language is (i18n.language_name).
CONFIRM_RESTART = T("menu.bar.confirm_restart",
                    "Ein neues Spiel starten? Das laufende Spiel geht verloren, wenn Sie es nicht gespeichert haben.")
LOAD_TITLE = T("menu.bar.load_title", "Spiel laden")
SAVE_TITLE = T("menu.bar.save_title", "Spiel speichern")
SAVE_FILE_TYPE = T("menu.bar.file_type", "Spielstände von Das schmutzige Erbe")
ALL_FILES = T("menu.bar.all_files", "Alle Dateien")
LOAD_ERROR = T("menu.bar.load_error", "Diese Datei ist kein gültiger Spielstand:")
SAVE_ERROR = T("menu.bar.save_error", "Der Spielstand konnte nicht gespeichert werden:")


class Game:
    def __init__(self, picture_directory: str, song_directory: str, integer_scaling: bool = True):
        self._picture_directory = picture_directory
        self._integer_scaling = integer_scaling
        self._prefs = settings.current
        self._pal_accumulator = 0.0
        self._mouse_screen = (0, 0)
        self._left_down = False
        self._closed = False
        self._full_fallback = False

        self._root = tk.Tk()
        self._root.title(str(WINDOW_TITLE))
        self._root.configure(bg="black")
        self._root.resizable(False, False)
        icon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "Erbe2Icon.png")
        if os.path.exists(icon_path):
            try:
                self._icon = tk.PhotoImage(file=icon_path)
                self._root.iconphoto(True, self._icon)
            except tk.TclError:
                pass
        self._screen = (self._root.winfo_screenwidth(), self._root.winfo_screenheight())
        self._canvas = tk.Canvas(self._root, bg="black", highlightthickness=0, cursor="none")
        self._canvas.pack(fill="both", expand=True)
        self._small = tk.PhotoImage(width=VIRTUAL_WIDTH, height=VIRTUAL_HEIGHT)
        self._big = None
        self._image_item = None
        self._layout = None  # (left, top, width, height, zoom_or_None, canvas_w, canvas_h, rows)
        self._scale_rows = None
        self._scale_cols = None

        self._canvas.bind("<Motion>", self._on_motion)
        self._canvas.bind("<B1-Motion>", self._on_motion)
        self._canvas.bind("<B3-Motion>", self._on_motion)
        self._canvas.bind("<ButtonPress-1>", self._on_press)
        self._canvas.bind("<ButtonRelease-1>", self._on_release)
        # Right button: Button-3 on Windows/Linux, Button-2 on macOS (Aqua Tk).
        for number in ((2, 3) if sys.platform == "darwin" else (3,)):
            self._canvas.bind(f"<ButtonRelease-{number}>", self._on_right_release)
        self._root.bind("<Key>", self._on_key)
        self._root.bind("<KeyRelease-Tab>", lambda _e: setattr(input_events, "show_all", False))
        self._root.protocol("WM_DELETE_WINDOW", self._on_close)

        self._audio = open_audio(song_directory)
        self._audio.set_music(self._prefs.music)
        self._audio.set_sound_effects(self._prefs.sound_effects)
        self._cursor = MouseCursor()
        self._sequence = None
        self._stage = 0
        self._last_time = time.perf_counter()

        self._create_menu_variables()
        self._build_menus()
        self._apply_window_size()
        if self._prefs.fullscreen:
            self._set_fullscreen(True)

    # ------------------------------------------------------------------ menus
    def _create_menu_variables(self):
        p = self._prefs
        self._v_language = tk.StringVar(value=i18n.language())
        self._v_hints = tk.BooleanVar(value=p.hints)
        self._v_easy = tk.BooleanVar(value=p.easy_controls)
        self._v_skip = tk.BooleanVar(value=p.skip_intro)
        self._v_speed = tk.IntVar(value=p.speed)
        self._v_full = tk.BooleanVar(value=False)
        self._v_aspect = tk.BooleanVar(value=p.aspect)
        self._v_scale = tk.IntVar(value=self._zoom_setting())
        self._v_music = tk.BooleanVar(value=p.music)
        self._v_effects = tk.BooleanVar(value=p.sound_effects)

    def _build_menus(self):
        """(Re)creates the menu bar in the current language."""
        menubar = tk.Menu(self._root)
        game = tk.Menu(menubar, tearoff=0, postcommand=self._game_menu_opened)
        game.add_command(label=str(MENU_RESTART), command=self._restart)
        game.add_command(label=str(MENU_LOAD), command=self._load)
        game.add_command(label=str(MENU_SAVE), command=self._save)
        self._save_item = game.index("end")
        game.add_separator()
        game.add_checkbutton(label=str(MENU_HINTS), variable=self._v_hints,
                             command=self._toggle_hints, accelerator="F1")
        game.add_checkbutton(label=str(MENU_EASY), variable=self._v_easy,
                             command=self._toggle_easy, accelerator="F3")
        game.add_checkbutton(label=str(MENU_SKIP_INTRO), variable=self._v_skip,
                             command=self._toggle_skip_intro, accelerator="F4")
        speed = tk.Menu(game, tearoff=0)
        for percent in settings.SPEEDS:
            label = f"{percent}%" + (f" {MENU_SPEED_ORIGINAL}" if percent == 100 else "")
            speed.add_radiobutton(label=label, variable=self._v_speed, value=percent, command=self._set_speed)
        game.add_cascade(label=str(MENU_SPEED), menu=speed, accelerator="F2")
        game.add_separator()
        game.add_command(label=str(MENU_QUIT), command=self._on_close, accelerator="Esc")
        menubar.add_cascade(label=str(MENU_GAME), menu=game)

        gfx = tk.Menu(menubar, tearoff=0)
        gfx.add_checkbutton(label=str(MENU_FULLSCREEN), variable=self._v_full,
                            command=self._toggle_fullscreen, accelerator="F11")
        gfx.add_checkbutton(label=str(MENU_ASPECT), variable=self._v_aspect, command=self._toggle_aspect)
        gfx.add_separator()
        self._scale_items = []
        for zoom in range(1, 9):
            gfx.add_radiobutton(label=f"{zoom}x", variable=self._v_scale, value=zoom, command=self._set_scale)
            self._scale_items.append(gfx.index("end"))
        menubar.add_cascade(label=str(MENU_GRAPHICS), menu=gfx)

        sound = tk.Menu(menubar, tearoff=0)
        sound.add_checkbutton(label=str(MENU_MUSIC), variable=self._v_music,
                              command=self._toggle_music, accelerator="F5")
        sound.add_checkbutton(label=str(MENU_EFFECTS), variable=self._v_effects,
                              command=self._toggle_effects, accelerator="F6")
        menubar.add_cascade(label=str(MENU_SOUND), menu=sound)

        language = tk.Menu(menubar, tearoff=0)
        for code in i18n.available_languages():
            language.add_radiobutton(label=i18n.language_name(code), variable=self._v_language, value=code,
                                     command=self._set_language)
        menubar.add_cascade(label=str(MENU_LANGUAGE), menu=language)

        old = getattr(self, "_menubar", None)
        self._game_menu = game
        self._gfx_menu = gfx
        self._menubar = menubar
        self._root.config(menu="" if self._v_full.get() else menubar)
        if old is not None:
            old.destroy()
        self._fix_scale_menu()

    def _set_language(self):
        code = self._v_language.get()
        i18n.set_language(code)
        self._store(language=code)
        if hasattr(self._sequence, "reload_graphics"):
            self._sequence.reload_graphics()      # pictures edited for this language (Game/Pictures/<code>/)
        self._root.title(str(WINDOW_TITLE))
        self._build_menus()

    def _store(self, **changes):
        for name, value in changes.items():
            setattr(self._prefs, name, value)
        self._prefs.save()

    def _game_menu_opened(self):
        can_save = isinstance(self._sequence, GameSession) and self._sequence.can_save
        self._game_menu.entryconfigure(self._save_item, state="normal" if can_save else "disabled")

    @staticmethod
    def _flip(variable, from_key):
        if from_key:
            variable.set(not variable.get())
        return variable.get()

    def _toggle_hints(self, from_key=False):
        self._store(hints=self._flip(self._v_hints, from_key))

    def _toggle_easy(self, from_key=False):
        self._store(easy_controls=self._flip(self._v_easy, from_key))
        if isinstance(self._sequence, GameSession) and self._sequence._active is not None:
            self._sequence._active._interaction.reset_selection()

    def _set_speed(self, from_key=False):
        """Game speed: the 50 Hz game clock runs at 100/75/50/25 % (F2 steps down and wraps to 100 %).
        Walking, animations and the intro slow down; music, sound, mouse and menus stay in real time."""
        if from_key:
            index = settings.SPEEDS.index(self._v_speed.get()) if self._v_speed.get() in settings.SPEEDS else 0
            self._v_speed.set(settings.SPEEDS[(index + 1) % len(settings.SPEEDS)])
        self._store(speed=self._v_speed.get())

    def _toggle_skip_intro(self, from_key=False):
        on = self._flip(self._v_skip, from_key)
        self._store(skip_intro=on)
        if on and self._stage in (1, 2):
            self._start_session()  # already in the intro: land at the start of the game now

    def _toggle_music(self, from_key=False):
        on = self._flip(self._v_music, from_key)
        self._store(music=on)
        self._audio.set_music(on)

    def _toggle_effects(self, from_key=False):
        on = self._flip(self._v_effects, from_key)
        self._store(sound_effects=on)
        self._audio.set_sound_effects(on)

    def _toggle_fullscreen(self, from_key=False):
        on = self._flip(self._v_full, from_key)
        self._store(fullscreen=on)
        self._set_fullscreen(on)

    def _toggle_aspect(self):
        self._store(aspect=self._v_aspect.get())
        self._fix_scale_menu()
        self._apply_window_size()

    def _set_scale(self):
        self._store(scale=self._v_scale.get())
        if self._v_full.get():  # picking a window size leaves fullscreen
            self._v_full.set(False)
            self._store(fullscreen=False)
            self._set_fullscreen(False)
        else:
            self._apply_window_size()

    def _rows(self):
        return ASPECT_HEIGHT if self._prefs.aspect else VIRTUAL_HEIGHT

    def _largest_zoom(self):
        sw, sh = self._screen
        return max(1, min(sw // VIRTUAL_WIDTH, (sh - 60) // self._rows()))

    def _zoom_setting(self):
        top = self._largest_zoom()
        return min(self._prefs.scale, top) if self._prefs.scale else min(DEFAULT_MAX_SCALE, top)

    def _fix_scale_menu(self):
        """Names each size with its picture size and disables sizes larger than the screen."""
        top = self._largest_zoom()
        for zoom, index in zip(range(1, 9), self._scale_items):
            self._gfx_menu.entryconfigure(index, label=f"{zoom}x ({VIRTUAL_WIDTH * zoom}x{self._rows() * zoom})",
                                          state="normal" if zoom <= top else "disabled")
        self._v_scale.set(self._zoom_setting())

    def _apply_window_size(self):
        if self._v_full.get():
            self._layout = None
            return
        zoom = self._zoom_setting()
        self._canvas.config(width=VIRTUAL_WIDTH * zoom, height=self._rows() * zoom)
        self._root.geometry("")  # shrink-wrap the window to the picture
        self._layout = None

    def _set_fullscreen(self, on):
        self._v_full.set(on)
        self._root.config(menu="" if on else self._menubar)
        if not on and self._full_fallback:
            self._root.overrideredirect(False)
            self._full_fallback = False
        self._root.attributes("-fullscreen", on)
        if on:
            self._canvas.config(width=self._screen[0], height=self._screen[1])
            self._root.after(300, self._check_fullscreen)
        else:
            self._apply_window_size()
        self._layout = None

    def _check_fullscreen(self):
        """Without a window manager -fullscreen does nothing; cover the screen with a bare window instead."""
        if self._v_full.get() and self._root.winfo_width() < self._screen[0]:
            self._full_fallback = True
            self._root.attributes("-fullscreen", False)
            self._root.overrideredirect(True)
            self._root.geometry("%dx%d+0+0" % self._screen)
            self._root.focus_force()

    # ------------------------------------------------------------------ Game menu: restart / load / save
    def _in_game(self):
        return isinstance(self._sequence, GameSession) and self._sequence.can_save

    def _confirm(self, question):
        return not self._in_game() or messagebox.askyesno(str(WINDOW_TITLE), str(question), parent=self._root)

    def _restart(self):
        if self._confirm(CONFIRM_RESTART):
            self._start_new_game()

    def _file_types(self):
        return [(str(SAVE_FILE_TYPE), "*.GAME *.game"), (str(ALL_FILES), "*")]

    def _load(self):
        path = filedialog.askopenfilename(parent=self._root, title=str(LOAD_TITLE), initialdir=PROJECT_DIR,
                                          filetypes=self._file_types())
        if not path:
            return
        state = GameState.create_initial()
        scene = SaveFile(path).try_load(state)
        if scene is None:
            messagebox.showerror(str(WINDOW_TITLE), f"{LOAD_ERROR}\n{path}", parent=self._root)
            return
        self._start_session(state, scene)

    def _save(self):
        if not self._in_game():
            return
        path = filedialog.asksaveasfilename(parent=self._root, title=str(SAVE_TITLE), initialdir=PROJECT_DIR,
                                            initialfile="Erbe2.GAME", defaultextension=".GAME",
                                            filetypes=self._file_types())
        if not path:
            return
        session = self._sequence
        if not SaveFile(path).save(session.state, session.current_scene):
            messagebox.showerror(str(WINDOW_TITLE), f"{SAVE_ERROR}\n{path}", parent=self._root)

    # ------------------------------------------------------------------ sequences
    def _start_new_game(self):
        if self._prefs.skip_intro:
            self._start_session()
        else:
            self._begin_stage(1)

    def _start_session(self, state=None, scene=None):
        input_events.clear()
        self._stage = 3
        if scene is None:
            self._sequence = GameSession.load(self._picture_directory, self._audio, state)
        else:
            self._sequence = GameSession.load(self._picture_directory, self._audio, state, scene)

    def _begin_stage(self, stage):
        """Intro -> notary -> playable session (IDA: RunGame)."""
        input_events.clear()
        self._stage = stage
        if stage == 1:
            self._audio.play_song(Song.Introduction)
            self._sequence = IntroSequence.load(self._picture_directory, self._audio)
        elif stage == 2:
            self._sequence = NotaryIntroduction.load(self._picture_directory, self._audio)
        elif stage == 3:
            self._start_session()
        else:
            self._sequence = None

    # ------------------------------------------------------------------ input
    def _on_key(self, event):
        key = event.keysym
        if key == "F1":
            self._toggle_hints(True)
        elif key == "F2":
            self._set_speed(True)
        elif key == "F3":
            self._toggle_easy(True)
        elif key == "F4":
            self._toggle_skip_intro(True)
        elif key == "F5":
            self._toggle_music(True)
        elif key == "F6":
            self._toggle_effects(True)
        elif key == "F11" or (key == "Return" and event.state & 0x20008):  # F11 or Alt+Enter
            self._toggle_fullscreen(True)
        elif key == "Escape":
            self._on_close()
        elif key == "Tab":
            input_events.show_all = True

    def _on_motion(self, event):
        self._mouse_screen = (event.x, event.y)

    def _on_press(self, event):
        self._mouse_screen = (event.x, event.y)
        self._left_down = True

    def _on_release(self, event):
        self._mouse_screen = (event.x, event.y)
        self._left_down = False
        self._record_click("left")

    def _on_right_release(self, event):
        self._mouse_screen = (event.x, event.y)
        self._record_click("right")

    def _record_click(self, button):
        if self._layout is not None:
            x, y = self._frame_mouse()
            input_events.record(button, x, y, time.perf_counter())

    def _on_close(self):
        self._closed = True

    # ------------------------------------------------------------------ layout and presentation
    def _update_layout(self):
        cw = max(1, self._canvas.winfo_width())
        ch = max(1, self._canvas.winfo_height())
        rows = self._rows()
        if self._layout is not None and self._layout[5:] == (cw, ch, rows):
            return
        if self._integer_scaling or not self._v_full.get():
            zoom = max(1, min(cw // VIRTUAL_WIDTH, ch // rows))
            dw, dh = VIRTUAL_WIDTH * zoom, rows * zoom
        else:  # --integer-scaling false: fullscreen fills the screen at the picture's proportions
            zoom = None
            if cw * rows <= ch * VIRTUAL_WIDTH:
                dw, dh = cw, max(1, cw * rows // VIRTUAL_WIDTH)
            else:
                dw, dh = max(1, ch * VIRTUAL_WIDTH // rows), ch
            self._scale_rows = (np.arange(dh) * rows // dh)[:, None]
            self._scale_cols = (np.arange(dw) * VIRTUAL_WIDTH // dw)[None, :]
        left, top = (cw - dw) // 2, (ch - dh) // 2
        self._layout = (left, top, dw, dh, zoom, cw, ch, rows)
        self._small.configure(width=VIRTUAL_WIDTH, height=rows)
        self._big = tk.PhotoImage(width=dw, height=dh)
        if self._image_item is None:
            self._image_item = self._canvas.create_image(left, top, image=self._big, anchor="nw")
        else:
            self._canvas.itemconfigure(self._image_item, image=self._big)
            self._canvas.coords(self._image_item, left, top)

    def _frame_mouse(self):
        """Constrains the pointer to the visible picture and maps it to 320x200 frame coordinates."""
        left, top, dw, dh = self._layout[:4]
        rows = self._layout[7]
        x = min(max(self._mouse_screen[0], left), left + dw - 1)
        y = min(max(self._mouse_screen[1], top), top + dh - 1)
        fx, fy = (x - left) * VIRTUAL_WIDTH // dw, (y - top) * rows // dh
        if rows == ASPECT_HEIGHT:
            fy = int(ASPECT_ROWS[fy])
        return fx, fy

    def _present(self):
        left, top, dw, dh, zoom = self._layout[:5]
        rows = self._layout[7]
        picture = rendering.frame[ASPECT_ROWS] if rows == ASPECT_HEIGHT else rendering.frame
        if zoom is not None:
            self._small.configure(data=b"P6 320 %d 255\n" % rows + picture.tobytes(), format="PPM")
            self._root.tk.call(self._big, "copy", self._small, "-zoom", zoom, zoom)
        else:
            scaled = picture[self._scale_rows, self._scale_cols]
            self._big.configure(data=b"P6 %d %d 255\n" % (dw, dh) + scaled.tobytes(), format="PPM")

    # ------------------------------------------------------------------ main loop
    def _frame(self):
        if self._closed:
            self._shutdown()
            return
        try:
            self._step()
        except Exception:
            self._shutdown()
            raise
        if self._sequence is None:
            self._shutdown()
            return
        self._root.after(FRAME_INTERVAL_MS, self._frame)

    def _step(self):
        if self._sequence is None:
            self._start_new_game()
        elif self._sequence.is_complete:
            self._begin_stage(self._stage + 1)
            if self._sequence is None:
                return
        self._update_layout()
        now = time.perf_counter()
        elapsed = min(now - self._last_time, 0.25)
        self._last_time = now
        self._pal_accumulator += elapsed * self._prefs.speed / 100     # Game > Speed slows the game clock
        ticks = int(self._pal_accumulator / PAL_TICK_SECONDS)
        self._pal_accumulator -= ticks * PAL_TICK_SECONDS
        mouse_x, mouse_y = self._frame_mouse()
        self._sequence.update(elapsed, ticks, mouse_x, mouse_y, self._left_down)
        rendering.clear()
        self._sequence.draw()
        palette = self._sequence.cursor_palette if self._stage >= 2 else None
        if palette is not None:
            self._cursor.draw(Viewport.for_native_frame(0), mouse_x, mouse_y, palette)
        self._present()

    def _shutdown(self):
        if getattr(self, "_shut", False):
            return
        self._shut = True
        self._prefs.save()
        self._audio.close()
        try:
            self._root.destroy()
        except tk.TclError:
            pass

    def run(self):
        self._root.after(1, self._frame)
        self._root.mainloop()


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    integer_scaling = True
    language = i18n.SOURCE_LANGUAGE
    language_given = None
    languages = i18n.available_languages()
    usage = f"Usage: python -m erbe2 [--integer-scaling <true|false>] [--language <{'|'.join(languages)}>]"
    if len(argv) % 2:
        print(usage, file=sys.stderr)
        return 2
    for option, value in zip(argv[0::2], argv[1::2]):
        if option == "--integer-scaling" and value.lower() in ("true", "false"):
            integer_scaling = value.lower() == "true"
        elif option == "--language" and value in languages:
            language = language_given = value  # overrides the saved choice for this run
        else:
            print(usage, file=sys.stderr)
            return 2
    settings.current.load()
    if language_given is None and settings.current.language in languages:
        language = settings.current.language
    i18n.set_language(language)
    game_dir = os.path.join(PROJECT_DIR, "Game")
    Game(os.path.join(game_dir, "Pictures"), os.path.join(game_dir, "Songs"), integer_scaling).run()
    return 0
