#ifndef ENVIRONMENT_H
#define ENVIRONMENT_H

enum { WX_CLEAR, WX_OVERCAST, WX_RAIN, WX_FOG, WX_TORNADO, WX_COUNT };
extern float day_hours;
extern float env_cloud, env_rain, env_fog, env_wetness;
extern float env_clock_rate;
extern int env_day;

void env_init(void);
int env_weather(void);
const char *env_weather_name(void);
int env_set_weather(const char *name, int immediate);
void env_cycle_weather(void);
void env_set_hour(float hour);
void env_shift_hours(double hours);
void env_cycle_clock(void);
void env_tick(float dt);
float env_tire_grip(void);

#endif
