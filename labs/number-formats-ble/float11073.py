"""IEEE 11073-20601 FLOAT (32-bit) and SFLOAT (16-bit) codecs.

These are the base-10 floating-point formats used by Bluetooth health
profiles (Health Thermometer, Blood Pressure, Pulse Oximeter, ...):

    FLOAT  = 8-bit signed exponent | 24-bit signed mantissa
    SFLOAT = 4-bit signed exponent | 12-bit signed mantissa
    value  = mantissa * 10 ** exponent

Both reserve a few mantissa codes for special values. On the air, bytes
are little-endian: FLOAT is mantissa LSB, mantissa, mantissa MSB, exponent.
"""

import math

# Special values, as raw 32/16-bit words (exponent field 0).
FLOAT_SPECIAL = {0x007FFFFF: "NaN", 0x00800000: "NRes", 0x007FFFFE: "+INF",
                 0x00800002: "-INF", 0x00800001: "RFU"}
SFLOAT_SPECIAL = {0x07FF: "NaN", 0x0800: "NRes", 0x07FE: "+INF",
                  0x0802: "-INF", 0x0801: "RFU"}


def _signed(v, bits):
    return v - (1 << bits) if v & (1 << (bits - 1)) else v


def _encode(value, m_bits, e_bits, max_digits):
    """Return (mantissa, exponent) with the most precision that fits."""
    m_max = (1 << (m_bits - 1)) - 3          # top codes are reserved
    e_min, e_max = -(1 << (e_bits - 1)), (1 << (e_bits - 1)) - 1
    if value == 0:
        return 0, 0
    # Start from the finest exponent that could represent max_digits
    # significant digits, then coarsen until the mantissa fits.
    e = max(e_min, math.floor(math.log10(abs(value))) - max_digits + 1)
    while e <= e_max:
        m = round(value / 10 ** e)
        if abs(m) <= m_max:
            # Strip trailing zeros so 37.00 encodes as 3700e-2, not 37000e-3.
            while m != 0 and m % 10 == 0 and e < e_max and abs(round(value / 10 ** (e + 1)) * 10 ** (e + 1) - value) < 1e-12:
                m //= 10
                e += 1
            return m, e
        e += 1
    raise OverflowError(value)


def encode_float(value, decimals=None):
    """Encode to a 4-byte little-endian FLOAT. decimals fixes the exponent."""
    if decimals is None:
        m, e = _encode(value, 24, 8, 7)
    else:
        e, m = -decimals, round(value * 10 ** decimals)
        if abs(m) > (1 << 23) - 3:
            raise OverflowError(value)
    word = ((e & 0xFF) << 24) | (m & 0xFFFFFF)
    return word.to_bytes(4, "little")


def decode_float(b):
    word = int.from_bytes(b[:4], "little")
    m_raw, e = word & 0xFFFFFF, _signed(word >> 24, 8)
    if e == 0 and m_raw in FLOAT_SPECIAL:
        return FLOAT_SPECIAL[m_raw]
    return _signed(m_raw, 24) * 10.0 ** e


def encode_sfloat(value, decimals=None):
    if decimals is None:
        m, e = _encode(value, 12, 4, 4)
    else:
        e, m = -decimals, round(value * 10 ** decimals)
        if abs(m) > (1 << 11) - 3 or not -8 <= e <= 7:
            raise OverflowError(value)
    word = ((e & 0xF) << 12) | (m & 0xFFF)
    return word.to_bytes(2, "little")


def decode_sfloat(b):
    word = int.from_bytes(b[:2], "little")
    m_raw, e = word & 0xFFF, _signed(word >> 12, 4)
    if e == 0 and m_raw in SFLOAT_SPECIAL:
        return SFLOAT_SPECIAL[m_raw]
    return _signed(m_raw, 12) * 10.0 ** e


def hts_measurement(celsius, fahrenheit=False, decimals=2):
    """Health Thermometer 'Temperature Measurement' value: flags + FLOAT."""
    flags = 0x01 if fahrenheit else 0x00
    return bytes([flags]) + encode_float(celsius, decimals)
