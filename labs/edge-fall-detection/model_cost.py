"""Cost of a small 1D-CNN fall classifier on three classes of silicon.

    python3 model_cost.py

Counts MACs, parameters and peak activation memory for the network
described in the chapter, then converts MACs to time and energy per
inference under stated throughput ASSUMPTIONS. Replace them with numbers
measured on your target (TFLite Micro / LiteRT for Microcontrollers
benchmark, ESP-DL, or the Vela compiler report for Ethos-U).
"""

FS_HZ = 50
WINDOW_S = 2.0
HOP_S = 0.5            # run every 0.5 s on a sliding window
IN_CH = 3              # accelerometer only (the gyro costs 3.6 mA)

# (kind, out_channels, kernel) ; "pool" halves the length
LAYERS = [("conv", 8, 5), ("pool",), ("conv", 16, 5), ("pool",),
          ("conv", 16, 5), ("gap",), ("dense", 3)]

# Silicon: (name, clock MHz, effective int8 MAC/cycle, active power mW)
# ASSUMPTIONS for illustration; effective MAC/cycle is well below peak.
TARGETS = [
    ("ESP32 (Xtensa LX6, scalar)",           80, 0.5, 25 * 3.3),
    ("ESP32-S3 (LX7 + 128-bit SIMD)",        80, 4.0, 30 * 3.3),
    ("Cortex-M55 + Ethos-U55 (128 MAC/cyc)", 100, 64.0, 15 * 3.3),
]


def profile():
    length, ch = int(FS_HZ * WINDOW_S), IN_CH
    macs = params = 0
    peak_act = length * ch
    rows = []
    for layer in LAYERS:
        kind = layer[0]
        if kind == "conv":
            out, k = layer[1], layer[2]
            m = length * out * ch * k
            p = ch * out * k + out
            peak_act = max(peak_act, length * ch + length * out)
            rows.append((f"conv1d k={k} {ch}->{out}", length, m, p))
            ch = out
        elif kind == "pool":
            length //= 2
            rows.append(("maxpool /2", length, 0, 0))
            m = p = 0
        elif kind == "gap":
            rows.append(("global avg pool", 1, length * ch, 0))
            m, p = length * ch, 0
            length = 1
        elif kind == "dense":
            out = layer[1]
            m, p = ch * out, ch * out + out
            rows.append((f"dense {ch}->{out}", 1, m, p))
            ch = out
        macs += m
        params += p
    return rows, macs, params, peak_act


def main():
    rows, macs, params, peak = profile()
    print(f"input: {WINDOW_S:.0f} s x {FS_HZ} Hz x {IN_CH} ch, run every {HOP_S} s\n")
    print(f"{'layer':26s} {'out len':>8s} {'MACs':>9s} {'params':>8s}")
    for name, n, m, p in rows:
        print(f"{name:26s} {n:8d} {m:9,d} {p:8,d}")
    print(f"{'total':26s} {'':8s} {macs:9,d} {params:8,d}")
    print(f"\nint8 weights ~{params / 1024:.1f} KiB, peak activations ~{peak / 1024:.1f} KiB")

    per_s = 1.0 / HOP_S
    print(f"\n{'target':40s} {'t/infer':>9s} {'E/infer':>9s} {'avg power':>10s} {'avg mA @3.3V':>13s}")
    for name, mhz, mpc, mw in TARGETS:
        t = macs / mpc / (mhz * 1e6)
        e_uj = mw * 1e-3 * t * 1e6
        avg_uw = e_uj * per_s
        print(f"{name:40s} {t * 1e3:7.2f}ms {e_uj:7.1f}uJ {avg_uw:8.1f}uW {avg_uw / 3.3 / 1e3:13.4f}")
    print("\nCompare with energy.py: the always-on sensor and wake-ups, not the MACs,"
          "\nset battery life until the architecture is already in the 0.1 mA class.")


if __name__ == "__main__":
    main()
