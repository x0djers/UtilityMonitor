import tkinter as tk
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from sqlalchemy import select

from core.database import get_session
from core.models import ResourceType, Room, User
from reports.export import export_csv, export_xlsx
from reports.queries import (
    ReportResult,
    consumption_report,
    daily_consumption_report,
    expiring_devices_report,
    incidents_report,
    service_works_report,
)


REPORT_TITLES = [
    "Потребление и начисления",
    "Инциденты по типам",
    "Приборы с истекающим сроком службы",
    "Динамика потребления по дням",
    "Сервисные работы",
]


class ReportsTab(ttk.Frame):
    def __init__(self, master, current_user: User) -> None:
        super().__init__(master, padding=10)
        self.current_user = current_user
        self.current_result: ReportResult | None = None
        self._room_choices: dict[str, int | None] = {"Все": None}
        self._resource_choices: dict[str, int | None] = {"Все": None}

        self._build_controls()
        self._build_table()
        self._load_filters()

    def _build_controls(self) -> None:
        top = ttk.Frame(self)
        top.pack(fill=tk.X, pady=(0, 6))

        ttk.Label(top, text="Отчёт:").pack(side=tk.LEFT)
        self.report_var = tk.StringVar(value=REPORT_TITLES[0])
        ttk.Combobox(
            top,
            textvariable=self.report_var,
            values=REPORT_TITLES,
            state="readonly",
            width=32,
        ).pack(side=tk.LEFT, padx=(4, 12))

        ttk.Label(top, text="с").pack(side=tk.LEFT)
        today = datetime.now(timezone.utc).date()
        self.date_from_var = tk.StringVar(
            value=(today - timedelta(days=30)).strftime("%Y-%m-%d")
        )
        self.date_to_var = tk.StringVar(
            value=today.strftime("%Y-%m-%d")
        )
        ttk.Entry(
            top, textvariable=self.date_from_var, width=12
        ).pack(side=tk.LEFT, padx=(4, 6))
        ttk.Label(top, text="по").pack(side=tk.LEFT)
        ttk.Entry(
            top, textvariable=self.date_to_var, width=12
        ).pack(side=tk.LEFT, padx=(4, 12))

        ttk.Button(
            top, text="Сформировать", command=self._on_build
        ).pack(side=tk.LEFT)

        self.status_var = tk.StringVar()
        ttk.Label(top, textvariable=self.status_var).pack(
            side=tk.RIGHT
        )

        filters = ttk.Frame(self)
        filters.pack(fill=tk.X, pady=(0, 8))

        ttk.Label(filters, text="Помещение:").pack(side=tk.LEFT)
        self.room_var = tk.StringVar(value="Все")
        self.room_combo = ttk.Combobox(
            filters,
            textvariable=self.room_var,
            values=list(self._room_choices),
            state="readonly",
            width=18,
        )
        self.room_combo.pack(side=tk.LEFT, padx=(4, 10))

        ttk.Label(filters, text="Серьёзность:").pack(side=tk.LEFT)
        self.severity_var = tk.StringVar(value="Все")
        ttk.Combobox(
            filters,
            textvariable=self.severity_var,
            values=["Все", "INFO", "WARNING", "CRITICAL"],
            state="readonly",
            width=12,
        ).pack(side=tk.LEFT, padx=(4, 10))

        ttk.Label(filters, text="Ресурс:").pack(side=tk.LEFT)
        self.resource_var = tk.StringVar(value="Все")
        self.resource_combo = ttk.Combobox(
            filters,
            textvariable=self.resource_var,
            values=list(self._resource_choices),
            state="readonly",
            width=20,
        )
        self.resource_combo.pack(side=tk.LEFT, padx=(4, 10))

        ttk.Label(filters, text="Срок, дней:").pack(side=tk.LEFT)
        self.days_var = tk.StringVar(value="3650")
        ttk.Combobox(
            filters,
            textvariable=self.days_var,
            values=["30", "90", "365", "3650"],
            state="readonly",
            width=7,
        ).pack(side=tk.LEFT, padx=(4, 10))

        ttk.Label(filters, text="Мин. работ:").pack(side=tk.LEFT)
        self.min_count_var = tk.StringVar(value="1")
        ttk.Combobox(
            filters,
            textvariable=self.min_count_var,
            values=["1", "5", "10"],
            state="readonly",
            width=6,
        ).pack(side=tk.LEFT, padx=(4, 10))

        ttk.Button(
            filters, text="Экспорт CSV", command=self._on_export_csv
        ).pack(side=tk.RIGHT)
        ttk.Button(
            filters, text="Экспорт XLSX", command=self._on_export_xlsx
        ).pack(side=tk.RIGHT, padx=(0, 6))

    def _build_table(self) -> None:
        table_frame = ttk.Frame(self)
        table_frame.pack(fill=tk.BOTH, expand=True)

        self.report_tree = ttk.Treeview(
            table_frame, show="headings"
        )
        scrollbar = ttk.Scrollbar(
            table_frame,
            orient=tk.VERTICAL,
            command=self.report_tree.yview,
        )
        self.report_tree.configure(yscrollcommand=scrollbar.set)

        self.report_tree.pack(
            side=tk.LEFT, fill=tk.BOTH, expand=True
        )
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

    def _load_filters(self) -> None:
        try:
            with get_session() as session:
                rooms = session.execute(
                    select(Room).order_by(Room.name)
                ).scalars().all()
                resources = session.execute(
                    select(ResourceType).order_by(ResourceType.name)
                ).scalars().all()
        except Exception as exc:
            messagebox.showerror(
                "Ошибка",
                f"Не удалось загрузить фильтры: {exc}",
            )
            return

        for room in rooms:
            self._room_choices[room.name] = room.id
        self.room_combo["values"] = list(self._room_choices)
        self.room_combo.current(0)

        for resource in resources:
            label = f"{resource.name} ({resource.unit})"
            self._resource_choices[label] = resource.id
        self.resource_combo["values"] = list(
            self._resource_choices
        )
        self.resource_combo.current(0)

    def _parse_dates(self):
        try:
            date_from = datetime.strptime(
                self.date_from_var.get().strip(), "%Y-%m-%d"
            ).replace(tzinfo=timezone.utc)
            date_to = datetime.strptime(
                self.date_to_var.get().strip(), "%Y-%m-%d"
            ).replace(tzinfo=timezone.utc) + timedelta(days=1)
        except ValueError:
            messagebox.showerror(
                "Параметры",
                "Даты должны быть в формате ГГГГ-ММ-ДД.",
            )
            return None

        if date_from >= date_to:
            messagebox.showerror(
                "Параметры",
                "Дата начала больше даты окончания.",
            )
            return None

        return date_from, date_to

    def _on_build(self) -> None:
        dates = self._parse_dates()
        if dates is None:
            return

        date_from, date_to = dates
        room_id = self._room_choices.get(self.room_var.get())
        resource_id = self._resource_choices.get(
            self.resource_var.get()
        )
        severity = (
            None
            if self.severity_var.get() == "Все"
            else self.severity_var.get()
        )

        try:
            days = int(self.days_var.get())
            min_count = int(self.min_count_var.get())
        except ValueError:
            messagebox.showerror(
                "Параметры",
                "Проверьте числовые параметры.",
            )
            return

        title = self.report_var.get()

        try:
            if title == REPORT_TITLES[0]:
                result = consumption_report(
                    date_from, date_to, room_id
                )
            elif title == REPORT_TITLES[1]:
                result = incidents_report(
                    date_from,
                    date_to,
                    severity,
                    room_id,
                    min_count,
                )
            elif title == REPORT_TITLES[2]:
                result = expiring_devices_report(days)
            elif title == REPORT_TITLES[3]:
                result = daily_consumption_report(
                    date_from, date_to, resource_id
                )
            else:
                result = service_works_report(
                    date_from, date_to, min_count
                )
        except Exception as exc:
            messagebox.showerror(
                "Ошибка",
                f"Не удалось сформировать отчёт: {exc}",
            )
            return

        self.current_result = result
        self._populate_tree(result)
        self.status_var.set(
            f"{result.title}: {len(result.rows)} строк"
        )

    def _populate_tree(self, result: ReportResult) -> None:
        for item in self.report_tree.get_children():
            self.report_tree.delete(item)

        column_ids = [
            f"c{index}" for index in range(len(result.columns))
        ]
        self.report_tree["columns"] = column_ids

        for column_id, title in zip(column_ids, result.columns):
            self.report_tree.heading(column_id, text=title)
            self.report_tree.column(
                column_id, width=140, anchor=tk.W
            )

        for row in result.rows:
            values = [
                self._format_value(row.get(column))
                for column in result.columns
            ]
            self.report_tree.insert("", tk.END, values=values)

    def _format_value(self, value):
        if value is None:
            return "—"
        if isinstance(value, Decimal):
            return str(value)
        if isinstance(value, datetime):
            return value.strftime("%Y-%m-%d %H:%M")
        return str(value)

    def _export(self, extension: str) -> None:
        if self.current_result is None:
            messagebox.showwarning(
                "Экспорт", "Сначала сформируйте отчёт."
            )
            return

        output_dir = Path("reports")
        output_dir.mkdir(exist_ok=True)

        initial_name = (
            "report_"
            + datetime.now().strftime("%Y%m%d_%H%M%S")
            + f".{extension}"
        )

        path_text = filedialog.asksaveasfilename(
            parent=self,
            initialdir=str(output_dir),
            initialfile=initial_name,
            defaultextension=f".{extension}",
            filetypes=[
                (f"{extension.upper()} файлы", f"*.{extension}")
            ],
        )
        if not path_text:
            return

        path = Path(path_text)
        user = (
            f"{self.current_user.full_name} "
            f"({self.current_user.username})"
        )

        try:
            if extension == "csv":
                export_csv(self.current_result, path, user)
            else:
                export_xlsx(self.current_result, path, user)
        except Exception as exc:
            messagebox.showerror(
                "Ошибка",
                f"Не удалось сохранить отчёт: {exc}",
            )
            return

        messagebox.showinfo(
            "Экспорт", f"Отчёт сохранён:\n{path}"
        )

    def _on_export_csv(self) -> None:
        self._export("csv")

    def _on_export_xlsx(self) -> None:
        self._export("xlsx")
