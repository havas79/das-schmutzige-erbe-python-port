/* erbe_audio - tiny looping music player for the Das Erbe Python engine.
   Built on miniaudio + stb_vorbis (both public domain / MIT-0).
   API (all return 0 on success):
     int  erbe_audio_play(const char *utf8_path, int loop)
     int  erbe_audio_play_w(const wchar_t *path, int loop)   (Windows: wide path)
     void erbe_audio_set_volume(float v)
     void erbe_audio_stop(void)                               (also frees the device)
     int  erbe_audio_is_playing(void)

   Streaming (raw PCM pushed from the host, independent of the file player above):
     int  erbe_audio_stream_open(int sample_rate, int channels, int buffer_frames)
     int  erbe_audio_stream_write(const short *frames, int frame_count)
                                         returns frames accepted (never blocks; 0 while a clear is pending)
     int  erbe_audio_stream_writable(void)  free space in the ring buffer, in frames
     void erbe_audio_stream_clear(void)     drops queued audio (e.g. on a song change)
     int  erbe_audio_stream_underruns(void) callbacks that ran out of data since opening
     void erbe_audio_stream_close(void)
   The audio callback is the only reader and erbe_audio_stream_write the only writer of a lock-free
   single-producer/single-consumer ring buffer; call write/writable/clear from one host thread. */
#define STB_VORBIS_HEADER_ONLY
#include "miniaudio/extras/stb_vorbis.c"
#define MA_NO_ENCODING
#define MA_NO_GENERATION
#define MINIAUDIO_IMPLEMENTATION
#include "miniaudio/miniaudio.h"
#undef STB_VORBIS_HEADER_ONLY
#include "miniaudio/extras/stb_vorbis.c"

#if defined(_WIN32)
  #define EXPORT __declspec(dllexport)
#else
  #define EXPORT __attribute__((visibility("default")))
#endif

static ma_engine g_engine;
static ma_sound  g_sound;
static int g_engine_ok = 0, g_sound_ok = 0;

EXPORT void erbe_audio_stop(void)
{
    if (g_sound_ok) { ma_sound_stop(&g_sound); ma_sound_uninit(&g_sound); g_sound_ok = 0; }
    if (g_engine_ok) { ma_engine_uninit(&g_engine); g_engine_ok = 0; }
}

static int start(int loop)
{
    ma_sound_set_looping(&g_sound, loop ? MA_TRUE : MA_FALSE);
    if (ma_sound_start(&g_sound) != MA_SUCCESS) { erbe_audio_stop(); return 3; }
    return 0;
}

static int open_engine(void)
{
    erbe_audio_stop();
    if (ma_engine_init(NULL, &g_engine) != MA_SUCCESS) return 1;
    g_engine_ok = 1;
    return 0;
}

EXPORT int erbe_audio_play(const char *path, int loop)
{
    if (open_engine()) return 1;
    if (ma_sound_init_from_file(&g_engine, path, MA_SOUND_FLAG_STREAM | MA_SOUND_FLAG_NO_SPATIALIZATION,
                                NULL, NULL, &g_sound) != MA_SUCCESS) { erbe_audio_stop(); return 2; }
    g_sound_ok = 1;
    return start(loop);
}

EXPORT int erbe_audio_play_w(const wchar_t *path, int loop)
{
    if (open_engine()) return 1;
    if (ma_sound_init_from_file_w(&g_engine, path, MA_SOUND_FLAG_STREAM | MA_SOUND_FLAG_NO_SPATIALIZATION,
                                  NULL, NULL, &g_sound) != MA_SUCCESS) { erbe_audio_stop(); return 2; }
    g_sound_ok = 1;
    return start(loop);
}

EXPORT void erbe_audio_set_volume(float v)
{
    if (g_engine_ok) ma_engine_set_volume(&g_engine, v);
}

EXPORT int erbe_audio_is_playing(void)
{
    return g_sound_ok && ma_sound_is_playing(&g_sound);
}

/* ------------------------------------------------------------------ streaming */

static ma_device    g_stream_device;
static ma_pcm_rb    g_stream_rb;
static int          g_stream_ok = 0;
static ma_uint32    g_stream_channels = 2;
static volatile ma_uint32 g_stream_clear = 0;      /* set by host, honoured and reset by callback */
static volatile ma_uint32 g_stream_underruns = 0;

static void stream_callback(ma_device *device, void *output, const void *input, ma_uint32 frame_count)
{
    ma_uint32 done = 0;
    ma_int16 *out = (ma_int16 *)output;
    (void)device; (void)input;

    if (ma_atomic_load_32(&g_stream_clear)) {
        ma_uint32 queued = ma_pcm_rb_available_read(&g_stream_rb);
        ma_pcm_rb_seek_read(&g_stream_rb, queued);
        ma_atomic_exchange_32(&g_stream_clear, 0);
    }

    while (done < frame_count) {
        ma_uint32 chunk = frame_count - done;
        void *data;
        if (ma_pcm_rb_acquire_read(&g_stream_rb, &chunk, &data) != MA_SUCCESS || chunk == 0) break;
        MA_COPY_MEMORY(out + done * g_stream_channels, data, chunk * g_stream_channels * sizeof(ma_int16));
        ma_pcm_rb_commit_read(&g_stream_rb, chunk);
        done += chunk;
    }
    if (done < frame_count) {
        MA_ZERO_MEMORY(out + done * g_stream_channels, (frame_count - done) * g_stream_channels * sizeof(ma_int16));
        ma_atomic_fetch_add_32(&g_stream_underruns, 1);
    }
}

EXPORT void erbe_audio_stream_close(void)
{
    if (!g_stream_ok) return;
    ma_device_uninit(&g_stream_device);   /* stops the callback before the buffer goes away */
    ma_pcm_rb_uninit(&g_stream_rb);
    g_stream_ok = 0;
}

EXPORT int erbe_audio_stream_open(int sample_rate, int channels, int buffer_frames)
{
    ma_device_config config;
    erbe_audio_stream_close();
    if (sample_rate <= 0 || channels < 1 || channels > 2 || buffer_frames <= 0) return 4;
    g_stream_channels = (ma_uint32)channels;
    g_stream_clear = 0;
    g_stream_underruns = 0;
    if (ma_pcm_rb_init(ma_format_s16, g_stream_channels, (ma_uint32)buffer_frames, NULL, NULL, &g_stream_rb) != MA_SUCCESS)
        return 5;

    config = ma_device_config_init(ma_device_type_playback);
    config.playback.format   = ma_format_s16;
    config.playback.channels = g_stream_channels;
    config.sampleRate        = (ma_uint32)sample_rate;
    config.dataCallback      = stream_callback;
    if (ma_device_init(NULL, &config, &g_stream_device) != MA_SUCCESS) {
        ma_pcm_rb_uninit(&g_stream_rb);
        return 1;
    }
    g_stream_ok = 1;
    if (ma_device_start(&g_stream_device) != MA_SUCCESS) { erbe_audio_stream_close(); return 3; }
    return 0;
}

EXPORT int erbe_audio_stream_writable(void)
{
    if (!g_stream_ok || ma_atomic_load_32(&g_stream_clear)) return 0;
    return (int)ma_pcm_rb_available_write(&g_stream_rb);
}

EXPORT int erbe_audio_stream_write(const short *frames, int frame_count)
{
    int written = 0;
    if (!g_stream_ok || frames == NULL || frame_count <= 0 || ma_atomic_load_32(&g_stream_clear)) return 0;
    while (written < frame_count) {
        ma_uint32 chunk = (ma_uint32)(frame_count - written);
        void *data;
        if (ma_pcm_rb_acquire_write(&g_stream_rb, &chunk, &data) != MA_SUCCESS || chunk == 0) break;
        MA_COPY_MEMORY(data, frames + (size_t)written * g_stream_channels, chunk * g_stream_channels * sizeof(ma_int16));
        ma_pcm_rb_commit_write(&g_stream_rb, chunk);
        written += (int)chunk;
    }
    return written;
}

EXPORT void erbe_audio_stream_clear(void)
{
    if (g_stream_ok) ma_atomic_exchange_32(&g_stream_clear, 1);
}

EXPORT int erbe_audio_stream_underruns(void)
{
    return (int)ma_atomic_load_32(&g_stream_underruns);
}
