import tkinter as tk
from tkinter import messagebox, ttk

from sqlalchemy import select

from core.models import User
from gui.roles import ROLE_NAMES
from gui.dialogs import UserDialog
from core.auth import set_user_active
from core.database import get_session


class AdminTab(ttk.Frame):
    def __init__(self, master, current_user: User) -> None:
        super().__init__(master, padding=10)
        self.current_user = current_user

        self._build_toolbar()
        self._build_table()
        self.refresh()

    def _build_toolbar(self) -> None:
        toolbar = ttk.Frame(self)
        toolbar.pack(fill=tk.X, pady=(0, 8))

        ttk.Button(
            toolbar, text="Обновить", command=self.refresh
        ).pack(side=tk.LEFT)

        ttk.Button(
            toolbar,
            text="Создать пользователя",
            command=self._on_create_user,
        ).pack(side=tk.LEFT, padx=(6, 0))

        ttk.Button(
            toolbar,
            text="Блокировать / Разблокировать",
            command=self._on_toggle_active,
        ).pack(side=tk.LEFT, padx=(6, 0))

    def _build_table(self) -> None:
        table_frame = ttk.Frame(self)
        table_frame.pack(fill=tk.BOTH, expand=True)

        columns = (
            "id",
            "username",
            "full_name",
            "role",
            "active",
            "last_login",
        )
        self.users_tree = ttk.Treeview(
            table_frame,
            columns=columns,
            show="headings",
            selectmode="browse",
        )

        headings = {
            "id": ("ID", 50, tk.CENTER),
            "username": ("Логин", 130, tk.W),
            "full_name": ("ФИО", 240, tk.W),
            "role": ("Роль", 140, tk.W),
            "active": ("Активен", 90, tk.CENTER),
            "last_login": ("Последний вход", 150, tk.CENTER),
        }

        for column, (title, width, anchor) in headings.items():
            self.users_tree.heading(column, text=title)
            self.users_tree.column(
                column, width=width, anchor=anchor
            )

        scrollbar = ttk.Scrollbar(
            table_frame,
            orient=tk.VERTICAL,
            command=self.users_tree.yview,
        )
        self.users_tree.configure(yscrollcommand=scrollbar.set)

        self.users_tree.pack(
            side=tk.LEFT, fill=tk.BOTH, expand=True
        )
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

    def refresh(self) -> None:
        try:
            with get_session() as session:
                users = session.execute(
                    select(User).order_by(User.id)
                ).scalars().all()
        except Exception as exc:
            messagebox.showerror(
                "Ошибка", f"Не удалось загрузить пользователей: {exc}"
            )
            return

        for item in self.users_tree.get_children():
            self.users_tree.delete(item)

        for user in users:
            role_name = ROLE_NAMES.get(
                user.role, user.role.value
            )
            active = "Да" if user.is_active else "Нет"
            last_login = (
                user.last_login.strftime("%Y-%m-%d %H:%M")
                if user.last_login
                else "—"
            )

            self.users_tree.insert(
                "",
                tk.END,
                values=(
                    user.id,
                    user.username,
                    user.full_name,
                    role_name,
                    active,
                    last_login,
                ),
            )

    def _selected_user(self):
        selection = self.users_tree.selection()
        if not selection:
            return None

        values = self.users_tree.item(selection[0], "values")
        return int(values[0]), values[4] == "Да"

    def _on_create_user(self) -> None:
        UserDialog(self, self.current_user, self.refresh)

    def _on_toggle_active(self) -> None:
        selected = self._selected_user()
        if selected is None:
            messagebox.showwarning(
                "Пользователи", "Выберите пользователя."
            )
            return

        user_id, is_active = selected

        try:
            changed = set_user_active(
                self.current_user.id,
                user_id,
                not is_active,
            )
        except Exception as exc:
            messagebox.showerror(
                "Ошибка", f"Не удалось изменить статус: {exc}"
            )
            return

        if not changed:
            messagebox.showerror(
                "Ошибка",
                "Не удалось изменить статус. "
                "Нельзя блокировать самого себя.",
            )
            return

        self.refresh()
