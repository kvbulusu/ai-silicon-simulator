/*
 * fall_detector.c - see fall_detector.h. Mirrors detectors.Detector2026.
 */
#include "fall_detector.h"
#include <math.h>
#include <string.h>

enum { S_IDLE, S_FREEFALL, S_SETTLE, S_EVAL, S_SOFT_EVAL };

#define DEG2RAD 0.017453292519943295f

static float norm3(const float v[3])
{
    return sqrtf(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]);
}

static float cos_between(const float a[3], const float b[3])
{
    float d = a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
    float n = norm3(a) * norm3(b);
    return d / (n > 1e-9f ? n : 1e-9f);
}

void fd_default_config(fd_config_t *c, float fs_hz)
{
    c->fs_hz = fs_hz;
    c->soft_path = 1;
    c->ff_g = 0.6f;
    c->impact_g = 2.0f;
    c->impact_window_s = 0.6f;
    c->settle_s = 1.0f;
    c->eval_s = 1.5f;
    c->angle_deg = 45.0f;
    c->still_std_g = 0.10f;
    c->still_gyro_dps = 20.0f;
    c->soft_angle_deg = 55.0f;
    c->soft_still_s = 2.0f;
}

static void reset_stats(fd_t *d)
{
    d->s_m = d->s_m2 = d->s_g = 0.0f;
    d->s_v[0] = d->s_v[1] = d->s_v[2] = 0.0f;
    d->s_n = 0;
}

void fd_init(fd_t *d, const fd_config_t *c)
{
    memset(d, 0, sizeof(*d));
    d->c = *c;
    d->n_window = (int32_t)(c->impact_window_s * c->fs_hz);
    d->n_settle = (int32_t)(c->settle_s * c->fs_hz);
    d->n_eval = (int32_t)(c->eval_s * c->fs_hz);
    d->n_soft = (int32_t)(c->soft_still_s * c->fs_hz);
    d->n_prime = (int32_t)(2.0f * c->fs_hz);
    d->cos_angle = cosf(c->angle_deg * DEG2RAD);
    d->cos_soft = cosf(c->soft_angle_deg * DEG2RAD);
    d->a_ref = 1.0f - expf(-1.0f / (10.0f * c->fs_hz));
    d->a_fast = 1.0f - expf(-1.0f / (0.2f * c->fs_hz));
    d->ref[2] = d->fast[2] = d->frozen[2] = 1.0f;
    d->state = S_IDLE;
}

static int still_and_tilted(const fd_t *d, float cos_thr)
{
    float n = (float)d->s_n;
    float mean = d->s_m / n;
    float var = d->s_m2 / n - mean * mean;
    float v[3] = { d->s_v[0] / n, d->s_v[1] / n, d->s_v[2] / n };
    int still;
    if (var < 0.0f)
        var = 0.0f;
    still = sqrtf(var) < d->c.still_std_g && d->s_g / n < d->c.still_gyro_dps;
    return still && cos_between(v, d->frozen) <= cos_thr;
}

static void accumulate(fd_t *d, const float acc[3], float m, float gm)
{
    d->s_m += m;
    d->s_m2 += m * m;
    d->s_g += gm;
    d->s_v[0] += acc[0];
    d->s_v[1] += acc[1];
    d->s_v[2] += acc[2];
    d->s_n++;
}

static void rearm(fd_t *d)
{
    memcpy(d->ref, d->fast, sizeof(d->ref));
    d->state = S_IDLE;
    d->count = 0;
}

fd_event_t fd_step(fd_t *d, const float acc[3], const float gyro[3])
{
    float m = norm3(acc);
    float gm = norm3(gyro);
    int i;

    for (i = 0; i < 3; i++)
        d->fast[i] += d->a_fast * (acc[i] - d->fast[i]);

    if (d->state == S_IDLE) {
        for (i = 0; i < 3; i++)
            d->ref[i] += d->a_ref * (acc[i] - d->ref[i]);
        if (d->primed < d->n_prime) {
            d->primed++;
            return FD_NONE;
        }
        if (m < d->c.ff_g) {
            memcpy(d->frozen, d->ref, sizeof(d->frozen));
            d->state = S_FREEFALL;
            d->count = 0;
        } else if (d->c.soft_path && cos_between(d->fast, d->ref) <= d->cos_soft) {
            memcpy(d->frozen, d->ref, sizeof(d->frozen));
            d->state = S_SOFT_EVAL;
            d->count = 0;
            reset_stats(d);
        }
        return FD_NONE;
    }

    d->count++;
    switch (d->state) {
    case S_FREEFALL:
        if (m > d->c.impact_g) {
            d->state = S_SETTLE;
            d->count = 0;
        } else if (d->count >= d->n_window) {
            d->state = S_IDLE;
        }
        return FD_NONE;

    case S_SETTLE:
        if (d->count >= d->n_settle) {
            d->state = S_EVAL;
            d->count = 0;
            reset_stats(d);
        }
        return FD_NONE;

    case S_EVAL:
        accumulate(d, acc, m, gm);
        if (d->count >= d->n_eval) {
            int hit = still_and_tilted(d, d->cos_angle);
            rearm(d);
            return hit ? FD_FALL : FD_NONE;
        }
        return FD_NONE;

    case S_SOFT_EVAL:
        if (d->count <= d->n_settle)
            return FD_NONE;
        accumulate(d, acc, m, gm);
        if (d->count >= d->n_settle + d->n_soft) {
            int hit = still_and_tilted(d, d->cos_soft);
            rearm(d);
            return hit ? FD_POSSIBLE_FALL : FD_NONE;
        }
        return FD_NONE;
    }
    return FD_NONE;
}
