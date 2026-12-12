# Career-to-date view — design

Short design (a small change). Settled with the user on 2026-12-11.

## Intent

The simulator is practice for desktop-support job applications. History and
Shift summary answer "how is *this* shift going"; nothing answers "am I getting
better". Every closed ticket from every shift is already in
`~/.vitsc/sessions.sqlite3`, scoped by `session_id`, and nothing reads across
sessions. This view does.

## Goals

- A new `/career` page with a fifth header link, **Career**, after Shift summary.
- **Career totals**: shifts worked, tickets closed, accuracy, within-SLA rate,
  tickets that caused collateral damage.
- **Per-shift trend**: one row per shift with closed, accuracy, within-SLA and
  collateral, with a small bar for each rate so the trend reads at a glance.
- **Domain weak spots**: career accuracy per domain, weakest first.

## Non-goals

- Escalation record (offered, not chosen).
- Abandoned tickets per past shift: unresolved tickets are never written to the
  store, so they cannot be counted after the fact. The page does not pretend to.
- A `shifts` table, shift start times, or any schema change.
- Charts beyond CSS bars; no JavaScript is added.

## Anti-goals

- Any fault id, canonical title or `root_cause` text on the page. The player can
  open it mid-shift; only domains and counts appear.
- Ordering shifts by `closed_at`. The simulated clock restarts at 09:00 every
  session, so timestamps cannot order shifts.

## Constraints

- Workbench design (`2026-09-26-helpdesk-workbench-design.md`): shared header via
  `shell_context`, existing CSS tokens (`--green`, `--amber`, `--red`, `--muted`,
  `--border`, `--surface`), `.page-content`, `.data-table-wrap`, `.eyebrow`,
  FastAPI + Jinja + HTMX, no JS framework. The spec's header contract (four
  links) is amended to five.
- Tests in the style of `tests/test_store.py` and `tests/test_web_*.py`; both
  pylint commands exit 0.

## Approaches

1. **Grouped SQL + pure summing function — chosen.** `Store.shift_summaries()`
   runs one `GROUP BY session_id` query ordered by `MIN(rowid_key)`;
   `session/career.py:build_career_report()` turns it and
   `domain_stats(all_sessions=True)` into the page's report. Mirrors
   `build_shift_report()`: the store supplies numbers, a pure function judges
   them, and the judgement is testable without a database.
2. Load every row with `history(all_sessions=True)` and sum in Python. Rejected:
   reads every row on each view and widens `ClosedRecord` for every caller.
3. A real `shifts` table. Rejected: migration and queue write-path changes for a
   read-only view, and it cannot backfill past shifts.

## Decided with the user

- Placement: new route plus nav link (not a toggle on `/history`).
- Contents: totals, per-shift trend, domain weak spots.
- Approach 1.

## Builder's calls (made by Claude; flag any to change)

- **Shift order.** Shifts are numbered 1…N oldest-first by `MIN(rowid_key)`; the
  table lists newest first so the latest shift is at the top.
- **Rows with a NULL `session_id`** (written before the column existed) are one
  unnumbered row, "Before shift tracking", listed last. They count in the career
  totals and domain stats but not in "shifts worked", because they cannot be
  split into shifts.
- **The current shift** is included and marked "this shift" when its
  `session_id` matches the running `Store`'s.
- **Collateral** counts tickets with `collateral_count > 0`, matching
  `build_shift_report()`.
- **Bars** are a `<span>` with `style="--pct: N%"`, the way the shift rail uses
  `--shift-progress`. The percentage is always printed as text too, so the bar is
  decoration, not the only carrier of the number.
- **Weak spots** sort by accuracy ascending, then by tickets closed descending;
  domains with no closed tickets are omitted.
- **Empty state**: with no closed tickets, the page says closed tickets will
  appear after the first shift's work.
- **Links**: the Shift summary and History pages gain a link to `/career`.
