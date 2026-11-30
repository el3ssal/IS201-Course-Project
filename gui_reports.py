"""Search & Reports screen — the three reports + CSV export (FR-46–FR-51).

Reports: Bookings Report, Payments Report, Hall Booking Summary.
Each report has its own filters; the table shows the filtered rows
and "Export CSV" writes exactly those rows (``csv.DictWriter``,
``newline=""``, ``utf-8-sig``) to a file the user chooses with
``filedialog.asksaveasfilename()``.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, ttk

from gui_common import (
    fmt_money,
    make_tree,
    set_tree_rows,
    show_error,
    show_info,
)
from models import BOOKING_STATUSES, PAYMENT_METHODS, ValidationError
from service import export_to_csv

REPORTS = ("Bookings Report", "Payments Report", "Hall Booking Summary")


class ReportsScreen(ttk.Frame):
    """Reports: choose a report, filter it, view it, export it as CSV."""

    def __init__(self, parent, app) -> None:
        super().__init__(parent)
        self.app = app
        self._current_rows: list[dict] = []
        self._current_fieldnames: list[str] = []

        title = ttk.Label(self, text="Search & Reports",
                          font=("", 14, "bold"))
        title.pack(anchor=tk.W, padx=10, pady=(10, 4))

        # -- report picker --
        picker = ttk.Frame(self)
        picker.pack(fill=tk.X, padx=10, pady=2)
        report_label = ttk.Label(picker, text="Report:")
        report_label.pack(side=tk.LEFT)
        self.report_var = tk.StringVar(value=REPORTS[0])
        report_combo = ttk.Combobox(picker, textvariable=self.report_var,
                                    width=25, values=list(REPORTS),
                                    state="readonly")
        report_combo.pack(side=tk.LEFT, padx=5)
        report_combo.bind("<<ComboboxSelected>>", self._on_report_change)

        # -- filters (one row; fields are shown/hidden per report) --
        filters = ttk.Frame(self)
        filters.pack(fill=tk.X, padx=10, pady=2)
        from_label = ttk.Label(filters, text="From (YYYY-MM-DD):")
        from_label.pack(side=tk.LEFT)
        self.from_var = tk.StringVar()
        from_entry = ttk.Entry(filters, textvariable=self.from_var, width=12)
        from_entry.pack(side=tk.LEFT, padx=5)
        to_label = ttk.Label(filters, text="To:")
        to_label.pack(side=tk.LEFT)
        self.to_var = tk.StringVar()
        to_entry = ttk.Entry(filters, textvariable=self.to_var, width=12)
        to_entry.pack(side=tk.LEFT, padx=5)
        self.choice_label = ttk.Label(filters, text="Status:")
        self.choice_label.pack(side=tk.LEFT, padx=(8, 2))
        self.choice_var = tk.StringVar()
        self.choice_combo = ttk.Combobox(filters, textvariable=self.choice_var,
                                         width=16, state="readonly")
        self.choice_combo.pack(side=tk.LEFT)
        show_button = ttk.Button(filters, text="Show Report",
                                 command=self.refresh)
        show_button.pack(side=tk.LEFT, padx=8)
        export_button = ttk.Button(filters, text="Export CSV",
                                   command=self._export_csv)
        export_button.pack(side=tk.LEFT)

        # -- table (columns are rebuilt for each report) --
        self.tree_frame_holder = ttk.Frame(self)
        self.tree_frame_holder.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        self.tree = None
        self.tree_frame = None
        self._build_tree([
            ("booking_id", "Booking", 70),
            ("customer", "Customer", 150),
            ("hall", "Hall", 130),
            ("event_date", "Date", 100),
            ("guests", "Guests", 60),
            ("status", "Status", 90),
            ("total_price", "Total", 110),
            ("total_paid", "Paid", 110),
            ("remaining", "Remaining", 110),
        ])

        self.info_label = ttk.Label(self, text="")
        self.info_label.pack(anchor=tk.W, padx=10, pady=(0, 10))
        self._on_report_change()

    # -- table handling ------------------------------------------------------

    def _build_tree(self, columns) -> None:
        """Replace the report table with new columns."""
        if self.tree_frame is not None:
            self.tree_frame.destroy()
        self.tree, self.tree_frame = make_tree(self.tree_frame_holder, columns)
        self.tree_frame.pack(fill=tk.BOTH, expand=True)

    def _on_report_change(self, event=None) -> None:
        """Adjust the third filter (status / method / none) per report."""
        report = self.report_var.get()
        if report == "Bookings Report":
            self.choice_label.config(text="Status:")
            self.choice_combo["values"] = ["All", *BOOKING_STATUSES]
            self.choice_var.set("All")
            self.choice_combo.config(state="readonly")
        elif report == "Payments Report":
            self.choice_label.config(text="Method:")
            self.choice_combo["values"] = ["All", *PAYMENT_METHODS]
            self.choice_var.set("All")
            self.choice_combo.config(state="readonly")
        else:  # Hall Booking Summary has no third filter.
            self.choice_label.config(text="")
            self.choice_combo["values"] = []
            self.choice_var.set("")
            self.choice_combo.config(state="disabled")
        self._current_rows = []
        if self.tree is not None:
            set_tree_rows(self.tree, [])
        self.info_label.config(text="Choose filters and press 'Show Report'.")

    # -- data loading ------------------------------------------------------

    def refresh(self) -> None:
        """Run the selected report with the current filters."""
        report = self.report_var.get()
        date_from = self.from_var.get().strip() or None
        date_to = self.to_var.get().strip() or None
        choice = self.choice_var.get()
        if choice == "All":
            choice = None
        try:
            if report == "Bookings Report":
                rows = self.app.reports.bookings_report(
                    date_from=date_from, date_to=date_to, status=choice)
                self._build_tree([
                    ("booking_id", "Booking", 70),
                    ("customer", "Customer", 150),
                    ("hall", "Hall", 130),
                    ("event_date", "Date", 100),
                    ("guests", "Guests", 60),
                    ("status", "Status", 90),
                    ("total_price", "Total", 110),
                    ("total_paid", "Paid", 110),
                    ("remaining", "Remaining", 110),
                ])
                set_tree_rows(self.tree, [
                    (r["booking_id"], r["customer"], r["hall"],
                     r["event_date"], r["guests"], r["status"],
                     fmt_money(r["total_price"]), fmt_money(r["total_paid"]),
                     fmt_money(r["remaining"]))
                    for r in rows
                ])
            elif report == "Payments Report":
                rows = self.app.reports.payments_report(
                    date_from=date_from, date_to=date_to, method=choice)
                self._build_tree([
                    ("payment_id", "Payment", 70),
                    ("booking_id", "Booking", 70),
                    ("customer", "Customer", 150),
                    ("payment_date", "Date", 160),
                    ("amount", "Amount", 110),
                    ("method", "Method", 110),
                    ("booking_status", "Booking Status", 110),
                ])
                set_tree_rows(self.tree, [
                    (r["payment_id"], r["booking_id"], r["customer"],
                     r["payment_date"], fmt_money(r["amount"]), r["method"],
                     r["booking_status"])
                    for r in rows
                ])
            else:  # Hall Booking Summary
                rows = self.app.reports.hall_booking_summary(
                    date_from=date_from, date_to=date_to)
                self._build_tree([
                    ("hall_id", "Hall ID", 70),
                    ("hall", "Hall", 200),
                    ("booking_count", "Bookings", 100),
                ])
                set_tree_rows(self.tree, [
                    (r["hall_id"], r["hall"], r["booking_count"])
                    for r in rows
                ])
        except ValidationError as exc:
            show_error("Reports", str(exc))
            return
        self._current_rows = rows
        self._current_fieldnames = list(rows[0].keys()) if rows else []
        if rows:
            self.info_label.config(text=f"{len(rows)} row(s).")
        else:
            self.info_label.config(text="No rows match the filters.")

    # -- CSV export ------------------------------------------------------------

    def _export_csv(self) -> None:
        if not self._current_rows and not self._current_fieldnames:
            show_error("Export CSV", "Show a report first.")
            return
        path = filedialog.asksaveasfilename(
            title="Export report as CSV",
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")])
        if not path:
            return  # the user cancelled the dialog
        try:
            export_to_csv(self._current_rows, path, self._current_fieldnames)
        except ValidationError as exc:
            show_error("Export CSV", str(exc))
            return
        show_info("Export CSV", f"Report exported to:\n{path}")
        self.app.status(f"Report exported to {path}.")
