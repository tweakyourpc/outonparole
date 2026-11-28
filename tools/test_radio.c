/* Radio pipeline check without the game: gcc -Isrc -Iraw/raylib/src tools/test_radio.c src/radio.c -lpthread -lm
   then ./a.out STATIONS.tsv [skip]. Plays nothing aloud; prints the mixed RMS after 8 s. */
#include "radio.h"
#include <math.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
bool audio_offline;
void hud_msg(const char *t, float s) { (void)s; printf("hud: %s\n", t); fflush(stdout); }
int main(int argc, char **argv) {
    radio_load(argv[1]);
    int skip = argc > 2 ? atoi(argv[2]) : 0;
    for (int i = 0; i <= skip; i++) radio_next();
    double sum = 0; long n = 0; float buf[64 * 2];
    for (int t = 0; t < 8 * 44100 / 64; t++) {          /* 8 s of mixer blocks at real time */
        radio_tick(true, false);
        for (int i = 0; i < 128; i++) buf[i] = 0;
        radio_mix(buf, 64);
        for (int i = 0; i < 128; i++) { sum += buf[i] * buf[i]; n++; }
        usleep(1451);
    }
    printf("rms %.4f over %ld samples\n", sqrt(sum / n), n);
    radio_next();   /* next station, then stop */
    radio_stop();
    printf("stopped\n");
    return 0;
}
