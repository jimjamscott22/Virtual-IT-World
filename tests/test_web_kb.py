import pytest
from fastapi.testclient import TestClient

from vitsc.kb.models import Article
from vitsc.web.app import create_app
from vitsc.web.deps import AppSession


@pytest.fixture
def client(tmp_path):
    session = AppSession.build(db_path=tmp_path / "t.sqlite3", seed=1)
    return TestClient(create_app(session)), session


def test_kb_index_lists_every_article(client):
    c, _ = client
    body = c.get("/kb").text
    assert "Before you touch anything" in body
    assert '<a href="/kb/general-triage-first-questions">' in body


def test_kb_search_narrows_the_listing(client):
    c, _ = client
    body = c.get("/kb", params={"q": "printer"}).text
    assert "Nothing prints" in body
    assert "Before you touch anything" not in body


def test_kb_search_with_no_hits_says_so(client):
    c, _ = client
    body = c.get("/kb", params={"q": "zzzzzz"}).text
    assert "No matching articles." in body


def test_kb_article_page_renders_the_body(client):
    c, _ = client
    body = c.get("/kb/general-triage-first-questions").text
    assert "Before you touch anything" in body
    assert "<h2>Check</h2>" in body
    assert "<ol>" in body


def test_kb_formats_code_and_escapes_embedded_markup(client, monkeypatch):
    c, _ = client
    article = Article(
        id="example", title="Example", domain="general", keywords=[],
        body="Run `ipconfig`.\n\n<em>Literal markup</em>\n",
    )
    monkeypatch.setattr("vitsc.web.routes.kb.get_article", lambda article_id: article)
    body = c.get("/kb/example").text
    assert "<code>ipconfig</code>" in body
    assert "&lt;em&gt;Literal markup&lt;/em&gt;" in body


def test_unknown_article_404s(client):
    c, _ = client
    assert c.get("/kb/nope").status_code == 404


@pytest.mark.parametrize("path", ["/kb", "/kb/general-triage-first-questions"])
def test_kb_pages_share_the_application_header(client, path):
    c, _ = client
    body = c.get(path).text
    assert 'class="app-header"' in body
    assert 'id="shift-remaining"' in body
    assert '<a href="/kb" aria-current="page">Knowledge base</a>' in body
