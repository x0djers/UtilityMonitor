import os
import random
from datetime import datetime, timezone
from flask import Flask, jsonify, request

app = Flask(__name__)

BASE_VALUES: dict[int, float] = {
    1: 0.15,
    2: 0.08,
    3: 0.65,
}


def generate_reading(device_id: int, timestamp_iso: str) -> dict:
  """Генерирует показание для одного прибора с 5% шансом аномалии."""
  base = BASE_VALUES.get(device_id, 0.25)
  is_anomaly = random.random() < 0.05

  if is_anomaly:
    # Резкий скачок расхода (утечка или авария)
    multiplier = random.uniform(6.0, 12.0)
    value = round(base * multiplier, 4)
  else:
    multiplier = random.uniform(0.75, 1.35)
    value = round(base * multiplier, 4)

  return {
      "device_id": device_id,
      "time": timestamp_iso,
      "value": value,
  }


@app.get("/api/readings")
def get_readings():
  """Возвращает текущие показания для приборов ID 1..N."""
  device_count = request.args.get("count", default=3, type=int)
  if device_count < 1:
    return jsonify({"error": "Parameter 'count' must be >= 1"}), 400
  if device_count > 100:
    return jsonify({"error": "Parameter 'count' must be <= 100"}), 400

  now_iso = datetime.now(timezone.utc).isoformat()
  readings = [
      generate_reading(device_id=dev_id, timestamp_iso=now_iso)
      for dev_id in range(1, device_count + 1)
  ]

  return jsonify({
      "timestamp": now_iso,
      "readings": readings,
  })


if __name__ == "__main__":
  port = int(os.getenv("SIMULATOR_PORT", "5001"))
  app.run(host="127.0.0.1", port=port, debug=False)