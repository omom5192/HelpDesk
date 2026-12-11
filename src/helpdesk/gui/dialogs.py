"""Initial functional Tkinter dialogs for HelpDesk (M1).

Plain ttk widgets and default styling only. Visual restyling belongs to M2
inside the marked ``_build_layout()`` methods.
"""

from collections.abc import Callable
import tkinter as tk
from tkinter import ttk
from typing import Any


class NewTicketDialog(tk.Toplevel):
    """Modal dialog for creating a new ticket."""

    def __init__(
        self,
        parent: tk.Misc,
        on_submit: Callable[[dict[str, Any]], bool],
    ) -> None:
        super().__init__(parent)
        self.title("New Ticket")
        self.transient(parent)
        self.grab_set()
        self.resizable(False, False)

        self._on_submit = on_submit
        self.title_var = tk.StringVar()
        self.category_var = tk.StringVar(value="TECHNICAL")
        self.priority_var = tk.StringVar(value="")
        self.deadline_var = tk.StringVar()
        self.component_var = tk.StringVar()
        self.account_var = tk.StringVar()
        self.asset_tag_var = tk.StringVar()
        self.location_var = tk.StringVar()

        self._build_layout()
        self._sync_category_fields()

    def _build_layout(self) -> None:  # M2 STYLE HOOK
        frame = ttk.Frame(self, padding=12)
        frame.grid(row=0, column=0, sticky="nsew")

        ttk.Label(frame, text="Title:").grid(row=0, column=0, sticky="w", pady=3)
        self._title_entry = ttk.Entry(frame, textvariable=self.title_var, width=40)
        self._title_entry.grid(row=0, column=1, sticky="ew", pady=3)

        ttk.Label(frame, text="Description:").grid(row=1, column=0, sticky="nw", pady=3)
        self._description_text = tk.Text(frame, width=40, height=4)
        self._description_text.grid(row=1, column=1, sticky="ew", pady=3)

        ttk.Label(frame, text="Category:").grid(row=2, column=0, sticky="w", pady=3)
        category_box = ttk.Combobox(
            frame,
            textvariable=self.category_var,
            values=("TECHNICAL", "ACCOUNT", "HARDWARE"),
            state="readonly",
            width=37,
        )
        category_box.grid(row=2, column=1, sticky="ew", pady=3)
        category_box.bind("<<ComboboxSelected>>", lambda _e: self._sync_category_fields())

        ttk.Label(frame, text="Priority (optional):").grid(
            row=3, column=0, sticky="w", pady=3
        )
        ttk.Combobox(
            frame,
            textvariable=self.priority_var,
            values=("", "LOW", "MEDIUM", "HIGH", "CRITICAL"),
            state="readonly",
            width=37,
        ).grid(row=3, column=1, sticky="ew", pady=3)

        ttk.Label(frame, text="Deadline (YYYY-MM-DD HH:MM):").grid(
            row=4, column=0, sticky="w", pady=3
        )
        ttk.Entry(frame, textvariable=self.deadline_var, width=40).grid(
            row=4, column=1, sticky="ew", pady=3
        )

        self._cat_frame = ttk.Frame(frame)
        self._cat_frame.grid(row=5, column=0, columnspan=2, sticky="ew", pady=4)

        self._tech_frame = ttk.Frame(self._cat_frame)
        ttk.Label(self._tech_frame, text="Component:").grid(row=0, column=0, sticky="w")
        ttk.Entry(self._tech_frame, textvariable=self.component_var, width=40).grid(
            row=0, column=1, sticky="ew", padx=(8, 0)
        )

        self._account_frame = ttk.Frame(self._cat_frame)
        ttk.Label(self._account_frame, text="Affected account:").grid(
            row=0, column=0, sticky="w"
        )
        ttk.Entry(self._account_frame, textvariable=self.account_var, width=36).grid(
            row=0, column=1, sticky="ew", padx=(8, 0)
        )

        self._hw_frame = ttk.Frame(self._cat_frame)
        ttk.Label(self._hw_frame, text="Asset tag:").grid(row=0, column=0, sticky="w", pady=2)
        ttk.Entry(self._hw_frame, textvariable=self.asset_tag_var, width=38).grid(
            row=0, column=1, sticky="ew", padx=(8, 0), pady=2
        )
        ttk.Label(self._hw_frame, text="Location:").grid(row=1, column=0, sticky="w", pady=2)
        ttk.Entry(self._hw_frame, textvariable=self.location_var, width=38).grid(
            row=1, column=1, sticky="ew", padx=(8, 0), pady=2
        )

        buttons = ttk.Frame(frame)
        buttons.grid(row=6, column=0, columnspan=2, sticky="e", pady=(10, 0))
        ttk.Button(buttons, text="Cancel", command=self.destroy).grid(
            row=0, column=0, padx=(0, 6)
        )
        ttk.Button(buttons, text="Create", command=self._submit).grid(row=0, column=1)

        self._title_entry.focus_set()

    def _sync_category_fields(self) -> None:
        for sub in (self._tech_frame, self._account_frame, self._hw_frame):
            sub.grid_forget()
        category = self.category_var.get().strip().upper()
        if category == "TECHNICAL":
            self._tech_frame.grid(row=0, column=0, sticky="ew")
        elif category == "ACCOUNT":
            self._account_frame.grid(row=0, column=0, sticky="ew")
        elif category == "HARDWARE":
            self._hw_frame.grid(row=0, column=0, sticky="ew")

    def _submit(self) -> None:
        category = self.category_var.get().strip().upper()
        payload: dict[str, Any] = {
            "title": self.title_var.get(),
            "description": self._description_text.get("1.0", "end-1c"),
            "category": category,
            "priority": self.priority_var.get().strip() or None,
            "deadline_raw": self.deadline_var.get(),
        }
        if category == "TECHNICAL":
            payload["component"] = self.component_var.get().strip()
        elif category == "ACCOUNT":
            payload["affected_account"] = self.account_var.get().strip()
        elif category == "HARDWARE":
            payload["asset_tag"] = self.asset_tag_var.get().strip()
            payload["location"] = self.location_var.get().strip()

        if self._on_submit(payload):
            self.destroy()


class AssignTicketDialog(tk.Toplevel):
    """Modal dialog for assigning a ticket to a staff member or AUTO."""

    def __init__(
        self,
        parent: tk.Misc,
        ticket_summary: str,
        candidates: list[tuple[int, str, int]],
        on_submit: Callable[[int | None], bool],
    ) -> None:
        super().__init__(parent)
        self.title("Assign Ticket")
        self.transient(parent)
        self.grab_set()
        self.resizable(False, False)

        self._ticket_summary = ticket_summary
        self._candidates = candidates
        self._on_submit = on_submit
        self.choice_var = tk.StringVar(value="AUTO")

        self._build_layout()

    def _build_layout(self) -> None:  # M2 STYLE HOOK
        frame = ttk.Frame(self, padding=12)
        frame.grid(row=0, column=0, sticky="nsew")

        ttk.Label(frame, text=self._ticket_summary).grid(
            row=0, column=0, sticky="w", pady=(0, 8)
        )

        ttk.Radiobutton(
            frame,
            text="AUTO (fewest open tickets)",
            variable=self.choice_var,
            value="AUTO",
        ).grid(row=1, column=0, sticky="w", pady=2)

        for idx, (staff_id, name, open_count) in enumerate(self._candidates, start=2):
            ttk.Radiobutton(
                frame,
                text=f"#{staff_id} {name} (open: {open_count})",
                variable=self.choice_var,
                value=str(staff_id),
            ).grid(row=idx, column=0, sticky="w", pady=2)

        buttons = ttk.Frame(frame)
        buttons.grid(row=len(self._candidates) + 2, column=0, sticky="e", pady=(10, 0))
        ttk.Button(buttons, text="Cancel", command=self.destroy).grid(
            row=0, column=0, padx=(0, 6)
        )
        ttk.Button(buttons, text="Assign", command=self._submit).grid(row=0, column=1)

    def _submit(self) -> None:
        raw = self.choice_var.get()
        staff_id = None if raw == "AUTO" else int(raw)
        if self._on_submit(staff_id):
            self.destroy()


class WorkloadsDialog(tk.Toplevel):
    """Read-only modal dialog showing open workloads per staff member."""

    def __init__(
        self,
        parent: tk.Misc,
        candidates: list[tuple[int, str, int]],
    ) -> None:
        super().__init__(parent)
        self.title("Staff Workloads")
        self.transient(parent)
        self.grab_set()
        self.resizable(False, False)

        self._candidates = candidates
        self._build_layout()

    def _build_layout(self) -> None:  # M2 STYLE HOOK
        frame = ttk.Frame(self, padding=12)
        frame.grid(row=0, column=0, sticky="nsew")

        tree = ttk.Treeview(
            frame,
            columns=("id", "name", "open"),
            show="headings",
            height=max(4, min(10, len(self._candidates) or 4)),
        )
        tree.heading("id", text="ID")
        tree.heading("name", text="Staff")
        tree.heading("open", text="Open Tickets")
        tree.column("id", width=50, anchor="center")
        tree.column("name", width=180, anchor="w")
        tree.column("open", width=100, anchor="center")

        for staff_id, name, open_count in self._candidates:
            tree.insert("", "end", values=(staff_id, name, open_count))

        tree.grid(row=0, column=0, sticky="nsew")
        ttk.Button(frame, text="Close", command=self.destroy).grid(
            row=1, column=0, sticky="e", pady=(10, 0)
        )
