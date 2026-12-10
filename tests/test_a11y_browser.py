"""Browser accessibility audit: axe-core (WCAG 2.1 A/AA) on every rendered route.

Starts the real app in offline Mock Mode on a random port, seeds a lost/found pair
through the public API, then loads each hash route in headless Chromium and runs
axe-core against the fully JS-rendered DOM. Skipped only when Playwright or its
Chromium build is not installed (`pip install -r requirements-dev.txt` and
`python -m playwright install chromium`).
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest

from tests.conftest import make_test_image_bytes

sync_api = pytest.importorskip("playwright.sync_api")
axe_module = pytest.importorskip("axe_playwright_python.sync_playwright")

REPO_ROOT = Path(__file__).resolve().parent.parent
WCAG_TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@pytest.fixture(scope="module")
def live_server(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    """Run uvicorn in Mock Mode against a throwaway database and seed two items."""
    tmp = tmp_path_factory.mktemp("a11y")
    port = _free_port()
    env = {
        **os.environ,
        "MOCK_MODE": "1",
        "GEMINI_API_KEY": "",
        "GOOGLE_CLIENT_ID": "",
        "DATABASE_URL": f"sqlite:///{(tmp / 'a11y.db').as_posix()}",
        "MEDIA_DIR": str(tmp / "media"),
    }
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port)],
        cwd=REPO_ROOT,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(100):
            try:
                if httpx.get(f"{base}/health", timeout=1).status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(0.2)
        else:
            pytest.fail("uvicorn did not start for the accessibility audit")

        for item_type, hour in (("lost", "09"), ("found", "10")):
            resp = httpx.post(
                f"{base}/api/items",
                data={
                    "type": item_type,
                    "title": "Teal Steel Water Bottle",
                    "description": "Teal insulated steel bottle with a dented base",
                    "location_name": "Library",
                    "occurred_at": f"2026-12-10T{hour}:00:00+00:00",
                    "reporter_name": f"{item_type.title()} Reporter",
                    "reporter_contact": f"{item_type}@svyasa.edu.in",
                },
                files={
                    "image": ("bottle.jpg", make_test_image_bytes((20, 140, 140)), "image/jpeg")
                },
                timeout=30,
            )
            assert resp.status_code == 201, resp.text
        yield base
    finally:
        proc.terminate()
        proc.wait(timeout=10)


@pytest.fixture(scope="module")
def browser_page(live_server: str) -> Iterator[Any]:
    """One headless Chromium page shared by the route audits."""
    with sync_api.sync_playwright() as pw:
        try:
            browser = pw.chromium.launch()
        except Exception as exc:
            pytest.skip(f"Chromium not installed for Playwright: {exc}")
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        page.csp_errors = []  # type: ignore[attr-defined]
        page.on(
            "console",
            lambda msg: (
                page.csp_errors.append(msg.text)  # type: ignore[attr-defined]
                if "Content Security Policy" in msg.text
                else None
            ),
        )
        yield page
        browser.close()


ROUTES = [
    "#/",
    "#/browse",
    "#/report/lost",
    "#/report/found",
    "#/items/1",
    "#/items/2",
    "#/claim/2",
    "#/notifications",
    "#/desk",
    "#/activity",
]


@pytest.mark.parametrize("route", ROUTES)
def test_route_has_no_wcag_violations(live_server: str, browser_page: Any, route: str) -> None:
    """Every JS-rendered view passes axe-core WCAG 2.1 A/AA rules."""
    browser_page.goto(f"{live_server}/{route}")
    browser_page.wait_for_load_state("networkidle")
    # Selector waits (not wait_for_function) so the strict CSP's ban on eval still applies.
    browser_page.wait_for_selector("#app h1")
    browser_page.locator('#app [aria-busy="true"]').first.wait_for(state="detached")
    results = axe_module.Axe().run(
        browser_page,
        options={"runOnly": {"type": "tag", "values": WCAG_TAGS}},
    )
    violations = results.response["violations"]
    summary = [
        f"{v['id']} ({v['impact']}): {v['help']} -> {[n['target'] for n in v['nodes'][:3]]}"
        for v in violations
    ]
    assert not violations, f"{route} accessibility violations:\n" + "\n".join(summary)
    assert not browser_page.csp_errors, f"{route} CSP blocked resources: {browser_page.csp_errors}"


def test_rapid_navigation_has_no_page_errors(live_server: str, browser_page: Any) -> None:
    """Leaving a view while it is still loading must not throw or leave the wrong view."""
    errors: list[str] = []
    browser_page.on("pageerror", lambda exc: errors.append(str(exc)))
    browser_page.goto(f"{live_server}/#/")
    browser_page.wait_for_selector("#app h1")
    for route in [*ROUTES, "#/browse", "#/items/2", "#/browse", "#/activity"]:
        browser_page.evaluate("(hash) => { window.location.hash = hash; }", route)
    browser_page.wait_for_load_state("networkidle")
    browser_page.wait_for_selector("#activity-filters")
    browser_page.wait_for_timeout(500)
    assert not errors, f"page errors during rapid navigation: {errors}"
    assert "activity" in browser_page.inner_text("#app h1").lower()
