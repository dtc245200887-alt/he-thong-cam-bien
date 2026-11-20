import argparse
import json
import logging
import random
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")


def request_json(url, payload):
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError) as exc:
        raise RuntimeError("API request failed: {}".format(url)) from exc


def simulate_sensor(api_url, sensor, interval, stop_event):
    while not stop_event.is_set():
        value = round(random.uniform(18.0, 35.0), 2)
        try:
            result = request_json(
                "{}/sensors/{}/readings".format(api_url, sensor["sensor_id"]),
                {"value": value},
            )
            logging.info(
                "%s sent %.2f %s (%s)",
                sensor["name"],
                value,
                sensor["unit"],
                result["status"],
            )
        except RuntimeError:
            logging.exception("Could not send reading for %s", sensor["name"])
            stop_event.set()
            return
        stop_event.wait(interval)


def main():
    parser = argparse.ArgumentParser(description="Simulate concurrent IoT sensors")
    parser.add_argument("--api-url", default="http://localhost:8000")
    parser.add_argument("--count", type=int, default=3)
    parser.add_argument("--interval", type=float, default=2.0)
    args = parser.parse_args()
    if args.count < 1 or args.interval <= 0:
        parser.error("--count and --interval must be positive")

    api_url = args.api_url.rstrip("/")
    sensors = []
    for index in range(1, args.count + 1):
        sensor = request_json(
            api_url + "/sensors",
            {
                "name": "simulated-temperature-{}".format(index),
                "sensor_type": "temperature",
                "unit": "C",
                "alert_threshold": 30.0,
            },
        )
        sensors.append(sensor)
        logging.info("Registered %s (%s)", sensor["name"], sensor["sensor_id"])

    stop_event = threading.Event()
    try:
        with ThreadPoolExecutor(max_workers=len(sensors)) as executor:
            futures = [
                executor.submit(
                    simulate_sensor, api_url, sensor, args.interval, stop_event
                )
                for sensor in sensors
            ]
            for future in futures:
                future.result()
    except KeyboardInterrupt:
        logging.info("Stopping simulated sensors...")
        stop_event.set()


if __name__ == "__main__":
    main()
