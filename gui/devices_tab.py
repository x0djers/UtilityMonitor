import tkinter as tk
from datetime import datetime, time, timezone
from tkinter import messagebox, ttk

from sqlalchemy import func, or_, select
from sqlalchemy.orm import joinedload

from core.auth import has_permission
from core.database import get_session
from core.models import Device, DeviceModel, ResourceType, Room, User


PAGE_SIZE = 5


class DeviceDialog(tk.Toplevel):
    def __init__(
        self,
        parent,
        rooms: dict[str, int],
        models: dict[str, int],
        device_id: int | None,
        on_saved,
    ) -> None:
        super().__init__(parent)
        self.rooms = rooms
        self.models = models
        self.device_id = device_id
        self.on_saved = on_saved

        self.room_var = tk.StringVar()
        self.model_var = tk.StringVar()
        self.date_var = tk.StringVar()

        self.title(
            "Новый прибор"
            if device_id is None
            else "Редактирование прибора"
        )
        self.geometry("380x280")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        if not self._load_current():
            return

        self._build_form()

    def _load_current(self) -> bool:
        if self.device_id is None:
            self.room_var.set(next(iter(self.rooms)))
            self.model_var.set(next(iter(self.models)))
            self.date_var.set(
                datetime.now(timezone.utc).strftime("%Y-%m-%d")
            )
            return True

        with get_session() as session:
            device = session.get(Device, self.device_id)

        if device is None:
            messagebox.showerror(
                "Ошибка", "Прибор не найден."
            )
            self.destroy()
            return False

        room_label = next(
            (
                label
                for label, room_id in self.rooms.items()
                if room_id == device.room_id
            ),
            next(iter(self.rooms)),
        )
        model_label = next(
            (
                label
                for label, model_id in self.models.items()
                if model_id == device.model_id
            ),
            next(iter(self.models)),
        )

        self.room_var.set(room_label)
        self.model_var.set(model_label)
        self.date_var.set(
            device.install_date.strftime("%Y-%m-%d")
        )
        return True

    def _build_form(self) -> None:
        frame = ttk.Frame(self, padding=20)
        frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(frame, text="Помещение").pack(anchor=tk.W)
        ttk.Combobox(
            frame,
            textvariable=self.room_var,
            values=list(self.rooms),
            state="readonly",
        ).pack(fill=tk.X, pady=(2, 10))

        ttk.Label(frame, text="Модель прибора").pack(anchor=tk.W)
        ttk.Combobox(
            frame,
            textvariable=self.model_var,
            values=list(self.models),
            state="readonly",
        ).pack(fill=tk.X, pady=(2, 10))

        ttk.Label(frame, text="Дата установки").pack(anchor=tk.W)
        ttk.Entry(
            frame, textvariable=self.date_var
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
        room_id = self.rooms.get(self.room_var.get())
        model_id = self.models.get(self.model_var.get())

        if room_id is None or model_id is None:
            messagebox.showerror(
                "Ошибка", "Выберите помещение и модель."
            )
            return

        try:
            install_date = datetime.strptime(
                self.date_var.get().strip(), "%Y-%m-%d"
            ).replace(tzinfo=timezone.utc)
            install_date = datetime.combine(
                install_date.date(), time.min, tzinfo=timezone.utc
            )
        except ValueError:
            messagebox.showerror(
                "Ошибка",
                "Дата должна быть в формате ГГГГ-ММ-ДД.",
            )
            return

        try:
            with get_session() as session:
                if self.device_id is None:
                    session.add(
                        Device(
                            room_id=room_id,
                            model_id=model_id,
                            install_date=install_date,
                        )
                    )
                else:
                    device = session.get(
                        Device, self.device_id
                    )
                    if device is None:
                        messagebox.showerror(
                            "Ошибка", "Прибор не найден."
                        )
                        return
                    device.room_id = room_id
                    device.model_id = model_id
                    device.install_date = install_date
                session.commit()
        except Exception as exc:
            messagebox.showerror(
                "Ошибка",
                f"Не удалось сохранить прибор: {exc}",
            )
            return

        self.on_saved()
        self.destroy()


class DevicesTab(ttk.Frame):
    def __init__(
        self,
        master,
        current_user: User,
        on_changed=None,
    ) -> None:
        super().__init__(master, padding=10)
        self.current_user = current_user
        self.on_changed = on_changed
        self.can_edit = has_permission(
            current_user, "edit_devices"
        )

        self.page = 0
        self.total = 0
        self.total_pages = 1
        self.sort_column = "id"
        self.sort_asc = True

        self._room_choices: dict[str, int | None] = {"Все": None}
        self._resource_choices: dict[str, int | None] = {"Все": None}
        self._model_choices: dict[str, int] = {}

        self._build_toolbar()
        self._build_table()
        self._build_pager()
        self._load_filters()
        self.refresh()

    def _build_toolbar(self) -> None:
        top = ttk.Frame(self)
        top.pack(fill=tk.X, pady=(0, 6))

        ttk.Label(top, text="Поиск:").pack(side=tk.LEFT)
        self.search_var = tk.StringVar()
        ttk.Entry(
            top, textvariable=self.search_var, width=22
        ).pack(side=tk.LEFT, padx=(4, 6))
        ttk.Button(
            top, text="Найти", command=self._on_search
        ).pack(side=tk.LEFT, padx=(0, 12))

        ttk.Label(top, text="Помещение:").pack(side=tk.LEFT)
        self.room_var = tk.StringVar(value="Все")
        self.room_combo = ttk.Combobox(
            top,
            textvariable=self.room_var,
            values=list(self._room_choices),
            state="readonly",
            width=18,
        )
        self.room_combo.pack(side=tk.LEFT, padx=(4, 10))

        ttk.Label(top, text="Ресурс:").pack(side=tk.LEFT)
        self.resource_var = tk.StringVar(value="Все")
        self.resource_combo = ttk.Combobox(
            top,
            textvariable=self.resource_var,
            values=list(self._resource_choices),
            state="readonly",
            width=18,
        )
        self.resource_combo.pack(side=tk.LEFT, padx=(4, 10))

        ttk.Button(
            top, text="Обновить", command=self.refresh
        ).pack(side=tk.LEFT)

        self.info_var = tk.StringVar()
        ttk.Label(top, textvariable=self.info_var).pack(
            side=tk.RIGHT
        )

        if self.can_edit:
            actions = ttk.Frame(self)
            actions.pack(fill=tk.X, pady=(0, 6))

            ttk.Button(
                actions,
                text="Добавить",
                command=self._on_add,
            ).pack(side=tk.LEFT)

            ttk.Button(
                actions,
                text="Изменить",
                command=self._on_edit,
            ).pack(side=tk.LEFT, padx=(6, 0))

            ttk.Button(
                actions,
                text="Удалить",
                command=self._on_delete,
            ).pack(side=tk.LEFT, padx=(6, 0))

    def _build_table(self) -> None:
        table_frame = ttk.Frame(self)
        table_frame.pack(fill=tk.BOTH, expand=True)

        columns = (
            "id",
            "room",
            "model",
            "resource",
            "unit",
            "install_date",
        )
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
            "resource": ("Ресурс", 160, tk.W),
            "unit": ("Ед. изм.", 90, tk.CENTER),
            "install_date": ("Дата установки", 140, tk.CENTER),
        }

        for column, (title, width, anchor) in headings.items():
            self.devices_tree.heading(
                column,
                text=title,
                command=lambda c=column: self._on_sort(c),
            )
            self.devices_tree.column(
                column, width=width, anchor=anchor
            )

        scrollbar = ttk.Scrollbar(
            table_frame,
            orient=tk.VERTICAL,
            command=self.devices_tree.yview,
        )
        self.devices_tree.configure(yscrollcommand=scrollbar.set)

        self.devices_tree.pack(
            side=tk.LEFT, fill=tk.BOTH, expand=True
        )
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

    def _build_pager(self) -> None:
        pager = ttk.Frame(self)
        pager.pack(fill=tk.X, pady=(6, 0))

        self.prev_button = ttk.Button(
            pager, text="Назад", command=self._prev_page
        )
        self.prev_button.pack(side=tk.LEFT)

        self.page_label = ttk.Label(pager, text="")
        self.page_label.pack(side=tk.LEFT, padx=(10, 10))

        self.next_button = ttk.Button(
            pager, text="Вперёд", command=self._next_page
        )
        self.next_button.pack(side=tk.LEFT)

    def _load_filters(self) -> None:
        with get_session() as session:
            rooms = session.execute(
                select(Room).order_by(Room.name)
            ).scalars().all()
            resources = session.execute(
                select(ResourceType).order_by(ResourceType.name)
            ).scalars().all()
            models = session.execute(
                select(DeviceModel)
                .options(joinedload(DeviceModel.resource_type))
                .order_by(DeviceModel.id)
            ).scalars().all()

        for room in rooms:
            self._room_choices[room.name] = room.id
        self.room_combo["values"] = list(self._room_choices)
        self.room_combo.current(0)

        for resource in resources:
            self._resource_choices[resource.name] = resource.id
        self.resource_combo["values"] = list(
            self._resource_choices
        )
        self.resource_combo.current(0)

        for model in models:
            label = (
                f"{model.manufacturer} {model.name} "
                f"({model.resource_type.name})"
            )
            self._model_choices[label] = model.id

    def _search_conditions(self):
        conditions = []

        search = self.search_var.get().strip()
        if search:
            pattern = f"%{search}%"
            conditions.append(
                or_(
                    Room.name.ilike(pattern),
                    DeviceModel.name.ilike(pattern),
                    DeviceModel.manufacturer.ilike(pattern),
                )
            )

        room_id = self._room_choices.get(self.room_var.get())
        if room_id is not None:
            conditions.append(Device.room_id == room_id)

        resource_id = self._resource_choices.get(
            self.resource_var.get()
        )
        if resource_id is not None:
            conditions.append(
                DeviceModel.resource_type_id == resource_id
            )

        return conditions

    def _ordered_column(self):
        columns = {
            "id": Device.id,
            "room": Room.name,
            "model": DeviceModel.name,
            "resource": ResourceType.name,
            "unit": ResourceType.unit,
            "install_date": Device.install_date,
        }
        column = columns.get(self.sort_column, Device.id)
        return column.asc() if self.sort_asc else column.desc()

    def refresh(self) -> None:
        conditions = self._search_conditions()

        count_stmt = (
            select(func.count())
            .select_from(Device)
            .join(Room, Device.room_id == Room.id)
            .join(
                DeviceModel, Device.model_id == DeviceModel.id
            )
            .join(
                ResourceType,
                DeviceModel.resource_type_id == ResourceType.id,
            )
        )
        if conditions:
            count_stmt = count_stmt.where(*conditions)

        try:
            with get_session() as session:
                self.total = session.scalar(count_stmt) or 0
        except Exception as exc:
            messagebox.showerror(
                "Ошибка",
                f"Не удалось получить приборы: {exc}",
            )
            return

        self.total_pages = max(
            1, (self.total + PAGE_SIZE - 1) // PAGE_SIZE
        )
        if self.page >= self.total_pages:
            self.page = self.total_pages - 1

        stmt = (
            select(Device)
            .join(Room, Device.room_id == Room.id)
            .join(
                DeviceModel, Device.model_id == DeviceModel.id
            )
            .join(
                ResourceType,
                DeviceModel.resource_type_id == ResourceType.id,
            )
            .options(
                joinedload(Device.room),
                joinedload(Device.model).joinedload(
                    DeviceModel.resource_type
                ),
            )
            .order_by(self._ordered_column())
            .offset(self.page * PAGE_SIZE)
            .limit(PAGE_SIZE)
        )
        if conditions:
            stmt = stmt.where(*conditions)

        with get_session() as session:
            devices = session.execute(
                stmt
            ).scalars().unique().all()

        for item in self.devices_tree.get_children():
            self.devices_tree.delete(item)

        for device in devices:
            model_label = (
                f"{device.model.manufacturer} {device.model.name}"
            )
            self.devices_tree.insert(
                "",
                tk.END,
                values=(
                    device.id,
                    device.room.name,
                    model_label,
                    device.model.resource_type.name,
                    device.model.resource_type.unit,
                    device.install_date.strftime("%Y-%m-%d"),
                ),
            )

        self.page_label.config(
            text=f"Страница {self.page + 1} из {self.total_pages}"
        )
        self.info_var.set(f"Всего приборов: {self.total}")
        self.prev_button.config(
            state=tk.NORMAL if self.page > 0 else tk.DISABLED
        )
        self.next_button.config(
            state=(
                tk.NORMAL
                if self.page < self.total_pages - 1
                else tk.DISABLED
            )
        )

    def _on_search(self) -> None:
        self.page = 0
        self.refresh()

    def _prev_page(self) -> None:
        if self.page > 0:
            self.page -= 1
            self.refresh()

    def _next_page(self) -> None:
        if self.page < self.total_pages - 1:
            self.page += 1
            self.refresh()

    def _on_sort(self, column: str) -> None:
        if self.sort_column == column:
            self.sort_asc = not self.sort_asc
        else:
            self.sort_column = column
            self.sort_asc = True
        self.page = 0
        self.refresh()

    def _selected_device_id(self):
        selection = self.devices_tree.selection()
        if not selection:
            return None
        values = self.devices_tree.item(selection[0], "values")
        return int(values[0])

    def _on_add(self) -> None:
        rooms = {
            label: room_id
            for label, room_id in self._room_choices.items()
            if room_id is not None
        }
        DeviceDialog(
            self,
            rooms,
            dict(self._model_choices),
            None,
            self._on_saved,
        )

    def _on_edit(self) -> None:
        device_id = self._selected_device_id()
        if device_id is None:
            messagebox.showwarning(
                "Приборы", "Выберите прибор."
            )
            return

        rooms = {
            label: room_id
            for label, room_id in self._room_choices.items()
            if room_id is not None
        }
        DeviceDialog(
            self,
            rooms,
            dict(self._model_choices),
            device_id,
            self._on_saved,
        )

    def _on_delete(self) -> None:
        device_id = self._selected_device_id()
        if device_id is None:
            messagebox.showwarning(
                "Приборы", "Выберите прибор."
            )
            return

        if not messagebox.askyesno(
            "Удаление",
            "Удалить прибор и все его измерения, "
            "инциденты и сервисные работы?",
        ):
            return

        try:
            with get_session() as session:
                device = session.get(Device, device_id)
                if device is None:
                    messagebox.showerror(
                        "Ошибка", "Прибор не найден."
                    )
                    return
                session.delete(device)
                session.commit()
        except Exception as exc:
            messagebox.showerror(
                "Ошибка",
                f"Не удалось удалить прибор: {exc}",
            )
            return

        self._on_saved()

    def _on_saved(self) -> None:
        self.refresh()
        if self.on_changed is not None:
            self.on_changed()
