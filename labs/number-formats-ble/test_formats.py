"""Self-checking tests: python3 test_formats.py (no pytest needed)."""

from float11073 import (decode_float, decode_sfloat, encode_float,
                        encode_sfloat, hts_measurement)
from babybeeps_2018 import app_2018_decode, firmware_2018_packet, standard_decode


def close(a, b, tol=1e-9):
    return abs(a - b) <= tol * max(1.0, abs(b))


def test_float_roundtrip():
    for v in (0.0, 37.0, 36.85, -40.0, 98.6, 1234.567, -0.001, 8388.605):
        assert close(decode_float(encode_float(v)), v), v


def test_known_encoding():
    # 37.00 C with two decimals: mantissa 3700 = 0x000E74, exponent -2 = 0xFE
    assert encode_float(37.00, decimals=2) == bytes([0x74, 0x0E, 0x00, 0xFE])
    assert hts_measurement(37.00) == bytes([0x00, 0x74, 0x0E, 0x00, 0xFE])


def test_specials():
    assert decode_float((0x007FFFFF).to_bytes(4, "little")) == "NaN"
    assert decode_float((0x00800000).to_bytes(4, "little")) == "NRes"
    assert decode_sfloat((0x07FF).to_bytes(2, "little")) == "NaN"


def test_sfloat_needs_coarser_exponent():
    # 3700 does not fit a 12-bit signed mantissa, so 37.00 must become 370e-1.
    try:
        encode_sfloat(37.00, decimals=2)
        raise AssertionError("expected overflow")
    except OverflowError:
        pass
    assert close(decode_sfloat(encode_sfloat(37.00)), 37.0)
    assert close(decode_sfloat(encode_sfloat(36.85)), 36.8) or close(decode_sfloat(encode_sfloat(36.85)), 36.9)


def test_babybeeps_bug():
    p = firmware_2018_packet(3700)
    assert close(app_2018_decode(p), 37.0)       # works with its own app
    assert close(standard_decode(p), 3700.0)     # 100x wrong everywhere else
    assert close(app_2018_decode(hts_measurement(37.0)), 0.37)  # and vice versa


def test_babybeeps_negative():
    p = firmware_2018_packet(-500)               # -5.00 C
    assert p[4] == 0xFF                          # sign extension lands in the exponent
    assert close(standard_decode(p), -50.0)
    assert close(app_2018_decode(p), -0.5)


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print("ok  ", t.__name__)
    print(f"{len(tests)} tests passed")
