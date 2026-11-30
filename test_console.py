"""Console tests for the data + service layers (TA W10 pattern).

Run:  python3 test_console.py

- Uses fresh in-memory SQLite databases (``:memory:``) — no files,
  no real data, no Tkinter window is ever opened.
- Event dates are computed relative to today, so the tests never
  go stale (a booking "30 days from now" is always in the future).
- Each test prints PASS/FAIL; the script exits 0 only when all pass.

The three required cases (spec §24) are test 1 (invalid input),
test 2 (booking conflict) and test 3 (payment & confirmation).
Tests 4–8 are small focused extras that stay understandable.
"""

from __future__ import annotations

import os
import sqlite3
import sys
import tempfile
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from database import Database, seed_demo_data  # noqa: E402
from models import ValidationError  # noqa: E402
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

    # Empty name, missing phone, bad email — all rejected.
    for name, phone, email in [
        ("", "01000000002", None),
        ("No Phone", "", None),
        ("Bad Email", "01000000003", "not-an-email"),
        ("Bad Email 2", "01000000004", "missing-dot@domain"),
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
