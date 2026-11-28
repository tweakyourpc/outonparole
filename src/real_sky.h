#ifndef REAL_SKY_H
#define REAL_SKY_H

typedef struct {
    double julian_day;
    double altitude_deg;
    double azimuth_deg;
    float dir[3]; /* unit vector: x east, y up, z north */
} RealSun;
typedef struct { RealSun position; double illuminated, distance_earth; } RealMoon;
#define REAL_SKY_MAX_STARS 36
RealSun real_sky_equatorial(double jd, double latitude, double longitude, double ra_hours, double dec_degrees);
RealMoon real_sky_moon(double jd, double latitude, double longitude);

/* Low-precision almanac sun position, accurate to about a degree. */
double real_sky_julian_day(long long unix_seconds);
RealSun real_sky_sun(double julian_day, double latitude_deg, double longitude_deg);
float real_sky_daylight(double altitude_deg);

/* Optional globals used by render.c. Configure after loading a real city. */
void real_sky_configure(double latitude_deg, double longitude_deg, long long local_midnight_unix);
void real_sky_update(float day_hours);
int real_sky_active(void);
float real_sky_altitude_deg(void);
const float *real_sky_dir(void);  /* x east, y up, z north */
const float *real_sky_moon_dir(void);
float real_sky_moon_light(void);
const float *real_sky_star_data(void);
double real_sky_latitude(void);
double real_sky_longitude(void);

#endif
