# Two-Minute Demonstration Script

Verified 1 Dec 2026 by performing every step in the running
application (timed rehearsal: the clicks themselves take about
0.02 s; the two minutes below are for narration while doing them).
All numbers below are the real values from the rehearsal.

## Before you start

- Run `python3 main.py` (Windows: `python main.py`). The database
  starts empty; the demo creates its own data.
- Use an event date 30 days from today (the app rejects past dates).
- Speak while you click — do not read the script word for word.

## The demo (about 2 minutes)

### 0:00–0:15 — Dashboard
Open the app. Point at the Dashboard: "Two halls are not here yet —
the figures are live from the database, so they start at zero and
change as we work." (In the rehearsal the figures were 0 until data
was added.)

### 0:15–0:35 — Customer and hall
Go to **Customers**, add "Ahmed Demo", phone `01000000002`.
Go to **Halls**, add "Main Hall", capacity 400, base price 15,000 EGP.
Say: "Customers and halls are plain CRUD, but the phone is checked
for duplicates and the capacity must be positive."

### 0:35–0:55 — Package and service
Go to **Packages & Services**. Add the "Classic Wedding" package:
25,000 EGP, 200 included guests, 100 EGP per extra guest, minimum
120 minutes. Add the "Photography" service (2,500 EGP, per event)
and link it to the package: "The package includes photography, so
it will be listed as included — never charged twice."

### 0:55–1:20 — Booking and price
Go to **Bookings**. Choose the customer, the hall and the package,
date 30 days from today, 18:00–23:00, 200 guests, 0% discount.
Press **Calculate Price** and read the breakdown: hall 15,000 +
package 25,000 + 0 extra guests + photography included free =
**40,000 EGP**. Press **Save Booking**: "It is saved as Pending."

### 1:20–1:35 — Conflict prevention
Without clearing the point, try a second booking in the same hall
on the same date, 20:00–22:00. The app refuses it: "This hall is
already booked at that date and time." Say: "Overlapping bookings
are rejected by the half-open interval rule, inside one database
transaction — two bookings can never slip past the check."

### 1:35–1:50 — Deposit and confirmation
Go to **Payments**, choose the booking: total 40,000 EGP, paid 0,
remaining 40,000. Record 12,000 EGP in Cash. "That is exactly 30%
of the total, so the booking becomes Confirmed automatically — and
the payment history shows the row."

### 1:50–2:00 — Report and CSV export
Go to **Search & Reports**, choose "Bookings Report", press
**Show Report**, then **Export CSV** and save the file. "The report
is one SQL query with a JOIN, and the export is the standard
`csv` module — no Excel library." Stop here; do not show the other
screens.

## What the demo deliberately leaves out

Customers' booking history, hall deactivation, package editing,
payment history details, the Payments Report and the Hall Booking
Summary, and booking cancellation. They all work, but they do not
fit in two minutes — mention them only if asked.

## If something goes wrong live

- "Event date cannot be in the past" — pick a future date.
- "Hall is already booked" on the FIRST booking — a booking from an
  earlier rehearsal exists; delete it from the Bookings screen or
  use a fresh database (delete `wedding_hall.db` before launching;
  it is recreated empty).
- The price preview shows an error — read it out: every validation
  message is the service layer's exact message, and it tells you
  which field to fix.
