import pytest
from fastapi.testclient import TestClient
from markupsafe import escape

from vitsc.distractors.registry import get_distractor
from vitsc.faults.base import bind
from vitsc.faults.registry import all_faults, get_fault
from vitsc.persona.client import scrub
from vitsc.session.tier2 import _evidence_targets
from vitsc.tools.registry import all_tools
from vitsc.web.app import create_app
from vitsc.web.deps import AppSession

# fault id -> the ordered (tool, command) steps that perform its canonical fix
# through HTTP. A list rather than a single pair: several Phase 2b repairs take
# two steps, because the world genuinely needs two changes — a disabled service
# has to be enabled *and* started, and a machine holding a static address has to
# be put back on DHCP *and* given a lease. Each DispatchTool decides its own
# command set (vitsc/tools/*.py), so this table has to name the exact commands
# per fault -- there's no generic way to derive them from the Actions alone.
HTTP_FIX = {
    "ad.account_locked": [("ad", "unlock")],
    "ad.password_expired": [("ad", "reset-password")],
    # Landed on `main` in parallel with this branch; kept as its author wrote it,
    # converted to the step-list shape.
    "ad.cached_credentials_expired": [("ps", "Restart-Service")],
    "share.group_membership_removed": [("ad", "add-member")],
    "net.static_dns_misconfig": [("net", "set-dns")],
    "net.no_dhcp_lease": [("net", "renew")],
    "print.spooler_stopped": [("print", "restart-spooler")],
    "print.wrong_driver": [("print", "reinstall-driver")],
    "print.server_spooler_stopped": [("print", "restart-spooler")],
    "endpoint.disk_full": [("remote", "clear-disk")],
    "mail.mailbox_full": [("mail", "set-quota")],
    # Phase 2b.
    "ad.password_change_not_cached": [("remote", "refresh-credentials")],
    "ad.nested_group_membership": [("ad", "nest-group")],
    "net.wrong_subnet_mask": [("net", "renew")],
    "net.gateway_misconfigured": [("net", "renew")],
    "net.stale_proxy": [("net", "clear-proxy")],
    "net.duplicate_static_ip": [("net", "enable-dhcp"), ("net", "renew")],
    "print.printer_offline": [("print", "reset-printer")],
    "print.stuck_job": [("print", "clear-queue")],
    "print.driver_after_model_swap": [("print", "push-driver")],
    "endpoint.corrupt_profile": [("remote", "rebuild-profile")],
    "endpoint.service_disabled": [
        ("remote", "enable-service"),
        ("remote", "restart-service"),
    ],
    "endpoint.time_skew": [("remote", "resync-time")],
    "endpoint.runaway_process": [("remote", "kill-process")],
    "mail.transport_stalled": [("mail", "restart-transport")],
    "mail.stale_delegate": [("mail", "remove-delegate")],
    "mail.autodiscover_broken": [("mail", "set-autodiscover")],
    "mail.ownerless_distribution_list": [("mail", "set-list-owner")],
}

# Each DispatchTool also decides its own field name for "the thing this
# command acts on" (see the target_param() overrides in vitsc/tools/*.py), so
# the bound Action's `target` has to be reattached under the right key per
# command before it can be posted as a form.
TARGET_FIELD = {
    "unlock": "sam",
    "reset-password": "sam",
    "Restart-Service": "host",
    "add-member": "group",
    "set-dns": "from",
    "renew": "from",
    "restart-spooler": "from",
    "reinstall-driver": "printer",
    "clear-disk": "host",
    "set-quota": "sam",
    "refresh-credentials": "host",
    "nest-group": "group",
    "clear-proxy": "from",
    "enable-dhcp": "from",
    "reset-printer": "printer",
    "clear-queue": "printer",
    "push-driver": "printer",
    "rebuild-profile": "host",
    "enable-service": "host",
    "restart-service": "host",
    "resync-time": "host",
    "kill-process": "host",
    "restart-transport": "host",
    "remove-delegate": "sam",
    "set-autodiscover": "host",
    "set-list-owner": "list",
}


def escalate_via_http(client, ticket, fault, world):
    """Hand a ticket to tier-2 through the reviewed flow.

    The only way to reach `Disposition.ESCALATED` since the unreviewed dropdown
    option was removed, and the right one: it is the path that produces a
    `tier2_note`, which is the only place a fault's `escalation_reason` is ever
    spoken. The note names a target from the fault's own declared evidence, so
    tier-2 has something to accept.
    """
    targets = sorted(_evidence_targets(ticket, fault, world))
    note = f"Checked {targets[0]} and the reading confirms this is not ours to fix."
    r = client.post(f"/ticket/{ticket.id}/escalate", data={"note": note})
    assert r.status_code == 200
    return r


def resolve_via_http(client, ticket, fault, world):
    """Submit the fault's canonical fix through POST /ticket/{id}/tool,
    exercising the real tool-name/command dispatch and args parsing instead
    of mutating the environment directly.

    Every action in the path, in order, not just the first: a repair that needs
    two changes to the world is only proven through HTTP if both of them go
    through HTTP.
    """
    resolution = bind(fault.canonical_resolutions()[0], ticket.placement, world)
    steps = HTTP_FIX[fault.id]
    assert len(steps) == len(resolution.actions), (
        f"{fault.id}: HTTP_FIX lists {len(steps)} step(s) for a "
        f"{len(resolution.actions)}-action fix"
    )
    responses = []
    for (tool, command), action in zip(steps, resolution.actions):
        form_args = {TARGET_FIELD[command]: action.target, **action.args}
        raw_args = " ".join(f"{k}={v}" for k, v in form_args.items())
        r = client.post(f"/ticket/{ticket.id}/tool",
                        data={"tool": tool, "command": command, "args": raw_args})
        assert r.status_code == 200
        responses.append(r)
    return responses[-1]


@pytest.mark.parametrize("seed", range(8))
def test_a_full_ticket_can_be_worked_through_http(tmp_path, seed):
    session = AppSession.build(db_path=tmp_path / f"e2e{seed}.sqlite3", seed=seed)
    client = TestClient(create_app(session))

    ticket = session.queue.open_one()
    assert ticket is not None

    # The queue and the detail view render without revealing the answer.
    # report_text is HTML-escaped like any other template output, so compare
    # against the escaped form rather than the raw string.
    assert str(escape(ticket.report_text)) in client.get("/").text
    detail = client.get(f"/ticket/{ticket.id}").text
    fault = get_fault(ticket.fault_id)
    # Both forms. A title containing an apostrophe ("the site's servers") never
    # appears raw in rendered HTML, so a raw-only absence check would pass
    # vacuously for exactly the titles most likely to leak.
    assert fault.canonical_title not in detail
    assert str(escape(fault.canonical_title)) not in detail
    assert fault.id not in detail

    # Ask the user something before touching anything.
    client.post(f"/ticket/{ticket.id}/chat", data={"message": "when did it last work?"})
    assert len(session.queue.get(ticket.id).chat) == 2

    # Run the fault's own diagnostic path through the tool surface.
    client.post(f"/ticket/{ticket.id}/tool",
                data={"tool": "ad", "command": "get-user", "args": f"sam={ticket.placement.key}"})

    # Resolve through the same HTTP tool surface, or hand it to tier-2 through
    # the reviewed escalate flow when that is the correct disposition.
    if fault.escalation_is_correct:
        body = escalate_via_http(client, ticket, fault, session.env.world).text
    else:
        resolve_via_http(client, ticket, fault, session.env.world)
        body = client.post(
            f"/ticket/{ticket.id}/close", data={"disposition": "resolved"}
        ).text

    # After-action reveals the cause, and the record persists. `root_cause` is
    # autoescaped like any other template output, so compare the escaped form.
    assert str(escape(fault.canonical_title)) in body
    records = session.store.history()
    assert len(records) == 1
    assert records[0].correct is True, f"{fault.id} graded incorrect: {records[0].verdict}"


def test_every_resolvable_fault_has_an_http_fix_mapped():
    """Guards HTTP_FIX itself: a new fault with no entry here would only be
    caught by the parametrized test above if a seed happened to pick it.

    Equality, not containment, in both directions — so the table cannot drift
    into listing an escalate-correct fault (which has no technician fix to
    post) or keeping an entry for a fault that no longer exists.
    """
    resolvable = {f.id for f in all_faults() if not f.escalation_is_correct}
    assert set(HTTP_FIX) == resolvable


def test_every_http_fix_names_a_real_command_and_target_field():
    """The other half: an entry can exist and still be unpostable."""
    for fault_id, steps in HTTP_FIX.items():
        assert steps, f"{fault_id}: no steps listed"
        for tool, command in steps:
            assert command in TARGET_FIELD, f"{fault_id}: {command} has no TARGET_FIELD"
            registered = next(t for t in all_tools() if t.name == tool)
            assert command in registered.commands(), f"{fault_id}: {tool} has no {command}"


def test_every_http_fix_has_a_step_for_every_action_of_the_canonical_path():
    """The failure this guards is silent: a table entry listing one step for a
    two-action repair posts half the fix, and the ticket then grades as closed
    without the fault cleared -- which reads as a grading bug rather than a
    stale table."""
    for fault_id, steps in HTTP_FIX.items():
        actions = get_fault(fault_id).canonical_resolutions()[0].actions
        assert len(steps) == len(actions), (
            f"{fault_id}: {len(steps)} step(s) listed for {len(actions)} action(s)"
        )


def test_every_fault_in_the_catalog_can_be_closed_correctly(tmp_path):
    """Stronger than the seeded sample: exercise all ten faults explicitly."""
    for fault in all_faults():
        session = AppSession.build(db_path=tmp_path / f"{fault.id}.sqlite3", seed=0)
        placement = fault.placements(session.env.world)[0]
        fault.apply(session.env.world, placement, __import__("random").Random(0))
        session.queue.baseline = __import__(
            "vitsc.world.invariants", fromlist=["capture_baseline"]
        ).capture_baseline(session.env.world)

        if fault.escalation_is_correct:
            continue  # covered by the parametrized test above
        for resolution in fault.canonical_resolutions()[:1]:
            for action in bind(resolution, placement, session.env.world).actions:
                session.env.execute(action)
        assert fault.is_present(session.env.world, placement) is False


# --- Phase 2a surfaces, each worked through HTTP only ------------------------


def _app(tmp_path, name, seed=0):
    session = AppSession.build(db_path=tmp_path / f"{name}.sqlite3", seed=seed)
    return session, TestClient(create_app(session))


def test_a_cascade_can_be_worked_through_http(tmp_path):
    """Three tickets, one fix, all three grade cleared — over HTTP only.

    The point of the cascade mechanic: the technician has to notice that the
    three rows share a cause, and one restart closes all of them.
    """
    session, c = _app(tmp_path, "cascade")
    fault = get_fault("print.server_spooler_stopped")
    tickets = session.queue.open_cascade(fault)
    assert len(tickets) == 3
    assert len({t.cascade_id for t in tickets}) == 1
    assert tickets[0].cascade_id is not None

    server = tickets[0].placement.key
    r = c.post(f"/ticket/{tickets[0].id}/tool", data={
        "tool": "print", "command": "restart-spooler", "args": f"from={server}"})
    assert r.status_code == 200
    assert fault.is_present(session.env.world, tickets[0].placement) is False

    for ticket in tickets:
        body = c.post(f"/ticket/{ticket.id}/close", data={"disposition": "resolved"}).text
        assert "Resolved correctly" in body
        # The report names the shared root cause rather than three separate ones.
        assert "was behind 3 tickets" in body

    records = session.store.history()
    assert len(records) == 3
    assert all(record.correct for record in records)


def test_a_bounced_escalation_can_be_recovered_through_http(tmp_path):
    """The teaching path: hand it off, get it back, fix it.

    A fixable fault is bounced on ownership regardless of the note, and the
    ticket that comes back is still workable — the bounce is a nudge, not a
    dead end.
    """
    session, c = _app(tmp_path, "bounce")
    fault = get_fault("ad.account_locked")
    ticket = session.queue.open_for(fault, fault.placements(session.env.world)[0])[0]
    sam = ticket.placement.key

    bounce = c.post(f"/ticket/{ticket.id}/escalate", data={"note": "cannot log in"}).text
    assert session.queue.get(ticket.id).state.value == "in_progress"
    assert session.queue.get(ticket.id).tier2_bounces == 1
    # The nudge must not hand over the vocabulary that is the answer.
    assert scrub(session.queue.get(ticket.id).chat[-1].text, fault.leak_terms) is not None
    assert bounce

    c.post(f"/ticket/{ticket.id}/tool",
           data={"tool": "ad", "command": "unlock", "args": f"sam={sam}"})
    assert fault.is_present(session.env.world, ticket.placement) is False

    body = c.post(f"/ticket/{ticket.id}/close", data={"disposition": "resolved"}).text
    # The report says the handoff was wrong, even though the ticket ended right.
    assert "escalat" in body.lower()
    assert session.store.history()[0].correct is True


def test_a_mail_ticket_can_be_worked_through_http(tmp_path):
    """The mail slice end to end: a mailbox read, a quota raise, a clean close."""
    session, c = _app(tmp_path, "mail")
    fault = get_fault("mail.mailbox_full")
    ticket = session.queue.open_for(fault, fault.placements(session.env.world)[0])[0]
    sam = ticket.placement.key

    read = c.post(f"/ticket/{ticket.id}/tool", data={
        "tool": "mail", "command": "get-mailbox", "args": f"sam={sam}"}).text
    assert "ProhibitSendQuota" in read

    resolve_via_http(c, ticket, fault, session.env.world)
    assert fault.is_present(session.env.world, ticket.placement) is False

    body = c.post(f"/ticket/{ticket.id}/close", data={"disposition": "resolved"}).text
    assert "Resolved correctly" in body
    assert "/kb/mail-cannot-send-or-receive" in body


def test_an_escalate_correct_mail_ticket_is_accepted_through_http(tmp_path):
    """The other half of the mail slice: the one that is not yours to fix."""
    session, c = _app(tmp_path, "mailesc")
    fault = get_fault("mail.external_forwarding_rule")
    ticket = session.queue.open_for(fault, fault.placements(session.env.world)[0])[0]
    sam = ticket.placement.key

    rules = c.post(f"/ticket/{ticket.id}/tool", data={
        "tool": "mail", "command": "get-rules", "args": f"sam={sam}"}).text
    assert "ForwardTo" in rules

    body = c.post(f"/ticket/{ticket.id}/escalate", data={
        "note": f"mail for {sam} is going to an outside address, see the rules"}).text
    assert session.queue.get(ticket.id).state.value == "closed"
    # Tier-2's own words reach the report, so the player learns why.
    assert fault.escalation_reason in body
    assert session.store.history()[0].correct is True


def test_a_seeded_distractor_does_not_block_any_ticket(tmp_path):
    """A full pass with noise in the world.

    Distractors are applied before the baseline is captured, so they must
    never make a correct fix look like collateral damage — and the report
    has to name them as pre-existing rather than leave them unexplained.
    """
    session, c = _app(tmp_path, "noise", seed=11)
    assert session.queue.distractors

    ticket = session.queue.open_one()
    assert ticket is not None
    fault = get_fault(ticket.fault_id)

    if fault.escalation_is_correct:
        body = escalate_via_http(c, ticket, fault, session.env.world).text
    else:
        resolve_via_http(c, ticket, fault, session.env.world)
        body = c.post(f"/ticket/{ticket.id}/close", data={"disposition": "resolved"}).text
    record = session.store.history()[0]
    assert record.correct is True, f"{fault.id} graded incorrect: {record.verdict}"
    assert record.collateral_count == 0, (
        f"a distractor was blamed on the technician: {record.verdict}"
    )
    # Every seeded distractor is accounted for in the report.
    assert "Harmless pre-existing anomalies" in body
    for distractor_id, _ in session.queue.distractors:
        assert str(escape(get_distractor(distractor_id).note)) in body


def test_deleting_a_mailbox_to_clear_a_quota_ticket_is_caught(tmp_path):
    """The mail invariants, through the real surface.

    `mail.mailbox_full` has two legitimate fixes and a third thing a technician
    might try that looks like a fix and is not: deleting the mailbox clears every
    symptom by throwing the mail away. That is what an invariant is for, and
    before the mail pair landed nothing in the drill said a word about it.

    Also the regression test for the crash that adding `mail.remove_mailbox`
    created: `is_present()` read the mailbox through a helper that raised when it
    was missing, so closing this ticket was a 500 rather than a bad grade.
    """
    session = AppSession.build(db_path=tmp_path / "wrongfix.sqlite3", seed=0)
    client = TestClient(create_app(session))
    fault = get_fault("mail.mailbox_full")
    tickets = session.queue.open_for(fault, fault.placements(session.env.world)[0])
    ticket = tickets[0]
    sam = ticket.placement.key

    r = client.post(f"/ticket/{ticket.id}/tool", data={
        "tool": "mail", "command": "remove-mailbox", "args": f"sam={sam}"})
    assert r.status_code == 200

    body = client.post(f"/ticket/{ticket.id}/close", data={"disposition": "resolved"}).text
    assert "Resolved correctly" not in body

    record = session.store.history()[0]
    assert record.correct is False
    assert record.collateral_count == 1
    assert f"mailbox for {sam} was deleted" in body


def test_setting_a_quota_below_usage_is_caught_through_http(tmp_path):
    """The other half of the pair, and the more tempting mistake: "enforce the
    quota" reads like the right instinct and leaves the person exactly as unable
    to send as the fault did."""
    session = AppSession.build(db_path=tmp_path / "lowquota.sqlite3", seed=0)
    client = TestClient(create_app(session))
    fault = get_fault("mail.mailbox_full")
    tickets = session.queue.open_for(fault, fault.placements(session.env.world)[0])
    ticket = tickets[0]
    victim = "d.okafor"
    assert victim != ticket.placement.key

    client.post(f"/ticket/{ticket.id}/tool", data={
        "tool": "mail", "command": "set-quota", "args": f"sam={victim} quota_mb=1"})
    resolve_via_http(client, ticket, fault, session.env.world)

    body = client.post(f"/ticket/{ticket.id}/close", data={"disposition": "resolved"}).text
    record = session.store.history()[0]
    # The ticket's own fault *was* cleared; the damage is to somebody else.
    assert fault.is_present(session.env.world, ticket.placement) is False
    assert record.correct is False
    assert record.collateral_count == 1
    assert f"mailbox quota for {victim} was set below its current usage" in body
