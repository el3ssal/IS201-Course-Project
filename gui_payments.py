"""Payments screen — record payments and view payment history (FR-42–FR-45).

Pick a booking, see its total / paid / remaining, record a payment
(Cash, Bank transfer or Card), and read the booking's payment
history. Payments are append-only: there is no edit or delete.
When the accumulated payments reach 30% of the total, the booking
becomes Confirmed automatically (BR-02) — the screen shows that.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from gui_common import (
    fmt_money,
    make_tree,
    parse_money_egp,
    set_tree_rows,
    show_error,
    show_info,
)
from models import PAYMENT_METHODS, ValidationError


class PaymentsScreen(ttk.Frame):
    """Payments: choose a booking, record a payment, see its history."""

    def __init__(self, parent, app) -> None:
        super().__init__(parent)
        self.app = app
        self.selected_booking_id: int | None = None

        title = ttk.Label(self, text="Payments", font=("", 14, "bold"))
        title.pack(anchor=tk.W, padx=10, pady=(10, 4))

        # -- booking picker --
        picker = ttk.LabelFrame(self, text="Booking", padding=10)
        picker.pack(fill=tk.X, padx=10, pady=5)
        booking_label = ttk.Label(picker, text="Booking:")
        booking_label.grid(row=0, column=0, sticky=tk.W, padx=5, pady=3)
        self.booking_var = tk.StringVar()
        self.booking_combo = ttk.Combobox(picker, textvariable=self.booking_var,
                                          width=55, state="readonly")
        self.booking_combo.grid(row=0, column=1, sticky=tk.W, padx=5, pady=3)
        self.booking_combo.bind("<<ComboboxSelected>>", self._on_booking_change)
        load_button = ttk.Button(picker, text="Load",
                                 command=self._on_booking_change)
        load_button.grid(row=0, column=2, padx=8, pady=3)

        # -- balance display --
        balance = ttk.Frame(self)
        balance.pack(fill=tk.X, padx=10, pady=5)
        self.total_label = ttk.Label(balance, text="Total: —",
                                     font=("", 11, "bold"))
        self.total_label.pack(side=tk.LEFT, padx=10)
        self.paid_label = ttk.Label(balance, text="Paid: —", font=("", 11))
        self.paid_label.pack(side=tk.LEFT, padx=10)
        self.remaining_label = ttk.Label(balance, text="Remaining: —",
                                         font=("", 11, "bold"))
        self.remaining_label.pack(side=tk.LEFT, padx=10)
        self.status_label = ttk.Label(balance, text="Status: —", font=("", 11))
        self.status_label.pack(side=tk.LEFT, padx=10)

        # -- new payment form (grid) --
        form = ttk.LabelFrame(self, text="Record a payment", padding=10)
        form.pack(fill=tk.X, padx=10, pady=5)
        self.amount_var = tk.StringVar()
        self.method_var = tk.StringVar(value="Cash")
        self.note_var = tk.StringVar()
        amount_label = ttk.Label(form, text="Amount (EGP):")
        amount_label.grid(row=0, column=0, sticky=tk.W, padx=5, pady=3)
        amount_entry = ttk.Entry(form, textvariable=self.amount_var, width=20)
        amount_entry.grid(row=0, column=1, sticky=tk.W, padx=5, pady=3)
        method_label = ttk.Label(form, text="Method:")
        method_label.grid(row=0, column=2, sticky=tk.W, padx=5, pady=3)
        method_combo = ttk.Combobox(form, textvariable=self.method_var,
                                    width=18, values=list(PAYMENT_METHODS),
                                    state="readonly")
        method_combo.grid(row=0, column=3, sticky=tk.W, padx=5, pady=3)
        note_label = ttk.Label(form, text="Note (optional):")
        note_label.grid(row=1, column=0, sticky=tk.W, padx=5, pady=3)
        note_entry = ttk.Entry(form, textvariable=self.note_var, width=50)
        note_entry.grid(row=1, column=1, columnspan=3, sticky=tk.EW,
                        padx=5, pady=3)
        form.columnconfigure(1, weight=1)
        record_button = ttk.Button(form, text="Record Payment",
                                   command=self._record_payment)
        record_button.grid(row=2, column=0, columnspan=4, sticky=tk.W,
                           padx=5, pady=5)

        # -- payment history --
        history_label = ttk.Label(self, text="Payment history",
                                  font=("", 11, "bold"))
        history_label.pack(anchor=tk.W, padx=10, pady=(8, 2))
        self.tree, tree_frame = make_tree(self, [
            ("id", "Payment", 80),
            ("date", "Date", 180),
            ("amount", "Amount", 130),
            ("method", "Method", 130),
            ("note", "Note", 250),
        ])
        tree_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))
        self.info_label = ttk.Label(self, text="")
        self.info_label.pack(anchor=tk.W, padx=10)

    # -- data loading ------------------------------------------------------

    def refresh(self) -> None:
        """Reload the booking picker (keeps the current selection)."""
        current = self.booking_var.get()
        try:
            bookings = self.app.bookings.list_bookings()
        except ValidationError as exc:
            show_error("Payments", str(exc))
            return
        self.booking_combo["values"] = [
            f"{b['id']} — {b['customer']} — {b['event_date']} — "
            f"{fmt_money(b['total_price'])} ({b['status']})"
            for b in bookings
        ]
        if current and current in self.booking_combo["values"]:
            self.booking_var.set(current)
            self._load_booking()
        elif current:
            # The selected booking changed status (e.g. Pending->Confirmed)
            # so its label text changed; re-select it by id.
            booking_id = int(current.split(" — ", 1)[0])
            for value in self.booking_combo["values"]:
                if value.startswith(f"{booking_id} — "):
                    self.booking_var.set(value)
                    self._load_booking()
                    break

    def _on_booking_change(self, event=None) -> None:
        if not self.booking_var.get():
            return
        self.selected_booking_id = int(
            self.booking_var.get().split(" — ", 1)[0])
        self._load_booking()

    def _load_booking(self) -> None:
        """Show balance + history for the selected booking."""
        if self.selected_booking_id is None:
            return
        try:
            balance = self.app.payments.get_booking_balance(
                self.selected_booking_id)
            payments = self.app.payments.list_payments_for_booking(
                self.selected_booking_id)
        except ValidationError as exc:
            show_error("Payments", str(exc))
            return
        self.total_label.config(
            text=f"Total: {fmt_money(balance['total_price'])}")
        self.paid_label.config(
            text=f"Paid: {fmt_money(balance['total_paid'])}")
        self.remaining_label.config(
            text=f"Remaining: {fmt_money(balance['remaining'])}")
        self.status_label.config(text=f"Status: {balance['status']}")
        set_tree_rows(self.tree, [
            (p["id"], p["paid_at"], fmt_money(p["amount"]), p["method"],
             p["note"] or "")
            for p in payments
        ])
        if payments:
            self.info_label.config(text=f"{len(payments)} payment(s).")
        else:
            self.info_label.config(text="No payments recorded yet.")

    # -- actions ------------------------------------------------------------

    def _record_payment(self) -> None:
        if self.selected_booking_id is None:
            show_error("Record Payment", "Choose a booking first.")
            return
        try:
            amount = parse_money_egp(self.amount_var.get(), "Amount")
            method = self.method_var.get()
            note = self.note_var.get().strip() or None
            before = self.app.payments.get_booking_balance(
                self.selected_booking_id)
            self.app.payments.record_payment(
                self.selected_booking_id, amount, method, note)
            after = self.app.payments.get_booking_balance(
                self.selected_booking_id)
        except ValidationError as exc:
            show_error("Record Payment", str(exc))
            return
        message = f"Payment of {fmt_money(amount)} was recorded."
        if before["status"] == "Pending" and after["status"] == "Confirmed":
            message += (
                "\nThe booking is now Confirmed "
                "(payments reached 30% of the total)."
            )
        show_info("Record Payment", message)
        self.amount_var.set("")
        self.note_var.set("")
        self.app.refresh_all()
        self.app.status(
            f"Payment recorded for booking #{self.selected_booking_id}.")
