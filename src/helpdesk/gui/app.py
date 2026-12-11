"""Tkinter main window foundation for HelpDesk (M1).

Consumes ApplicationServices from main.py (the same services as the CLI).
Business rules stay in the service/domain layer; visual restyling belongs
to M2 inside the marked ``# M2 STYLE HOOK`` methods.
"""

import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

from helpdesk.gui.dialogs import (
    AssignTicketDialog,
    NewTicketDialog,
    WorkloadsDialog,
)
from helpdesk.gui.formatting import (
    assigned_label,
    category_detail,
    filter_tickets,
    format_datetime,
    format_ticket_code,
    parse_deadline,
    ticket_row_values,
)
from helpdesk.gui.observer import GuiNotificationObserver
from helpdesk.main import ApplicationServices, build_services
from helpdesk.models.exceptions import HelpDeskError
from helpdesk.models.ticket import Ticket
from helpdesk.patterns.decorator.notification_decorators import (
    UrgentNotificationDecorator,
)
from helpdesk.patterns.observer.events import TicketEvent
from helpdesk.patterns.strategy.ordering_strategies import (
    DeadlineOrderingStrategy,
    PriorityOrderingStrategy,
)

_COLUMNS = ("id", "status", "priority", "category", "deadline", "assigned", "title")


class HelpDeskApp(tk.Tk):
    """Main Tkinter window wired to TicketService and AssignmentService."""

    def __init__(
        self,
        services: ApplicationServices | None = None,
        db_path: str = "helpdesk.db",
    ) -> None:
        super().__init__()
        self.title("HelpDesk - Ticket Management System")
        self.geometry("1040x620")
        self.minsize(820, 480)

        self._services = services or build_services(
            db_path, console_notifications=False
        )
        self._ticket_service = self._services.ticket_service
        self._assignment_service = self._services.assignment_service

        self.selected_id: int | None = None
        self._all_tickets: list[Ticket] = []
        self._visible_tickets: list[Ticket] = []
        self._tickets_by_id: dict[int, Ticket] = {}
        self._staff_names: dict[int, str] = {}

        self.search_var = tk.StringVar()
        self.ordering_var = tk.StringVar(value="Priority")
        self.status_var = tk.StringVar(value="Ready.")
        self.empty_message_var = tk.StringVar(value="")

        # Subscribe via UrgentNotificationDecorator so [URGENT] is preserved
        # in event.message for the status bar.
        self._services.publisher.subscribe(
            UrgentNotificationDecorator(
                GuiNotificationObserver(self._on_notification)
            )
        )

        self._build_header()
        self._build_toolbar()

        body = ttk.Frame(self, padding=(10, 6))
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=3)
        body.columnconfigure(1, weight=2)
        body.rowconfigure(0, weight=1)

        self._build_table(body)
        self._build_detail_panel(body)
        self._build_status_bar()

        self.search_var.trace_add("write", lambda *_args: self._apply_filter())
        self.refresh()

    # ---- Layout hooks (M2 restyles inside these methods) ----------------
    def _build_header(self) -> None:  # M2 STYLE HOOK
        header = ttk.Frame(self, padding=(10, 8, 10, 4))
        header.pack(fill="x")
        ttk.Label(
            header,
            text="HelpDesk - Ticket Management System",
            font=("Segoe UI", 13, "bold"),
        ).pack(side="left")

    def _build_toolbar(self) -> None:  # M2 STYLE HOOK
        bar = ttk.Frame(self, padding=(10, 4))
        bar.pack(fill="x")

        ttk.Button(bar, text="New Ticket", command=self.open_new_ticket).pack(
            side="left", padx=(0, 6)
        )
        ttk.Button(bar, text="Assign", command=self.open_assign).pack(
            side="left", padx=(0, 6)
        )
        ttk.Button(bar, text="Workloads", command=self.open_workloads).pack(
            side="left", padx=(0, 12)
        )

        ttk.Label(bar, text="Order:").pack(side="left")
        order_box = ttk.Combobox(
            bar,
            textvariable=self.ordering_var,
            values=("Priority", "Deadline"),
            state="readonly",
            width=10,
        )
        order_box.pack(side="left", padx=(4, 12))
        order_box.bind("<<ComboboxSelected>>", lambda _e: self._on_ordering_changed())

        ttk.Label(bar, text="Search:").pack(side="left")
        ttk.Entry(bar, textvariable=self.search_var, width=26).pack(
            side="left", padx=(4, 4)
        )
        ttk.Button(bar, text="Clear", command=self._clear_search).pack(side="left")

    def _build_table(self, parent: tk.Misc) -> None:  # M2 STYLE HOOK
        container = ttk.Frame(parent)
        container.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        container.rowconfigure(0, weight=1)
        container.columnconfigure(0, weight=1)

        self.tree = ttk.Treeview(
            container,
            columns=_COLUMNS,
            show="headings",
            selectmode="browse",
        )
        headings = {
            "id": ("ID", 75, "center"),
            "status": ("Status", 95, "center"),
            "priority": ("Priority", 80, "center"),
            "category": ("Category", 90, "center"),
            "deadline": ("Deadline", 120, "center"),
            "assigned": ("Assigned", 100, "w"),
            "title": ("Title", 200, "w"),
        }
        for col, (label, width, anchor) in headings.items():
            self.tree.heading(col, text=label)
            self.tree.column(col, width=width, anchor=anchor)

        scroll = ttk.Scrollbar(container, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")

        self._empty_label = ttk.Label(container, textvariable=self.empty_message_var)
        self._empty_label.grid(row=1, column=0, sticky="w", pady=(4, 0))

        self.tree.bind("<<TreeviewSelect>>", self._on_select)

    def _build_detail_panel(self, parent: tk.Misc) -> None:  # M2 STYLE HOOK
        panel = ttk.LabelFrame(parent, text="Ticket Details", padding=10)
        panel.grid(row=0, column=1, sticky="nsew")
        panel.rowconfigure(0, weight=1)
        panel.columnconfigure(0, weight=1)

        self._detail_text = tk.Text(panel, wrap="word", state="disabled", width=36)
        self._detail_text.grid(row=0, column=0, sticky="nsew")

        actions = ttk.Frame(panel, padding=(0, 8, 0, 0))
        actions.grid(row=1, column=0, sticky="ew")
        ttk.Button(
            actions,
            text="Start Progress",
            command=lambda: self._transition("IN_PROGRESS"),
        ).grid(row=0, column=0, padx=(0, 4), pady=2, sticky="ew")
        ttk.Button(
            actions,
            text="Resolve",
            command=lambda: self._transition("RESOLVED"),
        ).grid(row=0, column=1, padx=(0, 4), pady=2, sticky="ew")
        ttk.Button(
            actions,
            text="Close",
            command=lambda: self._transition("CLOSED"),
        ).grid(row=1, column=0, padx=(0, 4), pady=2, sticky="ew")
        ttk.Button(
            actions,
            text="Reopen",
            command=lambda: self._transition("REOPEN"),
        ).grid(row=1, column=1, padx=(0, 4), pady=2, sticky="ew")

    def _build_status_bar(self) -> None:  # M2 STYLE HOOK
        bar = ttk.Frame(self, padding=(10, 4))
        bar.pack(fill="x", side="bottom")
        ttk.Label(bar, textvariable=self.status_var, anchor="w").pack(fill="x")

    # ---- Data & selection flow -----------------------------------------
    def refresh(self) -> None:
        """Reload tickets and staff names from the services."""
        self._all_tickets = self._ticket_service.list_tickets()
        self._staff_names = {
            staff_id: name
            for staff_id, name, _load in self._assignment_service.candidate_overview()
        }
        self._tickets_by_id = {
            t.id: t for t in self._all_tickets if t.id is not None
        }
        self._apply_filter()

    def _apply_filter(self) -> None:
        query = self.search_var.get()
        self._visible_tickets = filter_tickets(
            self._all_tickets, query, self._staff_names
        )

        for item in self.tree.get_children():
            self.tree.delete(item)

        for ticket in self._visible_tickets:
            iid = str(ticket.id)
            self.tree.insert(
                "",
                "end",
                iid=iid,
                values=ticket_row_values(ticket, self._staff_names),
            )

        if not self._all_tickets:
            self.empty_message_var.set("No tickets yet.")
        elif not self._visible_tickets:
            self.empty_message_var.set("No matching tickets.")
        else:
            self.empty_message_var.set("")

        if self.selected_id is not None and self.tree.exists(str(self.selected_id)):
            iid = str(self.selected_id)
            self.tree.selection_set(iid)
            self.tree.focus(iid)
            self.tree.see(iid)
            self._render_detail(self._tickets_by_id.get(self.selected_id))
        else:
            self.selected_id = None
            self._render_detail(None)

    def _clear_search(self) -> None:
        self.search_var.set("")

    def _on_select(self, _event=None) -> None:
        selected = self.tree.selection()
        if not selected:
            self.selected_id = None
            self._render_detail(None)
            return
        self.selected_id = int(selected[0])
        self._render_detail(self._tickets_by_id.get(self.selected_id))

    def _render_detail(self, ticket: Ticket | None) -> None:
        self._detail_text.configure(state="normal")
        self._detail_text.delete("1.0", "end")
        if ticket is None:
            msg = (
                "No tickets yet. Click 'New Ticket' to create one."
                if not self._all_tickets
                else (
                    "No matching tickets for the current search."
                    if not self._visible_tickets
                    else "Select a ticket from the table."
                )
            )
            self._detail_text.insert("1.0", msg)
        else:
            lines = [
                f"ID: {format_ticket_code(ticket.id)}",
                f"Title: {ticket.title}",
                f"Status: {ticket.status_code}",
                f"Priority: {ticket.priority}",
                f"Category: {ticket.category}",
                f"Details: {category_detail(ticket)}",
                f"Assigned: {assigned_label(ticket, self._staff_names)}",
                f"Deadline: {format_datetime(ticket.deadline)}",
                f"Created: {format_datetime(ticket.created_at)}",
                f"Updated: {format_datetime(ticket.updated_at)}",
                f"Closed: {format_datetime(ticket.closed_at)}",
                f"Resolution note: {ticket.resolution_note or '-'}",
                "",
                "Description:",
                ticket.description,
            ]
            self._detail_text.insert("1.0", "\n".join(lines))
        self._detail_text.configure(state="disabled")

    # ---- Actions --------------------------------------------------------
    def _on_notification(self, event: TicketEvent) -> None:
        # Must use event.message (not event.description) so [URGENT] is kept.
        self.status_var.set(event.message)

    def _on_ordering_changed(self) -> None:
        choice = self.ordering_var.get()
        strategy = (
            DeadlineOrderingStrategy()
            if choice == "Deadline"
            else PriorityOrderingStrategy()
        )
        self._ticket_service.set_ordering_strategy(strategy)
        self.refresh()
        self.status_var.set(f"Ordering switched to {choice}.")

    def open_new_ticket(self) -> None:
        dialog: NewTicketDialog | None = None

        def handle_create(payload: dict) -> bool:
            try:
                deadline = parse_deadline(payload.get("deadline_raw", ""))
                extra = {
                    k: v
                    for k, v in payload.items()
                    if k
                    in (
                        "component",
                        "affected_account",
                        "asset_tag",
                        "location",
                    )
                }
                ticket = self._ticket_service.create_ticket(
                    title=payload["title"],
                    description=payload["description"],
                    category=payload["category"],
                    priority=payload["priority"],
                    deadline=deadline,
                    **extra,
                )
            except (HelpDeskError, ValueError) as exc:
                self.status_var.set(f"Error: {exc}")
                messagebox.showerror("Cannot create ticket", str(exc), parent=dialog)
                return False

            self.selected_id = ticket.id
            self.refresh()
            return True

        dialog = NewTicketDialog(self, handle_create)
        self.wait_window(dialog)

    def open_assign(self) -> None:
        if self.selected_id is None:
            messagebox.showinfo("Assign Ticket", "Select a ticket first.", parent=self)
            return

        ticket_id = self.selected_id
        try:
            ticket = self._assignment_service.ensure_assignable(ticket_id)
        except (HelpDeskError, ValueError) as exc:
            self.status_var.set(f"Error: {exc}")
            messagebox.showerror("Cannot assign ticket", str(exc), parent=self)
            return

        candidates = self._assignment_service.candidate_overview()
        summary = f"{format_ticket_code(ticket.id)}: {ticket.title} [{ticket.status_code}]"
        dialog: AssignTicketDialog | None = None

        def handle_assign(staff_id: int | None) -> bool:
            try:
                self._assignment_service.assign(ticket_id, staff_id)
            except (HelpDeskError, ValueError) as exc:
                self.status_var.set(f"Error: {exc}")
                messagebox.showerror("Cannot assign ticket", str(exc), parent=dialog)
                return False

            self.selected_id = ticket_id
            self.refresh()
            return True

        dialog = AssignTicketDialog(self, summary, candidates, handle_assign)
        self.wait_window(dialog)

    def open_workloads(self) -> None:
        candidates = self._assignment_service.candidate_overview()
        dialog = WorkloadsDialog(self, candidates)
        self.wait_window(dialog)

    def _transition(self, action: str) -> None:
        if self.selected_id is None:
            messagebox.showinfo("Transition", "Select a ticket first.", parent=self)
            return

        note = ""
        if action.upper() == "RESOLVED":
            prompt_result = simpledialog.askstring(
                "Resolve Ticket",
                "Resolution note (min 3 chars):",
                parent=self,
            )
            if prompt_result is None:
                return
            note = prompt_result

        ticket_id = self.selected_id
        try:
            self._ticket_service.transition(ticket_id, action, note=note)
        except (HelpDeskError, ValueError) as exc:
            self.status_var.set(f"Error: {exc}")
            messagebox.showerror("Transition rejected", str(exc), parent=self)
            return

        self.selected_id = ticket_id
        self.refresh()


def main(db_path: str = "helpdesk.db") -> None:
    app = HelpDeskApp(db_path=db_path)
    app.mainloop()


if __name__ == "__main__":
    main()
