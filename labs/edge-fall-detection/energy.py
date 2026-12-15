"""Battery-life budget for an always-on wrist fall detector.

    python3 energy.py

Currents are typical datasheet figures (ESP32 datasheet "power
consumption by power modes"; MPU-6050 product specification) or are
marked ASSUMPTION. They are starting points: measure your own board
(the Palmnest band has an INA219 on the supply rail for exactly this)
and edit the constants.
"""

BATTERY_MAH = 300.0  # ASSUMPTION: typical wrist-band Li-Po

# ESP32 (typical)
ESP32_MODEM_SLEEP_80MHZ_MA = 25.0   # datasheet range 20-31 mA
ESP32_LIGHT_SLEEP_MA = 0.8
ESP32_DEEP_SLEEP_MA = 0.010         # RTC timer + RTC memory
ESP32_ACTIVE_MA = 25.0              # CPU awake, radio off, 80 MHz

# MPU-6050 (typical)
MPU_6AXIS_MA = 3.8                  # gyro 3.6 mA + accel
MPU_ACCEL_ONLY_MA = 0.5
MPU_LP_ACCEL_20HZ_MA = 0.060        # low-power cycle mode at 20 Hz

# Modern IMU with an in-sensor decision-tree / ML core
SMART_IMU_MA = 0.030                # ASSUMPTION: order of magnitude, check part


def scenario(name, avg_ma, note):
    hours = BATTERY_MAH / avg_ma
    life = f"{hours:7.1f} h" if hours < 72 else f"{hours / 24:7.1f} days"
    print(f"{name:44s} {avg_ma:8.3f} mA  {life:>12s}   {note}")


def main():
    print(f"battery: {BATTERY_MAH:.0f} mAh (assumed)\n")
    print(f"{'architecture':44s} {'average':>11s}  {'life':>12s}")
    print("-" * 100)

    # 1. What the 2019 band did: CPU never sleeps, both sensors on.
    scenario("1 2019: CPU polling, 6-axis IMU on",
             ESP32_MODEM_SLEEP_80MHZ_MA + MPU_6AXIS_MA,
             "algorithm fixes do not change this number")

    # 2. Same, gyro off: the corrected detector can run accel-only.
    scenario("2 CPU polling, accel only",
             ESP32_MODEM_SLEEP_80MHZ_MA + MPU_ACCEL_ONLY_MA,
             "sensor was never the problem; the awake CPU is")

    # 3. Sensor FIFO batching: CPU light-sleeps, wakes every 0.5 s,
    #    reads 25 samples over I2C and runs the detector (~3 ms awake).
    wake_period_s, awake_s = 0.5, 0.003
    cpu = ESP32_LIGHT_SLEEP_MA + ESP32_ACTIVE_MA * awake_s / wake_period_s
    scenario("3 FIFO batching, light sleep, accel only",
             cpu + MPU_ACCEL_ONLY_MA, "same algorithm, 20x less energy")

    # 4. Wake on motion interrupt: IMU in low-power cycle mode raises an
    #    interrupt; CPU deep-sleeps and boots only for candidate events.
    events_per_day, awake_per_event_s = 50, 5.0
    cpu = ESP32_DEEP_SLEEP_MA + ESP32_ACTIVE_MA * events_per_day * awake_per_event_s / 86400
    scenario("4 wake-on-motion, deep sleep",
             cpu + MPU_LP_ACCEL_20HZ_MA, "loses pre-event context unless the IMU buffers it")

    # 5. Trigger logic inside the sensor; MCU wakes only to raise an alert.
    scenario("5 in-sensor ML core, MCU asleep",
             SMART_IMU_MA + ESP32_DEEP_SLEEP_MA, "order of magnitude only")

    # Radio cost of one alert, for comparison.
    wifi_ma, wifi_s = 120.0, 3.0   # ASSUMPTION: connect + one HTTPS POST
    print(f"\none Wi-Fi alert ~{wifi_ma * wifi_s / 3600:.2f} mAh "
          f"({100 * wifi_ma * wifi_s / 3600 / BATTERY_MAH:.3f}% of the battery)")


if __name__ == "__main__":
    main()
