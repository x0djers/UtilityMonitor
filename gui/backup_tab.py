import threading
import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk

from sqlalchemy import select

from backup.service import create_backup
from core.database import get_session
from core.models import BackupLog, BackupStatusEnum, User


class BackupTab(ttk.Frame):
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

        self.backup_button = ttk.Button(
            toolbar,
            text="Создать резервную копию",
            command=self._on_create_backup,
        )
        self.backup_button.pack(side=tk.LEFT, padx=(6, 0))

        self.status_var = tk.StringVar()
        ttk.Label(toolbar, textvariable=self.status_var).pack(
            side=tk.RIGHT
        )

    def _build_table(self) -> None:
        table_frame = ttk.Frame(self)
        table_frame.pack(fill=tk.BOTH, expand=True)

        columns = (
            "id",
            "started_at",
            "finished_at",
            "status",
            "file_name",
            "size",
            "remote_path",
            "created_by",
            "message",
        )
        self.logs_tree = ttk.Treeview(
            table_frame,
            columns=columns,
            show="headings",
            selectmode="browse",
        )

        headings = {
            "id": ("ID", 50, tk.CENTER),
            "started_at": ("Начало", 140, tk.CENTER),
            "finished_at": ("Окончание", 140, tk.CENTER),
            "status": ("Статус", 100, tk.CENTER),
            "file_name": ("Файл", 220, tk.W),
            "size": ("Размер", 90, tk.CENTER),
            "remote_path": ("Удалённый путь", 260, tk.W),
            "created_by": ("Кто запустил", 120, tk.W),
            "message": ("Сообщение", 300, tk.W),
        }

        for column, (title, width, anchor) in headings.items():
            self.logs_tree.heading(column, text=title)
            self.logs_tree.column(
                column, width=width, anchor=anchor
            )

        scrollbar = ttk.Scrollbar(
            table_frame,
            orient=tk.VERTICAL,
            command=self.logs_tree.yview,
        )
        self.logs_tree.configure(yscrollcommand=scrollbar.set)

        self.logs_tree.pack(
            side=tk.LEFT, fill=tk.BOTH, expand=True
        )
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

    def refresh(self) -> None:
        try:
            with get_session() as session:
                logs = session.execute(
                    select(BackupLog)
                    .order_by(BackupLog.id.desc())
                    .limit(100)
                ).scalars().all()
        except Exception as exc:
            messagebox.showerror(
                "Ошибка",
                f"Не удалось загрузить журнал: {exc}",
            )
            return

        for item in self.logs_tree.get_children():
            self.logs_tree.delete(item)

        for log in logs:
            self.logs_tree.insert(
                "",
                tk.END,
                values=(
                    log.id,
                    self._format_time(log.started_at),
                    self._format_time(log.finished_at),
                    log.status.value,
                    log.file_name or "—",
                    self._format_size(log.size_bytes),
                    log.remote_path or "—",
                    log.created_by or "—",
                    log.message or "—",
                ),
            )

    def _format_time(self, value: datetime | None) -> str:
        if value is None:
            return "—"
        return value.strftime("%Y-%m-%d %H:%M:%S")

    def _format_size(self, size: int | None) -> str:
        if size is None:
            return "—"
        if size < 1024:
            return f"{size} Б"
        if size < 1024 * 1024:
            return f"{size / 1024:.1f} КБ"
        return f"{size / (1024 * 1024):.1f} МБ"

    def _on_create_backup(self) -> None:
        self.backup_button.config(state="disabled")
        self.status_var.set("Создание резервной копии...")

        thread = threading.Thread(
            target=self._run_backup,
            daemon=True,
        )
        thread.start()

    def _run_backup(self) -> None:
        try:
            log = create_backup(self.current_user.username)
        except Exception as exc:
            self.after(0, self._on_backup_error, str(exc))
            return

        self.after(0, self._on_backup_done, log)

    def _on_backup_done(self, log: BackupLog) -> None:
        self.backup_button.config(state="normal")
        self.refresh()

        if log.status == BackupStatusEnum.SUCCESS:
            self.status_var.set(f"Готово: {log.file_name}")
            messagebox.showinfo(
                "Резервное копирование",
                f"Копия создана и загружена:\n{log.remote_path}",
            )
        else:
            self.status_var.set("Ошибка резервного копирования")
            messagebox.showerror(
                "Резервное копирование",
                log.message or "Неизвестная ошибка",
            )

    def _on_backup_error(self, message: str) -> None:
        self.backup_button.config(state="normal")
        self.status_var.set("Ошибка")
        messagebox.showerror(
            "Резервное копирование", message
        )
