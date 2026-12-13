"""Console tests for the data + service layers (TA W10 pattern).

Run:  python3 test_console.py

- Uses fresh in-memory SQLite databases (``:memory:``) — no files,
  no real data, no Tkinter window is ever opened.
- Event dates are computed relative to today, so the tests never
  go stale (a booking "30 days from now" is always in the future).
- Each test prints PASS/FAIL; the script exits 0 only when all pass.

The three required cases (spec §24) are test 1 (invalid input),
test 2 (booking conflict) and test 3 (payment & confirmation).
Tests 4–13 are small focused extras that stay understandable.
"""

from __future__ import annotations

import csv
import os
import sqlite3
import sys
import tempfile
import threading
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from database import Database, seed_demo_data  # noqa: E402
from models import ValidationError, is_valid_date  # noqa: E402
from service import (  # noqa: E402
    BookingService,
    CatalogService,
    CustomerService,
    HallService,
    PaymentService,
    ReportService,
    export_to_csv,
)

# All money below is integer piasters (1 EGP = 100 piasters).


def fresh_db() -> Database:
    """A new empty in-memory database with the schema created."""
    db = Database(":memory:")
    db.initialize()
    return db


def future_date(days: int = 30) -> str:
    """An ISO date ``days`` from today (always in the future)."""
    return (date.today() + timedelta(days=days)).isoformat()


def past_date(days: int = 1) -> str:
    """An ISO date ``days`` in the past."""
    return (date.today() - timedelta(days=days)).isoformat()


def make_catalog(db: Database) -> dict:
    """A small catalogue used by most tests. Returns the ids.

    - Hall "Test Hall": capacity 500, base price 1,000,000 piasters (10,000 EGP)
    - Package "Test Package": base 500,000 (5,000 EGP), 100 included guests,
      10,000 (100 EGP) per extra guest, minimum 120 minutes
    - Service "Photo": per_event, 50,000 (500 EGP)
    - Service "Catering": per_guest, 15,000 (150 EGP), INCLUDED in the package
    - Customer "Test Customer", phone 01000000001
    """
    customers = CustomerService(db)
    halls = HallService(db)
    catalog = CatalogService(db)
    customer_id = customers.add_customer("Test Customer", "01000000001")
    hall_id = halls.add_hall("Test Hall", 500, 1_000_000)
    package_id = catalog.add_package(
        "Test Package", 500_000, 100, 10_000, 120, "Test package"
    )
    photo_id = catalog.add_service("Photo", 50_000, "per_event", "Photography")
    catering_id = catalog.add_service(
        "Catering", 15_000, "per_guest", "Food per guest"
    )
    catalog.add_service_to_package(package_id, catering_id)
    return {
        "customer_id": customer_id,
        "hall_id": hall_id,
        "package_id": package_id,
        "photo_id": photo_id,
        "catering_id": catering_id,
    }


def make_booking(bookings: BookingService, ids: dict, **overrides) -> int:
    """Create the standard test booking (110 guests, 18:00-20:00, 10% off)."""
    kwargs = {
        "customer_id": ids["customer_id"],
        "hall_id": ids["hall_id"],
        "package_id": ids["package_id"],
        "event_date": future_date(30),
        "start_time": "18:00",
        "end_time": "20:00",
        "guests": 110,
        "discount_percent": 10,
        "services": [(ids["photo_id"], 1)],
    }
    kwargs.update(overrides)
    return bookings.create_booking(**kwargs)


# ---------------------------------------------------------------------------
# Test 1 — invalid input (required, spec §24)
# ---------------------------------------------------------------------------

def test_invalid_input() -> None:
    db = fresh_db()
    customers = CustomerService(db)
    bookings = BookingService(db)
    ids = make_catalog(db)

    # Empty name, missing phone, bad email, bad phone — all rejected.
    # Phone rule: exactly 11 digits starting with 01 (spaces ignored).
    for name, phone, email in [
        ("", "01000000002", None),
        ("No Phone", "", None),
        ("Bad Email", "01000000003", "not-an-email"),
        ("Bad Email 2", "01000000004", "missing-dot@domain"),
        ("Letters in Phone", "0100abc4567", None),
        ("Short Phone", "0100000001", None),          # 10 digits
        ("Long Phone", "010000000012", None),         # 12 digits
        ("Not 01 Prefix", "02000000001", None),       # 11 digits, starts 02
        ("Dashes in Phone", "0100-000-0005", None),
    ]:
        try:
            customers.add_customer(name, phone, email)
        except ValidationError:
            pass
        else:
            raise AssertionError(
                f"add_customer({name!r}, {phone!r}, {email!r}) was accepted"
            )

    # Duplicate phone — including the same number written with spaces.
    try:
        customers.add_customer("Copy", "0100 000 0001")
    except ValidationError:
        pass
    else:
        raise AssertionError("duplicate normalized phone was accepted")

    # A valid number written with spaces is accepted and stored clean.
    spaced_id = customers.add_customer("Spaced Phone", "0100 000 0099")
    assert customers.get_customer(spaced_id).phone == "01000000099"

    # Invalid bookings — each one must be rejected with ValidationError.
    bad = [
        {"customer_id": 9999},                       # unknown customer (V-01)
        {"hall_id": 9999},                           # unknown hall (V-02)
        {"package_id": 9999},                        # unknown package (V-03)
        {"guests": 0},                               # V-04
        {"guests": 501},                             # over capacity (V-05)
        {"event_date": past_date()},                  # past date (V-07)
        {"event_date": "2026-13-40"},                # invalid date (V-06)
        {"start_time": "9:00"},                      # not zero-padded (V-08)
        {"start_time": "20:00", "end_time": "18:00"},  # end before start (V-09)
        {"start_time": "18:00", "end_time": "19:00"},  # under 120 min (V-11)
        {"discount_percent": 21},                    # over the 20% cap (V-13)
        {"services": [(ids["catering_id"], 1)]},     # already included (BR-13)
        {"services": [(9999, 1)]},                   # unknown service (V-12)
    ]
    for changes in bad:
        try:
            make_booking(bookings, ids, **changes)
        except ValidationError:
            pass
        else:
            raise AssertionError(f"booking with {changes} was accepted")

    # Nothing was saved by the rejected attempts: still zero bookings.
    assert len(bookings.list_bookings()) == 0, "rejected bookings leaked into the DB"


# ---------------------------------------------------------------------------
# Test 2 — booking conflict (required, spec §24)
# ---------------------------------------------------------------------------

def test_booking_conflict() -> None:
    db = fresh_db()
    bookings = BookingService(db)
    ids = make_catalog(db)
    day = future_date(30)

    first = make_booking(bookings, ids)  # 18:00-20:00

    # Overlapping intervals are rejected (half-open rule, BR-01).
    for start, end in [("19:00", "21:00"), ("17:00", "18:30"),
                       ("18:00", "20:00"), ("19:30", "19:45")]:
        try:
            make_booking(bookings, ids, start_time=start, end_time=end)
        except ValidationError:
            pass
        else:
            raise AssertionError(f"overlapping booking {start}-{end} was accepted")

    # Adjacent bookings (one ends exactly when the next starts) are accepted.
    bookings.create_booking(
        ids["customer_id"], ids["hall_id"], ids["package_id"], day,
        "20:00", "22:00", 100, 0)
    bookings.create_booking(
        ids["customer_id"], ids["hall_id"], ids["package_id"], day,
        "16:00", "18:00", 100, 0)

    # Same time in a different hall is fine.
    other_hall = HallService(db).add_hall("Second Hall", 100, 500_000)
    bookings.create_booking(
        ids["customer_id"], other_hall, ids["package_id"], day,
        "18:00", "20:00", 50, 0)

    # Cancelling the first booking frees its slot (BR-16): the exact
    # same 18:00-20:00 slot can be booked again.
    bookings.cancel_booking(first)
    bookings.create_booking(
        ids["customer_id"], ids["hall_id"], ids["package_id"], day,
        "18:00", "20:00", 50, 0)


# ---------------------------------------------------------------------------
# Test 3 — payment & confirmation (required, spec §24)
# ---------------------------------------------------------------------------

def test_payment_and_confirmation() -> None:
    db = fresh_db()
    bookings = BookingService(db)
    payments = PaymentService(db)
    ids = make_catalog(db)

    booking_id = make_booking(bookings, ids)
    # Hand-computed total (see test_price_example): 1,485,000 piasters.
    # 30% deposit threshold = 445,500 piasters.
    balance = payments.get_booking_balance(booking_id)
    assert balance["total_price"] == 1_485_000, balance
    assert balance["remaining"] == 1_485_000, balance

    # A payment below 30% leaves the booking Pending.
    payments.record_payment(booking_id, 400_000, "Cash")
    assert bookings.get_booking(booking_id).status == "Pending"
    assert payments.get_booking_balance(booking_id)["total_paid"] == 400_000

    # Reaching exactly 30% confirms the booking.
    payments.record_payment(booking_id, 45_500, "Card")
    assert bookings.get_booking(booking_id).status == "Confirmed"
    balance = payments.get_booking_balance(booking_id)
    assert balance["total_paid"] == 445_500, balance
    assert balance["remaining"] == 1_039_500, balance

    # A payment above the remaining balance is rejected (PAY-02).
    try:
        payments.record_payment(booking_id, 1_039_501, "Cash")
    except ValidationError:
        pass
    else:
        raise AssertionError("overpayment was accepted")

    # Paying the exact remaining balance works.
    payments.record_payment(booking_id, 1_039_500, "Bank transfer")
    balance = payments.get_booking_balance(booking_id)
    assert balance["remaining"] == 0, balance
    assert balance["total_paid"] == 1_485_000, balance

    # No payment is possible on a cancelled booking (PAY-03).
    bookings.cancel_booking(booking_id)
    assert bookings.get_booking(booking_id).status == "Cancelled"
    try:
        payments.record_payment(booking_id, 1, "Cash")
    except ValidationError:
        pass
    else:
        raise AssertionError("payment on a cancelled booking was accepted")
    # ...but its payment history is kept (PAY-08).
    assert len(payments.list_payments_for_booking(booking_id)) == 3


# ---------------------------------------------------------------------------
# Test 4 — hand-computed price example (spec: verify the pricing by hand)
# ---------------------------------------------------------------------------

def test_price_example_hand_computed() -> None:
    """Hall 10,000 EGP + package 5,000 EGP + 10 extra guests x 100 EGP
    + one per_event service 500 EGP, 10% discount — all in piasters:

        hall            1,000,000
        package           500,000
        extra guests      100,000   (10 x 10,000)
        Photo service      50,000   (per_event, qty 1)
        --------------------------------
        subtotal        1,650,000
        discount 10%     -165,000
        --------------------------------
        TOTAL           1,485,000 piasters (= 14,850 EGP)
    """
    db = fresh_db()
    bookings = BookingService(db)
    ids = make_catalog(db)

    price = bookings.calculate_price(
        ids["hall_id"], ids["package_id"], 110,
        services=[(ids["photo_id"], 1)], discount_percent=10,
    )
    assert price["hall_price"] == 1_000_000, price
    assert price["package_price"] == 500_000, price
    assert price["extra_guests"] == 10, price
    assert price["extra_guest_cost"] == 100_000, price
    assert price["services_cost"] == 50_000, price
    assert price["subtotal"] == 1_650_000, price
    assert price["discount_amount"] == 165_000, price
    assert price["total"] == 1_485_000, price
    # The included Catering service is listed as included (price 0).
    included = price["included_services"]
    assert len(included) == 1 and included[0]["name"] == "Catering", included
    assert included[0]["line_total"] == 0, included

    # The stored booking freezes exactly these numbers (BR-07).
    booking_id = make_booking(bookings, ids)
    stored = bookings.get_booking(booking_id)
    assert stored.total_price == 1_485_000, stored
    assert stored.hall_price_at_booking == 1_000_000, stored
    assert stored.package_price_at_booking == 500_000, stored
    assert stored.extra_guest_cost_at_booking == 100_000, stored

    # Changing the catalogue price afterwards does NOT rewrite history.
    CatalogService(db).update_package(
        ids["package_id"], "Test Package", 999_999, 100, 10_000, 120)
    assert bookings.get_booking(booking_id).total_price == 1_485_000


# ---------------------------------------------------------------------------
# Test 5 — foreign keys and safe deletes
# ---------------------------------------------------------------------------

def test_foreign_keys_and_safe_deletes() -> None:
    db = fresh_db()
    bookings = BookingService(db)
    ids = make_catalog(db)
    booking_id = make_booking(bookings, ids)

    # FK enforcement is ON: a raw insert with a bad customer id fails.
    try:
        db.execute(
            "INSERT INTO bookings (customer_id, hall_id, package_id,"
            " event_date, start_time, end_time, guests,"
            " hall_price_at_booking, package_price_at_booking, total_price)"
            " VALUES (9999, ?, ?, ?, '18:00', '20:00', 10, 0, 0, 0)",
            (ids["hall_id"], ids["package_id"], future_date(40)),
        )
    except sqlite3.IntegrityError:
        pass
    else:
        raise AssertionError("foreign key violation was not enforced")

    # Deletes are blocked while bookings depend on the row (RESTRICT).
    for call in [
        lambda: CustomerService(db).delete_customer(ids["customer_id"]),
        lambda: HallService(db).delete_hall(ids["hall_id"]),
        lambda: CatalogService(db).delete_package(ids["package_id"]),
        lambda: CatalogService(db).delete_service(ids["photo_id"]),
    ]:
        try:
            call()
        except ValidationError:
            pass
        else:
            raise AssertionError("delete with dependent bookings was allowed")

    # An unused hall CAN be deleted.
    empty_hall = HallService(db).add_hall("Empty Hall", 50, 100_000)
    HallService(db).delete_hall(empty_hall)
    try:
        HallService(db).get_hall(empty_hall)
    except ValidationError:
        pass
    else:
        raise AssertionError("deleted hall still exists")


# ---------------------------------------------------------------------------
# Test 6 — edit restrictions (BR-06)
# ---------------------------------------------------------------------------

def test_edit_restrictions() -> None:
    db = fresh_db()
    bookings = BookingService(db)
    payments = PaymentService(db)
    ids = make_catalog(db)
    booking_id = make_booking(bookings, ids)

    # No payments yet: a price-affecting edit works and re-prices.
    bookings.update_booking(booking_id, guests=120)
    stored = bookings.get_booking(booking_id)
    assert stored.guests == 120, stored
    # 20 extra guests x 10,000 = 200,000 (was 100,000): the subtotal grows
    # by 100,000, the 10% discount grows by 10,000, so the total grows
    # by 90,000: 1,485,000 -> 1,575,000.
    assert stored.total_price == 1_575_000, stored

    # A second hall and package, so the edit attempts below really change
    # the value (editing a field to its current value is not a change).
    other_hall = HallService(db).add_hall("Other Hall", 300, 700_000)
    other_package = CatalogService(db).add_package(
        "Other Package", 400_000, 50, 5_000, 60)

    # Once a payment exists, price-affecting edits are refused...
    payments.record_payment(booking_id, 100_000, "Cash")
    for field, value in [("guests", 100), ("discount_percent", 0),
                         ("hall_id", other_hall),
                         ("package_id", other_package)]:
        try:
            bookings.update_booking(booking_id, **{field: value})
        except ValidationError:
            pass
        else:
            raise AssertionError(f"price-affecting edit of {field} was allowed")

    # ...but notes can still change, and the booking can still be cancelled.
    bookings.update_booking(booking_id, notes="Changed after payment")
    assert bookings.get_booking(booking_id).notes == "Changed after payment"
    bookings.cancel_booking(booking_id)
    assert bookings.get_booking(booking_id).status == "Cancelled"
    # A cancelled booking cannot be edited at all.
    try:
        bookings.update_booking(booking_id, notes="Too late")
    except ValidationError:
        pass
    else:
        raise AssertionError("cancelled booking was edited")


# ---------------------------------------------------------------------------
# Test 7 — reports, dashboard, and CSV export
# ---------------------------------------------------------------------------

def test_reports_dashboard_and_csv() -> None:
    db = fresh_db()
    bookings = BookingService(db)
    payments = PaymentService(db)
    reports = ReportService(db)
    ids = make_catalog(db)
    day = future_date(30)

    first = make_booking(bookings, ids)
    second = make_booking(
        bookings, ids, start_time="20:00", end_time="22:00", guests=50,
        discount_percent=0, services=[])
    payments.record_payment(first, 445_500, "Cash")

    # Bookings report: one row per booking, with paid/remaining.
    rows = reports.bookings_report()
    assert len(rows) == 2, rows
    first_row = next(r for r in rows if r["booking_id"] == first)
    assert first_row["total_paid"] == 445_500, first_row
    assert first_row["remaining"] == 1_039_500, first_row
    second_row = next(r for r in rows if r["booking_id"] == second)
    assert second_row["total_price"] == 1_500_000, second_row  # no discount

    # Payments report and hall summary (GROUP BY + COUNT).
    assert len(reports.payments_report()) == 1
    summary = reports.hall_booking_summary()
    assert summary[0]["hall"] == "Test Hall" and summary[0]["booking_count"] == 2

    # Dashboard figures come from the real data.
    dash = reports.get_dashboard()
    assert dash["active_halls"] == 1, dash
    assert dash["upcoming_bookings"] == 2, dash
    assert dash["pending_bookings"] == 1, dash  # second booking is Pending
    assert dash["payments_this_month_count"] == 1, dash
    assert dash["payments_this_month_total"] == 445_500, dash
    assert len(dash["upcoming_list"]) == 2, dash

    # CSV export: UTF-8 with BOM, headers, one line per row.
    path = os.path.join(tempfile.gettempdir(), "bookings_report_test.csv")
    export_to_csv(rows, path)
    with open(path, "rb") as f:
        raw = f.read()
    assert raw.startswith(b"\xef\xbb\xbf"), "CSV has no UTF-8 BOM"
    text = raw.decode("utf-8-sig")
    assert "booking_id" in text.splitlines()[0], text
    assert len(text.splitlines()) == 3, text  # header + 2 rows
    os.remove(path)


# ---------------------------------------------------------------------------
# Test 8 — demo seed data
# ---------------------------------------------------------------------------

def test_demo_seed() -> None:
    db = fresh_db()
    ids = seed_demo_data(db)
    assert len(ids["halls"]) == 2, ids
    assert len(ids["customers"]) == 1, ids
    assert len(ids["packages"]) == 1, ids
    assert len(ids["services"]) == 2, ids
    halls = HallService(db).list_halls()
    assert all("(demo)" in h.name for h in halls), halls
    # The seed is for a fresh DB only: running it twice fails loudly.
    try:
        seed_demo_data(db)
    except sqlite3.IntegrityError:
        pass
    else:
        raise AssertionError("seed ran twice without an error")


# ---------------------------------------------------------------------------
# Test 9 — price freeze after payment (BR-06/BR-07)
# ---------------------------------------------------------------------------

def test_price_freeze_after_payment() -> None:
    db = fresh_db()
    bookings = BookingService(db)
    payments = PaymentService(db)
    catalog = CatalogService(db)
    halls = HallService(db)
    ids = make_catalog(db)
    booking_id = make_booking(bookings, ids)  # total 1,485,000 piasters
    payments.record_payment(booking_id, 100_000, "Cash")

    # Catalogue prices change AFTER the booking (the task's example:
    # package 5,000 EGP -> 7,000 EGP, plus hall and service changes).
    catalog.update_package(ids["package_id"], "Test Package",
                           700_000, 100, 10_000, 120)
    catalog.update_service(ids["photo_id"], "Photo", 90_000,
                           "per_event", "Photography")
    halls.update_hall(ids["hall_id"], "Test Hall", 500, 1_200_000)

    # Non-price edits must succeed and keep the agreed price frozen.
    bookings.update_booking(booking_id, notes="Changed after payment")
    bookings.update_booking(booking_id, event_date=future_date(31))
    bookings.update_booking(booking_id, event_date=future_date(30),
                            start_time="18:00", end_time="20:00",
                            notes="Back again")
    stored = bookings.get_booking(booking_id)
    assert stored.total_price == 1_485_000, stored
    assert stored.hall_price_at_booking == 1_000_000, stored
    assert stored.package_price_at_booking == 500_000, stored
    assert stored.extra_guest_cost_at_booking == 100_000, stored
    assert stored.event_date == future_date(30), stored
    assert stored.notes == "Back again", stored
    # The frozen service lines are untouched too.
    details = bookings.get_booking_details(booking_id)
    assert len(details["services"]) == 1, details
    assert details["services"][0]["unit_price_at_booking"] == 50_000, details
    assert details["services"][0]["line_total_at_booking"] == 50_000, details
    # Balance math still uses the frozen total.
    assert details["total_paid"] == 100_000, details
    assert details["remaining"] == 1_385_000, details

    # A price-affecting edit to its CURRENT value is not a change:
    # it succeeds and still does not re-price.
    bookings.update_booking(booking_id, guests=110)
    assert bookings.get_booking(booking_id).total_price == 1_485_000

    # Real price-affecting edits are still refused (BR-06).
    other_hall = halls.add_hall("Other Hall", 300, 700_000)
    for field, value in [("guests", 100), ("discount_percent", 0),
                         ("hall_id", other_hall),
                         ("services", [])]:
        try:
            bookings.update_booking(booking_id, **{field: value})
        except ValidationError:
            pass
        else:
            raise AssertionError(f"price-affecting edit of {field} was allowed")

    # Contrast: an UNPAID booking DOES re-price with new catalogue prices.
    # Hall 1,200,000 + package 700,000 + extra guests 100,000 + Photo 90,000
    # = 2,090,000 subtotal, 10% discount 209,000, total 1,881,000.
    unpaid = make_booking(bookings, ids, event_date=future_date(32))
    bookings.update_booking(unpaid, notes="Unpaid note change")
    assert bookings.get_booking(unpaid).total_price == 1_881_000


# ---------------------------------------------------------------------------
# Test 10 — strict date format (canonical YYYY-MM-DD)
# ---------------------------------------------------------------------------

def test_strict_date_format() -> None:
    for value in ["2026-02-01", "2026-02-28", "2024-02-29", "2000-01-01"]:
        assert is_valid_date(value), value
    for value in ["2026-2-1", "2026-02-30", "2026-13-01", "2026-00-10",
                  "2026/02/01", "2026-02-1", "26-02-01", "", " 2026-02-01",
                  "2026-02-01 ", "2026-02-31", "2023-02-29",
                  None, 20260201, 2026.0, True]:
        assert not is_valid_date(value), value

    # End-to-end: a non-canonical FUTURE date is rejected at booking time.
    # (Next 5 January always has padding to strip, unlike "today + 30".)
    db = fresh_db()
    bookings = BookingService(db)
    reports = ReportService(db)
    payments = PaymentService(db)
    ids = make_catalog(db)
    next_jan = date(date.today().year + 1, 1, 5)
    canonical = next_jan.isoformat()  # "2027-01-05"
    non_canonical = f"{next_jan.year}-{next_jan.month}-{next_jan.day}"
    assert non_canonical != canonical
    try:
        make_booking(bookings, ids, event_date=non_canonical)
    except ValidationError:
        pass
    else:
        raise AssertionError("non-canonical date was accepted")
    # The canonical form works.
    booking_id = make_booking(bookings, ids, event_date=canonical)
    assert bookings.get_booking(booking_id).event_date == canonical

    # Reports reject non-canonical filter dates too.
    try:
        reports.bookings_report(date_from="2026-2-1")
    except ValidationError:
        pass
    else:
        raise AssertionError("non-canonical report date was accepted")

    # Payment timestamps are strict as well.
    try:
        payments.record_payment(booking_id, 1000, "Cash",
                                paid_at="2027-1-5 18:00:00")
    except ValidationError:
        pass
    else:
        raise AssertionError("non-canonical paid_at was accepted")


# ---------------------------------------------------------------------------
# Test 11 — cancellation safety (atomic cancel, concurrent cancel/payment)
# ---------------------------------------------------------------------------

def _race_file_db() -> str:
    """A temp FILE database (``:memory:`` cannot be shared across
    connections). The catalogue rows get ids 1..5 in creation order,
    which the per-round bookings below rely on."""
    tmpdir = tempfile.mkdtemp(prefix="cancel-test-")
    path = os.path.join(tmpdir, "race.db")
    setup = Database(path)
    setup.initialize()
    make_catalog(setup)
    setup.close()
    return path


def _race_booking(db_path: str, day: int = 31) -> int:
    """A fresh booking on ``future_date(day)`` 18:00-20:00 (50 guests,
    no discount, no extra services). Earlier rounds' bookings are all
    Cancelled, so they never block this slot."""
    conn = Database(db_path)
    try:
        return make_booking(BookingService(conn), {
            "customer_id": 1, "hall_id": 1, "package_id": 1,
            "photo_id": 1, "catering_id": 2,
        }, event_date=future_date(day), start_time="18:00",
            end_time="20:00", guests=50, discount_percent=0, services=[])
    finally:
        conn.close()


def test_cancellation_safety() -> None:
    db = fresh_db()
    bookings = BookingService(db)
    payments = PaymentService(db)
    ids = make_catalog(db)
    booking_id = make_booking(bookings, ids)
    payments.record_payment(booking_id, 100_000, "Cash")

    # Cancelling keeps the payment history and the balance (PAY-08).
    bookings.cancel_booking(booking_id)
    assert bookings.get_booking(booking_id).status == "Cancelled"
    assert len(payments.list_payments_for_booking(booking_id)) == 1
    balance = payments.get_booking_balance(booking_id)
    assert balance["total_paid"] == 100_000, balance
    assert balance["remaining"] == 1_385_000, balance

    # A second cancel raises (sequential double-cancel).
    try:
        bookings.cancel_booking(booking_id)
    except ValidationError:
        pass
    else:
        raise AssertionError("second cancel was accepted")

    path = _race_file_db()

    # Concurrent double-cancel: exactly one succeeds per round.
    for _ in range(20):
        bid = _race_booking(path)
        barrier = threading.Barrier(2)
        outcomes: dict[int, str] = {}

        def do_cancel(slot: int) -> None:
            conn = Database(path)
            try:
                barrier.wait(timeout=10)
                BookingService(conn).cancel_booking(bid)
                outcomes[slot] = "ok"
            except Exception as exc:  # noqa: BLE001
                outcomes[slot] = type(exc).__name__
            finally:
                conn.close()

        t1 = threading.Thread(target=do_cancel, args=(0,))
        t2 = threading.Thread(target=do_cancel, args=(1,))
        t1.start()
        t2.start()
        t1.join(timeout=15)
        t2.join(timeout=15)
        assert outcomes.get(0) == "ok" or outcomes.get(1) == "ok", outcomes
        assert not (outcomes.get(0) == "ok"
                    and outcomes.get(1) == "ok"), outcomes
        # The loser is refused, never crashed on a lock.
        assert set(outcomes.values()) <= {"ok", "ValidationError"}, outcomes

    # Concurrent cancel vs payment: neither operation may silently
    # discard the other. If the payment landed, it must still be in
    # the history; if it was refused, the cancel won first.
    for _ in range(10):
        bid = _race_booking(path)
        barrier = threading.Barrier(2)
        outcomes2: dict[str, str] = {}

        def do_pay() -> None:
            conn = Database(path)
            try:
                barrier.wait(timeout=10)
                PaymentService(conn).record_payment(bid, 50_000, "Cash")
                outcomes2["pay"] = "ok"
            except Exception as exc:  # noqa: BLE001
                outcomes2["pay"] = type(exc).__name__
            finally:
                conn.close()

        def do_cancel_race() -> None:
            conn = Database(path)
            try:
                barrier.wait(timeout=10)
                BookingService(conn).cancel_booking(bid)
                outcomes2["cancel"] = "ok"
            except Exception as exc:  # noqa: BLE001
                outcomes2["cancel"] = type(exc).__name__
            finally:
                conn.close()

        t1 = threading.Thread(target=do_pay)
        t2 = threading.Thread(target=do_cancel_race)
        t1.start()
        t2.start()
        t1.join(timeout=15)
        t2.join(timeout=15)
        assert outcomes2.get("cancel") == "ok", outcomes2
        assert set(outcomes2.values()) <= {"ok", "ValidationError"}, outcomes2
        check = Database(path)
        try:
            history = PaymentService(check).list_payments_for_booking(bid)
            status = BookingService(check).get_booking(bid).status
        finally:
            check.close()
        assert status == "Cancelled", status
        if outcomes2.get("pay") == "ok":
            assert len(history) == 1, (outcomes2, history)
        else:
            assert outcomes2.get("pay") == "ValidationError", outcomes2
            assert len(history) == 0, (outcomes2, history)


# ---------------------------------------------------------------------------
# Test 12 — permanent booking delete (FR-53, BR-19)
# ---------------------------------------------------------------------------

def test_booking_delete() -> None:
    db = fresh_db()
    bookings = BookingService(db)
    payments = PaymentService(db)
    ids = make_catalog(db)

    # 1) An unpaid booking can be deleted; its extra-service lines go too.
    booking_id = make_booking(
        bookings, ids, services=[(ids["photo_id"], 1)])
    bookings.delete_booking(booking_id)
    try:
        bookings.get_booking(booking_id)
    except ValidationError:
        pass
    else:
        raise AssertionError("deleted booking still exists")
    left = db.fetchone(
        "SELECT COUNT(*) AS n FROM booking_services WHERE booking_id = ?",
        (booking_id,),
    )["n"]
    assert left == 0, "deleted booking left extra-service lines behind"

    # 2) Deleting releases the time slot for a new booking.
    second_id = make_booking(bookings, ids)
    assert second_id != booking_id

    # 3) A paid booking is not deleted silently: without force the
    #    service refuses and the booking (and its payment) stay.
    payments.record_payment(second_id, 100_000, "Cash")
    try:
        bookings.delete_booking(second_id)
    except ValidationError:
        pass
    else:
        raise AssertionError("paid booking was deleted without force")
    assert bookings.get_booking(second_id).id == second_id
    assert len(payments.list_payments_for_booking(second_id)) == 1

    # 4) After explicit confirmation (force=True) the booking AND its
    #    payment history are deleted — nothing is left behind.
    bookings.delete_booking(second_id, force=True)
    try:
        bookings.get_booking(second_id)
    except ValidationError:
        pass
    else:
        raise AssertionError("forced delete left the booking behind")
    paid_rows = db.fetchone(
        "SELECT COUNT(*) AS n FROM payments WHERE booking_id = ?",
        (second_id,),
    )["n"]
    assert paid_rows == 0, "forced delete left payments behind"

    # 5) A Cancelled booking can be deleted for cleanup, and deleting
    #    a booking that does not exist is rejected.
    third_id = make_booking(bookings, ids)
    bookings.cancel_booking(third_id)
    bookings.delete_booking(third_id)
    try:
        bookings.delete_booking(999_999)
    except ValidationError:
        pass
    else:
        raise AssertionError("deleting a missing booking was allowed")


# ---------------------------------------------------------------------------
# Test 13 — CSV formula injection is neutralised on export
# ---------------------------------------------------------------------------

def test_csv_formula_injection() -> None:
    rows = [
        {"name": "=2+2", "amount": -500},
        {"name": "+SUM(A1:A2)", "amount": 100},
        {"name": "-2+2", "amount": 0},
        {"name": "@SUM(A1:A2)", "amount": 0},
        {"name": "\t=2+2", "amount": 0},
        {"name": "\r=2+2", "amount": 0},
        {"name": " =2+2", "amount": 0},
        {"name": "  +SUM(A1:A2)", "amount": 0},
        {"name": "|2+2", "amount": 0},
        {"name": "Normal Name", "amount": -1},
    ]
    path = os.path.join(tempfile.gettempdir(), "formula_injection_test.csv")
    export_to_csv(rows, path)
    with open(path, encoding="utf-8-sig", newline="") as f:
        exported = list(csv.DictReader(f))
    os.remove(path)
    # Dangerous leading characters get an apostrophe prefix (literal text);
    # ordinary strings and numeric values (incl. negatives) are untouched.
    assert [r["name"] for r in exported] == [
        "'=2+2", "'+SUM(A1:A2)", "'-2+2", "'@SUM(A1:A2)",
        "'\t=2+2", "'\r=2+2", "' =2+2", "'  +SUM(A1:A2)", "'|2+2",
        "Normal Name",
    ], exported
    assert exported[0]["amount"] == "-500", exported
    assert exported[9]["amount"] == "-1", exported


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------

TESTS = [
    ("1. Invalid input is rejected", test_invalid_input),
    ("2. Booking conflict is prevented (adjacent accepted)", test_booking_conflict),
    ("3. Payment and deposit confirmation", test_payment_and_confirmation),
    ("4. Hand-computed price example", test_price_example_hand_computed),
    ("5. Foreign keys and safe deletes", test_foreign_keys_and_safe_deletes),
    ("6. Edit restrictions after payment", test_edit_restrictions),
    ("7. Reports, dashboard, and CSV export", test_reports_dashboard_and_csv),
    ("8. Demo seed data", test_demo_seed),
    ("9. Price freeze after payment (BR-06/BR-07)", test_price_freeze_after_payment),
    ("10. Strict date format (canonical YYYY-MM-DD)", test_strict_date_format),
    ("11. Cancellation safety (atomic cancel, concurrent)", test_cancellation_safety),
    ("12. Booking delete (paid needs confirmation)", test_booking_delete),
    ("13. CSV formula injection neutralised", test_csv_formula_injection),
]


def main() -> int:
    print("Wedding Hall Management System — console tests")
    print("=" * 60)
    passed = 0
    for name, fn in TESTS:
        try:
            fn()
        except Exception as exc:  # noqa: BLE001 — report any failure plainly
            print(f"FAIL: {name}\n      {type(exc).__name__}: {exc}")
        else:
            print(f"PASS: {name}")
            passed += 1
    print("=" * 60)
    print(f"{passed}/{len(TESTS)} tests passed.")
    if passed == len(TESTS):
        print("ALL TESTS PASSED")
        return 0
    print("SOME TESTS FAILED")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
