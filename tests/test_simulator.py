from datetime import datetime
from simulator.mock_gateway import app


def test_get_readings_default():
  """Проверяет ответ /api/readings по умолчанию."""
  client = app.test_client()
  response = client.get("/api/readings")

  assert response.status_code == 200
  payload = response.get_json()
  assert "timestamp" in payload
  assert "readings" in payload
  assert len(payload["readings"]) == 3

  datetime.fromisoformat(payload["timestamp"])

  for item in payload["readings"]:
    assert {"device_id", "time", "value"} <= set(item.keys())
    assert isinstance(item["device_id"], int)
    assert isinstance(item["value"], (int, float))
    assert item["value"] > 0


def test_get_readings_custom_count():
  """Проверяет передачу параметра count."""
  client = app.test_client()
  response = client.get("/api/readings?count=5")

  assert response.status_code == 200
  payload = response.get_json()
  assert len(payload["readings"]) == 5
  assert [r["device_id"] for r in payload["readings"]] == [1, 2, 3, 4, 5]


def test_readings_are_cumulative():
  """Проверяет, что показания растут между последовательными опросами."""
  client = app.test_client()
  first = client.get("/api/readings?count=3").get_json()["readings"]
  second = client.get("/api/readings?count=3").get_json()["readings"]

  for before, after in zip(first, second):
    assert after["value"] > before["value"]


def test_get_readings_invalid_count():
  """Проверяет отказ при некорректном значении count."""
  client = app.test_client()

  bad_low = client.get("/api/readings?count=0")
  assert bad_low.status_code == 400

  bad_high = client.get("/api/readings?count=101")
  assert bad_high.status_code == 400
