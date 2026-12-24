import requests
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from poller.poller import (
    fetch_readings,
    import_readings,
    load_device_ids,
    validate_readings,
)


def test_fetch_readings_success():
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
  with patch(
      "poller.poller.requests.get",
      side_effect=requests.ConnectionError("Connection refused"),
  ):
    data = fetch_readings("http://127.0.0.1:5001/api/readings", count=3)

  assert data is None


def test_validate_readings_rejects_invalid_items():
  valid_time = datetime(2026, 12, 9, 20, 0,
                        tzinfo=timezone.utc).isoformat()
  readings = [
      {"device_id": 1, "time": valid_time, "value": 0.15},
      {"device_id": 2, "time": valid_time, "value": 0.5},
      {"device_id": 1, "time": "bad-timestamp", "value": 0.5},
      {"device_id": 1, "time": valid_time, "value": -1},
  ]

  objects, errors = validate_readings(readings, {1})

  assert len(objects) == 1
  assert len(errors) == 3


def test_import_readings_batch():
  mock_session = MagicMock()
  mock_session.__enter__.return_value = mock_session

  valid_time = datetime(2026, 12, 9, 20, 0,
                        tzinfo=timezone.utc).isoformat()
  readings = [
      {"device_id": 1, "time": valid_time, "value": 0.15},
      {"device_id": "invalid_id", "time": valid_time, "value": 0.99},
  ]

  with patch("poller.poller.get_session", return_value=mock_session):
    result = import_readings(readings, {1})

  assert result.total == 2
  assert result.accepted == 1
  assert result.rejected == 1
  mock_session.add_all.assert_called_once()
  mock_session.commit.assert_called_once()


def test_load_device_ids():
  mock_session = MagicMock()
  mock_session.__enter__.return_value = mock_session
  mock_session.query.return_value.all.return_value = [(1,), (2,)]

  with patch("poller.poller.get_session", return_value=mock_session):
    device_ids = load_device_ids()

  assert device_ids == {1, 2}
