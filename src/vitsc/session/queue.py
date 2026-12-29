"""The fault scheduler and the ticket queue.

This is what makes a session *unfamiliar*: it picks a fault and a placement at
random from the whole catalog, applies it, re-snapshots the baseline, and hands
back a ticket whose opening text came from the persona rather than from the
fault's own vocabulary.
"""

from datetime import datetime, timedelta
from random import Random

from vitsc.distractors.registry import all_distractors
from vitsc.env.simulated import SimulatedEnvironment
from vitsc.faults.base import Fault, Placement
from vitsc.faults.registry import all_faults, get_fault
from vitsc.persona.models import Persona
from vitsc.persona.personas import card_for
from vitsc.session.ticket import SLA_MINUTES, Ticket, TicketState, priority_for
from vitsc.world.invariants import Baseline, capture_baseline
from vitsc.world.models import World

MAX_ACTIVE = 4
ARRIVAL_MINUTES = 10
CASCADE_MAX = 3

# How much likelier an easy fault is than a hard one, per step of difficulty.
#
# A real queue is mostly routine with the occasional hard one, and that shape
# is what trains triage: the difficulty-4 ticket has to be *rare enough to be
# surprising*, or the technician stops treating "probably a password" as the
# sane opening guess. A flat draw over a thirty-fault catalog would make most
# of a shift difficulty 4-5, which is neither realistic nor good practice.
DIFFICULTY_WEIGHTS = {1: 5, 2: 4, 3: 3, 4: 2, 5: 1}


def difficulty_weight(fault: Fault) -> int:
    """How often this fault should come up relative to the others."""
    return DIFFICULTY_WEIGHTS.get(fault.difficulty, 1)


def choose_fault_and_placement(
    candidates: list[tuple[Fault, Placement]], rng: Random
) -> tuple[Fault, Placement]:
    """Pick the fault first, then one of its placements.

    Choosing uniformly from `(fault, placement)` pairs looks fair and is not:
    it weights every fault by how many valid targets it happens to have, which
    is an accident of the estate rather than a decision about the drill. On the
    twenty-user estate that gave `mail.external_forwarding_rule` twenty
    placements and `print.server_spooler_stopped` — the catalog's only
    cascade, and its most interesting ticket — exactly one, so the cascade was
    dealt twenty times less often than a mail fault. Nobody chose that.

    Picking the fault first makes each fault's share independent of its
    placement count, and lets `difficulty_weight` be the *only* thing that
    decides how often a fault comes up.
    """
    # `dict` rather than a set: insertion order is the caller's order, which
    # keeps a given rng seed reproducible.
    by_fault: dict[str, list[Placement]] = {}
    faults: dict[str, Fault] = {}
    for fault, placement in candidates:
        by_fault.setdefault(fault.id, []).append(placement)
        faults[fault.id] = fault

    fault_ids = list(by_fault)
    chosen = rng.choices(
        fault_ids, weights=[difficulty_weight(faults[fid]) for fid in fault_ids], k=1
    )[0]
    return faults[chosen], rng.choice(by_fault[chosen])


def seed_distractors(world: World, rng: Random, count: int) -> list[tuple[str, Placement]]:
    """Apply `count` distinct distractors before the first baseline capture.

    Order matters: these are anomalies the technician *inherits*, so the
    baseline must be captured after them. Capturing first would report the
    world's own pre-existing quirks as the technician's collateral damage —
    the same capture-after-apply rule `world/invariants.py` documents.
    """
    candidates = [(d, at) for d in all_distractors() for at in d.placements(world)]
    rng.shuffle(candidates)
    seeded: list[tuple[str, Placement]] = []
    used: set[str] = set()
    for distractor, at in candidates:
        if len(seeded) >= count:
            break
        if distractor.id in used:
            continue
        distractor.apply(world, at, rng)
        used.add(distractor.id)
        seeded.append((distractor.id, at))
    return seeded


def forgive(standing: Baseline, before: Baseline, after: Baseline) -> Baseline:
    """Fold a newly applied fault into the standing baseline.

    Overwriting the baseline on every arrival would launder the technician's
    mistakes: damage done while working ticket 1 is simply *absent* from a
    baseline captured when ticket 2 arrives, so grading sees a clean world.

    So instead of re-snapshotting, forgive exactly what the new fault changed —
    the difference its `apply()` made — and keep every older expectation. A
    disabled account or stopped service stays a violation for the rest of the
    session; the fault that legitimately caused one does not.
    """
    def dropped(name: str) -> set[str]:
        return before.group_members.get(name, set()) - after.group_members.get(name, set())

    # Every field of `Baseline` must be named here. One left out is not a
    # compile error and not a test failure either: it silently defaults to empty
    # on every arrival, so the invariant it backs never fires in a real session
    # while its own unit tests go on passing. That is exactly what happened when
    # the mail pair was added, and it is what
    # `test_forgiving_nothing_leaves_every_baseline_field_intact` now guards.
    return Baseline(
        enabled_users=standing.enabled_users
        - (before.enabled_users - after.enabled_users),
        running_services=standing.running_services
        - (before.running_services - after.running_services),
        group_members={
            name: members - dropped(name)
            for name, members in standing.group_members.items()
        },
        # DNS is the one invariant a fault *adds* to rather than removes from.
        allowed_dns=standing.allowed_dns | (after.allowed_dns - before.allowed_dns),
        mailboxes=standing.mailboxes - (before.mailboxes - after.mailboxes),
        # `mail.mailbox_full` pushes its victim over quota, so that mailbox drops
        # out of the within-quota set when the fault lands. Forgiven, like every
        # other change a fault's own `apply()` makes.
        mailboxes_within_quota=standing.mailboxes_within_quota
        - (before.mailboxes_within_quota - after.mailboxes_within_quota),
    )


def reporter_sam(world: World, at: Placement) -> str | None:
    """Who phones this in, for a fault that does not declare its own reporters.

    User placements name the person directly, and machine placements resolve
    through `assigned_to`. Printer placements come in two shapes: a
    `hostname/printer` key names one workstation's installation and reduces to
    the same machine lookup, while a bare printer name names the device itself,
    where the person who calls is the first of the people who use it. Phase 2b's
    device-level printing faults are the first to use the second shape, and
    without this the list came back empty and nobody got the ticket.
    """
    if at.kind == "user":
        return at.key
    host, _, printer = at.key.partition("/")
    if at.kind == "printer" and not printer:
        users = sorted(
            m.assigned_to
            for m in world.machines.values()
            if m.assigned_to is not None and at.key in m.installed_printers
        )
        return users[0] if users else None
    machine = world.machines.get(host)
    return machine.assigned_to if machine else None


def resolved_reporters(world: World, fault: Fault, at: Placement) -> list[str]:
    """Who actually gets a ticket for this fault instance.

    `fault.reporters()` names an explicit list for faults that affect several
    people at once, which is what makes a fault a cascade. Every other fault
    returns `None` (`FaultBase`'s default), which reduces to the single person
    `reporter_sam` resolves. Anyone missing from `world.org.users` is
    dropped — a malformed reporter list must not crash ticket creation.
    """
    reporters = fault.reporters(world, at)
    if reporters is None:
        single = reporter_sam(world, at)
        reporters = [single] if single is not None else []
    return [sam for sam in reporters if sam in world.org.users]


class SessionQueue:
    def __init__(
        self,
        env: SimulatedEnvironment,
        persona: Persona,
        rng: Random,
        now: datetime,
        # Keyword-only: both are optional session configuration rather than
        # part of the queue's identity, and every caller already passed them
        # by name. Spelling that out keeps the positional list at four.
        *,
        distractor_count: int = 0,
        shift_ends_at: datetime | None = None,
    ) -> None:
        self.env = env
        self.persona = persona
        self.rng = rng
        # When the shift ends, arrivals stop. Only `tick()` honours this --
        # `open_for()` and `open_cascade()` are explicit hooks and stay usable,
        # and tickets already open stay workable, the way a real shift's last
        # call does not evaporate at five o'clock.
        self.shift_ends_at = shift_ends_at
        self.tickets: list[Ticket] = []
        # Seeded before the baseline is captured, so this noise is inherited
        # world state rather than the technician's own collateral damage.
        self.distractors = seed_distractors(env.world, rng, distractor_count)
        self.baseline: Baseline = capture_baseline(env.world)
        self._next_id = 1
        self._next_cascade_id = 1
        self._last_arrival = now

    def active(self) -> list[Ticket]:
        return sorted(
            (t for t in self.tickets if t.state is not TicketState.CLOSED),
            key=lambda t: (t.system_priority, t.opened_at),
        )

    def get(self, ticket_id: int) -> Ticket:
        return next(t for t in self.tickets if t.id == ticket_id)

    def persona_for(self, ticket: Ticket) -> Persona:
        """The persona bound to this ticket's leak terms.

        Lives here, not in the chat route, so the web layer never imports the
        fault registry to speak to a user.
        """
        return self.persona.for_fault(get_fault(ticket.fault_id).leak_terms)

    def _candidates(self) -> list[tuple[Fault, Placement]]:
        taken = {(t.fault_id, t.placement.key) for t in self.active()}
        return [
            (fault, placement)
            for fault in all_faults()
            for placement in fault.placements(self.env.world)
            if (fault.id, placement.key) not in taken
            # A fault already present has no one left to report it — this also
            # covers a closed ticket the technician never actually fixed.
            and not fault.is_present(self.env.world, placement)
            and resolved_reporters(self.env.world, fault, placement)
        ]

    def _open(self, fault: Fault, placement: Placement) -> list[Ticket]:
        """Apply `fault` at `placement` and build one ticket per reporter.

        Shared by `open_ticket()` (which picks the fault) and `open_cascade()`
        (which is handed one), so the actual bookkeeping — applying the fault,
        forgiving its own damage, capping the reporter count, minting tickets —
        exists exactly once.
        """
        before = capture_baseline(self.env.world)
        fault.apply(self.env.world, placement, self.rng)

        # Forgive this fault's own damage, so repairing it is never a violation,
        # while keeping every expectation the technician has already broken.
        self.baseline = forgive(self.baseline, before, capture_baseline(self.env.world))

        reporters = resolved_reporters(self.env.world, fault, placement)
        room = MAX_ACTIVE - len(self.active())
        count = max(0, min(len(reporters), CASCADE_MAX, room))
        if count == 0:
            return []
        sampled = self.rng.sample(reporters, count)

        cascade_id = None
        if count > 1:
            cascade_id = f"C{self._next_cascade_id}"
            self._next_cascade_id += 1

        symptoms = fault.symptoms(self.env.world, placement)
        tickets: list[Ticket] = []
        for sam in sampled:
            user = self.env.world.org.users[sam]
            workstation = self.env.world.machine_for(sam)
            # Each sibling gets its own card and its own persona-spoken report
            # text — three tickets describing one outage in three voices.
            card = card_for(user, self.rng)
            priority = priority_for(fault, user, reporters=count)
            ticket = Ticket(
                id=self._next_id,
                fault_id=fault.id,
                placement=placement,
                persona=card,
                reporter_sam=sam,
                reporter_workstation=workstation.hostname if workstation else None,
                symptoms=symptoms,
                # Bound the same way `persona_for` binds an open ticket; the
                # fault is already in hand here, so no registry round-trip.
                report_text=self.persona.for_fault(fault.leak_terms).initial_report(
                    card, symptoms
                ),
                system_priority=priority,
                opened_at=self.env.world.clock,
                sla_minutes=SLA_MINUTES[priority],
                cascade_id=cascade_id,
            )
            self._next_id += 1
            tickets.append(ticket)
        self.tickets.extend(tickets)
        return tickets

    def open_ticket(self) -> list[Ticket]:
        room = MAX_ACTIVE - len(self.active())
        if room <= 0:
            return []

        # A candidate whose full cascade would not fit in the room left is
        # skipped entirely rather than dealt partially.
        candidates = [
            (fault, placement)
            for fault, placement in self._candidates()
            if min(len(resolved_reporters(self.env.world, fault, placement)), CASCADE_MAX)
            <= room
        ]
        if not candidates:
            return []

        fault, placement = choose_fault_and_placement(candidates, self.rng)
        return self._open(fault, placement)

    def open_one(self) -> Ticket | None:
        """The first ticket of whatever `open_ticket()` deals, for callers
        that only ever want a single arrival."""
        tickets = self.open_ticket()
        return tickets[0] if tickets else None

    def open_for(self, fault: Fault, at: Placement) -> list[Ticket]:
        """Open a named fault at a named placement directly, bypassing the
        scheduler. For tests that want a specific fault/placement rather than
        whatever the random candidate pool would deal.
        """
        return self._open(fault, at)

    def open_cascade(self, fault: Fault) -> list[Ticket]:
        """Open a named fault's cascade directly, at its first placement."""
        return self.open_for(fault, fault.placements(self.env.world)[0])

    def shift_is_over(self, now: datetime) -> bool:
        return self.shift_ends_at is not None and now >= self.shift_ends_at

    def tick(self, now: datetime) -> list[Ticket]:
        """Open new tickets as the arrival interval elapses, until the shift
        ends."""
        if self.shift_is_over(now):
            return []
        arrivals: list[Ticket] = []
        while now - self._last_arrival >= timedelta(minutes=ARRIVAL_MINUTES):
            self._last_arrival += timedelta(minutes=ARRIVAL_MINUTES)
            tickets = self.open_ticket()
            if not tickets:
                break
            arrivals.extend(tickets)
        return arrivals
