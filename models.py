"""Model classes — plain Python objects for one row of each table.

These classes hold data and know how to VALIDATE themselves.
They do NOT touch the database (no ``sqlite3``, no SQL) and they do NOT
know about Tkinter. The service layer (``service.py``) uses them to
check business data before it writes anything.

Money is always integer piasters (1 EGP = 100 piasters) — never floats.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

__all__ = [
    "ValidationError",
    "Customer",
    "Hall",
    "Package",
    "Service",
    "Booking",
    "Payment",
    "normalize_phone",
    "is_valid_email",
    "is_valid_date",
    "is_valid_time",
]

# -- shared helpers ------------------------------------------------------

#: Statuses / methods the schema allows (mirrors the CHECK constraints).
HALL_STATUSES = ("Active", "Maintenance", "Inactive")
BOOKING_STATUSES = ("Pending", "Confirmed", "Cancelled")
PAYMENT_METHODS = ("Cash", "Bank transfer", "Card")
SERVICE_PRICING_TYPES = ("per_event", "per_guest")

#: "HH:MM", 24-hour clock, zero-padded (so string comparison == time comparison).
_TIME_RE = re.compile(r"^([01][0-9]|2[0-3]):[0-5][0-9]$")
#: Very small email check: something@something.something (matches the SQL CHECK).
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
#: Egyptian mobile number: exactly 11 digits starting with 01
#: (checked after spaces are removed by normalize_phone).
_PHONE_RE = re.compile(r"^01[0-9]{9}$")


class ValidationError(Exception):
    """Raised when business data is invalid.

    The service layer raises this; the GUI shows its message with
    ``messagebox.showerror``. Nothing is written to the database
    when this is raised.
    """


def normalize_phone(phone: str) -> str:
    """Normalize a phone number before duplicate checking (design §4.1).

    Spaces are removed and surrounding whitespace is stripped, so
    ``"0100 123 4567"`` and ``"01001234567"`` count as the same number.
    """
    return phone.replace(" ", "").strip()


def is_valid_email(email: str) -> bool:
    """True when the email looks like ``something@something.something``."""
    return bool(_EMAIL_RE.match(email.strip()))


def is_valid_date(value: str) -> bool:
    """True when ``value`` is a real calendar date in canonical ``YYYY-MM-DD`` form.

    Parsing alone is not enough: ``datetime.strptime`` accepts
    non-zero-padded input such as ``"2026-2-1"``, so the parsed date
    is formatted back and must match the input exactly. Non-strings
    are invalid, never an exception.
    """
    from datetime import datetime

    if not isinstance(value, str):
        return False
    try:
        parsed = datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        return False
    return parsed.strftime("%Y-%m-%d") == value


def is_valid_time(value: str) -> bool:
    """True when ``value`` is ``HH:MM`` (24-hour, zero-padded)."""
    return bool(_TIME_RE.match(value))


def _require_int(name: str, value: object) -> int:
    """Return ``value`` if it is a real int, else raise ValidationError.

    ``bool`` is a subclass of ``int`` in Python, so ``True``/``False``
    are rejected explicitly — a capacity of ``True`` is a bug, not a number.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError(f"{name} must be a whole number.")
    return value


# -- models ---------------------------------------------------------------

@dataclass
class Customer:
    """One customer row (``customers`` table)."""

    id: int | None = None
    name: str = ""
    phone: str = ""
    email: str | None = None
    address: str | None = None
    notes: str | None = None
    created_at: str | None = None

    def validate(self) -> None:
        """Check the fields; raise ValidationError on the first problem."""
        if not self.name or not self.name.strip():
            raise ValidationError("Customer name is required.")
        if not self.phone or not self.phone.strip():
            raise ValidationError("Phone number is required.")
        if not _PHONE_RE.match(normalize_phone(self.phone)):
            raise ValidationError(
                "Phone number must be 11 digits starting with 01 "
                "(for example 01000000001)."
            )
        if self.email:
            if not is_valid_email(self.email):
                raise ValidationError(
                    f"Invalid email format: {self.email!r}."
                )

    @property
    def normalized_phone(self) -> str:
        """The phone as it is stored and compared (spaces removed)."""
        return normalize_phone(self.phone)

    @classmethod
    def from_row(cls, row) -> "Customer":
        """Build a Customer from a ``sqlite3.Row`` (or any mapping)."""
        return cls(
            id=row["id"], name=row["name"], phone=row["phone"],
            email=row["email"], address=row["address"], notes=row["notes"],
            created_at=row["created_at"],
        )


@dataclass
class Hall:
    """One hall row (``halls`` table). Prices are integer piasters."""

    id: int | None = None
    name: str = ""
    capacity: int = 0
    base_price: int = 0
    status: str = "Active"
    facilities: str | None = None

    def validate(self) -> None:
        if not self.name or not self.name.strip():
            raise ValidationError("Hall name is required.")
        _require_int("Capacity", self.capacity)
        if self.capacity <= 0:
            raise ValidationError("Capacity must be a positive integer.")
        _require_int("Base price", self.base_price)
        if self.base_price < 0:
            raise ValidationError("Base price cannot be negative.")
        if self.status not in HALL_STATUSES:
            raise ValidationError(
                f"Hall status must be one of: {', '.join(HALL_STATUSES)}."
            )

    @classmethod
    def from_row(cls, row) -> "Hall":
        return cls(
            id=row["id"], name=row["name"], capacity=row["capacity"],
            base_price=row["base_price"], status=row["status"],
            facilities=row["facilities"],
        )


@dataclass
class Package:
    """One package row (``packages`` table). Prices are integer piasters."""

    id: int | None = None
    name: str = ""
    description: str | None = None
    base_price: int = 0
    included_guests: int = 0
    extra_guest_price: int = 0
    min_duration_minutes: int = 0
    is_active: int = 1

    def validate(self) -> None:
        if not self.name or not self.name.strip():
            raise ValidationError("Package name is required.")
        _require_int("Base price", self.base_price)
        if self.base_price < 0:
            raise ValidationError("Base price cannot be negative.")
        _require_int("Included guests", self.included_guests)
        if self.included_guests < 0:
            raise ValidationError("Included guests cannot be negative.")
        _require_int("Extra guest price", self.extra_guest_price)
        if self.extra_guest_price < 0:
            raise ValidationError("Extra guest price cannot be negative.")
        _require_int("Minimum duration", self.min_duration_minutes)
        if self.min_duration_minutes <= 0:
            raise ValidationError("Minimum duration must be positive (minutes).")

    @classmethod
    def from_row(cls, row) -> "Package":
        return cls(
            id=row["id"], name=row["name"], description=row["description"],
            base_price=row["base_price"], included_guests=row["included_guests"],
            extra_guest_price=row["extra_guest_price"],
            min_duration_minutes=row["min_duration_minutes"],
            is_active=row["is_active"],
        )


@dataclass
class Service:
    """One service row (``services`` table). Prices are integer piasters."""

    id: int | None = None
    name: str = ""
    description: str | None = None
    unit_price: int = 0
    pricing_type: str = "per_event"
    is_active: int = 1

    def validate(self) -> None:
        if not self.name or not self.name.strip():
            raise ValidationError("Service name is required.")
        _require_int("Unit price", self.unit_price)
        if self.unit_price < 0:
            raise ValidationError("Unit price cannot be negative.")
        if self.pricing_type not in SERVICE_PRICING_TYPES:
            raise ValidationError(
                "Pricing type must be 'per_event' or 'per_guest'."
            )

    @classmethod
    def from_row(cls, row) -> "Service":
        return cls(
            id=row["id"], name=row["name"], description=row["description"],
            unit_price=row["unit_price"], pricing_type=row["pricing_type"],
            is_active=row["is_active"],
        )


@dataclass
class Booking:
    """One booking row (``bookings`` table). Prices are integer piasters.

    The price columns are FROZEN at booking time: they record what the
    booking cost on the day it was made, so later catalogue price
    changes never rewrite history (design §6.2).
    """

    id: int | None = None
    customer_id: int | None = None
    hall_id: int | None = None
    package_id: int | None = None
    event_date: str = ""
    start_time: str = ""
    end_time: str = ""
    guests: int = 0
    status: str = "Pending"
    hall_price_at_booking: int = 0
    package_price_at_booking: int = 0
    extra_guest_cost_at_booking: int = 0
    discount_percent: int = 0
    total_price: int = 0
    notes: str | None = None
    created_at: str | None = None

    def validate(self) -> None:
        """Check the booking's own fields (not the related rows).

        Existence of the customer/hall/package, capacity, availability
        and the package minimum are service-layer checks (they need
        database rows); this method checks what the booking alone
        can tell us.
        """
        if not is_valid_date(self.event_date):
            raise ValidationError(
                f"Invalid event date: {self.event_date!r} (use YYYY-MM-DD)."
            )
        if not is_valid_time(self.start_time):
            raise ValidationError(
                f"Invalid start time: {self.start_time!r} (use HH:MM, 24-hour)."
            )
        if not is_valid_time(self.end_time):
            raise ValidationError(
                f"Invalid end time: {self.end_time!r} (use HH:MM, 24-hour)."
            )
        if self.end_time <= self.start_time:
            raise ValidationError(
                "End time must be after start time (no overnight events)."
            )
        _require_int("Guests", self.guests)
        if self.guests <= 0:
            raise ValidationError("Number of guests must be positive.")
        _require_int("Discount", self.discount_percent)
        if not 0 <= self.discount_percent <= 20:
            raise ValidationError("Discount must be between 0% and 20%.")
        if self.status not in BOOKING_STATUSES:
            raise ValidationError(
                f"Booking status must be one of: {', '.join(BOOKING_STATUSES)}."
            )

    def duration_minutes(self) -> int:
        """Length of the event in minutes (end - start, same day)."""
        from datetime import datetime

        fmt = "%H:%M"
        start = datetime.strptime(self.start_time, fmt)
        end = datetime.strptime(self.end_time, fmt)
        return int((end - start).total_seconds() // 60)

    @classmethod
    def from_row(cls, row) -> "Booking":
        return cls(
            id=row["id"], customer_id=row["customer_id"], hall_id=row["hall_id"],
            package_id=row["package_id"], event_date=row["event_date"],
            start_time=row["start_time"], end_time=row["end_time"],
            guests=row["guests"], status=row["status"],
            hall_price_at_booking=row["hall_price_at_booking"],
            package_price_at_booking=row["package_price_at_booking"],
            extra_guest_cost_at_booking=row["extra_guest_cost_at_booking"],
            discount_percent=row["discount_percent"],
            total_price=row["total_price"], notes=row["notes"],
            created_at=row["created_at"],
        )


@dataclass
class Payment:
    """One payment row (``payments`` table). Amounts are integer piasters."""

    id: int | None = None
    booking_id: int | None = None
    amount: int = 0
    method: str = "Cash"
    paid_at: str | None = None
    note: str | None = None

    def validate(self) -> None:
        _require_int("Payment amount", self.amount)
        if self.amount <= 0:
            raise ValidationError("Payment amount must be positive.")
        if self.method not in PAYMENT_METHODS:
            raise ValidationError(
                f"Payment method must be one of: {', '.join(PAYMENT_METHODS)}."
            )

    @classmethod
    def from_row(cls, row) -> "Payment":
        return cls(
            id=row["id"], booking_id=row["booking_id"], amount=row["amount"],
            method=row["method"], paid_at=row["paid_at"], note=row["note"],
        )


@dataclass
class BookingServiceLine:
    """One row of ``booking_services``: a paid extra service on a booking.

    The price is frozen at booking time (``unit_price_at_booking`` and
    ``line_total_at_booking``); changing the catalogue price later
    never changes this line.
    """

    booking_id: int | None = None
    service_id: int | None = None
    quantity: int = 1
    unit_price_at_booking: int = 0
    line_total_at_booking: int = 0

    def validate(self) -> None:
        _require_int("Quantity", self.quantity)
        if self.quantity <= 0:
            raise ValidationError("Quantity must be positive.")
        _require_int("Unit price", self.unit_price_at_booking)
        if self.unit_price_at_booking < 0:
            raise ValidationError("Unit price cannot be negative.")
        _require_int("Line total", self.line_total_at_booking)
        if self.line_total_at_booking < 0:
            raise ValidationError("Line total cannot be negative.")
