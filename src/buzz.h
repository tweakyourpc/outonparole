#ifndef BUZZ_H
#define BUZZ_H

// how sober Cash is (buzz.c): drinks and smoke pick the view and wear off one level at a time

#include "game.h"

enum { BUZZ_SOBER, BUZZ_BUZZED, BUZZ_DRUNK, BUZZ_STONED };   // views NORMAL, PIXEL, ASCII, CYBER
enum { DOSE_BEER, DOSE_WHISKEY, DOSE_JOINT, DOSE_EDIBLE, DOSE_COUNT };

extern int view_pref;          // -1: the view follows the buzz; else a fixed VIEW_*
extern bool buzz_parole;       // random parole checks (off while a script drives the game)
extern bool counter_open;      // at a counter that sells drinks or smoke: NEXT/PREV pick, ENTER buys

bool buzz_take(int dose);      // false when he has had enough
void buzz_reset(void);         // sober (after a respawn)
void buzz_pass(float s);       // let s seconds wear off now (script cue "sober")
int  buzz_level(void);
const char *buzz_label(void);  // "BUZZED", "DRUNK", "HIGH", "SUPER STONED" or ""
float buzz_left(void);         // seconds until the level drops
const char *view_label(void);  // for the hud: "AUTO PIXEL", or the fixed view
void view_cycle(void);         // F6: auto, normal, pixel, ascii, cyber, cinematic
void buzz_tick(const Input *in, float dt);
void buzz_input(Input *in, float dt);                   // on foot: lag and a weave
void buzz_drive(float *steer, float *throttle, float dt); // at the wheel: lag and drift
int  buzz_menu(int *sel, const char **title, const char **name, int *price, int max);   // the open counter, for the hud

#endif
