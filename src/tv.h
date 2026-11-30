#ifndef TV_MODULE_H
#define TV_MODULE_H

// the living-room TV (tv.c): one ffmpeg reads a stream at its own pace, the picture
// goes to a texture and the sound into the mix. Linux and macOS only.

#include "game.h"

#define TV_W 384
#define TV_H 216

bool tv_play(const char *url, float start_s);   // false when ffmpeg cannot be started
void tv_stop(void);
void tv_pause(bool on);          // freeze picture+sound without tearing down the stream
void tv_toggle_pause(void);
bool tv_paused(void);
void tv_seek(float delta_s);     // fast-forward (+) / rewind (-) by re-opening at the new offset
bool tv_active(void);           // a stream is open, maybe still buffering
bool tv_ended(void);            // the stream finished or failed since the last tv_play
unsigned tv_texture(void);      // GL id of the latest picture, 0 before the first frame
float tv_position(void);        // seconds into the programme
void tv_update(void);           // main thread, once per drawn frame
void tv_mix(float *dry, int frames);
extern float tv_gain;           // set by home.c from where Cash is

#endif
