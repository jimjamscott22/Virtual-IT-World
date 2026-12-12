from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from vitsc.session.career import build_career_report
from vitsc.web.context import shell_context
from vitsc.web.routes.queue import _session

router = APIRouter()


@router.get("/career", response_class=HTMLResponse)
def career_view(request: Request):
    """Every shift the store has seen, not just this one.

    Domains and counts only: the page is reachable mid-shift, so it never
    renders a fault id, a canonical title or a stored root cause.
    """
    from vitsc.web.app import templates
    store = _session(request).store
    report = build_career_report(
        store.shift_summaries(), store.domain_stats(all_sessions=True), store.session_id,
    )
    return templates.TemplateResponse(
        request, "career.html", shell_context(request, report=report),
    )
