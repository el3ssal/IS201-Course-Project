"""Wedding Hall Management System (Tkinter Desktop Edition) — entry point.

Run:  python3 main.py        (Linux / macOS)
       python main.py         (Windows)

This is a desktop program: it opens one Tkinter window and stores its
data in ``wedding_hall.db`` next to this file (created on first launch).
No demo data is seeded automatically, no browser and no server are used.

This file is the only one that knows all three tiers (TA W10 slide 19):
it builds them bottom-up — the database first, then the six logic-tier
services, then the presentation tier (``App`` from ``gui``) — and starts
the Tkinter main loop.
"""

from __future__ import annotations

import tkinter as tk
from pathlib import Path

from database import Database
from gui import App
from service import (
    BookingService,
    CatalogService,
    CustomerService,
    HallService,
    PaymentService,
    ReportService,
)


def main() -> int:
    db = Database(Path(__file__).with_name("wedding_hall.db"))
    db.initialize()
    customers = CustomerService(db)
    halls = HallService(db)
    catalog = CatalogService(db)
    bookings = BookingService(db)
    payments = PaymentService(db)
    reports = ReportService(db)
    root = tk.Tk()
    App(root, db, customers=customers, halls=halls, catalog=catalog,
        bookings=bookings, payments=payments, reports=reports)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
