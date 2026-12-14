"""Fall detectors for the edge fall-detection lab.

Detector2019 is a line-by-line port of fall_detect() from the 2019
Palmnest band firmware (ESP32 + MPU-6050), defects included, so the
chapter can measure what each defect costs. Detector2026 is the
corrected design the chapter builds up to. c/fall_detector.c is a
bit-for-bit port of Detector2026 for the microcontroller.

Every detector takes one sample at a time:
    step(acc_g[3], gyro_dps[3]) -> 0 (nothing), 1 (FALL), 2 (POSSIBLE_FALL)
"""

import math

NONE, FALL, POSSIBLE_FALL = 0, 1, 2


def _norm(v):
    return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])


class Detector2019:
    """Port of the 2019 firmware state machine.

    Defects preserved on purpose (see chapter):
      D1  Accelerometer set to +/-2 g full scale: each axis clips at 2 g.
      D2  Thresholds are compared on int(|a| * 10), so "0.4 g" is really
          0.2 g and "3 g" is really 1.2 g. The comments and code disagree.
      D3  Gyro range set to +/-2000 dps (16.4 LSB/dps) but converted with
          131.07 LSB/dps (the +/-250 dps constant): rates read 8x low.
      D4  The "orientation change" test uses angular *rate* magnitude, not
          an angle.
      D5  A 100 ms vTaskDelay inside the per-sample function: the 250 Hz
          sensor is effectively polled at ~10 Hz. Run this class at 10 Hz
          to reproduce the device.
    """

    ACC_FS_G = 2.0
    GYRO_SCALE_BUG = 16.4 / 131.07   # D3

    def __init__(self, emulate_range_bug=True, emulate_gyro_bug=True):
        self.range_bug = emulate_range_bug
        self.gyro_bug = emulate_gyro_bug
        self.low = self.up = self.orient = False
        self.low_cnt = self.up_cnt = self.orient_cnt = 0

    def step(self, acc, gyro):
        if self.range_bug:
            acc = [max(-self.ACC_FS_G, min(self.ACC_FS_G, a)) for a in acc]
        if self.gyro_bug:
            gyro = [g * self.GYRO_SCALE_BUG for g in gyro]
        acc_mag = int(_norm(acc) * 10)          # D2
        fall = False

        if self.orient:
            self.orient_cnt += 1
            if self.orient_cnt >= 10:
                ang = int(_norm(gyro))          # D4
                if 0 <= ang <= 10:
                    fall = True
                self.orient = False
                self.orient_cnt = 0
        if fall:
            return FALL
        if self.up_cnt >= 6:
            self.up = False
            self.up_cnt = 0
        if self.low_cnt >= 6:
            self.low = False
            self.low_cnt = 0
        if self.up:
            self.up_cnt += 1
            ang = int(_norm(gyro))
            if 30 <= ang <= 400:
                self.orient = True
                self.up = False
                self.up_cnt = 0
        if self.low:
            self.low_cnt += 1
            if acc_mag >= 12:
                self.up = True
                self.low = False
                self.low_cnt = 0
        if acc_mag <= 2 and not self.up:
            self.low = True
        return NONE


class Detector2026:
    """Corrected detector: units in g and seconds, posture by angle.

    Hard path (FALL): free fall -> impact within a window -> settle ->
    body tilted >= angle_deg from the pre-event gravity vector and still.

    Soft path (POSSIBLE_FALL, optional): large tilt from the upright
    reference followed by stillness, with no impact. Catches slow slumps,
    and also fires on someone lying down on purpose; the product must
    confirm with the user ("Are you OK?") before escalating.
    """

    IDLE, FREEFALL, SETTLE, EVAL, SOFT_EVAL = range(5)

    def __init__(self, fs=50.0, soft_path=True,
                 ff_g=0.6, impact_g=2.0, impact_window_s=0.6,
                 settle_s=1.0, eval_s=1.5, angle_deg=45.0,
                 still_std_g=0.10, still_gyro_dps=20.0,
                 soft_angle_deg=55.0, soft_still_s=2.0):
        self.fs = fs
        self.soft = soft_path
        self.ff_g, self.impact_g = ff_g, impact_g
        self.n_window = int(impact_window_s * fs)
        self.n_settle = int(settle_s * fs)
        self.n_eval = int(eval_s * fs)
        self.cos_angle = math.cos(math.radians(angle_deg))
        self.cos_soft = math.cos(math.radians(soft_angle_deg))
        self.still_std, self.still_gyro = still_std_g, still_gyro_dps
        self.n_soft = int(soft_still_s * fs)
        self.a_ref = 1.0 - math.exp(-1.0 / (10.0 * fs))   # 10 s upright reference
        self.a_fast = 1.0 - math.exp(-1.0 / (0.2 * fs))   # 0.2 s posture
        self.ref = [0.0, 0.0, 1.0]
        self.fast = [0.0, 0.0, 1.0]
        self.frozen = [0.0, 0.0, 1.0]
        self.state = self.IDLE
        self.count = 0
        self.primed = 0
        self._reset_stats()

    def _reset_stats(self):
        self.s_m = self.s_m2 = self.s_g = 0.0
        self.s_v = [0.0, 0.0, 0.0]
        self.s_n = 0

    def _accumulate(self, acc, m, gm):
        self.s_m += m
        self.s_m2 += m * m
        self.s_g += gm
        for i in range(3):
            self.s_v[i] += acc[i]
        self.s_n += 1

    def _still_and_tilted(self, cos_thr):
        n = self.s_n
        mean = self.s_m / n
        var = max(self.s_m2 / n - mean * mean, 0.0)
        still = math.sqrt(var) < self.still_std and self.s_g / n < self.still_gyro
        v = [x / n for x in self.s_v]
        nv, nr = _norm(v), _norm(self.frozen)
        cosang = (v[0] * self.frozen[0] + v[1] * self.frozen[1]
                  + v[2] * self.frozen[2]) / max(nv * nr, 1e-9)
        return still and cosang <= cos_thr

    def step(self, acc, gyro):
        m = _norm(acc)
        gm = _norm(gyro)
        for i in range(3):
            self.fast[i] += self.a_fast * (acc[i] - self.fast[i])

        if self.state == self.IDLE:
            for i in range(3):
                self.ref[i] += self.a_ref * (acc[i] - self.ref[i])
            if self.primed < int(2 * self.fs):     # let the reference settle
                self.primed += 1
                return NONE
            if m < self.ff_g:
                self.frozen = list(self.ref)
                self.state, self.count = self.FREEFALL, 0
            elif self.soft:
                c = ((self.fast[0] * self.ref[0] + self.fast[1] * self.ref[1]
                      + self.fast[2] * self.ref[2])
                     / max(_norm(self.fast) * _norm(self.ref), 1e-9))
                if c <= self.cos_soft:
                    self.frozen = list(self.ref)
                    self.state, self.count = self.SOFT_EVAL, 0
                    self._reset_stats()
            return NONE

        self.count += 1
        if self.state == self.FREEFALL:
            if m > self.impact_g:
                self.state, self.count = self.SETTLE, 0
            elif self.count >= self.n_window:
                self.state = self.IDLE
            return NONE

        if self.state == self.SETTLE:
            if self.count >= self.n_settle:
                self.state, self.count = self.EVAL, 0
                self._reset_stats()
            return NONE

        if self.state == self.EVAL:
            self._accumulate(acc, m, gm)
            if self.count >= self.n_eval:
                hit = self._still_and_tilted(self.cos_angle)
                self._rearm()
                return FALL if hit else NONE
            return NONE

        if self.state == self.SOFT_EVAL:
            # Wait for the slow movement to finish, then require stillness.
            if self.count <= self.n_settle:
                return NONE
            self._accumulate(acc, m, gm)
            if self.count >= self.n_settle + self.n_soft:
                hit = self._still_and_tilted(self.cos_soft)
                self._rearm()
                return POSSIBLE_FALL if hit else NONE
            return NONE
        return NONE

    def _rearm(self):
        # Adopt the current posture as the new reference so one event
        # raises one alert, not one per evaluation window.
        self.ref = list(self.fast)
        self.state, self.count = self.IDLE, 0


def run(detector, acc, gyro):
    """Run a detector over a trace; return the strongest event seen."""
    best = NONE
    for a, g in zip(acc, gyro):
        r = detector.step(list(a), list(g))
        if r == FALL:
            return FALL
        if r == POSSIBLE_FALL:
            best = POSSIBLE_FALL
    return best
