import json
import os
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import requests
from sqlalchemy.exc import SQLAlchemyError

from core.database import get_session
from core.models import Device, Measurement

GATEWAY_URL = os.getenv("GATEWAY_URL", "http://127.0.0.1:5001/api/readings")
DEVICE_COUNT = int(os.getenv("DEVICE_COUNT", "3"))
POLL_INTERVAL = float(os.getenv("POLL_INTERVAL", "5.0"))


@dataclass
class ImportResult:
    total: int
    accepted: int
    rejected: int
    errors: list[dict]


def fetch_readings(url: str, count: int,
                   timeout: float = 5.0) -> list[dict] | None:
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


def load_device_ids() -> set[int]:
  with get_session() as session:
    rows = session.query(Device.id).all()
  return {int(row[0]) for row in rows}


def validate_readings(
    readings: list[dict],
    device_ids: set[int],
) -> tuple[list[Measurement], list[dict]]:
  objects: list[Measurement] = []
  errors: list[dict] = []

  for item in readings:
    try:
      device_id = int(item["device_id"])
      value = float(item["value"])
      timestamp = datetime.fromisoformat(item["time"])

      if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)
      if value < 0:
        raise ValueError("value must be >= 0")
      if device_id not in device_ids:
        raise ValueError(f"unknown device_id {device_id}")

      objects.append(
          Measurement(
              time=timestamp,
              device_id=device_id,
              value=value,
          )
      )
    except (KeyError, TypeError, ValueError) as exc:
      errors.append({
          "reading": item,
          "reason": str(exc),
      })

  return objects, errors


def import_readings(
    readings: list[dict],
    device_ids: set[int],
) -> ImportResult:
  objects, errors = validate_readings(readings, device_ids)
  accepted = 0

  if objects:
    try:
      with get_session() as session:
        session.add_all(objects)
        session.commit()
      accepted = len(objects)
    except SQLAlchemyError as exc:
      errors.append({
          "reading": None,
          "reason": f"database error: {exc}",
      })

  return ImportResult(
      total=len(readings),
      accepted=accepted,
      rejected=len(errors),
      errors=errors,
  )


def save_measurements(readings: list[dict]) -> int:
  return import_readings(readings, load_device_ids()).accepted


def write_import_log(log_path: Path, record: dict) -> None:
  with log_path.open("a", encoding="utf-8") as file:
    file.write(json.dumps(record, ensure_ascii=False) + "\n")


def run_poller(
    url: str = GATEWAY_URL,
    count: int = DEVICE_COUNT,
    interval: float = POLL_INTERVAL,
) -> None:
  try:
    device_ids = load_device_ids()
  except SQLAlchemyError as exc:
    print(f"Не удалось загрузить приборы из БД: {exc}")
    return

  log_dir = Path("logs")
  log_dir.mkdir(exist_ok=True)
  log_path = log_dir / (
      "poller_import_"
      + datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
      + ".jsonl"
  )

  print(
      f"Запуск поллера: URL={url}, "
      f"устройств={count}, интервал={interval} сек."
  )
  print(f"Протокол импорта: {log_path}")

  try:
    while True:
      readings = fetch_readings(url=url, count=count)
      timestamp = datetime.now(timezone.utc).isoformat()

      if readings is None:
        record = {
            "timestamp": timestamp,
            "source": url,
            "status": "FETCH_ERROR",
            "total": 0,
            "accepted": 0,
            "rejected": 0,
            "errors": [{
                "reading": None,
                "reason": "gateway unavailable",
            }],
        }
        write_import_log(log_path, record)
        print("Опрос пропущен из-за недоступности шлюза, "
              "повтор через интервал.")
      else:
        result = import_readings(readings, device_ids)
        record = {
            "timestamp": timestamp,
            "source": url,
            "status": "OK",
            "total": result.total,
            "accepted": result.accepted,
            "rejected": result.rejected,
            "errors": result.errors,
        }
        write_import_log(log_path, record)
        print(
            f"Получено: {result.total}, "
            f"записано: {result.accepted}, "
            f"отклонено: {result.rejected}"
        )

      time.sleep(interval)
  except KeyboardInterrupt:
    print("\nОстановка поллера по запросу пользователя.")


if __name__ == "__main__":
  run_poller()
