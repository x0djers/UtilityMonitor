import threading
import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from analytics.anomaly_detector import detect_anomalies
from core.database import get_session
from core.models import Device, Incident, StatusEnum, User


STATUS_TITLES = [
    "Все",
    StatusEnum.NEW.name,
    StatusEnum.IN_PROCESS.name,
    StatusEnum.RESOLVED.name,
    StatusEnum.IGNORED.name,
]


class IncidentsTab(ttk.Frame):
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

        self.analysis_button = ttk.Button(
            toolbar,
            text="Запустить анализ",
            command=self._on_run_analysis,
        )
        self.analysis_button.pack(side=tk.LEFT, padx=(6, 0))

        ttk.Label(toolbar, text="Статус:").pack(
            side=tk.LEFT, padx=(16, 4)
        )

        self.filter_var = tk.StringVar(value="Все")
        ttk.Combobox(
            toolbar,
            textvariable=self.filter_var,
            values=STATUS_TITLES,
            state="readonly",
            width=14,
        ).pack(side=tk.LEFT)

        self.info_var = tk.StringVar()
        ttk.Label(toolbar, textvariable=self.info_var).pack(
            side=tk.RIGHT
        )

    def _build_table(self) -> None:
        table_frame = ttk.Frame(self)
        table_frame.pack(fill=tk.BOTH, expand=True)

        columns = (
            "id",
            "device_id",
            "room",
            "type",
            "severity",
            "detection_time",
            "status",
            "resolution_time",
        )
        self.incidents_tree = ttk.Treeview(
            table_frame,
            columns=columns,
            show="headings",
            selectmode="browse",
        )

        headings = {
            "id": ("ID", 60, tk.CENTER),
            "device_id": ("Прибор", 80, tk.CENTER),
            "room": ("Помещение", 160, tk.W),
            "type": ("Тип инцидента", 230, tk.W),
            "severity": ("Серьёзность", 100, tk.CENTER),
            "detection_time": ("Обнаружен", 150, tk.CENTER),
            "status": ("Статус", 110, tk.CENTER),
            "resolution_time": ("Решён", 150, tk.CENTER),
        }

        for column, (title, width, anchor) in headings.items():
            self.incidents_tree.heading(column, text=title)
            self.incidents_tree.column(
                column, width=width, anchor=anchor
            )

        scrollbar = ttk.Scrollbar(
            table_frame,
            orient=tk.VERTICAL,
            command=self.incidents_tree.yview,
        )
        self.incidents_tree.configure(yscrollcommand=scrollbar.set)

        self.incidents_tree.pack(
            side=tk.LEFT, fill=tk.BOTH, expand=True
        )
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

    def refresh(self) -> None:
        stmt = (
            select(Incident)
            .options(
                joinedload(Incident.device).joinedload(Device.room),
                joinedload(Incident.incident_type),
            )
            .order_by(Incident.detection_time.desc())
            .limit(500)
        )

        status_title = self.filter_var.get()
        if status_title != "Все":
            stmt = stmt.where(
                Incident.status == StatusEnum[status_title]
            )

        try:
            with get_session() as session:
                incidents = session.execute(
                    stmt
                ).scalars().unique().all()
        except Exception as exc:
            messagebox.showerror(
                "Ошибка",
                f"Не удалось загрузить инциденты: {exc}",
            )
            return

        for item in self.incidents_tree.get_children():
            self.incidents_tree.delete(item)

        for incident in incidents:
            room_name = (
                incident.device.room.name
                if incident.device and incident.device.room
                else "—"
            )
            self.incidents_tree.insert(
                "",
                tk.END,
                values=(
                    incident.id,
                    incident.device_id,
                    room_name,
                    incident.incident_type.name,
                    incident.incident_type.severity.value,
                    self._format_time(incident.detection_time),
                    incident.status.value,
                    self._format_time(incident.resolution_time),
                ),
            )

        self.info_var.set(f"Инцидентов: {len(incidents)}")

    def _format_time(self, value: datetime | None) -> str:
        if value is None:
            return "—"
        return value.strftime("%Y-%m-%d %H:%M")

    def _on_run_analysis(self) -> None:
        self.analysis_button.config(state="disabled")
        self.info_var.set("Выполняется анализ...")

        thread = threading.Thread(
            target=self._run_analysis,
            daemon=True,
        )
        thread.start()

    def _run_analysis(self) -> None:
        try:
            incidents = detect_anomalies()
        except Exception as exc:
            self.after(0, self._on_analysis_error, str(exc))
            return

        self.after(0, self._on_analysis_done, len(incidents))

    def _on_analysis_done(self, count: int) -> None:
        self.analysis_button.config(state="normal")
        self.refresh()
        messagebox.showinfo(
            "Анализ инцидентов",
            f"Зарегистрировано новых инцидентов: {count}",
        )

    def _on_analysis_error(self, message: str) -> None:
        self.analysis_button.config(state="normal")
        self.info_var.set("Ошибка анализа")
        messagebox.showerror("Анализ инцидентов", message)
