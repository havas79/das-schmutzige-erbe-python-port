# erbe_audio: the music library

`erbe_audio.c` is a small wrapper (five file-playback functions plus six streaming functions) around **miniaudio** 0.11.26 and **stb_vorbis**, both released into the public domain by their authors. The engine loads the library with Python's `ctypes`; nothing has to be installed.

Prebuilt in the folder above:

| File | System |
|---|---|
| `erbe_audio-windows-x86_64.dll` | Windows, 64-bit Python |
| `erbe_audio-windows-x86.dll` | Windows, 32-bit Python |
| `erbe_audio-windows-arm64.dll` | Windows on ARM |
| `erbe_audio-linux-x86_64.so` | Linux (glibc 2.17 or newer) |
| `erbe_audio-linux-aarch64.so` | Linux on ARM (Raspberry Pi OS 64-bit and others) |

## Streaming API

Used by the game to play the TFMX music and effects as they are synthesised (no files involved):

| Function | Purpose |
|---|---|
| `int erbe_audio_stream_open(int sample_rate, int channels, int buffer_frames)` | Opens the default playback device (signed 16-bit) with a ring buffer of `buffer_frames`. Returns 0 on success. |
| `int erbe_audio_stream_write(const short *frames, int frame_count)` | Queues interleaved frames; returns how many fitted. Never blocks. |
| `int erbe_audio_stream_writable(void)` | Free space in the ring buffer, in frames. |
| `void erbe_audio_stream_clear(void)` | Drops all queued audio (writes are refused until the audio thread has done it). |
| `int erbe_audio_stream_underruns(void)` | How many device callbacks ran out of data. |
| `void erbe_audio_stream_close(void)` | Stops and frees the device. |

The ring buffer is miniaudio's lock-free single-producer/single-consumer `ma_pcm_rb`: call write, writable and clear
from one host thread. The functions never block, so the game calls them through `ctypes.PyDLL` (keeping the GIL).

## Building

The binaries were cross-compiled with Zig 0.13 (`zig cc`; `pip install ziglang==0.13.0` provides it as
`python -m ziglang cc`):

```
zig cc -target x86_64-windows-gnu   -O2 -shared -s -o erbe_audio-windows-x86_64.dll erbe_audio.c
zig cc -target x86-windows-gnu      -O2 -shared -s -o erbe_audio-windows-x86.dll    erbe_audio.c
zig cc -target aarch64-windows-gnu  -O2 -shared -s -o erbe_audio-windows-arm64.dll  erbe_audio.c
zig cc -target x86_64-linux-gnu.2.17  -O2 -shared -fPIC -fvisibility=hidden -s -o erbe_audio-linux-x86_64.so  erbe_audio.c -lpthread -lm -ldl
zig cc -target aarch64-linux-gnu.2.17 -O2 -shared -fPIC -fvisibility=hidden -s -o erbe_audio-linux-aarch64.so erbe_audio.c -lpthread -lm -ldl
```

The original single-target example was:

```
zig cc -target x86_64-windows-gnu -O2 -shared -s -o erbe_audio-windows-x86_64.dll erbe_audio.c
zig cc -target x86_64-linux-gnu.2.17 -O2 -shared -fPIC -s -o erbe_audio-linux-x86_64.so erbe_audio.c -lpthread -lm -ldl
```

**macOS** needs Apple's CoreAudio headers, which only come with Apple's tools, so there is no prebuilt file. On a Mac with the Xcode command-line tools, run `sh build_macos.sh` once; it writes `erbe_audio-macos-arm64.dylib` or `erbe_audio-macos-x86_64.dylib` next to the others.
