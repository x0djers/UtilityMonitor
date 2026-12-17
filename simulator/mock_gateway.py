import os
import random
import threading
from datetime import datetime, timezone

from flask import Flask, jsonify, request

app = Flask(__name__)

# Базовый расход ресурса за один опрос для каждого прибора.
BASE_VALUES: dict[int, float] = {
    1: 0.15,
    2: 0.08,
    3: 0.65,
}

# Начальные накопительные показания приборов.
INITIAL_VALUES: dict[int, float] = {
    1: 1245.300,
    2: 870.150,
    3: 15320.800,
}

DEFAULT_BASE = 0.25
DEFAULT_INITIAL = 100.0

_current_values: dict[int, float] = {}
_state_lock = threading.Lock()


def _initial_value(device_id: int) -> float:
  """Возвращает начальное показание для прибора."""
  return INITIAL_VALUES.get(device_id, DEFAULT_INITIAL)


def generate_reading(device_id: int, timestamp_iso: str) -> dict:
  """Генерирует накопительное показание прибора.

  К текущему значению прибавляется расход за интервал опроса. С
  вероятностью 5% расход резко увеличивается — это имитация утечки
  или аварии.
  """
  base = BASE_VALUES.get(device_id, DEFAULT_BASE)
  is_anomaly = random.random() < 0.05

  if is_anomaly:
    multiplier = random.uniform(6.0, 12.0)
  else:
    multiplier = random.uniform(0.75, 1.35)

  increment = base * multiplier

  with _state_lock:
    current = _current_values.get(device_id, _initial_value(device_id))
    current = round(current + increment, 3)
    _current_values[device_id] = current

  return {
      "device_id": device_id,
      "time": timestamp_iso,
      "value": current,
  }


@app.get("/api/readings")
def get_readings():
  """Возвращает текущие накопительные показания для приборов ID 1..N."""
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
