# Lab: the exponent is metadata

Companion code for the *Bridging AI and Silicon* case study "The
Exponent Is Metadata". A 2018 Bluetooth baby thermometer
sent body temperature in a standard base-10 floating-point format with
the wrong exponent, and its own app quietly compensated. This lab
reproduces both defects, implements the format correctly, and connects
the lesson to the block-scaled formats used by AI accelerators.

Python 3 + NumPy only.

| File | What it does |
|---|---|
| `float11073.py` | IEEE 11073-20601 FLOAT (32-bit) and SFLOAT (16-bit) encode/decode, including special values |
| `babybeeps_2018.py` | Ports of the 2018 firmware encoder and the Android decoder; prints what each app displays |
| `block_scaling.py` | int8 per-tensor vs. MX-style shared power-of-two scales per 32 elements; the scale-mismatch failure |
| `test_formats.py` | Self-checking tests (`python3 test_formats.py`) |

## Run it

```bash
python3 test_formats.py
python3 babybeeps_2018.py
python3 block_scaling.py
```

## What you should see

| Reading | Bytes on the air | Babybeeps app | Any standard app |
|---|---|---|---|
| 37.00 °C | `00 74 0e 00 00` | 37.00 °C | 3700.00 °C |
| 37.00 °C, encoded correctly | `00 74 0e 00 fe` | 0.37 °C | 37.00 °C |
| −5.00 °C | `00 0c fe ff ff` | −0.50 °C | −50.0 °C |

| Format (synthetic weights with outliers) | Bits per element | SQNR |
|---|---|---|
| int8, one scale per tensor | 8.00 | 17.0 dB |
| int8, shared 2^k scale per 32 | 8.25 | 36.0 dB |
| int4, shared 2^k scale per 32 | 4.25 | 17.5 dB |

## Exercises

1. Encode 37.00 °C as SFLOAT. Why is the exponent forced to −1, and what resolution do you lose? Which AI format makes the same mantissa-for-range trade?
2. Write the firmware fix and an app change that accepts both the old and the corrected packets during a transition. How does the app tell them apart?
3. In `block_scaling.py`, sweep the block size from 8 to 1024. Plot SQNR against bits per element. Where is the knee?
4. Replace the power-of-two scale with an 8-bit floating-point scale (as some 4-bit formats do). What does it buy at 4 bits?
