from pathlib import Path
from sqlalchemy import select
import matplotlib.pyplot as plt
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from core.database import get_session
from core.models import (Device, DeviceModel, Measurement,
                         ResourceType, Room)


def plot_measurements(
    hours: int = 24,
    output_dir: Path = Path("reports"),
    filename: str = "measurements_timeseries.png",
) -> Path | None:
  """Строит график динамики показаний по приборам за указанный
     период и сохраняет в PNG."""
  end_dt = datetime.now(timezone.utc)
  start_dt = end_dt - timedelta(hours=hours)

  stmt = (
      select(
          Measurement.time,
          Measurement.device_id,
          Measurement.value,
          Room.name.label("room_name"),
          ResourceType.name.label("resource_name"),
          ResourceType.unit.label("unit"),
      )
      .join(Device, Measurement.device_id == Device.id)
      .join(Room, Device.room_id == Room.id)
      .join(DeviceModel, Device.model_id == DeviceModel.id)
      .join(ResourceType, DeviceModel.resource_type_id == ResourceType.id)
      .where(
          Measurement.time >= start_dt,
          Measurement.time <= end_dt,
      )
      .order_by(Measurement.time.asc())
  )

  with get_session() as session:
    rows = session.execute(stmt).all()

  if not rows:
    print("Нет данных в measurements за "
          "выбранный интервал - график не создан.")
    return None

  series_times: dict[str, list[datetime]] = defaultdict(list)
  series_values: dict[str, list[float]] = defaultdict(list)

  for row in rows:
    label = (f"#{row.device_id} {row.resource_name} "
             f"({row.room_name}, {row.unit})")
    series_times[label].append(row.time)
    series_values[label].append(float(row.value))

  output_dir.mkdir(parents=True, exist_ok=True)
  output_path = output_dir / filename

  fig, ax = plt.subplots(figsize=(11, 5.5))
  for label, times in series_times.items():
    ax.plot(
        times,
        series_values[label],
        marker="o",
        markersize=3.5,
        linewidth=1.6,
        label=label,
    )

  ax.set_title(f"Динамика показаний приборов "
               f"учёта (последние {hours} ч)")
  ax.set_xlabel("Время (UTC)")
  ax.set_ylabel("Значение показания")
  ax.grid(True, linestyle="--", alpha=0.4)
  ax.legend(loc="best", fontsize=9)
  fig.autofmt_xdate()
  fig.tight_layout()
  fig.savefig(output_path, dpi=150)
  plt.close(fig)

  return output_path


if __name__ == "__main__":
  saved = plot_measurements(hours=24)

  if saved:
    print(f"График сохранён: {saved}")