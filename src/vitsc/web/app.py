from hashlib import sha256
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from vitsc.web.deps import AppSession

HERE = Path(__file__).parent
STATIC = HERE / "static"
templates = Jinja2Templates(directory=HERE / "templates")
templates.env.globals["asset_versions"] = {
    name: sha256((STATIC / name).read_bytes()).hexdigest()[:12]
    for name in ("app.css", "app.js", "htmx.min.js", "favicon.png")
}


def create_app(session: AppSession) -> FastAPI:
    app = FastAPI(title="Virtual IT Support Center")
    app.state.session = session
    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    from vitsc.web.routes import career as career_routes
    from vitsc.web.routes import chat as chat_routes
    from vitsc.web.routes import close as close_routes
    from vitsc.web.routes import escalate as escalate_routes
    from vitsc.web.routes import events as event_routes
    from vitsc.web.routes import kb as kb_routes
    from vitsc.web.routes import queue as queue_routes
    from vitsc.web.routes import shift as shift_routes
    from vitsc.web.routes import tools as tool_routes
    app.include_router(queue_routes.router)
    app.include_router(tool_routes.router)
    app.include_router(chat_routes.router)
    app.include_router(close_routes.router)
    app.include_router(escalate_routes.router)
    app.include_router(event_routes.router)
    app.include_router(kb_routes.router)
    app.include_router(shift_routes.router)
    app.include_router(career_routes.router)
    return app
