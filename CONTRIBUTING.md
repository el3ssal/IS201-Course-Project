# Contributing — Wedding Hall Management System (Tkinter Desktop Edition)

This is a team project for the Introduction to IS course (IS201, Benha
University, 2026/2027). Everyone on the team of 6 follows the learning
roadmap in `TEAM_PLAN.md` — there are no permanent module assignments, and
every member is expected to understand the whole system.

## Environment setup

**Python version**

Documented and tested on Python 3.12.3; the core is also verified on
Python 3.14.3 (GUI screens still need visual confirmation there).

**Install Python 3.12 or newer** (documented on 3.12.3) for your operating system, then verify it:

```bash
python3 --version   # 3.12 or newer
```

On Windows use `python` instead of `python3` in every command below.

**Check that Tkinter is available** (it ships with standard CPython, but
some Linux distributions split it into a separate package):

```bash
python3 -c "import tkinter; print(tkinter.TkVersion)"
python3 -m tkinter   # should open a small demo window
```

If the import fails on Linux, install the Tkinter package for your
distribution (for example `sudo apt install python3-tk` on Debian/Ubuntu)
and try again.

**No other installation is needed.** This project uses the Python standard
library only — `tkinter` / `ttk`, `sqlite3`, `csv`, `datetime`. There is
no `requirements.txt` and nothing to `pip install`. There is no encryption
key to generate and no account or service to configure. (The old Gradio
version needed `pip install -r requirements.txt` and an encryption key;
this edition deliberately does not.)

**Get the code:**

```bash
git clone https://github.com/el3ssal/IS201-Course-Project.git
cd IS201-Course-Project
```

The default branch (`main`) is the desktop edition. No extra checkout
is needed.

## Running the program

```bash
python3 main.py        # Linux / macOS
python main.py         # Windows
```

This opens the application window: one Tk window with a navigation
sidebar and seven screens (Dashboard, Customers, Halls, Packages & Services,
Bookings, Payments, Search & Reports). The SQLite database file
`wedding_hall.db` is created next to `main.py` on first launch. If you
run on a machine with no display (a server), the window cannot open —
run the console tests below instead, or use a machine with a GUI.

**Run the console tests** (the working verification of the database,
models, and service layers — no GUI needed):

```bash
python3 test_console.py
```

Expected output: `12/12 tests passed` and `ALL TESTS PASSED`. If any test
fails, do not start new work on top of it — report it in the team group
first.

## Project layout

| File | Layer / role |
|---|---|
| `main.py` | Entry point — wires the three tiers (TA W10 slide 19): builds the `Database`, the six services, and `App` from `gui.py`, then starts `mainloop()` |
| `schema.sql` | Database schema (8 tables) — the only place SQL DDL lives |
| `database.py` | Data tier — connections, `PRAGMA foreign_keys = ON`, placeholders |
| `models.py` | Models — `Customer`, `Hall`, `Package`, `Service`, `Booking`, `Payment`, `ValidationError` |
| `service.py` | Logic tier — all business rules (BR-01–BR-19), pricing, availability, reports, CSV export |
| `gui.py` | Presentation tier — the whole GUI in ONE file (TA W10 pattern): app shell (main window, sidebar, 7 screens, status bar), shared helpers (money, dialogs, Treeview) and the seven screens; `App` takes an initialized database + the six services from `main.py` (no `run()` — `main.py` does the wiring) |
| `test_console.py` | Console tests (8 scenarios) against an in-memory database |
| `documentation/REQUIREMENTS.md` | Full specification (FR-01–FR-53, BR-01–BR-19, V-01–V-14) |
| `documentation/DATABASE_DESIGN.md` | Database design (8 tables, relationships, normalization) |
| `documentation/diagrams/` | Diagrams: ERD, Mapping, Use Case, Activity, Sequence, DFD (`.mmd` + `.png` + `.svg`) |

## Code rules (non-negotiable)

These come from the specification (`documentation/REQUIREMENTS.md` §4 and §6) and
the TA W10 tier rules. A pull request that breaks one of them is rejected,
even if it works.

1. **3-tier separation:** the GUI never writes SQL; the logic tier never
   imports Tkinter; the data tier holds no business rules; calls go
   downward only; errors travel upward.
2. **Standard library only.** No Gradio, Flask, Django, SQLAlchemy,
   Pandas, or any third-party package.
3. **English UI.** All labels, buttons, headings, and messages in English.
   Arabic is accepted only in user-entered names and notes (Unicode).
4. **Money is integer piasters** (1 EGP = 100 piasters). Never use `float`
   for stored money.
5. **One time rule:** naive local timestamps only
   (`YYYY-MM-DD` for dates, `HH:MM` for times). Never mix UTC and local.
6. **No National IDs** or other unnecessary sensitive personal information
   anywhere — no column, no collection, no encryption.
7. **Parameterized SQL everywhere** (`?` placeholders). Never build SQL
   with f-strings or string concatenation.
8. **Validation raises `ValidationError`** (defined in `models.py`) with a
   clear message; the GUI shows it with `messagebox.showerror`.
9. **Payments are append-only:** no UPDATE and no DELETE operation for
   payments in the service layer.
10. **Never delete the database file.** `wedding_hall.db` holds real data;
    deleting it is data loss, not cleanup. Local database files are
    gitignored and must never be pushed (see below).

## Demo data (sample data for the TA rubric)

- The app never seeds demo data automatically. The only way to load
  sample rows is the **Load Demo Data** button on the Dashboard.
- The button refuses when the database is not empty (any customer,
  hall, package, service or booking exists) and asks for confirmation
  first. It calls `load_demo_data()` in `service.py` (a one-line
  wrapper around `seed_demo_data()` in `database.py`), which inserts
  2 demo halls, 1 demo customer, 1 demo package and 2 demo services
  (all named with a `(demo)` suffix) and raises
  `sqlite3.IntegrityError` if run twice.
- Demo rows are ordinary rows: delete them from their screens like
  any other data. Never call `load_demo_data()` from `main.py` or
  from `App.__init__`.

## Git workflow

**Base branch: `main`. No pushes without authorization.**

The desktop edition lives on `main` (the `desktop-tkinter` branch was
merged into `main` via PR #3). All new work starts from `main`, on a
short-lived branch, and returns to `main` through a Pull Request.
Direct pushes to `main` are Ahmed's decision only — the team works
through branches and Pull Requests, and nobody pushes anything to
GitHub without Ahmed's explicit go-ahead.

**Branch naming.** Work on a short-lived branch off `main`,
named after the work, for example:

```bash
git checkout main
git pull
git checkout -b fix/booking-date-validation
git checkout -b feature/payments-report-csv
git checkout -b docs/update-team-plan
```

Use `feature/…`, `fix/…`, or `documentation/…`. One branch per change — do not mix
unrelated changes in one branch.

**Commits.** Write a clear message in the imperative mood that says what
the commit does, for example `Add availability re-check inside booking
transaction` or `Fix discount cap error message`. One logical change per
commit; do not bundle a rename and a behavior change in the same commit.

**Pull Requests.** When the branch is ready:

1. Run the full test suite (`python3 test_console.py`) — it must be
   `12/12` green. A PR with a failing test is not reviewed.
2. Push the branch and open a Pull Request against `main`.
3. In the PR description, say what changed, which requirement it covers
   (for example `FR-32`, `BR-01`), and what you tested.
4. At least one other team member reviews before merging. The reviewer
   checks the code rules above, runs the tests, and tries the affected
   flow by hand.
5. After the PR is merged, delete the branch.

**Handling conflicts.** If your branch conflicts with `desktop-tkinter`:

```bash
git checkout main
git pull
git checkout <your-branch>
git merge main
```

Resolve each conflict in favor of the correct behavior (not just the
newer change), then re-run `python3 test_console.py` and confirm `12/12`
before pushing again. If a conflict touches `service.py`, `models.py`, or
`database.py`, say so in the team group before resolving — those files are
shared by everyone. If you are unsure which side is right, ask instead of
guessing: a wrongly resolved conflict can silently break a business rule.

## Testing before merging

- `python3 test_console.py` must print `12/12 tests passed` / `ALL TESTS PASSED`.
- Every behavior change needs a matching check: either a new console-test
  scenario in `test_console.py` or a documented manual check in the PR
  (steps + expected result).
- Never claim tests pass without running them. If you ran them, say so in
  the PR; if you did not, say that too.
- Tests use a fresh `:memory:` database per test — never run tests against
  the real `wedding_hall.db`.

## Files that must NEVER be pushed

These are already in `.gitignore`. If `git status` ever shows one of them,
do not `git add` it — find out why it is untracked instead:

| Pattern | What it is |
|---|---|
| `*.db`, `*.db-wal`, `*.db-shm` | The SQLite database and its journal files (real user data) |
| `__pycache__/`, `*.pyc` | Python bytecode cache |
| `.venv/` | Local virtual environment |
| `exports/`, `*.csv` | Locally exported report files |

Before your first commit, run `git status` and confirm it shows only the
files you actually changed.

## Updating documentation

- If a change alters behavior, update the matching document in the same PR:
  `documentation/REQUIREMENTS.md` for requirements, `documentation/DATABASE_DESIGN.md` for
  the schema, `TEAM_PLAN.md` for the learning roadmap.
- If a change alters the ERD or the Mapping, regenerate the diagrams from
  the `.mmd` sources (see `documentation/diagrams/.mmdc-puppeteer.json` for the
  render config) and commit the `.mmd`, `.png`, and `.svg` together.
  The ERD and the Mapping must match `schema.sql` exactly — any difference
  between a diagram and the schema is a defect, not a shortcut.
- Keep the diagrams simple enough for any team member to redraw on paper
  and explain in the discussion.

## Questions that are still open

Do not invent answers to the open questions in `documentation/REQUIREMENTS.md`
§11 (OQ-01–OQ-05): topic acceptance, Tkinter vs. Gradio, deadline and
grading, delivery format, and UI language. If your work depends on one of
them, ask in the team group and record the answer in the requirements
document — do not silently decide it in code.

## Project constraints (do not break)

- `gui.py` stays ONE file (TA pattern) — never split it.
- `main.py` keeps the TA wiring pattern exactly.
- Never delete `wedding_hall.db` next to `main.py`; it holds real
  data. Copy it (backup) before any risky step.
- No National IDs anywhere. Phone numbers are exactly 11 digits
  starting with `01` (spaces stripped at the model layer).
- Deleting a booking with payments needs explicit confirmation
  naming the paid amount, with a payments-record warning
  (FR-53/BR-19), in one transaction.
- No real customer data, secrets, or database files in commits.

## Commit messages

Use a short descriptive prefix and say what changed, for example:

```text
feat: add hall status filter
fix: reject overlapping booking on edit
docs: clarify Python version in README
test: cover paid booking delete confirmation
```

Avoid messages like `Update README.md` — future readers (and the
oral discussion) need to know what each commit did.
