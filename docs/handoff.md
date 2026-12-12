# Helpdesk workbench handoff

Updated 2026-12-11 for the career-to-date view; otherwise as refreshed on
2026-10-29 after comparing the documentation with the current code.
This file records transient branch and verification state. The durable design is
in `docs/superpowers/specs/2026-09-26-helpdesk-workbench-design.md`; the
step-by-step checklist is in
`docs/superpowers/plans/2026-09-26-helpdesk-workbench-ui.md`.

## Current state

| | |
| --- | --- |
| Branch at documentation refresh | `main` |
| Implementation commit | `e25d316` (`Refactor templates for improved structure and styling`) |
| Latest commit at documentation refresh | `9942e18` (handoff update, following shared-header regression tests in `2c5d352`) |
| Automated tests on October 29 | 1741 passed; one third-party Starlette deprecation warning (Python 3.12.12) |
| Historical automated checks | October 14 handoff recorded 1733 tests passed and both lint commands exiting 0 |
| Working tree at pickup | Pre-existing edits and conflict markers in this handoff and the workbench plan; resolved during this refresh |

Tasks 1–5 of the workbench plan are implemented. Task 6's automated regression,
lint, and whitespace checks were recorded at the October pickup. The remaining work
is the real-browser workflow and responsive screenshot pass in Task 6 steps 4–6.

## What the workbench commit contains

- Shared full-page context and application header with live shift progress.
- A semantic, keyboard-operable ticket queue with priority, SLA, and cascade
  information.
- A restructured active-case view, command filtering, durable tool output, and
  conversation timeline.
- Restyled escalation, tier-2, after-action, knowledge-base, history, and shift
  views.
- Responsive master/detail behavior and reduced-motion handling in vanilla
  JavaScript.
- Server-side regression coverage for the new markup contracts and SSE payload.

The redesign deliberately does not change simulation, persistence, fault,
grading, persona, or tool behavior. Preserve the endpoint names, form field
names, HTMX targets, fault-leak boundaries, and SSE cadence called out in the
plan.

## Verification on October 29, 2026

Run in the existing Windows virtual environment:

```text
.venv\Scripts\python.exe -m pytest
1741 passed, 1 warning in 158.07s
```

The catalog and estate counts below were checked through the live registries
and healthy seed loader. CLI database options and relative Markdown link targets
were checked, and `git diff --check` passed. Both lint commands retain only
their historical result below; lint was not rerun for these documentation edits.
Browser interaction, responsive screenshots, final visual review, and a live
LM Studio run were not performed during this refresh.

## Historical verification (October 14 pickup)

These are recorded results, not fresh October 29 checks. The pre-existing
conflict also contained a 1731-test result from another run; the committed
handoff recorded the 1733-test result retained below.

```text
UV_CACHE_DIR=.venv/uv-cache uv run pytest
1733 passed, 1 warning in 102.75s

uv run pylint src
Your code has been rated at 10.00/10 (exit 0)

uv run pylint tests \
  --disable=redefined-outer-name,unused-variable,protected-access,use-implicit-booleaness-not-comparison
Your code has been rated at 10.00/10 (exit 0)

git diff --check
clean
```

The warning is emitted by FastAPI's vendored `TestClient` import because the
installed Starlette version marks its `httpx` integration as deprecated; it does
not represent a failing project test.

## Pending browser validation

At the October 14 pickup, the application started at `http://127.0.0.1:8000`,
but that container had no browser installed. `npx playwright install chromium` was tried
and every browser download was rejected by the environment's proxy with HTTP
403. Debian's configured repositories also exposed no Chromium candidate.
Consequently, no live responsive pass was recorded. That historical environment
blocker has not been rechecked during this documentation refresh; browser
workflow and screenshot validation remain pending.

On a browser-capable machine, resume at Task 6 step 4. Start the server against
a temporary database so validation tickets do not land in
`~/.vitsc/sessions.sqlite3`:

PowerShell:

```powershell
$env:VITSC_DB = Join-Path ([System.IO.Path]::GetTempPath()) "vitsc-ui.sqlite3"
uv run python -m vitsc
```

Bash / POSIX shell:

```bash
VITSC_DB=/tmp/vitsc-ui.sqlite3 uv run python -m vitsc
```

(Or pass `uv run python -m vitsc --db <path>` directly.) Exercise the complete
ticket workflow, and capture the five specified states at 390x844, 1024x768,
1440x900, and 2560x1440. Store disposable screenshots under
`output/playwright/helpdesk-workbench/`; do not commit them unless explicitly
requested.

## Review focus for the browser pass

1. Repeated `/events` arrivals refresh `#queue` without removing
   `.layout.ticket-open` or accelerating simulated time.
2. Changing the selected tool filters commands while submitting the unchanged
   `tool`, `command`, and `args` values.
3. Open-ticket HTML never displays a fault id, canonical title, or raw symptom
   structure.
4. Long reports, tool output, KB articles, and tables stay within their regions
   without horizontal viewport overflow.
5. Keyboard focus moves to `#ticket-heading` when a ticket opens and returns to
   the selected `.ticket-row` through `Back to queue`.
6. Reduced-motion emulation removes nonessential transitions and smooth
   scrolling.

## Career-to-date view (December 11, 2026)

`/career` (header link **Career**) closes the old "no career-to-date view"
thread. Design: `docs/superpowers/specs/2026-12-11-career-view-design.md`; plan:
`docs/superpowers/plans/2026-12-11-career-view.md`. It shows career totals, a
shift-by-shift trend with CSS rate bars, and domain weak spots, built from
`Store.shift_summaries()` and `domain_stats(all_sessions=True)` by
`session/career.py:build_career_report()`.

- Shifts are numbered by first-row order (`MIN(rowid_key)`), never by
  `closed_at`, because the simulated clock restarts at 09:00 every session.
- Rows with a NULL `session_id` (written before that column existed) appear as
  one "Before shift tracking" line: counted in totals, not in shifts worked.
- Tickets left open at the end of a past shift are never stored, so the page
  cannot count them; that would need a `shifts` table, which was ruled out.
- The escalation record was considered and left out by choice.
- The page renders domains and counts only; `tests/test_web_career.py` proves
  no fault id, canonical title or stored root cause reaches it.
- Verified server-side only; it joins the pending browser pass below.

Verification on December 11, 2026 (Windows, `uv run`, Python 3.12.12):

```text
uv run pytest -q
1758 passed (exit 0)

uv run pylint src
10.00/10 (exit 0)

uv run pylint tests \
  --disable=redefined-outer-name,unused-variable,protected-access,use-implicit-booleaness-not-comparison
10.00/10 (exit 0)
```

The tests lint first exited 16 at a 10.00/10 rating, on mixed line endings in
`tests/test_store.py`: the exit-code-not-score rule in `CLAUDE.md` caught it.

## Older open threads

The current registries confirm 32 faults (identity 8, network 6, printing 6,
endpoint 6, mail 6), five faults capable of multi-user incidents, four
escalate-correct faults, 11 distractors, 15 KB articles, and eight tools. The
healthy estate has 20 users, 10 workstations, four servers, five printers, five
shares, 20 mailboxes, and four distribution lists. These earlier follow-ups are
still intentionally open:

- The LM Studio persona path still needs verification on a machine running LM
  Studio; use `docs/verifying-lmstudio.md`.
- The deleted original design spec has not been restored. Its last version is
  recoverable with
  `git show dbcd2bb^:docs/superpowers/specs/2026-08-07-virtual-it-support-center-design.md`.
- The overlapping `is_present()` predicates documented in repository history
  remain deliberate; do not introduce a fault-id branch to disambiguate them.
