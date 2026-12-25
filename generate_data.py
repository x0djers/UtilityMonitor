import random
from datetime import datetime, timedelta, timezone

import bcrypt

from analytics.views import refresh_analytics_views
from core.database import get_admin_session
from core.models import (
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
    TariffPlan,
    User,
    UserRoleEnum,
    WorkType,
)

DAYS = 30
STEP_MINUTES = 5
INCIDENT_COUNT = 1000
SERVICE_WORK_COUNT = 1000
DEVICE_TARGET = 10

INITIAL_VALUES = {
    1: 1245.300,
    2: 870.150,
    3: 15320.800,
}
BASE_BY_RESOURCE = {
    1: 0.003,
    2: 0.002,
    3: 0.020,
}
DEFAULT_BASE = 0.005

DEMO_USERS = [
    ("admin", "Admin123!", "Администратор", UserRoleEnum.ADMIN),
    ("operator", "Operator123!", "Оператор", UserRoleEnum.OPERATOR),
    ("analyst", "Analyst123!", "Аналитик", UserRoleEnum.ANALYST),
]


def seed_reference_data(session, now) -> None:
    if session.query(ResourceType).count():
        return

    water_cold = ResourceType(name="Холодная вода", unit="м³")
    water_hot = ResourceType(name="Горячая вода", unit="м³")
    electricity = ResourceType(name="Электроэнергия", unit="кВт·ч")
    session.add_all([water_cold, water_hot, electricity])
    session.flush()

    session.add_all([
        TariffPlan(resource_type_id=water_cold.id, tariff=42.50),
        TariffPlan(resource_type_id=water_hot.id, tariff=185.00),
        TariffPlan(resource_type_id=electricity.id, tariff=5.40),
    ])

    model_water = DeviceModel(
        manufacturer="Пульсар",
        name="ПУ-15",
        resource_type_id=water_cold.id,
        lifespan=72,
    )
    model_hot_water = DeviceModel(
        manufacturer="Бетар",
        name="СГВ-15",
        resource_type_id=water_hot.id,
        lifespan=48,
    )
    model_elec = DeviceModel(
        manufacturer="Меркурий",
        name="201.8",
        resource_type_id=electricity.id,
        lifespan=120,
    )
    session.add_all([model_water, model_hot_water, model_elec])
    session.flush()

    room_kitchen = Room(name="Кухня", area=14.5)
    room_bath = Room(name="Санузел", area=5.2)
    room_hall = Room(name="Прихожая / Щитовая", area=7.8)
    session.add_all([room_kitchen, room_bath, room_hall])
    session.flush()

    session.add_all([
        Device(
            room_id=room_kitchen.id,
            model_id=model_water.id,
            install_date=now - timedelta(days=365),
        ),
        Device(
            room_id=room_bath.id,
            model_id=model_hot_water.id,
            install_date=now - timedelta(days=240),
        ),
        Device(
            room_id=room_hall.id,
            model_id=model_elec.id,
            install_date=now - timedelta(days=500),
        ),
    ])

    session.add_all([
        IncidentType(
            name="Умеренная аномалия расхода",
            severity=SeverityEnum.WARNING,
        ),
        IncidentType(
            name="Критическая утечка / авария",
            severity=SeverityEnum.CRITICAL,
        ),
        IncidentType(
            name="Информационное уведомление",
            severity=SeverityEnum.INFO,
        ),
    ])

    session.add_all([
        WorkType(
            name="Поверка прибора",
            description="Плановая метрологическая поверка счетчика.",
        ),
        WorkType(
            name="Замена элемента питания",
            description="Замена литиевой батареи модуля передачи данных.",
        ),
        WorkType(
            name="Осмотр и очистка фильтра",
            description="Профилактическая очистка сетчатого фильтра.",
        ),
    ])
    session.flush()


def seed_demo_users(session) -> None:
    existing = {user.username for user in session.query(User).all()}

    for username, password, full_name, role in DEMO_USERS:
        if username in existing:
            continue

        password_hash = bcrypt.hashpw(
            password.encode("utf-8"), bcrypt.gensalt()
        ).decode("utf-8")
        session.add(
            User(
                username=username,
                password_hash=password_hash,
                full_name=full_name,
                role=role,
            )
        )


def ensure_test_devices(session, now):
    devices = session.query(Device).order_by(Device.id).all()
    if len(devices) >= DEVICE_TARGET:
        return devices

    rooms = session.query(Room).all()
    models = session.query(DeviceModel).order_by(DeviceModel.id).all()
    if not rooms or not models:
        return []

    for index in range(len(devices), DEVICE_TARGET):
        room = Room(
            name=f"Тестовое помещение {index + 1}",
            area=round(random.uniform(4.0, 20.0), 1),
        )
        session.add(room)
        session.flush()

        model = models[index % len(models)]
        session.add(
            Device(
                room_id=room.id,
                model_id=model.id,
                install_date=now - timedelta(days=random.randint(30, 900)),
            )
        )

    session.flush()
    return session.query(Device).order_by(Device.id).all()


def generate_measurements(session, devices, now) -> int:
    start = now - timedelta(days=DAYS)
    steps = DAYS * 24 * 60 // STEP_MINUTES
    measurements = []

    for device in devices:
        current = INITIAL_VALUES.get(
            device.id, round(1000.0 + device.id * 50.0, 3)
        )
        base = BASE_BY_RESOURCE.get(
            device.model.resource_type_id, DEFAULT_BASE
        )

        for step in range(steps):
            timestamp = start + timedelta(minutes=step * STEP_MINUTES)
            factor = random.uniform(0.7, 1.3)

            if random.random() < 0.02:
                factor *= random.uniform(6.0, 12.0)

            current = round(current + base * factor, 3)
            measurements.append(
                Measurement(
                    time=timestamp,
                    device_id=device.id,
                    value=current,
                )
            )

    session.add_all(measurements)
    return len(measurements)


def generate_incidents(session, devices, incident_types, now) -> int:
    statuses = [
        StatusEnum.NEW,
        StatusEnum.IN_PROCESS,
        StatusEnum.RESOLVED,
        StatusEnum.IGNORED,
    ]
    weights = [0.20, 0.15, 0.55, 0.10]
    incidents = []

    for _ in range(INCIDENT_COUNT):
        device = random.choice(devices)
        incident_type = random.choice(incident_types)
        detection_time = now - timedelta(
            minutes=random.randint(0, DAYS * 24 * 60)
        )
        status = random.choices(statuses, weights=weights, k=1)[0]

        resolution_time = None
        if status == StatusEnum.RESOLVED:
            resolution_time = detection_time + timedelta(
                minutes=random.randint(5, 24 * 60)
            )
            if resolution_time > now:
                resolution_time = now

        incidents.append(
            Incident(
                device_id=device.id,
                type_id=incident_type.id,
                detection_time=detection_time,
                resolution_time=resolution_time,
                status=status,
            )
        )

    session.add_all(incidents)
    return len(incidents)


def generate_service_works(session, devices, work_types, now) -> int:
    service_works = []

    for _ in range(SERVICE_WORK_COUNT):
        device = random.choice(devices)
        work_type = random.choice(work_types)
        timestamp = now - timedelta(
            minutes=random.randint(0, DAYS * 24 * 60)
        )
        service_works.append(
            ServiceWork(
                device_id=device.id,
                work_type_id=work_type.id,
                timestamp=timestamp,
            )
        )

    session.add_all(service_works)
    return len(service_works)


def main() -> None:
    random.seed(42)
    now = datetime.now(timezone.utc)

    with get_admin_session() as session:
        seed_reference_data(session, now)

        existing = (
            session.query(Measurement).count()
            + session.query(Incident).count()
            + session.query(ServiceWork).count()
        )
        if existing:
            print(
                f"Тестовые данные уже есть ({existing} записей). "
                "Для повторной генерации пересоздайте базу."
            )
            return

        devices = ensure_test_devices(session, now)
        if not devices:
            print("Не удалось создать тестовые приборы.")
            return

        incident_types = session.query(IncidentType).all()
        work_types = session.query(WorkType).all()
        if not incident_types or not work_types:
            print("Сначала выполните init_db.py.")
            return

        seed_demo_users(session)
        measurements = generate_measurements(session, devices, now)
        incidents = generate_incidents(
            session, devices, incident_types, now
        )
        service_works = generate_service_works(
            session, devices, work_types, now
        )

        session.commit()

    refresh_analytics_views()
    print("Тестовые данные сгенерированы:")
    print(f"  devices: {DEVICE_TARGET}")
    print(f"  measurements: {measurements}")
    print(f"  incidents: {incidents}")
    print(f"  service_works: {service_works}")
    print(f"  users: {len(DEMO_USERS)}")


if __name__ == "__main__":
    main()
