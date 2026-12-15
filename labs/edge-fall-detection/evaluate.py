"""Compare the 2019 and 2026 detectors on synthetic traces.

    python3 evaluate.py            # 100 traces per class, seed 7
    python3 evaluate.py --n 300 --seed 1
    python3 evaluate.py --export data/vectors_50hz.csv   # for the C test

Prints, for each configuration, the share of traces of each activity that
raised an alert. Fall classes should be high, everything else low.
"""

import argparse
import csv

import numpy as np

import synth
from detectors import FALL, POSSIBLE_FALL, Detector2019, Detector2026, run


def configs():
    fs0 = synth.FS_NATIVE
    return [
        ("A  2019 as shipped (10 Hz poll, all defects)",
         lambda: Detector2019(), lambda a, g: synth.pick(a, g, fs0, 10)),
        ("B  2019 logic, range+gyro scale fixed, 10 Hz",
         lambda: Detector2019(False, False), lambda a, g: synth.pick(a, g, fs0, 10)),
        ("C  2019 logic, defects fixed, 50 Hz",
         lambda: Detector2019(False, False), lambda a, g: synth.resample(a, g, fs0, 50)),
        ("D  2026 hard path only, 50 Hz",
         lambda: Detector2026(fs=50, soft_path=False), lambda a, g: synth.resample(a, g, fs0, 50)),
        ("E  2026 hard + soft path, 50 Hz",
         lambda: Detector2026(fs=50), lambda a, g: synth.resample(a, g, fs0, 50)),
        ("F  2026 hard + soft path, 25 Hz",
         lambda: Detector2026(fs=25), lambda a, g: synth.resample(a, g, fs0, 25)),
        ("G  2026 hard + soft path, 10 Hz",
         lambda: Detector2026(fs=10), lambda a, g: synth.resample(a, g, fs0, 10)),
    ]


def make_dataset(n, seed):
    rng = np.random.default_rng(seed)
    data = []
    for kind in synth.CLASSES:
        for _ in range(n):
            _, a, g = synth.make_trace(kind, rng)
            data.append((kind, a, g))
    return data


def evaluate(n, seed):
    data = make_dataset(n, seed)
    cols = synth.CLASSES
    head = f"{'configuration':48s}" + "".join(f"{c:>13s}" for c in cols)
    print(head)
    print("-" * len(head))
    for name, mk, prep in configs():
        hard = {c: 0 for c in cols}
        soft = {c: 0 for c in cols}
        for kind, a, g in data:
            aa, gg = prep(a, g)
            r = run(mk(), aa, gg)
            hard[kind] += r == FALL
            soft[kind] += r == POSSIBLE_FALL
        cells = []
        for c in cols:
            h, s = 100 * hard[c] / n, 100 * soft[c] / n
            cells.append(f"{h:5.0f}%+{s:3.0f}%" if s else f"{h:12.0f}%")
        print(f"{name:48s}" + "".join(f"{x:>13s}" for x in cells))
    print("\ncells: % FALL alerts, or %FALL+%POSSIBLE_FALL where the soft path fired.")
    print("fall classes:", ", ".join(c for c in cols if synth.IS_FALL[c]))


def export(path, n, seed):
    """Write 50 Hz traces plus the Python detector's verdict, for c/test_host."""
    data = make_dataset(n, seed)
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["trace", "kind", "expected", "ax", "ay", "az", "gx", "gy", "gz"])
        for i, (kind, a, g) in enumerate(data):
            aa, gg = synth.resample(a, g, synth.FS_NATIVE, 50)
            verdict = run(Detector2026(fs=50), aa, gg)
            for x, y in zip(aa, gg):
                w.writerow([i, kind, verdict] + [f"{v:.6f}" for v in (*x, *y)])
    print(f"wrote {len(data)} traces to {path}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--export")
    args = ap.parse_args()
    if args.export:
        export(args.export, args.n, args.seed)
    else:
        evaluate(args.n, args.seed)
