"""End-to-end checks against either a local build or GitHub Pages."""

import json
import os
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def exercise(page, destination):
    def click(name):
        page.locator(f'[data-action="{name}"]').first.click()

    def select(id_, value):
        page.locator("#" + id_).select_option(value)

    def shot(name):
        page.screenshot(path=destination / (name + ".png"), full_page=name != "evidence", animations="disabled")

    def fits():
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")

    page.set_default_timeout(6500)
    expect(page.locator("h1")).to_have_text("Sales replay")
    expect(page.locator('[data-action="reveal"]')).to_be_disabled()
    expect(page.locator(".policy.active tr[data-account]").first).to_contain_text("Atlas")
    expect(page.locator(".policy.growth tr[data-account]").first).to_contain_text("Cove")
    shot("replay")
    click("Atlas")
    click("Cove")
    click("reveal")
    expect(page.locator(".callout")).to_contain_text("Qualified")
    click("next")
    expect(page.locator(".callout")).to_contain_text("Both policies found 2")
    expect(page.locator(".diff")).to_contain_text("Delta")
    shot("outcomes")
    click("idle")
    expect(page.locator("dialog")).to_contain_text("Riley")
    click("close")
    click("results")
    expect(page.locator("dialog")).to_contain_text("20.5 days")
    page.keyboard.press("Escape")
    click("prev")
    page.locator('.growth [data-key="Cove"]').first.click()
    expect(page.locator("dialog")).to_contain_text("June 2")
    shot("evidence")
    click("close")
    click("rules")
    click("close")
    select("date", "1")
    page.locator('[data-action="budget"][data-key="3"]').click()
    expect(page.locator(".callout")).to_contain_text("Both policies found 3")
    click("less")
    select("coverage", "gap")
    expect(page.locator(".callout")).to_contain_text("2 of 5 slots")
    click("Data quality")
    expect(page.locator("#app")).to_contain_text("Delta lacks")
    select("coverage", "full")
    click("guide")
    click("close")
    click("Accounts")
    select("filter", "Different picks")
    expect(page.locator("#listing tbody tr")).to_have_count(2)
    page.fill("#search", "atlas")
    expect(page.locator("#listing tbody tr")).to_have_count(1)
    page.fill("#search", "zzz")
    expect(page.locator(".empty")).to_be_visible()
    page.fill("#search", "")
    for key in ["account_id", "owner", "recent", "previous", "growth", "repeat"]:
        page.locator(f'[data-action="sort"][data-key="{key}"]').click()
    select("owner", "Riley")
    click("export")
    for kind in ["csv", "json"]:
        with page.expect_download() as download:
            click(kind)
        content = download.value.path().read_text(encoding="utf8")
        assert "Ember" in content and "Atlas" not in content
        if kind == "json":
            assert json.loads(content)["owner"] == "Riley"
    click("close")
    click("Replay")
    click("hide")
    click("more")
    click("reset")
    click("large")
    expect(page.locator(".total")).to_have_text("1,500", timeout=15000)
    select("owner", "Morgan")
    select("date", "11")
    click("more")
    click("reveal")
    click("forward")
    click("back")
    click("results")
    click("close")
    shot("portfolio")
    select("owner", "All")
    click("more")
    click("differences")
    click("small")
    click("reset")
    for width, height in [(1024, 768), (768, 1024), (320, 700), (390, 844)]:
        page.set_viewport_size({"width": width, "height": height})
        fits()
        click("Atlas")
        click("reveal")
        click("next")
        fits()
        click("reset")
        if width == 390:
            shot("mobile")
        if width == 1024:
            shot("tablet")
    click("account")
    fits()
    click("close")
    assert (
        page.locator("#git").get_attribute("href")
        == "https://github.com/stephenstilwell/gtm-product-signals"
    )


def main():
    target = sys.argv[1] if len(sys.argv) > 1 else Path("site/index.html").resolve().as_uri()
    destination = Path(sys.argv[2] if len(sys.argv) > 2 else ".qa/shots")
    destination.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as automation:
        browser = automation.chromium.launch(
            channel=os.getenv("BROWSER_CHANNEL", "chrome" if sys.platform == "win32" else None)
        )
        page = browser.new_page(viewport={"width": 1440, "height": 1000}, accept_downloads=True)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on(
            "console",
            lambda message: errors.append(message.text) if message.type == "error" else None,
        )
        page.goto(target, wait_until="load", timeout=60000)
        page.context.set_offline(True)
        exercise(page, destination)
        assert not errors, errors
        browser.close()
    print(
        "Passed replay, coverage, policy, evidence, search, sorting, exports, portfolio and responsive checks."
    )


if __name__ == "__main__":
    main()
