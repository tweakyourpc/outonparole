#include "tv.h"
#include <stdio.h>
#include <string.h>

float tv_gain;

#ifdef _WIN32

bool tv_play(const char *url, float start_s) { (void)url; (void)start_s; return false; }
void tv_stop(void) {}
bool tv_active(void) { return false; }
bool tv_ended(void) { return false; }
unsigned tv_texture(void) { return 0; }
float tv_position(void) { return 0; }
void tv_update(void) {}
void tv_mix(float *dry, int frames) { (void)dry; (void)frames; }

#else

#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <signal.h>
#include <stdatomic.h>
#include <stdlib.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>
#ifdef __linux__
#include <sys/prctl.h>
#endif

#define FPS 30
#define FRAME (TV_W * TV_H * 4)
#define RING (1u << 18)
#define VQ 48                            // 1.6 s of pictures waiting for the sound to catch up

/* Sync: ffmpeg hands over picture and sound as they are decoded, but the sound then sits in the ring
   and the mixer before anyone hears it. Pictures wait in a queue and the one on screen is the one
   whose time the sound has reached (counted in samples mixed). Without sound, the clock is used. */
static unsigned char frames[VQ][FRAME];
static atomic_uint written, shown_n;     // frames decoded; frames the screen has moved past
static atomic_uint nframes;              // frames shown so far (for tv_position)
static atomic_ullong mixed;              // sound frames handed to the speakers
static int shown = -1;
static double t_first, last_change;
static unsigned long long last_mixed;
static int16_t ring[RING * 2];
static atomic_uint ring_w, ring_r;
static atomic_bool v_done, a_done;
static pthread_t v_thread, a_thread;
static bool running, buffering, paused;
static char tv_url[512];
static pid_t child = -1;
static int v_fd = -1, a_fd = -1;
static float start_at, gain;
static Texture2D tex;

static void *video_reader(void *arg)
{
    (void)arg;
    for (;;) {
        unsigned w = atomic_load(&written);
        /* the queue is full: the screen is behind (the sound is buffering); wait for it */
        while (w - atomic_load(&shown_n) >= VQ - 1 && running) usleep(2000);
        if (!running) break;
        unsigned char *f = frames[w % VQ];
        size_t have = 0;
        while (have < FRAME) {
            ssize_t n = read(v_fd, f + have, FRAME - have);
            if (n <= 0) goto done;
            have += (size_t)n;
        }
        atomic_store(&written, w + 1);
    }
done:
    atomic_store(&v_done, true);
    return NULL;
}

static void *audio_reader(void *arg)
{
    (void)arg;
    int16_t buf[4096];
    size_t have = 0;
    for (;;) {
        ssize_t n = read(a_fd, (char *)buf + have, sizeof buf - have);
        if (n <= 0) break;
        have += (size_t)n;
        size_t fr = have / 4;
        unsigned w = atomic_load_explicit(&ring_w, memory_order_relaxed);
        for (size_t i = 0; i < fr; i++) {
            /* nobody is pulling the sound (no sound device): drop it, so the picture keeps going */
            if (w - atomic_load_explicit(&ring_r, memory_order_acquire) >= RING) break;
            ring[(w & (RING - 1)) * 2] = buf[i * 2];
            ring[(w & (RING - 1)) * 2 + 1] = buf[i * 2 + 1];
            w++;
            atomic_store_explicit(&ring_w, w, memory_order_release);
        }
        memmove(buf, (char *)buf + fr * 4, have - fr * 4);
        have -= fr * 4;
    }
    atomic_store(&a_done, true);
    return NULL;
}

void tv_stop(void)
{
    bool was = running;
    running = false;
    pid_t c = child;
    child = -1;
    if (c > 0) { kill(c, SIGCONT); kill(c, SIGTERM); kill(c, SIGKILL); }   // writer dies -> pipes close; can't block shutdown
    /* Unblock any read() in a reader thread, join, then close (no close-while-reading), then reap.
       Nothing here may block the game on a slow or dead stream. */
    int vf = v_fd, af = a_fd;
    if (was) {
        pthread_cancel(v_thread); pthread_join(v_thread, NULL);
        pthread_cancel(a_thread); pthread_join(a_thread, NULL);
    }
    if (vf >= 0) close(vf);
    if (af >= 0) close(af);
    v_fd = -1;
    a_fd = -1;
    if (c > 0) { int st; while (waitpid(c, &st, 0) < 0 && errno == EINTR) {} }
    paused = false;
    atomic_store(&ring_w, 0);
    atomic_store(&ring_r, 0);
    atomic_store(&written, 0);
    atomic_store(&shown_n, 0);
    shown = -1;
}

/* pause/resume without tearing down the stream: stop the writer, freeze picture+sound */
bool tv_paused(void) { return paused; }

void tv_pause(bool on)
{
    if (!running || paused == on) return;
    paused = on;
    if (child > 0) kill(child, on ? SIGSTOP : SIGCONT);
}

void tv_toggle_pause(void) { tv_pause(!paused); }

/* fast-forward (+) / rewind (-): re-open the same stream at the new offset */
void tv_seek(float delta_s)
{
    if (!running || !tv_url[0]) return;
    float pos = tv_position() + delta_s;
    if (pos < 0) pos = 0;
    bool was_paused = paused;
    char url[512];
    snprintf(url, sizeof url, "%s", tv_url);                    // survive tv_stop()/tv_play resetting tv_url
    tv_stop();
    if (!tv_play(url, pos)) return;
    if (was_paused) tv_pause(true);
}

static bool stop_registered;

bool tv_play(const char *url, float start_s)
{
    char urlbuf[512];
    snprintf(urlbuf, sizeof urlbuf, "%s", url ? url : "");   // copy first: caller may pass our own tv_url
    tv_stop();
    snprintf(tv_url, sizeof tv_url, "%s", urlbuf);
    paused = false;
    if (!stop_registered) { atexit(tv_stop); stop_registered = true; }
    int vp[2], ap[2];
    if (pipe(vp) != 0) return false;
    if (pipe(ap) != 0) { close(vp[0]); close(vp[1]); return false; }
    char ss[32], scale[160];
    snprintf(ss, sizeof ss, "%.2f", start_s > 0 ? start_s : 0);
    snprintf(scale, sizeof scale, "scale=%d:%d:force_original_aspect_ratio=decrease,pad=%d:%d:(ow-iw)/2:(oh-ih)/2,fps=%d",
             TV_W, TV_H, TV_W, TV_H, FPS);
    pid_t pid = fork();
    if (pid < 0) { close(vp[0]); close(vp[1]); close(ap[0]); close(ap[1]); return false; }
    if (pid == 0) {
#ifdef __linux__
        prctl(PR_SET_PDEATHSIG, SIGTERM);
#endif
        dup2(ap[1], 1);
        dup2(vp[1], 3);
        int null = open("/dev/null", O_RDWR);
        if (null >= 0) { dup2(null, 0); dup2(null, 2); }
        for (int fd = 4; fd < 64; fd++) close(fd);
        execlp("ffmpeg", "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-re", "-ss", ss, "-i", urlbuf,
               "-map", "0:v:0?", "-vf", scale, "-f", "rawvideo", "-pix_fmt", "rgba", "pipe:3",
               "-map", "0:a:0?", "-ac", "2", "-ar", "44100", "-f", "s16le", "pipe:1", (char *)NULL);
        _exit(127);
    }
    close(vp[1]);
    close(ap[1]);
    child = pid;
    v_fd = vp[0];
    a_fd = ap[0];
    start_at = start_s;
    atomic_store(&nframes, 0);
    atomic_store(&written, 0);
    atomic_store(&shown_n, 0);
    atomic_store(&mixed, 0);
    shown = -1;
    t_first = last_change = GetTime();
    last_mixed = 0;
    atomic_store(&v_done, false);
    atomic_store(&a_done, false);
    buffering = true;
    running = true;
    if (pthread_create(&v_thread, NULL, video_reader, NULL) != 0) { running = false; tv_stop(); return false; }
    if (pthread_create(&a_thread, NULL, audio_reader, NULL) != 0) {
        running = false;
        kill(child, SIGTERM);
        pthread_join(v_thread, NULL);
        tv_stop();
        return false;
    }
    return true;
}

bool tv_active(void) { return running && !(atomic_load(&v_done) && atomic_load(&a_done)); }
bool tv_ended(void)   // decoding finished and the last queued picture has been shown
{
    return running && atomic_load(&v_done) && atomic_load(&a_done) && shown >= (int)atomic_load(&written) - 1;
}
float tv_position(void) { return start_at + atomic_load(&nframes) / (float)FPS; }

unsigned tv_texture(void) { return shown >= 0 ? tex.id : 0; }

void tv_update(void)
{
    if (!running || paused) return;
    unsigned w = atomic_load(&written);
    if (!w) return;
    double now = GetTime();
    unsigned long long m = atomic_load(&mixed);
    if (m != last_mixed) { last_mixed = m; last_change = now; }
    /* where the programme is: the sound that has been played, or the clock when there is no sound
       (a silent video, or no sound device) */
    bool sound = m > 0 && now - last_change < 0.5;
    double clock = sound ? m / 44100.0 - 0.06 : now - t_first;
    int want = (int)(clock * FPS);
    if (want < 0) want = 0;
    int last = (int)w - 1;
    if (want > last) want = last;
    if (m == 0 && !atomic_load(&a_done) && now - t_first < 3.0) want = 0;   // hold the first picture until the sound starts
    if (want <= shown) return;
    if (!tex.id) {
        Image im = GenImageColor(TV_W, TV_H, BLACK);
        tex = LoadTextureFromImage(im);
        UnloadImage(im);
        SetTextureFilter(tex, TEXTURE_FILTER_BILINEAR);
    }
    UpdateTexture(tex, frames[want % VQ]);
    shown = want;
    atomic_store(&shown_n, (unsigned)want);
    atomic_store(&nframes, (unsigned)want + 1);
}

void tv_mix(float *dry, int frames_n)
{
    if (paused) return;
    if (!running && gain < 0.001f) return;
    unsigned w = atomic_load_explicit(&ring_w, memory_order_acquire);
    unsigned r = atomic_load_explicit(&ring_r, memory_order_relaxed);
    if (buffering) {
        if (w - r < 22050u && !atomic_load(&a_done)) return;
        buffering = false;
    }
    float target = running ? tv_gain : 0;
    for (int i = 0; i < frames_n; i++) {
        gain += (target - gain) * 0.0008f;
        if (r == w) { if (!atomic_load(&a_done)) buffering = true; break; }
        dry[i * 2] += ring[(r & (RING - 1)) * 2] * (gain / 32768.0f);
        dry[i * 2 + 1] += ring[(r & (RING - 1)) * 2 + 1] * (gain / 32768.0f);
        r++;
    }
    atomic_fetch_add(&mixed, r - atomic_load_explicit(&ring_r, memory_order_relaxed));
    atomic_store_explicit(&ring_r, r, memory_order_release);
}

#endif
