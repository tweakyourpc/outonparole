#ifndef HOME_H
#define HOME_H

// The player's own house (home.c), built from a private file the launcher compiles out of
// ~/.config/outonparole/home.json (tools/home_config.py). Its lights, fans, blinds, fish tank
// and TV are virtual switches; with the house link on (tools/home_bridge.py) they follow
// Home Assistant and switch it back, and the TV plays from Jellyfin. Nothing about anyone's
// house is compiled in: without --home the game builds its stock farmhouse.

#include "game.h"

typedef struct { char op, part; bool inside; int layer; uint32_t rgb; int side, axis; float v[8]; } HomePrim;   // inside: lit as a room

extern const char *home_path;          // --home FILE
extern const char *home_bridge_path;   // --home-bridge tools/home_bridge.py
extern bool home_panel_open;           // a switch panel has ENTER and NEXT/PREV

bool home_load(void);                  // before world_build; false without a usable file
bool home_active(void);
Vector2 home_lot(void);                // width, depth in m
int  home_prims(const HomePrim **out); // static geometry, lot coordinates (x east, z south, street edge z = 0)
bool home_param(const char *key, float *v, int n);   // P lines: desk, cabinet, spawn, park
void home_place(Vector3 origin);       // world.c: the lot's street-side west corner, in the world
bool home_spawn(Vector3 *p, float *yaw);

void home_init(void);                  // after the world and the assets: meshes, the dog, the house link
void home_tick(const Input *in, float dt);
void home_frame(void);                 // before each drawn frame: lights, glows, the TV picture
void home_draw2d(int w, int h);        // prompts
int  home_menu(int *sel, const char **title, const char **label, const char **value, int max, const char **hint, int *phone);
bool home_seated(Vector3 *seat, float *yaw);      // on the sofa or a chair: ped.c pins him there
void home_stand(void);
bool home_camera(Vector3 *pos, Vector3 *target, float *fov, float dt);   // seated: looking at the TV
void home_phone_toggle(void);                    // N: his phone's home app, anywhere
bool home_script(const char *line);    // script cue "home ...", for tests

#endif
