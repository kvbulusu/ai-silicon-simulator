"""Synthetic wrist-IMU traces for the edge fall-detection lab.

These are *not* real falls. They are simple physical caricatures that are
good enough to expose the failure modes discussed in the chapter: sample
rate, sensor full-scale range, threshold units, and the cases a threshold
detector cannot separate (a slow slump, a dropped band).

For real data, use a public wearable fall dataset such as SisFall and
resample to the rates used here.

Output units: accelerometer in g (specific force), gyroscope in deg/s.
Body frame: z points out of the back of the wrist when the arm hangs
relaxed; rotation during a fall is modelled about the y axis.
"""

import numpy as np

FS_NATIVE = 250  # Hz, the MPU-6050 sample rate the 2019 firmware configured

CLASSES = ["walk", "jump", "sit_hard", "lie_down", "fall_forward", "fall_slump",
           "band_dropped"]
# Which classes a fall detector *should* alert on.
IS_FALL = {"walk": False, "jump": False, "sit_hard": False, "lie_down": False,
           "fall_forward": True, "fall_slump": True, "band_dropped": False}


def _bump(t, t0, width, height):
    """Gaussian bump centred at t0 with the given width (s) and height."""
    return height * np.exp(-0.5 * ((t - t0) / width) ** 2)


def _smoothstep(t, t0, t1):
    x = np.clip((t - t0) / max(t1 - t0, 1e-6), 0.0, 1.0)
    return x * x * (3 - 2 * x)


def make_trace(kind, rng, duration=8.0, fs=FS_NATIVE):
    """Return (t, acc[N,3], gyro[N,3]) for one synthetic activity."""
    n = int(duration * fs)
    t = np.arange(n) / fs
    mag = np.ones(n)            # specific-force magnitude, g
    theta = np.zeros(n)         # tilt about y, degrees
    sway = 8.0 * np.sin(2 * np.pi * 0.9 * t + rng.uniform(0, 6.28))  # arm swing
    moving = np.ones(n)         # 1 while the person is moving, 0 when still
    ev = rng.uniform(2.5, 3.5)  # event time, s

    if kind == "walk":
        step_hz = rng.uniform(1.6, 2.1)
        mag += rng.uniform(0.2, 0.35) * np.sin(2 * np.pi * step_hz * t)
    elif kind == "jump":
        mag += 0.2 * np.sin(2 * np.pi * 1.8 * t) * (t < ev)
        air = rng.uniform(0.25, 0.4)
        mag -= (1 - rng.uniform(0.1, 0.25)) * ((t > ev) & (t < ev + air))
        mag += _bump(t, ev + air + 0.03, 0.025, rng.uniform(2.0, 3.0))
    elif kind == "sit_hard":
        mag -= _bump(t, ev, 0.12, rng.uniform(0.25, 0.4))
        mag += _bump(t, ev + 0.3, 0.04, rng.uniform(0.8, 1.3))
        theta += rng.uniform(5, 20) * _smoothstep(t, ev, ev + 0.6)
        moving *= np.where(t > ev + 1.0, 0.3, 1.0)
    elif kind == "lie_down":
        # Deliberately lying down on a bed: same end state as a slump.
        dur = rng.uniform(3.0, 5.0)
        mag -= _bump(t, ev + dur / 2, dur / 4, rng.uniform(0.05, 0.12))
        theta += rng.uniform(70, 90) * _smoothstep(t, ev, ev + dur)
        moving *= (t < ev + dur + 0.5)
    elif kind == "fall_forward":
        mag += 0.25 * np.sin(2 * np.pi * 1.9 * t) * (t < ev)
        ff = rng.uniform(0.3, 0.5)
        mag -= (1 - rng.uniform(0.15, 0.4)) * ((t > ev) & (t < ev + ff))
        mag += _bump(t, ev + ff + 0.04, 0.03, rng.uniform(2.5, 5.0))
        theta += rng.uniform(65, 95) * _smoothstep(t, ev, ev + ff + 0.1)
        moving *= (t < ev + ff + 0.2)
    elif kind == "fall_slump":
        # Syncope or slow collapse: no free fall, no hard impact.
        dur = rng.uniform(1.5, 2.5)
        mag -= _bump(t, ev + dur / 2, dur / 4, rng.uniform(0.15, 0.25))
        mag += _bump(t, ev + dur, 0.08, rng.uniform(0.3, 0.5))
        theta += rng.uniform(60, 90) * _smoothstep(t, ev, ev + dur)
        moving *= (t < ev + dur + 0.2)
    elif kind == "band_dropped":
        # Band slips off a table: true free fall, very hard impact, then rest
        # at an arbitrary orientation. Physically indistinguishable from a
        # fall by an IMU alone.
        mag += 0.02 * rng.standard_normal(n) * (t < ev)
        ff = rng.uniform(0.3, 0.45)
        mag -= 0.98 * ((t > ev) & (t < ev + ff))
        mag += _bump(t, ev + ff + 0.01, 0.01, rng.uniform(5.0, 9.0))
        theta += rng.uniform(60, 180) * _smoothstep(t, ev + ff, ev + ff + 0.05)
        sway *= 0.0
        moving *= (t < ev)
    else:
        raise ValueError(kind)

    theta = theta + sway * moving
    th = np.radians(theta)
    acc = np.stack([mag * np.sin(th), np.zeros(n), mag * np.cos(th)], axis=1)
    acc += 0.02 * rng.standard_normal((n, 3))            # sensor noise
    acc[:, 1] += 0.05 * moving * rng.standard_normal(n)  # lateral jitter

    gyro = np.zeros((n, 3))
    gyro[:, 1] = np.gradient(theta, 1.0 / fs)
    gyro += 1.5 * rng.standard_normal((n, 3))            # gyro noise, dps
    gyro[:, 0] += 15 * moving * np.sin(2 * np.pi * 1.1 * t)
    return t, acc, gyro


def resample(acc, gyro, fs_in, fs_out):
    """Decimate by block-averaging (a crude anti-alias filter)."""
    step = fs_in / fs_out
    idx = (np.arange(int(len(acc) / step)) * step).astype(int)
    k = max(int(step), 1)
    a = np.array([acc[i:i + k].mean(axis=0) for i in idx])
    g = np.array([gyro[i:i + k].mean(axis=0) for i in idx])
    return a, g


def pick(acc, gyro, fs_in, fs_out):
    """Decimate by taking every Nth sample, as a polled loop does."""
    step = fs_in / fs_out
    idx = (np.arange(int(len(acc) / step)) * step).astype(int)
    return acc[idx], gyro[idx]
