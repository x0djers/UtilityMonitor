from unittest.mock import MagicMock, patch
from datetime import datetime, timedelta, timezone

from analytics.anomaly_detector import detect_anomalies
from analytics.consumption import get_consumption_summary


def test_consumption_summary_calculates_cost():
  """Проверяет расчёт суммарного расхода и стоимости по тарифу."""
  now = datetime.now(timezone.utc)
  fake_row = MagicMock(
      device_id=1,
      room_name="Кухня",
      resource_name="Холодная вода",
      unit="м³",
      tariff=42.5,
      total_consumption=2.5,
  )

  mock_session = MagicMock()
  mock_session.__enter__.return_value = mock_session
  mock_session.execute.return_value.all.return_value = [fake_row]

  with patch("analytics.consumption.get_session", return_value=mock_session):
    result = get_consumption_summary(
        hours=24,
        period_start=now - timedelta(hours=24),
        period_end=now,
    )

  assert len(result) == 1
  item = result[0]
  assert item.device_id == 1
  assert item.room_name == "Кухня"
  assert item.total_consumption == 2.5
  assert item.estimated_cost == 106.25


def test_detect_anomalies_skips_insufficient_data():
  """Проверяет, что при недостатке точек инциденты не создаются."""
  mock_session = MagicMock()
  mock_session.__enter__.return_value = mock_session
  mock_session.execute.return_value.scalar_one_or_none.return_value = (
      MagicMock(
        id=1
      )
  )
  mock_session.execute.return_value.scalars.return_value.all.side_effect = [
      [MagicMock(id=1)],
      [MagicMock(value=0.15)],
  ]

  with patch("analytics.anomaly_detector.get_session",
             return_value=mock_session):
    incidents = detect_anomalies(multiplier_threshold=3.5,
                                 lookback_minutes=15)

  assert incidents == []