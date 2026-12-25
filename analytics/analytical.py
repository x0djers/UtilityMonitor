from datetime import datetime

from sqlalchemy import text

from core.database import get_session
from reports.queries import ReportResult


def _fetch(
    sql: str,
    params: dict,
    title: str,
    parameters: dict,
) -> ReportResult:
    with get_session() as session:
        result = session.execute(text(sql), params)
        columns = list(result.keys())
        rows = [dict(row._mapping) for row in result]

    return ReportResult(
        title=title,
        columns=columns,
        rows=rows,
        parameters=parameters,
    )


def get_consumption_dynamics(
    date_from: datetime,
    date_to: datetime,
) -> ReportResult:
    sql = """
        WITH RECURSIVE calendar AS (
            SELECT CAST(:date_from AS date) AS day
            UNION ALL
            SELECT day + 1
            FROM calendar
            WHERE day < CAST(:date_to AS date)
        ),
        daily AS (
            SELECT
                day::date AS day,
                sum(consumption) AS consumption
            FROM mv_daily_resource_consumption
            WHERE day >= :date_from
                AND day < CAST(:date_to AS date) + 1
            GROUP BY day::date
        )
        SELECT
            c.day AS "Дата",
            COALESCE(d.consumption, 0) AS "Расход",
            LAG(COALESCE(d.consumption, 0))
                OVER (ORDER BY c.day) AS "Предыдущий день",
            SUM(COALESCE(d.consumption, 0))
                OVER (ORDER BY c.day) AS "Накопительно",
            AVG(COALESCE(d.consumption, 0))
                OVER (
                    ORDER BY c.day
                    ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
                ) AS "Среднее за 7 дней",
            ROUND(
                (
                    (
                        COALESCE(d.consumption, 0)
                        - LAG(COALESCE(d.consumption, 0))
                            OVER (ORDER BY c.day)
                    )
                    / NULLIF(
                        LAG(COALESCE(d.consumption, 0))
                            OVER (ORDER BY c.day),
                        0
                    ) * 100
                )::numeric,
                2
            ) AS "Прирост, %"
        FROM calendar c
        LEFT JOIN daily d ON d.day = c.day
        ORDER BY c.day
    """
    params = {
        "date_from": date_from,
        "date_to": date_to,
    }
    parameters = {
        "date_from": date_from.isoformat(),
        "date_to": date_to.isoformat(),
    }
    return _fetch(
        sql,
        params,
        "Динамика потребления",
        parameters,
    )


def get_consumption_structure(
    date_from: datetime,
    date_to: datetime,
) -> ReportResult:
    sql = """
        SELECT
            resource_name AS "Ресурс",
            unit AS "Ед. изм.",
            sum(consumption) AS "Расход",
            ROUND(
                (
                    sum(consumption) * 100.0
                    / SUM(sum(consumption)) OVER ()
                )::numeric,
                2
            ) AS "Доля, %"
        FROM mv_daily_resource_consumption
        WHERE day >= :date_from
            AND day < CAST(:date_to AS date) + 1
        GROUP BY resource_name, unit
        ORDER BY "Расход" DESC
    """
    params = {
        "date_from": date_from,
        "date_to": date_to,
    }
    parameters = {
        "date_from": date_from.isoformat(),
        "date_to": date_to.isoformat(),
    }
    return _fetch(
        sql,
        params,
        "Структура потребления",
        parameters,
    )


def get_incident_ranking(
    date_from: datetime,
    date_to: datetime,
    limit: int = 10,
) -> ReportResult:
    sql = """
        SELECT
            r.name AS "Помещение",
            count(*) AS "Инцидентов",
            RANK() OVER (
                ORDER BY count(*) DESC
            ) AS "Ранг"
        FROM incidents i
        JOIN devices d ON d.id = i.device_id
        JOIN rooms r ON r.id = d.room_id
        WHERE i.detection_time >= :date_from
            AND i.detection_time < CAST(:date_to AS date) + 1
        GROUP BY r.name
        ORDER BY "Ранг", r.name
        LIMIT :limit
    """
    params = {
        "date_from": date_from,
        "date_to": date_to,
        "limit": limit,
    }
    parameters = {
        "date_from": date_from.isoformat(),
        "date_to": date_to.isoformat(),
        "limit": limit,
    }
    return _fetch(
        sql,
        params,
        "Рейтинг помещений по инцидентам",
        parameters,
    )
