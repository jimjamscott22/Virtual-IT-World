# Virtual IT Support Center

[![Tests](https://github.com/jimjamscott22/Virtual-IT-World/actions/workflows/tests.yml/badge.svg)](https://github.com/jimjamscott22/Virtual-IT-World/actions/workflows/tests.yml)
[![Pylint](https://github.com/jimjamscott22/Virtual-IT-World/actions/workflows/pylint.yml/badge.svg)](https://github.com/jimjamscott22/Virtual-IT-World/actions/workflows/pylint.yml)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Virtual IT Support Center (`vitsc`) is a single-player helpdesk simulator built
for practical desktop-support and IT support practice. You work a live ticket
queue for the fictional **Meridian Freight Co.**, interview users, investigate
with familiar administrative tools, repair the simulated environment, and
receive an after-action report on each ticket.

The project is hosted at
[github.com/jimjamscott22/Virtual-IT-World](https://github.com/jimjamscott22/Virtual-IT-World).

## Why it works like a real troubleshooting drill

Faults mutate the simulated company environment; the tools only read and
change that environment. They never receive the hidden fault or a predetermined
answer. This means that any safe action sequence which restores the correct
world state can solve a ticket.

The same separation also makes the surrounding noise honest. A session can
contain harmless anomalies, shared incidents can create several related
tickets, and an unnecessary escalation can be returned by simulated tier 2.

## Features

- A FastAPI and HTMX workbench with a live ticket queue, shared shift header,
  active-case view, command filtering, tool output, and conversation timeline.
- Priority selection, SLA tracking, ticket chat, closure, and reviewed tier-2
  escalation.
- A fixed eight-hour simulated shift (about eight real minutes with the app
  connected) with an end-of-shift summary at `/shift`. Arrivals stop at shift
  end; open tickets remain workable.
- Thirty-two faults across identity, networking, printing, endpoint, and mail,
  including five multi-user incidents that open several tickets from one cause,
  and difficulty-weighted scheduling so the hard, rare faults stay rare on
  purpose.
- Four faults where escalating is the correct answer and fixing it yourself is
  not, each for a different reason.
- Eleven non-ticketable distractors that add realistic noise without causing the
  reported issue.
- A fifteen-article knowledge base of procedures, deliberately containing no
  answer keys.
- Eight technician tools: AD console, PowerShell, networking, Event Viewer,
  print management, remote session, knowledge base, and mail console.
- Template-driven user personas by default, with an optional LM Studio-backed
  persona for more natural conversations.
- Per-ticket grading, cascade-aware duplicate-fix detection, after-action
  reports, a local knowledge base, and SQLite history for closed tickets.
- A career-to-date view at `/career` that reads every shift in the database:
  totals, a shift-by-shift accuracy and SLA trend, and the domains you get
  wrong most often.
- A stable lab environment containing 20 users, 10 workstations, 4 servers,
  5 printers, 5 department shares, 20 mailboxes, and 4 distribution lists.
- Automated conformance checks proving that registered faults are diagnosable,
  repairable, and isolated from the technician tools.

## Requirements

- Python 3.12 or newer
- [uv](https://docs.astral.sh/uv/getting-started/installation/)
- Git, if cloning the repository

No external service, model, or network connection is required for the default
experience.

## Setup and run

Clone the repository and install the locked dependencies:

```bash
git clone https://github.com/jimjamscott22/Virtual-IT-World.git
cd Virtual-IT-World
uv sync --locked
```

Start the simulator:

```bash
uv run python -m vitsc
```

Then open [http://127.0.0.1:8000](http://127.0.0.1:8000). Keep the terminal
open while playing and press `Ctrl+C` there to stop the server.

Closed-ticket history is stored locally in `~/.vitsc/sessions.sqlite3`
(`%USERPROFILE%\.vitsc\sessions.sqlite3` on Windows). The application creates
the directory and database on first launch.

To use a separate database for practice or validation:

```bash
uv run python -m vitsc --db .venv/vitsc-practice.sqlite3
```

`--db` overrides `VITSC_DB`; if neither is set, the default path above is used.
Closed-ticket records persist, but the world, open tickets, and shift stay in
memory. Restarting the server starts a new shift. History and shift statistics
in the UI cover the current session; a career-to-date view is not implemented.

## Working a ticket

1. Select an arriving ticket from the queue and set the priority you believe
   it deserves.
2. Ask the reporting user questions to clarify the symptom and its scope.
3. Use the available tools to inspect the simulated environment. Each tool
   lists the commands and arguments it accepts.
4. Apply a repair, verify the resulting state, and close the ticket with the
   appropriate disposition—or send a well-evidenced escalation to tier 2.
5. Review the after-action report for correctness, efficiency, SLA performance,
   repeated mutations, useful KB articles, and any harmless distractors.

The organization is intentionally stable between sessions. Learning Meridian's
hostnames, subnet, groups, shares, printers, and conventions is part of the
exercise.

## Optional: LM Studio personas

The default `template` backend is deterministic and fully playable offline. To
use a local model for more varied user dialogue, start an OpenAI-compatible
server in LM Studio, load a model, and note its model ID.

PowerShell:

```powershell
$env:VITSC_PERSONA = "lmstudio"
$env:VITSC_MODEL = "<model-id>"
uv run python -m vitsc
```

Bash or another POSIX shell:

```bash
VITSC_PERSONA=lmstudio VITSC_MODEL="<model-id>" uv run python -m vitsc
```

`VITSC_BASE_URL` defaults to `http://localhost:1234/v1`. If the model is
unavailable or produces an unsafe answer, the application falls back to the
template persona and remains playable. See
[Verifying the model-backed persona](docs/verifying-lmstudio.md) for the full
manual verification procedure.

| Setting | Default | Purpose |
| --- | --- | --- |
| `VITSC_PERSONA` | `template` | Select `lmstudio` to enable model dialogue; unknown values use templates. |
| `VITSC_BASE_URL` | `http://localhost:1234/v1` | OpenAI-compatible model server endpoint. |
| `VITSC_MODEL` | `local-model` | Model ID supplied to the server. |
| `VITSC_DB` | `~/.vitsc/sessions.sqlite3` | Closed-ticket SQLite database; overridden by `--db`. |

## Development

Install dependencies, then run the full suite:

```bash
uv sync --locked
uv run pytest
```

Run lint with the package and test configurations used by the project:

```bash
uv run pylint src
uv run pylint tests --disable=redefined-outer-name,unused-variable,protected-access,use-implicit-booleaness-not-comparison
```

Useful focused commands include:

```bash
uv run pytest tests/test_catalog.py
uv run pytest -k account_locked
```

Two GitHub workflows run on every push, each on Python 3.12 and 3.13: `tests.yml`
runs the full pytest suite and `pylint.yml` runs both lint passes. No local model is
needed for tests; the suite explicitly isolates itself from `VITSC_*`
environment variables.

`vercel.json` turns off Vercel's automatic Git deployments (`git.deploymentEnabled:
false`, plus `ignoreCommand` so any stray build is canceled instead of failing on
a missing Python entrypoint). You can also disconnect the repository from the
Vercel project in the dashboard. The drill keeps one in-memory world, shift
clock and live event stream per process, so it needs a host that runs a
long-lived server rather than serverless functions.

## Project structure

| Path | Responsibility |
| --- | --- |
| `src/vitsc/world` | Pydantic models, company seed data, baseline capture, and invariants. |
| `src/vitsc/env` | The environment protocol and in-memory simulated backend. |
| `src/vitsc/faults` | Fault contract, registry, catalog, diagnostics, and canonical repairs. |
| `src/vitsc/distractors` | Truthful anomalies with mechanically checked non-interference guarantees. |
| `src/vitsc/tools` | Technician-facing tools that operate only through the environment protocol. |
| `src/vitsc/persona` | Deterministic and LM Studio-backed simulated users with leak filtering. |
| `src/vitsc/session` | Queue, tickets, SLA, grading, tier 2, after-action reports, and persistence. |
| `src/vitsc/kb` | Local knowledge-base article loading and search. |
| `src/vitsc/web` | FastAPI routes, HTMX templates, and static assets. |
| `tests` | Unit, conformance, architecture, HTTP, persistence, and end-to-end coverage. |

The core dependency direction is:

```text
technician tools -> Environment protocol -> SimulatedEnvironment -> World
                                                               <- faults
```

Tools are prohibited from importing the world or fault catalog directly; the
architecture tests enforce this boundary.

## Documentation

- [Current development handoff and verification status](docs/handoff.md)
- [Helpdesk workbench design](docs/superpowers/specs/2026-09-26-helpdesk-workbench-design.md)
- [Helpdesk workbench implementation and validation checklist](docs/superpowers/plans/2026-09-26-helpdesk-workbench-ui.md)
- [Phase 2a depth-mechanics plan](docs/superpowers/plans/2026-08-14-phase-2a-depth-mechanics.md)
- [Phase 2b catalog plan](docs/superpowers/plans/2026-08-14-phase-2b-catalog.md)
- [LM Studio verification guide](docs/verifying-lmstudio.md)

The phase plans and implementation notes retain historical task details; use
the handoff for current status.

## License

Released under the [MIT License](LICENSE).

## Current state

As of **October 29, 2026**, Phase 1 and Phase 2a functionality and the Phase 2b
catalog are implemented. The catalog contains 32 registered faults (identity 8,
networking 6, printing 6, endpoint 6, mail 6), 11 distractors, 15 knowledge-base
articles, and 8 technician tools.

The helpdesk workbench redesign is implemented, including the queue/case layout,
shared navigation and shift progress, command filtering, and restyled secondary
pages. Its real-browser workflow, responsive screenshots, and final visual
review remain pending in Task 6 of the workbench checklist. Server-side tests
cover markup and SSE contracts; they do not establish browser behavior.

As of **December 11, 2026**, a career-to-date view (`/career`, linked from the
header as **Career**) reads closed tickets across every shift. It has
server-side tests; it was added after the workbench's browser pass and has not
been checked in a browser yet.

Live LM Studio verification also remains pending. See the handoff for dated automated check results and the exact
remaining validation steps.
