#include <math.h>
#include <stdio.h>

#include "real_sky.h"

static int near(double a, double b, double tol)
{
    return fabs(a - b) <= tol;
}

int main(void)
{
    /* 2026-11-26T17:00Z (noon EST), lower Manhattan: sun is south and low. */
    RealSun noon = real_sky_sun(real_sky_julian_day(1795712400LL), 40.70544, -74.00142);
    if (!near(noon.altitude_deg, 24.0, 8.0)) {
        fprintf(stderr, "bad noon altitude: %.3f\n", noon.altitude_deg);
        return 1;
    }
    if (!near(noon.azimuth_deg, 180.0, 30.0)) {
        fprintf(stderr, "bad noon azimuth: %.3f\n", noon.azimuth_deg);
        return 1;
    }
    if (real_sky_daylight(noon.altitude_deg) < 0.99f) {
        fprintf(stderr, "noon is not daylight\n");
        return 1;
    }

    RealSun night = real_sky_sun(real_sky_julian_day(1795669200LL), 40.70544, -74.00142);
    if (night.altitude_deg > -10.0 || real_sky_daylight(night.altitude_deg) > 0.01f) {
        fprintf(stderr, "bad night altitude: %.3f\n", night.altitude_deg);
        return 1;
    }

    double eclipse = real_sky_julian_day(1712599200LL); /* 2024-04-08 18:00 UTC */
    RealMoon new_moon = real_sky_moon(eclipse, 40.7, -74);
    if (new_moon.illuminated > 0.01 || new_moon.distance_earth < 55 || new_moon.distance_earth > 65) return 5;
    RealMoon full_moon = real_sky_moon(real_sky_julian_day(1711350000LL), 40.7, -74); /* 2024-03-25 07 UTC */
    if (full_moon.illuminated < 0.99) return 6;
    for (int hour = 0; hour < 24; hour++) {
        RealSun polaris = real_sky_equatorial(eclipse + hour / 24.0, 40.7, -74, 2.5297, 89.26);
        if (!near(polaris.altitude_deg, 40.7, 0.8)) return 7;
        double norm = 0;
        for (int a = 0; a < 3; a++) norm += polaris.dir[a] * polaris.dir[a];
        if (!near(norm, 1, 0.00001)) return 8;
    }
    RealSun north = real_sky_equatorial(eclipse, 40.7, -74, 2.5297, 89.26);
    RealSun south = real_sky_equatorial(eclipse, -33.8, 151.2, 2.5297, 89.26);
    if (north.altitude_deg < 39 || south.altitude_deg > -33) return 9;
    real_sky_configure(40.7, -74, 1712599200LL);
    real_sky_update(0);
    if (real_sky_moon_light() > 0.01) return 10;
    const float *stars = real_sky_star_data();
    for (int i = 0; i < REAL_SKY_MAX_STARS; i++) if (stars[i * 4 + 3] <= 0) return 11;
    puts("real-sky-ok: site-dependent sun, lunar phases/distance, Polaris and named stars");
    return 0;
}
