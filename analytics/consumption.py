from dataclasses import dataclass
from sqlalchemy import func, select
from datetime import datetime, timedelta, timezone

from core.database import get_session
from core.models import (Device, DeviceModel, Measurement,
                         ResourceType, TariffPlan)


@dataclass
class ConsumptionSummary:
  """Сводка потребления и начислений по прибору учета."""

  device_id: int
  room_name: str
  resource_name: str
  unit: str
  tariff: float
  total_consumption: float
  estimated_cost: float
  period_start: datetime
  period_end: datetime


def get_consumption_summary(
    hours: int = 24,
    period_start: datetime | None = None,
    period_end: datetime | None = None,
) -> list[ConsumptionSummary]:
  """Рассчитывает расход ресурсов и ориентировочную
     стоимость за указанный интервал."""
  end_dt = period_end or datetime.now(timezone.utc)
  start_dt = period_start or (end_dt - timedelta(hours=hours))

  stmt = (
      select(
          Device.id.label("device_id"),
          Device.room_id,
          ResourceType.name.label("resource_name"),
          ResourceType.unit.label("unit"),
          TariffPlan.tariff.label("tariff"),
          func.coalesce(func.sum(Measurement.value), 0.0).label(
              "total_consumption"
          ),
      )
      .join(DeviceModel, Device.model_id == DeviceModel.id)
      .join(ResourceType, DeviceModel.resource_type_id == ResourceType.id)
      .outerjoin(TariffPlan, TariffPlan.resource_type_id == ResourceType.id)
      .outerjoin(
          Measurement,
          (Measurement.device_id == Device.id)
          & (Measurement.time >= start_dt)
          & (Measurement.time <= end_dt),
      )
      .group_by(
          Device.id,
          Device.room_id,
          ResourceType.name,
          ResourceType.unit,
          TariffPlan.tariff,
      )
      .order_by(Device.id)
  )

  from core.models import Room

  stmt_with_rooms = (
      select(
          Device.id.label("device_id"),
          Room.name.label("room_name"),
          ResourceType.name.label("resource_name"),
          ResourceType.unit.label("unit"),
          func.coalesce(TariffPlan.tariff, 0.0).label("tariff"),
          func.coalesce(func.sum(Measurement.value), 0.0).label(
              "total_consumption"
          ),
      )
      .join(Room, Device.room_id == Room.id)
      .join(DeviceModel, Device.model_id == DeviceModel.id)
      .join(ResourceType, DeviceModel.resource_type_id == ResourceType.id)
      .outerjoin(TariffPlan, TariffPlan.resource_type_id == ResourceType.id)
      .outerjoin(
          Measurement,
          (Measurement.device_id == Device.id)
          & (Measurement.time >= start_dt)
          & (Measurement.time <= end_dt),
      )
      .group_by(
          Device.id,
          Room.name,
          ResourceType.name,
          ResourceType.unit,
          TariffPlan.tariff,
      )
      .order_by(Device.id)
  )

  results: list[ConsumptionSummary] = []

  with get_session() as session:
    rows = session.execute(stmt_with_rooms).all()
    for row in rows:
      consumption = round(float(row.total_consumption), 4)
      tariff_val = float(row.tariff)
      cost = round(consumption * tariff_val, 2)
      results.append(
          ConsumptionSummary(
              device_id=int(row.device_id),
              room_name=str(row.room_name),
              resource_name=str(row.resource_name),
              unit=str(row.unit),
              tariff=tariff_val,
              total_consumption=consumption,
              estimated_cost=cost,
              period_start=start_dt,
              period_end=end_dt,
          )
      )

  return results


if __name__ == "__main__":
  summary = get_consumption_summary(hours=24)
  for item in summary:
    print(
        f"[{item.room_name}] Прибор #{item.device_id} "
        f"({item.resource_name}): "
        f"{item.total_consumption} {item.unit} × {item.tariff} = "
        f"{item.estimated_cost} руб."
    )