import tkinter as tk
from tkinter import ttk
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from core.database import get_session
from core.models import Device, DeviceModel, Room


class UtilityMonitorApp(tk.Tk):
  def __init__(self) -> None:
    super().__init__()
    self.title("Система учёта и анализа коммунальных ресурсов")
    self.geometry("1040x660")
    self.minsize(840, 540)

    self._build_layout()
    self.refresh_devices()

  def _build_layout(self) -> None:
    """Создаёт верхнюю панель и блок вкладок."""
    header = ttk.Frame(self, padding=(12, 10, 12, 6))
    header.pack(fill=tk.X)

    self.notebook = ttk.Notebook(self)
    self.notebook.pack(fill=tk.BOTH, expand=True, padx=12, pady=(4, 12))

    self.devices_tab = ttk.Frame(self.notebook, padding=10)
    self.monitoring_tab = ttk.Frame(self.notebook, padding=10)
    self.incidents_tab = ttk.Frame(self.notebook, padding=10)

    self.notebook.add(self.devices_tab, text="Приборы")
    self.notebook.add(self.monitoring_tab, text="Мониторинг")
    self.notebook.add(self.incidents_tab, text="Инциденты")

    self._build_devices_tab()
    self._build_monitoring_tab()
    self._build_incidents_tab()

  def _build_devices_tab(self) -> None:
    """Создаёт панель управления и таблицу приборов учёта."""
    toolbar = ttk.Frame(self.devices_tab)
    toolbar.pack(fill=tk.X, pady=(0, 8))

    ttk.Button(
        toolbar,
        text="Обновить список",
        command=self.refresh_devices,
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

  def refresh_devices(self) -> None:
    """Загружает приборы учёта из БД и обновляет таблицу."""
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
      room_name = device.room.name if (isinstance(device.room, Room)
                                       and device.room) else "—"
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
    ttk.Label(
        self.monitoring_tab,
        text="Показания",
    ).pack(anchor=tk.W)

  def _build_incidents_tab(self) -> None:
    ttk.Label(
        self.incidents_tab,
        text="Инциденты",
    ).pack(anchor=tk.W)


def run_gui() -> None:
  app = UtilityMonitorApp()
  app.mainloop()


if __name__ == "__main__":
  run_gui()