"""Packages & Services screen — catalog CRUD and package links (FR-20–FR-26).

Three areas: packages (left), services (right) and, below them, the
package↔service links. A package includes several services and a
service can belong to several packages (Many-to-Many, junction table
``package_services``); duplicates are prevented by the service layer.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from gui_common import (
    ask_yes_no,
    fmt_money,
    make_tree,
    parse_int,
    parse_money_egp,
    selected_id,
    set_tree_rows,
    show_error,
    show_info,
)
from models import SERVICE_PRICING_TYPES, ValidationError


class CatalogScreen(ttk.Frame):
    """Packages, services, and which services a package includes."""

    def __init__(self, parent, app) -> None:
        super().__init__(parent)
        self.app = app
        self.selected_package_id: int | None = None
        self.selected_service_id: int | None = None

        title = ttk.Label(self, text="Packages & Services",
                          font=("", 14, "bold"))
        title.pack(anchor=tk.W, padx=10, pady=(10, 4))

        # -- two columns: packages (left) and services (right) --
        columns = ttk.Frame(self)
        columns.pack(fill=tk.BOTH, expand=True, padx=10, pady=2)
        columns.columnconfigure(0, weight=1)
        columns.columnconfigure(1, weight=1)

        self._build_packages_column(columns)
        self._build_services_column(columns)

        # -- package <-> service links --
        links = ttk.LabelFrame(self, text="Services included in a package",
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
