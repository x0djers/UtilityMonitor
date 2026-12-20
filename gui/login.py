import tkinter as tk
from tkinter import messagebox, ttk

from core.auth import authenticate
from core.models import User


class LoginWindow(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Вход в систему")
        self.geometry("360x230")
        self.resizable(False, False)

        self.current_user: User | None = None
        self.username_var = tk.StringVar()
        self.password_var = tk.StringVar()

        self._build_form()
        self.username_entry.focus_set()
        self.bind("<Return>", lambda event: self._on_login())

    def _build_form(self) -> None:
        frame = ttk.Frame(self, padding=20)
        frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(
            frame,
            text="Система учёта коммунальных ресурсов",
        ).pack(pady=(0, 15))

        ttk.Label(frame, text="Логин").pack(anchor=tk.W)
        self.username_entry = ttk.Entry(
            frame, textvariable=self.username_var
        )
        self.username_entry.pack(fill=tk.X, pady=(2, 10))

        ttk.Label(frame, text="Пароль").pack(anchor=tk.W)
        self.password_entry = ttk.Entry(
            frame, textvariable=self.password_var, show="*"
        )
        self.password_entry.pack(fill=tk.X, pady=(2, 15))

        ttk.Button(frame, text="Войти", command=self._on_login).pack(
            fill=tk.X
        )

    def _on_login(self) -> None:
        username = self.username_var.get().strip()
        password = self.password_var.get()

        if not username or not password:
            messagebox.showwarning(
                "Вход", "Введите логин и пароль."
            )
            return

        try:
            user = authenticate(username, password)
        except Exception as exc:
            messagebox.showerror(
                "Ошибка", f"Не удалось выполнить вход: {exc}"
            )
            return

        if user is None:
            messagebox.showerror(
                "Ошибка", "Неверный логин или пароль."
            )
            return

        self.current_user = user
        self.destroy()
