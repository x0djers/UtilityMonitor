import tkinter as tk
from tkinter import ttk
from sqlalchemy import select
from matplotlib.figure import Figure
from sqlalchemy.orm import joinedload
from datetime import datetime, timedelta, timezone
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

from core.auth import has_permission
from core.database import get_session
from core.models import Device, DeviceModel, Measurement, Room, User
from gui.admin_tab import AdminTab
from gui.backup_tab import BackupTab
from gui.dialogs import PasswordDialog
from gui.login import LoginWindow
from gui.reports_tab import ReportsTab
from gui.roles import ROLE_NAMES


class UtilityMonitorApp(tk.Tk):
  def __init__(self, current_user: User) -> None:
    super().__init__()
    self.title("Система учёта и анализа коммунальных ресурсов")
    self.geometry("1080x720")
    self.minsize(840, 540)

    self.current_user = current_user
    self.logout_requested = False
    self._device_choices: dict[str, int] = {}

    self._build_layout()
    self.refresh_devices()
    self.refresh_device_selector()

  def _build_layout(self) -> None:
    header = ttk.Frame(self, padding=(12, 10, 12, 6))
    header.pack(fill=tk.X)

    role_name = ROLE_NAMES.get(
        self.current_user.role, self.current_user.role.value
    )
    ttk.Label(
        header,
        text=f"{self.current_user.full_name} ({role_name})",
    ).pack(side=tk.LEFT)

    ttk.Button(
        header,
        text="Выйти",
        command=self._on_logout,
    ).pack(side=tk.RIGHT)

    ttk.Button(
        header,
        text="Сменить пароль",
        command=self._on_change_password,
    ).pack(side=tk.RIGHT, padx=(0, 6))

    self.notebook = ttk.Notebook(self)
    self.notebook.pack(fill=tk.BOTH, expand=True, padx=12, pady=(4, 12))

    self.devices_tab = ttk.Frame(self.notebook, padding=10)
    self.monitoring_tab = ttk.Frame(self.notebook, padding=10)
    self.incidents_tab = ttk.Frame(self.notebook, padding=10)

    self.notebook.add(self.devices_tab, text="Приборы")
    self.notebook.add(self.monitoring_tab, text="Мониторинг")
    if has_permission(self.current_user, "edit_incidents"):
      self.notebook.add(self.incidents_tab, text="Инциденты")
    if has_permission(self.current_user, "view_reports"):
      self.reports_tab = ReportsTab(self.notebook, self.current_user)
      self.notebook.add(self.reports_tab, text="Отчёты")
    if has_permission(self.current_user, "manage_backups"):
      self.backup_tab = BackupTab(self.notebook, self.current_user)
      self.notebook.add(self.backup_tab, text="Резервные копии")
    if has_permission(self.current_user, "manage_users"):
      self.admin_tab = AdminTab(self.notebook, self.current_user)
      self.notebook.add(self.admin_tab, text="Администрирование")

    self._build_devices_tab()
    self._build_monitoring_tab()
    self._build_incidents_tab()

  def _build_devices_tab(self) -> None:
    toolbar = ttk.Frame(self.devices_tab)
    toolbar.pack(fill=tk.X, pady=(0, 8))

    ttk.Button(
        toolbar,
        text="Обновить список",
        command=self._on_refresh_devices_click,
    ).pack(side=tk.LEFT)

    self.devices_count_var = tk.StringVar(value="Приборов: 0")
    ttk.Label(toolbar, textvariable=self.devices_count_var).pack(
        side=tk.RIGHT
    )

    table_frame = ttk.Frame(self.devices_tab)
    table_frame.pack(fill=tk.BOTH, expand=True)

    columns = ("id", "room", "model", "resource", "unit", "install_date")
    self.devices_tree = ttk.Treeview(
        table_frame,
        columns=columns,
        show="headings",
        selectmode="browse",
    )

    headings = {
        "id": ("ID", 60, tk.CENTER),
        "room": ("Помещение", 180, tk.W),
        "model": ("Модель прибора", 240, tk.W),
        "resource": ("Ресурс", 170, tk.W),
        "unit": ("Ед. изм.", 90, tk.CENTER),
        "install_date": ("Дата установки", 150, tk.CENTER),
    }

    for col, (title, width, anchor) in headings.items():
      self.devices_tree.heading(col, text=title)
      self.devices_tree.column(col, width=width, anchor=anchor)

    scrollbar = ttk.Scrollbar(
        table_frame,
        orient=tk.VERTICAL,
        command=self.devices_tree.yview,
    )
    self.devices_tree.configure(yscrollcommand=scrollbar.set)

    self.devices_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

  def _on_refresh_devices_click(self) -> None:
    self.refresh_devices()
    self.refresh_device_selector()

  def _on_logout(self) -> None:
    self.logout_requested = True
    self.destroy()

  def _on_change_password(self) -> None:
    PasswordDialog(self, self.current_user)

  def refresh_devices(self) -> None:
    for row_id in self.devices_tree.get_children():
      self.devices_tree.delete(row_id)

    stmt = (
        select(Device)
        .options(
            joinedload(Device.room),
            joinedload(Device.model).joinedload(DeviceModel.resource_type),
        )
        .order_by(Device.id)
    )

    with get_session() as session:
      devices = session.execute(stmt).scalars().unique().all()

    for device in devices:
      room_name = (
          device.room.name
          if (isinstance(device.room, Room) and device.room)
          else "—"
      )
      model_label = "—"
      resource_name = "—"
      unit_name = "—"

      if device.model:
        manufacturer = getattr(device.model, "manufacturer", "") or ""
        model_name = getattr(device.model, "name", "") or ""
        model_label = f"{manufacturer} {model_name}".strip() or "—"

        resource = getattr(device.model, "resource_type", None)
        if resource:
          resource_name = getattr(resource, "name", "—")
          unit_name = getattr(resource, "unit", "—")

      install_date = (
          device.install_date.strftime("%Y-%m-%d")
          if getattr(device, "install_date", None)
          else "—"
      )

      self.devices_tree.insert(
          "",
          tk.END,
          values=(
              device.id,
              room_name,
              model_label,
              resource_name,
              unit_name,
              install_date,
          ),
      )

    self.devices_count_var.set(f"Приборов: {len(devices)}")

  def _build_monitoring_tab(self) -> None:
    controls = ttk.Frame(self.monitoring_tab)
    controls.pack(fill=tk.X, pady=(0, 8))

    ttk.Label(controls, text="Прибор:").pack(side=tk.LEFT, padx=(0, 6))

    self.device_var = tk.StringVar()
    self.device_combo = ttk.Combobox(
        controls,
        textvariable=self.device_var,
        state="readonly",
        width=42,
    )
    self.device_combo.pack(side=tk.LEFT, padx=(0, 12))

    ttk.Label(controls, text="Период (ч):").pack(side=tk.LEFT, padx=(0, 6))
    self.hours_var = tk.StringVar(value="24")
    self.hours_combo = ttk.Combobox(
        controls,
        textvariable=self.hours_var,
        values=("6", "12", "24", "72", "168"),
        state="readonly",
        width=7,
    )
    self.hours_combo.pack(side=tk.LEFT, padx=(0, 12))

    ttk.Button(
        controls,
        text="Построить график",
        command=self.plot_selected_device,
    ).pack(side=tk.LEFT)

    self.monitoring_status_var = tk.StringVar(value="")
    ttk.Label(controls, textvariable=self.monitoring_status_var).pack(
        side=tk.RIGHT
    )

    chart_frame = ttk.Frame(self.monitoring_tab)
    chart_frame.pack(fill=tk.BOTH, expand=True)

    self.figure = Figure(figsize=(8, 4.5), dpi=100)
    self.ax = self.figure.add_subplot(111)
    self._draw_empty_chart("Выберите прибор и нажмите «Построить график»")

    self.canvas = FigureCanvasTkAgg(self.figure, master=chart_frame)
    self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

  def refresh_device_selector(self) -> None:
    stmt = (
        select(Device)
        .options(
            joinedload(Device.room),
            joinedload(Device.model).joinedload(DeviceModel.resource_type),
        )
        .order_by(Device.id)
    )

    with get_session() as session:
      devices = session.execute(stmt).scalars().unique().all()

    self._device_choices.clear()
    labels: list[str] = []

    for device in devices:
      room_name = device.room.name if device.room else "Помещение"
      resource_name = (
          device.model.resource_type.name
          if device.model and device.model.resource_type
          else "Ресурс"
      )
      label = f"#{device.id} — {room_name} ({resource_name})"
      self._device_choices[label] = device.id
      labels.append(label)

    self.device_combo["values"] = labels
    if labels and self.device_var.get() not in self._device_choices:
      self.device_combo.current(0)

  def _draw_empty_chart(self, message: str) -> None:
    self.ax.clear()
    self.ax.text(
        0.5,
        0.5,
        message,
        ha="center",
        va="center",
        transform=self.ax.transAxes,
    )
    self.ax.set_xticks([])
    self.ax.set_yticks([])

  def plot_selected_device(self) -> None:
    selected_label = self.device_var.get()
    device_id = self._device_choices.get(selected_label)
    if device_id is None:
      self._draw_empty_chart("Нет доступных приборов для отображения")
      self.canvas.draw()
      return

    try:
      hours = int(self.hours_var.get())
    except ValueError:
      hours = 24

    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    stmt = (
        select(Measurement)
        .where(
            Measurement.device_id == device_id,
            Measurement.time >= cutoff,
        )
        .order_by(Measurement.time.asc())
    )

    with get_session() as session:
      rows = session.execute(stmt).scalars().all()

    self.ax.clear()
    self.ax.set_xticks([])
    self.ax.set_yticks([])

    if not rows:
      self._draw_empty_chart(
          f"Нет показаний для прибора #{device_id} за последние {hours} ч"
      )
      self.monitoring_status_var.set("Точек: 0")
      self.canvas.draw()
      return

    timestamps = [row.time for row in rows]
    values = [row.value for row in rows]

    self.ax.plot(timestamps, values, marker="o", linewidth=2, markersize=4)
    self.ax.set_title(f"{selected_label} — за {hours} ч")
    self.ax.set_xlabel("Время")
    self.ax.set_ylabel("Показание")
    self.ax.grid(True, linestyle="--", alpha=0.4)
    self.figure.autofmt_xdate()
    self.figure.tight_layout()

    self.monitoring_status_var.set(f"Точек: {len(rows)}")
    self.canvas.draw()

  def _build_incidents_tab(self) -> None:
    ttk.Label(
        self.incidents_tab,
        text="Инциденты",
    ).pack(anchor=tk.W)


def run_gui() -> None:
  while True:
    login = LoginWindow()
    login.mainloop()

    if login.current_user is None:
      break

    app = UtilityMonitorApp(login.current_user)
    app.mainloop()

    if not app.logout_requested:
      break


if __name__ == "__main__":
  run_gui()