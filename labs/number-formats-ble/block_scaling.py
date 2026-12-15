"""From one exponent per reading to one exponent per block.

IEEE 11073 FLOAT gives every value its own base-10 exponent. AI number
formats amortise the exponent: int8 with one scale per tensor, or
microscaling (MX) formats that share one power-of-two scale across a
block of 32 elements. This script measures what the choice costs on a
weight-like tensor with outliers, and what a scale mismatch does.

    python3 block_scaling.py
"""

import numpy as np


def quant_int8_per_tensor(x):
    s = np.abs(x).max() / 127
    return np.clip(np.round(x / s), -127, 127) * s, 32 / x.size


def quant_int8_block_pow2(x, block=32):
    """MXINT8-like: int8 elements, one shared power-of-two scale per block."""
    xb = x.reshape(-1, block)
    amax = np.abs(xb).max(axis=1, keepdims=True)
    exp = np.ceil(np.log2(np.maximum(amax, 1e-30) / 127))
    s = 2.0 ** exp
    q = np.clip(np.round(xb / s), -127, 127) * s
    return q.reshape(x.shape), 8 / block   # 8-bit scale per block


def quant_int4_block_pow2(x, block=32):
    xb = x.reshape(-1, block)
    amax = np.abs(xb).max(axis=1, keepdims=True)
    s = 2.0 ** np.ceil(np.log2(np.maximum(amax, 1e-30) / 7))
    q = np.clip(np.round(xb / s), -7, 7) * s
    return q.reshape(x.shape), 8 / block


def sqnr_db(x, q):
    return 10 * np.log10(np.sum(x ** 2) / np.sum((x - q) ** 2))


def main():
    rng = np.random.default_rng(0)
    x = rng.standard_normal(1 << 16) * 0.02
    x[rng.choice(x.size, 64, replace=False)] *= 40     # a few large outliers

    print(f"{'format':42s} {'bits/elem':>9s} {'SQNR':>8s}")
    for name, fn, elem_bits in [
        ("int8, one scale per tensor", quant_int8_per_tensor, 8),
        ("int8, shared 2^k scale per 32 (MXINT8-like)", quant_int8_block_pow2, 8),
        ("int4, shared 2^k scale per 32", quant_int4_block_pow2, 4),
    ]:
        q, overhead = fn(x)
        print(f"{name:42s} {elem_bits + overhead:9.2f} {sqnr_db(x, q):6.1f} dB")

    # The Babybeeps failure mode in a tensor: producer and consumer disagree
    # on the scale. Every value is off by the same factor, so nothing looks
    # random or noisy; it only looks wrong if you compare with a reference.
    q, _ = quant_int8_per_tensor(x)
    wrong = q * 100
    print(f"\nscale mismatch x100: SQNR {sqnr_db(x, wrong):6.1f} dB,"
          f" correlation with reference {np.corrcoef(x, wrong)[0, 1]:.4f}")
    print("-> almost perfectly correlated and 100x wrong: only a reference decoder catches it.")


if __name__ == "__main__":
    main()
