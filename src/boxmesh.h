#ifndef BOXMESH_H
#define BOXMESH_H

#include "game.h"

// models made of coloured boxes (rural.c builds them; home.c uses them for the house's moving parts)
typedef struct { float cx, cy, cz, hx, hy, hz, yaw, roll; unsigned char r, g, b, a; } BoxDef;
typedef struct { BoxDef b[1024]; int n; } BoxList;

Mesh box_mesh(const BoxDef *b, int n);

#endif
