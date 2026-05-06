# Tích hợp OpenWebRX đẩy dữ liệu lên SondeHub

## Tổng quan
OpenWebRX+ decode bóng thám RS41 nhưng không tự động upload lên SondeHub. Cần thêm service trung gian để subscribe MQTT và POST dữ liệu.

## Kiến trúc
```
RTL-SDR → OpenWebRX → MQTT (openwebrx/SONDE) → sondehub-uploader → https://api.v2.sondehub.org/sondes/telemetry
```

## Cấu hình OpenWebRX

File: `openwebrx-settings.json` (thêm vào cuối file)
```json
{
  "sdrs": { ... },
  "sonde_url": "https://sondehub.org/{}",
  "mqtt_enabled": true,
  "mqtt_host": "127.0.0.1",
  "mqtt_port": 1883,
  "mqtt_sonde": true,
  "mqtt_topic": "openwebrx"
}
```

## Service sondehub-uploader.py

```python
#!/usr/bin/env python3
import json
import time
import urllib.request
from datetime import datetime, timezone
import paho.mqtt.client as mqtt

MQTT_HOST = "127.0.0.1"
MQTT_PORT = 1883
MQTT_TOPIC = "openwebrx/SONDE"
STATION_CALLSIGN = "XV5ST"

pending_spots = []

def on_connect(client, userdata, flags, rc, properties=None):
    client.subscribe(MQTT_TOPIC)

def on_message(client, userdata, msg):
    global pending_spots
    spot = json.loads(msg.payload.decode())
    pending_spots.append(spot)

def upload_spots():
    global pending_spots
    if not pending_spots:
        return
    spots = pending_spots[-5:]  # Chỉ lấy 5 mẫu gần nhất
    pending_spots = []
    
    payload = []
    now = datetime.now(timezone.utc)
    for spot in spots:
        data = spot.get("data", {})
        entry = {
            "software_name": "OpenWebRX+",
            "software_version": "1.0",
            "uploader_callsign": STATION_CALLSIGN,
            "time_received": now.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
            "manufacturer": "Vaisala",
            "serial": str(data.get("id", "")),
            "datetime": data.get("datetime", ""),
            "lat": data.get("lat"),
            "lon": data.get("lon"),
            "alt": data.get("alt"),
            "frequency": spot.get("freq", 403000000) / 1000000,
            "vel_h": data.get("vel_h"),
            "vel_v": data.get("vel_v"),
            "heading": data.get("heading"),
            "frame": data.get("frame"),
            "type": data.get("type", "RS41"),
        }
        payload.append(entry)
    
    body = json.dumps(payload)
    try:
        req = urllib.request.Request(
            "https://api.v2.sondehub.org/sondes/telemetry",
            data=body.encode("utf-8"),
            method="PUT",
            headers={"Content-Type": "application/json", "User-Agent": "openwebrx-plus/1.0"}
        )
        urllib.request.urlopen(req, timeout=10)
    except Exception as e:
        print(f"Upload error: {e}")

def main():
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(MQTT_HOST, MQTT_PORT, 60)
    
    while True:
        client.loop(timeout=1.0)
        upload_spots()

if __name__ == "__main__":
    main()
```

## Chạy service

```bash
# Cài đặt
pip3 install --break-system-packages paho-mqtt

# Chạy
nohup python3 /home/hoan/ground-station/sondehub-uploader.py > /tmp/sondehub.log 2>&1 &
```

## API SondeHub

- **Endpoint**: `https://api.v2.sondehub.org/sondes/telemetry`
- **Method**: PUT
- **Content-Type**: application/json
- **Body**: Array các object telemetry

## Trường bắt buộc
- `serial`: Serial bóng thám (ví dụ: Y0513052)
- `datetime`: Thời gian GPS của bóng
- `lat`, `lon`, `alt`: Vị trí
- `type`: Loại bóng (RS41, RS92, DFM...)

## Kiểm tra
Xem logs: `tail -f /tmp/sondehub.log`
Xem trên bản đồ: https://sondehub.org/?lat=21&lon=106&zoom=6