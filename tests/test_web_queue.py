from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from markupsafe import escape

from vitsc.web.app import create_app
from vitsc.web.deps import AppSession


@pytest.fixture
def client(tmp_path):
    session = AppSession.build(db_path=tmp_path / "t.sqlite3", seed=1)
    session.queue.open_one()
    return TestClient(create_app(session)), session


def test_index_renders_the_queue(client):
    c, session = client
    body = c.get("/").text
    assert "Meridian Freight" in body
    assert str(session.queue.active()[0].id) in body
    assert 'class="app-header"' in body
    for destination in ('href="/"', 'href="/kb"', 'href="/history"', 'href="/shift"'):
        assert destination in body
    assert "--shift-progress: 0.0%" in body


def test_queue_partial_lists_active_tickets(client):
    c, session = client
    session.queue.open_one()
    body = c.get("/queue").text
    assert body.count('class="ticket-row"') == len(session.queue.active())
    assert 'type="button"' in body
    assert "data-overdue=" in body


def test_ticket_detail_shows_the_report_but_not_the_fault(client):
    c, session = client
    ticket = session.queue.active()[0]
    body = c.get(f"/ticket/{ticket.id}").text
    # report_text is rendered HTML-escaped (it's never trusted as markup, even
    # though today's only source -- TemplatePersona -- can't produce any), so
    # compare against the escaped form rather than the raw string.
    assert str(escape(ticket.report_text)) in body
    assert ticket.fault_id not in body
    assert ticket.persona.name in body
    assert 'class="back-to-queue"' in body
    assert 'id="ticket-heading" tabindex="-1"' in body


def test_ticket_detail_404s_for_unknown_id(client):
    c, _ = client
    assert c.get("/ticket/999").status_code == 404


def test_setting_priority_records_user_triage(client):
    c, session = client
    ticket = session.queue.active()[0]
    c.post(f"/ticket/{ticket.id}/priority", data={"priority": "3"})
    assert session.queue.get(ticket.id).user_priority.value == 3


def test_no_template_leaks_the_canonical_title(client):
    c, session = client
    from vitsc.faults.registry import get_fault
    ticket = session.queue.active()[0]
    title = get_fault(ticket.fault_id).canonical_title
    assert title not in c.get(f"/ticket/{ticket.id}").text


def test_cascade_siblings_are_visibly_related_in_the_queue(tmp_path):
    from vitsc.faults.registry import get_fault

    session = AppSession.build(db_path=tmp_path / "cascade.sqlite3", seed=1)
    session.queue.open_cascade(get_fault("print.server_spooler_stopped"))
    c = TestClient(create_app(session))

    body = c.get("/").text
    assert body.count("Related incident C1") >= 2


def test_only_the_queue_link_is_marked_current_on_the_index(client):
    c, _ = client
    body = c.get("/").text
    assert body.count('aria-current="page"') == 1
    assert '<a href="/" aria-current="page">Queue</a>' in body


def test_index_renders_the_initial_shift_progress(client):
    # The rail is drawn from the server's value on first paint, not left at 0%
    # until the first SSE tick arrives.
    c, session = client
    session.env.world.clock += timedelta(minutes=session.shift.minutes // 4)
    assert "--shift-progress: 25.0%" in c.get("/").text


def test_pages_load_the_shared_script(client):
    c, _ = client
    assert '<script src="/static/app.js" defer></script>' in c.get("/").text
    assert c.get("/static/app.js").status_code == 200


def test_the_queue_heading_can_take_focus_back_from_a_closed_ticket(client):
    # `Back to queue` from an after-action has no row to return to (the closed
    # ticket has left the queue), so app.js falls back to this heading.
    c, _ = client
    assert '<h1 id="queue-heading" tabindex="-1">Ticket queue</h1>' in c.get("/").text
