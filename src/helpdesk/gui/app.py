"""Tkinter desktop interface for HelpDesk.

The GUI is a thin presentation layer: it calls TicketService and
AssignmentService exactly like the console menu does, and never touches SQL,
validators or state transitions directly.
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
    ticket_row_values,
)
from helpdesk.gui.observer import GuiNotificationObserver
from helpdesk.gui.theme import (
    ACCENT,
    BG,
    BORDER,
    CARD,
    HEADER,
    HEADER_MUTED,
    MUTED,
    PRIORITY_TAGS,
    STATUS_COLORS,
    SUCCESS,
    TEXT,
    WARNING,
    RoundedButton,
    RoundedCard,
)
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


class HelpDeskApp(tk.Tk):
    """Main window: ticket table, detail panel and lifecycle actions."""

    def __init__(
        self,
        services: ApplicationServices | None = None,
        db_path: str = "helpdesk.db",
    ) -> None:
        super().__init__()
        self._services = services or build_services(
            db_path, console_notifications=False
        )
        self._tickets = self._services.ticket_service
        self._assignment = self._services.assignment_service

        self._all_tickets: list[Ticket] = []
        self._tickets_by_id: dict[int, Ticket] = {}
        self._staff_names: dict[int, str] = {}
        self._selected_id: int | None = None

        self.title("HelpDesk")
        self.geometry("1180x720")
        self.minsize(980, 600)
        self.configure(bg=BG)
        self.protocol("WM_DELETE_WINDOW", self.destroy)

        self._configure_styles()
        self._build_ui()

        self._gui_observer = GuiNotificationObserver(self._on_event)
        self._services.publisher.subscribe(
            UrgentNotificationDecorator(self._gui_observer)
        )

        self.refresh()

    # ------------------------------------------------------------------ UI
    def _configure_styles(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        style.configure(".", font=("Segoe UI", 9))
        style.configure(
            "Treeview",
            background=CARD,
            fieldbackground=CARD,
            foreground=TEXT,
            rowheight=32,
            font=("Segoe UI", 9),
            borderwidth=0,
            relief="flat",
        )
        style.configure(
            "Treeview.Heading",
            background="#1e293b",
            foreground="white",
            font=("Segoe UI", 9, "bold"),
            padding=(8, 8),
            relief="flat",
        )
        style.map(
            "Treeview.Heading",
            background=[("active", "#334155")],
        )
        style.map(
            "Treeview",
            background=[("selected", "#dbeafe")],
            foreground=[("selected", TEXT)],
        )
        style.configure(
            "TCombobox",
            padding=5,
            fieldbackground="#f8fafc",
            background=CARD,
            foreground=TEXT,
            bordercolor=BORDER,
            lightcolor=BORDER,
            darkcolor=BORDER,
            arrowcolor=MUTED,
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", "#f8fafc")],
            foreground=[("readonly", TEXT)],
            selectbackground=[("readonly", "#f8fafc")],
            selectforeground=[("readonly", TEXT)],
        )
        style.configure(
            "Vertical.TScrollbar",
            background="#cbd5e1",
            troughcolor=CARD,
            borderwidth=0,
            arrowsize=14,
        )
        style.configure(
            "Horizontal.TScrollbar",
            background="#cbd5e1",
            troughcolor=CARD,
            borderwidth=0,
            arrowsize=14,
        )

    def _build_ui(self) -> None:
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)

        header = tk.Frame(self, bg=HEADER, height=96)
        header.grid(row=0, column=0, sticky="ew")
        header.grid_propagate(False)
        header.columnconfigure(0, weight=1)

        brand_block = tk.Frame(header, bg=HEADER)
        brand_block.grid(row=0, column=0, sticky="w", padx=26, pady=(18, 0))
        brand = tk.Frame(brand_block, bg=HEADER)
        brand.pack(anchor="w")
        tk.Frame(brand, bg=ACCENT, width=4, height=28).pack(
            side="left", padx=(0, 10)
        )
        tk.Label(
            brand,
            text="HelpDesk",
            bg=HEADER,
            fg="white",
            font=("Segoe UI", 22, "bold"),
        ).pack(side="left")
        tk.Label(
            brand_block,
            text="Ticket Management System",
            bg=HEADER,
            fg=HEADER_MUTED,
            font=("Segoe UI", 9),
        ).pack(anchor="w", pady=(3, 0))

        summary = tk.Frame(header, bg=HEADER)
        summary.grid(row=0, column=1, sticky="e", padx=26, pady=(22, 0))
        self._summary_var = tk.StringVar()
        tk.Label(
            summary,
            textvariable=self._summary_var,
            bg="#1e293b",
            fg="#e2e8f0",
            padx=14,
            pady=7,
            font=("Segoe UI", 9),
        ).pack(anchor="e")
        tk.Label(
            summary,
            text="OPEN + IN PROGRESS",
            bg=HEADER,
            fg="#64748b",
            font=("Segoe UI", 8, "bold"),
        ).pack(anchor="e", pady=(5, 0))
        tk.Frame(header, bg=ACCENT, height=3).place(
            relx=0, rely=1, relwidth=1, anchor="sw"
        )

        toolbar = tk.Frame(self, bg=BG)
        toolbar.grid(row=1, column=0, sticky="ew", padx=26, pady=(14, 10))

        RoundedButton(
            toolbar,
            "+  New ticket",
            self.open_new_ticket,
            bg=ACCENT,
            width=132,
            height=38,
        ).pack(side="left")
        for label, command, width in (
            ("Assign", self.open_assign, 82),
            ("Workloads", self.open_workloads, 100),
            ("Refresh", self.refresh, 82),
        ):
            RoundedButton(
                toolbar,
                label,
                command,
                bg="#e2e8f0",
                fg=TEXT,
                hover="#cbd5e1",
                width=width,
                height=38,
            ).pack(side="left", padx=(8, 0))

        ordering = tk.Frame(toolbar, bg=BG)
        ordering.pack(side="right")
        tk.Label(
            ordering, text="Order by", bg=BG, fg=MUTED, font=("Segoe UI", 9)
        ).pack(side="left", padx=(0, 7))
        self._ordering_var = tk.StringVar(value="Priority")
        combo = ttk.Combobox(
            ordering,
            textvariable=self._ordering_var,
            values=["Priority", "Deadline"],
            state="readonly",
            width=12,
        )
        combo.pack(side="left")
        combo.bind("<<ComboboxSelected>>", self._on_ordering_changed)

        main = tk.Frame(self, bg=BG)
        main.grid(row=2, column=0, sticky="nsew", padx=26, pady=(0, 12))
        main.columnconfigure(0, weight=3, minsize=520)
        main.columnconfigure(1, weight=2, minsize=330)
        main.rowconfigure(0, weight=1)

        table_card = RoundedCard(main, width=720, height=520, padding=14)
        table_card.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        table_inner = table_card.inner

        search_row = tk.Frame(table_inner, bg=CARD)
        search_row.pack(fill="x", pady=(0, 10))
        tk.Label(
            search_row,
            text="Tickets",
            bg=CARD,
            fg=TEXT,
            font=("Segoe UI", 12, "bold"),
        ).pack(side="left")
        search_wrap = tk.Frame(
            search_row,
            bg="#f8fafc",
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=ACCENT,
        )
        search_wrap.pack(side="right")
        tk.Label(
            search_wrap,
            text="Search",
            bg="#f8fafc",
            fg=MUTED,
            font=("Segoe UI", 9),
        ).pack(side="left", padx=(8, 2))
        self._search_var = tk.StringVar()
        search = tk.Entry(
            search_wrap,
            textvariable=self._search_var,
            width=24,
            relief="flat",
            bd=0,
            bg="#f8fafc",
            fg=TEXT,
            insertbackground=TEXT,
            font=("Segoe UI", 9),
            highlightthickness=0,
        )
        search.pack(side="left", padx=(2, 8), pady=6)
        self._search_var.trace_add("write", lambda *_: self._apply_filter())

        tree_wrap = tk.Frame(table_inner, bg=CARD)
        tree_wrap.pack(fill="both", expand=True)
        tree_area = tk.Frame(tree_wrap, bg=CARD)
        tree_area.pack(side="left", fill="both", expand=True)
        columns = (
            "id",
            "status",
            "priority",
            "category",
            "deadline",
            "assigned",
            "title",
        )
        headings = {
            "id": ("ID", 58, "center"),
            "status": ("Status", 84, "w"),
            "priority": ("Priority", 72, "w"),
            "category": ("Category", 78, "w"),
            "deadline": ("Deadline", 104, "w"),
            "assigned": ("Assigned", 88, "w"),
            "title": ("Title", 190, "w"),
        }
        self._tree = ttk.Treeview(
            tree_area,
            columns=columns,
            show="headings",
            selectmode="browse",
        )
        for column in columns:
            heading, width, anchor = headings[column]
            self._tree.heading(column, text=heading)
            self._tree.column(
                column,
                width=width,
                minwidth=40,
                anchor=anchor,
                stretch=column == "title",
            )
        for priority, (background, foreground) in PRIORITY_TAGS.items():
            self._tree.tag_configure(
                priority, background=background, foreground=foreground
            )
        tree_area.rowconfigure(0, weight=1)
        tree_area.columnconfigure(0, weight=1)
        self._tree.grid(row=0, column=0, sticky="nsew")
        tree_scroll_x = ttk.Scrollbar(
            tree_area,
            orient="horizontal",
            command=self._tree.xview,
            style="Horizontal.TScrollbar",
        )
        tree_scroll_x.grid(row=1, column=0, sticky="ew")

        def _sync_hscroll(_event=None) -> None:
            total = sum(
                int(self._tree.column(column, "width")) for column in columns
            )
            if total > self._tree.winfo_width():
                tree_scroll_x.grid()
            else:
                tree_scroll_x.grid_remove()

        self._tree.bind("<Configure>", _sync_hscroll, add="+")
        tree_scroll = ttk.Scrollbar(
            tree_wrap,
            orient="vertical",
            command=self._tree.yview,
            style="Vertical.TScrollbar",
        )
        tree_scroll.pack(side="right", fill="y")
        self._tree.configure(
            yscrollcommand=tree_scroll.set,
            xscrollcommand=tree_scroll_x.set,
        )
        self._tree.bind("<<TreeviewSelect>>", self._on_select)
        self._empty_label = tk.Label(
            tree_wrap,
            text="",
            bg=CARD,
            fg=MUTED,
            font=("Segoe UI", 10),
            justify="center",
        )

        detail_card = RoundedCard(main, width=360, height=520, padding=16)
        detail_card.grid(row=0, column=1, sticky="nsew")
        detail_inner = detail_card.inner

        detail_header = tk.Frame(detail_inner, bg=CARD)
        detail_header.pack(fill="x")
        self._detail_title_var = tk.StringVar(value="Select a ticket")
        tk.Label(
            detail_header,
            textvariable=self._detail_title_var,
            bg=CARD,
            fg=TEXT,
            font=("Segoe UI", 13, "bold"),
            justify="left",
            anchor="w",
            wraplength=250,
        ).pack(side="left", fill="x", expand=True)
        self._status_chip = tk.Label(
            detail_header,
            text="—",
            bg="#e5e7eb",
            fg="#374151",
            font=("Segoe UI", 8, "bold"),
            padx=10,
            pady=4,
        )
        self._status_chip.pack(side="right", anchor="n")
        self._detail_id_var = tk.StringVar(value="HD-—")
        tk.Label(
            detail_inner,
            textvariable=self._detail_id_var,
            bg=CARD,
            fg=MUTED,
            font=("Segoe UI", 9),
        ).pack(anchor="w", pady=(2, 8))

        self._detail_vars: dict[str, tk.StringVar] = {}
        details_grid = tk.Frame(detail_inner, bg=CARD)
        details_grid.pack(fill="x")
        details_grid.columnconfigure(1, weight=1)
        details_grid.columnconfigure(3, weight=1)

        meta_rows = (
            (("category", "Category"), ("priority", "Priority")),
            (("deadline", "Deadline"), ("assigned", "Assigned")),
            (("created", "Created"), ("closed", "Closed")),
        )
        for row, pair in enumerate(meta_rows):
            for index, (key, label) in enumerate(pair):
                label_column = index * 2
                value_column = label_column + 1
                tk.Label(
                    details_grid,
                    text=label,
                    bg=CARD,
                    fg=MUTED,
                    font=("Segoe UI", 8),
                ).grid(
                    row=row,
                    column=label_column,
                    sticky="nw",
                    padx=(0, 4),
                    pady=1,
                )
                var = tk.StringVar(value="-")
                self._detail_vars[key] = var
                tk.Label(
                    details_grid,
                    textvariable=var,
                    bg=CARD,
                    fg=TEXT,
                    font=("Segoe UI", 9),
                    wraplength=82,
                    justify="left",
                    anchor="w",
                ).grid(
                    row=row,
                    column=value_column,
                    sticky="nw",
                    padx=(0, 10),
                    pady=1,
                )

        for row, (key, label) in enumerate(
            (("category_detail", "Details"), ("resolution", "Resolution")),
            start=len(meta_rows),
        ):
            tk.Label(
                details_grid,
                text=label,
                bg=CARD,
                fg=MUTED,
                font=("Segoe UI", 8),
            ).grid(row=row, column=0, sticky="nw", padx=(0, 4), pady=1)
            var = tk.StringVar(value="-")
            self._detail_vars[key] = var
            tk.Label(
                details_grid,
                textvariable=var,
                bg=CARD,
                fg=TEXT,
                font=("Segoe UI", 9),
                wraplength=230,
                justify="left",
                anchor="w",
            ).grid(
                row=row,
                column=1,
                columnspan=3,
                sticky="nw",
                padx=(0, 0),
                pady=1,
            )

        tk.Label(
            detail_inner,
            text="Description",
            bg=CARD,
            fg=MUTED,
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor="w", pady=(8, 4))
        self._detail_description = tk.Text(
            detail_inner,
            height=3,
            width=30,
            wrap="word",
            relief="flat",
            borderwidth=0,
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=ACCENT,
            background="#f8fafc",
            foreground=TEXT,
            font=("Segoe UI", 9),
            padx=8,
            pady=8,
        )
        self._detail_description.pack(fill="both", expand=True)
        self._detail_description.configure(state="disabled")

        actions = tk.Frame(detail_inner, bg=CARD)
        actions.pack(fill="x", pady=(8, 0))
        action_rows = (
            (("Start", "start", ACCENT), ("Resolve", "resolve", SUCCESS)),
            (("Close", "close", "#475569"), ("Reopen", "reopen", WARNING)),
        )
        for row_actions in action_rows:
            row_frame = tk.Frame(actions, bg=CARD)
            row_frame.pack(anchor="w", pady=(0, 4))
            for label, action, color in row_actions:
                RoundedButton(
                    row_frame,
                    label,
                    lambda value=action: self._transition(value),
                    bg=color,
                    width=104,
                    height=30,
                    radius=9,
                ).pack(side="left", padx=(0, 6))

        status_bar = tk.Frame(self, bg=HEADER, height=34)
        status_bar.grid(row=3, column=0, sticky="ew")
        status_bar.grid_propagate(False)
        tk.Label(
            status_bar,
            text="●",
            bg=HEADER,
            fg="#22c55e",
            font=("Segoe UI", 9),
        ).pack(side="left", padx=(26, 7))
        self._status_var = tk.StringVar(value="Ready.")
        tk.Label(
            status_bar,
            textvariable=self._status_var,
            bg=HEADER,
            fg="#cbd5e1",
            font=("Segoe UI", 9),
        ).pack(side="left")
        tk.Label(
            status_bar,
            text="Python  ·  SQLite  ·  Tkinter",
            bg=HEADER,
            fg="#64748b",
            font=("Segoe UI", 8),
        ).pack(side="right", padx=26)

    # ------------------------------------------------------------- refresh
    def refresh(self, select_id: int | None = None) -> None:
        if select_id is None:
            select_id = self._selected_id
        self._all_tickets = self._tickets.list_tickets()
        self._tickets_by_id = {
            ticket.id: ticket for ticket in self._all_tickets if ticket.id is not None
        }
        self._staff_names = {
            staff_id: name
            for staff_id, name, _workload in self._assignment.candidate_overview()
        }
        self._apply_filter(select_id)

    def _apply_filter(self, select_id: int | None = None) -> None:
        if select_id is None:
            select_id = self._selected_id
        visible = filter_tickets(
            self._all_tickets,
            self._search_var.get(),
            self._staff_names,
        )
        children = self._tree.get_children()
        if children:
            self._tree.delete(*children)
        for ticket in visible:
            self._tree.insert(
                "",
                "end",
                iid=str(ticket.id),
                values=ticket_row_values(ticket, self._staff_names),
                tags=(ticket.priority,),
            )

        if select_id is not None and str(select_id) in self._tree.get_children():
            self._tree.selection_set(str(select_id))
            self._tree.focus(str(select_id))
        elif select_id is not None:
            self._selected_id = None
            self._clear_details()

        if visible:
            self._empty_label.place_forget()
        else:
            message = (
                "No tickets match your search."
                if self._search_var.get().strip()
                else "No tickets yet. Create your first ticket with + New ticket."
            )
            self._empty_label.configure(text=message)
            self._empty_label.place(relx=0.5, rely=0.45, anchor="center")

        self._update_summary()

    def _update_summary(self) -> None:
        open_count = sum(1 for t in self._all_tickets if t.status_code == "OPEN")
        in_progress = sum(
            1 for t in self._all_tickets if t.status_code == "IN_PROGRESS"
        )
        self._summary_var.set(
            f"{len(self._all_tickets)} tickets  ·  {open_count} open  ·  "
            f"{in_progress} in progress"
        )

    # ------------------------------------------------------------ selection
    def _on_select(self, _event=None) -> None:
        selection = self._tree.selection()
        if not selection:
            self._selected_id = None
            self._clear_details()
            return
        self._selected_id = int(selection[0])
        ticket = self._tickets_by_id.get(self._selected_id)
        if ticket is not None:
            self._show_ticket(ticket)

    def _show_ticket(self, ticket: Ticket) -> None:
        self._detail_title_var.set(ticket.title)
        self._detail_id_var.set(format_ticket_code(ticket.id))
        status_bg, status_fg = STATUS_COLORS.get(
            ticket.status_code, ("#e5e7eb", "#374151")
        )
        self._status_chip.configure(
            text=ticket.status_display,
            bg=status_bg,
            fg=status_fg,
        )

        values = {
            "category": ticket.category,
            "priority": ticket.priority,
            "deadline": format_datetime(ticket.deadline),
            "assigned": assigned_label(ticket, self._staff_names),
            "category_detail": category_detail(ticket),
            "created": format_datetime(ticket.created_at),
            "closed": format_datetime(ticket.closed_at),
            "resolution": ticket.resolution_note or "-",
        }
        for key, value in values.items():
            self._detail_vars[key].set(value)
        self._detail_description.configure(state="normal")
        self._detail_description.delete("1.0", "end")
        self._detail_description.insert("1.0", ticket.description)
        self._detail_description.configure(state="disabled")

    def _clear_details(self) -> None:
        self._detail_title_var.set("Select a ticket")
        self._detail_id_var.set("HD-—")
        self._status_chip.configure(
            text="—",
            bg="#e5e7eb",
            fg="#374151",
        )
        for var in self._detail_vars.values():
            var.set("-")
        self._detail_description.configure(state="normal")
        self._detail_description.delete("1.0", "end")
        self._detail_description.configure(state="disabled")

    def _require_ticket(self) -> Ticket | None:
        if self._selected_id is None:
            messagebox.showinfo(
                "No ticket selected",
                "Select a ticket in the table first.",
                parent=self,
            )
            return None
        ticket = self._tickets_by_id.get(self._selected_id)
        if ticket is None:
            self.refresh()
            messagebox.showinfo(
                "Ticket not found",
                "The selected ticket is no longer available.",
                parent=self,
            )
            return None
        return ticket

    # -------------------------------------------------------------- actions
    def open_new_ticket(self) -> None:
        dialog = NewTicketDialog(self, self._tickets, self._after_create)
        self.wait_window(dialog)

    def _after_create(self, ticket: Ticket) -> None:
        self.refresh(select_id=ticket.id)
        self._status_var.set(f"Created {format_ticket_code(ticket.id)}.")

    def open_assign(self) -> None:
        ticket = self._require_ticket()
        if ticket is None:
            return
        try:
            self._assignment.ensure_assignable(ticket.id)
        except HelpDeskError as exc:
            messagebox.showerror("Cannot assign ticket", str(exc), parent=self)
            return
        dialog = AssignTicketDialog(
            self, self._assignment, ticket, self._after_assignment
        )
        self.wait_window(dialog)

    def _after_assignment(self) -> None:
        self.refresh(select_id=self._selected_id)
        self._status_var.set("Assignment updated.")

    def open_workloads(self) -> None:
        dialog = WorkloadsDialog(self, self._assignment)
        self.wait_window(dialog)

    def _transition(self, action: str) -> None:
        ticket = self._require_ticket()
        if ticket is None:
            return

        note = ""
        if action == "resolve":
            note = simpledialog.askstring(
                "Resolve ticket",
                "Resolution note (min 3 characters):",
                parent=self,
            )
            if note is None:
                return

        try:
            self._tickets.transition(ticket.id, action, note=note)
        except HelpDeskError as exc:
            messagebox.showerror("Transition rejected", str(exc), parent=self)
            return

        self.refresh(select_id=ticket.id)
        self._status_var.set(
            f"{format_ticket_code(ticket.id)}: "
            f"{action.replace('_', ' ').title()}."
        )

    def _on_ordering_changed(self, _event=None) -> None:
        label = self._ordering_var.get()
        strategy = (
            PriorityOrderingStrategy()
            if label == "Priority"
            else DeadlineOrderingStrategy()
        )
        self._tickets.set_ordering_strategy(strategy)
        self.refresh()
        self._status_var.set(f"Ordering: {label}.")

    def _on_event(self, event: TicketEvent) -> None:
        try:
            self._status_var.set(event.message)
        except tk.TclError:
            pass


def main(db_path: str = "helpdesk.db") -> None:
    """Start the desktop GUI (kept separate from the console entry point)."""
    services = build_services(db_path, console_notifications=False)
    app = HelpDeskApp(services)
    app.mainloop()


if __name__ == "__main__":
    main()
