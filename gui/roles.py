from core.models import UserRoleEnum


ROLE_NAMES = {
    UserRoleEnum.ADMIN: "Администратор",
    UserRoleEnum.OPERATOR: "Оператор",
    UserRoleEnum.ANALYST: "Аналитик",
}

ROLE_BY_NAME = {
    name: role for role, name in ROLE_NAMES.items()
}
