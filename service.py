"""Business logic layer — services (TA W10 pattern).

This file is where the BUSINESS lives: validation, pricing, availability,
deposit confirmation, reports. It calls the data layer (``database.py``)
and it is called by the GUI (``gui.py``, Phase 6).

Rules this file obeys (TA W10 tier rules):
- It NEVER imports Tkinter (the GUI shows messages; the service raises).
- It NEVER writes raw SQL with values pasted in — every value goes
  through ``?`` placeholders (the ``Database`` helpers enforce this).
- Every failure raises :class:`models.ValidationError` with a clear
  message, and leaves the database unchanged.
- Money is integer piasters (1 EGP = 100 piasters) — never floats.

File name note: the spec §18 and this file use ``service.py``. The
REQUIREMENTS.md header table once writes ``services.py`` — that is a
typo in the requirements document; the single file ``service.py`` is
the one implemented here (flagged in the Phase 2–5 report).
"""

from __future__ import annotations

import csv
import sqlite3
from datetime import date, datetime

from database import Database, seed_demo_data
from models import (
    BOOKING_STATUSES,
    PAYMENT_METHODS,
    Booking,
    BookingServiceLine,
    Customer,
    Hall,
    Package,
    Payment,
    Service,
    ValidationError,
    is_valid_date,
    normalize_phone,
)

__all__ = [
    "DEPOSIT_PERCENT",
    "MAX_DISCOUNT_PERCENT",
    "CustomerService",
    "HallService",
    "CatalogService",
    "BookingService",
    "PaymentService",
    "ReportService",
    "export_to_csv",
]

#: Deposit that auto-confirms a booking: 30% of the booking total (BR-02).
DEPOSIT_PERCENT = 30
#: Largest discount allowed on a booking (BR-03 / V-13).
MAX_DISCOUNT_PERCENT = 20


# -- small shared helpers -------------------------------------------------

def _like_param(term: str) -> str:
    """Wrap a search term for a LIKE query, escaping ``%``/``_``/``\\``.

    Without escaping, a user typing ``%`` would match every row.
    The SQL that uses this must say ``LIKE ? ESCAPE '\\'``.
    """
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _row_to_dict(row) -> dict:
    """Convert a ``sqlite3.Row`` into a plain dict (for reports / the GUI)."""
    return dict(row) if row is not None else {}


def _rows_to_dicts(rows) -> list[dict]:
    return [dict(row) for row in rows]


def _today_iso() -> str:
    """Today's local date as ``YYYY-MM-DD`` (one time rule: naive local)."""
    return date.today().isoformat()


def _now_iso() -> str:
    """Current local timestamp as ``YYYY-MM-DD HH:MM:SS``."""
    return datetime.now().isoformat(timespec="seconds")


def _csv_safe(value):
    """Neutralise spreadsheet formula injection in a CSV cell.

    A string cell starting with ``=``, ``+``, ``-``, ``@``, ``|``, ``%``,
    tab, or CR — optionally after leading spaces, which spreadsheet apps
    trim before evaluating — is executed as a formula when the export is
    opened in Excel/Sheets, so it is prefixed with an apostrophe (shown
    as literal text). Non-string values (e.g. negative amounts) are
    written unchanged.
    """
    if isinstance(value, str) and value.lstrip(" ")[:1] in (
        "=", "+", "-", "@", "|", "%", "\t", "\r"
    ):
        return "'" + value
    return value


def export_to_csv(rows: list[dict], path: str, fieldnames: list[str] | None = None) -> str:
    """Write report rows to a CSV file (FR-51).

    Uses ``csv.DictWriter`` with ``newline=""`` and UTF-8 with BOM
    (``utf-8-sig``) so Excel opens Arabic user data correctly.
    String cells are passed through :func:`_csv_safe` so user-entered
    names cannot become live spreadsheet formulas.
    ``fieldnames`` defaults to the keys of the first row.
    Raises ValidationError when there is nothing to export.
    """
    if not rows and not fieldnames:
        raise ValidationError("There are no rows to export.")
    if fieldnames is None:
        fieldnames = list(rows[0].keys())
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(
            {key: _csv_safe(value) for key, value in row.items()} for row in rows
        )
    return path


# -- customers --------------------------------------------------------------

class CustomerService:
    """Customer records: CRUD, search, duplicate-phone prevention."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def add_customer(self, name: str, phone: str, email: str | None = None,
                     address: str | None = None, notes: str | None = None) -> int:
        """Create a customer; returns the new id (FR-06, FR-10–FR-12)."""
        customer = Customer(name=name, phone=phone, email=email or None,
                            address=address, notes=notes)
        customer.validate()
        normalized = customer.normalized_phone
        if self.db.fetchone(
            "SELECT id FROM customers WHERE phone = ?", (normalized,)
        ):
            raise ValidationError(
                f"A customer with phone number {normalized!r} already exists."
            )
        try:
            cursor = self.db.execute(
                "INSERT INTO customers (name, phone, email, address, notes)"
                " VALUES (?, ?, ?, ?, ?)",
                (customer.name.strip(), normalized,
                 customer.email, customer.address, customer.notes),
            )
        except sqlite3.IntegrityError as exc:
            raise ValidationError(f"Could not save the customer: {exc}") from exc
        return cursor.lastrowid

    def get_customer(self, customer_id: int) -> Customer:
        """One customer by id, or ValidationError when it does not exist."""
        row = self.db.fetchone(
            "SELECT * FROM customers WHERE id = ?", (customer_id,)
        )
        if row is None:
            raise ValidationError(f"Customer #{customer_id} does not exist.")
        return Customer.from_row(row)

    def list_customers(self) -> list[Customer]:
        """All customers, ordered by name (FR-06)."""
        return [Customer.from_row(r)
                for r in self.db.fetchall("SELECT * FROM customers ORDER BY name")]

    def search_customers(self, query: str) -> list[Customer]:
        """Search by name or phone (FR-08). Empty query lists everyone."""
        query = query.strip()
        if not query:
            return self.list_customers()
        like = _like_param(query)
        phone_like = _like_param(normalize_phone(query))
        rows = self.db.fetchall(
            "SELECT * FROM customers"
            " WHERE name LIKE ? ESCAPE '\\' OR phone LIKE ? ESCAPE '\\'"
            " ORDER BY name",
            (like, phone_like),
        )
        return [Customer.from_row(r) for r in rows]

    def update_customer(self, customer_id: int, name: str, phone: str,
                        email: str | None = None, address: str | None = None,
                        notes: str | None = None) -> int:
        """Update a customer (FR-06); duplicate phones are still rejected."""
        self.get_customer(customer_id)  # raises when missing
        customer = Customer(id=customer_id, name=name, phone=phone,
                            email=email or None, address=address, notes=notes)
        customer.validate()
        normalized = customer.normalized_phone
        clash = self.db.fetchone(
            "SELECT id FROM customers WHERE phone = ? AND id != ?",
            (normalized, customer_id),
        )
        if clash is not None:
            raise ValidationError(
                f"Another customer already uses phone number {normalized!r}."
            )
        try:
            self.db.execute(
                "UPDATE customers SET name = ?, phone = ?, email = ?,"
                " address = ?, notes = ? WHERE id = ?",
                (customer.name.strip(), normalized, customer.email,
                 customer.address, customer.notes, customer_id),
            )
        except sqlite3.IntegrityError as exc:
            raise ValidationError(f"Could not save the customer: {exc}") from exc
        return customer_id

    def delete_customer(self, customer_id: int) -> None:
        """Delete a customer — only when no bookings depend on it (FR-07)."""
        self.get_customer(customer_id)
        count = self.db.fetchone(
            "SELECT COUNT(*) AS n FROM bookings WHERE customer_id = ?",
            (customer_id,),
        )["n"]
        if count:
            raise ValidationError(
                f"Cannot delete this customer: they have {count} booking(s)."
            )
        self.db.execute("DELETE FROM customers WHERE id = ?", (customer_id,))

    def get_customer_bookings(self, customer_id: int) -> list[dict]:
        """One customer's bookings with hall/package names (FR-09)."""
        self.get_customer(customer_id)
        rows = self.db.fetchall(
            "SELECT b.id AS booking_id, h.name AS hall, p.name AS package,"
            " b.event_date, b.start_time, b.end_time, b.guests,"
            " b.status, b.total_price"
            " FROM bookings b"
            " JOIN halls h ON h.id = b.hall_id"
            " JOIN packages p ON p.id = b.package_id"
            " WHERE b.customer_id = ?"
            " ORDER BY b.event_date, b.start_time",
            (customer_id,),
        )
        return _rows_to_dicts(rows)


# -- halls ------------------------------------------------------------------

class HallService:
    """Hall records: CRUD, status, search, filter (FR-13–FR-19)."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def add_hall(self, name: str, capacity: int, base_price: int,
                 status: str = "Active", facilities: str | None = None) -> int:
        """Create a hall; returns the new id."""
        hall = Hall(name=name, capacity=capacity, base_price=base_price,
                    status=status, facilities=facilities)
        hall.validate()
        if self.db.fetchone("SELECT id FROM halls WHERE name = ?",
                            (hall.name.strip(),)):
            raise ValidationError(
                f"A hall named {hall.name.strip()!r} already exists."
            )
        try:
            cursor = self.db.execute(
                "INSERT INTO halls (name, capacity, base_price, status, facilities)"
                " VALUES (?, ?, ?, ?, ?)",
                (hall.name.strip(), hall.capacity, hall.base_price,
                 hall.status, hall.facilities),
            )
        except sqlite3.IntegrityError as exc:
            raise ValidationError(f"Could not save the hall: {exc}") from exc
        return cursor.lastrowid

    def get_hall(self, hall_id: int) -> Hall:
        row = self.db.fetchone("SELECT * FROM halls WHERE id = ?", (hall_id,))
        if row is None:
            raise ValidationError(f"Hall #{hall_id} does not exist.")
        return Hall.from_row(row)

    def list_halls(self, status: str | None = None,
                   search: str | None = None) -> list[Hall]:
        """All halls, optionally filtered by status and/or name (FR-16)."""
        sql = "SELECT * FROM halls"
        conditions: list[str] = []
        params: list = []
        if status:
            conditions.append("status = ?")
            params.append(status)
        if search and search.strip():
            conditions.append("name LIKE ? ESCAPE '\\'")
            params.append(_like_param(search.strip()))
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY name"
        return [Hall.from_row(r) for r in self.db.fetchall(sql, tuple(params))]

    def update_hall(self, hall_id: int, name: str, capacity: int,
                    base_price: int, status: str = "Active",
                    facilities: str | None = None) -> int:
        """Update a hall (FR-13); the name must stay unique."""
        self.get_hall(hall_id)
        hall = Hall(id=hall_id, name=name, capacity=capacity,
                    base_price=base_price, status=status, facilities=facilities)
        hall.validate()
        clash = self.db.fetchone(
            "SELECT id FROM halls WHERE name = ? AND id != ?",
            (hall.name.strip(), hall_id),
        )
        if clash is not None:
            raise ValidationError(
                f"Another hall is already named {hall.name.strip()!r}."
            )
        try:
            self.db.execute(
                "UPDATE halls SET name = ?, capacity = ?, base_price = ?,"
                " status = ?, facilities = ? WHERE id = ?",
                (hall.name.strip(), hall.capacity, hall.base_price,
                 hall.status, hall.facilities, hall_id),
            )
        except sqlite3.IntegrityError as exc:
            raise ValidationError(f"Could not save the hall: {exc}") from exc
        return hall_id

    def set_hall_status(self, hall_id: int, status: str) -> int:
        """Deactivate (Maintenance/Inactive) or reactivate (Active) a hall."""
        hall = self.get_hall(hall_id)
        if status not in ("Active", "Maintenance", "Inactive"):
            raise ValidationError(f"Unknown hall status: {status!r}.")
        self.db.execute(
            "UPDATE halls SET status = ? WHERE id = ?", (status, hall_id)
        )
        return hall_id

    def delete_hall(self, hall_id: int) -> None:
        """Delete a hall — only when no bookings depend on it (FR-15)."""
        self.get_hall(hall_id)
        count = self.db.fetchone(
            "SELECT COUNT(*) AS n FROM bookings WHERE hall_id = ?",
            (hall_id,),
        )["n"]
        if count:
            raise ValidationError(
                f"Cannot delete this hall: it has {count} booking(s) in its history."
            )
        self.db.execute("DELETE FROM halls WHERE id = ?", (hall_id,))


# -- packages & services ------------------------------------------------------

class CatalogService:
    """Packages, services, and the package↔service links (FR-20–FR-26)."""

    def __init__(self, db: Database) -> None:
        self.db = db

    # -- packages --

    def add_package(self, name: str, base_price: int, included_guests: int,
                    extra_guest_price: int, min_duration_minutes: int,
                    description: str | None = None) -> int:
        package = Package(name=name, base_price=base_price,
                          included_guests=included_guests,
                          extra_guest_price=extra_guest_price,
                          min_duration_minutes=min_duration_minutes,
                          description=description)
        package.validate()
        if self.db.fetchone("SELECT id FROM packages WHERE name = ?",
                            (package.name.strip(),)):
            raise ValidationError(
                f"A package named {package.name.strip()!r} already exists."
            )
        try:
            cursor = self.db.execute(
                "INSERT INTO packages (name, description, base_price,"
                " included_guests, extra_guest_price, min_duration_minutes)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (package.name.strip(), package.description, package.base_price,
                 package.included_guests, package.extra_guest_price,
                 package.min_duration_minutes),
            )
        except sqlite3.IntegrityError as exc:
            raise ValidationError(f"Could not save the package: {exc}") from exc
        return cursor.lastrowid

    def get_package(self, package_id: int) -> Package:
        row = self.db.fetchone(
            "SELECT * FROM packages WHERE id = ?", (package_id,)
        )
        if row is None:
            raise ValidationError(f"Package #{package_id} does not exist.")
        return Package.from_row(row)

    def list_packages(self, active_only: bool = False) -> list[Package]:
        sql = "SELECT * FROM packages"
        if active_only:
            sql += " WHERE is_active = 1"
        sql += " ORDER BY name"
        return [Package.from_row(r) for r in self.db.fetchall(sql)]

    def update_package(self, package_id: int, name: str, base_price: int,
                       included_guests: int, extra_guest_price: int,
                       min_duration_minutes: int,
                       description: str | None = None) -> int:
        self.get_package(package_id)
        package = Package(id=package_id, name=name, base_price=base_price,
                          included_guests=included_guests,
                          extra_guest_price=extra_guest_price,
                          min_duration_minutes=min_duration_minutes,
                          description=description)
        package.validate()
        clash = self.db.fetchone(
            "SELECT id FROM packages WHERE name = ? AND id != ?",
            (package.name.strip(), package_id),
        )
        if clash is not None:
            raise ValidationError(
                f"Another package is already named {package.name.strip()!r}."
            )
        try:
            self.db.execute(
                "UPDATE packages SET name = ?, description = ?, base_price = ?,"
                " included_guests = ?, extra_guest_price = ?,"
                " min_duration_minutes = ? WHERE id = ?",
                (package.name.strip(), package.description, package.base_price,
                 package.included_guests, package.extra_guest_price,
                 package.min_duration_minutes, package_id),
            )
        except sqlite3.IntegrityError as exc:
            raise ValidationError(f"Could not save the package: {exc}") from exc
        return package_id

    def set_package_active(self, package_id: int, is_active: bool) -> int:
        """Deactivate (False) or reactivate (True) a package."""
        self.get_package(package_id)
        self.db.execute(
            "UPDATE packages SET is_active = ? WHERE id = ?",
            (1 if is_active else 0, package_id),
        )
        return package_id

    def delete_package(self, package_id: int) -> None:
        """Delete a package — only when no bookings use it (FR-26)."""
        self.get_package(package_id)
        count = self.db.fetchone(
            "SELECT COUNT(*) AS n FROM bookings WHERE package_id = ?",
            (package_id,),
        )["n"]
        if count:
            raise ValidationError(
                f"Cannot delete this package: it is used by {count} booking(s)."
            )
        # Its package_services links are plain catalog associations and
        # are removed automatically (ON DELETE CASCADE, design §4.5).
        self.db.execute("DELETE FROM packages WHERE id = ?", (package_id,))

    # -- services --

    def add_service(self, name: str, unit_price: int, pricing_type: str,
                    description: str | None = None) -> int:
        service = Service(name=name, unit_price=unit_price,
                          pricing_type=pricing_type, description=description)
        service.validate()
        if self.db.fetchone("SELECT id FROM services WHERE name = ?",
                            (service.name.strip(),)):
            raise ValidationError(
                f"A service named {service.name.strip()!r} already exists."
            )
        try:
            cursor = self.db.execute(
                "INSERT INTO services (name, description, unit_price, pricing_type)"
                " VALUES (?, ?, ?, ?)",
                (service.name.strip(), service.description,
                 service.unit_price, service.pricing_type),
            )
        except sqlite3.IntegrityError as exc:
            raise ValidationError(f"Could not save the service: {exc}") from exc
        return cursor.lastrowid

    def get_service(self, service_id: int) -> Service:
        row = self.db.fetchone(
            "SELECT * FROM services WHERE id = ?", (service_id,)
        )
        if row is None:
            raise ValidationError(f"Service #{service_id} does not exist.")
        return Service.from_row(row)

    def list_services(self, active_only: bool = False) -> list[Service]:
        sql = "SELECT * FROM services"
        if active_only:
            sql += " WHERE is_active = 1"
        sql += " ORDER BY name"
        return [Service.from_row(r) for r in self.db.fetchall(sql)]

    def update_service(self, service_id: int, name: str, unit_price: int,
                       pricing_type: str,
                       description: str | None = None) -> int:
        self.get_service(service_id)
        service = Service(id=service_id, name=name, unit_price=unit_price,
                          pricing_type=pricing_type, description=description)
        service.validate()
        clash = self.db.fetchone(
            "SELECT id FROM services WHERE name = ? AND id != ?",
            (service.name.strip(), service_id),
        )
        if clash is not None:
            raise ValidationError(
                f"Another service is already named {service.name.strip()!r}."
            )
        try:
            self.db.execute(
                "UPDATE services SET name = ?, description = ?, unit_price = ?,"
                " pricing_type = ? WHERE id = ?",
                (service.name.strip(), service.description,
                 service.unit_price, service.pricing_type, service_id),
            )
        except sqlite3.IntegrityError as exc:
            raise ValidationError(f"Could not save the service: {exc}") from exc
        return service_id

    def set_service_active(self, service_id: int, is_active: bool) -> int:
        """Deactivate (False) or reactivate (True) a service."""
        self.get_service(service_id)
        self.db.execute(
            "UPDATE services SET is_active = ? WHERE id = ?",
            (1 if is_active else 0, service_id),
        )
        return service_id

    def delete_service(self, service_id: int) -> None:
        """Delete a service — only when no booking history uses it (FR-26)."""
        self.get_service(service_id)
        count = self.db.fetchone(
            "SELECT COUNT(*) AS n FROM booking_services WHERE service_id = ?",
            (service_id,),
        )["n"]
        if count:
            raise ValidationError(
                f"Cannot delete this service: it appears in {count} booking(s)."
            )
        # Its package_services links are plain catalog associations and
        # are removed automatically (ON DELETE CASCADE, design §4.5).
        self.db.execute("DELETE FROM services WHERE id = ?", (service_id,))

    # -- package <-> service links --

    def add_service_to_package(self, package_id: int, service_id: int) -> None:
        """Include a service in a package (FR-22); duplicates rejected."""
        self.get_package(package_id)
        self.get_service(service_id)
        if self.db.fetchone(
            "SELECT 1 FROM package_services WHERE package_id = ? AND service_id = ?",
            (package_id, service_id),
        ):
            raise ValidationError("This service is already included in the package.")
        self.db.execute(
            "INSERT INTO package_services (package_id, service_id) VALUES (?, ?)",
            (package_id, service_id),
        )

    def remove_service_from_package(self, package_id: int, service_id: int) -> None:
        self.db.execute(
            "DELETE FROM package_services WHERE package_id = ? AND service_id = ?",
            (package_id, service_id),
        )

    def list_package_services(self, package_id: int) -> list[Service]:
        """The services included in one package (FR-22)."""
        self.get_package(package_id)
        rows = self.db.fetchall(
            "SELECT s.* FROM services s"
            " JOIN package_services ps ON ps.service_id = s.id"
            " WHERE ps.package_id = ? ORDER BY s.name",
            (package_id,),
        )
        return [Service.from_row(r) for r in rows]

    def list_packages_for_service(self, service_id: int) -> list[Package]:
        self.get_service(service_id)
        rows = self.db.fetchall(
            "SELECT p.* FROM packages p"
            " JOIN package_services ps ON ps.package_id = p.id"
            " WHERE ps.service_id = ? ORDER BY p.name",
            (service_id,),
        )
        return [Package.from_row(r) for r in rows]


# -- bookings ---------------------------------------------------------------

class BookingService:
    """Bookings: pricing, availability, lifecycle (FR-27–FR-41, BR-01–BR-18)."""

    def __init__(self, db: Database) -> None:
        self.db = db
        self.customers = CustomerService(db)
        self.halls = HallService(db)
        self.catalog = CatalogService(db)

    # -- helpers --

    def _get_hall_row(self, hall_id: int) -> sqlite3.Row:
        row = self.db.fetchone("SELECT * FROM halls WHERE id = ?", (hall_id,))
        if row is None:
            raise ValidationError(f"Hall #{hall_id} does not exist.")  # V-02
        return row

    def _get_package_row(self, package_id: int) -> sqlite3.Row:
        row = self.db.fetchone(
            "SELECT * FROM packages WHERE id = ?", (package_id,)
        )
        if row is None:
            raise ValidationError(f"Package #{package_id} does not exist.")  # V-03
        return row

    @staticmethod
    def _normalize_service_items(items) -> list[tuple[int, int]]:
        """Accept ``[service_id, ...]`` or ``[(service_id, quantity), ...]``.

        Quantity defaults to 1. Duplicated service ids are rejected —
        to add more of a service, increase its quantity.
        """
        normalized: list[tuple[int, int]] = []
        seen: set[int] = set()
        for item in items or []:
            if isinstance(item, tuple):
                service_id, quantity = item
            else:
                service_id, quantity = item, 1
            if not isinstance(service_id, int) or isinstance(service_id, bool):
                raise ValidationError("Service ids must be whole numbers.")
            if not isinstance(quantity, int) or isinstance(quantity, bool) \
                    or quantity <= 0:
                raise ValidationError("Service quantity must be a positive number.")
            if service_id in seen:
                raise ValidationError(
                    f"Service #{service_id} is listed twice; use quantity instead."
                )
            seen.add(service_id)
            normalized.append((service_id, quantity))
        return normalized

    # -- pricing --

    def calculate_price(self, hall_id: int, package_id: int, guests: int,
                        services=None, discount_percent: int = 0) -> dict:
        """Itemized price preview for a booking (FR-32, FR-35–FR-41).

        Does not save anything. Raises ValidationError when any input
        is invalid (V-02, V-03, V-04, V-12, V-13). All money is integer
        piasters; the discount is ``subtotal * percent // 100``.
        """
        hall = Hall.from_row(self._get_hall_row(hall_id))
        package = Package.from_row(self._get_package_row(package_id))
        return self._price_for(hall, package, guests, services, discount_percent)

    def _price_for(self, hall: Hall, package: Package, guests: int,
                   services, discount_percent: int) -> dict:
        if hall.status != "Active":
            raise ValidationError(  # V-02
                f"Hall {hall.name!r} is {hall.status}; only Active halls "
                "can receive new bookings."
            )
        if not package.is_active:
            raise ValidationError(  # V-03
                f"Package {package.name!r} is inactive."
            )
        if not isinstance(guests, int) or isinstance(guests, bool) or guests <= 0:
            raise ValidationError("Number of guests must be positive.")  # V-04
        if not isinstance(discount_percent, int) \
                or isinstance(discount_percent, bool) \
                or not 0 <= discount_percent <= MAX_DISCOUNT_PERCENT:
            raise ValidationError(  # V-13
                f"Discount must be between 0% and {MAX_DISCOUNT_PERCENT}%."
            )

        items = self._normalize_service_items(services)
        included_ids = {
            row["service_id"] for row in self.db.fetchall(
                "SELECT service_id FROM package_services WHERE package_id = ?",
                (package.id,),
            )
        }
        included_lines = []
        for row in self.db.fetchall(
            "SELECT * FROM services WHERE id IN "
            "(SELECT service_id FROM package_services WHERE package_id = ?)"
            " ORDER BY name",
            (package.id,),
        ):
            included_lines.append({
                "service_id": row["id"], "name": row["name"],
                "pricing_type": row["pricing_type"], "quantity": 1,
                "unit_price": row["unit_price"], "line_total": 0,
                "included": True,
            })

        extra_guests = max(0, guests - package.included_guests)
        extra_guest_cost = extra_guests * package.extra_guest_price
        service_lines: list[dict] = []
        services_cost = 0
        for service_id, quantity in items:
            if service_id in included_ids:
                service = self.catalog.get_service(service_id)
                raise ValidationError(  # BR-13
                    f"Service {service.name!r} is already included in package "
                    f"{package.name!r}; it must not be added again as a paid extra."
                )
            row = self.db.fetchone(
                "SELECT * FROM services WHERE id = ?", (service_id,)
            )
            if row is None:
                raise ValidationError(f"Service #{service_id} does not exist.")  # V-12
            service = Service.from_row(row)
            if not service.is_active:
                raise ValidationError(  # V-12
                    f"Service {service.name!r} is inactive and cannot be "
                    "selected for a new booking."
                )
            if service.pricing_type == "per_event":
                line_total = service.unit_price * quantity
            else:  # per_guest: unit price x guests x quantity (quantity is 1
                # unless the service design explicitly needs a multiplier).
                line_total = service.unit_price * guests * quantity
            services_cost += line_total
            service_lines.append({
                "service_id": service.id, "name": service.name,
                "pricing_type": service.pricing_type, "quantity": quantity,
                "unit_price": service.unit_price, "line_total": line_total,
                "included": False,
            })

        subtotal = (hall.base_price + package.base_price
                    + extra_guest_cost + services_cost)
        discount_amount = subtotal * discount_percent // 100
        total = subtotal - discount_amount
        return {
            "hall_price": hall.base_price,
            "package_price": package.base_price,
            "extra_guests": extra_guests,
            "extra_guest_cost": extra_guest_cost,
            "included_services": included_lines,
            "services": service_lines,
            "services_cost": services_cost,
            "subtotal": subtotal,
            "discount_percent": discount_percent,
            "discount_amount": discount_amount,
            "total": total,
        }

    # -- availability --

    def is_available(self, hall_id: int, event_date: str, start_time: str,
                     end_time: str, exclude_booking_id: int | None = None) -> bool:
        """True when no Pending/Confirmed booking overlaps the slot (BR-01).

        Half-open intervals ``[start, end)``: an overlap exists when
        ``existing_start < new_end AND existing_end > new_start``.
        Adjacent bookings (one ends exactly when the next starts) do
        NOT overlap. Cancelled bookings never block.
        """
        sql = (
            "SELECT COUNT(*) AS n FROM bookings"
            " WHERE hall_id = ? AND event_date = ?"
            " AND status IN ('Pending', 'Confirmed')"
            " AND start_time < ? AND end_time > ?"
        )
        params: list = [hall_id, event_date, end_time, start_time]
        if exclude_booking_id is not None:
            sql += " AND id != ?"
            params.append(exclude_booking_id)
        return self.db.fetchone(sql, tuple(params))["n"] == 0

    def _check_availability(self, hall_id: int, event_date: str,
                            start_time: str, end_time: str,
                            exclude_booking_id: int | None = None) -> None:
        if not self.is_available(hall_id, event_date, start_time, end_time,
                                 exclude_booking_id):
            raise ValidationError(  # V-14
                "This hall is already booked at that date and time."
            )

    # -- create / read / update / cancel --

    def create_booking(self, customer_id: int, hall_id: int, package_id: int,
                       event_date: str, start_time: str, end_time: str,
                       guests: int, discount_percent: int = 0,
                       services=None, notes: str | None = None) -> int:
        """Create a booking as Pending; returns the new id (FR-27).

        Everything runs inside ONE ``BEGIN IMMEDIATE`` transaction:
        the validations, the price computation, the availability
        re-check and the inserts. Any failure rolls the whole
        booking back, so a rejected booking leaves nothing behind.
        """
        with self.db.transaction(immediate=True):
            # V-01: the customer must exist.
            self.customers.get_customer(customer_id)
            hall = Hall.from_row(self._get_hall_row(hall_id))
            package = Package.from_row(self._get_package_row(package_id))

            booking = Booking(
                customer_id=customer_id, hall_id=hall_id, package_id=package_id,
                event_date=event_date, start_time=start_time, end_time=end_time,
                guests=guests, discount_percent=discount_percent, notes=notes,
            )
            booking.validate()  # V-04, V-06, V-07(part), V-08, V-09, V-10, V-13

            # V-07: the event date cannot be in the past for a new booking.
            if event_date < _today_iso():
                raise ValidationError("Event date cannot be in the past.")
            # V-05: guests must fit the hall.
            if guests > hall.capacity:
                raise ValidationError(
                    f"Guests ({guests}) exceed the hall capacity ({hall.capacity})."
                )
            # V-11: duration must satisfy the package minimum.
            if booking.duration_minutes() < package.min_duration_minutes:
                raise ValidationError(
                    f"Event duration ({booking.duration_minutes()} minutes) is "
                    f"shorter than the package minimum "
                    f"({package.min_duration_minutes} minutes)."
                )

            # Price (also checks V-02, V-03, V-12 and BR-13).
            price = self._price_for(hall, package, guests, services,
                                    discount_percent)
            # V-14: availability, re-checked INSIDE this transaction.
            self._check_availability(hall_id, event_date, start_time, end_time)

            try:
                cursor = self.db.execute(
                    "INSERT INTO bookings (customer_id, hall_id, package_id,"
                    " event_date, start_time, end_time, guests, status,"
                    " hall_price_at_booking, package_price_at_booking,"
                    " extra_guest_cost_at_booking, discount_percent,"
                    " total_price, notes)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, 'Pending', ?, ?, ?, ?, ?, ?)",
                    (customer_id, hall_id, package_id, event_date, start_time,
                     end_time, guests, price["hall_price"],
                     price["package_price"], price["extra_guest_cost"],
                     discount_percent, price["total"], notes),
                )
            except sqlite3.IntegrityError as exc:
                raise ValidationError(
                    f"Could not save the booking: {exc}"
                ) from exc
            booking_id = cursor.lastrowid
            for line in price["services"]:
                self.db.execute(
                    "INSERT INTO booking_services (booking_id, service_id,"
                    " quantity, unit_price_at_booking, line_total_at_booking)"
                    " VALUES (?, ?, ?, ?, ?)",
                    (booking_id, line["service_id"], line["quantity"],
                     line["unit_price"], line["line_total"]),
                )
            return booking_id

    def get_booking(self, booking_id: int) -> Booking:
        row = self.db.fetchone(
            "SELECT * FROM bookings WHERE id = ?", (booking_id,)
        )
        if row is None:
            raise ValidationError(f"Booking #{booking_id} does not exist.")
        return Booking.from_row(row)

    def get_booking_details(self, booking_id: int) -> dict:
        """Full booking view: names, service lines, payments, balance."""
        booking = self.get_booking(booking_id)
        customer = self.customers.get_customer(booking.customer_id)
        hall = self.halls.get_hall(booking.hall_id)
        package = self.catalog.get_package(booking.package_id)
        service_rows = self.db.fetchall(
            "SELECT bs.service_id, s.name, s.pricing_type, bs.quantity,"
            " bs.unit_price_at_booking, bs.line_total_at_booking"
            " FROM booking_services bs"
            " JOIN services s ON s.id = bs.service_id"
            " WHERE bs.booking_id = ? ORDER BY s.name",
            (booking_id,),
        )
        payments = PaymentService(self.db).list_payments_for_booking(booking_id)
        balance = PaymentService(self.db).get_booking_balance(booking_id)
        return {
            "booking": booking,
            "customer_name": customer.name,
            "hall_name": hall.name,
            "package_name": package.name,
            "services": _rows_to_dicts(service_rows),
            "payments": payments,
            "total_paid": balance["total_paid"],
            "remaining": balance["remaining"],
        }

    def list_bookings(self, date_from: str | None = None,
                      date_to: str | None = None,
                      hall_id: int | None = None,
                      customer_id: int | None = None,
                      status: str | None = None) -> list[dict]:
        """All bookings with customer/hall/package names (FR-28, FR-31)."""
        sql = (
            "SELECT b.id, c.name AS customer, h.name AS hall,"
            " p.name AS package, b.event_date, b.start_time, b.end_time,"
            " b.guests, b.status, b.total_price"
            " FROM bookings b"
            " JOIN customers c ON c.id = b.customer_id"
            " JOIN halls h ON h.id = b.hall_id"
            " JOIN packages p ON p.id = b.package_id"
        )
        conditions: list[str] = []
        params: list = []
        if date_from:
            conditions.append("b.event_date >= ?")
            params.append(date_from)
        if date_to:
            conditions.append("b.event_date <= ?")
            params.append(date_to)
        if hall_id is not None:
            conditions.append("b.hall_id = ?")
            params.append(hall_id)
        if customer_id is not None:
            conditions.append("b.customer_id = ?")
            params.append(customer_id)
        if status:
            if status not in BOOKING_STATUSES:
                raise ValidationError(f"Unknown booking status: {status!r}.")
            conditions.append("b.status = ?")
            params.append(status)
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY b.event_date, b.start_time"
        return _rows_to_dicts(self.db.fetchall(sql, tuple(params)))

    def search_bookings(self, query: str) -> list[dict]:
        """Search bookings by id, customer name, or hall name (FR-31)."""
        query = query.strip()
        if not query:
            return self.list_bookings()
        like = _like_param(query)
        rows = self.db.fetchall(
            "SELECT b.id, c.name AS customer, h.name AS hall,"
            " p.name AS package, b.event_date, b.start_time, b.end_time,"
            " b.guests, b.status, b.total_price"
            " FROM bookings b"
            " JOIN customers c ON c.id = b.customer_id"
            " JOIN halls h ON h.id = b.hall_id"
            " JOIN packages p ON p.id = b.package_id"
            " WHERE CAST(b.id AS TEXT) LIKE ? ESCAPE '\\'"
            " OR c.name LIKE ? ESCAPE '\\' OR h.name LIKE ? ESCAPE '\\'"
            " ORDER BY b.event_date, b.start_time",
            (like, like, like),
        )
        return _rows_to_dicts(rows)

    def update_booking(self, booking_id: int, **fields) -> int:
        """Update an eligible booking; returns the booking id (FR-29).

        Allowed fields: ``customer_id``, ``hall_id``, ``package_id``,
        ``event_date``, ``start_time``, ``end_time``, ``guests``,
        ``discount_percent``, ``notes``, ``services`` (list of
        ``(service_id, quantity)``). A booking that already has
        payments cannot change any price-affecting detail (BR-06):
        hall, package, guests, discount and services are frozen, but
        the date/time (with a fresh availability check) and the notes
        may still change, and the booking can still be cancelled.
        Such a non-price edit never re-prices: the stored total and
        all frozen snapshots are kept exactly (BR-07).
        A cancelled booking cannot be edited at all.
        """
        allowed = {"customer_id", "hall_id", "package_id", "event_date",
                   "start_time", "end_time", "guests", "discount_percent",
                   "notes", "services"}
        unknown = set(fields) - allowed
        if unknown:
            raise ValidationError(
                f"Cannot update these fields: {', '.join(sorted(unknown))}."
            )
        price_affecting = {"hall_id", "package_id", "guests",
                           "discount_percent", "services"}
        with self.db.transaction(immediate=True):
            booking = self.get_booking(booking_id)
            if booking.status == "Cancelled":
                raise ValidationError("A cancelled booking cannot be edited.")
            has_payments = self.db.fetchone(
                "SELECT COUNT(*) AS n FROM payments WHERE booking_id = ?",
                (booking_id,),
            )["n"] > 0
            changed: set[str] = set()
            if has_payments:
                # Plain price-affecting fields: block when the new value
                # differs from the stored one. ("services" is compared
                # separately below — Booking has no .services attribute.)
                changed = {k for k, v in fields.items()
                           if k in price_affecting and k != "services"
                           and getattr(booking, k, None) != v}
                # "services" needs a value comparison against stored lines.
                if "services" in fields:
                    current = {(r["service_id"], r["quantity"]) for r in
                               self.db.fetchall(
                                   "SELECT service_id, quantity FROM"
                                   " booking_services WHERE booking_id = ?",
                                   (booking_id,))}
                    wanted = set(self._normalize_service_items(
                        fields["services"]))
                    if wanted != current:
                        changed.add("services")
                if changed:
                    raise ValidationError(
                        "This booking already has payments, so price-affecting "
                        "details cannot be changed "
                        f"({', '.join(sorted(changed))})."
                    )
            # Frozen price (BR-06/BR-07): a paid booking whose
            # price-affecting details did not change keeps its agreed
            # total and every frozen snapshot exactly — the catalogue
            # is never re-read for it, so a later catalogue price
            # change cannot rewrite the booking through a date/notes
            # edit. (Unpaid bookings still re-price, as before.)
            frozen = has_payments and not changed

            new = {
                "customer_id": fields.get("customer_id", booking.customer_id),
                "hall_id": fields.get("hall_id", booking.hall_id),
                "package_id": fields.get("package_id", booking.package_id),
                "event_date": fields.get("event_date", booking.event_date),
                "start_time": fields.get("start_time", booking.start_time),
                "end_time": fields.get("end_time", booking.end_time),
                "guests": fields.get("guests", booking.guests),
                "discount_percent": fields.get(
                    "discount_percent", booking.discount_percent),
                "notes": fields.get("notes", booking.notes),
            }
            services = fields.get("services", None)

            # Re-run the same validations as creation, on the new values.
            self.customers.get_customer(new["customer_id"])  # V-01
            hall = Hall.from_row(self._get_hall_row(new["hall_id"]))
            package = Package.from_row(self._get_package_row(new["package_id"]))
            updated = Booking(
                id=booking_id, customer_id=new["customer_id"],
                hall_id=new["hall_id"], package_id=new["package_id"],
                event_date=new["event_date"], start_time=new["start_time"],
                end_time=new["end_time"], guests=new["guests"],
                discount_percent=new["discount_percent"],
                status=booking.status, notes=new["notes"],
            )
            updated.validate()  # V-04, V-06, V-08, V-09, V-10, V-13
            if new["event_date"] < _today_iso():
                raise ValidationError("Event date cannot be in the past.")  # V-07
            if new["guests"] > hall.capacity:
                raise ValidationError(  # V-05
                    f"Guests ({new['guests']}) exceed the hall capacity "
                    f"({hall.capacity})."
                )
            if updated.duration_minutes() < package.min_duration_minutes:
                raise ValidationError(  # V-11
                    f"Event duration ({updated.duration_minutes()} minutes) is "
                    f"shorter than the package minimum "
                    f"({package.min_duration_minutes} minutes)."
                )
            if frozen:
                # Re-use the stored snapshots; do not touch the catalogue.
                price = {
                    "hall_price": booking.hall_price_at_booking,
                    "package_price": booking.package_price_at_booking,
                    "extra_guest_cost": booking.extra_guest_cost_at_booking,
                    "services": [
                        {"service_id": r["service_id"],
                         "quantity": r["quantity"],
                         "unit_price": r["unit_price_at_booking"],
                         "line_total": r["line_total_at_booking"]}
                        for r in self.db.fetchall(
                            "SELECT service_id, quantity,"
                            " unit_price_at_booking, line_total_at_booking"
                            " FROM booking_services WHERE booking_id = ?",
                            (booking_id,))
                    ],
                    "total": booking.total_price,
                }
            else:
                # Re-price with current catalogue prices (V-02, V-03, V-12, BR-13).
                if services is None:
                    current_lines = self.db.fetchall(
                        "SELECT service_id, quantity FROM booking_services"
                        " WHERE booking_id = ?",
                        (booking_id,),
                    )
                    services = [(r["service_id"], r["quantity"])
                                for r in current_lines]
                price = self._price_for(hall, package, new["guests"], services,
                                        new["discount_percent"])
            # V-14, excluding this booking itself.
            self._check_availability(new["hall_id"], new["event_date"],
                                     new["start_time"], new["end_time"],
                                     exclude_booking_id=booking_id)
            try:
                self.db.execute(
                    "UPDATE bookings SET customer_id = ?, hall_id = ?,"
                    " package_id = ?, event_date = ?, start_time = ?,"
                    " end_time = ?, guests = ?, hall_price_at_booking = ?,"
                    " package_price_at_booking = ?,"
                    " extra_guest_cost_at_booking = ?, discount_percent = ?,"
                    " total_price = ?, notes = ? WHERE id = ?",
                    (new["customer_id"], new["hall_id"], new["package_id"],
                     new["event_date"], new["start_time"], new["end_time"],
                     new["guests"], price["hall_price"],
                     price["package_price"], price["extra_guest_cost"],
                     new["discount_percent"], price["total"], new["notes"],
                     booking_id),
                )
            except sqlite3.IntegrityError as exc:
                raise ValidationError(
                    f"Could not save the booking: {exc}"
                ) from exc
            if not frozen:
                # Only a re-priced booking rewrites its service lines;
                # a frozen booking keeps its stored lines untouched.
                self.db.execute(
                    "DELETE FROM booking_services WHERE booking_id = ?",
                    (booking_id,),
                )
                for line in price["services"]:
                    self.db.execute(
                        "INSERT INTO booking_services (booking_id, service_id,"
                        " quantity, unit_price_at_booking, line_total_at_booking)"
                        " VALUES (?, ?, ?, ?, ?)",
                        (booking_id, line["service_id"], line["quantity"],
                         line["unit_price"], line["line_total"]),
                    )
            return booking_id

    def cancel_booking(self, booking_id: int) -> int:
        """Cancel a booking (FR-30). The slot is released (BR-16);
        historical payments are kept (PAY-08).

        The status read and the status write run inside ONE
        ``BEGIN IMMEDIATE`` transaction, and the UPDATE only touches
        a booking that is not already cancelled — so two concurrent
        cancels cannot both succeed, and a payment racing the cancel
        is either fully recorded first (then kept, PAY-08) or refused
        (PAY-03), never silently lost.
        """
        with self.db.transaction(immediate=True):
            booking = self.get_booking(booking_id)
            if booking.status == "Cancelled":
                raise ValidationError(
                    f"Booking #{booking_id} is already cancelled.")
            cursor = self.db.execute(
                "UPDATE bookings SET status = 'Cancelled'"
                " WHERE id = ? AND status != 'Cancelled'",
                (booking_id,),
            )
            if cursor.rowcount != 1:
                # Another operation cancelled it after our read.
                raise ValidationError(
                    f"Booking #{booking_id} is already cancelled.")
        return booking_id

    def delete_booking(self, booking_id: int,
                       force: bool = False) -> int:
        """Permanently delete a booking (FR-53, BR-19).

        Deleting is for a booking entered by mistake; cancelling is
        the normal way to end a real booking. Any booking may be
        deleted, including a ``Cancelled`` one. A booking WITH
        payments is refused unless ``force=True`` — the caller (the
        GUI) first shows an explicit confirmation naming the paid
        amount and warning that the payment history will be deleted
        too, then retries with ``force=True``.

        The check and the deletes run inside ONE ``BEGIN IMMEDIATE``
        transaction, so a payment racing the delete is either
        recorded first (then it is counted) or arrives after the
        booking row is gone (then the foreign key refuses it) —
        never silently lost. The booking's extra-service lines are
        removed automatically (``ON DELETE CASCADE``); payment rows
        are ``ON DELETE RESTRICT``, so a forced delete removes them
        explicitly first.
        """
        with self.db.transaction(immediate=True):
            self.get_booking(booking_id)  # raises if it does not exist
            row = self.db.fetchone(
                "SELECT COUNT(*) AS n,"
                " COALESCE(SUM(amount), 0) AS paid"
                " FROM payments WHERE booking_id = ?",
                (booking_id,),
            )
            if row["n"] and not force:
                raise ValidationError(
                    f"Booking #{booking_id} has {row['n']} recorded "
                    f"payment(s). Deleting it would also delete that "
                    f"payment history — confirm the delete to proceed."
                )
            if row["n"]:
                self.db.execute(
                    "DELETE FROM payments WHERE booking_id = ?",
                    (booking_id,),
                )
            try:
                self.db.execute(
                    "DELETE FROM bookings WHERE id = ?", (booking_id,)
                )
            except sqlite3.IntegrityError as exc:
                raise ValidationError(
                    f"Cannot delete booking #{booking_id}: it is still "
                    f"referenced ({exc})."
                ) from exc
        return booking_id


# -- payments ---------------------------------------------------------------

class PaymentService:
    """Payments: append-only recording, balances, deposit rule (FR-42–FR-45)."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def record_payment(self, booking_id: int, amount: int, method: str,
                       note: str | None = None,
                       paid_at: str | None = None) -> int:
        """Record a payment; returns the new payment id.

        After a successful payment, a Pending booking whose accumulated
        payments reach 30% of its total becomes Confirmed automatically
        (BR-02 / PAY-07). No edit/delete operation exists for payments.
        """
        payment = Payment(booking_id=booking_id, amount=amount,
                          method=method, note=note)
        payment.validate()  # PAY-01, method list
        if paid_at is not None:
            # Strict canonical form: strptime alone would also accept
            # non-zero-padded input such as "2026-2-1 1:02:03", so the
            # parsed value is formatted back and must match exactly.
            try:
                parsed_paid_at = datetime.strptime(
                    paid_at, "%Y-%m-%d %H:%M:%S")
            except (ValueError, TypeError):
                raise ValidationError(
                    f"Invalid payment date: {paid_at!r} "
                    "(use YYYY-MM-DD HH:MM:SS)."
                ) from None
            if parsed_paid_at.strftime("%Y-%m-%d %H:%M:%S") != paid_at:
                raise ValidationError(
                    f"Invalid payment date: {paid_at!r} "
                    "(use YYYY-MM-DD HH:MM:SS)."
                )
        with self.db.transaction(immediate=True):
            row = self.db.fetchone(
                "SELECT * FROM bookings WHERE id = ?", (booking_id,)
            )
            if row is None:
                raise ValidationError(  # PAY-04
                    f"Booking #{booking_id} does not exist."
                )
            booking = Booking.from_row(row)
            if booking.status == "Cancelled":
                raise ValidationError(  # PAY-03
                    "A cancelled booking cannot receive a new payment."
                )
            balance = self.get_booking_balance(booking_id)
            if amount > balance["remaining"]:
                raise ValidationError(  # PAY-02 / BR-14
                    f"Payment ({amount} piasters) exceeds the remaining "
                    f"balance ({balance['remaining']} piasters)."
                )
            if paid_at is None:
                cursor = self.db.execute(
                    "INSERT INTO payments (booking_id, amount, method, note)"
                    " VALUES (?, ?, ?, ?)",
                    (booking_id, amount, method, note),
                )
            else:
                cursor = self.db.execute(
                    "INSERT INTO payments (booking_id, amount, method, note, paid_at)"
                    " VALUES (?, ?, ?, ?, ?)",
                    (booking_id, amount, method, note, paid_at),
                )
            payment_id = cursor.lastrowid
            # Deposit rule: Pending -> Confirmed at 30% of the total.
            total_paid = balance["total_paid"] + amount
            threshold = booking.total_price * DEPOSIT_PERCENT // 100
            if booking.status == "Pending" and total_paid >= threshold:
                self.db.execute(
                    "UPDATE bookings SET status = 'Confirmed' WHERE id = ?",
                    (booking_id,),
                )
            return payment_id

    def list_payments_for_booking(self, booking_id: int) -> list[dict]:
        """Payment history for one booking, oldest first (FR-44)."""
        rows = self.db.fetchall(
            "SELECT * FROM payments WHERE booking_id = ? ORDER BY paid_at, id",
            (booking_id,),
        )
        return _rows_to_dicts(rows)

    def get_booking_balance(self, booking_id: int) -> dict:
        """Total / paid / remaining for one booking (FR-42, PAY-05).

        Total paid is ALWAYS ``SUM(payments.amount)`` — no stored
        ``deposit_paid`` field exists anywhere (BR-17).
        """
        row = self.db.fetchone(
            "SELECT b.id AS booking_id, b.total_price, b.status,"
            " COALESCE(SUM(p.amount), 0) AS total_paid,"
            " b.total_price - COALESCE(SUM(p.amount), 0) AS remaining"
            " FROM bookings b"
            " LEFT JOIN payments p ON p.booking_id = b.id"
            " WHERE b.id = ? GROUP BY b.id",
            (booking_id,),
        )
        if row is None:
            raise ValidationError(f"Booking #{booking_id} does not exist.")
        return _row_to_dict(row)


# -- reports & dashboard ------------------------------------------------------

class ReportService:
    """Search, the three reports, the dashboard, and CSV export (FR-46–FR-51)."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def bookings_report(self, date_from: str | None = None,
                        date_to: str | None = None,
                        status: str | None = None,
                        hall_id: int | None = None) -> list[dict]:
        """Bookings Report (FR-47): one row per booking with paid/remaining."""
        if date_from and not is_valid_date(date_from):
            raise ValidationError(f"Invalid start date: {date_from!r}.")
        if date_to and not is_valid_date(date_to):
            raise ValidationError(f"Invalid end date: {date_to!r}.")
        sql = (
            "SELECT b.id AS booking_id, c.name AS customer, h.name AS hall,"
            " b.event_date, b.guests, b.status, b.total_price,"
            " COALESCE(SUM(p.amount), 0) AS total_paid,"
            " b.total_price - COALESCE(SUM(p.amount), 0) AS remaining"
            " FROM bookings b"
            " JOIN customers c ON c.id = b.customer_id"
            " JOIN halls h ON h.id = b.hall_id"
            " LEFT JOIN payments p ON p.booking_id = b.id"
        )
        conditions: list[str] = []
        params: list = []
        if date_from:
            conditions.append("b.event_date >= ?")
            params.append(date_from)
        if date_to:
            conditions.append("b.event_date <= ?")
            params.append(date_to)
        if status:
            if status not in BOOKING_STATUSES:
                raise ValidationError(f"Unknown booking status: {status!r}.")
            conditions.append("b.status = ?")
            params.append(status)
        if hall_id is not None:
            conditions.append("b.hall_id = ?")
            params.append(hall_id)
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " GROUP BY b.id ORDER BY b.event_date, b.start_time"
        return _rows_to_dicts(self.db.fetchall(sql, tuple(params)))

    def payments_report(self, date_from: str | None = None,
                        date_to: str | None = None,
                        method: str | None = None) -> list[dict]:
        """Payments Report (FR-48)."""
        if date_from and not is_valid_date(date_from):
            raise ValidationError(f"Invalid start date: {date_from!r}.")
        if date_to and not is_valid_date(date_to):
            raise ValidationError(f"Invalid end date: {date_to!r}.")
        sql = (
            "SELECT p.id AS payment_id, p.booking_id, c.name AS customer,"
            " p.paid_at AS payment_date, p.amount, p.method,"
            " b.status AS booking_status"
            " FROM payments p"
            " JOIN bookings b ON b.id = p.booking_id"
            " JOIN customers c ON c.id = b.customer_id"
        )
        conditions: list[str] = []
        params: list = []
        if date_from:
            conditions.append("DATE(p.paid_at) >= ?")
            params.append(date_from)
        if date_to:
            conditions.append("DATE(p.paid_at) <= ?")
            params.append(date_to)
        if method:
            if method not in PAYMENT_METHODS:
                raise ValidationError(f"Unknown payment method: {method!r}.")
            conditions.append("p.method = ?")
            params.append(method)
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY p.paid_at, p.id"
        return _rows_to_dicts(self.db.fetchall(sql, tuple(params)))

    def hall_booking_summary(self, date_from: str | None = None,
                             date_to: str | None = None) -> list[dict]:
        """Hall Booking Summary (FR-49): booking count per hall in a period.

        The date filter sits in the JOIN condition (not WHERE) so halls
        with zero bookings in the period still appear with a count of 0.
        """
        if date_from and not is_valid_date(date_from):
            raise ValidationError(f"Invalid start date: {date_from!r}.")
        if date_to and not is_valid_date(date_to):
            raise ValidationError(f"Invalid end date: {date_to!r}.")
        join_conditions = "b.hall_id = h.id"
        params: list = []
        if date_from:
            join_conditions += " AND b.event_date >= ?"
            params.append(date_from)
        if date_to:
            join_conditions += " AND b.event_date <= ?"
            params.append(date_to)
        rows = self.db.fetchall(
            "SELECT h.id AS hall_id, h.name AS hall,"
            " COUNT(b.id) AS booking_count"
            " FROM halls h"
            f" LEFT JOIN bookings b ON {join_conditions}"
            " GROUP BY h.id, h.name"
            " ORDER BY booking_count DESC, h.name",
            tuple(params),
        )
        return _rows_to_dicts(rows)

    def get_dashboard(self) -> dict:
        """Dashboard figures, computed live from SQLite (FR-01–FR-05)."""
        today = _today_iso()
        month = today[:7]  # YYYY-MM
        active_halls = self.db.fetchone(
            "SELECT COUNT(*) AS n FROM halls WHERE status = 'Active'"
        )["n"]
        upcoming = self.db.fetchone(
            "SELECT COUNT(*) AS n FROM bookings"
            " WHERE event_date >= ? AND status IN ('Pending', 'Confirmed')",
            (today,),
        )["n"]
        pending = self.db.fetchone(
            "SELECT COUNT(*) AS n FROM bookings WHERE status = 'Pending'"
        )["n"]
        month_row = self.db.fetchone(
            "SELECT COUNT(*) AS n, COALESCE(SUM(amount), 0) AS total"
            " FROM payments WHERE strftime('%Y-%m', paid_at) = ?",
            (month,),
        )
        upcoming_rows = self.db.fetchall(
            "SELECT b.id AS booking_id, c.name AS customer, h.name AS hall,"
            " b.event_date, b.start_time, b.status"
            " FROM bookings b"
            " JOIN customers c ON c.id = b.customer_id"
            " JOIN halls h ON h.id = b.hall_id"
            " WHERE b.event_date >= ? AND b.status IN ('Pending', 'Confirmed')"
            " ORDER BY b.event_date, b.start_time LIMIT 10",
            (today,),
        )
        return {
            "active_halls": active_halls,
            "upcoming_bookings": upcoming,
            "pending_bookings": pending,
            "payments_this_month_count": month_row["n"],
            "payments_this_month_total": month_row["total"],
            "month": month,
            "upcoming_list": _rows_to_dicts(upcoming_rows),
        }


def load_demo_data(db: Database) -> dict[str, list[int]]:
    """Load the demo dataset into a database (FR-52).

    Logic-tier entry point for the Dashboard's "Load Demo Data"
    button: the GUI must not reach into the data tier directly (TA
    W10 tier rule — a tier talks only to the tier directly below
    it), so the button calls this wrapper and this wrapper calls
    ``database.seed_demo_data``. The empty-database guard and the
    confirmation dialog live in the GUI handler, not here.
    """
    return seed_demo_data(db)
