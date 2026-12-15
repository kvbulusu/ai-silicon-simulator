# Lab: always-on fall detection on a microcontroller

Companion code for the *Bridging AI and Silicon* case study "From a
Shipped Bug to a Power Budget". It takes a fall detector that ran on a
real ESP32 wrist band in 2019, measures what its defects cost, rebuilds
it properly, ports it to C, and then asks the silicon question: where do
the microamps go, and when is a neural network worth its energy?

Everything runs on a laptop with Python 3 + NumPy and a C compiler. No
board is required. If you do have an ESP32 + MPU-6050 (or any IMU), the C
detector drops straight into a sensor task.

## Files

| File | What it does |
|---|---|
| `synth.py` | Synthetic wrist-IMU traces: walk, jump, sit down hard, lie down, forward fall, slow slump, band dropped on the floor |
| `detectors.py` | `Detector2019`: faithful port of the 2019 firmware, defects included. `Detector2026`: the corrected design |
| `evaluate.py` | Runs seven configurations and prints alert rates per activity; `--export` writes test vectors |
| `c/fall_detector.[ch]` | Portable C99 port of `Detector2026`: no heap, 160-byte state |
| `c/test_host.c`, `c/Makefile` | Checks the C port against the Python reference, trace by trace |
| `energy.py` | Battery-life budget for five system architectures |
| `model_cost.py` | MACs, memory, time and energy per inference for a small 1D-CNN on three classes of silicon |

## Run it

```bash
python3 evaluate.py          # detector comparison, about 10 s
python3 energy.py            # battery budget
python3 model_cost.py        # CNN cost per inference
cd c && make test            # C port vs. Python: expect "350/350 agree"
```

## Results on synthetic data (seed 7, 100 traces per activity)

| Configuration | forward fall | slow slump | band dropped | jump | lie down |
|---|---|---|---|---|---|
| A. 2019 as shipped | 3% | 0% | 0% | 0% | 0% |
| B. 2019, range + gyro scale fixed | 45% | 0% | 0% | 8% | 0% |
| D. 2026 hard path, 50 Hz | 100% | 0% | 100% | 0% | 0% |
| E. 2026 hard + soft path, 50 Hz | 100% | 74% (possible) | 100% | 0% | 6% (possible) |

Synthetic traces are caricatures, built to expose specific failure
modes. Treat these numbers as a test of the logic, not as clinical
accuracy. For real data, use a public wearable fall dataset (SisFall is
a common choice) and resample it to 50 Hz.

## What the 2019 port preserves on purpose

1. Accelerometer at ±2 g full scale, so impacts clip.
2. Thresholds compared on `int(|a| * 10)`, so "0.4 g" is really 0.2 g and "3 g" is really 1.2 g.
3. Gyro configured for ±2000 dps but scaled with the ±250 dps constant, so rates read 8× low.
4. "Orientation change" tested on angular rate, not angle.
5. A 100 ms delay inside the per-sample function, so the 250 Hz sensor is polled at about 10 Hz.

## Exercises

1. Run configuration E at 10 Hz (configuration G). Why does a dropped band move from FALL to POSSIBLE_FALL, while forward falls stay at 100%?
2. Make `Detector2026` accelerometer-only (stillness from |a| variance alone). What happens to accuracy, and what does `energy.py` say about battery life?
3. Add an "on-wrist" input (the band's PPG front end can sense skin contact) and suppress alerts when the band is off. Which class disappears from the false-alarm column?
4. Train the CNN in `model_cost.py` on SisFall windows with TensorFlow, quantize to int8, and replace the MAC/cycle assumptions with your own measured latency.
5. In `energy.py`, find the event rate at which architecture 4 stops beating architecture 3.
