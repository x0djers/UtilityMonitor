from datetime import datetime, timezone

import bcrypt
from sqlalchemy import select

from core.database import get_session
from core.models import User, UserRoleEnum


ROLE_PERMISSIONS = {
    UserRoleEnum.ADMIN: {
        "manage_users",
        "manage_backups",
        "edit_devices",
        "edit_incidents",
        "view_reports",
    },
    UserRoleEnum.OPERATOR: {
        "edit_devices",
        "edit_incidents",
        "view_reports",
    },
    UserRoleEnum.ANALYST: {
        "view_reports",
    },
}


def hash_password(password: str) -> str:
    return bcrypt.hashpw(
        password.encode("utf-8"), bcrypt.gensalt()
    ).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(
            password.encode("utf-8"), password_hash.encode("utf-8")
        )
    except ValueError:
        return False


def has_permission(user: User, permission: str) -> bool:
    if not user.is_active:
        return False
    return permission in ROLE_PERMISSIONS.get(user.role, set())


def authenticate(username: str, password: str) -> User | None:
    with get_session() as session:
        user = session.execute(
            select(User).where(User.username == username)
        ).scalar_one_or_none()

        if user is None or not user.is_active:
            return None
        if not verify_password(password, user.password_hash):
            return None

        user.last_login = datetime.now(timezone.utc)
        session.commit()
        session.refresh(user)
        return user


def change_password(
    user_id: int,
    old_password: str,
    new_password: str,
) -> bool:
    if len(new_password) < 8:
        return False

    with get_session() as session:
        user = session.get(User, user_id)
        if user is None or not user.is_active:
            return False
        if not verify_password(old_password, user.password_hash):
            return False

        user.password_hash = hash_password(new_password)
        session.commit()
        return True


def set_user_active(
    admin_id: int,
    target_id: int,
    active: bool,
) -> bool:
    with get_session() as session:
        admin = session.get(User, admin_id)
        target = session.get(User, target_id)

        if admin is None or target is None:
            return False
        if not admin.is_active or admin.role != UserRoleEnum.ADMIN:
            return False
        if admin.id == target.id:
            return False

        target.is_active = active
        session.commit()
        return True


def create_user(
    admin_id: int,
    username: str,
    password: str,
    full_name: str,
    role: UserRoleEnum,
) -> User | None:
    username = username.strip()
    full_name = full_name.strip()

    if len(username) < 3 or len(password) < 8 or not full_name:
        return None

    with get_session() as session:
        admin = session.get(User, admin_id)
        if admin is None or not admin.is_active:
            return None
        if admin.role != UserRoleEnum.ADMIN:
            return None

        existing = session.execute(
            select(User).where(User.username == username)
        ).scalar_one_or_none()
        if existing is not None:
            return None

        user = User(
            username=username,
            password_hash=hash_password(password),
            full_name=full_name,
            role=role,
        )
        session.add(user)
        session.commit()
        session.refresh(user)
        return user
