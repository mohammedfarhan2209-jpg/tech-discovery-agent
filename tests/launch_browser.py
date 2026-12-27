"""Offline launch cards with synthetic input. Run against the loopback service."""

import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

STAMP = "2026-12-27T19:00:00Z"


def example(i, name, explanation, points):
    return {
        "id": i,
        "name": name,
        "explanation": explanation,
        "overall": round((2 * points + 50) / 3) if points else None,
        "evaluated_at": STAMP,
        "uncertainty": "Daily usage has not been measured.",
        "ratings": {
            "opportunity": {
                "value": points,
                "reason": "Developers may benefit from local processing.",
            },
            "impact": {"value": 50, "reason": "Could reduce manual work."},
            "future_potential": {
                "value": None if not points else points,
                "reason": "More tests are needed.",
            },
        },
        "source": {
            "kind": "GitHub release" if i == 1 else "Show HN",
            "date": STAMP,
            "url": "https://github.com/example/logfern/releases/tag/v1"
            if i == 1
            else f"https://news.ycombinator.com/item?id={i}",
            "heading": name,
            "description": explanation,
            "attention": 17,
        },
    }


def run(browser, width):
    page = browser.new_page(viewport={"width": width, "height": 960}, timezone_id="UTC")
    page.set_default_timeout(5500)
    errors = []
    page.on("pageerror", lambda err: errors.append(err))
    items = [
        example(
            2,
            "Traceglass",
            "Turns noisy application traces into an interactive map of slow database queries.",
            50,
        ),
        example(
            1,
            "LogFern",
            "A desktop tool that groups duplicate errors in server logs while keeping sensitive data on your device.",
            75,
        ),
        example(
            3,
            "Wavekit",
            "A pocket audio analyzer that spots distortion during live performances.",
            None,
        ),
    ]
    items[0]["source"]["date"] = "2026-12-23T16:00:00Z"
    health = {
        "counts": {
            "review": 3,
            "pending": 5,
            "rejected": 0,
            "verified": 0,
            "emerging": 0,
        },
        "sources": [],
        "latest": {"status": "complete", "finished": STAMP},
        "scheduled": True,
        "launches": {"as_of": STAMP, "total": 8, "waiting": 5, "items": items},
    }

    def route(request):
        assert request.request.method == "GET"
        request.fulfill(json=health if request.request.url.endswith("/status") else [])

    page.route("**/api/**", route)
    page.goto("http://127.0.0.1:8011/")
    cards = page.locator(".launch-card")
    expect(cards).to_have_count(3)
    expect(cards.first.locator("h3")).to_have_text("LogFern")
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    if "TDA_CAPTURE" in os.environ:
        page.screenshot(
            path=str(Path(os.environ["TDA_CAPTURE"]) / f"launch{width}.png")
        )
    page.get_by_label("Launch window").select_option("1")
    expect(cards).to_have_count(2)
    page.get_by_label("Launch window").select_option("7")
    expect(cards).to_have_count(3)
    cards.first.get_by_text("Why these scores").click()
    expect(cards.first).to_contain_text("Daily usage")
    expect(cards.first.get_by_role("link")).to_have_attribute("rel", "noreferrer")
    page.get_by_label("Save LogFern").click()
    page.get_by_label("Launch source").select_option("Show HN")
    expect(cards).to_have_count(2)
    page.get_by_label("Find a technology").fill("audio")
    expect(cards).to_have_count(1)
    expect(cards.first).to_contain_text("Unknown")
    page.get_by_label("Rank launches by").select_option("date")
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    page.locator("nav").get_by_text("Saved").click()
    expect(cards).to_have_count(1)
    expect(cards.first).to_contain_text("LogFern")
    page.locator("nav").get_by_text("Launches").click()
    items.clear()
    page.get_by_role("button", name="Refresh").click()
    expect(page.get_by_text("5 recent leads awaiting review")).to_be_visible()
    if "TDA_CAPTURE" in os.environ:
        page.screenshot(path=str(Path(os.environ["TDA_CAPTURE"]) / f"empty{width}.png"))
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    assert not errors, errors
    page.close()
    print(
        width,
        "launch cards, ranking, sources, bookmarks, refresh and empty queue passed",
    )


if __name__ == "__main__":
    with sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path="/usr/bin/chromium")
        for size in (1280, 390, 320):
            run(browser, size)
        browser.close()
