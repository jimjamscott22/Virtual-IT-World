# AGENTS.md

This file provides guidance to Codex (Codex.ai/code) when working with code in this repository.

## What this is

A single-user helpdesk simulator (`vitsc` — Virtual IT Support Center), built as personal practice for desktop-support/helpdesk job applications. The player works tickets against a simulated Windows/AD environment (`Meridian Freight Co.`) using tools that mirror real utilities (AD console, PowerShell, network tools, event viewer, print management, remote session).

Full context lives in:
- Phase 2a plan: `docs/superpowers/plans/2026-08-14-phase-2a-depth-mechanics.md`
- Phase 2b catalog plan: `docs/superpowers/plans/2026-08-14-phase-2b-catalog.md`.
- Workbench design and implementation checklist:
  `docs/superpowers/specs/2026-09-26-helpdesk-workbench-design.md` and
  `docs/superpowers/plans/2026-09-26-helpdesk-workbench-ui.md`.
- Original simulator design spec and Phase 1 plan: **deleted from the tree** in commit `dbcd2bb`,
  recoverable with
  `git show dbcd2bb^:docs/superpowers/specs/2026-08-07-virtual-it-support-center-design.md`
  and `git show dbcd2bb^:docs/superpowers/plans/2026-08-07-phase-1-drill.md`.
  Historical Phase 2a references still point to these deleted files; the
  workbench spec describes the UI rather than replacing the original simulator spec.
- **Current state, next task, and open threads: `docs/handoff.md`** — read this
  first if you are picking the work up mid-stream.

Phase 1 (Tasks 1–19) is complete: world model, `SimulatedEnvironment`, the original ten-fault catalog and six tools, personas, session/grading, SQLite persistence, and the FastAPI + HTMX web app (`uv run python -m vitsc`). Later phases expanded the catalog to 32 faults and the tool roster to eight.

The workbench redesign's Tasks 1–6 are complete. The December 11, 2026 browser
pass covered the primary ticket workflow, responsive layouts, and visual review.
The December 28 follow-up verified the workbench fixes and Career in Chrome at
390px and 1440px. See [the handoff](docs/handoff.md#browser-follow-up-on-december-28-2026)
for the verification record.

Live LM Studio verification was completed on December 28, 2026 with LFM2.5-1.2B
Instruct on Linux. It covered one sample ticket per domain and confirmed that the
fallback banner appeared during an outage and cleared after live replies resumed
in the same open ticket. See [the LM Studio guide](docs/verifying-lmstudio.md) to
repeat the check with another model or machine.

Phase 2a (`docs/superpowers/plans/2026-08-14-phase-2a-depth-mechanics.md`) Tasks 1–17 have landed; see `docs/handoff.md` for exactly where work stopped and what's next. Per-task detail is in git history and the PRs — the load-bearing facts that survive here:

- **Task 1**: leak terms bind per *ticket*, not at persona construction — `Persona.for_fault(leak_terms) -> Persona`, resolved via `SessionQueue.persona_for(ticket)`. Leak terms reach `scrub()` only, never a prompt.
- **Task 2**: `persona/config.py:PersonaSettings.from_env()`/`build_persona()` wire `VITSC_PERSONA`/`VITSC_BASE_URL`/`VITSC_MODEL` into `AppSession.build`; the default and any unrecognised backend fall back to `template` rather than raising. `AppSession.degraded` reads through to `queue.persona.degraded`, driven by the SSE payload rather than initial render.
- **Task 3**: the `Distractor` protocol (`distractors/base.py`) and its conformance harness (`tests/test_distractors.py`) — a distractor has no `is_present`/`symptoms`/`canonical_resolutions`, and `tests/test_architecture.py` forbids any `tools/` module importing `vitsc.distractors`, same as it forbids `vitsc.faults`.
- **Task 4**: `distractors/catalog.py` ships five distractors, applied by `session/queue.py:seed_distractors()` *before* `capture_baseline` (same capture-after-apply ordering as faults). `distractor_count` defaults to 0 (existing tests stay deterministic); `AppSession.build` passes 3.
- **Task 5**: cascades — one fault instance can produce several tickets. `FaultBase.reporters()` (default `None`) is resolved by `session/queue.py:resolved_reporters()`; `SessionQueue.open_ticket()` returns `list[Ticket]` capped by `CASCADE_MAX = 3`, sharing one `cascade_id`. `priority_for(fault, user, reporters=1)` escalates to P1 at 3+ reporters.
- **Task 6**: cascade-aware grading — `grading.py:duplicate_mutations(ticket, siblings=None)` counts a fix repeated once per sibling ticket instead of once for the shared cause, and never affects `correct`/`fault_cleared`. `afteraction.py:AfterAction.cascade_note` names the shared root cause; `store.py` persists `cascade_id`.
- **Task 7**: `print.server_spooler_stopped` (`faults/catalog/printing.py`) is the reference cascade fault — the first to override `reporters()` with an explicit list. `web/templates/_queue.html` tags sibling rows with `cascade_id` but leaves them unmerged, so the technician has to notice the pattern.
- **Task 8**: a deterministic simulated tier-2. `Ticket.escalate()`/`reopen()`/`accept_escalation()` and `TicketState.AWAITING_TIER2`; `session/tier2.py:review_escalation()` checks ownership (`escalation_is_correct`) *before* evidence — a fixable fault is bounced regardless of note quality. `Grade.escalation_quality` never affects `correct`.
- **Task 9**: the tier-2 flow reaches the app — `web/routes/escalate.py`'s `GET`/`POST /ticket/{id}/escalate`; `render_after_action()` was extracted out of `close_ticket()` so both routes share one after-action path. `AfterAction`'s verdict chain checks `escalation_quality == "bounced"` *before* `grade.correct`, since a bounced-then-fixed ticket is `correct=True` by design.
- **Task 10**: the original-content knowledge base (`kb/models.py:Article`, `kb/loader.py:load_articles()`, 8 hand-authored articles under `src/vitsc/data/kb/`). `tests/test_kb.py:test_no_article_is_an_answer_key` proves no article names a fault's id or title. `Fault.kb_articles` links 8 faults to articles today.
- **Task 11**: the `kb` tool (`tools/kb.py:KnowledgeBase`, a plain `Tool` not `DispatchTool`) and `AfterAction.kb_suggestions` — links each `fault.kb_articles` entry, marked read/unread, plus a line per seeded distractor's `note`. `Grade.kb_consulted` is diligence-only, feeds no correctness field.
- **Task 12**: the mail world model — `MailRule`/`Mailbox`/`MailSystem` in `world/models.py`; `World.mail` is a required field, one `Mailbox` derived per user's `upn` in `seed.py:load_world()`. No mail fault exists yet to consume it.
- **Task 13**: mail query/action kinds in `env/simulated.py` (`mail.mailbox`/`mail.rules`/`mail.queue`, `mail.set_quota`/`mail.archive`/`mail.remove_rule`/`mail.restart_transport`). `mail.archive` reduces `used_mb` to 10% of *current* quota, per the `__init__`-after-`apply()` gotcha below.
- **Task 14**: the mail console tool — `tools/mail.py:MailConsole`, a `DispatchTool` overriding `target_key()` so `get-queue`/`restart-transport` target `args["host"]` instead of `args["sam"]`. Tool roster is now eight (`tools/registry.py`).
- **Task 15**: the two reference mail faults (`faults/catalog/mail.py`), bringing the catalog to thirteen. `mail.mailbox_full` is the clearest demonstration that the gate is world state — `mail.set_quota` and `mail.archive` both clear it and neither is "the" answer — and is in `session/ticket.py:WORK_STOPPING`. `mail.external_forwarding_rule` is the third escalate-correct fault, and the three are escalate-correct for three *different* reasons: authorisation (`ad.offboarded_reactivation`), hardware (`endpoint.failing_disk`), and acting-being-itself-the-mistake (this one). Both link the previously orphaned `mail-cannot-send-or-receive` KB article. `escalation_evidence` names `mail.rules` explicitly even though `tier2.py` would fall back to `diagnostic_path()` anyway — the fault is stating what tier-2 wants quoted, not relying on a default. The module itself came from PR #9, which implemented this task in parallel; this branch kept it and fixed the `is_present()` gate (see the table below).
- **Task 16**: end-to-end coverage for every Phase 2a surface (`tests/test_end_to_end.py`) — a cascade worked through HTTP (three tickets, one `restart-spooler`, three clean closes), a bounced escalation recovered, both mail faults (the resolvable one and the escalate-correct one), and a full pass with distractors seeded proving they are never blamed on the technician. `HTTP_FIX` is now guarded by set *equality* against the non-escalate-correct roster in both directions, plus a check that every entry names a command the tool actually registers.

**Phase 2b groundwork** (the three questions its plan said to settle before Task 1) is done: the estate grew to 20 users / 10 workstations, the drill gained a fixed eight-hour shift, and difficulty — rather than placement count — now drives which fault gets dealt. Details in `docs/superpowers/plans/2026-08-14-phase-2b-catalog.md` under "Settled before Task 1".

**Phase 2b's catalog has landed.** Eighteen new faults took the catalog from
thirteen to **thirty-two** (a nineteenth, `ad.cached_credentials_expired`, landed
on `main` in parallel — see the collision note below). The automated conformance
harness covers all 32 faults. The December 28 live LM Studio check sampled one
ticket in each of the five domains. The current catalog:

| | Count | Notes |
| --- | --- | --- |
| faults | 32 | identity 8, network 6, printing 6, endpoint 6, mail 6 |
| difficulty spread | 5 / 14 / 10 / 3 | across 1–4; ~69% of dealt tickets are routine |
| cascades | 5 | printing 3, network 1, mail 1 |
| escalate-correct | 4 | one per reason, no two alike |
| distractors | 11 | ratio-guarded against the fault count |
| KB articles | 15 | no orphans in either direction |

The load-bearing facts a later session needs, beyond what the per-fault modules
say themselves:

- **The machinery landed first, on its own commit.** Most 2b faults could not be
  expressed against the Phase 2a world, so `ServiceState.DISABLED`, nested
  groups, `Machine.proxy_server` / `last_domain_sync` / `clock_offset_minutes` /
  `processes`, `Printer.jobs`, `Mailbox.delegates`, `MailSystem.autodiscover_host`
  / `distribution_lists` and `Network.netmask` all arrived together, with six new
  reads and sixteen new actions. Read that commit before adding a fault that
  needs new world state.
- **The environment routes packets now.** `_reachable()` in `env/simulated.py` is
  what makes the four network faults four *different* tickets rather than four
  spellings of "the internet is broken": on-subnet traffic needs no router, and
  anything else needs a gateway that is inside the machine's own subnet *as the
  machine computes it, wrong mask included* and is the address the site's router
  actually answers on. `_resolve()` additionally requires a running `Dnscache`
  and a reachable resolver. The four signatures are in the network commit
  message; they are the thing to preserve if that function is ever touched.
- **Difficulty is a frequency decision, and the test that says so changed
  shape.** `test_easier_faults_are_dealt_more_often` was asserting two different
  claims at once. Share-of-draw *per difficulty level* is `weight × how many
  faults sit at that level`, so it moves whenever the catalog grows — writing a
  fourth difficulty-3 fault failed a test about weighting. The mechanism claim is
  now per fault (`test_an_easier_fault_is_dealt_more_often_than_a_harder_one`,
  true at any catalog size) and the composition claim is separate
  (`test_the_catalog_deals_mostly_routine_tickets`), which is the one a
  badly-chosen difficulty should fail.
- **Two new placement kinds, and printer placements now come in two shapes.**
  `Placement.kind` gained `"list"` (a mail distribution list) and `"group"` (a
  directory group). A bare printer name means the *device* and every machine that
  has it; `HOST/PRINTER` still means one workstation's installation. Anything
  placed on a list, a group, or a server must declare its own `reporters()` —
  nothing about those resolves to a person the way `Machine.assigned_to` does,
  and `resolved_reporters` otherwise comes back empty and nobody gets the ticket.
- **Escalation has exactly one path.** The unreviewed "Escalated" option is gone
  from the close dropdown *and* refused by `web/routes/close.py`. It skipped
  `review_escalation`, so it never bounced a fixable fault and produced a report
  with no `tier2_note` — the only place `Fault.escalation_reason` is ever spoken
  (convention 20). Four escalate-correct faults made that stop being cosmetic.
- **Mail invariants exist and are reachable.** A deleted mailbox and a quota set
  below current usage are both collateral damage. `mail.remove_mailbox` exists so
  the first is reachable at all: an invariant nobody can trip teaches nobody
  anything. Adding it also made a previously-unreachable raise reachable — see
  the deviation table.
- **`~/.vitsc/sessions.sqlite3` outlives the process, so `Store` rows carry a
  `session_id`** and reads are scoped to the run that wrote them. Before this the
  shift summary counted previous shifts: four tickets closed read as seven. No
  timestamp could have separated them, because the simulated clock restarts at
  09:00 every session.
- **Two sessions built a cached-credentials fault in parallel** (convention 23,
  second occurrence after Phase 2a's Task 15). `ad.cached_credentials_expired`
  landed on `main` while this work was in flight. Both were kept, because they are
  mechanically different faults about the same relationship: *that* one stops
  `Netlogon`, so the person is signed in and cut off from drives, printers and
  mail while `ad get-user` reads clean; *this* one leaves the machine's cached
  credential older than the password, so the new password is rejected locally and
  the old one still works. The one on this branch was renamed
  `ad.password_change_not_cached` — naming it for its mechanism, because two ids
  both reading `cached_credentials_*` are indistinguishable in an after-action,
  and the unmerged one is the one to move.

`tests/conftest.py` clears the `VITSC_*` variables (`VITSC_PERSONA`, `VITSC_BASE_URL`, `VITSC_MODEL`, `VITSC_DB`) for every test. Now that `AppSession.build` and `__main__.py` read the environment, a developer with `VITSC_PERSONA=lmstudio` or `VITSC_DB` exported would otherwise point the suite at a local model or a custom database; the Global Constraint that the suite passes with nothing on localhost is enforced there rather than left to habit.

## Commands

```bash
uv sync                                    # install deps (Python 3.12+, uv required)
uv run pytest                              # run the full suite (CI runs this)
uv run pytest tests/test_catalog.py        # just the fault conformance harness
uv run pytest -k account_locked            # run tests matching a name/id
uv run pytest "tests/test_catalog.py::test_fault_conforms[ad.account_locked@m.alvarez]"  # one case

uv run pylint src                          # lint the package (CI runs this)
uv run pylint tests \
  --disable=redefined-outer-name,unused-variable,protected-access,use-implicit-booleaness-not-comparison
```

No model or network access is needed to run the suite.

**Read pylint's exit code, not its score.** A single message still leaves the
rating at `10.00/10` when the codebase is large enough for one finding to round
away, and pylint exits 8 regardless. `uv run pylint src | tail -3` therefore
prints a clean-looking rating line for a run that CI fails — which is exactly how
a `too-many-branches` finding reached CI on the Phase 2b branch. Run it without a
pipe, or check `$?`; `| tail` discards the exit status too.

Lint runs as two commands so `src/` keeps the stricter rule set; the four
disabled checks are pytest idioms that only ever fire in tests (a fixture
argument shadowing its fixture, unused halves of an unpacked setup tuple,
asserting on internals, and `== []` where the empty list is the point). Every
other disabled check, with its reason, is in the `[tool.pylint.main]` /
`[tool.pylint.design]` / `[tool.pylint."messages control"]` sections of
`pyproject.toml`; a handful of narrow `# pylint: disable` comments sit inline
where pylint cannot infer the code (the `getattr` dispatch in
`env/simulated.py`, pydantic's `default_factory` in `tools/base.py`). Prefer
fixing a finding or suppressing it at its own line over adding to the global
list.

## Core design principle

**Tools read world state. They never read the fault.** A fault mutates the `World`; tools only ever call `env.read()` / `env.execute()`; a resolution mutates the world back; a fault's own `is_present()` is what decides whether it's fixed. Nothing anywhere branches on "if fault X is active." This is what makes multiple fix paths valid, lets harmless distractors be seeded honestly, and lets a future real-Windows-backed `Environment` slot in without touching tools or faults.

This is enforced mechanically, not just by convention. The guarantees that are proved by a test rather than trusted to a reviewer:

| Guarantee | Proved by |
| --- | --- |
| No `tools/` module imports `vitsc.faults`, `vitsc.world`, or `vitsc.distractors` — tools go through `Environment`'s `Query`/`Action`/`Observation` types only | `tests/test_architecture.py` |
| Every fault is placeable, discoverable, solvable by each declared path, and jargon-free in its symptoms | `tests/test_catalog.py` (parametrized over fault × placement) |
| A distractor changes no fault's `is_present()`, trips no invariant, is visible through a declared query, and breaks no canonical fix | `tests/test_distractors.py` |
| No KB article names a fault's id or `canonical_title`, and every `kb_articles` link resolves | `tests/test_kb.py` |
| A fault's `leak_terms` never reach a model prompt — they exist for `scrub()` only | `tests/test_persona_binding.py:test_leak_terms_never_reach_the_prompt` |
| Every non-escalate-correct fault is fixable through the real HTTP surface, and the fix table has no stale or wrong entries | `tests/test_end_to_end.py` |
| How often a fault is dealt depends on its `difficulty` and not on its placement count | `tests/test_queue.py` |
| The estate is the size Phase 2b settled on, and every workstation is as complete as the original six | `tests/test_world_seed.py` |
| No KB article is unlinked and no fault is unarticled — orphans in *either* direction | `tests/test_kb.py:test_no_orphans_in_either_direction` |
| The distractor count scales with the catalog, and every distractor has somewhere to land | `tests/test_distractors.py` |
| Every field of `Baseline` is carried through `forgive()` — a forgotten one makes its invariant silently inert | `tests/test_queue.py:test_forgiving_nothing_leaves_every_baseline_field_intact` |
| `HTTP_FIX` has a step for every action of a fault's canonical path, so a multi-step repair cannot be half-posted | `tests/test_end_to_end.py` |
| Escalation is reachable only through the reviewed flow, by click *and* by crafted request | `tests/test_web_close.py` |
| One session's closed tickets are not counted in another's shift | `tests/test_store.py` |

**Gotcha:** the conformance harness constructs `SimulatedEnvironment(broken)` *after* calling `fault.apply()`, never before. Any per-machine value an `Environment` caches at `__init__` time from mutable `World` state will see the already-faulted value, not the original — this bit `machine.renew_dhcp` (fixed by giving `Machine` a separate `dhcp_reserved_ip` field that faults never touch, distinct from the mutable `ip`). When adding a fault that nulls/clears a field a resolution needs to restore, give the restorable value its own fault-immune field rather than deriving it at Environment construction.

**Second gotcha, added in 2b:** a new field on `Baseline` is not finished when
`capture_baseline()` and `check_invariants()` handle it. `session/queue.py:forgive`
rebuilds the `Baseline` by naming every field, so one left out there silently
defaults to empty on every arrival — the invariant never fires in a real session
and its own unit tests keep passing. Both mail invariants shipped in that state
for a commit. `test_forgiving_nothing_leaves_every_baseline_field_intact` is the
guard; a `check_invariants` test on its own is not sufficient coverage for a new
invariant.

## Architecture

Layered, each layer written once against the layer below's protocol:

```
session (queue, ticket, grading, afteraction, tier2, store)
  │  never branches on a fault id — asks is_present() against the world
tools (ad, ps, net, eventlog, printing, remote, kb, mail)      persona
  │  env.read(Query) / env.execute(Action)                       │  card + symptoms only
Environment protocol  ← the swap point (vitsc/env/base.py)       │  never a World or Fault
  │
SimulatedEnvironment  ← v1 backend, in-memory World (vitsc/env/simulated.py)
  │  reads/writes self.world only
World (Organization, Machine, Printer, Share, Network, MailSystem)  ← vitsc/world/models.py
  ▲                                    ▲
fault catalog                    distractor catalog
(vitsc/faults/catalog/*)         (vitsc/distractors/catalog.py)
  applies mutations via a          applies harmless anomalies
  Placement; is_present() is       before the baseline is captured;
  the pass/fail gate               has no is_present() at all
```

The `kb` tool is the one exception to "a tool wraps the environment": it reads
`vitsc.kb` (static Markdown under `src/vitsc/data/kb/`) rather than world
state, so it is a plain `Tool` and not a `DispatchTool`.

- **`vitsc.world`** — pydantic entities (`World`, `ADUser`, `ADGroup`, `Machine`, `Printer`, `PrintJob`, `Process`, `Share`, `Network`, `MailSystem`, `Mailbox`, `DistributionList`), the `company.yaml` seed loader (`world/seed.py`, always returns a healthy world — faults are what break it; the estate is 20 users and 10 workstations, so half the org shares a terminal and a machine-placed fault is not a user-placed fault under another name), and invariant checking (`world/invariants.py`: a `Baseline` captured *after* faults are applied, so only *collateral* damage from a bad fix trips it, never the fault itself being present; the mail pair — a deleted mailbox, a quota set below usage — landed in 2b once there were mail faults to test it against). Two Phase 2b subtleties: **group membership is asked two ways on purpose** — `groups_of()` is direct membership, which is what `MemberOf` shows on the account, while `is_member()`/`effective_members()` follow nesting, which is what a file server asks; noticing the difference is `ad.nested_group_membership`'s whole diagnosis. And **`Network.netmask` is derived from `subnet` rather than stored**, for the same reason `Machine.dhcp_reserved_ip` exists beside `ip`: a fault that rewrites a machine's mask must not be able to rewrite the value a repair restores it to.
- **`vitsc.env`** — the `Environment` protocol (`read`/`execute`/`snapshot`/`restore`) and `SimulatedEnvironment`, which dispatches `Query.kind`/`Action.kind` strings (e.g. `"ad.user"`, `"machine.renew_dhcp"`) to `_read_*`/`_do_*` methods by name via `getattr`. Adding a new query/action kind means adding a matching `_read_<kind>`/`_do_<kind>` method (dots become underscores). Phase 2b gave it a **routing model**: `_reachable()` decides whether a packet gets anywhere (on-subnet needs no router; otherwise the gateway must be inside the machine's own subnet as the machine computes it — wrong mask included — *and* be the address the site's router answers on), and `_resolve()` additionally requires a running `Dnscache` and a reachable resolver. That is what makes a wrong mask, a wrong gateway, a dead resolver, a disabled DNS client and a stale proxy five distinguishable tickets instead of five spellings of one. A machine on an APIPA address consequently has no route at all, which is what `ipconfig` already rendered as a blank gateway.
- **`vitsc.faults`** — the `Fault` protocol (`vitsc/faults/base.py`): `placements()` finds valid targets in a `World`, `apply()` mutates it, `is_present()` is the single source of truth for both "is it broken" and "was it fixed", `symptoms()` returns only what a non-technical user could perceive (must contain no leaked jargon — see below), `diagnostic_path()` declares which queries should reveal it, `canonical_resolutions()` is documentation/test fixture only, never the pass/fail gate. The protocol grew in Phase 2a (`kb_articles`, `escalation_is_correct`/`escalation_reason`/`escalation_evidence`, `reporters()`); `FaultBase` carries the defaults for every optional member so the ten pre-2a faults conform without ten copy-pasted stubs, and a new fault that overrides nothing still satisfies the protocol. `reporters()` returning a list is what makes a fault a *cascade* — one placement, several tickets. New faults self-register via `register()` in `vitsc/faults/registry.py` at import time; `catalog/__init__.py` is what triggers that registration. The catalog is thirty-two faults across five domains: identity (8), network (6), printing (6), endpoint (6), mail (6). A fault's `leak_terms` are matched by `persona.client.scrub()` anchored at a word *start*, so a term catches its own inflections (`"lock"` → "locking") without firing on words that merely contain it (`"lease"` does not match "please"); write a term with a trailing space (`"ad "`) to mean the whole word only.
- **`vitsc.distractors`** — the `Distractor` protocol (`distractors/base.py`) and an eleven-entry catalog, sized by a *ratio* to the fault count rather than a fixed number: the same handful of anomalies against thirty-two faults stops being noise and becomes a tell a technician learns to skip. Deliberately a *narrower* contract than `Fault`: no `is_present()`, no `symptoms()`, no `canonical_resolutions()`, no `escalation_is_correct`. A distractor is world noise that is never anybody's ticket, applied by `session/queue.py:seed_distractors()` *before* `capture_baseline`, so it can never be mistaken for the technician's collateral damage. Its `note` is what the after-action quotes to name it as pre-existing.
- **`vitsc.kb`** — the original-content knowledge base: `kb/models.py:Article`, `kb/loader.py:load_articles()`, and fifteen hand-authored Markdown articles under `src/vitsc/data/kb/`, with no orphans in either direction (see the guarantees table). Articles are procedural ("check the mailbox against its quota"), never answer keys — a test proves no article names a fault's id or title. `Fault.kb_articles` links a fault to the articles that would have helped, which the after-action renders as read/unread.
- **`vitsc.tools`** — seven thin `DispatchTool` subclasses (`vitsc/tools/base.py`), plus the plain-`Tool` `kb` described above, that map command names to read/write `Query`/`Action` kinds and render output in the shape of the real utility (e.g. `Get-ADUser`-style field dumps, `ipconfig`-style block). Every call is logged to a `ToolLog`, which is what `session/grading.py` reads for tool efficiency and whether the technician looked before touching — so `mutating` on a `ToolCall` must stay honest (a rejected call that never reached the environment is not a mutation). `PowerShellConsole` is a *defined* command set, not a parser — anything outside it returns the same `CommandNotFoundException` text the real shell would, deliberately, rather than faking a general shell.
- **`vitsc.persona`** — the `Persona` protocol (`persona/models.py`) plus `PersonaCard` (built from an `ADUser` by `persona/personas.py:card_for`, seeded off `sam` so a person's mood/literacy is stable across sessions) and `TemplatePersona` (`persona/templates.py`), the model-free fallback. A persona's signatures take only a card and a `UserSymptoms` — never a `World` or a `Fault` — which is leak-prevention layer 1, enforced structurally. `TemplatePersona` keyword-matches the technician's question onto a symptom field and deflects everything else; it is what the whole test suite uses, so nothing downstream can depend on a model being loaded. `LMStudioPersona` (`persona/client.py`, constructed from `persona/config.py` when `VITSC_PERSONA=lmstudio`) talks to an OpenAI-compatible endpoint on `localhost:1234` and adds leak-prevention layers 2 (`persona/prompts.py` forbids guessing a cause) and 3 (`scrub()` against the fault's `leak_terms`, one retry with a nudge, then deflect). Every failure path — model down, slow, absent, or leaking twice — returns `TemplatePersona` output and sets `degraded`; the drill stays fully playable with nothing running locally, and `openai` is imported lazily inside `make_client()` so the suite never touches it.
- **`vitsc.session`** — `session/shift.py` is the fixed eight-hour shift: `Shift` (simulated 09:00–17:00, eight real minutes at one sim-minute per second) and `build_shift_report()`, which sums the day from the *store's* rows so the summary cannot disagree with the history page — `unresolved` is the one exception and comes from the live queue, because a ticket nobody closed was never written to the store. The shift gates `SessionQueue.tick()` only: arrivals stop, tickets already open stay workable, and `open_for()`/`open_cascade()` are unaffected. `session/ticket.py` holds `Ticket` (the whole record of one job: persona, symptoms, chat, tool calls, actions, disposition), `Priority`/`SLA_MINUTES`, and `priority_for(fault, user)`, the system's triage call that the player's `user_priority` is graded against. This is the first layer that knows a fault *id*, but only as an opaque string — grading still asks `is_present()` against the world rather than trusting the ticket. `Ticket.close()` takes an explicit `at`, because SLA timing runs on the simulated `world.clock`, never wall time. `session/queue.py`'s `SessionQueue` is the scheduler: it picks an unheld, not-already-present fault+placement, applies it, and opens a ticket whose text came from the persona. **It picks the fault first, weighted by `DIFFICULTY_WEIGHTS` (5/4/3/2/1), then a placement uniformly** — `choose_fault_and_placement()`. Drawing uniformly from `(fault, placement)` pairs, as it did before Phase 2b, weighted every fault by how many targets it happened to have: the catalog's only cascade has one placement and a mailbox fault has twenty, so the cascade was dealt twenty times less often for no reason anyone chose. A fault's `difficulty` is therefore load-bearing — it is a frequency decision as much as a hardness one — and `placements()` no longer controls how often a fault comes up. Its `baseline` **accumulates** rather than re-snapshotting — `forgive()` excuses only the delta the newly applied fault made, so a technician's collateral damage from an earlier ticket stays visible for the rest of the session instead of being laundered by the next arrival. `session/tier2.py:review_escalation()` is the deterministic simulated tier-2 — template-driven and model-free for the same reason `TemplatePersona` is — judging *ownership* before evidence, so a fixable fault is bounced back however well the note is written. `session/grading.py` and `session/afteraction.py` close the loop: `grade_ticket()` asks `is_present()` and `check_invariants()` (never "did they use the canonical fix"), and `build_after_action()` names the root cause the player was never told, binds the fault's `diagnostic_path` into a shortest path, and picks a verdict from what the technician *did* — `Disposition` and `fault_cleared` separately, not from `disposition_correct`, which folds both together.

**Two clocks, deliberately.** `Ticket.opened_at` / `closed_at` and `world.clock` are simulated time and drive SLA. `ToolCall.at` and `ChatTurn.at` are wall clock (`datetime.now(UTC)`, timezone-aware) and exist only to order chat against tool calls for `questions_before_first_mutation`. Do not set `ChatTurn.at` from `world.clock` — mixing naive and aware datetimes raises at comparison time, and the two measure different things.

## The conformance harness

`tests/test_catalog.py` is parametrized over every registered fault × every placement it declares (`fault.id@placement.key`). For each case it mechanically proves: absent before `apply()` and present after; the declared `diagnostic_path` actually surfaces something and actually differs from the clean world; every `canonical_resolutions()` path drives `is_present()` false with zero invariant violations; and `symptoms()` contains none of the fault's own `leak_terms` and none of the shared `JARGON` set (dns, dhcp, active directory, lockout, etc — the player is meant to diagnose the mechanism, not read it off the ticket). A new fault gets full coverage from this harness with no new test written — just register it correctly.

When adding a fault, the Phase 1 plan (deleted; see the top of this file for how to recover it) has the task-by-task detail for the original catalog entries; `catalog/identity.py`'s `AccountLocked` is the reference example for the shape (placements/apply/is_present/symptoms/diagnostic_path/canonical_resolutions).

## Where the code deliberately diverges from the plan

The plan contains full code listings. Tasks 10–14 were implemented from them, but the following places are **intentionally different** and should not be "corrected" back to the plan's text. Each was verified against the real catalog before changing.

| Where | Plan said | Why the code differs |
| --- | --- | --- |
| `persona/client.py:scrub` | substring match on `leak_terms` | `"lease" in "please"` and `"ad " in "bad "` — a plain-English reply got discarded as a leak. Now anchored at a word start, with a trailing space meaning whole-word. |
| `persona/templates.py:_quoted_error` | always wrap as `It says "…"` | `ad.account_locked`'s `error_text` already opens with "It says", so it double-prefixed. Never strips text, so the raw `error_text` stays a substring of what is spoken. |
| `session/ticket.py:WORK_STOPPING` | omitted `ad.offboarded_reactivation` | It is a can't-sign-in fault; priority tracks impact on the person, not who ends up fixing it. |
| `world/invariants.py:capture_baseline` | `allowed_dns` from `network.dns_servers` | Broke capture-after-apply for `net.static_dns_misconfig`, which reported itself as the technician's collateral damage. Now snapshots machine state like every other field. |
| `session/queue.py` baseline | re-snapshot on every arrival | Laundered the technician's mistakes: damage done on ticket 1 vanished when ticket 2 arrived. `forgive()` accumulates instead. |
| `session/afteraction.py` verdict | branched on `disposition_correct` | That flag folds in `fault_cleared`, so closing-without-fixing was reported as a wrong escalation, and the last branch was unreachable. Branches on the chosen `Disposition` now. |
| `session/afteraction.py:touched_before_asking` | `questions == 0` | True whenever nobody mutated anything, so a correct read-only escalation was accused. Requires an actual mutation. |
| `grading.py:questions_before_first_mutation` | count all tech turns if the first call was a read | Counted questions asked *after* the fix as diligence. `ChatTurn` gained an `at` stamp so the two logs interleave. |
| `web/templates/layout.html` | render an org display name from `World` | `Organization` has no `name` field, only `domain: meridian.local` — "Meridian Freight Co." is hardcoded static branding text, not derived from world data. |
| `web/routes/tools.py:run_tool` | build a `ToolCall` for the unknown-tool branch and return it | The plan's version never calls `log.record(call)` on that path, so the failed call never reaches `log.calls` and never renders — `_toolout.html` would silently show nothing instead of the "not recognized" message. Now explicitly recorded, same as every call `DispatchTool.invoke` handles. |
| `web/templates/_queue.html` | Task 16 prose: show "a truncated opening line" | Task 19's `test_a_full_ticket_can_be_worked_through_http` asserts `ticket.report_text in client.get("/").text` — the two tasks' own descriptions conflict. The queue row renders the full `report_text`, not a 60-char slice of `symptoms.opening`. |
| `web/routes/events.py` | advance `world.clock` inline in the per-connection `stream()` loop | A first pass did this directly, but every open SSE connection (a second browser tab, an `EventSource` reconnect) runs its own copy of that loop against the same shared clock, so N connections made time run N times too fast. `AppSession.last_tick_at` plus `advance_clock_if_due()` now guard the increment so it happens at most once per real second regardless of connection count — caught by automated PR review, not the original test suite (see `tests/test_web_events.py`). |
| `web/templates/_ticket.html` / `_queue.html`: `report_text` | mark `report_text \| safe` to preserve embedded quotes | Rendering unescaped output was an XSS opening: `AppSession.build()` accepts any `Persona`, and a future model-backed one (`LMStudioPersona` already exists) could return markup that `\| safe` would let the browser execute. `report_text` is now autoescaped like everything else; tests compare against `markupsafe.escape(text)` instead of the raw string. Caught by automated PR review. |
| `tests/test_end_to_end.py` | resolve each fault via `session.env.execute()` directly | The only real HTTP tool call was a fixed `ad get-user` read, so the test's own claim — "proof that a full ticket can be worked start to finish through the HTTP surface only" — didn't hold for the repair step. `resolve_via_http()` now posts the fault's canonical fix through `POST /ticket/{id}/tool` via a `HTTP_FIX` command table, with a second test asserting every non-escalation fault has a table entry. Caught by automated PR review. |
| `tests/test_persona_binding.py`: leak-terms-in-prompt check | assert each leak term is absent from the prompt as a raw substring | The prompt legitimately carries the fault's own `error_text`, and `ad.account_locked`'s ends "contact my system administrator" — the `"ad "` term matched inside "administrator", failing a prompt that leaks nothing. Now asserts `scrub(prompt, leak_terms) is not None`: the same word-start-anchored rule layer 3 applies, and the one the conformance harness already proves symptom text satisfies. |
| `persona/client.py`: `LMStudioPersona.degraded` | `for_fault` returns "a new instance sharing the client, model and fallback"; `degraded` stays a plain instance attribute | After Task 1 every model call goes through a *binding*, never the persona `SessionQueue` holds — so a per-instance flag records an outage on an object nothing reads, and Task 2's banner (`AppSession.degraded` → `queue.persona.degraded`) would stay dark through one. The flag is now a `_Degradation` holder passed to each binding by reference, so degradation travels back to the origin while leak terms stay per-ticket. |
| `persona/client.py:make_client` | `OpenAI(base_url=..., api_key=...)` with no transport settings | The module docstring promises a model that is "down, slow, or absent" degrades gracefully, but the openai SDK's default timeout is 600s — a wedged LM Studio would hang the page for ten minutes rather than fall back. `make_client` now sets `REQUEST_TIMEOUT_SECONDS` (30s) and `TRANSPORT_RETRIES` (0): the persona layer's fallback *is* the retry strategy, so retrying underneath it only delays the inevitable. |
| `web/templates/layout.html`: degraded banner | "render a banner in `layout.html` when it is true" | Rendered at page load only, the banner would almost never appear: degradation starts mid-session, and in an HTMX app the next full page load may never come. The element is always rendered (`hidden` when healthy) and the existing SSE handler in `base.html` toggles it, so `events.py`'s payload carries `degraded` too. |
| `web/routes/events.py`: `build_payload` | payload dict built inline in the `stream()` loop | Asserting on the new `degraded` field meant driving `/events` through `TestClient`, and the stream loop never terminates — the test hung rather than failed. The payload builder is now a module-level function, matching how `advance_clock_if_due` was already split out of the same loop for the same reason, and `tests/test_web_events.py`'s existing habit of testing that route's pieces directly. |
| `env/simulated.py:_read_share_access` | plan silent on this; not in Task 4's stated file list | Task 4's `drive.stale_mapping` distractor is the first thing ever to put a value in `machine.mapped_drives` that isn't a key in `world.shares` (the point of a *stale* mapping). The old code indexed `world.shares[...]` directly, which would raise `KeyError` — an unhandled 500 — the moment a player ran `Get-PSDrive -Name Z:` against a seeded machine, since `PowerShellConsole.target_key` passes whatever drive letter the player types straight through. Now a missing share renders the same "network path was not found" text the DNS-failure branch already uses, which is also what real Windows shows for a mapping whose target no longer resolves. |
| `tests/test_catalog.py:test_v1_catalog_is_complete` | plan silent on this; not in Task 7's stated file list | The name predates Phase 2a and enumerates a fixed 10-fault set. `print.server_spooler_stopped` registers like any other fault and is picked up by the parametrized conformance tests automatically, but this one test hardcodes the whole id set and would otherwise fail the moment an 11th fault exists — it now includes the new id, with a comment noting the name is historical rather than a hard boundary. Task 15's two mail faults hit the same hardcoded set and are now included too. |
| `tests/test_catalog.py:test_exactly_two_faults_are_escalate_correct` | plan silent on this; Task 15 adds a third escalate-correct fault | `mail.external_forwarding_rule` (Task 15) is escalate-correct for a reason distinct from the existing two, so the count and the assertion both grow to three. Renamed `test_exactly_three_faults_are_escalate_correct` rather than leaving a stale "two" in a now-three-item assertion. |
| `tests/test_end_to_end.py:HTTP_FIX`/`TARGET_FIELD` | Task 16's stated file list, not Task 15's | Every prior escalate-incorrect fault has kept this table current in the same task that registers the fault (`print.server_spooler_stopped` already has an entry despite Task 16's own text listing it as something still to add) — the guard test fails immediately otherwise, since it iterates `all_faults()`. `mail.mailbox_full` → `("mail", "set-quota")` / `"sam"` added here, consistent with that precedent; Task 16 still owns the new cascade/tier-2/mail/distractor end-to-end tests themselves. |
| `tests/test_grading.py:test_every_fault_produces_a_report_with_a_bound_shortest_path` | plan silent on this; not in Task 7's stated file list | Predates cascades: it derived the ticket's `sam` from `placement.kind == "user"` else `assigned_to`, which is `None` for a print server placement and raised `KeyError: None` indexing `world.org.users`. Now uses `session/queue.py:resolved_reporters(world, fault, placement)[0]`, the same resolution the scheduler itself uses, which covers both the single-reporter case and a cascade fault's own `reporters()`. |
| `session/tier2.py:review_escalation` | "Tier-2 judges two things, in this order: 1. Is the note usable? ... 2. Does this belong to tier-2 at all?" | The plan's own worked examples contradict that stated order: `test_a_fixable_fault_is_bounced_back` escalates `ad.account_locked` with a note that names no evidence at all ("please fix") and still expects the *scope-boundary* bounce text, not the *evidence-missing* one. Checking ownership (`escalation_is_correct`) first reconciles every example: a fixable fault is bounced regardless of note quality, and the evidence check only ever gates the accept path for a fault that genuinely belongs to tier-2. |
| `tests/test_web_escalate.py`: leak-terms-in-bounce-text check | assert each leak term is absent from the whole response body as a raw substring | The bounce response embeds the full `_ticket.html` (chat, priority form, tools `div` with `hx-trigger="load"`, both action buttons), and a stripped term like `"ad"` is a substring of ordinary template chrome ("already", "load") that has nothing to do with leaking the cause — the exact false-positive class `persona/client.py:scrub()` exists to avoid. The test now asserts `scrub(bounce_text, fault.leak_terms) is not None` against the tier-2 response text itself (`ticket.chat[-1].text`), the same check `test_persona_binding.py` already uses for the analogous prompt-leak problem. |
| `tests/test_kb.py` | `import vitsc.faults.catalog  # noqa: F401` at module scope, to trigger fault registration | `all_faults()` (`faults/registry.py`) already imports `vitsc.faults.catalog` internally on every call — every other test module in the suite relies on that self-registration rather than a standalone import. The plan's explicit import was therefore genuinely unused and pylint flagged it (`unused-import`); dropped rather than suppressed, matching this file's own preference for fixing a finding over adding to the disable list. |
| `session/afteraction.py:AfterAction.kb_suggestions` | `list[str]` | Rendered `| safe` in `_afteraction.html`, unlike `report_text`'s autoescaping (see the `report_text` row above). Not a contradiction: `report_text` can originate from a persona — user-adjacent, untrusted text — while every `kb_suggestions` string is built in `afteraction.py` itself from `fault.kb_articles` (static catalog data) and `Distractor.note` (static catalog data), never from a ticket, a chat turn, or model output. Marking trusted, locally-authored HTML `| safe` is not the vulnerability that motivated the `report_text` fix. |
| `env/simulated.py:_do_mail_set_quota` | plan silent on the exact wording; not in Task 14's stated file list | Task 14's own test (`test_a_missing_parameter_is_reported_not_raised`) asserts the tool-level rejection names `quota_mb`, the args-dict key the player actually types. The env layer's error originally read `-ProhibitSendQuota must be a number.` (the real cmdlet's parameter name) and never contained that substring. Changed to `-quota_mb must be a number.` — the args key, not the PowerShell-native name — since `MailConsole` passes that key straight through with no renaming in between. |
| `faults/catalog/mail.py:ExternalForwardingRule.is_present` | the plan, and PR #9 as merged, gate on "any rule forwarding outside `meridian.local`" | `apply()` sets the mailbox-level `forwarding_smtp` as well as the rule (the plan says so, and `mail.mailbox` renders `ForwardingSmtpAddress`), but no action in `env/simulated.py` clears it. A rules-only gate therefore let `mail.remove_rule` drive `is_present()` false on a mailbox that was still redirecting every message out of the company. The gate now covers both halves, so removing the visible rule leaves the fault present — which is the lesson the fault exists to teach. |
| `faults/catalog/mail.py:ExternalForwardingRule.canonical_resolutions` | plan silent; PR #9 as merged declares a `mail.remove_rule` path | Follows from the row above: with the gate covering `forwarding_smtp`, no sequence of existing actions clears the fault, so the honest declaration is `[]` — the same escalate-correct-plus-empty-resolutions encoding `endpoint.failing_disk` already uses, and the branch `tests/test_catalog.py` already carries for it. |
| `env/simulated.py:_read_mail_rules` | plan silent; a Task 13 file, not in Task 15's stated file list | The `ForwardTo` column was a fixed `:<28`, which does not pad a value wider than itself — the first realistic forwarding address ran straight into `DeleteMessage` with no separating space (`...@mailrelay-secure.exampleTrue`). Nothing had exercised it: the only rule in any prior test was `x@example.com`. Widths are now sized from the content, the way `Format-Table` does. Found by driving the tool live, not by the suite. |
| `session/ticket.py:accept_escalation` | Task 9: `accept_escalation(at)` closes the ticket | The bounce path records tier-2's words (`reopen(text)`); the accept path discarded them. `Fault.escalation_reason` is spoken in exactly one place — `tier2.py`'s acceptance string — so an accepted escalation, the *correct* disposition for three faults now, taught the player nothing about why it was not theirs. `accept_escalation(text, at)` now appends the tier-2 turn, `AfterAction.tier2_note` carries it, and `_afteraction.html` renders it autoescaped (it is static catalog text, but unlike `kb_suggestions` it arrives via a `ChatTurn`, so it is escaped like any other). |
| `tests/test_end_to_end.py`: `HTTP_FIX` | Task 16 adds the `mail.mailbox_full` entry | `test_every_resolvable_fault_has_an_http_fix_mapped` fails the moment the fault registers, so deferring the one-line entry to the next task would leave the suite red in between. Added with the fault instead. |
| `tests/test_catalog.py:test_exactly_two_faults_are_escalate_correct` | plan silent; not in Task 15's stated file list | Hardcodes the escalate-correct roster, the same shape as `test_v1_catalog_is_complete`. Renamed to `..._three_...` and extended, with the docstring now naming the one-reason-each rationale so the next addition has to justify itself rather than pad the set. |
| `tests/test_end_to_end.py:test_every_resolvable_fault_has_an_http_fix_mapped` | Task 16: "the existing guard must keep proving that only escalate-correct faults are absent from the table, not merely that the table is non-empty" | Containment in one direction did not do that: it caught a *missing* entry but not an entry for a fault that no longer exists, nor an escalate-correct fault wrongly listed. Now `set(HTTP_FIX) == {resolvable ids}`, which fails in both directions, with `test_every_http_fix_names_a_real_command_and_target_field` covering the other way an entry can be wrong — present, but naming a command the tool does not register or a command with no `TARGET_FIELD`. |
| `tests/test_end_to_end.py`: a fifth Task 16 test | Task 16 lists four tests, `test_a_mail_ticket_can_be_worked_through_http` among them (body elided as `...`) | The mail slice is two faults with *opposite* correct dispositions, and one test can only exercise one of them. `test_an_escalate_correct_mail_ticket_is_accepted_through_http` covers the other, and is the only end-to-end proof that `escalation_reason` now reaches the rendered report — the Task 9 defect fixed alongside Task 15. |
| `session/queue.py:open_ticket` | Phase 1: `rng.choice(candidates)` over `(fault, placement)` pairs | That weights each fault by its placement count, which is an accident of the estate rather than a decision: the cascade (one placement) was dealt twenty times less often than a mail fault (twenty). Now picks the fault first, weighted by difficulty, then a placement uniformly. Measured before and after in the commit that made the change. |
| `tests/test_queue.py`: three tests | one arrival is one ticket | Only ever true because the cascade was nearly unreachable at 0.8% of the draw. At ~9% the fixed seed deals it, and all three broke: a no-duplicate check that compared fault+placement pairs against the *ticket* count (which asserts cascades cannot happen), a tick-interval test that counted tickets, and a reporter test that called `open_one()` `MAX_ACTIVE` times and ran off the end. Tests corrected rather than the scheduler weakened. |
| `SessionQueue.__init__` | positional parameters throughout | `shift_ends_at` took the queue past pylint's positional-argument limit. Fixed by making `distractor_count` and `shift_ends_at` keyword-only — better API design regardless of the linter, and every call site already passed them by name — rather than bumping a second design limit. |
| `faults/base.py:_printer_key` | plan silent; predates device-level printer placements | Split `at.key` on `/` and took index `[1]` unconditionally. Phase 2b's printing faults place on a bare printer name, so `_sentinels` — which computes every sentinel eagerly for every `bind()` — would have raised `IndexError` on the first resolution. Both printer helpers now accept either shape. |
| `session/queue.py:reporter_sam` | printer placements "carry a `hostname/printer` key" | Same cause, different symptom: a bare printer name resolved to no machine, so `resolved_reporters` returned `[]` and a device-level fault opened a ticket for nobody. Resolves a bare name to the first workstation holding the printer, matching `_machine_key`. |
| `env/simulated.py:_do_printer_push_driver` | plan silent; no server-side driver action existed | An estate-wide driver fault has no canonical repair otherwise: `canonical_resolutions()` receives only a `Placement` and cannot enumerate the machines that need fixing. A server-side publish is also what a shared printer on a print server actually offers, so this is the honest model rather than a convenience. |
| `env/simulated.py:_do_machine_clear_disk` | `float(a.args.get("gb", "0"))` | A missing `-gb` returned `ok=True` having freed nothing, logging a mutation against the technician for a no-op. Now a rejection, matching `mail.set_quota`, so `DispatchTool`'s "a rejected call never reached the environment" rule keeps the grade honest. (Carried from Phase 2a's open threads.) |
| `faults/catalog/mail.py:_mailbox` | raises when the mailbox is missing, because "the world was built wrong" | True until `mail.remove_mailbox` existed. A technician who deletes a mailbox then made `is_present()` raise, turning a bad grade into a 500. `_mailbox_is_gone()` now guards each mailbox-scoped `is_present()`, which reads **still present** — the person cannot send mail now either — while the deletion is reported separately as collateral damage. `apply()` keeps the raising version, where a missing mailbox really is a malformed world. |
| `session/queue.py:forgive` | rebuild a `Baseline` naming each field | Correct as written and a trap as a pattern: a field added to `Baseline` and forgotten here defaults to empty on every arrival, so its invariant never fires in a real session while its own unit tests keep passing. Both mail invariants shipped inert that way for one commit. Every field is named now, and `test_forgiving_nothing_leaves_every_baseline_field_intact` fails if the next one is not. |
| `session/store.py:Store` | one database, unscoped reads | `~/.vitsc/sessions.sqlite3` outlives the process, so `build_shift_report()` was summing previous shifts: four tickets closed reported seven. No timestamp could separate two runs — the simulated clock restarts at 09:00 every session — so rows carry a `session_id` and reads scope to it. `all_sessions=True` keeps the cross-run view available. |
| `web/routes/close.py:close_ticket` | `Disposition.ESCALATED` reachable from the close dropdown | Phase 2a left two paths to one disposition and they were not equivalent: this one skipped `review_escalation`, so it never bounced a fixable fault and produced a report with no `tier2_note` — the only place `escalation_reason` is spoken. Removed from the template *and* refused by the route, because a template-only fix leaves the unreviewed path open to anything posting the form. |
| `tests/test_end_to_end.py:HTTP_FIX` | one `(tool, command)` pair per fault | Two Phase 2b repairs genuinely need two world changes (enable *and* start a disabled service; re-enable DHCP *and* take a lease), and `resolve_via_http` posted only the first action — so the ticket closed with the fault still present, which reads as a grading bug rather than a stale table. Now an ordered list per fault, with a guard asserting the step count matches the canonical path's action count. |
| `tests/test_end_to_end.py`, `tests/test_web_close.py` | compare `canonical_title` against rendered HTML as a raw substring | `root_cause` is autoescaped, so a title containing an apostrophe ("the site's servers") failed the positive check — and made the *negative* leak check above it pass vacuously, for exactly the titles most likely to leak. Both compare the escaped form. The mail quota invariant's message also dropped its possessive so the same trap is not re-armed in `invariants.py`. |
| `tests/test_queue.py:test_easier_faults_are_dealt_more_often` | one test asserting share-of-draw ordering by difficulty level | Two claims in one. Share per *level* is `weight × how many faults sit at that level`, so it moves as the catalog grows and a fourth difficulty-3 fault failed a test about weighting. Split into a per-fault mechanism claim (true at any catalog size) and a catalog-composition claim, which is the one a badly-chosen difficulty should fail. |
| `tests/test_cascade.py`, `tests/test_queue.py` | a fixed seed's arrival is one ticket | Only ever true while cascades were nearly unreachable. With five of them, seed 2 deals one: a "single reporter" test was asserting something about the seed, and a no-re-deal test counted a cascade's own siblings as re-deals. Both now name their fault or compare against the whole arrival — convention 24, hit twice more. |
| `src/vitsc/data/company.yaml` | four printers | Every printer was installed on some workstation, so the `printer.offline_unused` distractor had **zero placements** and its conformance cases silently vanished rather than failing. PRT-OPS-02 is a spare nobody has installed, and `test_every_distractor_has_somewhere_to_land` now catches the class. |

## Placement sentinels

`Fault.diagnostic_path()` and `canonical_resolutions()` receive only a `Placement` (kind + key), never a `World` — faults stay pure data, not closures over world state. When a query/action target needs something only `World` can resolve (a user's assigned hostname, a printer's parent machine, a share's required group, the mail server's name), the fault embeds a sentinel string (`PLACEHOLDER`, `PLACEHOLDER_MACHINE`, `PLACEHOLDER_GROUP`, `PLACEHOLDER_PRINTER`, `PLACEHOLDER_SUB_GROUP`, `PLACEHOLDER_MAIL_SERVER` in `vitsc/faults/base.py`) and the caller resolves it with `bind()` / `bind_query()` once `World` is in scope. `sub_group_name()` lives in `base.py` beside the sentinel that resolves it, because `ad.nested_group_membership` creates that group and `bind()` names it, and two copies of a naming rule is one copy too many.

**A printer placement has two shapes and the sentinels handle both**: `HOST/PRINTER` is one workstation's installation of a printer (`print.wrong_driver`), while a bare printer name is the device itself and everyone who has it (`print.printer_offline`, `print.stuck_job`, `print.driver_after_model_swap`). `_machine_key` resolves a bare name to the first workstation holding it, and `session/queue.py:reporter_sam` does the same — before Phase 2b it split on `/` unconditionally, which would have raised `IndexError` inside `bind()` and handed the ticket to nobody. The callers today are `tests/test_catalog.py` and `session/afteraction.py` (which binds `diagnostic_path()` into the report's `shortest_path`). `tests/test_grading.py` asserts every fault's report comes out sentinel-free, so a new fault that forgets to bind fails there.
