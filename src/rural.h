#ifndef RURAL_H
#define RURAL_H

#include "game.h"

void rural_init(uint32_t seed);
void rural_tick(float dt);
void rural_draw(int pass);
void rural_stats(int *alive, int *cut, int *livestock, int *tractors, int *combines);

#endif
