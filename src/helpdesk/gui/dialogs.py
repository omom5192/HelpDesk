"""Modal dialogs for creating, assigning and inspecting tickets."""

import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox, ttk

from helpdesk.gui.formatting import format_ticket_code, parse_deadline
from helpdesk.gui.theme import (
    ACCENT,
    BG,
    BORDER,
    CARD,
    MUTED,
    STATUS_COLORS,
    TEXT,
    RoundedButton,
)
from helpdesk.models.exceptions import HelpDeskError
from helpdesk.models.ticket import Ticket
from helpdesk.models.ticket_types import TICKET_PRIORITIES
from helpdesk.patterns.factory import CREATOR_REGISTRY
from helpdesk.patterns.factory.abstract_creator import TECHNICAL_COMPONENTS
from helpdesk.services.assignment_service import AssignmentService
from helpdesk.services.ticket_service import TicketService


def center_on_parent(window: tk.Toplevel, parent: tk.Misc) -> None:
    """Place a dialog near the centre of its parent window."""
    window.update_idletasks()
    width = window.winfo_width()
    height = window.winfo_height()
    x = parent.winfo_rootx() + max(0, (parent.winfo_width() - width) // 2)
    y = parent.winfo_rooty() + max(0, (parent.winfo_height() - height) // 3)
    window.geometry(f"+{x}+{y}")


def _card_body(window: tk.Toplevel) -> tk.Frame:
    """Create the white content card used by every dialog."""
    window.configure(bg=BG)
    body = tk.Frame(
        window,
        bg=CARD,
        padx=22,
        pady=20,
        highlightthickness=1,
        highlightbackground=BORDER,
    )
    body.pack(fill="both", expand=True, padx=8, pady=8)
    return body


def _heading(body: tk.Frame, title: str, subtitle: str) -> None:
    tk.Label(
        body,
        text=title,
        bg=CARD,
        fg=TEXT,
        font=("Segoe UI", 16, "bold"),
        anchor="w",
    ).pack(anchor="w")
    tk.Label(
        body,
        text=subtitle,
        bg=CARD,
        fg=MUTED,
        font=("Segoe UI", 9),
        anchor="w",
    ).pack(anchor="w", pady=(3, 16))


def _label(parent: tk.Misc, text: str) -> tk.Label:
    return tk.Label(
        parent,
        text=text,
        bg=CARD,
        fg=MUTED,
        font=("Segoe UI", 9),
        anchor="w",
    )


def _entry(parent: tk.Misc, variable: tk.StringVar) -> tk.Entry:
    return tk.Entry(
        parent,
        textvariable=variable,
        relief="flat",
        bd=0,
        bg="#f8fafc",
        fg=TEXT,
        insertbackground=TEXT,
        font=("Segoe UI", 9),
        highlightthickness=1,
        highlightbackground=BORDER,
        highlightcolor=ACCENT,
    )


def _secondary_button(parent: tk.Misc, text: str, command) -> RoundedButton:
    return RoundedButton(
        parent,
        text,
        command,
        bg="#e2e8f0",
        fg=TEXT,
        hover="#cbd5e1",
        width=88,
        height=38,
    )


class NewTicketDialog(tk.Toplevel):
    """Category-aware creation form, backed by the Factory Method registry."""

    def __init__(
        self,
        parent: tk.Misc,
        service: TicketService,
        on_created: Callable[[Ticket], None],
    ) -> None:
        super().__init__(parent)
        self._service = service
        self._on_created = on_created
        self._field_vars: dict[str, tk.StringVar] = {}

        self.title("New ticket")
        self.transient(parent)
        self.resizable(False, False)
        self.configure(bg=BG)
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.bind("<Escape>", lambda _event: self.destroy())

        body = _card_body(self)
        _heading(
            body,
            "New ticket",
            "Fields adapt to the selected category; the Factory Method supplies defaults.",
        )

        form = tk.Frame(body, bg=CARD)
        form.pack(fill="both", expand=True)
        form.columnconfigure(1, weight=1)

        _label(form, "Title").grid(row=0, column=0, sticky="w", pady=(0, 4))
        self._title_var = tk.StringVar()
        _entry(form, self._title_var).grid(
            row=0, column=1, sticky="ew", pady=(0, 4), ipady=5
        )

        _label(form, "Description").grid(
            row=1, column=0, sticky="nw", pady=(8, 4)
        )
        self._description = tk.Text(
            form,
            height=5,
            width=48,
            wrap="word",
            relief="flat",
            borderwidth=0,
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=ACCENT,
            background="#f8fafc",
            foreground=TEXT,
            insertbackground=TEXT,
            font=("Segoe UI", 9),
            padx=8,
            pady=8,
        )
        self._description.grid(row=1, column=1, sticky="ew", pady=(8, 4))

        meta = tk.Frame(form, bg=CARD)
        meta.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        meta.columnconfigure(1, weight=1)
        meta.columnconfigure(3, weight=1)

        _label(meta, "Category").grid(row=0, column=0, sticky="w")
        self._category_var = tk.StringVar(value="TECHNICAL")
        self._category = ttk.Combobox(
            meta,
            textvariable=self._category_var,
            values=sorted(CREATOR_REGISTRY),
            state="readonly",
            width=16,
        )
        self._category.grid(row=0, column=1, sticky="ew", padx=(8, 18))
        self._category.bind("<<ComboboxSelected>>", self._on_category_changed)

        _label(meta, "Priority").grid(row=0, column=2, sticky="w")
        self._priority_var = tk.StringVar(
            value=CREATOR_REGISTRY["TECHNICAL"].default_priority
        )
        ttk.Combobox(
            meta,
            textvariable=self._priority_var,
            values=list(TICKET_PRIORITIES),
            state="readonly",
            width=14,
        ).grid(row=0, column=3, sticky="ew", padx=(8, 0))

        _label(form, "Deadline").grid(row=3, column=0, sticky="w", pady=(10, 0))
        deadline_row = tk.Frame(form, bg=CARD)
        deadline_row.grid(row=3, column=1, sticky="ew", pady=(10, 0))
        deadline_row.columnconfigure(0, weight=1)
        self._deadline_var = tk.StringVar()
        _entry(deadline_row, self._deadline_var).grid(
            row=0, column=0, sticky="ew", ipady=5
        )
        tk.Label(
            deadline_row,
            text="YYYY-MM-DD HH:MM  ·  empty = none",
            bg=CARD,
            fg=MUTED,
            font=("Segoe UI", 8),
        ).grid(row=1, column=0, sticky="w", pady=(3, 0))

        self._dynamic_frame = tk.Frame(form, bg=CARD)
        self._dynamic_frame.grid(
            row=4, column=0, columnspan=2, sticky="ew", pady=(12, 0)
        )
        self._dynamic_frame.columnconfigure(1, weight=1)

        buttons = tk.Frame(form, bg=CARD)
        buttons.grid(row=5, column=0, columnspan=2, sticky="e", pady=(18, 0))
        RoundedButton(
            buttons,
            "Create ticket",
            self._create,
            bg=ACCENT,
            width=132,
            height=38,
        ).pack(side="right")
        _secondary_button(buttons, "Cancel", self.destroy).pack(
            side="right", padx=(0, 8)
        )

        self._build_dynamic_fields()
        center_on_parent(self, parent)
        self.grab_set()

    def _on_category_changed(self, _event=None) -> None:
        category = self._category_var.get()
        creator = CREATOR_REGISTRY.get(category)
        if creator is not None:
            self._priority_var.set(creator.default_priority)
        self._build_dynamic_fields()

    def _build_dynamic_fields(self) -> None:
        for child in self._dynamic_frame.winfo_children():
            child.destroy()
        self._field_vars.clear()

        category = self._category_var.get()
        if category == "TECHNICAL":
            self._add_field(
                "Component",
                "component",
                TECHNICAL_COMPONENTS[0],
                values=list(TECHNICAL_COMPONENTS),
            )
        elif category == "ACCOUNT":
            self._add_field("Affected account", "affected_account", "")
        elif category == "HARDWARE":
            self._add_field("Asset tag", "asset_tag", "PC-1234")
            self._add_field("Location", "location", "")

        self.update_idletasks()
        self.geometry("")

    def _add_field(
        self,
        label: str,
        key: str,
        initial: str,
        *,
        values: list[str] | None = None,
    ) -> None:
        row = len(self._field_vars)
        _label(self._dynamic_frame, label).grid(
            row=row, column=0, sticky="w", pady=(0, 6)
        )
        var = tk.StringVar(value=initial)
        if values is None:
            widget: tk.Widget = _entry(self._dynamic_frame, var)
            widget.grid(
                row=row, column=1, sticky="ew", padx=(8, 0), pady=(0, 6), ipady=5
            )
        else:
            widget = ttk.Combobox(
                self._dynamic_frame,
                textvariable=var,
                values=values,
                state="readonly",
            )
            widget.grid(
                row=row, column=1, sticky="ew", padx=(8, 0), pady=(0, 6)
            )
        self._field_vars[key] = var

    def _create(self) -> None:
        try:
            deadline = parse_deadline(self._deadline_var.get())
        except ValueError:
            messagebox.showerror(
                "Invalid deadline",
                "Use YYYY-MM-DD HH:MM, or leave the field empty.",
                parent=self,
            )
            return

        fields = {key: var.get().strip() for key, var in self._field_vars.items()}
        try:
            ticket = self._service.create_ticket(
                title=self._title_var.get(),
                description=self._description.get("1.0", "end").strip(),
                category=self._category_var.get(),
                priority=self._priority_var.get() or None,
                deadline=deadline,
                **fields,
            )
        except HelpDeskError as exc:
            messagebox.showerror("Could not create ticket", str(exc), parent=self)
            return

        self._on_created(ticket)
        self.destroy()


class AssignTicketDialog(tk.Toplevel):
    """Pick a staff member, or let the Strategy choose the least-loaded one."""

    def __init__(
        self,
        parent: tk.Misc,
        assignment: AssignmentService,
        ticket: Ticket,
        on_assigned: Callable[[], None],
    ) -> None:
        super().__init__(parent)
        self._assignment = assignment
        self._ticket = ticket
        self._on_assigned = on_assigned

        self.title("Assign ticket")
        self.transient(parent)
        self.resizable(False, False)
        self.configure(bg=BG)
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.bind("<Escape>", lambda _event: self.destroy())

        body = _card_body(self)
        _heading(
            body,
            "Assign ticket",
            f"{format_ticket_code(ticket.id)}  ·  {ticket.title}",
        )

        status_row = tk.Frame(body, bg=CARD)
        status_row.pack(fill="x", pady=(0, 14))
        status_bg, status_fg = STATUS_COLORS.get(
            ticket.status_code, ("#e5e7eb", "#374151")
        )
        tk.Label(
            status_row,
            text=ticket.status_display,
            bg=status_bg,
            fg=status_fg,
            padx=10,
            pady=4,
            font=("Segoe UI", 8, "bold"),
        ).pack(side="left")
        tk.Label(
            status_row,
            text=f"Priority {ticket.priority}",
            bg=CARD,
            fg=MUTED,
            font=("Segoe UI", 9),
        ).pack(side="left", padx=(10, 0))

        overview = assignment.candidate_overview()
        self._options = ["AUTO - least loaded"]
        self._options.extend(
            f"{staff_id} - {name} ({workload} open)"
            for staff_id, name, workload in overview
        )
        self._choice = tk.StringVar(value=self._options[0])
        ttk.Combobox(
            body,
            textvariable=self._choice,
            values=self._options,
            state="readonly",
            width=42,
        ).pack(fill="x")

        tk.Label(
            body,
            text="AUTO uses the fewest-open assignment strategy (BR-8).",
            bg=CARD,
            fg=MUTED,
            font=("Segoe UI", 9),
        ).pack(anchor="w", pady=(5, 18))

        buttons = tk.Frame(body, bg=CARD)
        buttons.pack(fill="x")
        RoundedButton(
            buttons,
            "Assign",
            self._assign,
            bg=ACCENT,
            width=110,
            height=38,
        ).pack(side="right")
        _secondary_button(buttons, "Cancel", self.destroy).pack(
            side="right", padx=(0, 8)
        )

        center_on_parent(self, parent)
        self.grab_set()

    def _assign(self) -> None:
        selected = self._choice.get()
        staff_id = None
        if not selected.startswith("AUTO"):
            try:
                staff_id = int(selected.split(" - ", 1)[0])
            except ValueError:
                messagebox.showerror(
                    "Invalid staff", "Pick a staff member.", parent=self
                )
                return

        try:
            self._assignment.assign(self._ticket.id, staff_id)
        except HelpDeskError as exc:
            messagebox.showerror("Assignment rejected", str(exc), parent=self)
            return

        self._on_assigned()
        self.destroy()


class WorkloadsDialog(tk.Toplevel):
    """Read-only overview of open work per staff member."""

    def __init__(self, parent: tk.Misc, assignment: AssignmentService) -> None:
        super().__init__(parent)
        self.title("Staff workloads")
        self.transient(parent)
        self.resizable(False, False)
        self.configure(bg=BG)
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.bind("<Escape>", lambda _event: self.destroy())

        body = _card_body(self)
        _heading(
            body,
            "Staff workloads",
            "OPEN + IN_PROGRESS tickets per staff member (BR-8).",
        )

        overview = assignment.candidate_overview()
        tree_frame = tk.Frame(body, bg=CARD)
        tree_frame.pack(fill="both", expand=True)
        tree = ttk.Treeview(
            tree_frame,
            columns=("id", "name", "open"),
            show="headings",
            height=min(10, max(3, len(overview))),
        )
        for column, heading, width, anchor in (
            ("id", "ID", 60, "center"),
            ("name", "Staff member", 220, "w"),
            ("open", "Open", 80, "center"),
        ):
            tree.heading(column, text=heading)
            tree.column(column, width=width, anchor=anchor)
        tree.pack(side="left", fill="both", expand=True)
        scrollbar = ttk.Scrollbar(
            tree_frame,
            orient="vertical",
            command=tree.yview,
            style="Vertical.TScrollbar",
        )
        scrollbar.pack(side="right", fill="y")
        tree.configure(yscrollcommand=scrollbar.set)

        for staff_id, name, workload in overview:
            tree.insert("", "end", values=(staff_id, name, workload))

        _secondary_button(body, "Close", self.destroy).pack(
            anchor="e", pady=(14, 0)
        )
        center_on_parent(self, parent)
        self.grab_set()
