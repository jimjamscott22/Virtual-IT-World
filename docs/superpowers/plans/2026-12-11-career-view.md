# Career-to-date View Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task (the user's global instructions disable subagent-driven-development). Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A `/career` page, linked from the shared header, that shows career totals, a per-shift trend and domain weak spots across every session in the store.

**Architecture:** `Store.shift_summaries()` runs one grouped query over every session, ordered by each session's first row. `session/career.py:build_career_report()` is a pure function that turns those summaries and `domain_stats(all_sessions=True)` into a `CareerReport`, the same split `build_shift_report()` uses. `web/routes/career.py` renders `career.html` through `shell_context`.

**Tech Stack:** Python 3.12, SQLite (`sqlite3`), pydantic, FastAPI + Jinja2 (+ HTMX shell), pytest, pylint.

**Spec:** `docs/superpowers/specs/2026-12-11-career-view-design.md`

## Global Constraints

- No fault id, canonical title or `root_cause` text appears anywhere in `/career` HTML; only domains and counts.
- Shifts are ordered by `MIN(rowid_key)` per `session_id`, never by `closed_at` (the simulated clock restarts at 09:00 every session).
- Rows with `session_id IS NULL` form one unnumbered line labelled exactly `Before shift tracking`, listed last; they count in totals and domain stats but not in `shifts_worked`.
- Numbered shifts are `Shift 1`…`Shift N` oldest-first; the table lists newest first. The current session's line is marked with the text `this shift`.
- Collateral counts tickets with `collateral_count > 0`, matching `build_shift_report()`.
- Bars are `<span class="rate-bar" style="--pct: N%" aria-hidden="true">`; the percentage is also printed as text.
- Weak spots: accuracy ascending, then `total` descending; domains with no rows are omitted.
- Empty store: the page shows an `.empty-state` message and no tables.
- Header nav gains `<a href="/career">Career</a>` after Shift summary, with `aria-current="page"` on `/career` only.
- Shared header via `shell_context`; existing CSS tokens only (`--blue`, `--border`, `--muted`, `--surface`); no new JavaScript.
- `uv run pytest` passes; both pylint commands from `CLAUDE.md` exit 0 (check `$?`, never pipe).

## Review Focus

1. Several faults across several sessions are stored → the page shows none of their ids or canonical titles (pinned in Task 3).
2. A later session whose `closed_at` is *earlier* than an older session's → shift numbering still follows row order (pinned in Task 1).
3. A database with legacy NULL-`session_id` rows → one `Before shift tracking` line, last, not counted in shifts worked (pinned in Tasks 1 and 2).
4. A brand-new session that has closed nothing yet but earlier sessions exist → earlier shifts render and no line says `this shift` (pinned in Tasks 2 and 3).
5. An empty database → empty state, no division by zero (pinned in Tasks 2 and 3).

---

### Task 1: `Store.shift_summaries()`

**Files:**
- Modify: `src/vitsc/session/store.py` (new model after `DomainStat`, new method after `domain_stats`; update the class docstring's "Nothing does yet" line to name `/career`)
- Test: `tests/test_store.py`

**Interfaces:**
- Produces:
  ```python
  class ShiftSummary(BaseModel):
      session_id: str | None
      closed: int
      correct: int
      within_sla: int
      collateral: int

  def Store.shift_summaries(self) -> list[ShiftSummary]  # every session, oldest first by MIN(rowid_key)
  ```

- [ ] **Step 1: Implement** with one query: `SELECT session_id, COUNT(*) AS closed, SUM(correct) AS correct, SUM(within_sla) AS within_sla, SUM(collateral_count > 0) AS collateral FROM closed_tickets GROUP BY session_id ORDER BY MIN(rowid_key)`. SQLite groups all NULLs together, which yields the single legacy group.

- [ ] **Step 2: Add tests** to `tests/test_store.py`. Add a helper `insert_row(path, session_id, *, domain="identity", fault_id="ad.account_locked", correct=True, within_sla=True, collateral=0, closed_at="2026-08-07T09:30:00")` that `INSERT`s one row directly with sqlite3 (every NOT NULL column filled), so correctness, SLA and collateral can be set exactly:
  - `test_shift_summaries_is_empty_for_an_empty_store`: `store.shift_summaries() == []`.
  - `test_shift_summaries_group_and_count_by_session`: session `"a"` with rows (correct, within), (wrong, missed, collateral=2); session `"b"` with one correct row → `[(s.session_id, s.closed, s.correct, s.within_sla, s.collateral) for s in ...] == [("a", 2, 1, 1, 1), ("b", 1, 1, 1, 0)]`.
  - `test_shift_summaries_follow_row_order_not_the_simulated_clock`: insert session `"old"` with `closed_at="2026-08-07T16:00:00"`, then `"new"` with `closed_at="2026-08-07T09:05:00"` → ids `["old", "new"]`.
  - `test_legacy_rows_form_one_summary_with_no_session`: two rows with `session_id=None` plus one `"a"` → exactly one summary has `session_id is None` and its `closed == 2`.

- [ ] **Step 3: Run** `uv run pytest tests/test_store.py -q` → all pass.

- [ ] **Step 4: Commit** `feat(store): summarise closed tickets per session for a career view`.

---

### Task 2: `build_career_report()`

**Files:**
- Create: `src/vitsc/session/career.py`
- Test: `tests/test_career.py`

**Interfaces:**
- Consumes: `ShiftSummary`, `DomainStat` from `vitsc.session.store`.
- Produces:
  ```python
  UNTRACKED_LABEL = "Before shift tracking"

  class ShiftLine(BaseModel):
      label: str            # "Shift 3" or UNTRACKED_LABEL
      number: int | None    # None for the untracked line
      current: bool
      closed: int
      correct: int
      within_sla: int
      collateral: int
      accuracy: float  (property, 0.0 when closed == 0)
      sla_rate: float  (property, 0.0 when closed == 0)

  class CareerReport(BaseModel):
      shifts_worked: int        # numbered lines only
      closed: int
      correct: int
      within_sla: int
      collateral: int
      shifts: list[ShiftLine]   # display order: newest numbered first, untracked last
      weak_spots: list[DomainStat]
      accuracy / sla_rate (properties, as above)

  def build_career_report(
      summaries: list[ShiftSummary],
      domain_stats: dict[str, DomainStat],
      current_session_id: str,
  ) -> CareerReport
  ```
  Module docstring: why sessions are numbered by row order, and why the untracked line exists. Totals sum every summary, untracked included.

- [ ] **Step 1: Implement** `src/vitsc/session/career.py` per the interface. Number the non-NULL summaries 1…N in the order given, reverse them for display, then append the untracked line if there is one.

- [ ] **Step 2: Write `tests/test_career.py`** (pure, no database; build `ShiftSummary`/`DomainStat` literals):
  - `test_an_empty_career_reports_zeroes`: `build_career_report([], {}, "x")` → `shifts_worked == 0`, `closed == 0`, `accuracy == 0.0`, `sla_rate == 0.0`, `shifts == []`, `weak_spots == []`.
  - `test_shifts_are_numbered_oldest_first_and_listed_newest_first`: summaries `a`, `b`, `c` → `[l.label for l in r.shifts] == ["Shift 3", "Shift 2", "Shift 1"]`.
  - `test_the_running_session_is_marked_current`: current `"b"` → only the `Shift 2` line has `current is True`.
  - `test_a_session_with_nothing_closed_yet_marks_no_line_current`: current `"z"` absent → no line is current.
  - `test_legacy_rows_are_one_line_last_and_not_a_shift`: summaries `[None(closed=2), "a"(closed=1)]` → labels `["Shift 1", "Before shift tracking"]`, `shifts_worked == 1`, `closed == 3`, untracked `number is None`.
  - `test_totals_sum_every_shift`: two shifts (closed 4/correct 3/within 2/collateral 1 and 1/1/1/0) → `closed == 5`, `correct == 4`, `within_sla == 3`, `collateral == 1`, `accuracy == 0.8`, `sla_rate == 0.6`.
  - `test_weak_spots_put_the_worst_domain_first`: `identity 4/4`, `printing 1/4`, `network 1/2`, `mail 2/4` → `[s.domain for s in r.weak_spots] == ["printing", "mail", "network", "identity"]` (mail and network tie at 50%; the larger sample, mail, comes first).

- [ ] **Step 3: Run** `uv run pytest tests/test_career.py -q` → all pass.

- [ ] **Step 4: Commit** `feat(session): build a career report from per-session summaries`.

---

### Task 3: `/career` page, nav link and styling

**Files:**
- Create: `src/vitsc/web/routes/career.py`, `src/vitsc/web/templates/career.html`, `tests/test_web_career.py`
- Modify: `src/vitsc/web/app.py` (register the router beside `shift_routes`), `src/vitsc/web/templates/_app_header.html` (Career link after Shift summary), `src/vitsc/web/templates/shift.html` and `history.html` (a link to `/career`), `src/vitsc/web/static/app.css` (append `.career-page` and `.rate-bar` rules), `docs/superpowers/specs/2026-09-26-helpdesk-workbench-design.md` (header contract: five links, Career included)

**Interfaces:**
- Consumes: `Store.shift_summaries()`, `Store.domain_stats(all_sessions=True)`, `Store.session_id`, `build_career_report()`; `_session` from `vitsc.web.routes.queue`; `shell_context` from `vitsc.web.context`.
- Produces: `GET /career` → `career.html` with context key `report: CareerReport`.

- [ ] **Step 1: Route** `career_view(request) -> TemplateResponse` in `web/routes/career.py`, shaped like `routes/shift.py:shift_summary`.

- [ ] **Step 2: Template** `career.html` extends `base.html`, includes `_app_header.html`, title block `Career — Virtual IT Support Center`, `<main class="career-page page-content">`, eyebrow `Performance record`, `<h1>Career to date</h1>`. When `report.closed == 0`: one `<p class="empty-state">` saying closed tickets from every shift will appear here once the first is closed, and nothing else. Otherwise three sections:
  - `.career-totals`: a `dl.shift-summary` with Shifts worked, Tickets closed, Correct (n, %), Within SLA (n, %), Caused collateral damage.
  - `.career-shifts`: table (Shift, Closed, Accuracy, Within SLA, Collateral), one `<tr class="career-shift">` per line; label cell appends ` <span class="incident-chip">this shift</span>` when `current`; accuracy and SLA cells are a `.rate-bar` span plus the `%.0f%` text.
  - `.career-domains`: heading `Domain weak spots`, table (Domain, Closed, Correct, Accuracy).

- [ ] **Step 3: CSS** — append to `app.css`: `.career-page section{margin:2rem 0}` and a `.rate-bar` that is an inline-block track (`width:5rem;height:.5rem;background:var(--border);border-radius:999px`) whose fill is a `linear-gradient(to right, var(--blue) var(--pct), transparent var(--pct))`, with `margin-right:.4rem;vertical-align:middle`.

- [ ] **Step 4: Nav and links** — Career link in `_app_header.html` using the same `aria-current` pattern as the others (`request.url.path == '/career'`); `shift.html`'s `.shift-links` and the top of `history.html` gain `<a href="/career">Career to date</a>`. Amend the workbench spec's header bullet and ASCII header to list Career.

- [ ] **Step 5: Tests** `tests/test_web_career.py`. Fixture `career(tmp_path)`: build `AppSession.build(db_path=path, seed=1)`, then insert rows directly into `path` (same raw-insert shape as Task 1's helper, kept local to this file) for sessions `"s1"`, `"s2"`, a NULL legacy row, and the live `session.store.session_id`, using at least three different fault ids from three domains (`ad.account_locked`, `print.printer_offline`, `net.static_dns_misconfig`; all three are registered as of 2026-12-11); return `(TestClient(create_app(session)), session)`.
  - `test_career_page_renders_every_session`: 200; body has `Shift 3`, `Shift 2`, `Shift 1`, `Before shift tracking`, `this shift` exactly once, `Domain weak spots`, `style="--pct: `.
  - `test_career_page_never_names_a_fault`: for each inserted fault id, neither the id nor `get_fault(id).canonical_title` appears in the body.
  - `test_career_page_shares_the_header`: `'class="app-header"'` in body; `'<a href="/career" aria-current="page">Career</a>'` in body; `body.count('aria-current="page"') == 1`.
  - `test_career_page_with_no_tickets_shows_the_empty_state`: fresh `AppSession` with an empty DB → `class="empty-state"` present, `career-shifts` absent.
  - `test_a_new_session_sees_earlier_shifts_without_a_current_marker`: rows only for `"s1"` → `Shift 1` present, `this shift` absent.
  - `test_every_page_links_to_career`: `/`, `/kb`, `/history`, `/shift` bodies each contain `href="/career"`.

- [ ] **Step 6: Run** `uv run pytest tests/test_web_career.py tests/test_web_queue.py tests/test_web_close.py tests/test_shift.py tests/test_web_kb.py -q` → all pass (existing `aria-current` count tests must still see exactly one).

- [ ] **Step 7: Commit** `feat(web): add a career-to-date page to the workbench`.

---

### Task 4: Documentation and full verification

**Files:**
- Modify: `docs/handoff.md` (replace the "no career-to-date view consumes it yet" thread with a dated note that `/career` exists, plus the new verification results), `README.md` (Features: a bullet for `/career`; Current state: replace "Cross-session progress is a future feature" and update the date), `src/vitsc/CLAUDE.md` (one sentence in the `vitsc.session` bullet naming `career.py`), root `CLAUDE.md` guarantees table only if a new mechanical guarantee was added (the no-fault-name test is one: add a row pointing at `tests/test_web_career.py`).

- [ ] **Step 1: Edit the docs** as listed.
- [ ] **Step 2: Run** `uv run pytest -q` → all pass; record the count.
- [ ] **Step 3: Run** `uv run pylint src; echo "exit $?"` → `exit 0`.
- [ ] **Step 4: Run** `uv run pylint tests --disable=redefined-outer-name,unused-variable,protected-access,use-implicit-booleaness-not-comparison; echo "exit $?"` → `exit 0`.
- [ ] **Step 5: Run** `git diff --check` → clean. Record the results in `docs/handoff.md`.
- [ ] **Step 6: Commit** `docs: record the career-to-date view in the handoff, README and guides`.
