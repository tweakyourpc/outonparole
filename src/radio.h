#ifndef RADIO_H
#define RADIO_H

#include <stdbool.h>

/* Local internet radio. The picker writes nearby stations (Radio Browser) to a
   tab-separated file: name, distance in km, stream URL. The game only touches
   the network after the player tunes in, by running ffmpeg on that URL. */
void radio_load(const char *path);
void radio_next(void);                  /* Tab: off -> station 1 .. N -> off */
void radio_tick(bool in_car, bool ducked);
void radio_mix(float *dry, int frames);  /* called by the mixer on the main thread */
void radio_stop(void);

#endif
