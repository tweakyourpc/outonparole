#include "real_sky.h"

#include <math.h>

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif
#define DEG (M_PI / 180.0)

static double g_lat, g_lon;
static long long g_midnight;
static int g_enabled;
static float g_altitude;
static float g_dir[3] = { 0.5f, 0.6f, 0.4f };
static RealMoon g_moon;
static float g_stars[REAL_SKY_MAX_STARS * 4];

/* J2000 RA hours, declination degrees, magnitude; Vertex City's named-star catalog. */
static const double catalog[REAL_SKY_MAX_STARS][3] = {
    {18.6156,38.78,.03},{2.5297,89.26,1.97},{5.2423,-8.20,.18},{5.9195,7.41,.50},
    {6.7525,-16.72,-1.46},{14.2610,19.18,.05},{6.3992,-52.70,-.72},{19.8463,8.87,.77},
    {7.6550,5.22,.34},{4.5987,16.51,.85},{12.4433,-63.10,1.25},{13.4200,-11.16,.98},
    {5.2782,45.998,.08},{16.4901,-26.43,1.06},{7.7553,28.03,1.14},{7.5766,31.888,1.58},
    {20.6905,45.28,1.25},{10.1395,11.967,1.40},{22.9608,-29.62,1.16},{1.6285,-57.24,.45},
    {14.6600,-60.83,-.01},{5.4189,6.35,1.64},{5.6036,-1.20,1.69},{5.6793,-1.943,1.77},
    {5.5334,-.299,2.25},{11.0621,61.751,1.79},{13.7923,49.313,1.86},{12.9005,55.960,1.77},
    {13.3987,54.925,2.04},{3.1361,40.956,2.12},{3.4054,49.861,1.79},{.1398,29.091,2.06},
    {2.1195,23.462,2.00},{11.8177,14.572,2.14},{9.4598,-8.659,1.98},{13.0362,10.959,2.83},
};

static double wrap360(double v)
{
    v = fmod(v, 360.0);
    return v < 0.0 ? v + 360.0 : v;
}

double real_sky_julian_day(long long unix_seconds)
{
    return unix_seconds / 86400.0 + 2440587.5;
}

RealSun real_sky_equatorial(double jd, double latitude, double longitude, double ra_hours, double dec_degrees)
{
    double sidereal = wrap360(280.46061837 + 360.98564736629 * (jd - 2451545.0));
    double h = (sidereal + longitude - ra_hours * 15) * DEG;
    double lat = latitude * DEG, dec = dec_degrees * DEG;
    double alt = asin(fmax(-1, fmin(1, sin(dec) * sin(lat) + cos(dec) * cos(lat) * cos(h))));
    double az = atan2(-sin(h), tan(dec) * cos(lat) - sin(lat) * cos(h));
    RealSun p = { .julian_day = jd, .altitude_deg = alt / DEG, .azimuth_deg = wrap360(az / DEG) };
    p.dir[0] = (float)(cos(alt) * sin(az)); p.dir[1] = (float)sin(alt); p.dir[2] = (float)(cos(alt) * cos(az));
    return p;
}

static double sind(double x) { return sin(x * DEG); }

RealMoon real_sky_moon(double jd, double latitude, double longitude)
{
    /* Schlyter orbital elements and principal lunar perturbations, as in Vertex City. */
    double d = jd - 2451543.5;
    double N = wrap360(125.1228 - .0529538083 * d), w = wrap360(318.0634 + .1643573223 * d);
    double M = wrap360(115.3654 + 13.0649929509 * d), e = .0549;
    double E = M * DEG;
    for (int k = 0; k < 10; k++) E -= (E - e * sin(E) - M * DEG) / (1 - e * cos(E));
    double xv = 60.2666 * (cos(E) - e), yv = 60.2666 * sqrt(1 - e * e) * sin(E);
    double v = atan2(yv, xv) + w * DEG, r = hypot(xv, yv), ci = cos(5.1454 * DEG);
    double x = r * (cos(N * DEG) * cos(v) - sin(N * DEG) * sin(v) * ci);
    double y = r * (sin(N * DEG) * cos(v) + cos(N * DEG) * sin(v) * ci);
    double z = r * sin(v) * sin(5.1454 * DEG);
    double lon = atan2(y, x) / DEG, lat = atan2(z, hypot(x, y)) / DEG;
    double Ms = wrap360(356.0470 + .9856002585 * d), ws = wrap360(282.9404 + .0000470935 * d);
    double Es = Ms * DEG, se = .016709 - .000000001151 * d;
    for (int k = 0; k < 6; k++) Es -= (Es - se * sin(Es) - Ms * DEG) / (1 - se * cos(Es));
    double sunlon = atan2(sqrt(1 - se * se) * sin(Es), cos(Es) - se) / DEG + ws;
    double Lm = N + w + M, D = Lm - ws - Ms, F = Lm - N;
    lon += -1.274 * sind(M - 2*D) + .658 * sind(2*D) - .186 * sind(Ms)
         - .059 * sind(2*M - 2*D) - .057 * sind(M - 2*D + Ms) + .053 * sind(M + 2*D)
         + .046 * sind(2*D - Ms) + .041 * sind(M - Ms) - .035 * sind(D) - .031 * sind(M + Ms)
         - .015 * sind(2*F - 2*D) + .011 * sind(M - 4*D);
    lat += -.173 * sind(F - 2*D) - .055 * sind(M - F - 2*D) - .046 * sind(M + F - 2*D)
         + .033 * sind(F + 2*D) + .017 * sind(2*M + F);
    r += -.58 * cos((M - 2*D) * DEG) - .46 * cos(2*D * DEG);
    double ob = (23.4393 - .0000003563 * d) * DEG;
    x = cos(lat * DEG) * cos(lon * DEG); y = cos(lat * DEG) * sin(lon * DEG); z = sin(lat * DEG);
    double ye = y * cos(ob) - z * sin(ob), ze = y * sin(ob) + z * cos(ob);
    RealMoon moon = { .position = real_sky_equatorial(jd, latitude, longitude, atan2(ye, x) / DEG / 15, atan2(ze, hypot(x, ye)) / DEG),
                      .illuminated = (1 - cos((lon - sunlon) * DEG) * cos(lat * DEG)) / 2, .distance_earth = r };
    double alt = moon.position.altitude_deg * DEG;
    alt -= asin(1 / r) * cos(alt);
    double az = moon.position.azimuth_deg * DEG;
    moon.position.altitude_deg = alt / DEG;
    moon.position.dir[0] = (float)(cos(alt) * sin(az)); moon.position.dir[1] = (float)sin(alt); moon.position.dir[2] = (float)(cos(alt) * cos(az));
    return moon;
}

RealSun real_sky_sun(double jd, double lat_deg, double lon_deg)
{
    double n = jd - 2451545.0;
    double mean_long = wrap360(280.460 + 0.9856474 * n) * DEG;
    double anomaly = wrap360(357.528 + 0.9856003 * n) * DEG;
    double ecliptic = mean_long + (1.915 * sin(anomaly) + 0.020 * sin(2.0 * anomaly)) * DEG;
    double obliquity = (23.439 - 0.0000004 * n) * DEG;
    double ra = atan2(cos(obliquity) * sin(ecliptic), cos(ecliptic));
    double dec = asin(sin(obliquity) * sin(ecliptic));
    double gmst = wrap360(280.46061837 + 360.98564736629 * n) * DEG;
    double hour = gmst + lon_deg * DEG - ra;
    double lat = lat_deg * DEG;

    double sin_alt = sin(lat) * sin(dec) + cos(lat) * cos(dec) * cos(hour);
    double altitude = asin(fmax(-1.0, fmin(1.0, sin_alt)));
    double az = atan2(sin(hour), cos(hour) * sin(lat) - tan(dec) * cos(lat)) + M_PI;
    az = fmod(az + 2.0 * M_PI, 2.0 * M_PI);

    RealSun sun = {0};
    sun.julian_day = jd;
    sun.altitude_deg = altitude / DEG;
    sun.azimuth_deg = az / DEG;
    double horizontal = cos(altitude);
    sun.dir[0] = (float)(horizontal * sin(az));
    sun.dir[1] = (float)sin(altitude);
    sun.dir[2] = (float)(horizontal * cos(az));
    return sun;
}

float real_sky_daylight(double altitude_deg)
{
    if (altitude_deg <= -12.0) return 0.0f;
    if (altitude_deg >= 6.0) return 1.0f;
    return (float)((altitude_deg + 12.0) / 18.0);
}

void real_sky_configure(double latitude_deg, double longitude_deg, long long local_midnight_unix)
{
    g_lat = latitude_deg;
    g_lon = longitude_deg;
    g_midnight = local_midnight_unix;
    g_enabled = 1;
}

void real_sky_update(float day_hours)
{
    if (!g_enabled) return;
    double jd = real_sky_julian_day(g_midnight) + (double)day_hours / 24.0;
    RealSun s = real_sky_sun(jd, g_lat, g_lon);
    g_altitude = (float)s.altitude_deg;
    g_dir[0] = s.dir[0];
    g_dir[1] = s.dir[1];
    g_dir[2] = s.dir[2];
    g_moon = real_sky_moon(jd, g_lat, g_lon);
    for (int i = 0; i < REAL_SKY_MAX_STARS; i++) {
        RealSun star = real_sky_equatorial(jd, g_lat, g_lon, catalog[i][0], catalog[i][1]);
        for (int a = 0; a < 3; a++) g_stars[i * 4 + a] = star.dir[a];
        g_stars[i * 4 + 3] = (float)pow(10, -.25 * catalog[i][2]);
    }
}

int real_sky_active(void) { return g_enabled; }

float real_sky_altitude_deg(void) { return g_altitude; }

const float *real_sky_dir(void) { return g_dir; }
const float *real_sky_moon_dir(void) { return g_moon.position.dir; }
float real_sky_moon_light(void) { return (float)g_moon.illuminated; }
const float *real_sky_star_data(void) { return g_stars; }
double real_sky_latitude(void) { return g_lat; }
double real_sky_longitude(void) { return g_lon; }
