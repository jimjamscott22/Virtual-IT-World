"""The career to date: every shift the store has seen, summed.

The shift report answers "how did today go"; this answers "am I getting
better". It is built the same way — from the store's own numbers, by a pure
function — and makes no new judgement: each figure is the per-ticket grade,
counted across runs instead of within one.

Shifts are numbered by the order the store first saw them, never by time.
The simulated clock restarts at 09:00 every session, so `closed_at` cannot
order two runs; `Store.shift_summaries()` already hands them over oldest first.

Rows written before `session_id` existed cannot be split back into the shifts
they came from. They become one unnumbered line, `UNTRACKED_LABEL`, listed
last: counted in the totals and the domain figures, because the work was
done, but not as a shift, because nobody knows how many shifts it was.
"""

from pydantic import BaseModel

from vitsc.session.store import DomainStat, ShiftSummary

UNTRACKED_LABEL = "Before shift tracking"


class _Tally(BaseModel):
    """Closed-ticket counts and the two rates every view of them shows."""

    closed: int
    correct: int
    within_sla: int
    collateral: int

    @property
    def accuracy(self) -> float:
        return self.correct / self.closed if self.closed else 0.0

    @property
    def sla_rate(self) -> float:
        return self.within_sla / self.closed if self.closed else 0.0


class ShiftLine(_Tally):
    """One row of the trend table."""

    label: str
    number: int | None
    current: bool


class CareerReport(_Tally):
    """Everything the career page renders."""

    shifts_worked: int
    shifts: list[ShiftLine]
    weak_spots: list[DomainStat]


def build_career_report(
    summaries: list[ShiftSummary],
    domain_stats: dict[str, DomainStat],
    current_session_id: str,
) -> CareerReport:
    """Number the shifts oldest-first, list them newest-first, sum the lot.

    `summaries` must arrive in the store's order (oldest run first).
    """
    tracked = [s for s in summaries if s.session_id is not None]
    lines = [
        ShiftLine(
            label=f"Shift {number}", number=number,
            current=s.session_id == current_session_id,
            closed=s.closed, correct=s.correct,
            within_sla=s.within_sla, collateral=s.collateral,
        )
        for number, s in enumerate(tracked, start=1)
    ]
    lines.reverse()
    lines.extend(
        ShiftLine(
            label=UNTRACKED_LABEL, number=None, current=False,
            closed=s.closed, correct=s.correct,
            within_sla=s.within_sla, collateral=s.collateral,
        )
        for s in summaries
        if s.session_id is None
    )
    return CareerReport(
        shifts_worked=len(tracked),
        closed=sum(s.closed for s in summaries),
        correct=sum(s.correct for s in summaries),
        within_sla=sum(s.within_sla for s in summaries),
        collateral=sum(s.collateral for s in summaries),
        shifts=lines,
        # Worst first; on a tie, the larger sample is the likelier weakness.
        weak_spots=sorted(domain_stats.values(), key=lambda d: (d.accuracy, -d.total)),
    )
