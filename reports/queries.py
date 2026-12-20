from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import text

from core.database import get_session


@dataclass
class ReportResult:
    title: str
    columns: list[str]
    rows: list[dict]
    parameters: dict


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


def consumption_report(
    date_from: datetime,
    date_to: datetime,
    room_id: int | None = None,
) -> ReportResult:
    sql = """
        SELECT
            d.id AS "Прибор",
            r.name AS "Помещение",
            (dm.manufacturer || ' ' || dm.name) AS "Модель",
            rt.name AS "Ресурс",
            rt.unit AS "Ед. изм.",
            max(m.value) - min(m.value) AS "Расход",
            tp.tariff AS "Тариф",
            round(
                ((max(m.value) - min(m.value)) * tp.tariff)::numeric,
                2
            ) AS "Стоимость"
        FROM devices d
        JOIN rooms r ON r.id = d.room_id
        JOIN device_models dm ON dm.id = d.model_id
        JOIN resource_types rt ON rt.id = dm.resource_type_id
        LEFT JOIN tariff_plans tp ON tp.resource_type_id = rt.id
        JOIN measurements m ON m.device_id = d.id
            AND m.time >= :date_from
            AND m.time < :date_to
        WHERE (
            :room_id IS NULL
            OR r.id = CAST(:room_id AS integer)
        )
        GROUP BY
            d.id,
            r.name,
            dm.manufacturer,
            dm.name,
            rt.name,
            rt.unit,
            tp.tariff
        ORDER BY r.name, d.id
    """
    params = {
        "date_from": date_from,
        "date_to": date_to,
        "room_id": room_id,
    }
    parameters = {
        "date_from": date_from.isoformat(),
        "date_to": date_to.isoformat(),
        "room_id": room_id,
    }
    return _fetch(
        sql,
        params,
        "Потребление и начисления",
        parameters,
    )


def incidents_report(
    date_from: datetime,
    date_to: datetime,
    severity: str | None = None,
    room_id: int | None = None,
    min_count: int = 1,
) -> ReportResult:
    sql = """
        SELECT
            it.name AS "Тип инцидента",
            it.severity::text AS "Серьёзность",
            count(*) AS "Количество",
            count(*) FILTER (
                WHERE i.status = 'RESOLVED'
            ) AS "Решено"
        FROM incidents i
        JOIN incident_types it ON it.id = i.type_id
        JOIN devices d ON d.id = i.device_id
        JOIN rooms r ON r.id = d.room_id
        WHERE i.detection_time >= :date_from
            AND i.detection_time < :date_to
            AND (
                :room_id IS NULL
                OR r.id = CAST(:room_id AS integer)
            )
            AND (
                :severity IS NULL
                OR it.severity = CAST(:severity AS severity_enum)
            )
        GROUP BY it.name, it.severity
        HAVING count(*) >= :min_count
        ORDER BY "Количество" DESC, it.name
    """
    params = {
        "date_from": date_from,
        "date_to": date_to,
        "severity": severity,
        "room_id": room_id,
        "min_count": min_count,
    }
    parameters = {
        "date_from": date_from.isoformat(),
        "date_to": date_to.isoformat(),
        "severity": severity,
        "room_id": room_id,
        "min_count": min_count,
    }
    return _fetch(
        sql,
        params,
        "Инциденты по типам",
        parameters,
    )


def expiring_devices_report(days: int = 30) -> ReportResult:
    sql = """
        SELECT
            d.id AS "Прибор",
            r.name AS "Помещение",
            (dm.manufacturer || ' ' || dm.name) AS "Модель",
            d.install_date AS "Дата установки",
            d.install_date + make_interval(
                months => dm.lifespan
            ) AS "Срок службы до"
        FROM devices d
        JOIN rooms r ON r.id = d.room_id
        JOIN device_models dm ON dm.id = d.model_id
        WHERE d.install_date + make_interval(
            months => dm.lifespan
        ) <= now() + make_interval(days => :days)
        ORDER BY "Срок службы до", d.id
    """
    params = {"days": days}
    parameters = {"days": days}
    return _fetch(
        sql,
        params,
        "Приборы с истекающим сроком службы",
        parameters,
    )


def daily_consumption_report(
    date_from: datetime,
    date_to: datetime,
    resource_type_id: int | None = None,
) -> ReportResult:
    sql = """
        SELECT
            "Дата",
            "Ресурс",
            "Ед. изм.",
            sum("Расход") AS "Расход"
        FROM (
            SELECT
                time_bucket('1 day', m.time) AS "Дата",
                rt.name AS "Ресурс",
                rt.unit AS "Ед. изм.",
                max(m.value) - min(m.value) AS "Расход"
            FROM measurements m
            JOIN devices d ON d.id = m.device_id
            JOIN device_models dm ON dm.id = d.model_id
            JOIN resource_types rt ON rt.id = dm.resource_type_id
            WHERE m.time >= :date_from
                AND m.time < :date_to
                AND (
                    :resource_type_id IS NULL
                    OR rt.id = CAST(:resource_type_id AS integer)
                )
            GROUP BY
                time_bucket('1 day', m.time),
                m.device_id,
                rt.name,
                rt.unit
        ) AS t
        GROUP BY "Дата", "Ресурс", "Ед. изм."
        ORDER BY "Дата", "Ресурс"
    """
    params = {
        "date_from": date_from,
        "date_to": date_to,
        "resource_type_id": resource_type_id,
    }
    parameters = {
        "date_from": date_from.isoformat(),
        "date_to": date_to.isoformat(),
        "resource_type_id": resource_type_id,
    }
    return _fetch(
        sql,
        params,
        "Динамика потребления по дням",
        parameters,
    )


def service_works_report(
    date_from: datetime,
    date_to: datetime,
    min_count: int = 1,
) -> ReportResult:
    sql = """
        SELECT
            wt.name AS "Тип работы",
            r.name AS "Помещение",
            count(*) AS "Количество работ",
            count(DISTINCT sw.device_id) AS "Приборов"
        FROM service_works sw
        JOIN work_types wt ON wt.id = sw.work_type_id
        JOIN devices d ON d.id = sw.device_id
        JOIN rooms r ON r.id = d.room_id
        WHERE sw.timestamp >= :date_from
            AND sw.timestamp < :date_to
        GROUP BY wt.name, r.name
        HAVING count(*) >= :min_count
        ORDER BY "Количество работ" DESC, wt.name
    """
    params = {
        "date_from": date_from,
        "date_to": date_to,
        "min_count": min_count,
    }
    parameters = {
        "date_from": date_from.isoformat(),
        "date_to": date_to.isoformat(),
        "min_count": min_count,
    }
    return _fetch(
        sql,
        params,
        "Сервисные работы",
        parameters,
    )
