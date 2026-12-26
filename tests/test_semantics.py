"""What Posting tells screen readers."""

from pathlib import Path

import pytest
from test_history_ui import saved_response
from test_snapshots import SAMPLE_COLLECTIONS
from textual.app import App
from textual.pilot import Pilot

from posting.__main__ import make_posting
from posting.messages import HttpResponseReceived
from posting.widgets.request.header_editor import HeadersTable

pytest.importorskip(
    "textual.semantics", reason="this version of Textual can't describe widgets"
)
import osc508  # noqa: E402

ENV = Path(__file__).parent / "sample-envs" / "sample_base.env"

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def app(monkeypatch, tmp_path) -> App:
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    return make_posting(collection=SAMPLE_COLLECTIONS, env=(str(ENV),))


def describe(app: App) -> list[str]:
    """What is described on each line, without indentation."""
    tree = app._semantic_tree_builder.build(app.screen)
    return [line.strip() for line in osc508.format(tree).splitlines()]


def starting(lines: list[str], *starts: str) -> list[str]:
    return [line for line in lines if line.startswith(starts)]


async def open_request(pilot: Pilot) -> None:
    await pilot.pause()
    pilot.app.screen.collection_tree.focus()
    await pilot.press(*"jjjjj", "enter")
    await pilot.pause()


async def test_main_screen(app):
    async with app.run_test(size=(120, 45)) as pilot:
        await open_request(pilot)
        lines = describe(app)
        assert starting(lines, 'combobox "Method"', 'combobox "URL"') == [
            'combobox "Method" value="GET" collapsed readonly [click, focus, expand]',
            'combobox "URL" value="https://jsonplaceholder.typicode.com/posts" '
            'placeholder="Enter a URL or paste a curl command…" collapsed caret=42 '
            "[focus, set_value, set_selection]",
        ]
        assert starting(lines, 'treeitem "GET get all') == [
            'treeitem "GET get all, open" selected level=3 1/5 [click, focus]',
            'treeitem "GET get all" level=3 1/2 [click, focus]',
            'treeitem "GET get all users" level=3 2/5 [click, focus]',
        ]
        # Everything that can be used has a name.
        roles = ("combobox", "textbox", "grid", "tree", "listbox", "button", "checkbox")
        assert [
            line
            for line in starting(lines, *roles)
            if not line.startswith("treeitem") and line.split(" ")[1][:1] != '"'
        ] == []


async def test_disabled_rows_say_so(app):
    async with app.run_test(size=(120, 45)) as pilot:
        await open_request(pilot)
        table = app.screen.query_one(HeadersTable)
        assert describe(app).count('grid "Headers" [focus]') == 1
        table.focus()
        await pilot.press("space")
        await pilot.pause()
        assert starting(describe(app), 'row "')[:2] == [
            'row "Content-Type, application/json, disabled" selected 1/4 [click, focus]',
            'row "Referer, https://example.com/" 2/4 [click, focus]',
        ]


async def test_suggestions(app):
    async with app.run_test(size=(120, 45)) as pilot:
        await pilot.pause()
        app.screen.url_input.focus()
        await pilot.press("h", "t", "down")
        await pilot.pause()
        tree = app._semantic_tree_builder.build(app.screen)
        field = next(e for e in tree.root.children if e.label == "URL")
        suggestions = next(e for e in tree.root.children if e.label == "Suggestions")
        assert field.key == tree.focus
        assert field.controls == [suggestions.key]
        assert field.active_descendant == suggestions.children[1].key


async def test_response_is_announced(app, monkeypatch):
    announced = []
    monkeypatch.setattr(app, "announce", announced.append)
    async with app.run_test(size=(120, 45)) as pilot:
        await pilot.pause()
        app.screen.post_message(HttpResponseReceived(saved_response(404), None))
        await pilot.pause()
        assert announced == ["Response 404 Not Found"]
        lines = describe(app)
        assert starting(lines, 'group "Response') == [
            'group "Response 404 Not Found" (38.00B in 42.00ms)'
        ]
        assert starting(lines, 'textbox "Response body"')
        assert starting(lines, 'tab "Body"') and starting(lines, 'tab "Response Body"')


async def test_confirmation(app):
    async with app.run_test(size=(120, 45)) as pilot:
        await open_request(pilot)
        await pilot.press("backspace")
        await pilot.pause()
        lines = describe(app)
        assert lines[1].startswith('alertdialog "Confirm" (Do you want to delete')
        assert starting(lines, "button")[0].endswith("*")
        await pilot.press("escape")


async def test_jump_mode_names_its_targets(app):
    async with app.run_test(size=(120, 45)) as pilot:
        await pilot.pause()
        await pilot.press("ctrl+o")
        await pilot.pause()
        lines = describe(app)
        assert lines[1] == (
            'dialog "Jump to, press a key" '
            "(1, Method. 2, URL. tab, Requests. w, Body tab. a, Response Body tab) *"
        )
        for name in "1, Method", "tab, Requests", "w, Body tab", "a, Response Body tab":
            assert f'text "{name}"' in lines
