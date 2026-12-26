"""Check discovery with an empty signal feed and a populated queue."""

from playwright.sync_api import expect, sync_playwright

STAMP = "2026-03-01T12:00:00Z"


def check(browser, width):
    page = browser.new_page(viewport={"width": width, "height": 920})
    page.set_default_timeout(6000)
    errors = []
    page.on("pageerror", lambda error: errors.append(error))
    rows = [
        {
            "id": i,
            "title": f"Battery controller test {i}",
            "category": "Energy",
            "status": "pending" if i > 5 else "review" if i < 5 else "rejected",
            "reason": None if i > 5 else "metadata only" if i < 5 else "routine",
            "method": None if i > 5 else "screening",
            "model_calls": None if i > 5 else 0,
            "assessment_id": None if i > 5 else i,
            "evaluated_at": None if i > 5 else STAMP,
            "discovered": STAMP,
            "sources": [
                {
                    "name": "crossref",
                    "date": STAMP,
                    "url": f"https://doi.org/10.1234/test{i}",
                }
            ],
        }
        for i in range(1, 83)
    ]
    proposed = []
    fail = False

    def intercept(route):
        assert route.request.method == "GET"
        key = route.request.url.split("?")[0].split("/")[-1]
        if fail and key == "candidates":
            return route.fulfill(status=503, json={})
        route.fulfill(
            json={
                "status": {
                    "counts": {
                        "pending": 77,
                        "review": 4,
                        "rejected": 1,
                        "emerging": 0,
                        "verified": 0,
                    },
                    "sources": [],
                },
                "emerging": [],
                "verified": [],
                "candidates": rows,
                "ideas": proposed,
            }[key]
        )

    page.route("**/api/**", intercept)
    page.goto("http://127.0.0.1:8011/")
    page.get_by_text("Browse all 82 candidates", exact=False).click()
    records = page.locator(".record")
    expect(records).to_have_count(20)
    page.get_by_text("Load more technologies").click()
    expect(records).to_have_count(40)
    method = page.get_by_label("Filter processing method")
    method.select_option("screening")
    expect(records).to_have_count(5)
    expect(records.first).to_contain_text("Screening only")
    method.select_option("")
    page.locator(".stats a").nth(1).click()
    expect(records).to_have_count(5)
    page.locator(".tabs button").filter(has_text="Under review").click()
    expect(records).to_have_count(4)
    records.first.locator("summary").first.click()
    expect(records.first).to_contain_text("Only bibliographic information")
    expect(records.first).to_contain_text("Model calls 0")
    page.locator(".tabs button").filter(has_text="Rejected").click()
    expect(records).to_have_count(1)
    expect(records.locator(".actions button")).to_have_count(0)
    page.locator(".stats a").first.click()
    rows[2].update(
        method="model",
        model_calls=1,
        primary_lookup="arxiv_doi_match",
        reason="no independent replication",
        preliminary={
            "quote": "A controller reduces battery usage in this study.",
            "url": "https://arxiv.org/abs/2501.10001v1",
        },
    )
    page.get_by_role("button", name="Refresh").click()
    method.select_option("model")
    expect(records).to_have_count(1)
    records.locator("summary").first.click()
    expect(records).to_contain_text("The DOI and title matched")
    expect(records.locator("blockquote")).to_contain_text("reduces battery usage")
    expect(
        records.get_by_text("Read the primary source", exact=False)
    ).to_have_attribute("href", "https://arxiv.org/abs/2501.10001v1")
    method.select_option("")
    page.get_by_label("Filter source").select_option("github")
    expect(page.get_by_text("No matching technologies")).to_be_visible()
    page.get_by_text("Clear filters").click()
    page.get_by_label("Search technologies").fill("test 82")
    expect(records).to_have_count(1)
    records.locator("summary").first.click()
    page.get_by_text("Add to pair").click()
    page.locator("nav").get_by_text("Ideas").click()
    page.locator(".matches button").first.click()
    expect(page.locator("code")).to_contain_text("backend.intelligence.ideas 82 81")
    proposed.append(
        {
            "ids": [81, 82],
            "created": STAMP,
            "proposal": {
                "plausible": True,
                "combination": "Compare controllers.",
                "opportunity": "Test an instrument for maintenance teams.",
                "outlook": "Adoption may depend on cost.",
                "uncertainty": "Capacity is unknown.",
                "experiment": "Measure runtime.",
            },
        }
    )
    page.get_by_role("button", name="Refresh").click()
    expect(page.locator(".concept")).to_contain_text("Measure runtime.")
    page.get_by_text("Startup ideas").click()
    expect(page.locator(".concept")).to_contain_text("maintenance teams")
    page.get_by_text("Future outlook").click()
    expect(page.locator(".concept")).to_contain_text("depend on cost")
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    fail = True
    page.locator("nav").get_by_text("Technologies").click()
    expect(page.get_by_role("alert")).to_contain_text("Could not load")
    fail = False
    page.get_by_text("Retry").click()
    expect(records).to_have_count(20)
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    assert not errors, errors
    page.close()
    print(width, "candidate filters, pairs, hypotheses and retry passed")


if __name__ == "__main__":
    with sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path="/usr/bin/chromium")
        for size in (320, 390, 1280):
            check(browser, size)
        browser.close()
