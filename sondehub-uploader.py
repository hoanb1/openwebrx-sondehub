#!/usr/bin/env python3
"""
SondeHub uploader service - subscribes MQTT from OpenWebRX and uploads to sondehub.org
Based on conn-sondehub.cpp from rdz_ttgo_sonde
"""

import json
import time
import socket
import urllib.request
import urllib.error
from datetime import datetime, timezone
import paho.mqtt.client as mqtt

# Configuration
MQTT_HOST = "127.0.0.1"
MQTT_PORT = 1883
MQTT_TOPIC = "openwebrx/SONDE"

SONDEHUB_HOST = "api.v2.sondehub.org"
SONDEHUB_PATH = "/sondes/telemetry"

STATION_CALLSIGN = "XV5ST"
STATION_LAT = 21.03
STATION_LON = 106.85
STATION_ALT = 10

VERSION = "openwebrx-plus/1.0"


class SondeHubClient:
    def __init__(self):
        self.sock = None
        self.buffer = []
        self.last_send = 0

    def connect(self):
        """Connect to SondeHub via HTTP"""
        # SondeHub uses simple HTTP PUT, no persistent connection needed
        pass

    def send_telemetry(self, spots):
        """Send telemetry data to SondeHub"""
        if not spots:
            return

        # Build JSON payload
        payload = []
        now = datetime.now(timezone.utc)

        for spot in spots:
            data = spot.get("data", {})

            # Determine manufacturer/type
            sonde_type = data.get("type", "RS41").upper()
            subtype = data.get("subtype", "")

            # Map types
            type_map = {
                "RS41": "Vaisala",
                "RS92": "Vaisala",
                "RS92S": "Vaisala",
                "DFM": "MeteoModem",
                "M10": "MeteoModem",
                "M20": "MeteoModem",
            }
            manufacturer = type_map.get(sonde_type, "Unknown")
            if sonde_type.startswith("RS"):
                manufacturer = "Vaisala"

            entry = {
                "software_name": "OpenWebRX+",
                "software_version": "1.0",
                "uploader_callsign": STATION_CALLSIGN,
                "time_received": now.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
                "manufacturer": manufacturer,
                "serial": str(data.get("id", "")),
                "datetime": data.get("datetime", ""),
                "lat": data.get("lat"),
                "lon": data.get("lon"),
                "alt": data.get("alt"),
                "frequency": spot.get("freq", 403000000) / 1000000,  # MHz
                "vel_h": data.get("vel_h"),
                "vel_v": data.get("vel_v"),
                "heading": data.get("heading"),
                "frame": data.get("frame"),
                "type": sonde_type,
            }

            # Add optional fields
            if "sats" in data:
                entry["sats"] = data["sats"]
            if "batt" in data:
                entry["batt"] = data["batt"]
            if "temp" in data:
                entry["temp"] = data["temp"]
            if subtype:
                entry["subtype"] = subtype

            payload.append(entry)

        if not payload:
            return

        # Send to SondeHub
        body = json.dumps(payload)
        self._http_put(SONDEHUB_HOST, SONDEHUB_PATH, body)

    def _http_put(self, host, path, body):
        """Send HTTP PUT request"""
        try:
            url = f"https://{host}{path}"
            req = urllib.request.Request(
                url,
                data=body.encode("utf-8"),
                method="PUT",
                headers={
                    "Content-Type": "application/json",
                    "User-Agent": VERSION,
                },
            )
            req.add_header("accept", "text/plain")

            with urllib.request.urlopen(req, timeout=10) as resp:
                print(f"SondeHub response: {resp.status}")
        except urllib.error.HTTPError as e:
            print(f"SondeHub HTTP error: {e.code} {e.reason}")
        except Exception as e:
            print(f"SondeHub upload error: {e}")


# Global state
client = SondeHubClient()
pending_spots = []
last_upload = 0


def on_connect(client, userdata, flags, rc, properties=None):
    print(f"MQTT connected: {rc}")
    client.subscribe(MQTT_TOPIC)
    print(f"Subscribed to {MQTT_TOPIC}")


def on_message(client, userdata, msg):
    global pending_spots, last_upload

    try:
        spot = json.loads(msg.payload.decode())
        pending_spots.append(spot)

        # Upload immediately or batch
        now = time.time()
        if now - last_upload > 5:  # Upload every 5 seconds
            upload_spots()
    except Exception as e:
        print(f"Error processing message: {e}")


def upload_spots():
    global pending_spots, last_upload

    if pending_spots:
        client.send_telemetry(pending_spots)
        pending_spots = []
        last_upload = time.time()


def main():
    mqttc = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    mqttc.on_connect = on_connect
    mqttc.on_message = on_message

    print(f"Connecting to MQTT at {MQTT_HOST}:{MQTT_PORT}")
    mqttc.connect(MQTT_HOST, MQTT_PORT, 60)

    # Loop forever
    while True:
        mqttc.loop(timeout=1.0)
        upload_spots()


if __name__ == "__main__":
    main()