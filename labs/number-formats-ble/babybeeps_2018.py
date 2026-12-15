"""Reproduce the 2018 Babybeeps thermometer encoding and app decoding.

Firmware (PSoC 4 BLE, BLE_HTSS.c): the thermistor routine returns an
int32 in hundredths of a degree C (37.00 C -> 3700). ProcessBLE() copies
that int32 byte-for-byte into the FLOAT field:

    valueArray[1] = LO8(LO16(t));  valueArray[2] = HI8(LO16(t));
    valueArray[3] = LO8(HI16(t));  valueArray[4] = HI8(HI16(t));

so the exponent byte is the int's top byte: 0. To a standard decoder the
reading is 3700 x 10^0 = 3700 C.

Android app (BluetoothLEService.java): decodes the FLOAT correctly
(mantissa * 10^exponent), then divides by a hard-coded 100. Two defects
cancel, so the product worked, but only with its own app.

The app's sign test also checks bit 22 (0x400000) instead of bit 23
(0x800000), the sign bit of a 24-bit mantissa.
"""

from float11073 import decode_float, hts_measurement


def firmware_2018_packet(centi_celsius, flags=0x00):
    t = centi_celsius & 0xFFFFFFFF
    return bytes([flags, t & 0xFF, (t >> 8) & 0xFF, (t >> 16) & 0xFF, (t >> 24) & 0xFF])


def app_2018_decode(packet):
    """Line-by-line port of decodeTemperature(), plus the caller's /100."""
    flag, exponent = packet[0], packet[4] - 256 if packet[4] > 127 else packet[4]
    mantissa = (packet[3] << 16 | packet[2] << 8 | packet[1]) & 0x00FFFFFF
    if mantissa & 0x00400000:                                  # bug: bit 22
        mantissa = -(((~mantissa) & 0x00FFFFFF) + 1)
    value = mantissa * 10.0 ** exponent
    if flag & 0x01:
        value = (value - 32) * 5 / 9.0
    return value / 100                                         # caller's /100


def standard_decode(packet):
    """What any standards-conformant collector would display, in C."""
    value = decode_float(packet[1:5])
    if packet[0] & 0x01 and isinstance(value, float):
        value = (value - 32) * 5 / 9.0
    return value


def main():
    print(f"{'reading':>9s} {'packet (hex)':>16s} {'Babybeeps app':>14s} {'standard app':>13s}")
    for c in (35.50, 37.00, 38.25, 40.10):
        p = firmware_2018_packet(round(c * 100))
        print(f"{c:7.2f} C {p.hex(' '):>16s} {app_2018_decode(p):12.2f} C {standard_decode(p):11.2f} C")

    print("\nCorrect packet for 37.00 C (exponent -2):", hts_measurement(37.00).hex(" "))
    good = hts_measurement(37.00)
    print(f"  standard app reads {standard_decode(good):.2f} C;"
          f" Babybeeps app reads {app_2018_decode(good):.4f} C")
    print("  -> fixing only the firmware breaks the shipped app: both sides must change together.")

    # Latent sign bug: a negative reading (e.g. -5.00 C on a fridge probe).
    p = firmware_2018_packet(-500)
    print(f"\n-5.00 C through the 2018 path: app {app_2018_decode(p):.2f} C,"
          f" standard {standard_decode(p)}")


if __name__ == "__main__":
    main()
