import requests
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from poller.poller import fetch_readings, save_measurements


def test_fetch_readings_success():
  """Проверяет успешное получение списка показаний с HTTP-шлюза."""
  fake_response = MagicMock()
  fake_response.json.return_value = {
      "timestamp": "2026-12-09T20:00:00+00:00",
      "readings": [
          {"device_id": 1, "time": "2026-12-09T20:00:00+00:00", "value": 0.16}
      ],
  }
  fake_response.raise_for_status.return_value = None

  with patch("poller.poller.requests.get",
             return_value=fake_response) as mock_get:
    data = fetch_readings("http://127.0.0.1:5001/api/readings", count=1)

  assert data is not None
  assert len(data) == 1
  assert data[0]["device_id"] == 1
  mock_get.assert_called_once()


def test_fetch_readings_network_error():
  """Проверяет, что сетевое исключение возвращает None и не роняет процесс."""
  with patch(
      "poller.poller.requests.get",
      side_effect=requests.ConnectionError("Connection refused"),
  ):
    data = fetch_readings("http://127.0.0.1:5001/api/readings", count=3)

  assert data is None


def test_save_measurements_batch():
  """Проверяет батчевое сохранение валидных записей в БД."""
  mock_session = MagicMock()
  mock_session.__enter__.return_value = mock_session

  readings = [
      {
          "device_id": 1,
          "time": datetime(2026, 12, 9, 20, 0,
                           tzinfo=timezone.utc).isoformat(),
          "value": 0.15,
      },
      {
          "device_id": "invalid_id",
          "time": "bad-timestamp",
          "value": 0.99,
      },
  ]

  with patch("poller.poller.get_session", return_value=mock_session):
    saved = save_measurements(readings)

  assert saved == 1
  mock_session.add_all.assert_called_once()
  mock_session.commit.assert_called_once()