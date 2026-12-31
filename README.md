# HelpDesk - ticket management system

This is the console app we built for the design patterns course. It started out
as a small "create a ticket, print it" program and grew into something with
nine GoF patterns actually wired together: Factory Method, State, Strategy,
Observer, Decorator, Command, Adapter, Facade, and Template Method.

The idea is simple: a support agent creates a ticket, picks one of three
categories, gives it a priority, assigns it to someone, and then moves it
through its lifecycle. The interesting part (for the course at least) is *how*
those decisions are made in the code — none of the rules are scattered around
in `if` statements.

## Installation and running

This section is the installation guide. From the project folder:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip install -e .
python -m pytest -q
python -m helpdesk.database.seed
helpdesk
```

If `helpdesk` isn't on your PATH, `python -m helpdesk.main` does the same thing.

### Desktop GUI

You can also launch the Tkinter desktop GUI:

```powershell
helpdesk-gui
```

Or without relying on PATH:

```powershell
python -m helpdesk.gui.app
```

The GUI uses the same application services (`build_services`) as the console menu, and the console application (`helpdesk` / `python -m helpdesk.main`) remains available. Its visual layer is a small, dependency-free Canvas theme: a dark header, white rounded cards, rounded toolbar and lifecycle buttons, priority-coloured rows, status chips and a compact detail panel. The helpers in `gui/theme.py` draw the rounded corners directly on a Canvas; no third-party UI package is required.

The seed only needs running once. If you run it again it just says it refuses
to duplicate data. To start over, delete `helpdesk.db` and seed again — the
database file is ignored by Git, so it never ends up in a commit.

## The menu

```
[1] Create  [2] List  [3] View  [4] Ordering  [5] Assign  [6] Workloads  [7] Transition  [8] History  [9] Notifications  [10] Workflow  [11] Priority  [0] Exit
```

- **1** asks for a title and description, then category and priority as numbers.
  Depending on the category it asks for one extra field: a component for
  TECHNICAL, an account name for ACCOUNT, or an asset tag + location for
  HARDWARE. Leave the deadline empty if there isn't one.
- **2** lists tickets using whichever ordering strategy is currently selected.
- **3** shows one ticket — type `HD-0012` or just `12`.
- **4** switches between priority order and deadline order while the app is
  running. Nothing needs restarting.
- **5** assigns a ticket. Type a staff id, or just press Enter (typing `AUTO`
  works too) and the app picks the person with the fewest open tickets.
- **6** prints the workload of every staff member.
- **7** moves a ticket: start progress, resolve, close or reopen.
- **8** shows command history for a ticket (for example `HD-0012`), or all
  actions in the current session when left empty. It also displays the
  persisted activity log for that ticket when available.
- **9** configures SMS/Email notification channels (`SMSAdapter` /
  `EmailAdapter`), sends test messages, and prints dispatched notification logs.
- **10** runs the Template Method workflow through `HelpDeskFacade` for a new
  ticket: title, description, category, optional priority/deadline, the mandatory
  category field(s) (component / affected account / asset tag + location), and
  optional staff id. An empty staff id uses AUTO assignment; it prints the
  created ticket code, status, priority and assignee.
- **11** updates an existing ticket's priority through `HelpDeskFacade` using an
  `HD-<id>` ticket code. It validates the new priority, saves the change, and
  publishes `TicketPriorityChanged` when the priority actually changes.
- **0** exits.

Bad input doesn't crash anything. You get a short `Rejected: ...` or a hint and
the menu comes back.

## A quick manual walkthrough

This assumes a fresh seeded database, so the tickets you create start at
`HD-0012`.

Create one of each category:

```
Choose: 1
Title: HP-0987
Description (min 10 chars): Printer stopped responding after update
Category [1] TECHNICAL, [2] ACCOUNT, [3] HARDWARE: 1
Priority [1] LOW, [2] MEDIUM, [3] HIGH, [4] CRITICAL: 2
Deadline (YYYY-MM-DD HH:MM, empty = none): 2030-12-06 12:00
Component (network/email/...): printer
[LOG] ... TicketCreated: Ticket 'HP-0987' created [TECHNICAL/MEDIUM]
[console] [#12] Ticket 'HP-0987' created [TECHNICAL/MEDIUM]
Created ticket HD-0012 [OPEN]
```

For ACCOUNT it asks for `Affected account`, for HARDWARE it asks for
`Asset tag (PC-1234)` and `Location`. Try leaving one of those empty — you'll
get a `Rejected: 'component' is required ...` style message. An unknown
component, a 2-character title, or a deadline like "yesterday" are all caught
too.

Then try the rest:

```
[2]             -> list, CRITICAL tickets first by default
[4] -> 2 -> [2] -> now sorted by earliest deadline, tickets without one last
[3] -> HD-0012  -> full details, including Deadline / Assigned staff / Closed

[5] -> HD-0012 -> AUTO     -> Assigned HD-0012 -> staff #5.
[5] -> HD-0013 -> 2        -> Assigned HD-0013 -> staff #2.
[5] -> HD-0014 -> abc      -> Not a staff id: 'abc' - nothing changed.
[5] -> HD-0009            -> Cannot assign a RESOLVED ticket.
[6]             -> workloads, two free staff get picked first by AUTO
```

Lifecycle is where the rules show up:

```
[7] -> HD-0004 -> 3        -> Rejected: Cannot close: the ticket must be resolved first.
[7] -> HD-0012 -> 1        -> IN_PROGRESS
[7] -> HD-0012 -> 2 -> ""  -> Rejected: A resolution note (min 3 chars) is required ...
[7] -> HD-0012 -> 2 -> "Replaced the print driver" -> RESOLVED
[7] -> HD-0012 -> 3        -> CLOSED
[7] -> HD-0010 -> 4        -> IN_PROGRESS  (closed 2 days ago, still inside the window)
[7] -> HD-0011 -> 4        -> Rejected: ... more than 7 days ago (window expired)
```

There's a `[LOG]` line for every event, and `[URGENT]` appears only for HIGH and
CRITICAL tickets. If you want to check that activity was actually stored, not
just printed:

```powershell
.\.venv\Scripts\python.exe -c "from helpdesk.database.database import Database; from helpdesk.repositories.activity_repository import ActivityRepository; print([(a.ticket_id,a.action) for a in ActivityRepository(Database('helpdesk.db')).list_for(12)])"
```

## How the code is laid out

```
src/helpdesk/
  cli/          menu and console printing
  gui/          Tkinter desktop interface (app, dialogs, theme)
  services/     TicketService, AssignmentService (the use cases)
  patterns/     state, factory, strategy, observer, decorator, command, adapter, facade, template_method
  models/       Ticket, Staff, validators, exceptions, token enums
  repositories/ all the SQL, through Database
  database/     schema, connection helpers, seed
tests/          pytest suite
```

Domain code never imports the CLI or a service, and the only SQL lives in the
database/repositories layer.

Here are the nine GoF patterns with their actual roles, so you can see which
class plays which part:

| Pattern | Roles in this project | Files |
| --- | --- | --- |
| Factory Method | Creator: `TicketCreator`. Concrete Creators: `TechnicalTicketCreator`, `AccountTicketCreator`, `HardwareTicketCreator`. Product: `Ticket`. Concrete Products: `TechnicalTicket`, `AccountTicket`, `HardwareTicket`. `CREATOR_REGISTRY` maps category tokens to creators. | `patterns/factory/`, `models/ticket.py` |
| State | Context: `Ticket`. Abstract State: `TicketState`. Concrete States: `OpenState`, `InProgressState`, `ResolvedState`, `ClosedState` (shared singletons). | `patterns/state/`, `models/ticket.py` |
| Strategy | Abstract Strategies: `TicketOrderingStrategy`, `AssignmentStrategy`. Concrete Strategies: `PriorityOrderingStrategy`, `DeadlineOrderingStrategy`, `FewestOpenTicketsStrategy`. Contexts: `TicketService`, `AssignmentService`. | `patterns/strategy/`, `services/` |
| Observer | Subject: `TicketEventPublisher`. Observer interface: `TicketObserver`. Concrete Observers: `ConsoleNotificationObserver`, `ActivityLogObserver`. Events are immutable classes in `events.py`. | `patterns/observer/` |
| Decorator | Component: `TicketObserver`. Base Decorator: `NotificationDecorator`. Concrete Decorators: `LoggingNotificationDecorator`, `UrgentNotificationDecorator`. The stack is assembled in `build_application()`. | `patterns/decorator/`, `main.py` |
| Command | Interface: `Command`. Concrete commands: `CreateTicketCommand`, `AssignTicketCommand`, `StartProgressCommand`, `ResolveTicketCommand`, `CloseTicketCommand`, `ReopenTicketCommand`. Invoker: `CommandInvoker`, which records successful executions as immutable `CommandRecord` history entries for CLI `[8] History`. | `patterns/command/`, `cli/menu.py` |
| Adapter | Target: `NotificationService`. Adapters: `SMSAdapter`, `EmailAdapter`. Adaptees: `LegacySMSClient`, `ExternalEmailClient`. Translates `NotificationService.send(recipient, message)` into provider-specific calls (`dispatch_sms`, `deliver_mail`). | `patterns/adapter/`, `patterns/decorator/notification.py`, `main.py`, `cli/menu.py` |
| Facade | Unified entry point: `HelpDeskFacade` (`create_ticket`, `process_ticket`, `assign_ticket`, `update_status`, `update_priority`, queries, strategy switching, activity log). Coordinates `TicketService`, `AssignmentService`, `TicketRepository`, `TicketEventPublisher`, `ActivityRepository`, `NotificationService`, and the Template Method processors. Priority changes publish `TicketPriorityChanged`. | `patterns/facade/`, `main.py`, `cli/menu.py` |
| Template Method | Abstract Class: `TicketProcessor` (`process()` defines `validate -> classify -> prioritize -> save -> assign -> notify`). Concrete Classes: `TechnicalTicketProcessor`, `AccountTicketProcessor`, `HardwareTicketProcessor`. | `patterns/template_method/`, `patterns/facade/` |

Two things that look like patterns but aren't: `state_for()` in the state module
is just a dict lookup to rebuild a state when reading from SQLite (no creator
hierarchy, so not a Factory Method), and `ConsoleNotificationService` is only
the channel the observer prints through.

The lifecycle matrix is in one place only — `patterns/state/states.py`. Every
rejected transition raises `InvalidTransitionError` with a reason; there are no
silent no-ops.

```mermaid
stateDiagram-v2
    [*] --> OPEN : create
    OPEN --> IN_PROGRESS : start_progress
    OPEN --> RESOLVED : resolve(note >= 3)
    OPEN --> CLOSED : close (duplicate)
    IN_PROGRESS --> RESOLVED : resolve(note >= 3)
    RESOLVED --> CLOSED : close
    RESOLVED --> IN_PROGRESS : reopen (not fixed)
    CLOSED --> IN_PROGRESS : reopen within 7 days
    CLOSED --> CLOSED : reopen after 7 days -> error
```

The full 4x4 version of that table is pinned by `tests/test_state_matrix.py`.
The 7-day reopen boundary counts as inclusive; a millisecond of clock jitter is
fine, one second past it is refused.

This is how the pieces are connected at startup:

```mermaid
flowchart TB
    CLI[ConsoleMenu] --> INV[CommandInvoker]
    INV --> CMD[Command Objects]
    CMD --> TS[TicketService]
    CMD --> AS[AssignmentService]
    TS --> TR[TicketRepository]
    AS --> TR
    AS --> SR[StaffRepository]
    TS --> PUB[TicketEventPublisher]
    AS --> PUB
    PUB --> DEC["Logging(Urgent(Console))"]
    PUB --> UOBS["Urgent(NotificationObserver)"]
    PUB --> ALO[ActivityLogObserver]
    DEC --> CON[ConsoleNotificationObserver]
    UOBS --> SMSA[SMSAdapter]
    UOBS --> EMA[EmailAdapter]
    SMSA --> SMSC[LegacySMSClient]
    EMA --> EMC[ExternalEmailClient]
    ALO --> AR[ActivityRepository]
    TR --> DB[(SQLite)]
    SR --> DB
    AR --> DB
```

`main.py::build_services()` (and `build_application()`) is the only place that
knows the concrete classes. That's also the only place the decorator and
adapter stacks are assembled, so the observers themselves never had to change.

## Extended Patterns: Command & Adapter

### Command Pattern (`patterns/command/`)

- **Purpose & why selected:** Encapsulates ticket mutations (`Create`, `Assign`,
  `StartProgress`, `Resolve`, `Close`, `Reopen`) as objects so the CLI does not
  couple directly to execution/logging details and every successful action is
  recorded in a session audit trail (`[8] History`).
- **Participants:**
  - `Command` (`patterns/command/base_command.py`): abstract command interface
    (`name`, `description`, `ticket_id`, `execute()`).
  - Concrete commands (`patterns/command/commands.py`): `CreateTicketCommand`,
    `AssignTicketCommand`, `StartProgressCommand`, `ResolveTicketCommand`,
    `CloseTicketCommand`, `ReopenTicketCommand`.
  - `CommandInvoker` & `CommandRecord` (`patterns/command/invoker.py`): executes
    commands and appends immutable `CommandRecord` entries to history.
  - Client / Receivers: `ConsoleMenu` (`cli/menu.py`) builds commands;
    `TicketService` and `AssignmentService` execute the underlying work.
- **Trade-offs (why Undo is omitted):** Commands are persisted immediately to
  SQLite and emit domain events/activity logs. Supporting `undo()` would risk
  reverting audit history or violating lifecycle rules (BR-1, BR-2, BR-3), so
  Command is used for decoupling and audit history rather than undo/redo.
- **Command vs. Strategy:** **Command** encapsulates *what* request/action and
  parameters to execute and record (`CreateTicketCommand`, `AssignTicketCommand`),
  whereas **Strategy** encapsulates *how* a swappable algorithm computes a
  result (`PriorityOrderingStrategy`, `FewestOpenTicketsStrategy`).

```mermaid
classDiagram
    class Command {
        <<abstract>>
        +name: str
        +description: str
        +ticket_id: int | None
        +execute()*
    }
    class CommandRecord {
        +command_name: str
        +ticket_id: int | None
        +description: str
        +executed_at: datetime
    }
    class CommandInvoker {
        -_history: list~CommandRecord~
        +execute(command: Command)
        +get_history(ticket_id) list~CommandRecord~
        +clear_history()
    }
    class CreateTicketCommand
    class AssignTicketCommand
    class StartProgressCommand
    class ResolveTicketCommand
    class CloseTicketCommand
    class ReopenTicketCommand

    Command <|-- CreateTicketCommand
    Command <|-- AssignTicketCommand
    Command <|-- StartProgressCommand
    Command <|-- ResolveTicketCommand
    Command <|-- CloseTicketCommand
    Command <|-- ReopenTicketCommand
    CommandInvoker o-- Command : executes
    CommandInvoker o-- CommandRecord : records
```

```mermaid
sequenceDiagram
    participant CLI as ConsoleMenu
    participant INV as CommandInvoker
    participant CMD as CreateTicketCommand
    participant SVC as TicketService

    CLI->>CMD: CreateTicketCommand(service, ...)
    CLI->>INV: execute(cmd)
    INV->>CMD: execute()
    CMD->>SVC: create_ticket(...)
    SVC-->>CMD: Ticket
    CMD-->>INV: Ticket
    INV->>INV: append CommandRecord
    INV-->>CLI: Ticket
```

### Adapter Pattern (`patterns/adapter/`)

- **Purpose & why selected:** Integrates external/legacy SMS and Email
  providers (`LegacySMSClient`, `ExternalEmailClient`) into the existing
  notification pipeline without modifying `NotificationObserver` or the
  provider APIs.
- **Participants:**
  - Target (`patterns/decorator/notification.py`): `NotificationService`
    (`send(recipient, message)`).
  - Adapters (`patterns/adapter/adapters.py`): `SMSAdapter`, `EmailAdapter`.
  - Adaptees (`patterns/adapter/providers.py`): `LegacySMSClient`
    (`dispatch_sms(phone_number, text, sender)`), `ExternalEmailClient`
    (`deliver_mail(to_address, subject, html_body)`).
- **Trade-offs (Object Adapter vs. Class Adapter):** Object Adapter via
  composition (`SMSAdapter` holds `self._client`) was chosen over Class Adapter
  (multiple inheritance) so adapters can wrap injected/mocked client instances
  at runtime, validate/normalize recipient aliases, and avoid inheriting
  provider-specific methods onto `NotificationService`.
- **Adapter vs. Decorator:** **Adapter** changes an incompatible interface
  (`dispatch_sms` / `deliver_mail` -> `NotificationService.send`) so two
  unrelated components can work together, whereas **Decorator** preserves the
  exact same interface (`TicketObserver.update`) while layering cross-cutting
  behavior (`LoggingNotificationDecorator`, `UrgentNotificationDecorator`).

```mermaid
classDiagram
    class NotificationService {
        <<abstract>>
        +send(recipient, message)*
    }
    class SMSAdapter {
        -_client: LegacySMSClient
        +send(recipient, message)
    }
    class EmailAdapter {
        -_client: ExternalEmailClient
        +send(recipient, message)
    }
    class LegacySMSClient {
        +dispatch_sms(phone_number, text, sender)
    }
    class ExternalEmailClient {
        +deliver_mail(to_address, subject, html_body)
    }

    NotificationService <|-- SMSAdapter
    NotificationService <|-- EmailAdapter
    SMSAdapter --> LegacySMSClient : delegates via composition
    EmailAdapter --> ExternalEmailClient : delegates via composition
```

```mermaid
sequenceDiagram
    participant PUB as TicketEventPublisher
    participant URG as UrgentNotificationDecorator
    participant OBS as NotificationObserver
    participant ADP as SMSAdapter
    participant SMS as LegacySMSClient

    PUB->>URG: update(TicketCreated[HIGH])
    URG->>OBS: update(event with "[URGENT] " message)
    OBS->>ADP: send("+15550100000", "[#1] [URGENT] ...")
    ADP->>SMS: dispatch_sms(phone_number, text, sender)
    SMS-->>ADP: delivery receipt
```

## Database

The schema is in `database/database.py` and `initialize()` can be called as many
times as you like. Four tables:

- `staff` — id, name, role, created_at.
- `tickets` — the one wide table with all ticket fields: title, description,
  category, priority, status, timestamps, deadline, assigned staff, the three
  category-specific fields, `closed_at` and `resolution_note`.
- `ticket_activity` — what the activity observer writes.
- `notifications` — kept for the notification repository contract.

Category, priority and status have CHECK constraints so bad values can't reach
the database even if a validator is missed. Dates are stored as ISO-8601 text
and parsed back in the repositories. Foreign keys are turned on for every
connection (SQLite doesn't do that by default), writes go through a transaction
that rolls back on failure, and there are indexes on the columns the
repositories actually filter by.

Keeping one wide table was deliberate: all three ticket products use the same
save/load code, only their Python behaviour differs.

The seed puts in 6 staff and 11 tickets. Workloads come out as 2, 2, 1, 1, 0, 0
so two AUTO assignments reliably pick staff 5 then 6. Two closed tickets are
there for the reopen demo: `Outage came back` (2 days ago, allowed) and `Dead
dock station` (10 days ago, refused). Their `closed_at` values are relative to
the current date so the demo keeps working later; the rest of the seed is
frozen at `FAKE_NOW = 2026-11-02 09:00Z`.

## Rules we had to follow

| Rule | How it's handled |
| --- | --- |
| BR-1 | Legal state transitions; matrix lives in `states.py` |
| BR-2 | Reopen only within 7 days of closing |
| BR-3 | Resolution note must be at least 3 characters, and is cleared on reopen |
| BR-4 | Priority order: CRITICAL > HIGH > MEDIUM > LOW, oldest first |
| BR-5 | Deadline order: earliest first, no-deadline tickets last |
| BR-6 | TECHNICAL needs a component, ACCOUNT an account, HARDWARE a tag and location |
| BR-7 | Only OPEN or IN_PROGRESS tickets can be assigned; RESOLVED raises DomainError("Cannot assign a RESOLVED ticket.") |
| BR-8 | AUTO assignment picks the fewest OPEN+IN_PROGRESS tickets |
| BR-9 | Uppercase category/priority/status tokens everywhere, enforced by validators and CHECKs |
| FR-10 | Ordering strategy can be changed while the app is running |

`tests/test_state.py`, `test_state_matrix.py`, `test_reopen_window.py`,
`test_factory.py`, `test_strategy.py`, `test_validator_edges.py`,
`test_repository_edges.py`, `test_seed.py`, `test_integration.py`,
`test_integration_suite.py`, `test_cli_parsing.py` and the older service/observer
tests cover these. Every test gets its own temporary database, so they don't
interfere with each other or with your real `helpdesk.db`.

## Test documentation and CI

This is the automated test guide. Run everything with:

```powershell
pytest
```

Last run here: **288 passed, 7 skipped**. The skips are on purpose — they're the
cells of the state matrix where the transition is allowed, so there's no
rejection message to check. The manual walkthrough above is the manual test plan.

| Test file(s) | What they check |
| --- | --- |
| `test_state.py`, `test_state_matrix.py`, `test_reopen_window.py` | Lifecycle rules, all 16 transitions and the 7-day boundary. |
| `test_factory.py` | Creators, mandatory category fields and the three products. |
| `test_strategy.py` | Priority/deadline ordering and least-loaded assignment. |
| `test_validators.py`, `test_validator_edges.py` | Uppercase tokens, lengths, deadlines and boundary values. |
| `test_repositories.py`, `test_repository_edges.py` | SQL queries, transactions and edge cases. |
| `test_database.py`, `test_seed.py` | Schema setup and idempotent seed data. |
| `test_observer.py`, `test_decorator.py` | Event publication and the decorator stack. |
| `test_service.py`, `test_ticket_service.py`, `test_ticket.py` | Service and model behaviour. |
| `test_integration.py`, `test_integration_suite.py` | Flows crossing several layers. |
| `test_gui_formatting.py` | GUI table rows, deadline parsing, search and assignee labels. |
| `test_command.py` | Command interface, concrete ticket commands, invoker history and argument validation. |
| `test_adapter.py`, `test_cli_command_adapter.py` | Notification adapters, CLI command-history flow and notification-channel integration. |
| `test_facade.py` | Unified facade lifecycle: create/query, state transitions, assignment/workloads, ordering strategy, priority updates and `TicketPriorityChanged` publication, and error paths. |
| `test_template_method.py` | `TicketProcessor` ABC, 6-step execution order, `TechnicalTicketProcessor`, `AccountTicketProcessor`, `HardwareTicketProcessor`, validation abort, and service/observer integration. |
| `test_facade_template_cli.py` | Facade workflow/priority/activity integration, composition-root facade injection, menu startup and shared publisher. |
| `test_cli_facade_handlers.py` | CLI `[10] Workflow` and `[11] Priority` handlers, category-field prompts, and priority event publication through the handler. |
| `test_cli_parsing.py`, `test_smoke.py`, `test_exceptions.py` | Menu input, startup and error types. |

GitHub Actions runs the same suite on `windows-latest` with Python 3.13
(`.github/workflows/ci.yml`). We need 3.11+ anyway because of `StrEnum`.

## A few decisions worth mentioning

- `Ticket.status` still returns the stored uppercase code because some older
  callers expect that. `status_display` returns "Open", "In Progress" etc. if
  you want the readable version.
- `models/states.py` and `patterns/observer/observer.py` just re-export things
  from their "proper" packages. They're there so older imports don't break.
- The two BR-2 seed timestamps are wall-clock relative, as mentioned above.
  Everything else in the seed is fixed.

## What each milestone added

**M1 - the foundation.** Schema, `Database` with its transaction/read contexts,
the repositories, the event publisher and the first version of `TicketService`.
Also the temporary-database test fixture.

**M2 - the patterns.** State (with the whole lifecycle matrix), Factory Method
(the three creators and products), Strategy (ordering and assignment),
`AssignmentService` and the BR-7 guard.

**M3 - wiring and finishing.** The decorator stack, the CLI expanded to options
1-7, the seed, hardening (indexes, datetime edge cases, `updated_at` default),
CI, integration tests, BR-7 enforcement (`ensure_assignable` and
`Cannot assign a RESOLVED ticket.`) and documentation updates (`216 passed, 7 skipped`
at M3 completion).

**M4 - Command pattern.** Added the `Command` interface, `CommandInvoker`,
immutable `CommandRecord` history entries, six concrete ticket commands,
CLI `[8] History`, and integration tests. The current suite runs **288 passed,
7 skipped**.

## Son Durum ve Dogrulama (Gate F)
HelpDeskFacade (oncelik guncellemelerinde `TicketPriorityChanged` yayinlama dahil) ve Observer olay akisi mevcut cekirdek servisler ile CLI katmanina entegre edildi; tests/test_facade.py ve test_facade_template_cli.py kapsamindaki dogrulamalarin ardindan tam test paketi 288 passed, 7 skipped sonucuyla tamamlandi. Depo main dali ile guncel tutulmus olup update_w3.py ve .vscode/update_w3.py yardimci dosyalari surum kontrolu disinda birakilmistir.
