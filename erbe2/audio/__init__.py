"""Audio: the original TFMX songs and effects, synthesised live and streamed through erbe_audio.

erbe_audio (erbe2/audio/native) is a small miniaudio wrapper loaded with ctypes. Its streaming functions
open the sound device with a lock-free ring buffer; a feeder thread here keeps that buffer filled with PCM
from the TFMX renderer. Nothing is rendered ahead of time and no files are written. Sound effects are
mixed into the music by the TFMX player itself, exactly like the original game.
"""
from __future__ import annotations

import ctypes
import os
import struct
import sys
import sysconfig
import threading
from enum import IntEnum


class Song(IntEnum):
    Introduction = 0
    City = 1
    Rural = 2
    Ending = 3


class SoundEffect(IntEnum):
    Click = 0
    Advice = 1
    Inventory = 2


class NullAudio:
    """Used when audio is unavailable; the game still runs silently."""

    def play_song(self, song: Song) -> None:
        pass

    def play_effect(self, effect: SoundEffect) -> None:
        pass

    def set_music(self, enabled: bool) -> None:
        pass

    def set_sound_effects(self, enabled: bool) -> None:
        pass

    def close(self) -> None:
        pass


# --------------------------------------------------------------------------- native library
NATIVE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "native")


def library_path() -> str:
    """Picks the prebuilt erbe_audio binary that matches this Python process."""
    platform_tag = sysconfig.get_platform().lower()  # e.g. win-amd64, win32, win-arm64, linux-x86_64
    if sys.platform.startswith("win"):
        if "arm64" in platform_tag:
            name = "erbe_audio-windows-arm64.dll"
        elif struct.calcsize("P") == 8:
            name = "erbe_audio-windows-x86_64.dll"
        else:
            name = "erbe_audio-windows-x86.dll"
    elif sys.platform == "darwin":
        arch = "arm64" if "arm64" in platform_tag or os.uname().machine == "arm64" else "x86_64"
        name = f"erbe_audio-macos-{arch}.dylib"
    else:
        machine = os.uname().machine.lower()
        name = f"erbe_audio-linux-{'aarch64' if machine in ('aarch64', 'arm64') else 'x86_64'}.so"
    return os.path.join(NATIVE_DIR, name)


class ErbeAudioStream:
    """ctypes binding for the erbe_audio_stream_* functions."""

    def __init__(self, path: str | None = None):
        path = path or library_path()
        if not os.path.exists(path):
            raise OSError(f"{os.path.basename(path)} not found (on macOS run native/src/build_macos.sh)")
        # PyDLL keeps the GIL during calls. The stream functions never block, and with CDLL every call
        # would release the GIL and then wait for the busy game thread to hand it back.
        lib = ctypes.PyDLL(path)
        if not hasattr(lib, "erbe_audio_stream_open"):
            raise OSError(f"{os.path.basename(path)} has no streaming functions; rebuild it from native/src")
        lib.erbe_audio_stream_open.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int]
        lib.erbe_audio_stream_open.restype = ctypes.c_int
        lib.erbe_audio_stream_write.argtypes = [ctypes.c_void_p, ctypes.c_int]
        lib.erbe_audio_stream_write.restype = ctypes.c_int
        lib.erbe_audio_stream_writable.argtypes = []
        lib.erbe_audio_stream_writable.restype = ctypes.c_int
        lib.erbe_audio_stream_clear.argtypes = []
        lib.erbe_audio_stream_clear.restype = None
        lib.erbe_audio_stream_underruns.argtypes = []
        lib.erbe_audio_stream_underruns.restype = ctypes.c_int
        lib.erbe_audio_stream_close.argtypes = []
        lib.erbe_audio_stream_close.restype = None
        self._lib = lib

    def open(self, sample_rate: int, channels: int, buffer_frames: int) -> None:
        result = self._lib.erbe_audio_stream_open(sample_rate, channels, buffer_frames)
        if result != 0:
            raise OSError(f"erbe_audio could not open the sound device (error {result})")

    def write(self, pcm) -> int:
        """Queues an interleaved int16 numpy array; returns the number of frames accepted."""
        return self._lib.erbe_audio_stream_write(pcm.ctypes.data, len(pcm) // 2)

    def writable(self) -> int:
        return self._lib.erbe_audio_stream_writable()

    def clear(self) -> None:
        self._lib.erbe_audio_stream_clear()

    def underruns(self) -> int:
        return self._lib.erbe_audio_stream_underruns()

    def close(self) -> None:
        self._lib.erbe_audio_stream_close()


# --------------------------------------------------------------------------- device
class AudioDevice:
    """Keeps the erbe_audio ring buffer fed from the TFMX renderer (replaces the C# raylib AudioStream)."""

    SAMPLE_RATE = 48_000
    BUFFER_FRAMES = 6_144   # ~128 ms queued: survives short stalls of the Tk thread
    CHUNK_FRAMES = 1_024    # same block size as the C# port's stream
    POLL_SECONDS = 0.005

    def __init__(self, song_directory: str):
        from .tfmx import TfmxAudioRenderer

        self._renderer = TfmxAudioRenderer(os.path.join(song_directory, "mdat.Erbe2"),
                                           os.path.join(song_directory, "smpl.Erbe2"),
                                           self.SAMPLE_RATE)
        self._stream = ErbeAudioStream()
        self._stream.open(self.SAMPLE_RATE, 2, self.BUFFER_FRAMES)
        self._lock = threading.Lock()
        self._effects_enabled = True
        self._current_song = None
        self._generation = 0
        self._stopping = threading.Event()
        self._thread = threading.Thread(target=self._produce, name="Erbe2 TFMX audio producer", daemon=True)
        self._thread.start()

    def play_song(self, song: Song) -> None:
        if self._current_song == song:
            return
        with self._lock:
            self._renderer.start_song(int(song))
            self._stream.clear()  # discard queued PCM of the previous song
            self._generation += 1
            self._current_song = song

    def play_effect(self, effect: SoundEffect) -> None:
        if not self._effects_enabled:
            return
        with self._lock:
            self._renderer.queue_effect(int(effect))

    def set_music(self, enabled: bool) -> None:
        """Music off keeps the sequencer running silently, so sound effects still play."""
        with self._lock:
            self._renderer.music_muted = not enabled

    def set_sound_effects(self, enabled: bool) -> None:
        self._effects_enabled = enabled

    def close(self) -> None:
        self._stopping.set()
        self._thread.join(timeout=1)
        self._stream.close()

    def _produce(self) -> None:
        pending = None            # rendered block the ring buffer has not accepted yet
        pending_generation = -1
        while not self._stopping.wait(self.POLL_SECONDS):
            if self._current_song is None:
                continue
            while True:
                writable = self._stream.writable()
                if writable < self.CHUNK_FRAMES:
                    break
                if pending is None or pending_generation != self._generation:
                    # Fill all free space in one go: fewer GIL hand-offs while the game thread is busy.
                    frames = writable - writable % self.CHUNK_FRAMES
                    with self._lock:
                        pending = self._renderer.render(frames)
                        pending_generation = self._generation
                written = self._stream.write(pending)
                if written * 2 >= len(pending):
                    pending = None
                else:
                    pending = pending[written * 2:]
                    break


def open_audio(song_directory: str):
    """Opens the audio stream, falling back to silence when that is impossible."""
    try:
        return AudioDevice(song_directory)
    except Exception as error:  # noqa: BLE001 - any audio failure must not stop the game
        print(f"Audio disabled: {error}", file=sys.stderr)
        return NullAudio()
