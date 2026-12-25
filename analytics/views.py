from sqlalchemy import text

from core.database import get_admin_engine


VIEW_STATEMENTS = [
    """
    CREATE MATERIALIZED VIEW IF NOT EXISTS
    mv_daily_resource_consumption AS
    SELECT
        day,
        resource_type_id,
        resource_name,
        unit,
        sum(device_consumption) AS consumption
    FROM (
        SELECT
            time_bucket('1 day', m.time) AS day,
            d.id AS device_id,
            dm.resource_type_id,
            rt.name AS resource_name,
            rt.unit,
            max(m.value) - min(m.value) AS device_consumption
        FROM measurements m
        JOIN devices d ON d.id = m.device_id
        JOIN device_models dm ON dm.id = d.model_id
        JOIN resource_types rt
            ON rt.id = dm.resource_type_id
        GROUP BY
            time_bucket('1 day', m.time),
            d.id,
            dm.resource_type_id,
            rt.name,
            rt.unit
    ) AS t
    GROUP BY day, resource_type_id, resource_name, unit
    """,
    """
    CREATE UNIQUE INDEX IF NOT EXISTS
    ux_mv_daily_resource_consumption
    ON mv_daily_resource_consumption (day, resource_type_id)
    """,
    """
    DO $$
    BEGIN
        IF EXISTS (
            SELECT 1 FROM pg_roles WHERE rolname = 'utility_app'
        ) THEN
            EXECUTE 'GRANT SELECT ON mv_daily_resource_consumption '
                    'TO utility_app';
        END IF;
        IF EXISTS (
            SELECT 1 FROM pg_roles WHERE rolname = 'utility_analyst'
        ) THEN
            EXECUTE 'GRANT SELECT ON mv_daily_resource_consumption '
                    'TO utility_analyst';
        END IF;
        IF EXISTS (
            SELECT 1 FROM pg_roles WHERE rolname = 'utility_operator'
        ) THEN
            EXECUTE 'GRANT SELECT ON mv_daily_resource_consumption '
                    'TO utility_operator';
        END IF;
        IF EXISTS (
            SELECT 1 FROM pg_roles WHERE rolname = 'utility_admin'
        ) THEN
            EXECUTE 'GRANT SELECT ON mv_daily_resource_consumption '
                    'TO utility_admin';
        END IF;
    END $$
    """,
]


def create_analytics_views() -> None:
    with get_admin_engine().begin() as connection:
        for statement in VIEW_STATEMENTS:
            connection.execute(text(statement))


def refresh_analytics_views() -> None:
    with get_admin_engine().begin() as connection:
        connection.execute(
            text(
                "REFRESH MATERIALIZED VIEW CONCURRENTLY "
                "mv_daily_resource_consumption"
            )
        )
