from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from core.database import get_session
from core.models import (
    Device,
    Incident,
    IncidentType,
    Measurement,
    SeverityEnum,
    StatusEnum,
)


def _get_or_create_incident_type(
    session,
    name: str,
    severity: SeverityEnum,
) -> IncidentType:
  stmt = select(IncidentType).where(IncidentType.name == name)
  inc_type = session.execute(stmt).scalar_one_or_none()

  if inc_type is None:
    inc_type = IncidentType(name=name, severity=severity)
    session.add(inc_type)
    session.flush()

  return inc_type


def _has_open_incident(
    session,
    device_id: int,
    type_id: int,
    lookback_minutes: int = 10,
) -> bool:
  cutoff = datetime.now(timezone.utc) - timedelta(minutes=lookback_minutes)

  stmt = select(Incident).where(
      Incident.device_id == device_id,
      Incident.type_id == type_id,
      Incident.detection_time >= cutoff,
      Incident.status.in_([StatusEnum.NEW, StatusEnum.IN_PROCESS]),
  )

  return session.execute(stmt).first() is not None


def _delta_ratio(values: list[float]) -> float | None:
  if len(values) < 3:
    return None

  deltas = [values[i] - values[i - 1] for i in range(1, len(values))]
  latest_delta = deltas[-1]

  if latest_delta <= 0:
    return None

  previous_deltas = [delta for delta in deltas[:-1] if delta > 0]
  if not previous_deltas:
    return None

  baseline = sum(previous_deltas) / len(previous_deltas)
  if baseline <= 0:
    return None

  return latest_delta / baseline


def detect_anomalies(
    multiplier_threshold: float = 3.5,
    lookback_minutes: int = 15,
) -> list[Incident]:
  now = datetime.now(timezone.utc)
  window_start = now - timedelta(minutes=lookback_minutes)
  created_incidents: list[Incident] = []

  with get_session() as session:
    warning_type = _get_or_create_incident_type(
        session,
        name="Умеренная аномалия расхода",
        severity=SeverityEnum.WARNING,
    )
    critical_type = _get_or_create_incident_type(
        session,
        name="Критическая утечка / авария",
        severity=SeverityEnum.CRITICAL,
    )

    devices = session.execute(select(Device)).scalars().all()

    for device in devices:
      stmt = (
          select(Measurement)
          .where(
              Measurement.device_id == device.id,
              Measurement.time >= window_start,
          )
          .order_by(Measurement.time.asc())
      )
      measurements = session.execute(stmt).scalars().all()

      if len(measurements) < 3:
        continue

      values = [float(m.value) for m in measurements]
      ratio = _delta_ratio(values)

      if ratio is None or ratio < multiplier_threshold:
        continue

      latest = measurements[-1]
      target_type = (
          critical_type if ratio >= multiplier_threshold * 2 else warning_type
      )

      if _has_open_incident(
          session,
          device_id=device.id,
          type_id=target_type.id,
          lookback_minutes=lookback_minutes,
      ):
        continue

      incident = Incident(
          device_id=device.id,
          type_id=target_type.id,
          detection_time=latest.time,
          status=StatusEnum.NEW,
      )
      session.add(incident)
      created_incidents.append(incident)

    session.commit()

    for inc in created_incidents:
      session.refresh(inc)

  return created_incidents


if __name__ == "__main__":
  found = detect_anomalies()

  print(f"Зарегистрировано новых инцидентов: {len(found)}")

  for inc in found:
    print(
        f"Incident #{inc.id}: device_id={inc.device_id}, "
        f"type_id={inc.type_id}, time={inc.detection_time}, "
        f"status={inc.status.value}"
    )
