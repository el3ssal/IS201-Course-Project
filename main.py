"""Wedding Hall Management System (Tkinter Desktop Edition) — entry point.

Run:  python3 main.py        (Linux / macOS)
       python main.py         (Windows)

This is a desktop program: it opens one Tkinter window and stores its
data in ``wedding_hall.db`` next to this file (created on first launch).
No demo data is seeded automatically, no browser and no server are used.
"""

from __future__ import annotations

from gui import run


def main() -> int:
    return run()


if __name__ == "__main__":
    raise SystemExit(main())
