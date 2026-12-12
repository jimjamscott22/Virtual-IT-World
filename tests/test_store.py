import sqlite3
from datetime import datetime, timedelta
from random import Random

import pytest

from vitsc.env.base import Action
from vitsc.env.simulated import SimulatedEnvironment
from vitsc.faults.registry import get_fault
from vitsc.persona.personas import card_for
from vitsc.session.afteraction import build_after_action
from vitsc.session.grading import grade_ticket
from vitsc.session.store import Store
from vitsc.session.ticket import Disposition, Priority, SLA_MINUTES, Ticket
from vitsc.world.invariants import capture_baseline
from vitsc.world.seed import load_world

NOW = datetime(2026, 8, 7, 9, 0)


def closed_ticket(fault_id="ad.account_locked", fix=True, ticket_id=1, cascade_id=None):
    world = load_world()
    fault = get_fault(fault_id)
    placement = fault.placements(world)[0]
    fault.apply(world, placement, Random(0))
    env = SimulatedEnvironment(world)
    baseline = capture_baseline(world)
    if fix:
        env.execute(Action(kind="ad.unlock", target=placement.key))
    ticket = Ticket(
        id=ticket_id, fault_id=fault.id, placement=placement,
        persona=card_for(world.org.users[placement.key]),
        symptoms=fault.symptoms(world, placement), report_text="can't log in",
        system_priority=Priority.P1, opened_at=NOW, sla_minutes=SLA_MINUTES[Priority.P1],
        cascade_id=cascade_id,
    )
    ticket.close(Disposition.RESOLVED, at=NOW + timedelta(minutes=7))
    grade = grade_ticket(ticket, fault, env, baseline)
    return ticket, grade, build_after_action(ticket, fault, grade, env.world)


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "vitsc.sqlite3")
    s.init()
    return s


def test_init_is_idempotent(tmp_path):
    s = Store(tmp_path / "x.sqlite3")
    s.init()
    s.init()
    assert s.history() == []


def test_saved_ticket_appears_in_history(store):
    store.save_closed(*closed_ticket())
    records = store.history()
    assert len(records) == 1
    assert records[0].fault_id == "ad.account_locked"
    assert records[0].correct is True


def test_history_is_newest_first(store):
    store.save_closed(*closed_ticket(ticket_id=1))
    store.save_closed(*closed_ticket(ticket_id=2))
    assert [r.ticket_id for r in store.history()] == [2, 1]


def test_history_respects_limit(store):
    for i in range(1, 6):
        store.save_closed(*closed_ticket(ticket_id=i))
    assert len(store.history(limit=3)) == 3


def test_domain_stats_aggregate_by_fault_domain(store):
    store.save_closed(*closed_ticket(ticket_id=1, fix=True))
    store.save_closed(*closed_ticket(ticket_id=2, fix=False))
    stats = store.domain_stats()
    assert stats["identity"].total == 2
    assert stats["identity"].correct == 1


def test_after_action_round_trips(store):
    store.save_closed(*closed_ticket())
    assert "locked out" in store.history()[0].root_cause


def test_cascade_id_round_trips(store):
    store.save_closed(*closed_ticket(cascade_id="C1"))
    assert store.history()[0].cascade_id == "C1"


def test_cascade_id_is_none_for_a_single_ticket(store):
    store.save_closed(*closed_ticket())
    assert store.history()[0].cascade_id is None


def test_init_on_a_pre_cascade_database_adds_the_column(tmp_path):
    """A database created before Task 6 must survive `init()` being called again."""
    path = tmp_path / "old.sqlite3"
    with sqlite3.connect(path) as conn:
        conn.executescript(
            """CREATE TABLE closed_tickets (
                ticket_id        INTEGER NOT NULL,
                fault_id         TEXT    NOT NULL,
                domain           TEXT    NOT NULL,
                placement_key    TEXT    NOT NULL,
                disposition      TEXT    NOT NULL,
                correct          INTEGER NOT NULL,
                within_sla       INTEGER NOT NULL,
                elapsed_minutes  REAL    NOT NULL,
                tool_calls_made  INTEGER NOT NULL,
                tool_calls_min   INTEGER NOT NULL,
                collateral_count INTEGER NOT NULL,
                root_cause       TEXT    NOT NULL,
                verdict          TEXT    NOT NULL,
                closed_at        TEXT    NOT NULL,
                rowid_key        INTEGER PRIMARY KEY AUTOINCREMENT
            );"""
        )

    s = Store(path)
    s.init()
    s.save_closed(*closed_ticket(cascade_id="C2"))
    assert s.history()[0].cascade_id == "C2"


def test_a_new_session_does_not_inherit_an_earlier_one_s_rows(tmp_path):
    """The defect this column exists for, found by running the real app twice.

    `__main__.py` keeps one database at `~/.vitsc/sessions.sqlite3`, so every
    shift a player works lands in the same table. The shift summary sums the
    store's rows, so it was reporting an earlier run's tickets as part of today's
    — a shift where four tickets were closed read as seven. The simulated clock
    restarts at 09:00 every session, so `closed_at` cannot separate two runs and
    nothing else could either.
    """
    path = tmp_path / "shared.sqlite3"
    yesterday = Store(path)
    yesterday.init()
    yesterday.save_closed(*closed_ticket(ticket_id=1))

    today = Store(path)
    today.init()
    assert today.history() == []
    assert today.domain_stats() == {}

    today.save_closed(*closed_ticket(ticket_id=2))
    assert [r.ticket_id for r in today.history()] == [2]
    assert today.domain_stats()["identity"].total == 1
    # Yesterday's row is still there, and still yesterday's.
    assert [r.ticket_id for r in yesterday.history()] == [1]
    assert [r.ticket_id for r in today.history(all_sessions=True)] == [2, 1]
    assert today.domain_stats(all_sessions=True)["identity"].total == 2


def test_rows_written_before_the_column_existed_belong_to_no_session(tmp_path):
    """A database from an earlier release has NULL `session_id`. Those rows are
    somebody else's shift and must not be counted in this one."""
    path = tmp_path / "legacy.sqlite3"
    store = Store(path)
    store.init()
    store.save_closed(*closed_ticket(ticket_id=1))
    with sqlite3.connect(path) as conn:
        conn.execute("UPDATE closed_tickets SET session_id = NULL")

    assert store.history() == []
    assert len(store.history(all_sessions=True)) == 1


def test_main_uses_default_db_path_when_no_override_is_set():
    from vitsc.__main__ import DB_PATH, resolve_db_path

    assert resolve_db_path([]) == DB_PATH


def test_main_honours_vitsc_db_env_and_cli_flag(monkeypatch, tmp_path):
    from vitsc import __main__

    env_path = tmp_path / "env" / "custom.sqlite3"
    cli_path = tmp_path / "cli" / "override.sqlite3"
    monkeypatch.setenv("VITSC_DB", str(env_path))
    assert __main__.resolve_db_path([]) == env_path
    assert __main__.resolve_db_path(["--db", str(cli_path)]) == cli_path

    recorded = {}

    def fake_run(app, host, port):
        recorded["db_path"] = app.state.session.store.path
        recorded["host"] = host
        recorded["port"] = port

    monkeypatch.setattr(__main__.uvicorn, "run", fake_run)
    __main__.main([])
    assert recorded["db_path"] == env_path
    assert env_path.exists()
    assert recorded["host"] == "127.0.0.1"
    assert recorded["port"] == 8000


# --- per-session summaries (the career view's source) -------------------------


def insert_row(path, session_id, *, domain="identity", fault_id="ad.account_locked",
               correct=True, within_sla=True, collateral=0,
               closed_at="2026-08-07T09:30:00"):
    """One closed row written directly, so correctness, SLA and collateral can be
    set exactly rather than produced by working a real ticket."""
    with sqlite3.connect(path) as conn:
        conn.execute(
            """INSERT INTO closed_tickets (
                ticket_id, fault_id, domain, placement_key, disposition, correct,
                within_sla, elapsed_minutes, tool_calls_made, tool_calls_min,
                collateral_count, root_cause, verdict, closed_at, cascade_id,
                session_id
            ) VALUES (1, ?, ?, 'jdoe', 'resolved', ?, ?, 10, 3, 2, ?, 'cause',
                      'verdict', ?, NULL, ?)""",
            (fault_id, domain, int(correct), int(within_sla), collateral,
             closed_at, session_id),
        )


def test_shift_summaries_is_empty_for_an_empty_store(store):
    assert store.shift_summaries() == []


def test_shift_summaries_group_and_count_by_session(store):
    insert_row(store.path, "a")
    insert_row(store.path, "a", correct=False, within_sla=False, collateral=2)
    insert_row(store.path, "b")
    assert [
        (s.session_id, s.closed, s.correct, s.within_sla, s.collateral)
        for s in store.shift_summaries()
    ] == [("a", 2, 1, 1, 1), ("b", 1, 1, 1, 0)]


def test_shift_summaries_follow_row_order_not_the_simulated_clock(store):
    """Every session's clock restarts at 09:00, so a later shift can carry an
    earlier `closed_at` than the one before it. Only row order is monotonic."""
    insert_row(store.path, "old", closed_at="2026-08-07T16:00:00")
    insert_row(store.path, "new", closed_at="2026-08-07T09:05:00")
    assert [s.session_id for s in store.shift_summaries()] == ["old", "new"]


def test_legacy_rows_form_one_summary_with_no_session(store):
    insert_row(store.path, None)
    insert_row(store.path, "a")
    insert_row(store.path, None)
    legacy = [s for s in store.shift_summaries() if s.session_id is None]
    assert len(legacy) == 1
    assert legacy[0].closed == 2
