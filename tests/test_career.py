"""The career report: every shift the store has seen, summed and ordered."""

from vitsc.session.career import UNTRACKED_LABEL, build_career_report
from vitsc.session.store import DomainStat, ShiftSummary


def summary(session_id, closed=1, correct=1, within_sla=1, collateral=0):
    return ShiftSummary(
        session_id=session_id, closed=closed, correct=correct,
        within_sla=within_sla, collateral=collateral,
    )


def test_an_empty_career_reports_zeroes():
    r = build_career_report([], {}, "x")
    assert r.shifts_worked == 0
    assert r.closed == 0
    assert r.accuracy == 0.0
    assert r.sla_rate == 0.0
    assert r.shifts == []
    assert r.weak_spots == []


def test_shifts_are_numbered_oldest_first_and_listed_newest_first():
    r = build_career_report([summary("a"), summary("b"), summary("c")], {}, "x")
    assert [line.label for line in r.shifts] == ["Shift 3", "Shift 2", "Shift 1"]
    assert [line.number for line in r.shifts] == [3, 2, 1]


def test_the_running_session_is_marked_current():
    r = build_career_report([summary("a"), summary("b"), summary("c")], {}, "b")
    assert [line.label for line in r.shifts if line.current] == ["Shift 2"]


def test_a_session_with_nothing_closed_yet_marks_no_line_current():
    """A new run writes no row until its first close, so it has no line yet."""
    r = build_career_report([summary("a"), summary("b")], {}, "z")
    assert not any(line.current for line in r.shifts)


def test_legacy_rows_are_one_line_last_and_not_a_shift():
    r = build_career_report([summary(None, closed=2, correct=2, within_sla=2),
                             summary("a")], {}, "a")
    assert [line.label for line in r.shifts] == ["Shift 1", UNTRACKED_LABEL]
    assert UNTRACKED_LABEL == "Before shift tracking"
    assert r.shifts[-1].number is None
    assert r.shifts[-1].current is False
    assert r.shifts_worked == 1
    assert r.closed == 3


def test_totals_sum_every_shift():
    r = build_career_report(
        [summary("a", closed=4, correct=3, within_sla=2, collateral=1),
         summary("b", closed=1, correct=1, within_sla=1, collateral=0)],
        {}, "b",
    )
    assert (r.closed, r.correct, r.within_sla, r.collateral) == (5, 4, 3, 1)
    assert r.accuracy == 0.8
    assert r.sla_rate == 0.6
    assert r.shifts[1].accuracy == 0.75
    assert r.shifts[1].sla_rate == 0.5


def test_weak_spots_put_the_worst_domain_first():
    """Accuracy ascending; a tie goes to the larger sample, which is the
    weakness more likely to be real."""
    stats = {
        d: DomainStat(domain=d, total=t, correct=c)
        for d, t, c in [("identity", 4, 4), ("printing", 4, 1),
                        ("network", 2, 1), ("mail", 4, 2)]
    }
    r = build_career_report([summary("a")], stats, "a")
    assert [s.domain for s in r.weak_spots] == ["printing", "mail", "network", "identity"]
