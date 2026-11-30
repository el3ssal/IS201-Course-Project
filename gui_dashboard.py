"""Dashboard screen — live figures from the service layer (FR-01–FR-05).

Shows total active halls, upcoming bookings, pending bookings and
this month's payments, plus a small table of upcoming bookings.
Every number is computed from SQLite through ``ReportService``;
nothing is hardcoded.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from gui_common import fmt_money, make_tree, set_tree_rows, show_error
from models import ValidationError


class DashboardScreen(ttk.Frame):
    """The first screen: figures + upcoming bookings."""

    def __init__(self, parent, app) -> None:
        super().__init__(parent)
        self.app = app

        title = ttk.Label(self, text="Dashboard", font=("", 14, "bold"))
        title.pack(anchor=tk.W, padx=10, pady=(10, 4))

        # -- four figure cards in one row (a grid inside this frame) --
        cards = ttk.Frame(self)
        cards.pack(fill=tk.X, padx=10, pady=5)
        self._stat_labels: dict[str, ttk.Label] = {}
        for column, (key, caption) in enumerate([
            ("active_halls", "Active halls"),
            ("upcoming_bookings", "Upcoming bookings"),
            ("pending_bookings", "Pending bookings"),
            ("payments_month", "Payments this month"),
        ]):
            card = ttk.LabelFrame(cards, text=caption, padding=10)
            card.grid(row=0, column=column, padx=5, sticky="nsew")
            cards.columnconfigure(column, weight=1)
            value = ttk.Label(card, text="—", font=("", 14, "bold"))
            value.pack()
            self._stat_labels[key] = value

        upcoming_label = ttk.Label(
            self, text="Upcoming bookings", font=("", 11, "bold")
        )
        upcoming_label.pack(anchor=tk.W, padx=10, pady=(10, 2))
        self.tree, tree_frame = make_tree(self, [
            ("id", "ID", 50),
            ("customer", "Customer", 180),
            ("hall", "Hall", 150),
            ("date", "Date", 110),
            ("time", "Time", 90),
            ("status", "Status", 100),
        ])
        tree_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        self.info_label = ttk.Label(self, text="")
        self.info_label.pack(anchor=tk.W, padx=10, pady=2)

        refresh_button = ttk.Button(self, text="Refresh", command=self.refresh)
        refresh_button.pack(anchor=tk.E, padx=10, pady=(2, 10))

    def refresh(self) -> None:
        """Reload every figure from the database."""
        try:
            data = self.app.reports.get_dashboard()
        except ValidationError as exc:
            show_error("Dashboard", str(exc))
            return
        self._stat_labels["active_halls"].config(text=str(data["active_halls"]))
        self._stat_labels["upcoming_bookings"].config(
            text=str(data["upcoming_bookings"]))
        self._stat_labels["pending_bookings"].config(
            text=str(data["pending_bookings"]))
        self._stat_labels["payments_month"].config(
            text=f"{data['payments_this_month_count']} payments — "
                 f"{fmt_money(data['payments_this_month_total'])}")
        rows = [
            (row["booking_id"], row["customer"], row["hall"],
             row["event_date"], row["start_time"], row["status"])
            for row in data["upcoming_list"]
        ]
        set_tree_rows(self.tree, rows)
        if rows:
            self.info_label.config(text=f"{len(rows)} upcoming booking(s).")
        else:
            self.info_label.config(text="No upcoming bookings.")
