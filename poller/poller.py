from datetime import datetime
import os
import time
import requests
from sqlalchemy.exc import SQLAlchemyError

from core.database import get_session
from core.models import Measurement

GATEWAY_URL = os.getenv("GATEWAY_URL", "http://127.0.0.1:5001/api/readings")
DEVICE_COUNT = int(os.getenv("DEVICE_COUNT", "3"))
POLL_INTERVAL = float(os.getenv("POLL_INTERVAL", "5.0"))


def fetch_readings(url: str, count: int,
                   timeout: float = 5.0) -> list[dict] | None:
  """Запрашивает показания с HTTP-шлюза."""
  try:
    response = requests.get(url, params={"count": count}, timeout=timeout)
    response.raise_for_status()
    payload = response.json()
    readings = payload.get("readings")
    if not isinstance(readings, list):
      print("Предупреждение: некорректный формат "
            "поля 'readings' в ответе шлюза.")
      return None
    return readings
  except requests.RequestException as exc:
    print(f"Ошибка сети при опросе шлюза ({url}): {exc}")
    return None
  except ValueError as exc:
    print(f"Ошибка декодирования JSON от шлюза: {exc}")
    return None


def save_measurements(readings: list[dict]) -> int:
  """Сохраняет список показаний в таблицу measurements одним батчем."""
  if not readings:
    return 0

  objects: list[Measurement] = []
  for item in readings:
    try:
      dt = datetime.fromisoformat(item["time"])
      objects.append(
          Measurement(
              time=dt,
              device_id=int(item["device_id"]),
              value=float(item["value"]),
          )
      )
    except (KeyError, TypeError, ValueError) as exc:
      print(f"Пропуск некорректной записи {item}: {exc}")

  if not objects:
    return 0

  try:
    with get_session() as session:
      session.add_all(objects)
      session.commit()
    return len(objects)
  except SQLAlchemyError as exc:
    print(f"Ошибка записи в БД: {exc}")
    return 0


def run_poller(
    url: str = GATEWAY_URL,
    count: int = DEVICE_COUNT,
    interval: float = POLL_INTERVAL,
) -> None:
  """Запускает бесконечный цикл опроса шлюза и записи данных в БД."""
  print(
      f"Запуск поллера: URL={url}, "
      f"устройств={count},"
      f" интервал={interval} сек."
  )
  try:
    while True:
      readings = fetch_readings(url=url, count=count)
      if readings is not None:
        saved_count = save_measurements(readings)
        print(f"Сохранено записей в measurements: {saved_count}")
      else:
        print("Опрос пропущен из-за недоступности шлюза, "
              "повтор через интервал.")
      time.sleep(interval)
  except KeyboardInterrupt:
    print("\nОстановка поллера по запросу пользователя.")


if __name__ == "__main__":
  run_poller()