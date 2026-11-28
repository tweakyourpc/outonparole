#include "radio.h"
#include "game.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MAX_STATIONS 12

typedef struct { char name[48]; char url[512]; float km; } Station;

static Station stations[MAX_STATIONS];
static int nstations, current = -1;
static float gain, target_gain;

void radio_load(const char *path)
{
    FILE *f = fopen(path, "r");
    if (!f) return;
    char line[700];
    while (nstations < MAX_STATIONS && fgets(line, sizeof line, f)) {
        char *name = strtok(line, "\t"), *km = strtok(NULL, "\t"), *url = strtok(NULL, "\t\r\n");
        if (!name || !km || !url || (strncmp(url, "http://", 7) && strncmp(url, "https://", 8))) continue;
        Station *s = &stations[nstations++];
        snprintf(s->name, sizeof s->name, "%s", name);
        snprintf(s->url, sizeof s->url, "%s", url);
        s->km = (float)atof(km);
    }
    fclose(f);
}

#ifdef _WIN32

void radio_next(void) { hud_msg(nstations ? "Radio is not available on this build" : "No local radio stations", 3); }
void radio_tick(bool in_car, bool ducked) { (void)in_car; (void)ducked; }
void radio_mix(float *dry, int frames) { (void)dry; (void)frames; }
void radio_stop(void) {}

#else

#include <fcntl.h>
#include <pthread.h>
#include <signal.h>
#include <stdatomic.h>
#include <stdint.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>
#ifdef __linux__
#include <sys/prctl.h>
#endif

/* Stereo s16 at 44100 Hz from ffmpeg; about 5.9 s of ring, play once 0.5 s is buffered. */
#define RING (1u << 18)
#define PREBUFFER 22050u

static int16_t ring[RING * 2];
static atomic_uint ring_w, ring_r;
static atomic_bool reader_done;
static bool buffering, reader_running;
static pthread_t reader_thread;
static pid_t child = -1;
static int pipe_fd = -1;
static bool reported;

static void *reader(void *arg)
{
    (void)arg;
    int16_t buf[4096];
    size_t have = 0;
    for (;;) {
        ssize_t n = read(pipe_fd, (char *)buf + have, sizeof buf - have);
        if (n <= 0) break;
        have += (size_t)n;
        size_t frames = have / 4;
        unsigned w = atomic_load_explicit(&ring_w, memory_order_relaxed);
        unsigned r = atomic_load_explicit(&ring_r, memory_order_acquire);
        for (size_t i = 0; i < frames; i++) {
            if (w - r >= RING) break;   /* consumer stalled (paused): drop the newest audio */
            ring[(w & (RING - 1)) * 2] = buf[i * 2];
            ring[(w & (RING - 1)) * 2 + 1] = buf[i * 2 + 1];
            w++;
        }
        atomic_store_explicit(&ring_w, w, memory_order_release);
        memmove(buf, (char *)buf + frames * 4, have - frames * 4);
        have -= frames * 4;
    }
    atomic_store(&reader_done, true);
    return NULL;
}

void radio_stop(void)
{
    if (child > 0) kill(child, SIGTERM);
    if (reader_running) { pthread_join(reader_thread, NULL); reader_running = false; }
    if (pipe_fd >= 0) { close(pipe_fd); pipe_fd = -1; }
    if (child > 0) { waitpid(child, NULL, 0); child = -1; }
    atomic_store(&ring_w, 0);
    atomic_store(&ring_r, 0);
}

static bool start(const Station *s)
{
    int fds[2];
    if (pipe(fds) != 0) return false;
    pid_t pid = fork();
    if (pid < 0) { close(fds[0]); close(fds[1]); return false; }
    if (pid == 0) {
#ifdef __linux__
        prctl(PR_SET_PDEATHSIG, SIGTERM);
#endif
        dup2(fds[1], 1);
        int null = open("/dev/null", O_RDWR);
        if (null >= 0) { dup2(null, 0); dup2(null, 2); }
        close(fds[0]);
        close(fds[1]);
        execlp("ffmpeg", "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error",
               "-user_agent", "OutOnParole/1.0", "-reconnect", "1", "-reconnect_streamed", "1",
               "-reconnect_delay_max", "5", "-i", s->url, "-vn", "-ac", "2", "-ar", "44100",
               "-f", "s16le", "pipe:1", (char *)NULL);
        _exit(127);
    }
    close(fds[1]);
    child = pid;
    pipe_fd = fds[0];
    atomic_store(&reader_done, false);
    atomic_store(&ring_w, 0);
    atomic_store(&ring_r, 0);
    buffering = true;
    reported = false;
    if (pthread_create(&reader_thread, NULL, reader, NULL) != 0) { radio_stop(); return false; }
    reader_running = true;
    return true;
}

static bool stop_registered;

void radio_next(void)
{
    if (audio_offline) { hud_msg("Radio is silent in scripted and recorded runs", 3); return; }
    if (!nstations) { hud_msg("No local radio stations for this city", 3); return; }
    if (!stop_registered) { atexit(radio_stop); stop_registered = true; }
    radio_stop();
    current = current + 1 >= nstations ? -1 : current + 1;
    if (current < 0) { hud_msg("Radio off", 2.5f); return; }
    const Station *s = &stations[current];
    char msg[96];
    if (!start(s)) { snprintf(msg, sizeof msg, "Radio: could not start %s", s->name); hud_msg(msg, 3); return; }
    snprintf(msg, sizeof msg, "Radio %d/%d: %s (%.0f km)", current + 1, nstations, s->name, s->km);
    hud_msg(msg, 4);
}

void radio_tick(bool in_car, bool ducked)
{
    /* Full volume in a car; quieter on foot or in the drone; under police dispatch it ducks. */
    target_gain = current < 0 ? 0 : (in_car ? 0.42f : 0.2f) * (ducked ? 0.35f : 1.0f);
    if (current < 0 || reported || !atomic_load(&reader_done) || child <= 0) return;
    unsigned left = atomic_load(&ring_w) - atomic_load(&ring_r);
    if (left > 0) return;    /* let the buffered tail play out */
    int status = 0;
    pid_t got = waitpid(child, &status, WNOHANG);
    if (got == 0) return;   /* pipe closed a moment before the process exited: check next frame */
    bool missing = got == child && WIFEXITED(status) && WEXITSTATUS(status) == 127;
    if (got == child) child = -1;
    reported = true;
    char msg[96];
    if (missing)
        snprintf(msg, sizeof msg, "Radio needs ffmpeg installed to play streams");
    else
        snprintf(msg, sizeof msg, "%s is off the air. Tab for the next station", stations[current].name);
    hud_msg(msg, 4);
}

void radio_mix(float *dry, int frames)
{
    if (current < 0 && gain < 0.001f) return;
    unsigned w = atomic_load_explicit(&ring_w, memory_order_acquire);
    unsigned r = atomic_load_explicit(&ring_r, memory_order_relaxed);
    if (buffering) {
        if (w - r < PREBUFFER && !atomic_load(&reader_done)) return;
        buffering = false;
    }
    for (int i = 0; i < frames; i++) {
        gain += (target_gain - gain) * 0.0008f;
        if (r == w) { if (!atomic_load(&reader_done)) buffering = true; break; }
        dry[i * 2] += ring[(r & (RING - 1)) * 2] * (gain / 32768.0f);
        dry[i * 2 + 1] += ring[(r & (RING - 1)) * 2 + 1] * (gain / 32768.0f);
        r++;
    }
    atomic_store_explicit(&ring_r, r, memory_order_release);
}

#endif
