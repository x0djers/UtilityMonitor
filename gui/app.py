import tkinter as tk
from tkinter import ttk


class UtilityMonitorApp(tk.Tk):
  """Главное окно системы учёта и анализа коммунальных ресурсов."""

  def __init__(self) -> None:
    super().__init__()
    self.title("Система учёта и анализа коммунальных ресурсов")
    self.geometry("1000x650")
    self.minsize(820, 520)

    self._build_layout()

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
    ttk.Label(
        self.devices_tab,
        text="Приборы",
    ).pack(anchor=tk.W)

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