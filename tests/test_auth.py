from unittest.mock import MagicMock, patch

import bcrypt

from core.auth import (
    authenticate,
    change_password,
    create_user,
    has_permission,
    hash_password,
    set_user_active,
    verify_password,
)
from core.models import UserRoleEnum


PASSWORD_HASH = bcrypt.hashpw(
    b"Admin123!", bcrypt.gensalt()
).decode("utf-8")


def test_hash_and_verify_password():
    hashed = hash_password("Secret123")
    assert hashed != "Secret123"
    assert verify_password("Secret123", hashed)
    assert not verify_password("wrong", hashed)


def test_has_permission():
    admin = MagicMock(role=UserRoleEnum.ADMIN, is_active=True)
    operator = MagicMock(role=UserRoleEnum.OPERATOR, is_active=True)
    analyst = MagicMock(role=UserRoleEnum.ANALYST, is_active=True)
    inactive = MagicMock(role=UserRoleEnum.ADMIN, is_active=False)

    assert has_permission(admin, "manage_users")
    assert not has_permission(operator, "manage_users")
    assert has_permission(operator, "edit_devices")
    assert has_permission(analyst, "view_reports")
    assert not has_permission(analyst, "edit_devices")
    assert not has_permission(inactive, "view_reports")


def test_authenticate_success():
    user = MagicMock(
        is_active=True,
        password_hash=PASSWORD_HASH,
        last_login=None,
    )
    session = MagicMock()
    session.__enter__.return_value = session
    session.execute.return_value.scalar_one_or_none.return_value = user

    with patch("core.auth.get_session", return_value=session):
        result = authenticate("admin", "Admin123!")

    assert result is user
    session.commit.assert_called_once()
    session.refresh.assert_called_once_with(user)


def test_authenticate_wrong_password():
    user = MagicMock(
        is_active=True,
        password_hash=PASSWORD_HASH,
        last_login=None,
    )
    session = MagicMock()
    session.__enter__.return_value = session
    session.execute.return_value.scalar_one_or_none.return_value = user

    with patch("core.auth.get_session", return_value=session):
        result = authenticate("admin", "wrong")

    assert result is None
    session.commit.assert_not_called()


def test_authenticate_unknown_user():
    session = MagicMock()
    session.__enter__.return_value = session
    session.execute.return_value.scalar_one_or_none.return_value = None

    with patch("core.auth.get_session", return_value=session):
        result = authenticate("unknown", "Admin123!")

    assert result is None
    session.commit.assert_not_called()


def test_change_password_short_password():
    assert not change_password(1, "Admin123!", "short")


def test_change_password_wrong_old():
    user = MagicMock(is_active=True, password_hash=PASSWORD_HASH)
    session = MagicMock()
    session.__enter__.return_value = session
    session.get.return_value = user

    with patch("core.auth.get_session", return_value=session):
        result = change_password(1, "wrong", "NewPass123!")

    assert result is False
    session.commit.assert_not_called()


def test_change_password_success():
    user = MagicMock(is_active=True, password_hash=PASSWORD_HASH)
    session = MagicMock()
    session.__enter__.return_value = session
    session.get.return_value = user

    with patch("core.auth.get_session", return_value=session):
        result = change_password(1, "Admin123!", "NewPass123!")

    assert result is True
    assert verify_password("NewPass123!", user.password_hash)
    session.commit.assert_called_once()


def test_set_user_active_requires_admin():
    admin = MagicMock(id=1, role=UserRoleEnum.OPERATOR, is_active=True)
    target = MagicMock(id=2, is_active=True)
    session = MagicMock()
    session.__enter__.return_value = session
    session.get.side_effect = [admin, target]

    with patch("core.auth.get_session", return_value=session):
        result = set_user_active(1, 2, False)

    assert result is False
    session.commit.assert_not_called()


def test_set_user_active_blocks_self():
    admin = MagicMock(id=1, role=UserRoleEnum.ADMIN, is_active=True)
    session = MagicMock()
    session.__enter__.return_value = session
    session.get.side_effect = [admin, admin]

    with patch("core.auth.get_session", return_value=session):
        result = set_user_active(1, 1, False)

    assert result is False
    session.commit.assert_not_called()


def test_set_user_active_success():
    admin = MagicMock(id=1, role=UserRoleEnum.ADMIN, is_active=True)
    target = MagicMock(id=2, is_active=True)
    session = MagicMock()
    session.__enter__.return_value = session
    session.get.side_effect = [admin, target]

    with patch("core.auth.get_session", return_value=session):
        result = set_user_active(1, 2, False)

    assert result is True
    assert target.is_active is False
    session.commit.assert_called_once()


def test_create_user_requires_admin():
    admin = MagicMock(id=1, role=UserRoleEnum.OPERATOR, is_active=True)
    session = MagicMock()
    session.__enter__.return_value = session
    session.get.return_value = admin

    with patch("core.auth.get_session", return_value=session):
        result = create_user(
            1,
            "newuser",
            "Password123!",
            "Новый пользователь",
            UserRoleEnum.OPERATOR,
        )

    assert result is None
    session.commit.assert_not_called()


def test_create_user_success():
    admin = MagicMock(id=1, role=UserRoleEnum.ADMIN, is_active=True)
    session = MagicMock()
    session.__enter__.return_value = session
    session.get.return_value = admin
    session.execute.return_value.scalar_one_or_none.return_value = None

    with patch("core.auth.get_session", return_value=session):
        user = create_user(
            1,
            "newuser",
            "Password123!",
            "Новый пользователь",
            UserRoleEnum.OPERATOR,
        )

    assert user is not None
    assert user.username == "newuser"
    assert user.role == UserRoleEnum.OPERATOR
    assert verify_password("Password123!", user.password_hash)
    session.add.assert_called_once_with(user)
    session.commit.assert_called_once()
    session.refresh.assert_called_once_with(user)


def test_create_user_duplicate():
    admin = MagicMock(id=1, role=UserRoleEnum.ADMIN, is_active=True)
    existing = MagicMock(id=5)
    session = MagicMock()
    session.__enter__.return_value = session
    session.get.return_value = admin
    session.execute.return_value.scalar_one_or_none.return_value = existing

    with patch("core.auth.get_session", return_value=session):
        result = create_user(
            1,
            "admin",
            "Password123!",
            "Дубликат",
            UserRoleEnum.OPERATOR,
        )

    assert result is None
    session.add.assert_not_called()
    session.commit.assert_not_called()
