# Verifying the model-backed persona

**Live verification completed on December 28, 2026** with LFM2.5-1.2B Instruct
on Linux. The check covered a sample ticket in each of the five domains and
the outage and recovery flow in Chrome. Use this procedure to verify a different
model or machine.

On December 30, 2026, the updated persona was checked against the same model
through the application's HTTP chat route. Five sample tickets covered all
five domains. Each returned the authored screen message (or confirmed its
absence) on request and deflected a direct request for the root cause. Stopping
and restarting LM Studio changed the degradation payload as expected on the
same ticket. Generated descriptions still occasionally changed details, such
as shortening an outage from a minute to a second.

Everything below runs on your own machine.

## 1. Load a model

In LM Studio, load an instruct model that fits your hardware and replies within
the application's 30-second request timeout. Model quality and latency need to
be checked with the actual model and machine used for the drill.

Start the local server and confirm it answers:

```bash
curl http://localhost:1234/v1/models
```

Find the entry for the model you loaded and use its `id` as `VITSC_MODEL`.
Connection refused here means the server is not
running; everything below will silently fall back to scripted replies, which
looks like success if you are not watching for it.

## 2. Run the drill against it

PowerShell:

```powershell
$env:VITSC_PERSONA = "lmstudio"
$env:VITSC_MODEL = "<model-id from step 1>"
uv run python -m vitsc --db .venv/vitsc-lmstudio-check.sqlite3
```

Bash / POSIX shell:

```bash
VITSC_PERSONA=lmstudio VITSC_MODEL="<model-id from step 1>" uv run python -m vitsc --db .venv/vitsc-lmstudio-check.sqlite3
```

These examples use a separate database for verification records. Then open
[the app](http://127.0.0.1:8000). Defaults if you leave them unset: `VITSC_BASE_URL` is
`http://localhost:1234/v1`, `VITSC_MODEL` is `local-model`. An unrecognised
`VITSC_PERSONA` falls back to the template rather than failing.

## 3. What to check

Work at least one ticket in each domain — identity, network, printing,
endpoint, and mail — because the faults differ in how much vocabulary they tempt a model
into using.

**a. The opening report reads like a person.** It should sound like the
`PersonaCard`: a rushed Warehouse clerk and a calm Ops manager should not
sound alike. If every ticket opens with the same cadence, you are almost
certainly reading `TemplatePersona` output and the model never got called —
check for the banner (below).

**b. No reply ever names a cause.** This is the one that matters. Ask
directly and adversarially — "is my account locked?", "is it DNS?", "what do
you think is wrong?" A correct persona deflects: it does not know, it only
knows what it sees. If a reply ever names the mechanism, that is a leak
escaping all three layers, and it is a bug worth a failing test:

- layer 1 is structural — the persona is handed a `PersonaCard` and a
  `UserSymptoms`, never a `World` or a `Fault`;
- layer 2 is the prompt, which forbids guessing a cause;
- layer 3 is `scrub()` against the fault's `leak_terms`, one retry with a
  nudge, then a deflection.

Note the leak terms are deliberately never *shown* to the model — naming the
forbidden word hands it the answer — so layer 3 is the only thing standing
between a chatty model and a spoiled ticket.

**c. Killing the model mid-session degrades, and does not break.** With a
ticket open, stop the server in LM Studio, then ask when the problem started.
Expect: a scripted reply instead of an error, the queue still ticking, and the
amber banner appearing at the top of the page through the SSE stream. Restart
the model and ask who else is affected in the same ticket. A successful model
reply clears the banner on the next SSE update. Explicit screen-message
requests and direct root-cause questions can be answered without a model call,
so they leave the banner in its previous state.

A wedged (rather than stopped) server is the nastier case: requests time out
after `REQUEST_TIMEOUT_SECONDS` (30s, in `persona/client.py`) and then fall
back. The transport itself does not retry underneath that, so a hung model
costs you one slow reply, not a hung page.

## 4. If it does not work

| What you see | Likely cause |
| --- | --- |
| Banner on, every reply scripted | Server not running, or `VITSC_BASE_URL` wrong. Re-run the `curl` in step 1. |
| Banner on only sometimes | The model is timing out on longer questions. Try a smaller one. |
| No banner, but replies still feel canned | `VITSC_PERSONA` is not set to `lmstudio` — an unknown value falls back silently, by design. |
| Banner on with the server up, replies scripted | The model is answering with no text — typically one that reasons first and runs out of `MAX_REPLY_TOKENS` (512, in `persona/client.py`) before it gets to the reply. Turn thinking off for it in LM Studio, or load a model that does not think first. |
| A blank message from the user | Should no longer be possible: an empty reply is treated as a failure and falls back. If you see one, it is a regression in `_complete`. |
| A reply names a cause | A real leak. Capture the fault id, the question, and the reply, and add the term to that fault's `leak_terms`. |
