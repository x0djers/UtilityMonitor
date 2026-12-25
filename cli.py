import argparse

from analytics.anomaly_detector import detect_anomalies
from analytics.consumption import get_consumption_summary
from analytics.visualizer import plot_measurements
from analytics.views import create_analytics_views, refresh_analytics_views
from core.database import init_db
from poller.poller import (DEVICE_COUNT, GATEWAY_URL,
                           POLL_INTERVAL, run_poller)


def cmd_init_db(args: argparse.Namespace) -> None:
  init_db()
  create_analytics_views()
  print("Схема и аналитические представления созданы.")


def cmd_refresh_views(args: argparse.Namespace) -> None:
  refresh_analytics_views()
  print("Аналитические представления обновлены.")


def cmd_poll(args: argparse.Namespace) -> None:
  run_poller(
      url=args.url,
      count=args.count,
      interval=args.interval,
  )


def cmd_consumption(args: argparse.Namespace) -> None:
  summary = get_consumption_summary(hours=args.hours)
  if not summary:
    print("Данные о потреблении отсутствуют.")
    return
  for item in summary:
    print(
        f"[{item.room_name}] Прибор #{item.device_id} "
        f"({item.resource_name}): "
        f"{item.total_consumption} {item.unit} × {item.tariff} = "
        f"{item.estimated_cost} руб."
    )


def cmd_anomalies(args: argparse.Namespace) -> None:
  found = detect_anomalies(
      multiplier_threshold=args.threshold,
      lookback_minutes=args.lookback,
  )
  print(f"Зарегистрировано новых инцидентов: {len(found)}")
  for inc in found:
    print(
        f"Incident #{inc.id}: device_id={inc.device_id}, "
        f"type_id={inc.type_id}, time={inc.detection_time}, "
        f"status={inc.status.value}"
    )


def cmd_plot(args: argparse.Namespace) -> None:
  saved = plot_measurements(hours=args.hours, filename=args.output)
  if saved:
    print(f"График сохранён: {saved}")


def build_parser() -> argparse.ArgumentParser:
  parser = argparse.ArgumentParser(prog="utility-monitor")
  subparsers = parser.add_subparsers(dest="command", required=True)

  init_parser = subparsers.add_parser(
      "init-db",
      help="Создать схему и аналитические представления",
  )
  init_parser.set_defaults(func=cmd_init_db)

  refresh_parser = subparsers.add_parser(
      "refresh-views",
      help="Обновить аналитические представления",
  )
  refresh_parser.set_defaults(func=cmd_refresh_views)

  poll_parser = subparsers.add_parser(
      "poll", help="Запустить цикл опроса шлюза и записи в БД"
  )
  poll_parser.add_argument("--url",
                           default=GATEWAY_URL,
                           help="URL шлюза")

  poll_parser.add_argument(
      "--count", type=int, default=DEVICE_COUNT, help="Количество приборов"
  )
  poll_parser.add_argument(
      "--interval",
      type=float,
      default=POLL_INTERVAL,
      help="Интервал опроса (сек)"
  )

  poll_parser.set_defaults(func=cmd_poll)

  cons_parser = subparsers.add_parser(
      "consumption", help="Рассчитать расход и стоимость ресурсов"
  )
  cons_parser.add_argument(
      "--hours", type=int, default=24, help="Глубина анализа в часах"
  )
  cons_parser.set_defaults(func=cmd_consumption)

  anom_parser = subparsers.add_parser(
      "anomalies", help="Запустить поиск аномалий и запись инцидентов"
  )
  anom_parser.add_argument(
      "--threshold",
      type=float,
      default=3.5,
      help="Пороговый множитель отклонения от среднего",
  )
  anom_parser.add_argument(
      "--lookback",
      type=int,
      default=15,
      help="Окно анализа в минутах",
  )
  anom_parser.set_defaults(func=cmd_anomalies)

  plot_parser = subparsers.add_parser(
      "plot", help="Построить график показаний в PNG"
  )
  plot_parser.add_argument(
      "--hours", type=int, default=24, help="Глубина графика в часах"
  )
  plot_parser.add_argument(
      "--output",
      default="measurements_timeseries.png",
      help="Имя файла в каталоге reports/",
  )
  plot_parser.set_defaults(func=cmd_plot)

  return parser


def main() -> None:
  parser = build_parser()
  args = parser.parse_args()
  args.func(args)


if __name__ == "__main__":
  main()