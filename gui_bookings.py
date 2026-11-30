"""Bookings screen — the central workflow (FR-27–FR-41, BR-01–BR-18).

Create / view / update / cancel bookings, search and filter, an
itemized price preview BEFORE saving, and an availability check.
The price is computed by ``BookingService.calculate_price``; the
screen only displays what the service returns. Editing a booking
that already has payments is limited by the service (BR-06) and the
screen shows the service's message when an edit is refused.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from gui_common import (
    ask_yes_no,
    fmt_money,
    make_tree,
    parse_int,
    selected_id,
    set_tree_rows,
    show_error,
    show_info,
)
from models import BOOKING_STATUSES, ValidationError


class BookingsScreen(ttk.Frame):
    """Bookings: filters, table, form, price preview, availability."""

    def __init__(self, parent, app) -> None:
        super().__init__(parent)
        self.app = app
        self.selected_booking_id: int | None = None
        self._service_rows: list[dict] = []

        title = ttk.Label(self, text="Bookings", font=("", 14, "bold"))
        title.pack(anchor=tk.W, padx=10, pady=(10, 4))

        # -- filters row --
        filters = ttk.Frame(self)
        filters.pack(fill=tk.X, padx=10, pady=2)
        search_label = ttk.Label(filters, text="Search (id / customer / hall):")
        search_label.pack(side=tk.LEFT)
        self.search_var = tk.StringVar()
        search_entry = ttk.Entry(filters, textvariable=self.search_var,
                                 width=25)
        search_entry.pack(side=tk.LEFT, padx=5)
        hall_label = ttk.Label(filters, text="Hall:")
        hall_label.pack(side=tk.LEFT, padx=(8, 2))
        self.filter_hall_var = tk.StringVar()
        self.filter_hall_combo = ttk.Combobox(
            filters, textvariable=self.filter_hall_var, width=18,
            state="readonly")
        self.filter_hall_combo.pack(side=tk.LEFT)
        status_label = ttk.Label(filters, text="Status:")
        status_label.pack(side=tk.LEFT, padx=(8, 2))
        self.filter_status_var = tk.StringVar(value="All")
        status_combo = ttk.Combobox(
            filters, textvariable=self.filter_status_var, width=11,
            values=["All", *BOOKING_STATUSES], state="readonly")
        status_combo.pack(side=tk.LEFT)
        search_button = ttk.Button(filters, text="Search",
                                   command=self.refresh)
        search_button.pack(side=tk.LEFT, padx=5)
        show_all_button = ttk.Button(filters, text="Show all",
                                     command=self._clear_filters)
        show_all_button.pack(side=tk.LEFT)

        # -- table --
        self.tree, tree_frame = make_tree(self, [
            ("id", "ID", 50),
            ("customer", "Customer", 150),
            ("hall", "Hall", 130),
            ("date", "Date", 100),
            ("time", "Time", 100),
            ("guests", "Guests", 60),
            ("status", "Status", 90),
            ("total", "Total", 110),
        ])
        tree_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

        self.info_label = ttk.Label(self, text="")
        self.info_label.pack(anchor=tk.W, padx=10)

        # -- booking form (grid) --
        form = ttk.LabelFrame(self, text="Booking details", padding=10)
        form.pack(fill=tk.X, padx=10, pady=5)
        self.customer_var = tk.StringVar()
        self.hall_var = tk.StringVar()
        self.package_var = tk.StringVar()
        self.date_var = tk.StringVar()
        self.start_var = tk.StringVar()
        self.end_var = tk.StringVar()
        self.guests_var = tk.StringVar()
        self.discount_var = tk.StringVar(value="0")
        self.notes_var = tk.StringVar()
        self.customer_combo = self._combo_row(
            form, 0, 0, "Customer:", self.customer_var)
        self.hall_combo = self._combo_row(
            form, 0, 2, "Hall (Active only):", self.hall_var)
        self.package_combo = self._combo_row(
            form, 1, 0, "Package:", self.package_var)
        self.package_combo.bind("<<ComboboxSelected>>",
                                self._on_package_change)
        self._entry_row(form, 1, 2, "Event date (YYYY-MM-DD):", self.date_var)
        self._entry_row(form, 2, 0, "Start time (HH:MM):", self.start_var)
        self._entry_row(form, 2, 2, "End time (HH:MM):", self.end_var)
        self._entry_row(form, 3, 0, "Guests:", self.guests_var)
        self._entry_row(form, 3, 2, "Discount % (0–20):", self.discount_var)
        notes_label = ttk.Label(form, text="Notes (optional):")
        notes_label.grid(row=4, column=0, sticky=tk.W, padx=5, pady=3)
        notes_entry = ttk.Entry(form, textvariable=self.notes_var, width=60)
        notes_entry.grid(row=4, column=1, columnspan=3, sticky=tk.EW,
                         padx=5, pady=3)
        form.columnconfigure(1, weight=1)
        form.columnconfigure(3, weight=1)

        # -- additional services (checklist rebuilt per package) --
        services_frame = ttk.LabelFrame(
            self, text="Additional services (extra, not included)",
            padding=10)
        services_frame.pack(fill=tk.X, padx=10, pady=5)
        self.included_label = ttk.Label(
            services_frame, text="Included in the package: —")
        self.included_label.pack(anchor=tk.W)
        self.checklist_frame = ttk.Frame(services_frame)
        self.checklist_frame.pack(fill=tk.X, pady=3)

        # -- price preview --
        price_frame = ttk.LabelFrame(self, text="Price breakdown",
                                     padding=10)
        price_frame.pack(fill=tk.X, padx=10, pady=5)
        calc_button = ttk.Button(price_frame, text="Calculate Price",
                                 command=self._calculate_price)
        calc_button.pack(side=tk.LEFT, padx=(0, 8), anchor=tk.N)
        avail_button = ttk.Button(price_frame, text="Check Availability",
                                  command=self._check_availability)
        avail_button.pack(side=tk.LEFT, padx=(0, 8), anchor=tk.N)
        self.price_text = tk.Text(price_frame, height=7, width=80,
                                  state=tk.DISABLED)
        self.price_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # -- action buttons --
        buttons = ttk.Frame(self)
        buttons.pack(fill=tk.X, padx=10, pady=(2, 10))
        save_button = ttk.Button(buttons, text="Save Booking",
                                 command=self._save_booking)
        save_button.pack(side=tk.LEFT, padx=2)
        update_button = ttk.Button(buttons, text="Update Booking",
                                   command=self._update_booking)
        update_button.pack(side=tk.LEFT, padx=2)
        cancel_button = ttk.Button(buttons, text="Cancel Booking",
                                   command=self._cancel_booking)
        cancel_button.pack(side=tk.LEFT, padx=2)
        new_button = ttk.Button(buttons, text="New Booking",
                                command=self._clear_form)
        new_button.pack(side=tk.LEFT, padx=2)

    # -- small builders ------------------------------------------------------

    def _combo_row(self, form, row, column, text, var):
        label = ttk.Label(form, text=text)
        label.grid(row=row, column=column, sticky=tk.W, padx=5, pady=3)
        combo = ttk.Combobox(form, textvariable=var, width=28,
                             state="readonly")
        combo.grid(row=row, column=column + 1, sticky=tk.EW, padx=5, pady=3)
        return combo

    def _entry_row(self, form, row, column, text, var):
        label = ttk.Label(form, text=text)
        label.grid(row=row, column=column, sticky=tk.W, padx=5, pady=3)
        entry = ttk.Entry(form, textvariable=var, width=20)
        entry.grid(row=row, column=column + 1, sticky=tk.EW, padx=5, pady=3)
        return entry

    @staticmethod
    def _combo_id(text: str) -> int:
        """The id at the start of a ``"id — name"`` combobox value."""
        return int(text.split(" — ", 1)[0])

    # -- data loading ------------------------------------------------------

    def refresh(self) -> None:
        """Reload the booking table (search text + hall/status filters)."""
        search = self.search_var.get().strip()
        hall_id = None
        if self.filter_hall_var.get():
            hall_id = self._combo_id(self.filter_hall_var.get())
        status = self.filter_status_var.get()
        if status == "All":
            status = None
        try:
            if search:
                rows = self.app.bookings.search_bookings(search)
                if hall_id is not None:
                    rows = [r for r in rows
                            if r["hall"] == self._hall_name(hall_id)]
                if status is not None:
                    rows = [r for r in rows if r["status"] == status]
            else:
                rows = self.app.bookings.list_bookings(
                    hall_id=hall_id, status=status)
            customers = self.app.customers.list_customers()
            halls = self.app.halls.list_halls(status="Active")
            packages = self.app.catalog.list_packages(active_only=True)
        except ValidationError as exc:
            show_error("Bookings", str(exc))
            return
        set_tree_rows(self.tree, [
            (r["id"], r["customer"], r["hall"], r["event_date"],
             f'{r["start_time"]}–{r["end_time"]}', r["guests"], r["status"],
             fmt_money(r["total_price"]))
            for r in rows
        ])
        if rows:
            self.info_label.config(text=f"{len(rows)} booking(s).")
        else:
            self.info_label.config(text="No bookings found.")
        self.customer_combo["values"] = [
            f"{c.id} — {c.name}" for c in customers
        ]
        self.hall_combo["values"] = [
            f"{h.id} — {h.name}" for h in halls
        ]
        self.package_combo["values"] = [
            f"{p.id} — {p.name}" for p in packages
        ]
        all_halls = self.app.halls.list_halls()
        self.filter_hall_combo["values"] = [
            f"{h.id} — {h.name}" for h in all_halls
        ]

    def _hall_name(self, hall_id: int) -> str:
        return self.app.halls.get_hall(hall_id).name

    def _clear_filters(self) -> None:
        self.search_var.set("")
        self.filter_hall_var.set("")
        self.filter_status_var.set("All")
        self.refresh()

    def _on_select(self, event=None) -> None:
        """Load the selected booking into the form."""
        booking_id = selected_id(self.tree)
        if booking_id is None:
            return
        try:
            details = self.app.bookings.get_booking_details(booking_id)
        except ValidationError as exc:
            show_error("Bookings", str(exc))
            return
        booking = details["booking"]
        self.selected_booking_id = booking.id
        self.customer_var.set(
            f"{booking.customer_id} — {details['customer_name']}")
        self.hall_var.set(f"{booking.hall_id} — {details['hall_name']}")
        self.package_var.set(
            f"{booking.package_id} — {details['package_name']}")
        self.date_var.set(booking.event_date)
        self.start_var.set(booking.start_time)
        self.end_var.set(booking.end_time)
        self.guests_var.set(str(booking.guests))
        self.discount_var.set(str(booking.discount_percent))
        self.notes_var.set(booking.notes or "")
        # Make sure the current hall/package stay selectable even when
        # they are no longer Active (the service still validates on save).
        self._ensure_combo_value(self.hall_combo, self.hall_var.get())
        self._ensure_combo_value(self.package_combo, self.package_var.get())
        self._rebuild_checklist(booking.package_id,
                                checked={s["service_id"]: s["quantity"]
                                         for s in details["services"]})
        self._show_details(details)

    @staticmethod
    def _ensure_combo_value(combo, value: str) -> None:
        if value and value not in combo["values"]:
            combo["values"] = [*combo["values"], value]

    def _on_package_change(self, event=None) -> None:
        if not self.package_var.get():
            return
        self._rebuild_checklist(self._combo_id(self.package_var.get()))

    def _rebuild_checklist(self, package_id: int,
                           checked: dict | None = None) -> None:
        """Rebuild the extra-service checklist for one package.

        ``checked`` maps service_id -> quantity for pre-checked rows
        (used when loading an existing booking).
        """
        for widget in self.checklist_frame.winfo_children():
            widget.destroy()
        self._service_rows = []
        checked = checked or {}
        try:
            included = self.app.catalog.list_package_services(package_id)
            extra = [s for s in self.app.catalog.list_services(
                active_only=True)
                if s.id not in {i.id for i in included}]
        except ValidationError as exc:
            show_error("Bookings", str(exc))
            return
        if included:
            self.included_label.config(
                text="Included in the package: "
                     + ", ".join(s.name for s in included)
                     + " (free, never charged twice)")
        else:
            self.included_label.config(
                text="Included in the package: none")
        if not extra:
            none_label = ttk.Label(
                self.checklist_frame,
                text="No extra services available for this package.")
            none_label.grid(row=0, column=0, sticky=tk.W)
            return
        for row, service in enumerate(extra):
            chosen = tk.BooleanVar(value=service.id in checked)
            qty = tk.StringVar(
                value=str(checked.get(service.id, 1)))
            check = ttk.Checkbutton(
                self.checklist_frame,
                text=f"{service.name} — {fmt_money(service.unit_price)} "
                     f"({service.pricing_type})",
                variable=chosen)
            check.grid(row=row, column=0, sticky=tk.W, padx=5, pady=2)
            qty_label = ttk.Label(self.checklist_frame, text="Qty:")
            qty_label.grid(row=row, column=1, sticky=tk.W, padx=5)
            qty_entry = ttk.Entry(self.checklist_frame, textvariable=qty,
                                  width=6)
            qty_entry.grid(row=row, column=2, sticky=tk.W, padx=5)
            self._service_rows.append({
                "service_id": service.id, "chosen": chosen, "qty": qty,
            })

    def _collect_services(self) -> list[tuple[int, int]]:
        """The checked extra services as ``[(service_id, quantity)]``."""
        items = []
        for row in self._service_rows:
            if row["chosen"].get():
                quantity = parse_int(row["qty"].get(), "Service quantity")
                items.append((row["service_id"], quantity))
        return items

    def _read_form(self) -> dict:
        if not self.customer_var.get():
            raise ValidationError("Choose a customer.")
        if not self.hall_var.get():
            raise ValidationError("Choose a hall.")
        if not self.package_var.get():
            raise ValidationError("Choose a package.")
        return {
            "customer_id": self._combo_id(self.customer_var.get()),
            "hall_id": self._combo_id(self.hall_var.get()),
            "package_id": self._combo_id(self.package_var.get()),
            "event_date": self.date_var.get().strip(),
            "start_time": self.start_var.get().strip(),
            "end_time": self.end_var.get().strip(),
            "guests": parse_int(self.guests_var.get(), "Guests"),
            "discount_percent": parse_int(self.discount_var.get(),
                                          "Discount"),
            "notes": self.notes_var.get().strip() or None,
            "services": self._collect_services(),
        }

    # -- price preview --------------------------------------------------------

    def _set_price_text(self, text: str) -> None:
        self.price_text.config(state=tk.NORMAL)
        self.price_text.delete("1.0", tk.END)
        self.price_text.insert(tk.END, text)
        self.price_text.config(state=tk.DISABLED)

    def _price_breakdown_text(self, price: dict) -> str:
        lines = [
            f"Hall price:            {fmt_money(price['hall_price'])}",
            f"Package price:         {fmt_money(price['package_price'])}",
            f"Extra guests ({price['extra_guests']}):"
            f"      {fmt_money(price['extra_guest_cost'])}",
        ]
        for line in price["included_services"]:
            lines.append(
                f"Included: {line['name']} — free (already in the package)")
        for line in price["services"]:
            lines.append(
                f"Service: {line['name']} x{line['quantity']} — "
                f"{fmt_money(line['line_total'])}")
        lines.append(f"Additional services:   {fmt_money(price['services_cost'])}")
        lines.append(f"Subtotal:              {fmt_money(price['subtotal'])}")
        lines.append(
            f"Discount ({price['discount_percent']}%):"
            f"        −{fmt_money(price['discount_amount'])}")
        lines.append(f"TOTAL:                 {fmt_money(price['total'])}")
        return "\n".join(lines)

    def _calculate_price(self) -> None:
        try:
            data = self._read_form()
            price = self.app.bookings.calculate_price(
                data["hall_id"], data["package_id"], data["guests"],
                data["services"], data["discount_percent"])
        except ValidationError as exc:
            show_error("Calculate Price", str(exc))
            return
        self._set_price_text(self._price_breakdown_text(price))
        self.app.status("Price calculated.")

    def _check_availability(self) -> None:
        try:
            data = self._read_form()
        except ValidationError as exc:
            show_error("Check Availability", str(exc))
            return
        exclude = self.selected_booking_id
        try:
            free = self.app.bookings.is_available(
                data["hall_id"], data["event_date"], data["start_time"],
                data["end_time"], exclude_booking_id=exclude)
        except ValidationError as exc:
            show_error("Check Availability", str(exc))
            return
        if free:
            show_info("Check Availability",
                      "The hall is free at that date and time.")
        else:
            show_error("Check Availability",
                       "The hall is already booked at that date and time.")

    def _show_details(self, details: dict) -> None:
        """Show a saved booking's frozen prices and payment state."""
        booking = details["booking"]
        lines = [
            f"Booking #{booking.id} — {booking.status}",
            f"Hall price at booking:    {fmt_money(booking.hall_price_at_booking)}",
            f"Package price at booking: {fmt_money(booking.package_price_at_booking)}",
            f"Extra guest cost:         {fmt_money(booking.extra_guest_cost_at_booking)}",
            f"Discount:                 {booking.discount_percent}%",
            f"TOTAL:                    {fmt_money(booking.total_price)}",
            f"Paid:                     {fmt_money(details['total_paid'])}",
            f"Remaining:                {fmt_money(details['remaining'])}",
        ]
        self._set_price_text("\n".join(lines))

    # -- actions ------------------------------------------------------------

    def _save_booking(self) -> None:
        if self.selected_booking_id is not None:
            show_info("Save Booking",
                      "This booking is already saved. "
                      "Use 'Update Booking' to change it, or 'New Booking' "
                      "to create another one.")
            return
        try:
            data = self._read_form()
            new_id = self.app.bookings.create_booking(**data)
        except ValidationError as exc:
            show_error("Save Booking", str(exc))
            return
        show_info("Save Booking",
                  f"Booking #{new_id} was saved as Pending.")
        self._clear_form()
        self.app.refresh_all()
        self.app.status(f"Booking #{new_id} saved (Pending).")

    def _update_booking(self) -> None:
        if self.selected_booking_id is None:
            show_error("Update Booking",
                       "Select a booking from the table first.")
            return
        try:
            data = self._read_form()
            self.app.bookings.update_booking(
                self.selected_booking_id, **data)
        except ValidationError as exc:
            show_error("Update Booking", str(exc))
            return
        show_info("Update Booking", "Booking was updated.")
        self.app.refresh_all()
        self.app.status(f"Booking #{self.selected_booking_id} updated.")

    def _cancel_booking(self) -> None:
        if self.selected_booking_id is None:
            show_error("Cancel Booking",
                       "Select a booking from the table first.")
            return
        if not ask_yes_no(
            "Cancel Booking",
            f"Cancel booking #{self.selected_booking_id}? "
            "The hall's time slot will be released; "
            "recorded payments are kept."):
            return
        try:
            self.app.bookings.cancel_booking(self.selected_booking_id)
        except ValidationError as exc:
            show_error("Cancel Booking", str(exc))
            return
        show_info("Cancel Booking", "Booking was cancelled.")
        self._clear_form()
        self.app.refresh_all()
        self.app.status(f"Booking #{self.selected_booking_id} cancelled.")

    def _clear_form(self) -> None:
        self.selected_booking_id = None
        self.customer_var.set("")
        self.hall_var.set("")
        self.package_var.set("")
        self.date_var.set("")
        self.start_var.set("")
        self.end_var.set("")
        self.guests_var.set("")
        self.discount_var.set("0")
        self.notes_var.set("")
        for widget in self.checklist_frame.winfo_children():
            widget.destroy()
        self._service_rows = []
        self.included_label.config(text="Included in the package: —")
        self._set_price_text("")
