/*
 * fall_detector.h - streaming wrist fall detector (Detector2026 in C).
 *
 * Portable C99, no heap, no libc beyond sqrtf/cosf/expf. State is
 * ~100 bytes. Feed one calibrated sample per call at the configured rate.
 *
 * Units: acceleration in g, angular rate in deg/s.
 */
#ifndef FALL_DETECTOR_H
#define FALL_DETECTOR_H

#include <stdint.h>

typedef enum { FD_NONE = 0, FD_FALL = 1, FD_POSSIBLE_FALL = 2 } fd_event_t;

typedef struct {
    float fs_hz;            /* sample rate                                  */
    int   soft_path;        /* 1 = report slow collapses as POSSIBLE_FALL   */
    float ff_g;             /* free-fall threshold                          */
    float impact_g;         /* impact threshold                             */
    float impact_window_s;  /* max time from free fall to impact            */
    float settle_s;         /* ignore this long after the impact            */
    float eval_s;           /* then look for stillness this long            */
    float angle_deg;        /* min tilt vs. pre-event gravity (hard path)   */
    float still_std_g;      /* max std-dev of |a| to count as still         */
    float still_gyro_dps;   /* max mean |w| to count as still               */
    float soft_angle_deg;   /* min tilt for the soft path                   */
    float soft_still_s;     /* stillness required on the soft path          */
} fd_config_t;

typedef struct {
    fd_config_t c;
    /* derived */
    int32_t n_window, n_settle, n_eval, n_soft, n_prime;
    float cos_angle, cos_soft, a_ref, a_fast;
    /* state */
    float ref[3], fast[3], frozen[3];
    int32_t state, count, primed;
    float s_m, s_m2, s_g, s_v[3];
    int32_t s_n;
} fd_t;

void       fd_default_config(fd_config_t *c, float fs_hz);
void       fd_init(fd_t *d, const fd_config_t *c);
fd_event_t fd_step(fd_t *d, const float acc_g[3], const float gyro_dps[3]);

#endif
