"""Halls screen — full CRUD, status filter, activate/deactivate (FR-13–FR-19).

A hall has three statuses: Active, Maintenance, Inactive. Only Active
halls can receive new bookings (enforced by the service layer; the
booking screen therefore only offers Active halls).
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from gui_common import (
    ask_yes_no,
    fmt_money,
    make_tree,
    parse_int,
    parse_money_egp,
    selected_id,
    set_tree_rows,
    show_error,
    show_info,
)
from models import HALL_STATUSES, ValidationError


class HallsScreen(ttk.Frame):
    """Halls: search, filter by status, add, update, delete, (de)activate."""

    def __init__(self, parent, app) -> None:
        super().__init__(parent)
        self.app = app
        self.selected_hall_id: int | None = None

        title = ttk.Label(self, text="Halls", font=("", 14, "bold"))
        title.pack(anchor=tk.W, padx=10, pady=(10, 4))

        # -- search + status filter row --
        filter_frame = ttk.Frame(self)
        filter_frame.pack(fill=tk.X, padx=10, pady=2)
        search_label = ttk.Label(filter_frame, text="Search (name):")
        search_label.pack(side=tk.LEFT)
        self.search_var = tk.StringVar()
        search_entry = ttk.Entry(filter_frame, textvariable=self.search_var,
                                 width=25)
        search_entry.pack(side=tk.LEFT, padx=5)
        status_label = ttk.Label(filter_frame, text="Status:")
        status_label.pack(side=tk.LEFT, padx=(10, 2))
        self.filter_var = tk.StringVar(value="All")
        status_combo = ttk.Combobox(
            filter_frame, textvariable=self.filter_var, width=14,
            values=["All", *HALL_STATUSES], state="readonly")
        status_combo.pack(side=tk.LEFT)
        search_button = ttk.Button(filter_frame, text="Search",
                                   command=self.refresh)
        search_button.pack(side=tk.LEFT, padx=5)
        clear_button = ttk.Button(filter_frame, text="Show all",
                                  command=self._clear_filter)
        clear_button.pack(side=tk.LEFT)

        # -- table --
        self.tree, tree_frame = make_tree(self, [
            ("id", "ID", 50),
            ("name", "Name", 200),
            ("capacity", "Capacity", 90),
            ("price", "Base Price", 130),
            ("status", "Status", 110),
        ])
        tree_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

        self.info_label = ttk.Label(self, text="")
        self.info_label.pack(anchor=tk.W, padx=10)

        # -- form (grid) --
        form = ttk.LabelFrame(self, text="Hall details", padding=10)
        form.pack(fill=tk.X, padx=10, pady=5)
        self.name_var = tk.StringVar()
        self.capacity_var = tk.StringVar()
        self.price_var = tk.StringVar()
        self.status_var = tk.StringVar(value="Active")
        self.facilities_var = tk.StringVar()
        name_label = ttk.Label(form, text="Name:")
        name_label.grid(row=0, column=0, sticky=tk.W, padx=5, pady=3)
        name_entry = ttk.Entry(form, textvariable=self.name_var, width=50)
        name_entry.grid(row=0, column=1, sticky=tk.EW, padx=5, pady=3)
        capacity_label = ttk.Label(form, text="Capacity (guests):")
        capacity_label.grid(row=1, column=0, sticky=tk.W, padx=5, pady=3)
        capacity_entry = ttk.Entry(form, textvariable=self.capacity_var,
                                   width=20)
        capacity_entry.grid(row=1, column=1, sticky=tk.W, padx=5, pady=3)
        price_label = ttk.Label(form, text="Base price (EGP):")
        price_label.grid(row=2, column=0, sticky=tk.W, padx=5, pady=3)
        price_entry = ttk.Entry(form, textvariable=self.price_var, width=20)
        price_entry.grid(row=2, column=1, sticky=tk.W, padx=5, pady=3)
        status_label = ttk.Label(form, text="Status:")
        status_label.grid(row=3, column=0, sticky=tk.W, padx=5, pady=3)
        status_combo = ttk.Combobox(form, textvariable=self.status_var,
                                    width=18, values=list(HALL_STATUSES),
                                    state="readonly")
        status_combo.grid(row=3, column=1, sticky=tk.W, padx=5, pady=3)
        facilities_label = ttk.Label(form, text="Facilities (optional):")
        facilities_label.grid(row=4, column=0, sticky=tk.W, padx=5, pady=3)
        facilities_entry = ttk.Entry(form, textvariable=self.facilities_var,
                                     width=50)
        facilities_entry.grid(row=4, column=1, sticky=tk.EW, padx=5, pady=3)
        form.columnconfigure(1, weight=1)

        # -- action buttons --
        buttons = ttk.Frame(self)
        buttons.pack(fill=tk.X, padx=10, pady=(2, 10))
        add_button = ttk.Button(buttons, text="Add Hall",
                                command=self._add_hall)
        add_button.pack(side=tk.LEFT, padx=2)
        update_button = ttk.Button(buttons, text="Update Hall",
                                   command=self._update_hall)
        update_button.pack(side=tk.LEFT, padx=2)
        delete_button = ttk.Button(buttons, text="Delete Hall",
                                   command=self._delete_hall)
        delete_button.pack(side=tk.LEFT, padx=2)
        deactivate_button = ttk.Button(buttons, text="Set Maintenance",
                                       command=lambda: self._set_status(
                                           "Maintenance"))
        deactivate_button.pack(side=tk.LEFT, padx=2)
        reactivate_button = ttk.Button(buttons, text="Set Active",
                                       command=lambda: self._set_status(
                                           "Active"))
        reactivate_button.pack(side=tk.LEFT, padx=2)
        clear_button = ttk.Button(buttons, text="Clear Form",
                                  command=self._clear_form)
        clear_button.pack(side=tk.LEFT, padx=2)

    # -- data loading ------------------------------------------------------

    def refresh(self) -> None:
        """Reload the hall table (using search text and status filter)."""
        status = self.filter_var.get()
        if status == "All":
            status = None
        try:
            halls = self.app.halls.list_halls(
                status=status, search=self.search_var.get())
        except ValidationError as exc:
            show_error("Halls", str(exc))
            return
        set_tree_rows(self.tree, [
            (h.id, h.name, h.capacity, fmt_money(h.base_price), h.status)
            for h in halls
        ])
        if halls:
            self.info_label.config(text=f"{len(halls)} hall(s).")
        else:
            self.info_label.config(text="No halls found.")

    def _clear_filter(self) -> None:
        self.search_var.set("")
        self.filter_var.set("All")
        self.refresh()

    def _on_select(self, event=None) -> None:
        """Fill the form with the selected hall."""
        hall_id = selected_id(self.tree)
        if hall_id is None:
            return
        try:
            hall = self.app.halls.get_hall(hall_id)
        except ValidationError as exc:
            show_error("Halls", str(exc))
            return
        self.selected_hall_id = hall.id
        self.name_var.set(hall.name)
        self.capacity_var.set(str(hall.capacity))
        self.price_var.set(f"{hall.base_price / 100:.2f}")
        self.status_var.set(hall.status)
        self.facilities_var.set(hall.facilities or "")

    # -- actions ------------------------------------------------------------

    def _read_form(self) -> dict:
        return {
            "name": self.name_var.get(),
            "capacity": parse_int(self.capacity_var.get(), "Capacity"),
            "base_price": parse_money_egp(self.price_var.get(), "Base price"),
            "status": self.status_var.get(),
            "facilities": self.facilities_var.get().strip() or None,
        }

    def _add_hall(self) -> None:
        try:
            data = self._read_form()
            new_id = self.app.halls.add_hall(**data)
        except ValidationError as exc:
            show_error("Add Hall", str(exc))
            return
        show_info("Add Hall", f"Hall #{new_id} was added.")
        self._clear_form()
        self.app.refresh_all()
        self.app.status(f"Hall #{new_id} added.")

    def _update_hall(self) -> None:
        if self.selected_hall_id is None:
            show_error("Update Hall", "Select a hall from the table first.")
            return
        try:
            data = self._read_form()
            self.app.halls.update_hall(self.selected_hall_id, **data)
        except ValidationError as exc:
            show_error("Update Hall", str(exc))
            return
        show_info("Update Hall", "Hall details were updated.")
        self.app.refresh_all()
        self.app.status(f"Hall #{self.selected_hall_id} updated.")

    def _delete_hall(self) -> None:
        if self.selected_hall_id is None:
            show_error("Delete Hall", "Select a hall from the table first.")
            return
        if not ask_yes_no(
            "Delete Hall",
            f"Delete hall #{self.selected_hall_id}? "
            "This is only possible when the hall has no bookings."
        ):
            return
        try:
            self.app.halls.delete_hall(self.selected_hall_id)
        except ValidationError as exc:
            show_error("Delete Hall", str(exc))
            return
        show_info("Delete Hall", "Hall was deleted.")
        self._clear_form()
        self.app.refresh_all()
        self.app.status("Hall deleted.")

    def _set_status(self, status: str) -> None:
        if self.selected_hall_id is None:
            show_error("Change Status", "Select a hall from the table first.")
            return
        try:
            self.app.halls.set_hall_status(self.selected_hall_id, status)
        except ValidationError as exc:
            show_error("Change Status", str(exc))
            return
        show_info("Change Status", f"Hall status is now {status}.")
        self.app.refresh_all()
        self.app.status(f"Hall #{self.selected_hall_id} is now {status}.")

    def _clear_form(self) -> None:
        self.selected_hall_id = None
        self.name_var.set("")
        self.capacity_var.set("")
        self.price_var.set("")
        self.status_var.set("Active")
        self.facilities_var.set("")
