#!/usr/bin/env python3
from __future__ import annotations

import threading
from contextlib import contextmanager
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import BrowserContext, Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
RESULTS = ROOT / "build" / "site-contract-results"
SIGN_IN_URL = "https://auth.zpkg.net/"
EXPECTED_REPOS = {
    "zed-cli",
    "zed-interfaces",
    "zed-api-server.rs",
    "zed-web-server.rs",
    "zed-clients",
    "zed-sync",
    "zed-infra",
    "zed-docs",
    "zed-e2e",
    "zed-monorepo",
    "zed-pkg.github.io",
}
EXPECTED_SDKS = (
    "Rust",
    "browser WebAssembly",
    "TypeScript",
    "Python",
    "Go",
    "Dart",
    "Gleam",
    "Erlang/OTP",
    "Java",
    "Swift",
)
CANONICAL_WORDING = (
    "Zed supplements ecosystem-native package managers; it does not replace them."
)


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        return


@contextmanager
def server():
    handler = lambda *args, **kwargs: QuietHandler(*args, directory=DIST, **kwargs)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{httpd.server_port}"
    finally:
        httpd.shutdown()
        thread.join(timeout=5)
        httpd.server_close()


def assert_common_page_contract(page: Page) -> None:
    page.get_by_role("heading", name="Plan before publish").wait_for()

    body = page.locator("body").inner_text()
    assert CANONICAL_WORDING in body
    assert "registry.zpkg.net" in body
    assert "cdn.zpkg.net" in body

    cards = page.locator("a.repo[data-repo]")
    assert cards.count() == len(EXPECTED_REPOS)
    actual_repos = {
        cards.nth(index).get_attribute("data-repo") for index in range(cards.count())
    }
    assert actual_repos == EXPECTED_REPOS, (actual_repos, EXPECTED_REPOS)

    sdk_claim = page.locator("[data-sdk-matrix]").inner_text()
    for sdk in EXPECTED_SDKS:
        assert sdk in sdk_claim, f"SDK claim is missing {sdk}: {sdk_claim}"

    assert "zed release plan --json" in page.locator("#review").inner_text()
    assert "self-contained offline HTML" in page.locator("#review").inner_text()

    first_repo = cards.first
    first_repo.focus()
    assert page.evaluate("document.activeElement.dataset.repo") == "zed-cli"


def assert_account_links(page: Page) -> None:
    account = page.get_by_role("group", name="Account")
    assert account.count() == 1
    login = account.get_by_role("link", name="Sign in", exact=True)
    assert login.get_attribute("href") == SIGN_IN_URL
    assert login.is_visible()
    guide = account.get_by_role("link", name="Individuals & teams", exact=True)
    assert guide.get_attribute("href") == "/account/"
    assert guide.is_visible()


def assert_account_page(page: Page, base_url: str) -> None:
    page.goto(f"{base_url}/account/", wait_until="networkidle")
    page.get_by_role("heading", name="Start solo. Build together.", exact=True).wait_for()
    assert page.locator("[data-journey]").count() == 2
    assert page.locator("#individual").is_visible()
    assert page.locator("#organization").is_visible()
    assert page.locator("form").count() == 0
    sign_ins = page.locator("[data-journey-sign-in]")
    assert sign_ins.count() == 2
    for index in range(2):
        assert sign_ins.nth(index).get_attribute("href") == SIGN_IN_URL
    choice = page.get_by_role("link", name="I'm here with a team", exact=True)
    choice.focus()
    assert choice.evaluate("element => element === document.activeElement")
    choice.press("Enter")
    assert page.url.endswith("#organization")
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


def static_security_contract() -> None:
    html = (DIST / "index.html").read_text(encoding="utf-8")
    assert "script-src 'self'" in html
    assert "connect-src 'self';" in html
    assert CANONICAL_WORDING in html
    assert not list((ROOT / "public").glob("account-*.js"))


def attach_diagnostics(
    context: BrowserContext,
    page: Page,
    console_errors: list[str],
    page_errors: list[str],
    external_requests: list[str],
    base_url: str,
) -> None:
    page.on(
        "console",
        lambda message: console_errors.append(message.text)
        if message.type == "error"
        else None,
    )
    page.on("pageerror", lambda error: page_errors.append(str(error)))
    page.on(
        "request",
        lambda request: external_requests.append(request.url)
        if not request.url.startswith(base_url)
        else None,
    )
    context.tracing.start(screenshots=True, snapshots=True, sources=True)


def main() -> None:
    if not (DIST / "index.html").is_file():
        raise SystemExit("dist/index.html is missing; run npm run build first")

    static_security_contract()
    RESULTS.mkdir(parents=True, exist_ok=True)

    with server() as base_url, sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 900})
        page = context.new_page()
        console_errors: list[str] = []
        page_errors: list[str] = []
        external_requests: list[str] = []
        attach_diagnostics(
            context, page, console_errors, page_errors, external_requests, base_url
        )
        try:
            page.goto(base_url, wait_until="networkidle")
            assert_common_page_contract(page)
            assert_account_links(page)

            page.set_viewport_size({"width": 390, "height": 844})
            assert page.evaluate(
                "document.documentElement.scrollWidth <= window.innerWidth"
            )
            assert page.locator("#repos").is_visible()
            assert page.locator("#review").is_visible()
            assert_account_links(page)
            assert_account_page(page, base_url)

            # The site talks to nobody but itself, signed in or not.
            assert not external_requests, external_requests
            assert not console_errors, console_errors
            assert not page_errors, page_errors
            context.tracing.stop()
        except BaseException:
            page.screenshot(path=RESULTS / "failure.png", full_page=True)
            context.tracing.stop(path=RESULTS / "trace.zip")
            raise
        finally:
            context.close()
        no_js = browser.new_context(java_script_enabled=False, viewport={"width": 320, "height": 740})
        page = no_js.new_page()
        assert_account_page(page, base_url)
        assert page.locator("[data-account-primary]").get_attribute("href") == SIGN_IN_URL
        no_js.close()
        browser.close()

    print("zed-pkg public site contract passed")


if __name__ == "__main__":
    main()
