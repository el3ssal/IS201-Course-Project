"""Shared helpers for the Tkinter screens.

Every screen imports from here instead of re-implementing the same
small jobs: money formatting/parsing, integer parsing, message boxes
and Treeview construction. Nothing in this file talks to the database
or knows a business rule — it only formats and displays.
"""

from __future__ import annotations

import tkinter as tk
from decimal import Decimal, InvalidOperation
from tkinter import messagebox, ttk

from models import ValidationError

__all__ = [
    "fmt_money",
    "parse_money_egp",
    "parse_int",
    "show_error",
    "show_info",
    "ask_yes_no",
    "make_tree",
    "set_tree_rows",
]


# -- money ------------------------------------------------------------------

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


# -- message boxes -----------------------------------------------------------

def show_error(title: str, message: str) -> None:
    """Show an error dialog (the GUI side of a ValidationError)."""
    messagebox.showerror(title, message)


def show_info(title: str, message: str) -> None:
    """Show an information dialog (success feedback)."""
    messagebox.showinfo(title, message)


def ask_yes_no(title: str, message: str) -> bool:
    """Ask a yes/no question; returns True only when the user says Yes."""
    return messagebox.askyesno(title, message)


# -- Treeview ----------------------------------------------------------------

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
