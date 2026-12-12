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
lint, and whitespace checks were recorded at the October pickup. The real-browser
workflow and responsive pass (Task 6 steps 4–6) ran on December 11, 2026. Both
workflow and layout passed. Eight of the sixteen findings were fixed the same
day, and the rest remain open. See
"Browser validation on December 11, 2026" below.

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

## Browser validation on December 11, 2026

Task 6 steps 4–6 were run in the Claude desktop app's built-in browser
(Chromium) on Windows 11, against `uv run python -m vitsc --db
.venv/vitsc-ui.sqlite3`. The emulated viewports were 390x844, 1024x768,
1440x900 and 2560x1440. Screenshots were inspected in the session and were
not saved to `output/playwright/`. The automated suite was not rerun, because
no code changed during the pass.

**Passed:**

- All nine workflow items in Task 6 step 4. A ticket opened by mouse and by
  Enter, triage was set, tools were switched, diagnostics were run, the user
  was asked a question, an escalation was bounced by tier-2, the ticket was
  resolved with an after-action, KB, History and Shift were visited, and the
  SSE countdown and rail kept moving throughout.
- Review focus 1: an arrival refreshed `#queue` while a ticket was open. The
  ticket stayed open and simulated time held at about one minute per second.
- Review focus 2: switching tools enables only that tool's commands, and the
  submitted `tool`, `command` and `args` names are unchanged.
- Review focus 3: none of the 32 fault ids or canonical titles appear in the
  queue or in any open ticket's HTML.
- Review focus 4: no horizontal viewport overflow at any of the four sizes.
  History tables scroll inside their own container at 390px.
- Review focus 5: opening a ticket focuses `#ticket-heading`. At 390px,
  `Back to queue` returns focus to the selected `.ticket-row`.
- Review focus 6: passes trivially, because the stylesheet has no
  transitions, animations or smooth scrolling for the reduced-motion override
  to remove. The pane cannot emulate `prefers-reduced-motion`, so this was
  checked by reading the CSS.
- Layout: three columns at 1440 and 2560, queue and case with the workbench
  below at 1024, and master/detail at 390.

**Findings.** Eight were fixed on December 11 in the same commit as this
record: 1, 4, 6, 8 (encoding only), 9, 13, 14 and 15. The fixes were rechecked
in the browser at 390, 1210, 1440 and 2560. The suite went to 1745 passed, and
both lint commands exit 0. Rows marked *open* still need work or a design
decision.

| # | Status | Area | Finding |
| --- | --- | --- | --- |
| 1 | Fixed | Queue | No selected-ticket state. `app.js` now sets `aria-current="true"` on the open ticket's row and reapplies it after every `#queue` swap; CSS gives it the raised surface and a signal-blue edge. |
| 2 | Open | Workbench | The command filter defaults to the first command alphabetically, which is a write for `ad` (`add-member`) and `net` (`clear-proxy`). Switching tools and clicking Run changes the system before the player looks. |
| 3 | Open | Gameplay (pre-existing) | No in-game path from a ticket to the reporter's hostname. The ticket, `ad get-user` and the persona never name it, and only `remote inspect -host` shows `AssignedTo`, which needs the hostname first. |
| 4 | Fixed | Workbench | `#toolout` appended oldest-first and stayed at `scrollTop: 0`, hiding the newest result. After each swap, `app.js` now scrolls the newest entry to the top of the console. |
| 5 | Open | Escalation | The escalation form has no cancel, and focus stays on the Escalate button instead of moving to the note. |
| 6 | Fixed | After-action | After Close, focus fell to `BODY` and there was no `Back to queue`. The after-action now has one, focus moves to `#after-action-heading`, and Back falls back to `#queue-heading` because the closed row is gone. |
| 7 | Open | After-action | Distractor notes are listed under "Knowledge base suggestions" with no label saying they were harmless pre-existing anomalies. |
| 8 | Fixed (encoding); open (Markdown) | KB | On Windows, every KB article showed mojibake (`â€”`) because `kb/loader.py` and `world/seed.py` called `read_text()` without `encoding="utf-8"`. Both now pass it, and `test_articles_are_decoded_as_utf8_on_every_platform` failed on Windows before the fix. Articles still render as raw Markdown inside `<pre>`. |
| 9 | Fixed | Pages | `/history` used the generic document title. It now has its own. |
| 10 | Open | Shift (pre-existing copy) | Mid-shift, the summary headline says tickets were "left open at the end of the shift" (`session/shift.py`). |
| 11 | Open | Header | At 390px the nav scrolls sideways, and "Shift summary" is cut off with only a thin scrollbar as a hint. |
| 12 | Open | Triage | An untriaged ticket shows "P1", because `_ticket.html` has no "not set" option. Clicking Set priority without changing it records P1. |
| 13 | Fixed | Queue | Closing a ticket did not refresh `#queue`, so the closed row stayed for up to the 10s poll and reopened as "Active case", where a second Close got an ignored 409. An after-action swap now triggers an immediate queue refresh. |
| 14 | Fixed | Header | At 1440 the nav wrapped "Shift summary" onto a second line. The nav column is now `minmax(max-content,1fr)` and its links don't wrap. Checked at 1210, the narrowest three-column width. |
| 15 | Fixed | Layout | At 2560 the left-aligned `80ch` case left about 940px empty on one side. `.case-main` and `.after-action` are now centred in their column. |
| 16 | Open | Static assets | `/static/app.js` and `app.css` have no cache-busting. During re-verification the browser kept running the old script even after Ctrl+Shift+R, until the file was re-fetched with `cache: 'reload'`. A returning player can get stale JS after an update. `test_web_queue.py` pins the exact `<script>` tag, so a versioned URL needs that test changed too. |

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

## Browser validation setup (historical blocker, resolved December 11)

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
- Verified server-side only. The December 11 browser pass above predates
  `/career`, so the page, its CSS rate bars and the five-link header at 390px
  have not been checked in a browser. Open item 16 (no cache-busting on
  `app.css`) applies: a returning player may need a hard reload to see the bars.

Verification on December 11, 2026 (Windows, `uv run`, Python 3.12.12):

```text
uv run pytest -q
1762 passed (exit 0; after merging main at e5979e6)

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
