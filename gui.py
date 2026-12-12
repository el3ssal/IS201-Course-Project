"""Wedding Hall Management System — graphical interface (one file).

The whole presentation tier lives in this single file, exactly as the
TA's Week 10 capstone pattern requires (``gui.py``; see slide 5 of
``Python_W10.pptx``: ``database.py``, ``models.py``, ``service.py``,
``gui.py``, ``main.py`` — one file per tier role, all in one folder).

The file is organised in sections, in the order the screens appear
in the sidebar:

1. Shared helpers — money formatting/parsing, dialogs, Treeview
   construction (used by every screen).
2. Dashboard screen (FR-01–FR-05)
3. Customers screen (FR-06–FR-12)
4. Halls screen (FR-13–FR-19)
5. Packages & Services screen (FR-20–FR-26)
6. Bookings screen (FR-27–FR-41, BR-01–BR-18)
7. Payments screen (FR-42–FR-45)
8. Search & Reports screen (FR-46–FR-51)
9. Application shell — the main window, navigation and screen
   assembly (``class App``; ``main.py`` builds the database and the
   six services and passes them to ``App`` — TA W10 slide 19).

Rules this file follows (W10 slides 3, 6, 23): the GUI never writes
SQL (every screen calls the service layer in ``service.py``), the
logic tier never imports tkinter, imports go downward only
(presentation -> logic -> data), and errors travel upward as
``ValidationError`` which the GUI shows with a dialog.
"""

from __future__ import annotations

import re
import sqlite3
import tkinter as tk
from decimal import Decimal, InvalidOperation
from tkinter import filedialog, messagebox, ttk

from models import (
    BOOKING_STATUSES,
    HALL_STATUSES,
    PAYMENT_METHODS,
    SERVICE_PRICING_TYPES,
    ValidationError,
)
from service import export_to_csv, load_demo_data
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from database import Database
    from service import (
        BookingService,
        CatalogService,
        CustomerService,
        HallService,
        PaymentService,
        ReportService,
    )


##############################################################################
# Shared helpers
##############################################################################
# Shared helpers for the Tkinter screens.
#
# Every screen imports from here instead of re-implementing the same
# small jobs: money formatting/parsing, integer parsing, message boxes
# and Treeview construction. Nothing in this file talks to the database
# or knows a business rule — it only formats and displays.


def fmt_money(piasters: int) -> str:
    """Format integer piasters as EGP, e.g. 1485000 -> ``14,850.00 EGP``."""
    sign = "-" if piasters < 0 else ""
    amount = abs(int(piasters))
    return f"{sign}{amount // 100:,}.{amount % 100:02d} EGP"


def parse_money_egp(text: str, label: str = "Amount") -> int:
    """Parse an amount typed in EGP (``15000`` or ``15000.50``) to piasters.

    Uses ``Decimal`` so ``0.1 + 0.2`` style float errors never reach
    the database. More than two decimals is rejected.
    """
    raw = text.strip().replace(",", "")
    if not raw:
        raise ValidationError(f"{label} is required.")
    try:
        value = Decimal(raw)
    except InvalidOperation:
        raise ValidationError(
            f"{label} must be a number (e.g. 15000 or 15000.50)."
        ) from None
    if value < 0:
        raise ValidationError(f"{label} cannot be negative.")
    if value != value.quantize(Decimal("0.01")):
        raise ValidationError(f"{label} can have at most two decimals.")
    return int(value * 100)


def parse_int(text: str, label: str) -> int:
    """Parse a whole-number field, with a clear message on bad input."""
    raw = text.strip()
    if not raw:
        raise ValidationError(f"{label} is required.")
    try:
        return int(raw)
    except ValueError:
        raise ValidationError(f"{label} must be a whole number.") from None


# -- input filters ----------------------------------------------------------
# Attached to Entry widgets so obviously wrong characters cannot be typed
# at all (letters in a phone field, a second dot in a price, ...), and
# date/time fields format themselves while typing (20261225 -> 2026-12-25).
# These are a convenience only: the model/service layer still validates
# every value on save, so bad data cannot reach the database even if it
# arrives from somewhere other than these screens.

def _attach_entry_filter(entry: ttk.Entry, pattern: re.Pattern,
                         max_len: int | None = None) -> None:
    """Let ``entry`` accept only text that fully matches ``pattern``."""

    def validate(proposed: str) -> bool:
        if max_len is not None and len(proposed) > max_len:
            return False
        return pattern.fullmatch(proposed) is not None

    callback = entry.register(validate)
    entry.configure(validate="key", validatecommand=(callback, "%P"))
    entry._filter_callback = callback  # keep the Tk command alive


def filter_digits(entry: ttk.Entry) -> None:
    """Whole numbers only (0-9, no sign, no letters)."""
    _attach_entry_filter(entry, re.compile(r"[0-9]*"))


def filter_money(entry: ttk.Entry) -> None:
    """A non-negative amount with at most two decimals."""
    _attach_entry_filter(entry, re.compile(r"[0-9]*(\.[0-9]{0,2})?"))


def filter_phone(entry: ttk.Entry) -> None:
    """Digits only, at most 11 (the model checks the 01 rule on save)."""
    _attach_entry_filter(entry, re.compile(r"[0-9]*"), max_len=11)


def filter_no_spaces(entry: ttk.Entry) -> None:
    """Anything except whitespace (used for email addresses)."""
    _attach_entry_filter(entry, re.compile(r"\S*"))


def _attach_auto_format(entry: ttk.Entry, var: tk.StringVar,
                        groups: tuple[int, ...], separator: str) -> None:
    """Format digits into groups while typing, e.g. groups (4, 2, 2)
    with '-' turns 20261225 into 2026-12-25. Non-digits are dropped,
    extra digits are ignored, and backspacing over a separator also
    removes a digit so deletion never gets stuck on the separator."""
    initial = var.get()
    state = {
        "busy": False,
        "digits": "".join(ch for ch in initial if ch.isdigit()),
        "text": initial,
    }

    def on_write(*_args) -> None:
        if state["busy"]:
            return
        text = var.get()
        digits = "".join(ch for ch in text if ch.isdigit())
        if digits == state["digits"] and len(text) < len(state["text"]):
            digits = digits[:-1]  # deleted a separator: drop a digit too
        digits = digits[:sum(groups)]
        parts, pos = [], 0
        for size in groups:
            part = digits[pos:pos + size]
            if part:
                parts.append(part)
            pos += size
        formatted = separator.join(parts)
        state["digits"], state["text"] = digits, formatted
        if formatted != text:
            state["busy"] = True
            try:
                var.set(formatted)
            finally:
                state["busy"] = False
            entry.icursor(tk.END)

    var.trace_add("write", on_write)


def filter_date(entry: ttk.Entry, var: tk.StringVar) -> None:
    """Auto-format a date as YYYY-MM-DD while typing digits."""
    _attach_auto_format(entry, var, (4, 2, 2), "-")


def filter_time(entry: ttk.Entry, var: tk.StringVar) -> None:
    """Auto-format a time as HH:MM while typing digits."""
    _attach_auto_format(entry, var, (2, 2), ":")


def show_error(title: str, message: str) -> None:
    """Show an error dialog (the GUI side of a ValidationError)."""
    messagebox.showerror(title, message)


def show_info(title: str, message: str) -> None:
    """Show an information dialog (success feedback)."""
    messagebox.showinfo(title, message)


def ask_yes_no(title: str, message: str) -> bool:
    """Ask a yes/no question; returns True only when the user says Yes."""
    return messagebox.askyesno(title, message)


def make_tree(parent, columns: list[tuple[str, str, int]]):
    """Build a Treeview with a vertical scrollbar.

    ``columns`` is a list of ``(key, heading, width)`` triples.
    Returns ``(tree, frame)`` — the caller packs ``frame``; the frame
    itself uses ``pack`` for the tree and its scrollbar, so a screen
    must never also use ``grid`` inside that frame (layout rule).
    """
    frame = ttk.Frame(parent)
    tree = ttk.Treeview(frame, columns=[key for key, _, _ in columns],
                        show="headings", selectmode="browse")
    for key, heading, width in columns:
        tree.heading(key, text=heading)
        tree.column(key, width=width, anchor=tk.W)
    scrollbar = ttk.Scrollbar(frame, orient=tk.VERTICAL, command=tree.yview)
    tree.configure(yscrollcommand=scrollbar.set)
    tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
    return tree, frame

class ScrollableFrame(ttk.Frame):
    """A vertically scrollable container for screens taller than the window.

    Screens pack their content into ``self.body`` instead of into the
    screen itself, so the action buttons at the bottom stay reachable
    (by scrolling) on small windows and at high display scaling, where
    the content is taller than the window and ``pack`` would otherwise
    squeeze the last widgets to nothing. The scrollbar only appears
    when the content does not fit; when it fits, the content still
    stretches to fill the window, exactly as before.
    """

    def __init__(self, parent) -> None:
        super().__init__(parent)
        self.canvas = tk.Canvas(self, highlightthickness=0)
        try:
            self.canvas.configure(
                background=ttk.Style().lookup("TFrame", "background"))
        except tk.TclError:
            pass
        self._scrollbar = ttk.Scrollbar(
            self, orient=tk.VERTICAL, command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self._scrollbar.set)
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.body = ttk.Frame(self.canvas)
        self._window = self.canvas.create_window(
            (0, 0), window=self.body, anchor=tk.NW)
        self.body.bind("<Configure>", self._sync_scroll)
        self.canvas.bind("<Configure>", self._sync_scroll)
        # One shared wheel handler per frame: each frame only scrolls
        # when the pointer is over its own content.
        self.canvas.bind_all("<MouseWheel>", self._on_wheel, add=True)
        self.canvas.bind_all("<Button-4>", self._on_wheel, add=True)
        self.canvas.bind_all("<Button-5>", self._on_wheel, add=True)

    def _sync_scroll(self, _event=None) -> None:
        """Keep the scroll region, the body size and the scrollbar right."""
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        width = self.canvas.winfo_width()
        height = max(self.body.winfo_reqheight(), self.canvas.winfo_height())
        self.canvas.itemconfigure(self._window, width=width, height=height)
        if self.body.winfo_reqheight() <= self.canvas.winfo_height():
            self._scrollbar.pack_forget()
        else:
            self._scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

    def _on_wheel(self, event) -> None:
        """Scroll this frame when the pointer is over its content."""
        widget = event.widget
        if widget is None or not self._inside_body(widget):
            return
        # Widgets that scroll themselves keep their own behaviour.
        if widget.winfo_class() in ("Treeview", "Listbox", "Text",
                                    "TCombobox"):
            return
        if event.num == 4:
            steps = -1
        elif event.num == 5:
            steps = 1
        else:
            steps = -1 if event.delta > 0 else 1
        self.canvas.yview_scroll(steps, "units")

    def _inside_body(self, widget) -> bool:
        """True when ``widget`` is the body or one of its descendants."""
        target = str(self.body)
        current = widget
        while current is not None:
            if str(current) == target:
                return True
            parent = current.winfo_parent()
            if not parent:
                return False
            try:
                current = current.nametowidget(parent)
            except tk.TclError:
                return False
        return False



def set_tree_rows(tree, rows: list[tuple]) -> None:
    """Replace the rows of a Treeview (clears the old ones first)."""
    for item in tree.get_children():
        tree.delete(item)
    for row in rows:
        tree.insert("", tk.END, values=row)


def selected_id(tree) -> int | None:
    """The id (first column) of the selected row, or None."""
    selection = tree.selection()
    if not selection:
        return None
    values = tree.item(selection[0], "values")
    if not values:
        return None
    try:
        return int(values[0])
    except (ValueError, TypeError):
        return None


##############################################################################
# 1. Dashboard screen (FR-01–FR-05)
##############################################################################
# Dashboard screen — live figures from the service layer (FR-01–FR-05).
#
# Shows total active halls, upcoming bookings, pending bookings and
# this month's payments, plus a small table of upcoming bookings.
# Every number is computed from SQLite through ``ReportService``;
# nothing is hardcoded.


class DashboardScreen(ttk.Frame):
    """The first screen: figures + upcoming bookings."""

    def __init__(self, parent, app) -> None:
        super().__init__(parent)
        self.app = app
        # Scrollable content: this screen can be taller than a small
        # window (and at high display scaling), so its bottom buttons
        # stay reachable by scrolling instead of being cut off.
        scroll = ScrollableFrame(self)
        scroll.pack(fill=tk.BOTH, expand=True)
        body = scroll.body


        title = ttk.Label(body, text="Dashboard", font=("", 14, "bold"))
        title.pack(anchor=tk.W, padx=10, pady=(10, 4))

        # -- four figure cards in one row (a grid inside this frame) --
        cards = ttk.Frame(body)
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
            body, text="Upcoming bookings", font=("", 11, "bold")
        )
        upcoming_label.pack(anchor=tk.W, padx=10, pady=(10, 2))
        self.tree, tree_frame = make_tree(body, [
            ("id", "ID", 50),
            ("customer", "Customer", 180),
            ("hall", "Hall", 150),
            ("date", "Date", 110),
            ("time", "Time", 90),
            ("status", "Status", 100),
        ])
        tree_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        self.info_label = ttk.Label(body, text="")
        self.info_label.pack(anchor=tk.W, padx=10, pady=2)

        buttons = ttk.Frame(body)
        buttons.pack(fill=tk.X, padx=10, pady=(2, 10))
        demo_button = ttk.Button(buttons, text="Load Demo Data",
                                 command=self._load_demo_data)
        demo_button.pack(side=tk.LEFT, padx=2)
        refresh_button = ttk.Button(buttons, text="Refresh",
                                    command=self.refresh)
        refresh_button.pack(side=tk.RIGHT, padx=2)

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

    def _load_demo_data(self) -> None:
        """Load the demo dataset into an EMPTY database (FR-52).

        Manual only: nothing is seeded automatically on launch. The
        guard refuses when the database already holds any rows, so
        demo data can never duplicate or mix with real data.
        """
        if (self.app.customers.list_customers()
                or self.app.halls.list_halls()
                or self.app.catalog.list_packages()
                or self.app.catalog.list_services()
                or self.app.bookings.list_bookings()):
            show_error(
                "Load Demo Data",
                "The database is not empty — demo data can only be "
                "loaded into an empty database.")
            return
        if not ask_yes_no(
            "Load Demo Data",
            "Load the demo data? This adds 2 demo halls, 1 demo "
            "customer, 1 demo package and 2 demo services. You can "
            "delete them afterwards from their screens."):
            return
        try:
            load_demo_data(self.app.db)
        except (ValidationError, sqlite3.IntegrityError) as exc:
            show_error("Load Demo Data", str(exc))
            return
        self.app.refresh_all()
        show_info(
            "Load Demo Data",
            "Demo data loaded: 2 halls, 1 customer, 1 package and "
            "2 services.")
        self.app.status("Demo data loaded.")


##############################################################################
# 2. Customers screen (FR-06–FR-12)
##############################################################################
# Customers screen — full CRUD, search, and customer details (FR-06–FR-12).
#
# Layout: a search row on top, the customer table in the middle, the
# form below it (``grid``), action buttons, and at the bottom the
# selected customer's bookings. Selecting a row fills the form and
# loads that customer's bookings.


class CustomersScreen(ttk.Frame):
    """Customers: search, add, update, delete, view bookings."""

    def __init__(self, parent, app) -> None:
        super().__init__(parent)
        self.app = app
        self.selected_customer_id: int | None = None
        # Scrollable content: this screen can be taller than a small
        # window (and at high display scaling), so its bottom buttons
        # stay reachable by scrolling instead of being cut off.
        scroll = ScrollableFrame(self)
        scroll.pack(fill=tk.BOTH, expand=True)
        body = scroll.body


        title = ttk.Label(body, text="Customers", font=("", 14, "bold"))
        title.pack(anchor=tk.W, padx=10, pady=(10, 4))

        # -- search row --
        search_frame = ttk.Frame(body)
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
        self.tree, tree_frame = make_tree(body, [
            ("id", "ID", 50),
            ("name", "Name", 200),
            ("phone", "Phone", 150),
            ("email", "Email", 220),
        ])
        tree_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

        self.info_label = ttk.Label(body, text="")
        self.info_label.pack(anchor=tk.W, padx=10)

        # -- form (grid) --
        form = ttk.LabelFrame(body, text="Customer details", padding=10)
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
            if text == "Phone:":
                filter_phone(entry)
            elif text == "Email (optional):":
                filter_no_spaces(entry)
            self.entries[text] = entry
        form.columnconfigure(1, weight=1)

        # -- action buttons --
        buttons = ttk.Frame(body)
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
            body, text="Bookings of the selected customer",
            font=("", 11, "bold"))
        bookings_label.pack(anchor=tk.W, padx=10, pady=(8, 2))
        self.bookings_tree, bookings_frame = make_tree(body, [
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
        self.phone_var.set(customer.phone.replace(" ", ""))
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


##############################################################################
# 3. Halls screen (FR-13–FR-19)
##############################################################################
# Halls screen — full CRUD, status filter, activate/deactivate (FR-13–FR-19).
#
# A hall has three statuses: Active, Maintenance, Inactive. Only Active
# halls can receive new bookings (enforced by the service layer; the
# booking screen therefore only offers Active halls).


class HallsScreen(ttk.Frame):
    """Halls: search, filter by status, add, update, delete, (de)activate."""

    def __init__(self, parent, app) -> None:
        super().__init__(parent)
        self.app = app
        self.selected_hall_id: int | None = None
        # Scrollable content: this screen can be taller than a small
        # window (and at high display scaling), so its bottom buttons
        # stay reachable by scrolling instead of being cut off.
        scroll = ScrollableFrame(self)
        scroll.pack(fill=tk.BOTH, expand=True)
        body = scroll.body


        title = ttk.Label(body, text="Halls", font=("", 14, "bold"))
        title.pack(anchor=tk.W, padx=10, pady=(10, 4))

        # -- search + status filter row --
        filter_frame = ttk.Frame(body)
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
        self.tree, tree_frame = make_tree(body, [
            ("id", "ID", 50),
            ("name", "Name", 200),
            ("capacity", "Capacity", 90),
            ("price", "Base Price", 130),
            ("status", "Status", 110),
        ])
        tree_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

        self.info_label = ttk.Label(body, text="")
        self.info_label.pack(anchor=tk.W, padx=10)

        # -- form (grid) --
        form = ttk.LabelFrame(body, text="Hall details", padding=10)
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
        filter_digits(capacity_entry)
        price_label = ttk.Label(form, text="Base price (EGP):")
        price_label.grid(row=2, column=0, sticky=tk.W, padx=5, pady=3)
        price_entry = ttk.Entry(form, textvariable=self.price_var, width=20)
        price_entry.grid(row=2, column=1, sticky=tk.W, padx=5, pady=3)
        filter_money(price_entry)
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
        buttons = ttk.Frame(body)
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


##############################################################################
# 4. Packages & Services screen (FR-20–FR-26)
##############################################################################
# Packages & Services screen — catalog CRUD and package links (FR-20–FR-26).
#
# Three areas: packages (left), services (right) and, below them, the
# package↔service links. A package includes several services and a
# service can belong to several packages (Many-to-Many, junction table
# ``package_services``); duplicates are prevented by the service layer.


class CatalogScreen(ttk.Frame):
    """Packages, services, and which services a package includes."""

    def __init__(self, parent, app) -> None:
        super().__init__(parent)
        self.app = app
        self.selected_package_id: int | None = None
        self.selected_service_id: int | None = None
        # Scrollable content: this screen can be taller than a small
        # window (and at high display scaling), so its bottom buttons
        # stay reachable by scrolling instead of being cut off.
        scroll = ScrollableFrame(self)
        scroll.pack(fill=tk.BOTH, expand=True)
        body = scroll.body


        title = ttk.Label(body, text="Packages & Services",
                          font=("", 14, "bold"))
        title.pack(anchor=tk.W, padx=10, pady=(10, 4))

        # -- two columns: packages (left) and services (right) --
        columns = ttk.Frame(body)
        columns.pack(fill=tk.BOTH, expand=True, padx=10, pady=2)
        columns.columnconfigure(0, weight=1)
        columns.columnconfigure(1, weight=1)

        self._build_packages_column(columns)
        self._build_services_column(columns)

        # -- package <-> service links --
        links = ttk.LabelFrame(body, text="Services included in a package",
                               padding=10)
        links.pack(fill=tk.X, padx=10, pady=(5, 10))
        package_label = ttk.Label(links, text="Package:")
        package_label.grid(row=0, column=0, sticky=tk.W, padx=5, pady=3)
        self.link_package_var = tk.StringVar()
        self.link_package_combo = ttk.Combobox(
            links, textvariable=self.link_package_var, width=30,
            state="readonly")
        self.link_package_combo.grid(row=0, column=1, sticky=tk.W,
                                     padx=5, pady=3)
        self.link_package_combo.bind("<<ComboboxSelected>>",
                                     self._on_link_package_change)
        service_label = ttk.Label(links, text="Service:")
        service_label.grid(row=0, column=2, sticky=tk.W, padx=5, pady=3)
        self.link_service_var = tk.StringVar()
        self.link_service_combo = ttk.Combobox(
            links, textvariable=self.link_service_var, width=30,
            state="readonly")
        self.link_service_combo.grid(row=0, column=3, sticky=tk.W,
                                     padx=5, pady=3)
        add_link_button = ttk.Button(links, text="Add to Package",
                                     command=self._add_link)
        add_link_button.grid(row=0, column=4, padx=8, pady=3)
        included_label = ttk.Label(links, text="Included services:")
        included_label.grid(row=1, column=0, sticky=tk.W, padx=5, pady=3)
        self.included_var = tk.StringVar()
        self.included_listbox = tk.Listbox(links, height=4, width=60,
                                           listvariable=self.included_var)
        self.included_listbox.grid(row=1, column=1, columnspan=3,
                                   sticky=tk.EW, padx=5, pady=3)
        remove_link_button = ttk.Button(links, text="Remove Selected",
                                        command=self._remove_link)
        remove_link_button.grid(row=1, column=4, padx=8, pady=3)
        self._included_services: list = []

    # -- packages column ----------------------------------------------------

    def _build_packages_column(self, columns) -> None:
        frame = ttk.LabelFrame(columns, text="Packages", padding=8)
        frame.grid(row=0, column=0, sticky="nsew", padx=(0, 5))
        self.package_tree, tree_frame = make_tree(frame, [
            ("id", "ID", 40),
            ("name", "Name", 140),
            ("price", "Price", 100),
            ("guests", "Guests", 60),
            ("active", "Active", 55),
        ])
        tree_frame.pack(fill=tk.BOTH, expand=True)
        self.package_tree.bind("<<TreeviewSelect>>", self._on_package_select)
        self.package_info = ttk.Label(frame, text="")
        self.package_info.pack(anchor=tk.W)

        # The form lives in its own sub-frame: the column frame already
        # uses pack (tree + info label), so the form must not use grid
        # directly inside it (never mix pack/grid in one parent).
        form_frame = ttk.Frame(frame)
        form_frame.pack(fill=tk.X)
        self.pkg_name_var = tk.StringVar()
        self.pkg_price_var = tk.StringVar()
        self.pkg_guests_var = tk.StringVar()
        self.pkg_extra_var = tk.StringVar()
        self.pkg_duration_var = tk.StringVar()
        self.pkg_desc_var = tk.StringVar()
        fields = [("Name:", self.pkg_name_var),
                  ("Base price (EGP):", self.pkg_price_var),
                  ("Included guests:", self.pkg_guests_var),
                  ("Extra guest price (EGP):", self.pkg_extra_var),
                  ("Min. duration (minutes):", self.pkg_duration_var),
                  ("Description:", self.pkg_desc_var)]
        for row, (text, var) in enumerate(fields):
            label = ttk.Label(form_frame, text=text)
            label.grid(row=row, column=0, sticky=tk.W, padx=5, pady=2)
            entry = ttk.Entry(form_frame, textvariable=var, width=25)
            entry.grid(row=row, column=1, sticky=tk.EW, padx=5, pady=2)
            if text in ("Base price (EGP):", "Extra guest price (EGP):"):
                filter_money(entry)
            elif text in ("Included guests:", "Min. duration (minutes):"):
                filter_digits(entry)
        form_frame.columnconfigure(1, weight=1)

        buttons = ttk.Frame(form_frame)
        buttons.grid(row=len(fields), column=0, columnspan=2,
                     sticky=tk.W, pady=4)
        add_button = ttk.Button(buttons, text="Add Package",
                                command=self._add_package)
        add_button.pack(side=tk.LEFT, padx=2)
        update_button = ttk.Button(buttons, text="Update",
                                   command=self._update_package)
        update_button.pack(side=tk.LEFT, padx=2)
        delete_button = ttk.Button(buttons, text="Delete",
                                   command=self._delete_package)
        delete_button.pack(side=tk.LEFT, padx=2)
        toggle_button = ttk.Button(buttons, text="Activate/Deactivate",
                                   command=self._toggle_package)
        toggle_button.pack(side=tk.LEFT, padx=2)

    # -- services column -----------------------------------------------------

    def _build_services_column(self, columns) -> None:
        frame = ttk.LabelFrame(columns, text="Services", padding=8)
        frame.grid(row=0, column=1, sticky="nsew", padx=(5, 0))
        self.service_tree, tree_frame = make_tree(frame, [
            ("id", "ID", 40),
            ("name", "Name", 140),
            ("price", "Price", 100),
            ("type", "Type", 80),
            ("active", "Active", 55),
        ])
        tree_frame.pack(fill=tk.BOTH, expand=True)
        self.service_tree.bind("<<TreeviewSelect>>", self._on_service_select)
        self.service_info = ttk.Label(frame, text="")
        self.service_info.pack(anchor=tk.W)

        # Same rule as the packages column: the form lives in its own
        # sub-frame because the column frame already uses pack.
        form_frame = ttk.Frame(frame)
        form_frame.pack(fill=tk.X)
        self.svc_name_var = tk.StringVar()
        self.svc_price_var = tk.StringVar()
        self.svc_type_var = tk.StringVar(value="per_event")
        self.svc_desc_var = tk.StringVar()
        fields = [("Name:", self.svc_name_var),
                  ("Unit price (EGP):", self.svc_price_var),
                  ("Description:", self.svc_desc_var)]
        for row, (text, var) in enumerate(fields):
            label = ttk.Label(form_frame, text=text)
            label.grid(row=row, column=0, sticky=tk.W, padx=5, pady=2)
            entry = ttk.Entry(form_frame, textvariable=var, width=25)
            entry.grid(row=row, column=1, sticky=tk.EW, padx=5, pady=2)
            if text == "Unit price (EGP):":
                filter_money(entry)
        type_label = ttk.Label(form_frame, text="Pricing type:")
        type_label.grid(row=3, column=0, sticky=tk.W, padx=5, pady=2)
        type_combo = ttk.Combobox(form_frame, textvariable=self.svc_type_var,
                                  width=22, values=list(SERVICE_PRICING_TYPES),
                                  state="readonly")
        type_combo.grid(row=3, column=1, sticky=tk.W, padx=5, pady=2)
        form_frame.columnconfigure(1, weight=1)

        buttons = ttk.Frame(form_frame)
        buttons.grid(row=4, column=0, columnspan=2, sticky=tk.W, pady=4)
        add_button = ttk.Button(buttons, text="Add Service",
                                command=self._add_service)
        add_button.pack(side=tk.LEFT, padx=2)
        update_button = ttk.Button(buttons, text="Update",
                                   command=self._update_service)
        update_button.pack(side=tk.LEFT, padx=2)
        delete_button = ttk.Button(buttons, text="Delete",
                                   command=self._delete_service)
        delete_button.pack(side=tk.LEFT, padx=2)
        toggle_button = ttk.Button(buttons, text="Activate/Deactivate",
                                   command=self._toggle_service)
        toggle_button.pack(side=tk.LEFT, padx=2)

    # -- data loading ------------------------------------------------------

    def refresh(self) -> None:
        """Reload packages, services and the link comboboxes."""
        try:
            packages = self.app.catalog.list_packages()
            services = self.app.catalog.list_services()
        except ValidationError as exc:
            show_error("Packages & Services", str(exc))
            return
        set_tree_rows(self.package_tree, [
            (p.id, p.name, fmt_money(p.base_price), p.included_guests,
             "Yes" if p.is_active else "No")
            for p in packages
        ])
        set_tree_rows(self.service_tree, [
            (s.id, s.name, fmt_money(s.unit_price), s.pricing_type,
             "Yes" if s.is_active else "No")
            for s in services
        ])
        self.package_info.config(text=f"{len(packages)} package(s).")
        self.service_info.config(text=f"{len(services)} service(s).")
        self._packages = packages
        self._services = services
        self.link_package_combo["values"] = [
            f"{p.id} — {p.name}" for p in packages
        ]
        self.link_service_combo["values"] = [
            f"{s.id} — {s.name}" for s in services
        ]
        self._refresh_included()

    def _on_package_select(self, event=None) -> None:
        package_id = selected_id(self.package_tree)
        if package_id is None:
            return
        try:
            package = self.app.catalog.get_package(package_id)
        except ValidationError as exc:
            show_error("Packages", str(exc))
            return
        self.selected_package_id = package.id
        self.pkg_name_var.set(package.name)
        self.pkg_price_var.set(f"{package.base_price / 100:.2f}")
        self.pkg_guests_var.set(str(package.included_guests))
        self.pkg_extra_var.set(f"{package.extra_guest_price / 100:.2f}")
        self.pkg_duration_var.set(str(package.min_duration_minutes))
        self.pkg_desc_var.set(package.description or "")
        self.link_package_var.set(f"{package.id} — {package.name}")
        self._refresh_included()

    def _on_service_select(self, event=None) -> None:
        service_id = selected_id(self.service_tree)
        if service_id is None:
            return
        try:
            service = self.app.catalog.get_service(service_id)
        except ValidationError as exc:
            show_error("Services", str(exc))
            return
        self.selected_service_id = service.id
        self.svc_name_var.set(service.name)
        self.svc_price_var.set(f"{service.unit_price / 100:.2f}")
        self.svc_type_var.set(service.pricing_type)
        self.svc_desc_var.set(service.description or "")
        self.link_service_var.set(f"{service.id} — {service.name}")

    def _on_link_package_change(self, event=None) -> None:
        self._refresh_included()

    def _refresh_included(self) -> None:
        """Show the services included in the package chosen above."""
        text = self.link_package_var.get()
        if not text:
            self.included_var.set(())
            self._included_services = []
            return
        try:
            package_id = int(text.split(" — ", 1)[0])
            included = self.app.catalog.list_package_services(package_id)
        except (ValueError, ValidationError):
            self.included_var.set(())
            self._included_services = []
            return
        self._included_services = included
        self.included_var.set(tuple(
            f"{s.name} — {fmt_money(s.unit_price)} ({s.pricing_type})"
            for s in included
        ))

    # -- package actions ----------------------------------------------------

    def _read_package_form(self) -> dict:
        return {
            "name": self.pkg_name_var.get(),
            "base_price": parse_money_egp(self.pkg_price_var.get(),
                                          "Base price"),
            "included_guests": parse_int(self.pkg_guests_var.get(),
                                         "Included guests"),
            "extra_guest_price": parse_money_egp(
                self.pkg_extra_var.get(), "Extra guest price"),
            "min_duration_minutes": parse_int(self.pkg_duration_var.get(),
                                              "Min. duration"),
            "description": self.pkg_desc_var.get().strip() or None,
        }

    def _add_package(self) -> None:
        try:
            data = self._read_package_form()
            new_id = self.app.catalog.add_package(**data)
        except ValidationError as exc:
            show_error("Add Package", str(exc))
            return
        show_info("Add Package", f"Package #{new_id} was added.")
        self.app.refresh_all()
        self.app.status(f"Package #{new_id} added.")

    def _update_package(self) -> None:
        if self.selected_package_id is None:
            show_error("Update Package",
                       "Select a package from the table first.")
            return
        try:
            data = self._read_package_form()
            self.app.catalog.update_package(self.selected_package_id, **data)
        except ValidationError as exc:
            show_error("Update Package", str(exc))
            return
        show_info("Update Package", "Package was updated.")
        self.app.refresh_all()

    def _delete_package(self) -> None:
        if self.selected_package_id is None:
            show_error("Delete Package",
                       "Select a package from the table first.")
            return
        if not ask_yes_no(
            "Delete Package",
            f"Delete package #{self.selected_package_id}? "
            "This is only possible when no bookings use it."):
            return
        try:
            self.app.catalog.delete_package(self.selected_package_id)
        except ValidationError as exc:
            show_error("Delete Package", str(exc))
            return
        show_info("Delete Package", "Package was deleted.")
        self.selected_package_id = None
        self.app.refresh_all()

    def _toggle_package(self) -> None:
        if self.selected_package_id is None:
            show_error("Activate/Deactivate",
                       "Select a package from the table first.")
            return
        try:
            package = self.app.catalog.get_package(self.selected_package_id)
            self.app.catalog.set_package_active(
                self.selected_package_id, not package.is_active)
            state = "active" if not package.is_active else "inactive"
        except ValidationError as exc:
            show_error("Activate/Deactivate", str(exc))
            return
        show_info("Activate/Deactivate", f"Package is now {state}.")
        self.app.refresh_all()

    # -- service actions ----------------------------------------------------

    def _read_service_form(self) -> dict:
        return {
            "name": self.svc_name_var.get(),
            "unit_price": parse_money_egp(self.svc_price_var.get(),
                                          "Unit price"),
            "pricing_type": self.svc_type_var.get(),
            "description": self.svc_desc_var.get().strip() or None,
        }

    def _add_service(self) -> None:
        try:
            data = self._read_service_form()
            new_id = self.app.catalog.add_service(**data)
        except ValidationError as exc:
            show_error("Add Service", str(exc))
            return
        show_info("Add Service", f"Service #{new_id} was added.")
        self.app.refresh_all()
        self.app.status(f"Service #{new_id} added.")

    def _update_service(self) -> None:
        if self.selected_service_id is None:
            show_error("Update Service",
                       "Select a service from the table first.")
            return
        try:
            data = self._read_service_form()
            self.app.catalog.update_service(self.selected_service_id, **data)
        except ValidationError as exc:
            show_error("Update Service", str(exc))
            return
        show_info("Update Service", "Service was updated.")
        self.app.refresh_all()

    def _delete_service(self) -> None:
        if self.selected_service_id is None:
            show_error("Delete Service",
                       "Select a service from the table first.")
            return
        if not ask_yes_no(
            "Delete Service",
            f"Delete service #{self.selected_service_id}? "
            "This is only possible when no booking history uses it."):
            return
        try:
            self.app.catalog.delete_service(self.selected_service_id)
        except ValidationError as exc:
            show_error("Delete Service", str(exc))
            return
        show_info("Delete Service", "Service was deleted.")
        self.selected_service_id = None
        self.app.refresh_all()

    def _toggle_service(self) -> None:
        if self.selected_service_id is None:
            show_error("Activate/Deactivate",
                       "Select a service from the table first.")
            return
        try:
            service = self.app.catalog.get_service(self.selected_service_id)
            self.app.catalog.set_service_active(
                self.selected_service_id, not service.is_active)
            state = "active" if not service.is_active else "inactive"
        except ValidationError as exc:
            show_error("Activate/Deactivate", str(exc))
            return
        show_info("Activate/Deactivate", f"Service is now {state}.")
        self.app.refresh_all()

    # -- link actions ---------------------------------------------------------

    def _add_link(self) -> None:
        package_text = self.link_package_var.get()
        service_text = self.link_service_var.get()
        if not package_text or not service_text:
            show_error("Add to Package",
                       "Choose a package and a service first.")
            return
        package_id = int(package_text.split(" — ", 1)[0])
        service_id = int(service_text.split(" — ", 1)[0])
        try:
            self.app.catalog.add_service_to_package(package_id, service_id)
        except ValidationError as exc:
            show_error("Add to Package", str(exc))
            return
        show_info("Add to Package", "Service was added to the package.")
        self._refresh_included()

    def _remove_link(self) -> None:
        package_text = self.link_package_var.get()
        selection = self.included_listbox.curselection()
        if not package_text or not selection:
            show_error("Remove from Package",
                       "Choose a package and select an included service.")
            return
        package_id = int(package_text.split(" — ", 1)[0])
        service = self._included_services[selection[0]]
        try:
            self.app.catalog.remove_service_from_package(
                package_id, service.id)
        except ValidationError as exc:
            show_error("Remove from Package", str(exc))
            return
        show_info("Remove from Package",
                  "Service was removed from the package.")
        self._refresh_included()


##############################################################################
# 5. Bookings screen (FR-27–FR-41, BR-01–BR-18)
##############################################################################
# Bookings screen — the central workflow (FR-27–FR-41, BR-01–BR-18).
#
# Create / view / update / cancel bookings, search and filter, an
# itemized price preview BEFORE saving, and an availability check.
# The price is computed by ``BookingService.calculate_price``; the
# screen only displays what the service returns. Editing a booking
# that already has payments is limited by the service (BR-06) and the
# screen shows the service's message when an edit is refused.


class BookingsScreen(ttk.Frame):
    """Bookings: filters, table, form, price preview, availability."""

    def __init__(self, parent, app) -> None:
        super().__init__(parent)
        self.app = app
        self.selected_booking_id: int | None = None
        # Scrollable content: this screen can be taller than a small
        # window (and at high display scaling), so its bottom buttons
        # stay reachable by scrolling instead of being cut off.
        scroll = ScrollableFrame(self)
        scroll.pack(fill=tk.BOTH, expand=True)
        body = scroll.body

        self._service_rows: list[dict] = []

        title = ttk.Label(body, text="Bookings", font=("", 14, "bold"))
        title.pack(anchor=tk.W, padx=10, pady=(10, 4))

        # -- filters row --
        filters = ttk.Frame(body)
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
        self.tree, tree_frame = make_tree(body, [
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

        self.info_label = ttk.Label(body, text="")
        self.info_label.pack(anchor=tk.W, padx=10)

        # -- booking form (grid) --
        form = ttk.LabelFrame(body, text="Booking details", padding=10)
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
        date_entry = self._entry_row(form, 1, 2, "Event date (YYYY-MM-DD):",
                                     self.date_var)
        filter_date(date_entry, self.date_var)
        start_entry = self._entry_row(form, 2, 0, "Start time (HH:MM):",
                                      self.start_var)
        filter_time(start_entry, self.start_var)
        end_entry = self._entry_row(form, 2, 2, "End time (HH:MM):",
                                    self.end_var)
        filter_time(end_entry, self.end_var)
        guests_entry = self._entry_row(form, 3, 0, "Guests:",
                                       self.guests_var)
        filter_digits(guests_entry)
        discount_entry = self._entry_row(form, 3, 2, "Discount % (0–20):",
                                         self.discount_var)
        filter_digits(discount_entry)
        notes_label = ttk.Label(form, text="Notes (optional):")
        notes_label.grid(row=4, column=0, sticky=tk.W, padx=5, pady=3)
        notes_entry = ttk.Entry(form, textvariable=self.notes_var, width=60)
        notes_entry.grid(row=4, column=1, columnspan=3, sticky=tk.EW,
                         padx=5, pady=3)
        form.columnconfigure(1, weight=1)
        form.columnconfigure(3, weight=1)

        # -- additional services (checklist rebuilt per package) --
        services_frame = ttk.LabelFrame(
            body, text="Additional services (extra, not included)",
            padding=10)
        services_frame.pack(fill=tk.X, padx=10, pady=5)
        self.included_label = ttk.Label(
            services_frame, text="Included in the package: —")
        self.included_label.pack(anchor=tk.W)
        self.checklist_frame = ttk.Frame(services_frame)
        self.checklist_frame.pack(fill=tk.X, pady=3)

        # -- price preview --
        price_frame = ttk.LabelFrame(body, text="Price breakdown",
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
        buttons = ttk.Frame(body)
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
        delete_button = ttk.Button(buttons, text="Delete Booking",
                                   command=self._delete_booking)
        delete_button.pack(side=tk.LEFT, padx=2)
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
            filter_digits(qty_entry)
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
        booking_id = self.selected_booking_id
        if not ask_yes_no(
            "Cancel Booking",
            f"Cancel booking #{booking_id}? "
            "The hall's time slot will be released; "
            "recorded payments are kept."):
            return
        try:
            self.app.bookings.cancel_booking(booking_id)
        except ValidationError as exc:
            show_error("Cancel Booking", str(exc))
            return
        show_info("Cancel Booking", "Booking was cancelled.")
        self._clear_form()
        self.app.refresh_all()
        self.app.status(f"Booking #{booking_id} cancelled.")

    def _delete_booking(self) -> None:
        if self.selected_booking_id is None:
            show_error("Delete Booking",
                       "Select a booking from the table first.")
            return
        booking_id = self.selected_booking_id
        try:
            balance = self.app.payments.get_booking_balance(booking_id)
        except ValidationError as exc:
            show_error("Delete Booking", str(exc))
            return
        paid = int(balance["total_paid"])
        if paid:
            message = (
                f"Permanently delete booking #{booking_id}?\n\n"
                f"It has recorded payments ({fmt_money(paid)} paid). "
                "Deleting it will also delete its payment history. "
                "This cannot be undone."
            )
        else:
            message = (
                f"Permanently delete booking #{booking_id}? "
                "This cannot be undone."
            )
        if not ask_yes_no("Delete Booking", message):
            return
        try:
            self.app.bookings.delete_booking(booking_id,
                                             force=bool(paid))
        except ValidationError as exc:
            show_error("Delete Booking", str(exc))
            return
        show_info("Delete Booking", "Booking was deleted.")
        self._clear_form()
        self.app.refresh_all()
        self.app.status(f"Booking #{booking_id} deleted.")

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


##############################################################################
# 6. Payments screen (FR-42–FR-45)
##############################################################################
# Payments screen — record payments and view payment history (FR-42–FR-45).
#
# Pick a booking, see its total / paid / remaining, record a payment
# (Cash, Bank transfer or Card), and read the booking's payment
# history. Payments are append-only: there is no edit or delete.
# When the accumulated payments reach 30% of the total, the booking
# becomes Confirmed automatically (BR-02) — the screen shows that.


class PaymentsScreen(ttk.Frame):
    """Payments: choose a booking, record a payment, see its history."""

    def __init__(self, parent, app) -> None:
        super().__init__(parent)
        self.app = app
        self.selected_booking_id: int | None = None
        # Scrollable content: this screen can be taller than a small
        # window (and at high display scaling), so its bottom buttons
        # stay reachable by scrolling instead of being cut off.
        scroll = ScrollableFrame(self)
        scroll.pack(fill=tk.BOTH, expand=True)
        body = scroll.body


        title = ttk.Label(body, text="Payments", font=("", 14, "bold"))
        title.pack(anchor=tk.W, padx=10, pady=(10, 4))

        # -- booking picker --
        picker = ttk.LabelFrame(body, text="Booking", padding=10)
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
        balance = ttk.Frame(body)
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
        form = ttk.LabelFrame(body, text="Record a payment", padding=10)
        form.pack(fill=tk.X, padx=10, pady=5)
        self.amount_var = tk.StringVar()
        self.method_var = tk.StringVar(value="Cash")
        self.note_var = tk.StringVar()
        amount_label = ttk.Label(form, text="Amount (EGP):")
        amount_label.grid(row=0, column=0, sticky=tk.W, padx=5, pady=3)
        amount_entry = ttk.Entry(form, textvariable=self.amount_var, width=20)
        amount_entry.grid(row=0, column=1, sticky=tk.W, padx=5, pady=3)
        filter_money(amount_entry)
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
        history_label = ttk.Label(body, text="Payment history",
                                  font=("", 11, "bold"))
        history_label.pack(anchor=tk.W, padx=10, pady=(8, 2))
        self.tree, tree_frame = make_tree(body, [
            ("id", "Payment", 80),
            ("date", "Date", 180),
            ("amount", "Amount", 130),
            ("method", "Method", 130),
            ("note", "Note", 250),
        ])
        tree_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))
        self.info_label = ttk.Label(body, text="")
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


##############################################################################
# 7. Search & Reports screen (FR-46–FR-51)
##############################################################################
# Search & Reports screen — the three reports + CSV export (FR-46–FR-51).
#
# Reports: Bookings Report, Payments Report, Hall Booking Summary.
# Each report has its own filters; the table shows the filtered rows
# and "Export CSV" writes exactly those rows (``csv.DictWriter``,
# ``newline=""``, ``utf-8-sig``) to a file the user chooses with
# ``filedialog.asksaveasfilename()``.


REPORTS = ("Bookings Report", "Payments Report", "Hall Booking Summary")


class ReportsScreen(ttk.Frame):
    """Reports: choose a report, filter it, view it, export it as CSV."""

    def __init__(self, parent, app) -> None:
        super().__init__(parent)
        self.app = app
        self._current_rows: list[dict] = []
        self._current_fieldnames: list[str] = []
        # Scrollable content: this screen can be taller than a small
        # window (and at high display scaling), so its bottom buttons
        # stay reachable by scrolling instead of being cut off.
        scroll = ScrollableFrame(self)
        scroll.pack(fill=tk.BOTH, expand=True)
        body = scroll.body


        title = ttk.Label(body, text="Search & Reports",
                          font=("", 14, "bold"))
        title.pack(anchor=tk.W, padx=10, pady=(10, 4))

        # -- report picker --
        picker = ttk.Frame(body)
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
        filters = ttk.Frame(body)
        filters.pack(fill=tk.X, padx=10, pady=2)
        from_label = ttk.Label(filters, text="From (YYYY-MM-DD):")
        from_label.pack(side=tk.LEFT)
        self.from_var = tk.StringVar()
        from_entry = ttk.Entry(filters, textvariable=self.from_var, width=12)
        from_entry.pack(side=tk.LEFT, padx=5)
        filter_date(from_entry, self.from_var)
        to_label = ttk.Label(filters, text="To:")
        to_label.pack(side=tk.LEFT)
        self.to_var = tk.StringVar()
        to_entry = ttk.Entry(filters, textvariable=self.to_var, width=12)
        to_entry.pack(side=tk.LEFT, padx=5)
        filter_date(to_entry, self.to_var)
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
        self.tree_frame_holder = ttk.Frame(body)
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

        self.info_label = ttk.Label(body, text="")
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


##############################################################################
# 8. Application shell
##############################################################################
# Application shell — the main window, navigation and screen assembly.
#
# One ``Tk`` window: a navigation sidebar on the left, a header on top,
# one content container in the middle (one ``Frame`` per screen, raised
# with ``tkraise()``) and a status bar at the bottom.
#
# This file only ASSEMBLES the application: it creates the ``Database``
# and the six services, builds the seven screens and switches between
# them. It contains no SQL and no business rule — every screen calls
# the service layer (``service.py``) for its data.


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
    """The running application: services + the seven screens.

    The database and the six services are built by ``main.py`` (the
    only file that knows all three tiers, TA W10 slide 19) and passed
    in here — this class only assembles the window and the screens.
    """

    def __init__(self, root: tk.Tk, db: Database, *, customers: CustomerService,
                 halls: HallService, catalog: CatalogService,
                 bookings: BookingService, payments: PaymentService,
                 reports: ReportService) -> None:
        self.root = root
        self.root.title("Wedding Hall Management System")
        self.root.geometry("1200x750")

        # -- services, built by main.py and handed in (bottom-up) --
        self.db = db
        self.customers = customers
        self.halls = halls
        self.catalog = catalog
        self.bookings = bookings
        self.payments = payments
        self.reports = reports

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
