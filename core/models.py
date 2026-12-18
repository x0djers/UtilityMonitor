import enum
from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import (DeclarativeBase,
                            Mapped,
                            mapped_column,
                            relationship)
from sqlalchemy.types import Enum as SQLEnum


class Base(DeclarativeBase):
    pass


class SeverityEnum(enum.Enum):
    INFO = "INFO"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


class StatusEnum(enum.Enum):
    NEW = "NEW"
    IN_PROCESS = "IN_PROCESS"
    RESOLVED = "RESOLVED"
    IGNORED = "IGNORED"


class UserRoleEnum(enum.Enum):
    ADMIN = "ADMIN"
    OPERATOR = "OPERATOR"
    ANALYST = "ANALYST"


class BackupStatusEnum(enum.Enum):
    IN_PROGRESS = "IN_PROGRESS"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"


class Room(Base):
    __tablename__ = "rooms"
    __table_args__ = (
        UniqueConstraint("name", name="uq_rooms_name"),
        CheckConstraint("area > 0", name="ck_rooms_area_positive"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    area: Mapped[float] = mapped_column(Float, nullable=False)

    devices: Mapped[list["Device"]] = relationship(back_populates="room")


class ResourceType(Base):
    __tablename__ = "resource_types"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    unit: Mapped[str] = mapped_column(String(20), nullable=False)

    device_models: Mapped[list["DeviceModel"]] = relationship(
        back_populates="resource_type"
    )
    # Один действующий тариф на вид ресурса (связь 1:1).
    tariff_plan: Mapped["TariffPlan | None"] = relationship(
        back_populates="resource_type", uselist=False
    )


class DeviceModel(Base):
    __tablename__ = "device_models"
    __table_args__ = (
        UniqueConstraint(
            "manufacturer",
            "name",
            "resource_type_id",
            name="uq_device_models_manufacturer_name_resource",
        ),
        CheckConstraint(
            "lifespan > 0", name="ck_device_models_lifespan_positive"
        ),
        Index("ix_device_models_resource_type_id", "resource_type_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    manufacturer: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_type_id: Mapped[int] = mapped_column(
        ForeignKey("resource_types.id", ondelete="RESTRICT"), nullable=False
    )
    lifespan: Mapped[int] = mapped_column(Integer, nullable=False)

    resource_type: Mapped["ResourceType"] = relationship(
        back_populates="device_models"
    )
    devices: Mapped[list["Device"]] = relationship(back_populates="model")


class TariffPlan(Base):
    __tablename__ = "tariff_plans"
    __table_args__ = (
        UniqueConstraint(
            "resource_type_id", name="uq_tariff_plans_resource_type"
        ),
        CheckConstraint(
            "tariff >= 0", name="ck_tariff_plans_tariff_nonnegative"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    resource_type_id: Mapped[int] = mapped_column(
        ForeignKey("resource_types.id", ondelete="CASCADE"), nullable=False
    )
    tariff: Mapped[float] = mapped_column(Float, nullable=False)

    resource_type: Mapped["ResourceType"] = relationship(
        back_populates="tariff_plan"
    )


class Device(Base):
    __tablename__ = "devices"
    __table_args__ = (
        Index("ix_devices_room_id", "room_id"),
        Index("ix_devices_model_id", "model_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    room_id: Mapped[int] = mapped_column(
        ForeignKey("rooms.id", ondelete="RESTRICT"), nullable=False
    )
    model_id: Mapped[int] = mapped_column(
        ForeignKey("device_models.id", ondelete="RESTRICT"), nullable=False
    )
    install_date: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    room: Mapped["Room"] = relationship(back_populates="devices")
    model: Mapped["DeviceModel"] = relationship(back_populates="devices")
    service_works: Mapped[list["ServiceWork"]] = relationship(
        back_populates="device", cascade="all, delete-orphan"
    )
    measurements: Mapped[list["Measurement"]] = relationship(
        back_populates="device", cascade="all, delete-orphan"
    )
    incidents: Mapped[list["Incident"]] = relationship(
        back_populates="device", cascade="all, delete-orphan"
    )


class WorkType(Base):
    __tablename__ = "work_types"
    __table_args__ = (
        UniqueConstraint("name", name="uq_work_types_name"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    service_works: Mapped[list["ServiceWork"]] = relationship(
        back_populates="work_type"
    )


class ServiceWork(Base):
    """Сервисная работа — ассоциативная сущность между прибором и типом
    работы. Один прибор может иметь много типов работ, и один тип работы
    может применяться к многим приборам (связь M:N)."""

    __tablename__ = "service_works"
    __table_args__ = (
        Index(
            "ix_service_works_device_id_timestamp", "device_id", "timestamp"
        ),
        Index("ix_service_works_work_type_id", "work_type_id"),
        Index("ix_service_works_timestamp", "timestamp"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    device_id: Mapped[int] = mapped_column(
        ForeignKey("devices.id", ondelete="CASCADE"), nullable=False
    )
    work_type_id: Mapped[int] = mapped_column(
        ForeignKey("work_types.id", ondelete="RESTRICT"), nullable=False
    )
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    device: Mapped["Device"] = relationship(back_populates="service_works")
    work_type: Mapped["WorkType"] = relationship(
        back_populates="service_works"
    )


class Measurement(Base):
    __tablename__ = "measurements"
    __table_args__ = (
        CheckConstraint(
            "value >= 0", name="ck_measurements_value_nonnegative"
        ),
        Index("ix_measurements_device_id_time", "device_id", "time"),
    )

    # Составной первичный ключ для гипертаблицы TimescaleDB.
    time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), primary_key=True
    )
    device_id: Mapped[int] = mapped_column(
        ForeignKey("devices.id", ondelete="CASCADE"), primary_key=True
    )
    value: Mapped[float] = mapped_column(Float, nullable=False)

    device: Mapped["Device"] = relationship(back_populates="measurements")


class IncidentType(Base):
    __tablename__ = "incident_types"
    __table_args__ = (
        UniqueConstraint("name", name="uq_incident_types_name"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    severity: Mapped[SeverityEnum] = mapped_column(
        SQLEnum(SeverityEnum, name="severity_enum"), nullable=False
    )

    incidents: Mapped[list["Incident"]] = relationship(
        back_populates="incident_type"
    )


class Incident(Base):
    __tablename__ = "incidents"
    __table_args__ = (
        CheckConstraint(
            "resolution_time IS NULL OR resolution_time >= detection_time",
            name="ck_incidents_resolution_after_detection",
        ),
        CheckConstraint(
            "(status = 'RESOLVED' AND resolution_time IS NOT NULL) "
            "OR (status <> 'RESOLVED' AND resolution_time IS NULL)",
            name="ck_incidents_resolution_status",
        ),
        Index("ix_incidents_device_id", "device_id"),
        Index("ix_incidents_type_id", "type_id"),
        Index("ix_incidents_status", "status"),
        Index("ix_incidents_detection_time", "detection_time"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    device_id: Mapped[int] = mapped_column(
        ForeignKey("devices.id", ondelete="CASCADE"), nullable=False
    )
    type_id: Mapped[int] = mapped_column(
        ForeignKey("incident_types.id", ondelete="RESTRICT"), nullable=False
    )
    detection_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    resolution_time: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    status: Mapped[StatusEnum] = mapped_column(
        SQLEnum(StatusEnum, name="status_enum"),
        nullable=False,
        default=StatusEnum.NEW,
        server_default=text("'NEW'"),
    )

    device: Mapped["Device"] = relationship(back_populates="incidents")
    incident_type: Mapped["IncidentType"] = relationship(
        back_populates="incidents"
    )

class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("username", name="uq_users_username"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(50), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    role: Mapped[UserRoleEnum] = mapped_column(
        SQLEnum(UserRoleEnum, name="user_role_enum"), nullable=False
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=text("now()"),
    )
    last_login: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

class BackupLog(Base):
    __tablename__ = "backup_logs"
    __table_args__ = (
        CheckConstraint(
            "finished_at IS NULL OR finished_at >= started_at",
            name="ck_backup_logs_finished_after_started",
        ),
        Index("ix_backup_logs_started_at", "started_at"),
        Index("ix_backup_logs_status", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=text("now()"),
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    status: Mapped[BackupStatusEnum] = mapped_column(
        SQLEnum(BackupStatusEnum, name="backup_status_enum"),
        nullable=False,
        default=BackupStatusEnum.IN_PROGRESS,
        server_default=text("'IN_PROGRESS'"),
    )
    file_name: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )
    size_bytes: Mapped[int | None] = mapped_column(
        BigInteger, nullable=True
    )
    remote_path: Mapped[str | None] = mapped_column(
        String(500), nullable=True
    )
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )
