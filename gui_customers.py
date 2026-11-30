"""Customers screen — full CRUD, search, and customer details (FR-06–FR-12).

Layout: a search row on top, the customer table in the middle, the
form below it (``grid``), action buttons, and at the bottom the
selected customer's bookings. Selecting a row fills the form and
loads that customer's bookings.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from gui_common import (
    ask_yes_no,
    fmt_money,
    make_tree,
    selected_id,
    set_tree_rows,
    show_error,
    show_info,
)
from models import ValidationError


class CustomersScreen(ttk.Frame):
    """Customers: search, add, update, delete, view bookings."""

    def __init__(self, parent, app) -> None:
        super().__init__(parent)
        self.app = app
        self.selected_customer_id: int | None = None

        title = ttk.Label(self, text="Customers", font=("", 14, "bold"))
        title.pack(anchor=tk.W, padx=10, pady=(10, 4))

        # -- search row --
        search_frame = ttk.Frame(self)
        search_frame.pack(fill=tk.X, padx=10, pady=2)
        search_label = ttk.Label(search_frame, text="Search (name or phone):")
        search_label.pack(side=tk.LEFT)
        self.search_var = tk.StringVar()
        search_entry = ttk.Entry(search_frame, textvariable=self.search_var,
                                 width=30)
        search_entry.pack(side=tk.LEFT, padx=5)
        search_button = ttk.Button(search_frame, text="Search",
                                   command=self.refresh)
        search_button.pack(side=tk.LEFT)
        clear_button = ttk.Button(search_frame, text="Show all",
                                  command=self._clear_search)
        clear_button.pack(side=tk.LEFT, padx=5)

        # -- table --
        self.tree, tree_frame = make_tree(self, [
            ("id", "ID", 50),
            ("name", "Name", 200),
            ("phone", "Phone", 150),
            ("email", "Email", 220),
        ])
        tree_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

        self.info_label = ttk.Label(self, text="")
        self.info_label.pack(anchor=tk.W, padx=10)

        # -- form (grid) --
        form = ttk.LabelFrame(self, text="Customer details", padding=10)
        form.pack(fill=tk.X, padx=10, pady=5)
        self.name_var = tk.StringVar()
        self.phone_var = tk.StringVar()
        self.email_var = tk.StringVar()
        self.address_var = tk.StringVar()
        self.notes_var = tk.StringVar()
        labels = [("Name:", self.name_var), ("Phone:", self.phone_var),
                  ("Email (optional):", self.email_var),
                  ("Address (optional):", self.address_var),
                  ("Notes (optional):", self.notes_var)]
        self.entries: dict[str, ttk.Entry] = {}
        for row, (text, var) in enumerate(labels):
            label = ttk.Label(form, text=text)
            label.grid(row=row, column=0, sticky=tk.W, padx=5, pady=3)
            entry = ttk.Entry(form, textvariable=var, width=50)
            entry.grid(row=row, column=1, sticky=tk.EW, padx=5, pady=3)
            self.entries[text] = entry
        form.columnconfigure(1, weight=1)

        # -- action buttons --
        buttons = ttk.Frame(self)
        buttons.pack(fill=tk.X, padx=10, pady=2)
        add_button = ttk.Button(buttons, text="Add Customer",
                                command=self._add_customer)
        add_button.pack(side=tk.LEFT, padx=2)
        update_button = ttk.Button(buttons, text="Update Customer",
                                   command=self._update_customer)
        update_button.pack(side=tk.LEFT, padx=2)
        delete_button = ttk.Button(buttons, text="Delete Customer",
                                   command=self._delete_customer)
        delete_button.pack(side=tk.LEFT, padx=2)
        clear_form_button = ttk.Button(buttons, text="Clear Form",
                                       command=self._clear_form)
        clear_form_button.pack(side=tk.LEFT, padx=2)

        # -- the selected customer's bookings --
        bookings_label = ttk.Label(
            self, text="Bookings of the selected customer",
            font=("", 11, "bold"))
        bookings_label.pack(anchor=tk.W, padx=10, pady=(8, 2))
        self.bookings_tree, bookings_frame = make_tree(self, [
            ("id", "Booking", 70),
            ("hall", "Hall", 150),
            ("package", "Package", 150),
            ("date", "Date", 110),
            ("time", "Time", 100),
            ("guests", "Guests", 70),
            ("status", "Status", 100),
            ("total", "Total", 120),
        ])
        bookings_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))

    # -- data loading ------------------------------------------------------

    def refresh(self) -> None:
        """Reload the customer table (using the search text, if any)."""
        try:
            customers = self.app.customers.search_customers(
                self.search_var.get())
        except ValidationError as exc:
            show_error("Customers", str(exc))
            return
        set_tree_rows(self.tree, [
            (c.id, c.name, c.phone, c.email or "")
            for c in customers
        ])
        if customers:
            self.info_label.config(text=f"{len(customers)} customer(s).")
        else:
            self.info_label.config(text="No customers found.")

    def _clear_search(self) -> None:
        self.search_var.set("")
        self.refresh()

    def _on_select(self, event=None) -> None:
        """Fill the form and load the bookings of the selected customer."""
        customer_id = selected_id(self.tree)
        if customer_id is None:
            return
        try:
            customer = self.app.customers.get_customer(customer_id)
            bookings = self.app.customers.get_customer_bookings(customer_id)
        except ValidationError as exc:
            show_error("Customers", str(exc))
            return
        self.selected_customer_id = customer.id
        self.name_var.set(customer.name)
        self.phone_var.set(customer.phone)
        self.email_var.set(customer.email or "")
        self.address_var.set(customer.address or "")
        self.notes_var.set(customer.notes or "")
        set_tree_rows(self.bookings_tree, [
            (b["booking_id"], b["hall"], b["package"], b["event_date"],
             f'{b["start_time"]}–{b["end_time"]}', b["guests"], b["status"],
             fmt_money(b["total_price"]))
            for b in bookings
        ])

    # -- actions ------------------------------------------------------------

    def _read_form(self) -> dict:
        return {
            "name": self.name_var.get(),
            "phone": self.phone_var.get(),
            "email": self.email_var.get().strip() or None,
            "address": self.address_var.get().strip() or None,
            "notes": self.notes_var.get().strip() or None,
        }

    def _add_customer(self) -> None:
        data = self._read_form()
        try:
            new_id = self.app.customers.add_customer(**data)
        except ValidationError as exc:
            show_error("Add Customer", str(exc))
            return
        show_info("Add Customer", f"Customer #{new_id} was added.")
        self._clear_form()
        self.app.refresh_all()
        self.app.status(f"Customer #{new_id} added.")

    def _update_customer(self) -> None:
        if self.selected_customer_id is None:
            show_error("Update Customer",
                       "Select a customer from the table first.")
            return
        data = self._read_form()
        try:
            self.app.customers.update_customer(
                self.selected_customer_id, **data)
        except ValidationError as exc:
            show_error("Update Customer", str(exc))
            return
        show_info("Update Customer", "Customer details were updated.")
        self.app.refresh_all()
        self.app.status(f"Customer #{self.selected_customer_id} updated.")

    def _delete_customer(self) -> None:
        if self.selected_customer_id is None:
            show_error("Delete Customer",
                       "Select a customer from the table first.")
            return
        if not ask_yes_no(
            "Delete Customer",
            f"Delete customer #{self.selected_customer_id}? "
            "This is only possible when the customer has no bookings."
        ):
            return
        try:
            self.app.customers.delete_customer(self.selected_customer_id)
        except ValidationError as exc:
            show_error("Delete Customer", str(exc))
            return
        show_info("Delete Customer", "Customer was deleted.")
        self._clear_form()
        set_tree_rows(self.bookings_tree, [])
        self.app.refresh_all()
        self.app.status("Customer deleted.")

    def _clear_form(self) -> None:
        self.selected_customer_id = None
        self.name_var.set("")
        self.phone_var.set("")
        self.email_var.set("")
        self.address_var.set("")
        self.notes_var.set("")
