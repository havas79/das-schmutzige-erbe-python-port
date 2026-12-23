# Derived from LibTfmxAudioDecoder by Michael Schwendt and its C# port in NostalgicPlayer by Thomas Neumann,
# via the game-specific C# renderer of the Erbe2 port. Distributed under GPL version 3;
# see erbe2/audio/LICENSES/ (GPL-3.0.txt and NOTICE.md).
"""Replays Erbe2's TFMX subset through four PAL Paula channels and the fixed A500 output filter.

The sequencer (macros, patterns, tracks, effects) runs once per 50 Hz tick exactly like the original.
Between ticks the four Paula channels are mixed with numpy, which keeps pure Python fast enough.
"""
from __future__ import annotations

import math

import numpy as np

VOICE_COUNT = 4
TRACK_COUNT = 8
TICK_RATE = 50
EFFECT_TABLE_OFFSET = 0x200
MAX_STEPS = 32
PAL_CLOCK = 3_546_895

PERIODS = [
    0x0d5c, 0x0c9c, 0x0be8, 0x0b3c, 0x0a9a, 0x0a02, 0x0a02, 0x0972, 0x08ea, 0x086a, 0x07f2,
    0x0780, 0x0718,
    0x06ae, 0x064e, 0x05f4, 0x059e, 0x054d, 0x0501, 0x04b9, 0x0475, 0x0435, 0x03f9, 0x03c0, 0x038c,
    0x0358, 0x032a, 0x02fc, 0x02d0, 0x02a8, 0x0282, 0x025e, 0x023b, 0x021b, 0x01fd, 0x01e0, 0x01c6,
    0x01ac, 0x0194, 0x017d, 0x0168, 0x0154, 0x0140, 0x012f, 0x011e, 0x010e, 0x00fe, 0x00f0, 0x00e3,
    0x00d6, 0x00ca, 0x00bf, 0x00b4, 0x00aa, 0x00a0, 0x0097, 0x008f, 0x0087, 0x007f, 0x0078, 0x0071,
    0x00d6, 0x00ca, 0x00bf, 0x00b4, 0x00aa, 0x00a0, 0x0097, 0x008f, 0x0087, 0x007f, 0x0078, 0x0071,
    0x00d6, 0x00ca, 0x00bf, 0x00b4,
]


class TfmxError(Exception):
    pass


def s8(v: int) -> int:
    v &= 0xFF
    return v - 0x100 if v & 0x80 else v


def s16(v: int) -> int:
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


class TrackState:
    __slots__ = ("enabled", "loop_count", "pattern_number", "pattern_offset", "step", "transpose", "wait")

    def __init__(self):
        self.reset()

    def reset(self):
        self.pattern_number = 0xFF
        self.transpose = 0
        self.pattern_offset = 0
        self.step = 0
        self.wait = 0
        self.loop_count = -1
        self.enabled = True


class VoiceState:
    __slots__ = ("delayed_off", "delayed_on", "detune", "effects_mode", "envelope_count", "envelope_flag",
                 "envelope_speed", "envelope_target", "extra_wait", "key_up", "macro_loop", "macro_offset",
                 "macro_state", "macro_step", "macro_wait", "note", "note_volume", "output_period", "period",
                 "sample_length", "sample_start", "vibrato_count", "vibrato_delta", "vibrato_intensity",
                 "vibrato_time", "volume")

    def __init__(self):
        self.reset()

    def reset(self):
        self.volume = 0
        self.note = 0
        self.note_volume = 0
        self.period = 0
        self.output_period = 0
        self.detune = 0
        self.key_up = True
        self.macro_offset = 0
        self.macro_step = 0
        self.macro_wait = 1
        self.macro_state = 0
        self.macro_loop = 0xFF
        self.extra_wait = True
        self.delayed_off = False
        self.delayed_on = False
        self.effects_mode = 0
        self.vibrato_time = 0
        self.vibrato_count = 0
        self.vibrato_intensity = 0
        self.vibrato_delta = 0
        self.envelope_flag = 0
        self.envelope_count = 0
        self.envelope_speed = 0
        self.envelope_target = 0
        self.sample_start = 0
        self.sample_length = 1


class EffectState:
    __slots__ = ("active_priority", "effect_table_index", "pending", "pending_channel_and_volume",
                 "pending_detune", "pending_macro", "pending_note", "pending_priority", "remaining_ticks")

    def __init__(self):
        self.reset()

    def reset(self):
        self.remaining_ticks = -1
        self.active_priority = 0
        self.pending_priority = 0
        self.effect_table_index = -1
        self.pending = False
        self.pending_note = 0
        self.pending_macro = 0
        self.pending_channel_and_volume = 0
        self.pending_detune = 0


class PaulaChannel:
    """One Amiga audio DMA channel with its period-driven resampling (vectorised per tick)."""

    def __init__(self, samples: np.ndarray, sample_rate: int):
        self._samples = samples  # int32 signed sample values
        self._sample_rate = sample_rate
        self._end = 1
        self._last = 0
        self._period = 0
        self._phase = 0
        self._playing = False
        self._position = 0
        self._register_length = 1
        self._register_start = 0
        self._repeat_end = 1
        self._repeat_start = 0
        self._step = 0
        self.volume = 0

    def reset(self):
        self.stop()
        self.volume = 0
        self._period = 0
        self._step = 0
        self._register_start = 0
        self._register_length = 1
        self._take_next_buffer()

    def set_start(self, start: int):
        self._register_start = min(max(start, 0), len(self._samples) - 1)
        self._take_next_buffer()

    def set_length(self, word_length: int):
        self._register_length = word_length & 0xFFFF
        self._take_next_buffer()

    def set_period(self, period: int):
        if self._period == period:
            return
        self._period = period
        self._step = 0 if period == 0 else (PAL_CLOCK << 16) // (self._sample_rate * period)

    def start(self):
        self._take_next_buffer()
        self._playing = True

    def stop(self):
        self._playing = False
        self._last = 0

    def _take_next_buffer(self):
        length = max(1, self._register_length * 2)
        end = min(len(self._samples), self._register_start + length)
        if not self._playing:
            self._position = self._register_start
            self._end = end
        self._repeat_start = self._register_start
        self._repeat_end = end

    def render(self, n: int) -> np.ndarray | None:
        """Produces n output samples; returns None for silence."""
        if not self._playing:
            self._last = 0
            return None
        samples = self._samples
        k = np.arange(1, n + 1, dtype=np.int64)
        acc = self._phase + self._step * k
        whole = acc >> 16  # cumulative advance after each output sample
        self._phase = int(acc[-1] & 0xFFFF)
        out = np.empty(n, dtype=np.int32)
        pos = self._position
        end = self._end
        last = self._last
        rs, re = self._repeat_start, self._repeat_end
        loop_len = re - rs
        loop_const = None
        if 0 < loop_len <= 64:
            region = samples[rs:re]
            if region.size and (region == region[0]).all():
                loop_const = int(region[0])
        s = 0
        while s < n:
            base = int(whole[s - 1]) if s > 0 else 0
            if loop_const is not None and end == re and last == loop_const and pos >= rs:
                # Everything left is the constant loop value; keep the position approximately in phase.
                total = int(whole[n - 1]) - base
                out[s:] = loop_const
                if loop_len > 0:
                    pos = rs + ((pos - rs + total) % loop_len)
                break
            j = int(np.searchsorted(whole, end - pos + base, side="left"))
            if j < s:
                j = s
            if j > s:
                upto = min(j, n)
                out[s:upto] = samples[pos + (whole[s:upto] - base)]
                last = int(out[upto - 1])
            if j >= n:
                pos = pos + int(whole[n - 1]) - base
                break
            advance = int(whole[j]) - (int(whole[j - 1]) if j > 0 else 0)
            pos = rs + advance
            end = re
            if pos < end:
                last = int(samples[pos])
            out[j] = last
            s = j + 1
        self._position = pos
        self._end = end
        self._last = last
        return out


class A500OutputFilter:
    """One-pole 4.9 kHz low-pass applied to both stereo sides (exact, evaluated by convolution)."""

    TAPS = 96

    def __init__(self, sample_rate: int):
        interval = 1.0 / sample_rate
        time_constant = 1.0 / (2.0 * math.pi * 4900.0)
        self._alpha = interval / (time_constant + interval)
        b = 1.0 - self._alpha
        self._b = b
        self._kernel = self._alpha * b ** np.arange(self.TAPS)
        self._left = 0.0
        self._right = 0.0
        self._decay_cache: dict[int, np.ndarray] = {}

    def _decay(self, n: int) -> np.ndarray:
        d = self._decay_cache.get(n)
        if d is None:
            d = self._b ** np.arange(1, n + 1)
            self._decay_cache[n] = d
        return d

    def apply(self, left: np.ndarray, right: np.ndarray):
        n = len(left)
        decay = self._decay(n)
        yl = np.convolve(left, self._kernel)[:n] + self._left * decay
        yr = np.convolve(right, self._kernel)[:n] + self._right * decay
        self._left = float(yl[-1])
        self._right = float(yr[-1])
        return np.trunc(yl), np.trunc(yr)


class TfmxAudioRenderer:
    def __init__(self, music_path: str, sample_path: str, sample_rate: int):
        with open(music_path, "rb") as handle:
            self._music = handle.read()
        with open(sample_path, "rb") as handle:
            raw_samples = bytearray(handle.read())
        if len(self._music) < 0x1DC or self._music[:9] != b"TFMX-SONG":
            raise TfmxError("mdat.Erbe2 is not the expected TFMX-SONG module.")
        if len(raw_samples) < 4:
            raise TfmxError("smpl.Erbe2 does not contain Paula's silence prefix.")
        raw_samples[0:4] = b"\0\0\0\0"
        samples = np.frombuffer(bytes(raw_samples), dtype=np.int8).astype(np.int32)
        self._frames_per_tick = sample_rate // TICK_RATE
        self._track_table = self._read_offset(0x1D0)
        self._pattern_table = self._read_offset(0x1D4)
        self._macro_table = self._read_offset(0x1D8)
        if not (self._track_table < self._pattern_table < self._macro_table):
            raise TfmxError("mdat.Erbe2 contains invalid TFMX table ordering.")
        self._channels = [PaulaChannel(samples, sample_rate) for _ in range(VOICE_COUNT)]
        self._filter = A500OutputFilter(sample_rate)
        self._tracks = [TrackState() for _ in range(TRACK_COUNT)]
        self._voices = [VoiceState() for _ in range(VOICE_COUNT)]
        self._effects = [EffectState() for _ in range(VOICE_COUNT)]
        self._current_track_step = 0
        self._first_track_step = 0
        self._last_track_step = 0
        self._frames_until_tick = 0
        self._next_track_step = False
        self._speed = 0
        self._speed_counter = 0
        self._song_started = False
        self.music_muted = False  # Sound menu: only voices playing a sound effect are heard

    # ------------------------------------------------------------------ public API
    def start_song(self, song: int) -> None:
        if not 0 <= song < 4:
            raise ValueError("Erbe2 contains four TFMX songs.")
        offset = song * 2
        self._first_track_step = self._current_track_step = self._read_word(0x100 + offset)
        self._last_track_step = self._read_word(0x140 + offset)
        self._speed = self._read_word(0x180 + offset)
        if self._speed >= 0x10:
            raise TfmxError("Erbe2 unexpectedly requests a TFMX BPM mode.")
        for track in self._tracks:
            track.reset()
        for voice in range(VOICE_COUNT):
            self._voices[voice].reset()
            self._channels[voice].reset()
            self._effects[voice].reset()
        self._speed_counter = 0
        self._frames_until_tick = 0
        self._next_track_step = False
        self._process_track_step()
        self._song_started = True

    @property
    def frames_per_tick(self) -> int:
        return self._frames_per_tick

    def find_loop(self, song: int, max_ticks: int = 50 * 900):
        """Dry-runs the sequencer and returns (loop_start_tick, loop_length_ticks).

        The loop starts at the tick where a track step is entered for the first time and ends where the
        same step is entered again. Leaves the renderer reset to the start of the song.
        """
        self.start_song(song)
        first_seen = {self._current_track_step: 0}
        previous = self._current_track_step
        result = None
        for tick in range(max_ticks):
            self._tick()
            step = self._current_track_step
            if step != previous:
                previous = step
                if step in first_seen:
                    result = (first_seen[step], tick - first_seen[step])
                    break
                first_seen[step] = tick
        self.start_song(song)
        if result is None:
            raise TfmxError(f"Song {song} does not loop within {max_ticks} ticks.")
        return result

    def queue_effect(self, effect: int) -> None:
        if not 0 <= effect < 3:
            raise ValueError("Erbe2 contains three TFMX effects.")
        m = self._music
        entry = EFFECT_TABLE_OFFSET + effect * 8
        channel = m[entry + 2] & 0x0F
        state = self._effects[channel & 3]
        encoded_priority = m[entry + 5]
        priority = encoded_priority & 0x7F
        if state.remaining_ticks >= 0:
            if priority < state.active_priority:
                return
            if state.effect_table_index == effect * 8 and (encoded_priority & 0x80) != 0:
                return
        state.pending = True
        state.pending_note = m[entry]
        state.pending_macro = m[entry + 1]
        state.pending_channel_and_volume = (m[entry + 2] & 0xF0) | channel
        state.pending_detune = m[entry + 3]
        state.pending_priority = priority
        state.remaining_ticks = self._read_word(entry + 6)
        state.effect_table_index = effect * 8

    def render(self, frame_count: int) -> np.ndarray:
        """Returns frame_count interleaved stereo int16 frames."""
        output = np.empty(frame_count * 2, dtype=np.int16)
        if not self._song_started:
            output[:] = 0
            return output
        done = 0
        ch = self._channels
        while done < frame_count:
            if self._frames_until_tick == 0:
                self._tick()
                self._frames_until_tick = self._frames_per_tick
            n = min(self._frames_until_tick, frame_count - done)
            left = np.zeros(n, dtype=np.float64)
            right = np.zeros(n, dtype=np.float64)
            for index, target in ((0, left), (3, left), (1, right), (2, right)):
                data = ch[index].render(n)
                if self.music_muted and not self._effect_active(index):
                    continue
                if data is not None and ch[index].volume:
                    target += data * (ch[index].volume * 2)
            fl, fr = self._filter.apply(left, right)
            output[done * 2:(done + n) * 2:2] = np.clip(fl, -32768, 32767)
            output[done * 2 + 1:(done + n) * 2:2] = np.clip(fr, -32768, 32767)
            self._frames_until_tick -= n
            done += n
        return output

    def _effect_active(self, voice: int) -> bool:
        effect = self._effects[voice]
        return effect.active_priority != 0 or effect.pending

    # ------------------------------------------------------------------ sequencer
    def _tick(self):
        voices, channels = self._voices, self._channels
        for v in range(VOICE_COUNT):
            if voices[v].delayed_off:
                voices[v].delayed_off = False
                channels[v].stop()
        for v in range(VOICE_COUNT):
            self._apply_pending_effect(v)
            self._process_macro(voices[v], channels[v])
            self._process_modulation(voices[v], channels[v])
            channels[v].set_period(voices[v].output_period)
        self._process_sequencer()
        for v in range(VOICE_COUNT):
            if voices[v].delayed_on:
                voices[v].delayed_on = False
                channels[v].start()

    def _apply_pending_effect(self, voice_number: int):
        effect = self._effects[voice_number]
        if effect.remaining_ticks >= 0:
            effect.remaining_ticks -= 1
        else:
            effect.active_priority = 0
            effect.pending_priority = 0
        if not effect.pending:
            return
        effect.pending = False
        effect.active_priority = 0
        self._apply_note(effect.pending_note, effect.pending_macro, effect.pending_channel_and_volume,
                         effect.pending_detune, True)
        effect.active_priority = effect.pending_priority

    def _process_macro(self, voice: VoiceState, channel: PaulaChannel):
        if voice.macro_state == 0:
            return
        if voice.macro_state == 1:
            voice.macro_step = 0
            voice.macro_wait = 0
            voice.macro_loop = 0xFF
            voice.macro_state = -1
            voice.effects_mode = 0
            voice.extra_wait = True
        elif voice.macro_wait > 0:
            voice.macro_wait -= 1
            return
        m = self._music
        for _ in range(MAX_STEPS):
            off = voice.macro_offset + voice.macro_step * 4
            self._ensure(off, 4)
            command = m[off] & 0x3F
            first, second, third = m[off + 1], m[off + 2], m[off + 3]
            if command == 0x00:
                voice.envelope_flag = 0
                voice.vibrato_time = 0
                voice.macro_step += 1
                if first != 0:
                    voice.extra_wait = False
                    voice.delayed_off = True
                    cont = False
                else:
                    channel.stop()
                    cont = True
            elif command == 0x01:
                voice.delayed_on = True
                voice.macro_step += 1
                cont = True
            elif command == 0x02:
                voice.sample_start = (first << 16) | (second << 8) | third
                channel.set_start(voice.sample_start)
                voice.macro_step += 1
                cont = True
            elif command == 0x03:
                voice.sample_length = (second << 8) | third
                channel.set_length(voice.sample_length)
                voice.macro_step += 1
                cont = True
            elif command == 0x04:
                if first & 1:
                    raise TfmxError("Erbe2 unexpectedly uses RandomPlay's special wait mode.")
                voice.macro_wait = (second << 8) | third
                cont = self._advance_with_extra_wait(voice)
            elif command == 0x07:
                voice.macro_state = 0
                return
            elif command == 0x08:
                self._set_relative_period(voice, voice.note, voice.detune, first, second, third)
                cont = self._advance_with_extra_wait(voice)
            elif command == 0x09:
                self._set_relative_period(voice, 0, voice.detune, first, second, third)
                cont = self._advance_with_extra_wait(voice)
            elif command == 0x0C:
                voice.vibrato_time = first
                voice.vibrato_count = first >> 1
                voice.vibrato_intensity = s8(third)
                voice.output_period = voice.period
                voice.vibrato_delta = 0
                voice.macro_step += 1
                cont = True
            elif command == 0x0D:
                if second == 0xFE:
                    self._set_relative_period(voice, voice.note, voice.detune, first, 0, 0)
                voice.volume = s8(voice.note_volume * 3 + third)
                voice.macro_step += 1
                cont = True
            elif command == 0x0E:
                if second == 0xFE:
                    self._set_relative_period(voice, voice.note, voice.detune, first, 0, 0)
                voice.volume = s8(third)
                voice.macro_step += 1
                cont = True
            elif command == 0x0F:
                voice.envelope_speed = first
                voice.envelope_flag = voice.envelope_count = second
                voice.envelope_target = third
                voice.macro_step += 1
                cont = True
            elif command == 0x14:
                if voice.key_up:
                    voice.macro_step += 1
                    cont = True
                elif voice.macro_loop == 0:
                    voice.macro_loop = 0xFF
                    voice.macro_step += 1
                    cont = True
                else:
                    if voice.macro_loop == 0xFF:
                        voice.macro_loop = (third - 1) & 0xFF
                    else:
                        voice.macro_loop -= 1
                    cont = False
            elif command == 0x18:
                loop_offset = (first << 16) | (second << 8) | third
                voice.sample_start += loop_offset
                voice.sample_length = (voice.sample_length - (loop_offset >> 1)) & 0xFFFF
                channel.set_start(voice.sample_start)
                channel.set_length(voice.sample_length)
                voice.macro_step += 1
                cont = True
            elif command == 0x19:
                voice.sample_start = 0
                voice.sample_length = 1
                channel.set_start(0)
                channel.set_length(1)
                voice.macro_step += 1
                cont = True
            else:
                raise TfmxError(f"Erbe2 unexpectedly executes TFMX macro command 0x{command:02X}.")
            if not cont:
                return
        raise TfmxError("Erbe2 exceeded the bounded TFMX macro evaluation depth.")

    @staticmethod
    def _advance_with_extra_wait(voice: VoiceState) -> bool:
        voice.macro_step += 1
        if voice.extra_wait:
            return False
        voice.extra_wait = True
        return True

    @staticmethod
    def _set_relative_period(voice, note_base, detune_base, note_delta, detune_high, detune_low):
        note = note_base + s8(note_delta)
        period_index = max(-13, note)
        if period_index >= 0:
            period_index &= 0x3F
        period = PERIODS[min(period_index + 13, len(PERIODS) - 1)]
        detune = s16(detune_base + s16((detune_high << 8) | detune_low))
        if detune != 0:
            period = (((detune + 0x100) * period) >> 8) & 0xFFFF
        voice.period = period
        voice.output_period = period

    @staticmethod
    def _process_modulation(voice: VoiceState, channel: PaulaChannel):
        if voice.effects_mode > 0:
            if voice.vibrato_time != 0:
                voice.vibrato_delta = s16(voice.vibrato_delta + voice.vibrato_intensity)
                voice.output_period = (((0x800 + voice.vibrato_delta) * voice.period) >> 11) & 0xFFFF
                voice.vibrato_count = (voice.vibrato_count - 1) & 0xFF
                if voice.vibrato_count == 0:
                    voice.vibrato_count = voice.vibrato_time
                    voice.vibrato_intensity = s8(-voice.vibrato_intensity)
            if voice.envelope_flag != 0:
                if voice.envelope_count > 0:
                    voice.envelope_count -= 1
                else:
                    voice.envelope_count = voice.envelope_flag
                    if voice.volume < voice.envelope_target:
                        voice.volume += voice.envelope_speed
                        if voice.volume >= voice.envelope_target:
                            voice.volume = voice.envelope_target
                            voice.envelope_flag = 0
                    else:
                        voice.volume -= voice.envelope_speed
                        if voice.volume <= voice.envelope_target:
                            voice.volume = voice.envelope_target
                            voice.envelope_flag = 0
        elif voice.effects_mode == 0:
            voice.effects_mode = 1
        channel.volume = min(max(voice.volume, 0), 64)

    def _process_sequencer(self):
        self._speed_counter -= 1
        if self._speed_counter >= 0:
            return
        self._speed_counter = self._speed
        for _ in range(MAX_STEPS):
            self._next_track_step = False
            for track in self._tracks:
                if track.pattern_number < 0x90 and track.pattern_offset != 0:
                    if track.wait == 0:
                        self._process_pattern(track)
                    else:
                        track.wait -= 1
                if self._next_track_step:
                    break
            if not self._next_track_step:
                return
        raise TfmxError("Erbe2 exceeded the bounded TFMX track evaluation depth.")

    def _process_pattern(self, track: TrackState):
        m = self._music
        for _ in range(MAX_STEPS):
            off = track.pattern_offset + track.step * 4
            self._ensure(off, 4)
            original_note, macro, channel_and_volume, detune_or_wait = m[off], m[off + 1], m[off + 2], m[off + 3]
            if original_note < 0xF0:
                detune = detune_or_wait
                if 0x7F <= original_note < 0xC0:
                    track.wait = detune_or_wait
                    detune = 0
                note = (original_note + track.transpose) & 0xFF
                if original_note < 0xC0:
                    note &= 0x3F
                if track.enabled:
                    self._apply_note(note, macro, channel_and_volume, detune, False)
                track.step += 1
                cont = original_note >= 0xC0 or original_note < 0x7F
            elif original_note == 0xF0:
                track.pattern_number = 0xFF
                self._advance_track_step()
                return
            elif original_note == 0xF1:
                if track.loop_count == 0:
                    track.loop_count = -1
                    track.step += 1
                else:
                    if track.loop_count == -1:
                        track.loop_count = s8(macro - 1)
                    else:
                        track.loop_count -= 1
                    track.step = (channel_and_volume << 8) | detune_or_wait
                cont = True
            elif original_note == 0xF3:
                track.wait = macro
                track.step += 1
                cont = False
            elif original_note == 0xF4:
                track.pattern_number = 0xFF
                return
            elif original_note == 0xF5:
                self._apply_note(original_note, macro, channel_and_volume, detune_or_wait, False)
                track.step += 1
                cont = True
            else:
                raise TfmxError(f"Erbe2 unexpectedly executes TFMX pattern command 0x{original_note:02X}.")
            if not cont:
                return
        raise TfmxError("Erbe2 exceeded the bounded TFMX pattern evaluation depth.")

    def _apply_note(self, note, macro, channel_and_volume, detune, effect_bypass):
        voice_number = channel_and_volume & 3
        if not effect_bypass and self._effects[voice_number].active_priority != 0:
            return
        voice = self._voices[voice_number]
        if note == 0xF5:
            voice.key_up = True
            return
        if note >= 0xC0:
            raise TfmxError(f"Erbe2 unexpectedly executes TFMX note command 0x{note:02X}.")
        voice.detune = s8(detune)
        voice.note_volume = channel_and_volume >> 4
        voice.note = note
        voice.key_up = False
        voice.macro_offset = self._get_offset(self._macro_table, macro & 0x7F)
        voice.macro_state = 1

    def _advance_track_step(self):
        self._current_track_step = (self._first_track_step if self._current_track_step == self._last_track_step
                                    else self._current_track_step + 1)
        self._process_track_step()
        self._next_track_step = True

    def _process_track_step(self):
        m = self._music
        for _ in range(MAX_STEPS):
            step_offset = self._track_table + self._current_track_step * 16
            self._ensure(step_offset, 16)
            if self._read_word(step_offset) == 0xEFFE:
                if self._read_word(step_offset + 2) != 1 or self._read_word(step_offset + 6) != 0xFF00:
                    raise TfmxError("Erbe2 unexpectedly uses a non-loop TFMX track command.")
                self._current_track_step = self._read_word(step_offset + 4)
                continue
            for number in range(TRACK_COUNT):
                track = self._tracks[number]
                pattern = m[step_offset]
                track.pattern_number = pattern
                track.transpose = s8(m[step_offset + 1])
                step_offset += 2
                track.enabled = self._read_word(0x1C0 + number * 2) == 0
                if pattern < 0x80:
                    track.pattern_offset = self._get_offset(self._pattern_table, pattern)
                    track.step = 0
                    track.wait = 0
                    track.loop_count = -1
            return
        raise TfmxError("Erbe2 exceeded the bounded TFMX track-command depth.")

    # ------------------------------------------------------------------ helpers
    def _get_offset(self, table: int, index: int) -> int:
        entry = table + index * 4
        offset = self._read_offset(entry)
        self._ensure(offset, 4)
        return offset

    def _read_offset(self, offset: int) -> int:
        self._ensure(offset, 4)
        return int.from_bytes(self._music[offset:offset + 4], "big")

    def _read_word(self, offset: int) -> int:
        self._ensure(offset, 2)
        return (self._music[offset] << 8) | self._music[offset + 1]

    def _ensure(self, offset: int, length: int):
        if offset < 0 or length < 0 or offset > len(self._music) - length:
            raise TfmxError("mdat.Erbe2 contains an out-of-range TFMX address.")
