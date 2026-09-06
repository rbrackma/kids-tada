#!/usr/bin/env python3
"""PIR sensor wiring test. Run with --test to verify GPIO before deploying."""
import argparse
import time

PIR_GPIO_PIN = 18  # BCM numbering, matches hardware/README.md wiring


def test_pir() -> None:
    import RPi.GPIO as GPIO

    GPIO.setmode(GPIO.BCM)
    GPIO.setup(PIR_GPIO_PIN, GPIO.IN)
    print(f"Monitoring GPIO {PIR_GPIO_PIN} — wave in front of the sensor. Ctrl+C to stop.")
    try:
        while True:
            state = GPIO.input(PIR_GPIO_PIN)
            print(f"  {'MOTION DETECTED' if state else 'clear          '}", end="\r")
            time.sleep(0.2)
    finally:
        GPIO.cleanup()
        print()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="PIR sensor test")
    parser.add_argument("--test", action="store_true", help="Run live PIR test")
    args = parser.parse_args()
    if args.test:
        test_pir()
    else:
        print("Run with --test to verify PIR sensor wiring.")
