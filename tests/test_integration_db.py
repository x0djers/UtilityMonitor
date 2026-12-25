import os
from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from core.models import (
    Base,
    Device,
    DeviceModel,
    Incident,
    IncidentType,
    Measurement,
    ResourceType,
    Room,
    ServiceWork,
    SeverityEnum,
    StatusEnum,
    WorkType,
)


TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+psycopg2://postgres:postgres@localhost:5433/"
    "utility_monitor_test",
)


@pytest.fixture(scope="session")
def engine():
    url = make_url(TEST_DATABASE_URL)
    database_name = url.database
    admin_url = url.set(database="postgres")
    admin_engine = create_engine(admin_url)

    with admin_engine.connect() as connection:
        connection = connection.execution_options(
            isolation_level="AUTOCOMMIT"
        )
        exists = connection.execute(
            text(
                "SELECT 1 FROM pg_database "
                "WHERE datname = :name"
            ),
            {"name": database_name},
        ).scalar()

        if not exists:
            connection.execute(
                text(f'CREATE DATABASE "{database_name}"')
            )

    admin_engine.dispose()

    engine = create_engine(TEST_DATABASE_URL, pool_pre_ping=True)

    with engine.begin() as connection:
        connection.execute(
            text("CREATE EXTENSION IF NOT EXISTS timescaledb;")
        )

    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)

    with engine.begin() as connection:
        connection.execute(
            text(
                "SELECT create_hypertable('measurements', 'time', "
                "if_not_exists => TRUE);"
            )
        )

    yield engine
    engine.dispose()


@pytest.fixture
def session(engine):
    table_names = ", ".join(
        table.name for table in Base.metadata.sorted_tables
    )

    with engine.begin() as connection:
        connection.execute(
            text(
                f"TRUNCATE TABLE {table_names} "
                "RESTART IDENTITY CASCADE"
            )
        )

    with Session(engine) as session:
        yield session


def create_device(session):
    resource = ResourceType(name="Тестовый ресурс", unit="м³")
    session.add(resource)
    session.flush()

    model = DeviceModel(
        manufacturer="Тестовый производитель",
        name="Тестовая модель",
        resource_type_id=resource.id,
        lifespan=12,
    )
    session.add(model)
    session.flush()

    room = Room(name="Тестовая комната", area=10.0)
    session.add(room)
    session.flush()

    device = Device(
        room_id=room.id,
        model_id=model.id,
        install_date=datetime.now(timezone.utc),
    )
    session.add(device)
    session.flush()

    return resource, model, room, device


def test_room_name_unique(session):
    session.add(Room(name="Комната", area=10.0))
    session.commit()

    session.add(Room(name="Комната", area=12.0))

    with pytest.raises(IntegrityError):
        session.commit()

    session.rollback()


def test_measurement_value_check(session):
    resource, model, room, device = create_device(session)

    session.add(
        Measurement(
            time=datetime.now(timezone.utc),
            device_id=device.id,
            value=-1.0,
        )
    )

    with pytest.raises(IntegrityError):
        session.commit()

    session.rollback()


def test_room_delete_restrict(session):
    resource, model, room, device = create_device(session)
    session.commit()

    session.delete(room)

    with pytest.raises(IntegrityError):
        session.commit()

    session.rollback()


def test_incident_resolution_check(session):
    resource, model, room, device = create_device(session)

    incident_type = IncidentType(
        name="Тестовый тип",
        severity=SeverityEnum.WARNING,
    )
    session.add(incident_type)
    session.flush()

    session.add(
        Incident(
            device_id=device.id,
            type_id=incident_type.id,
            detection_time=datetime.now(timezone.utc),
            resolution_time=None,
            status=StatusEnum.RESOLVED,
        )
    )

    with pytest.raises(IntegrityError):
        session.commit()

    session.rollback()


def test_transaction_rollback(session):
    session.add(Room(name="Откат", area=10.0))
    session.flush()
    session.rollback()

    assert session.query(Room).filter_by(name="Откат").count() == 0


def test_device_delete_cascade(session):
    resource, model, room, device = create_device(session)

    incident_type = IncidentType(
        name="Каскадный тип",
        severity=SeverityEnum.INFO,
    )
    work_type = WorkType(name="Каскадная работа")
    session.add_all([incident_type, work_type])
    session.flush()

    session.add_all([
        Measurement(
            time=datetime.now(timezone.utc),
            device_id=device.id,
            value=1.0,
        ),
        Incident(
            device_id=device.id,
            type_id=incident_type.id,
            detection_time=datetime.now(timezone.utc),
            status=StatusEnum.NEW,
        ),
        ServiceWork(
            device_id=device.id,
            work_type_id=work_type.id,
            timestamp=datetime.now(timezone.utc),
        ),
    ])
    session.commit()

    session.delete(device)
    session.commit()

    assert session.query(Measurement).count() == 0
    assert session.query(Incident).count() == 0
    assert session.query(ServiceWork).count() == 0
