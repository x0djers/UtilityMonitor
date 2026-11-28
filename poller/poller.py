from datetime import datetime
import os
import time
import requests

from core.database import get_session
from core.models import Measurement

GATEWAY_URL = os.getenv("GATEWAY_URL", "http://127.0.0.1:5001/api/readings")
DEVICE_COUNT = int(os.getenv("DEVICE_COUNT", "3"))
POLL_INTERVAL = float(os.getenv("POLL_INTERVAL", "5.0"))


def fetch_readings(url: str, count: int, timeout: float = 5.0) -> list[dict]:
  """Запрашивает показания с HTTP-шлюза и возвращает список записей."""
  response = requests.get(url, params={"count": count}, timeout=timeout)
  response.raise_for_status()
  payload = response.json()
  return payload.get("readings", [])


def save_measurements(readings: list[dict]) -> int:
  """Сохраняет список показаний в таблицу measurements одним батчем."""
  if not readings:
    return 0

  objects: list[Measurement] = []
  for item in readings:
    dt = datetime.fromisoformat(item["time"])
    objects.append(
        Measurement(
            time=dt,
            device_id=int(item["device_id"]),
            value=float(item["value"]),
        )
    )

  with get_session() as session:
    session.add_all(objects)
    session.commit()

  return len(objects)


def run_poller(
    url: str = GATEWAY_URL,
    count: int = DEVICE_COUNT,
    interval: float = POLL_INTERVAL,
) -> None:
  """Запускает бесконечный цикл опроса шлюза и записи данных в БД."""
  print(
      f"Запуск поллера: URL={url}, устройств={count}, интервал={interval} сек."
  )
  while True:
    readings = fetch_readings(url=url, count=count)
    saved_count = save_measurements(readings)
    print(f"Сохранено записей в measurements: {saved_count}")
    time.sleep(interval)


if __name__ == "__main__":
  run_poller()