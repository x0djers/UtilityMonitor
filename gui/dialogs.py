import tkinter as tk
from tkinter import messagebox, ttk

from core.models import User, UserRoleEnum
from gui.roles import ROLE_BY_NAME, ROLE_NAMES
from core.auth import change_password, create_user


class UserDialog(tk.Toplevel):
    def __init__(
        self,
        parent,
        current_user: User,
        on_saved,
    ) -> None:
        super().__init__(parent)
        self.current_user = current_user
        self.on_saved = on_saved

        self.title("Новый пользователь")
        self.geometry("360x320")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        self.username_var = tk.StringVar()
        self.full_name_var = tk.StringVar()
        self.password_var = tk.StringVar()
        self.role_var = tk.StringVar(
            value=ROLE_NAMES[UserRoleEnum.OPERATOR]
        )

        self._build_form()
        self.username_entry.focus_set()

    def _build_form(self) -> None:
        frame = ttk.Frame(self, padding=20)
        frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(frame, text="Логин").pack(anchor=tk.W)
        self.username_entry = ttk.Entry(
            frame, textvariable=self.username_var
        )
        self.username_entry.pack(fill=tk.X, pady=(2, 10))

        ttk.Label(frame, text="ФИО").pack(anchor=tk.W)
        ttk.Entry(frame, textvariable=self.full_name_var).pack(
            fill=tk.X, pady=(2, 10)
        )

        ttk.Label(frame, text="Пароль").pack(anchor=tk.W)
        ttk.Entry(
            frame, textvariable=self.password_var, show="*"
        ).pack(fill=tk.X, pady=(2, 10))

        ttk.Label(frame, text="Роль").pack(anchor=tk.W)
        ttk.Combobox(
            frame,
            textvariable=self.role_var,
            values=list(ROLE_NAMES.values()),
            state="readonly",
        ).pack(fill=tk.X, pady=(2, 15))

        buttons = ttk.Frame(frame)
        buttons.pack(fill=tk.X)

        ttk.Button(
            buttons, text="Создать", command=self._on_save
        ).pack(side=tk.RIGHT)
        ttk.Button(
            buttons, text="Отмена", command=self.destroy
        ).pack(side=tk.RIGHT, padx=(0, 6))

    def _on_save(self) -> None:
        role = ROLE_BY_NAME.get(self.role_var.get())
        if role is None:
            messagebox.showerror("Ошибка", "Выберите роль.")
            return

        try:
            user = create_user(
                self.current_user.id,
                self.username_var.get(),
                self.password_var.get(),
                self.full_name_var.get(),
                role,
            )
        except Exception as exc:
            messagebox.showerror(
                "Ошибка", f"Не удалось создать пользователя: {exc}"
            )
            return

        if user is None:
            messagebox.showerror(
                "Ошибка",
                "Проверьте логин, ФИО и пароль "
                "(не менее 8 символов).",
            )
            return

        self.on_saved()
        self.destroy()


class PasswordDialog(tk.Toplevel):
    def __init__(self, parent, current_user: User) -> None:
        super().__init__(parent)
        self.current_user = current_user

        self.title("Смена пароля")
        self.geometry("360x260")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        self.old_var = tk.StringVar()
        self.new_var = tk.StringVar()
        self.confirm_var = tk.StringVar()

        self._build_form()
        self.old_entry.focus_set()

    def _build_form(self) -> None:
        frame = ttk.Frame(self, padding=20)
        frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(frame, text="Текущий пароль").pack(anchor=tk.W)
        self.old_entry = ttk.Entry(
            frame, textvariable=self.old_var, show="*"
        )
        self.old_entry.pack(fill=tk.X, pady=(2, 10))

        ttk.Label(frame, text="Новый пароль").pack(anchor=tk.W)
        ttk.Entry(
            frame, textvariable=self.new_var, show="*"
        ).pack(fill=tk.X, pady=(2, 10))

        ttk.Label(frame, text="Повторите новый пароль").pack(
            anchor=tk.W
        )
        ttk.Entry(
            frame, textvariable=self.confirm_var, show="*"
        ).pack(fill=tk.X, pady=(2, 15))

        buttons = ttk.Frame(frame)
        buttons.pack(fill=tk.X)

        ttk.Button(
            buttons, text="Сохранить", command=self._on_save
        ).pack(side=tk.RIGHT)
        ttk.Button(
            buttons, text="Отмена", command=self.destroy
        ).pack(side=tk.RIGHT, padx=(0, 6))

    def _on_save(self) -> None:
        old_password = self.old_var.get()
        new_password = self.new_var.get()
        confirm = self.confirm_var.get()

        if not old_password or not new_password:
            messagebox.showwarning(
                "Пароль", "Заполните все поля."
            )
            return

        if new_password != confirm:
            messagebox.showerror(
                "Пароль", "Новые пароли не совпадают."
            )
            return

        if len(new_password) < 8:
            messagebox.showerror(
                "Пароль",
                "Пароль должен содержать не менее 8 символов.",
            )
            return

        try:
            changed = change_password(
                self.current_user.id,
                old_password,
                new_password,
            )
        except Exception as exc:
            messagebox.showerror(
                "Ошибка", f"Не удалось изменить пароль: {exc}"
            )
            return

        if not changed:
            messagebox.showerror(
                "Пароль", "Неверный текущий пароль."
            )
            return

        messagebox.showinfo("Пароль", "Пароль изменён.")
        self.destroy()
