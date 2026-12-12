"""The career page: every shift in the store, through the real HTTP surface."""

import sqlite3

import pytest
from fastapi.testclient import TestClient

from vitsc.faults.registry import get_fault
from vitsc.web.app import create_app
from vitsc.web.deps import AppSession

FAULTS = {
    "ad.account_locked": "identity",
    "print.printer_offline": "printing",
    "net.static_dns_misconfig": "network",
}


def insert_row(path, session_id, fault_id="ad.account_locked", *, correct=True,
               within_sla=True, collateral=0):
    """A closed row written straight into the store, as an earlier run would
    have left it. `root_cause` carries the fault's own title on purpose: the
    page must never render that column."""
    with sqlite3.connect(path) as conn:
        conn.execute(
            """INSERT INTO closed_tickets (
                ticket_id, fault_id, domain, placement_key, disposition, correct,
                within_sla, elapsed_minutes, tool_calls_made, tool_calls_min,
                collateral_count, root_cause, verdict, closed_at, cascade_id,
                session_id
            ) VALUES (1, ?, ?, 'jdoe', 'resolved', ?, ?, 10, 3, 2, ?, ?,
                      'verdict', '2026-08-07T09:30:00', NULL, ?)""",
            (fault_id, FAULTS[fault_id], int(correct), int(within_sla), collateral,
             get_fault(fault_id).canonical_title, session_id),
        )


def build(tmp_path):
    path = tmp_path / "career.sqlite3"
    session = AppSession.build(db_path=path, seed=1)
    return path, session, TestClient(create_app(session))


@pytest.fixture
def career(tmp_path):
    path, session, client = build(tmp_path)
    insert_row(path, None, "net.static_dns_misconfig")
    insert_row(path, "s1", "ad.account_locked", correct=False, collateral=1)
    insert_row(path, "s2", "print.printer_offline", within_sla=False)
    insert_row(path, session.store.session_id, "net.static_dns_misconfig")
    return client, session


def test_career_page_renders_every_session(career):
    client, _ = career
    response = client.get("/career")
    assert response.status_code == 200
    body = response.text
    for label in ("Shift 3", "Shift 2", "Shift 1", "Before shift tracking",
                  "Domain weak spots"):
        assert label in body
    assert body.count("this shift") == 1
    assert body.index("Shift 3") < body.index("Shift 1") < body.index("Before shift tracking")
    assert 'style="--pct: ' in body


def test_career_page_never_names_a_fault(career):
    """Open mid-shift, the page must not hand the player a diagnosis."""
    client, _ = career
    body = client.get("/career").text
    for fault_id in FAULTS:
        assert fault_id not in body
        assert get_fault(fault_id).canonical_title not in body


def test_career_page_shares_the_header(career):
    client, _ = career
    body = client.get("/career").text
    assert 'class="app-header"' in body
    assert '<a href="/career" aria-current="page">Career</a>' in body
    assert body.count('aria-current="page"') == 1


def test_career_page_with_no_tickets_shows_the_empty_state(tmp_path):
    _, _, client = build(tmp_path)
    body = client.get("/career").text
    assert 'class="empty-state"' in body
    assert "career-shifts" not in body


def test_a_new_session_sees_earlier_shifts_without_a_current_marker(tmp_path):
    path, _, client = build(tmp_path)
    insert_row(path, "s1")
    body = client.get("/career").text
    assert "Shift 1" in body
    assert "this shift" not in body


def test_every_page_links_to_career(tmp_path):
    _, _, client = build(tmp_path)
    for page in ("/", "/kb", "/history", "/shift"):
        assert 'href="/career"' in client.get(page).text, page
