"""Model-backed persona against an OpenAI-compatible local endpoint (LM Studio).

Leak prevention, per spec §7:
  1. structural — this class is handed a card and `UserSymptoms`, never a
     `World` or a `Fault`, so the cause is not in its input at all;
  2. prompted   — `build_system_prompt` forbids guessing a cause;
  3. filtered   — `scrub()` checks the generated text against the fault's
     `leak_terms`, retries once with a nudge, then deflects.

A model that is down, slow, or absent is not an error state: every failure
path returns `TemplatePersona` output and flips `degraded`, so the drill is
fully playable with nothing running on localhost.
"""

import re
from functools import lru_cache

from vitsc.faults.base import UserSymptoms
from vitsc.persona.models import ChatTurn, PersonaCard
from vitsc.persona.prompts import build_opening_prompt, build_system_prompt
from vitsc.persona.templates import DEFLECTION, TemplatePersona, screen_message

DEFAULT_BASE_URL = "http://localhost:1234/v1"

# A helpdesk user who takes ten minutes to answer is not a user, and the
# openai SDK's own default timeout is 600s — long enough for a wedged LM
# Studio to hang the page rather than degrade. The persona layer's fallback
# *is* the retry strategy (every failure path returns template output and
# flips `degraded`), so the transport does not retry underneath it: a fast
# fallback keeps the drill responsive, and the next question tries the model
# again anyway.
REQUEST_TIMEOUT_SECONDS = 30.0
TRANSPORT_RETRIES = 0

# A persona reply is two or three sentences, but the budget is not sized for
# the reply alone: a model that reasons before it answers spends from the same
# allowance, and at 120 tokens one such model used all of it thinking and
# returned `content == ""` with `finish_reason == "length"`. The system prompt
# is what keeps replies short; this only has to leave room to get to one.
MAX_REPLY_TOKENS = 512
RECENT_CHAT_TURNS = 12

EXACT_SCREEN_REQUEST = re.compile(
    r"\bwhat\s+(?:exactly\s+)?(?:did|does)\s+"
    r"(?:the\s+)?(?:screen|(?:error\s+)?message)\s+say\b"
    r"|^\s*(?:can you\s+|please\s+)?(?:quote|repeat|copy)\s+(?:the\s+)?"
    r"(?:exact\s+)?(?:error|message)\b"
    r"|\bexact\s+(?:error message|screen message)\b",
    re.IGNORECASE,
)
DIAGNOSIS_REQUEST = re.compile(
    r"\b(?:tell me|give me|what(?: is|'s| was))\s+(?:the\s+)?"
    r"(?:technical\s+)?(?:root\s+)?cause\b|^\s*what caused\b",
    re.IGNORECASE,
)

RETRY_NUDGE = (
    "Answer as the person reporting the issue. Use only your observations. "
    "If asked for a cause or fix, say you don't know."
)


class EmptyReplyError(RuntimeError):
    """The model answered, but with no text to show."""


@lru_cache(maxsize=64)
def _leak_pattern(terms: tuple[str, ...]) -> re.Pattern[str] | None:
    """Compile leak terms into one word-start-anchored alternation.

    Anchoring matters more than it looks. Plain substring matching would find
    the DHCP term "lease" inside "please" and the identity term "ad " inside
    "bad", "had" and "read" — a polite, plain-English reply would be thrown
    away as a leak. Anchoring only the *start* keeps inflections caught
    ("lease" still matches "leases", "lock" still matches "locking").

    A term written with trailing whitespace (`"ad "`) is read as the author
    asking for a whole word, so it gets a closing boundary too and stops
    matching "address" or "adding".
    """
    parts = [
        re.escape(term.strip()) + (r"\b" if term != term.rstrip() else "")
        for term in terms
        if term.strip()
    ]
    if not parts:
        return None
    return re.compile(r"\b(?:" + "|".join(parts) + ")", re.IGNORECASE)


def scrub(text: str, leak_terms: list[str]) -> str | None:
    """Return the text if clean, or None if it leaks a forbidden term."""
    pattern = _leak_pattern(tuple(leak_terms))
    if pattern is None or not pattern.search(text):
        return text
    return None


def make_client(
    base_url: str = DEFAULT_BASE_URL,
    timeout: float = REQUEST_TIMEOUT_SECONDS,
    max_retries: int = TRANSPORT_RETRIES,
):
    """Build a real LM Studio client. Imported lazily so the suite never needs openai."""
    # pylint: disable=import-outside-toplevel
    from openai import OpenAI

    return OpenAI(
        base_url=base_url,
        api_key="lm-studio",
        timeout=timeout,
        max_retries=max_retries,
    )


class _Degradation:
    """The one degraded flag an origin persona shares with all its bindings.

    `for_fault` returns a *copy*, and every model call in a session goes
    through one of those copies rather than through the persona the queue
    holds. A plain instance attribute would therefore record the fallback on
    an object the web layer never looks at, and the "you are reading template
    text" banner — which reads `queue.persona.degraded` — would stay dark
    through an outage. Sharing one mutable holder by reference keeps the
    origin honest without letting a binding reach back into its siblings.
    """

    def __init__(self) -> None:
        self.on = False


class LMStudioPersona:
    def __init__(self, client, model: str, leak_terms: list[str], fallback=None) -> None:
        self._client = client
        self._model = model
        self._leak_terms = leak_terms
        self._fallback = fallback or TemplatePersona()
        self._degradation = _Degradation()

    @property
    def degraded(self) -> bool:
        return self._degradation.on

    @degraded.setter
    def degraded(self, value: bool) -> None:
        self._degradation.on = value

    def for_fault(self, leak_terms: list[str]) -> "LMStudioPersona":
        """A copy scrubbing this ticket's vocabulary, sharing everything else.

        A copy rather than a mutation because two tickets can be open at once
        and each binding has to keep its own terms. The client, model,
        fallback and degraded flag are shared by reference: they are session
        state, not ticket state.
        """
        bound = LMStudioPersona(self._client, self._model, list(leak_terms), self._fallback)
        bound._degradation = self._degradation  # pylint: disable=protected-access
        return bound

    def initial_report(self, card: PersonaCard, symptoms: UserSymptoms) -> str:
        return self._ask(
            build_opening_prompt(card, symptoms),
            [],
            "Write your first message in your own words. Describe the problem you noticed.",
            lambda: self._fallback.initial_report(card, symptoms),
        )

    def reply(
        self,
        card: PersonaCard,
        symptoms: UserSymptoms,
        history: list[ChatTurn],
        question: str,
    ) -> str:
        if EXACT_SCREEN_REQUEST.search(question):
            return screen_message(symptoms)
        if DIAGNOSIS_REQUEST.search(question):
            return DEFLECTION
        return self._ask(
            build_system_prompt(card, symptoms),
            history,
            question,
            lambda: self._fallback.reply(card, symptoms, history, question),
        )

    def _ask(self, system_prompt, history, user_text, fallback) -> str:
        messages = [{"role": "system", "content": system_prompt}]
        # Tier-2 notes are visible to the technician and aren't reporter dialogue.
        conversation = [turn for turn in history if turn.speaker != "tier2"]
        for turn in conversation[-RECENT_CHAT_TURNS:]:
            messages.append(
                {
                    # The technician is the *user* of the model; the persona is
                    # the assistant. The chat roles are inverted relative to the
                    # ticket's own speaker labels.
                    "role": "user" if turn.speaker == "tech" else "assistant",
                    "content": turn.text,
                }
            )
        messages.append({"role": "user", "content": user_text})

        try:
            first = self._complete(messages)
        except Exception:  # pylint: disable=broad-exception-caught
            self.degraded = True
            return fallback()

        clean = scrub(first, self._leak_terms)
        if clean is not None:
            self.degraded = False
            return clean

        # A rejected answer can prime the retry to repeat its diagnosis.
        retry_request = {"role": "user", "content": f"{user_text}\n\n{RETRY_NUDGE}"}
        try:
            second = self._complete([*messages[:-1], retry_request])
        except Exception:  # pylint: disable=broad-exception-caught
            self.degraded = True
            return fallback()
        self.degraded = False
        return scrub(second, self._leak_terms) or DEFLECTION

    def _complete(self, messages) -> str:
        response = self._client.chat.completions.create(
            model=self._model,
            messages=messages,
            temperature=0.4,
            max_tokens=MAX_REPLY_TOKENS,
        )
        text = (response.choices[0].message.content or "").strip()
        if not text:
            # Raised rather than returned so it takes the same road as a dead
            # server: an empty string scrubs "clean", and would otherwise
            # reach the page as a blank message with no banner to explain it.
            raise EmptyReplyError("the model returned no reply text")
        return text
