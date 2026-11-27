# Backend architecture

The backend follows the layout and patterns of `lcs-template` (see its `.doc/backend/patterns.md` and
`adding-bounded-context.md`), with three deliberate differences:

- **Package root is `charles`**, not `src`, so the `charles` command and the static UI copy keep working.
- **Synchronous**: Charles runs on SQLite from request handlers and worker threads, so the message bus, units of work
  and repositories are plain `def`, not `async def`.
- **Same schema as before the move**: integer primary keys assigned by SQLite, no status lookup table, no archive
  columns. Aggregates are mapped onto the existing tables.

## Layout

```
charles/
├── core/                    # base types shared by every module
│   ├── module/domain/       # BaseAggregateRoot, Command, Event
│   ├── module/service/      # units of work
│   ├── messagebus.py        # dispatch: one handler per command, all handlers per event, cascading
│   ├── registry.py          # @command_handler / @event_handler
│   ├── repository.py        # BaseRepository (identity map), AbstractRepository (one row per entity)
│   └── types.py             # Unchanged sentinel, Message
├── database/
│   ├── engine.py            # SQLite engine, migrations, Database (sessions and session_factory)
│   ├── orm/registry.py      # the one mapper registry and metadata
│   ├── orm/tables/<ctx>.py  # Core tables (and map_<ctx>() for imperative mappings)
│   ├── orm/mappers.py       # start_mappers(): calls every map_<ctx>()
│   └── migrations/          # Alembic
├── modules/<ctx>/           # a bounded context: domain + application, no HTTP, no SQL outside the repository/views
│   ├── domain/{model,commands,events}.py
│   ├── service/handlers/{command_handlers,event_handlers}.py
│   ├── service/unit_of_work.py
│   ├── repository.py
│   └── views.py             # read side: queries returning domain objects
├── interfaces/
│   ├── rest/<ctx>/{router.py,routes/,schemas/}
│   ├── rest/app.py, security.py
│   └── cli/
├── app/                     # bootstrap (bus wiring), dependencies (FastAPI), settings, worker, and what
│                            # reads several modules for a command: runs.py, schedules.py, proposals.py, sync.py
├── integrations/            # clients of what lives outside Charles: no DDD patterns
│   ├── adapter.py, base.py  # the provider adapter contract and the client protocol
│   ├── registry.py          # the adapter of each provider kind
│   ├── runner.py, detect.py # running provider CLIs (gh, glab, ntn), checking their login
│   ├── ratelimit.py         # per-provider limits on those CLI calls
│   ├── github/, gitlab/, notion/
│   ├── agent_cli/           # the agent CLIs Charles starts (claude, codex, pi, opencode)
│   └── git/                 # repositories and worktrees on disk
```

The layers are checked by `lint-imports` (contracts in `pyproject.toml`): `core` imports nothing else in Charles;
a module's `domain/` never imports `integrations`, `app`, `interfaces` or `database`; modules never import `app` or
`interfaces`, and import another module only for its events (`modules/<ctx>/domain/events.py`), directly or not;
`integrations` never import a module, nor `app`, `interfaces` or `database`: what they need from
the provider catalog (a kind's rate-limit bucket) is given to them at startup, and they have their own types
(`Thread`, `ThreadWording`) that `proposals` maps onto its own. `core` holds only infrastructure (bus, units of
work, repositories, clock, errors): nothing about providers, threads or merge requests.

Every table is a Core `Table` in `database/orm/tables/`, on one mapper registry, so Alembic sees one metadata;
`tests/database/test_schema.py` fails if the mapped metadata drifts from the migrated schema.

## Writing a module

`modules/profile` is the reference.

- **Writes** go through the bus. A route builds a command and calls `bus.handle(cmd)`, then reads the result with a
  view. The bus comes from `MessageBusDep` (`charles.app.dependencies`), built per request.
- **Handlers** declare the units of work they need by parameter name, `<ctx>_uow`. Bootstrap injects them.
  A handler opens the unit of work, loads the aggregate from its repository, calls the aggregate's methods, and
  commits. Leaving the `with` without committing rolls back.
- **Aggregates** hold the rules: they validate, change their state, and append events to `self.events`. The unit of
  work collects those events after the handler, and the bus dispatches them to every event handler.
- **Rules that need data outside the aggregate** (a unique name, a prompt that exists) take a small lookup
  protocol declared in the domain, so the aggregate keeps the rules and their order without running SQL (see
  `PromptLookups` in `modules/prompts`). What another module knows comes in the command, read by its caller (a
  route, or a function in `app/`): `PromptChecks` answers the lookups with the repository and the
  item kinds `UpdatePrompt` carries; `QueueRun` carries the agent's prompt, the workspace folders and the
  documentation (`app/runs.py`). Rules an adapter owns go the same way:
  `modules/agents` declares `CliRules` (which CLIs Charles starts, the models, efforts and tool rules they take)
  and `charles/integrations/agent_cli/rules.py` implements it, so the domain never imports the adapter.
- **Ingest writes through the bus too**: `modules/sessions/service/ingest/` reads the agent CLIs' files, databases
  and processes, then sends one sessions command per transcript chunk or scan (`bootstrap(database).handle(...)`).
  It never writes rows itself.
- **Modules talk through events.** One that needs another to act raises an event in its own transaction; the other
  handles it in its `service/handlers/event_handlers.py`, importing only the event: a schedule raises
  `ScheduleFired` and `tasks` queues the run; an answer raises `ProposalAnswered`, `tasks` queues the run and raises
  `RunQueued`, which the proposal follows; a run's start (`RunStarted`) has `sessions` record its session
  (`CharlesSessionRecorded` links it back); a run's end (`RunFinished`) goes into the proposal's chat; a resolved
  proposal (`ProposalResolved`) has `tasks` free the worktree it kept. Each step is its own transaction: the bus
  dispatches an event right after the commit that raised it, in the same process (a crash in between loses that
  step: the bus keeps nothing). A run that cannot be queued is kept failed with the reason, so an answer's comes
  back into the chat.
- **Reads** use `views.py` with a plain session (`DatabaseDep`, then `database.session()`). Views never change state.
- **External calls** (the provider CLIs) go through the adapter packages and never run inside a unit of work:
  SQLite has one writer, and a CLI call can take a minute. A handler that calls an adapter reads what it needs
  first and leaves the `with`. When a flow needs a CLI call between a read and a write (polling a provider),
  a plain function in `service/` reads through a view, calls the adapter, then sends the results as commands
  (`app/sync.py`). A schedule's change command goes the same way: `app/schedules.py` reads the due schedules, closes
  the session, runs each command (`/bin/sh -c`, 60 s) and sends the fingerprints in `RunDueSchedules`; the
  schedule decides whether the time is skipped. Tests replace the adapters through the seams `create_app` takes
  (`integration_factory`, `detector`) or by patching the adapter module (`charles.integrations.runner`).
- **Long-lived processes** (the agent CLIs Charles runs) go through a port declared in the domain: `modules/tasks`
  declares `RunLauncher`, and `modules/tasks/service/runner.py` implements it with
  `charles/integrations/agent_cli/launcher.py` (argv, `Popen`) and `charles/integrations/git/worktree.py`. The runner
  builds a bus per call from a factory the worker gives it (modules never import `charles.app`) and passes itself as
  `run_launcher` to `StartQueuedRuns`. That handler starts every process inside its one transaction and watches them
  only once it is committed, so a process that exits at once never finds its run still queued. Each is watched on its
  own: a run whose watcher cannot start has its process stopped and fails; when the step fails before the commit, the
  runner kills the processes it started, whose runs are queued again. A thread per run waits for its process, removes
  its worktree unless a proposal still needs it (`TaskRepository.workdir_in_use`; git, outside any transaction), then
  sends `FinishRun` with the output and that note. At startup the worker has the runner send `ReconcileOrphans` the same way: in one quick transaction,
  runs a previous Charles left running fail and a process still alive is named in the run's result, never killed; such
  a run's proposal is not handed back (an answer would resume the session beside the process), and its result asks the
  user to mark the proposal resolved once the process is done. Their worktrees go as after a normal end, but on a
  thread once that is committed (`release_later`, then `NoteRun` adds each note to the run's result), so startup never
  waits for git.
- **Schemas** (Pydantic) live only in `interfaces/rest/<ctx>/schemas/`. They read domain objects with
  `model_validate` (`from_attributes=True`). Domain code never imports them.
- **Wiring a new module**:
  1. Import its handler modules in `charles/app/bootstrap.py`.
  2. Add its unit of work to `_create_uows`.
  3. Include its router in `interfaces/rest/app.py`.
  4. If it maps a table, call its `map_<ctx>()` from `start_mappers()`.

## Providers

Core modules never name a provider. Each provider is two things:

- **A spec** in `modules/providers/domain/catalog.py` (pure data the domain can read): name, category, CLI, brand,
  rate-limit bucket and default, the settings it accepts and requires, the item kinds it reports, the permission
  rules agent runs need to write to it, and the documentation it gives agents as context. Item kinds are there too
  (label, urgency, inbox tab, the work they ask of you, whether a run ends them), shared by providers that report
  the same thing (`review_requested` from GitLab and GitHub).
- **An adapter** (`integrations/adapter.py::Adapter`, registered in `integrations/registry.py`): its client, how its
  CLI login is checked, its items' fast actions and how they run, how its items read in the inbox (short reference,
  the key that groups one change request's items), the statuses `set_status` offers, and the threads `charles
  propose` accepts with the wording of the run that answers there. The inbox domain asks for actions through the
  `ItemRules` port, so it never imports an adapter.

The console reads all of it from the API (`ItemOut.kind_label`, `work`, `tab`, `short_ref`, `group_key`, `brand`;
`/api/providers/item-kinds`); only settings that need their own pickers have a component per provider
(`ProviderCard`). Adding a provider: a spec, an adapter module, one line in the registry, and its logo in
`frontend/public/brands/`. `tests/integrations/test_third_provider.py` registers one from the outside and drives it
end to end: if it ever needs a core edit, a provider-specific assumption came back.

## Tests

Tests mirror the sources:

- `tests/core/`, `tests/database/`, `tests/app/`;
- `tests/modules/<ctx>/`: domain (`domain/test_model.py`), handlers with `tests.utils.fakes.FakeUnitOfWork` (`service/`), and the repository and views on SQLite (`test_repository.py`);
- `tests/interfaces/rest/<ctx>/test_api.py` for the HTTP behavior.

`make backend-check` (and so `make check`) requires 100% coverage.
