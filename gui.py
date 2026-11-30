"""Application shell — the main window, navigation and screen assembly.

One ``Tk`` window: a navigation sidebar on the left, a header on top,
one content container in the middle (one ``Frame`` per screen, raised
with ``tkraise()``) and a status bar at the bottom.

This file only ASSEMBLES the application: it creates the ``Database``
and the six services, builds the seven screens and switches between
them. It contains no SQL and no business rule — every screen calls
the service layer (``service.py``) for its data.
"""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import ttk

from database import Database
from gui_bookings import BookingsScreen
from gui_catalog import CatalogScreen
from gui_customers import CustomersScreen
from gui_dashboard import DashboardScreen
from gui_halls import HallsScreen
from gui_payments import PaymentsScreen
from gui_reports import ReportsScreen
from service import (
    BookingService,
    CatalogService,
    CustomerService,
    HallService,
    PaymentService,
    ReportService,
)

#: Sidebar entries in order: (key, button label, screen class).
SCREENS = [
    ("dashboard", "Dashboard", DashboardScreen),
    ("customers", "Customers", CustomersScreen),
    ("halls", "Halls", HallsScreen),
    ("catalog", "Packages & Services", CatalogScreen),
    ("bookings", "Bookings", BookingsScreen),
    ("payments", "Payments", PaymentsScreen),
    ("reports", "Search & Reports", ReportsScreen),
]


class App:
    """The running application: services + the seven screens."""

    def __init__(self, root: tk.Tk, db_path: str | Path) -> None:
        self.root = root
        self.root.title("Wedding Hall Management System")
        self.root.geometry("1200x750")

        # -- services (bottom-up: database first, then the logic) --
        self.db = Database(db_path)
        self.db.initialize()
        self.customers = CustomerService(self.db)
        self.halls = HallService(self.db)
        self.catalog = CatalogService(self.db)
        self.bookings = BookingService(self.db)
        self.payments = PaymentService(self.db)
        self.reports = ReportService(self.db)

        self._apply_style()

        # -- header --
        header = ttk.Frame(root)
        header.pack(side=tk.TOP, fill=tk.X)
        header_label = ttk.Label(
            header, text="Wedding Hall Management System",
            font=("", 14, "bold"))
        header_label.pack(side=tk.LEFT, padx=10, pady=8)

        # -- status bar (packed first so it stays at the bottom) --
        self.status_var = tk.StringVar(value="Ready.")
        status_bar = ttk.Label(root, textvariable=self.status_var,
                               relief=tk.SUNKEN, anchor=tk.W)
        status_bar.pack(side=tk.BOTTOM, fill=tk.X)

        # -- navigation sidebar (packed left, before the content area) --
        sidebar = ttk.Frame(root, padding=5)
        sidebar.pack(side=tk.LEFT, fill=tk.Y)
        nav_label = ttk.Label(sidebar, text="Menu", font=("", 11, "bold"))
        nav_label.pack(anchor=tk.W, pady=(0, 5))
        self._nav_buttons: dict[str, ttk.Button] = {}
        for key, label, _ in SCREENS:
            button = ttk.Button(sidebar, text=label, width=22,
                                command=lambda k=key: self.show(k))
            button.pack(fill=tk.X, pady=2)
            self._nav_buttons[key] = button

        # -- content container: one Frame per screen, raised on demand --
        self.container = ttk.Frame(root)
        self.container.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.screens: dict[str, ttk.Frame] = {}
        for key, _label, screen_class in SCREENS:
            screen = screen_class(self.container, self)
            screen.grid(row=0, column=0, sticky="nsew")
            self.screens[key] = screen
        self.container.rowconfigure(0, weight=1)
        self.container.columnconfigure(0, weight=1)

        self.current_screen: str | None = None
        self.show("dashboard")
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    # -- styling ------------------------------------------------------------

    @staticmethod
    def _apply_style() -> None:
        """A small, consistent look (ttk.Style; no custom colours)."""
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass  # keep the platform default theme when "clam" is missing
        style.configure("TButton", padding=4)
        style.configure("Treeview", rowheight=24)
        style.configure("Treeview.Heading", font=("", 10, "bold"))

    # -- navigation ----------------------------------------------------------

    def show(self, key: str) -> None:
        """Raise one screen (and refresh it from the database)."""
        screen = self.screens[key]
        screen.tkraise()
        self.current_screen = key
        screen.refresh()
        self.status(f"{dict((k, label) for k, label, _ in SCREENS)[key]} — ready.")

    def refresh_all(self) -> None:
        """Refresh every screen (called after any successful change)."""
        for screen in self.screens.values():
            screen.refresh()

    def status(self, text: str) -> None:
        """Write a short message in the bottom status bar."""
        self.status_var.set(text)

    def _on_close(self) -> None:
        """Close the database connection, then close the window."""
        try:
            self.db.close()
        finally:
            self.root.destroy()


def run(db_path: str | Path | None = None) -> int:
    """Create the window, build the app and start the main loop.

    The database file lives next to this module (``wedding_hall.db``)
    and is created on first launch. No demo data is seeded and no
    browser or server is involved — this is a desktop program.
    """
    if db_path is None:
        db_path = Path(__file__).with_name("wedding_hall.db")
    root = tk.Tk()
    App(root, db_path)
    root.mainloop()
    return 0
