import tkinter as tk
from datetime import datetime, timedelta, timezone
from tkinter import messagebox, ttk

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from analytics.analytical import (
    get_consumption_dynamics,
    get_consumption_structure,
    get_incident_ranking,
)
from core.models import User


class AnalyticsTab(ttk.Frame):
    def __init__(self, master, current_user: User) -> None:
        super().__init__(master, padding=10)
        self.current_user = current_user

        self._build_controls()
        self._build_chart()
        self._on_plot()

    def _build_controls(self) -> None:
        controls = ttk.Frame(self)
        controls.pack(fill=tk.X, pady=(0, 8))

        today = datetime.now(timezone.utc).date()

        ttk.Label(controls, text="с").pack(side=tk.LEFT)
        self.date_from_var = tk.StringVar(
            value=(today - timedelta(days=30)).strftime("%Y-%m-%d")
        )
        ttk.Entry(
            controls, textvariable=self.date_from_var, width=12
        ).pack(side=tk.LEFT, padx=(4, 6))

        ttk.Label(controls, text="по").pack(side=tk.LEFT)
        self.date_to_var = tk.StringVar(
            value=today.strftime("%Y-%m-%d")
        )
        ttk.Entry(
            controls, textvariable=self.date_to_var, width=12
        ).pack(side=tk.LEFT, padx=(4, 12))

        ttk.Button(
            controls, text="Построить", command=self._on_plot
        ).pack(side=tk.LEFT)

        self.status_var = tk.StringVar()
        ttk.Label(controls, textvariable=self.status_var).pack(
            side=tk.RIGHT
        )

    def _build_chart(self) -> None:
        chart_frame = ttk.Frame(self)
        chart_frame.pack(fill=tk.BOTH, expand=True)

        self.figure = Figure(figsize=(10, 9), dpi=100)
        self.ax_dynamics = self.figure.add_subplot(311)
        self.ax_structure = self.figure.add_subplot(312)
        self.ax_ranking = self.figure.add_subplot(313)

        self.canvas = FigureCanvasTkAgg(
            self.figure, master=chart_frame
        )
        self.canvas.get_tk_widget().pack(
            fill=tk.BOTH, expand=True
        )

    def _parse_dates(self):
        try:
            date_from = datetime.strptime(
                self.date_from_var.get().strip(), "%Y-%m-%d"
            ).replace(tzinfo=timezone.utc)
            date_to = datetime.strptime(
                self.date_to_var.get().strip(), "%Y-%m-%d"
            ).replace(tzinfo=timezone.utc)
        except ValueError:
            messagebox.showerror(
                "Параметры",
                "Даты должны быть в формате ГГГГ-ММ-ДД.",
            )
            return None

        if date_from > date_to:
            messagebox.showerror(
                "Параметры",
                "Дата начала больше даты окончания.",
            )
            return None

        return date_from, date_to

    def _on_plot(self) -> None:
        dates = self._parse_dates()
        if dates is None:
            return

        date_from, date_to = dates

        try:
            dynamics = get_consumption_dynamics(
                date_from, date_to
            )
            structure = get_consumption_structure(
                date_from, date_to
            )
            ranking = get_incident_ranking(
                date_from, date_to
            )
        except Exception as exc:
            messagebox.showerror(
                "Ошибка",
                f"Не удалось построить аналитику: {exc}",
            )
            return

        self._draw_dynamics(dynamics)
        self._draw_structure(structure)
        self._draw_ranking(ranking)

        self.figure.tight_layout()
        self.canvas.draw()
        self.status_var.set(
            f"Дни: {len(dynamics.rows)}, "
            f"ресурсы: {len(structure.rows)}, "
            f"помещения: {len(ranking.rows)}"
        )

    def _draw_dynamics(self, report) -> None:
        self.ax_dynamics.clear()

        dates = [row["Дата"] for row in report.rows]
        values = [float(row["Расход"] or 0) for row in report.rows]
        averages = [
            float(row["Среднее за 7 дней"] or 0)
            for row in report.rows
        ]

        self.ax_dynamics.plot(
            dates, values, marker="o", label="Расход"
        )
        self.ax_dynamics.plot(
            dates, averages, linestyle="--",
            label="Среднее за 7 дней"
        )
        self.ax_dynamics.set_title("Динамика потребления")
        self.ax_dynamics.set_ylabel("Расход")
        self.ax_dynamics.grid(True, linestyle="--", alpha=0.4)
        self.ax_dynamics.legend(loc="best", fontsize=8)
        self.ax_dynamics.tick_params(axis="x", rotation=30)

    def _draw_structure(self, report) -> None:
        self.ax_structure.clear()

        names = [row["Ресурс"] for row in report.rows]
        values = [
            float(row["Расход"] or 0) for row in report.rows
        ]

        self.ax_structure.bar(names, values)
        self.ax_structure.set_title("Структура потребления")
        self.ax_structure.set_ylabel("Расход")
        self.ax_structure.grid(
            True, axis="y", linestyle="--", alpha=0.4
        )

    def _draw_ranking(self, report) -> None:
        self.ax_ranking.clear()

        names = [row["Помещение"] for row in report.rows]
        values = [
            int(row["Инцидентов"] or 0) for row in report.rows
        ]

        self.ax_ranking.barh(names, values)
        self.ax_ranking.invert_yaxis()
        self.ax_ranking.set_title(
            "Рейтинг помещений по инцидентам"
        )
        self.ax_ranking.set_xlabel("Инцидентов")
        self.ax_ranking.grid(
            True, axis="x", linestyle="--", alpha=0.4
        )
