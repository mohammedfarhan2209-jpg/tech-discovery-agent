"""UI acceptance checks with synthetic API responses, without database writes."""

from playwright.sync_api import expect, sync_playwright

STAMP = "2025-04-17T12:00:00Z"
SIGNAL = {
    "id": 1,
    "assessment_id": 11,
    "title": "Demo technology",
    "category": "AI",
    "verified": False,
    "analysis": {
        "explanation": "Local research",
        "stage": "prototype",
        "support": "A test passage.",
    },
    "scores": None,
    "discovered": STAMP,
    "evaluated_at": STAMP,
    "evidence": [
        {
            "kind": "primary",
            "title": "Demo research",
            "url": "https://arxiv.org/abs/2504.00001",
            "date": STAMP,
            "authors": ["Sample Author"],
        }
    ],
    "research_plan": {
        "needed": ["independent replication"],
        "missing_primary_topics": ["scale"],
    },
}
VERIFIED = {
    **SIGNAL,
    "id": 2,
    "title": "Example release",
    "category": "Computing",
    "verified": True,
    "scores": {"overall": 82, "impact": 80, "opportunity": 85, "future_potential": 81},
    "reasoning": {
        "indicators": {
            "need": {
                "source": 0,
                "excerpt": "A test passage.",
                "reason": "Example rationale",
                "value": 3,
            }
        }
    },
}
STATUS = {
    "counts": {"pending": 3, "review": 2, "rejected": 1, "verified": 1, "emerging": 1},
    "methods": {"model": 2, "memory": 1, "screening": 2, "unknown": 0},
    "latest": {"started": STAMP, "finished": STAMP, "status": "partial"},
    "last_success": None,
    "sources": [
        {"name": "hn", "requests": 1, "added": 0, "duplicates": 0, "error": "timeout"}
    ],
}


def check(browser, width):
    page = browser.new_page(viewport={"width": width, "height": 900}, timezone_id="UTC")
    page.set_default_timeout(6000)
    errors = []
    page.on("pageerror", lambda error: errors.append(error))
    failure = False
    schedule = {
        "scheduled": True,
        "next_scan": STAMP,
        "worker": {"phase": "cooldown", "updated": STAMP, "assessment_due": STAMP},
    }

    def data(route):
        assert route.request.method == "GET"
        path = route.request.url.split("?")[0].split("/")[-1]
        if path == "1":
            if failure:
                return route.fulfill(status=503, json={})
            return route.fulfill(
                json={
                    "total": 2,
                    "assessments": [
                        {
                            "id": 11,
                            "date": STAMP,
                            "status": "emerging",
                            "current": True,
                            "stage": "prototype",
                            "recalled": True,
                        },
                        {"id": 10, "date": STAMP, "status": "review", "current": False},
                    ],
                    "related": [{"label": "arXiv 2504.00001v2", "date": STAMP}],
                }
            )
        if failure and path == "verified":
            return route.fulfill(status=503, json={"detail": "Unavailable"})
        route.fulfill(
            json={
                "verified": [VERIFIED],
                "emerging": [SIGNAL],
                "status": {**STATUS, **schedule},
            }[path]
        )

    page.route("**/api/**", data)
    page.goto("http://127.0.0.1:8011/#research")
    cards = page.locator("article")
    expect(cards).to_have_count(2)
    page.get_by_placeholder("Search signals…").fill("DEMO")
    expect(cards).to_have_count(1)
    page.get_by_label("Save Demo technology").click()
    page.reload()
    page.locator('a[href="#saved"]').click()
    expect(cards).to_have_count(1)
    page.get_by_label("Open Demo technology").click()
    dialog = page.get_by_role("dialog")
    expect(dialog).to_contain_text("Awaiting verification")
    expect(dialog.locator("a")).to_have_attribute("rel", "noreferrer")
    history = dialog.get_by_text("Assessment history")
    failure = True
    history.click()
    expect(dialog.get_by_role("alert")).to_contain_text("History unavailable")
    history.click()
    expect(dialog.get_by_role("alert")).to_have_count(0)
    failure = False
    history.click()
    expect(dialog).to_contain_text("Latest · emerging")
    expect(dialog).to_contain_text("Previous · review")
    expect(dialog).to_contain_text("arXiv 2504.00001v2")
    expect(dialog.get_by_role("alert")).to_have_count(0)
    assert dialog.evaluate("(d)=>d.scrollWidth<=d.clientWidth")
    page.keyboard.press("Escape")
    page.get_by_label("Remove bookmark Demo technology").click()
    expect(page.get_by_text("No saved signals")).to_be_visible()
    page.get_by_text("Browse signals").click()
    page.get_by_text("Filters", exact=True).click()
    page.get_by_label("Discovery date").fill("2025-04-18")
    expect(cards).to_have_count(0)
    page.get_by_text("Reset filters").click()
    page.get_by_label("Category").select_option("AI")
    expect(cards).to_have_count(1)
    page.get_by_text("Reset filters").click()
    page.get_by_label("Impact ≥ 75").check()
    expect(cards).to_have_count(1)
    page.get_by_label("Open Example release").click()
    dialog.get_by_text("Ratings and supporting evidence").click()
    expect(dialog).to_contain_text("Example rationale")
    page.get_by_label("Close details").click()
    page.get_by_text("Reset filters").click()
    page.locator(".tabs button").last.click()
    expect(cards).to_have_count(1)
    expect(cards).to_contain_text("Example release")
    failure = True
    page.get_by_role("button", name="Refresh").click()
    expect(page.get_by_role("alert")).to_contain_text("previous results")
    expect(cards).to_have_count(1)
    failure = False
    page.get_by_text("Retry").click()
    expect(page.get_by_role("alert")).to_have_count(0)
    page.get_by_text("View activity").click()
    expect(page.locator("table")).to_contain_text("Failed · timeout")
    expect(page.get_by_text("Waiting for source cooldowns")).to_be_visible()
    expect(page.get_by_text("Next scan ·", exact=False)).to_be_visible()
    expect(page.get_by_text("2 screened without AI", exact=False)).to_be_visible()
    schedule.update(
        worker={
            "phase": "backlog_wait",
            "updated": STAMP,
            "backlog": True,
            "batches": 1,
            "backlog_due": STAMP,
        }
    )
    page.get_by_role("button", name="Refresh").click()
    expect(page.get_by_text("1 of 16 batches", exact=False)).to_be_visible()
    expect(page.get_by_text("Next queue check", exact=False)).to_be_visible()
    schedule.update(next_scan=None, worker={"phase": "low_disk", "updated": STAMP})
    page.get_by_role("button", name="Refresh").click()
    expect(
        page.get_by_text("Paused because storage is low.", exact=False)
    ).to_be_visible()
    expect(page.get_by_text("Next scan ·", exact=False)).to_have_count(0)
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    assert not errors, errors
    page.close()
    print(width, "filters, scores, saved items, refresh, retry and partial scan passed")


if __name__ == "__main__":
    with sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path="/usr/bin/chromium")
        for size in (390, 1280):
            check(browser, size)
        browser.close()
